"""Coordinador de transacciones distribuidas (2PC) de SIG-TEC.

El nodo central actúa como coordinador: guarda la bitácora de decisiones en
`sigtec_2pc` y nunca escribe datos geográficos. Los participantes son los nodos
de campus y cada uno modifica únicamente su propio esquema, a través de las
vistas `sigtec_qgis` y sus disparadores INSTEAD OF (contrato v1). Así se
conserva la propiedad de los datos por campus y la replicación de Andrés
difunde el resultado solo cuando la transacción global se confirma.

Protocolo (abort presunto):
  1. Registrar la transacción `iniciada` y sus participantes en el central.
  2. Fase 1: en cada participante BEGIN, trabajo, registro local y
     PREPARE TRANSACTION '<gid>' (voto SÍ). Un error es un voto NO.
  3. Con todos los votos SÍ, registrar la decisión `confirmada` en el central
     (punto de no retorno). Si falta un voto: ROLLBACK PREPARED y `abortada`.
  4. Fase 2: COMMIT PREPARED en cada participante; `completada` al terminar.
  5. Recuperación: las transacciones preparadas pendientes se resuelven según
     la bitácora; sin decisión registrada se revierten (abort presunto).

Uso:
  python scripts/coordinador_2pc.py instalar
  python scripts/coordinador_2pc.py estado
  python scripts/coordinador_2pc.py trasladar --tema edificios --id 2000001 --destino cartago
  python scripts/coordinador_2pc.py lote integracion/ejemplos/lote_accesibilidad.json
  python scripts/coordinador_2pc.py recuperar [--gracia 30] [--forzar]
Las operaciones aceptan --fallo para demostrar fallos: participante:<nodo>,
antes_decision, despues_decision o durante_confirmacion.
"""
import argparse
from contextlib import closing
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
ROL = "sigtec_coordinador"
CREDENCIALES = ROOT / ".local" / "coordinador_2pc.json"
PREFIJO = "sigtec2pc_"
CAMPUS = {"cartago": (1, "cartago"), "sanjose": (2, "san_jose"), "sancarlos": (3, "san_carlos"),
          "alajuela": (4, "alajuela"), "limon": (5, "limon")}
POR_ID = {campus_id: nodo for nodo, (campus_id, _) in CAMPUS.items()}
FALLOS = ("antes_decision", "despues_decision", "durante_confirmacion") + tuple(f"participante:{n}" for n in CAMPUS)
AUTOMATICAS = ("id", "campus_id", "creado_en", "modificado_en", "geom")
CONTRATO = json.loads((ROOT / "integracion" / "contrato_v1.json").read_text(encoding="utf-8"))
TEMAS = tuple(CONTRATO["vistas"])
ESQUEMA_VISTAS = CONTRATO["esquema_vistas"]
CONFIG = json.loads((ROOT / "complemento" / "sigtec" / "config.json").read_text(encoding="utf-8"))
SALIDA_FALLO = 97


class ErrorOperacion(ValueError):
    """La solicitud es inválida antes de contactar a los participantes."""


class TransaccionAbortada(RuntimeError):
    def __init__(self, gid, motivo):
        super().__init__(f"Transacción {gid} abortada: {motivo}")
        self.gid, self.motivo = gid, motivo


class EstadoIncierto(RuntimeError):
    """No se pudo confirmar si la decisión quedó registrada; resolver con `recuperar`."""


# ---------------------------------------------------------------- utilidades

def psycopg2_modulo():
    try:
        import psycopg2
        import psycopg2.extras  # noqa: F401
        import psycopg2.sql  # noqa: F401
    except ImportError:
        raise SystemExit("El coordinador necesita psycopg2: python -m pip install psycopg2-binary, "
                         "o ejecutarlo con el Python de QGIS.") from None
    return psycopg2


def endpoint(nodo):
    if nodo == "central":
        datos = dict(CONFIG["central"])
    else:
        datos = dict(CONFIG["campuses"][str(CAMPUS[nodo][0])])
    datos["host"] = os.environ.get("SIGTEC_HOST", datos["host"])
    return datos


def nodo_de_id(identificador):
    campus = int(identificador) // 1_000_000
    if campus not in POR_ID or int(identificador) % 1_000_000 == 0:
        raise ErrorOperacion(f"El id {identificador} no pertenece a ningún rango de campus.")
    return POR_ID[campus]


def columnas_editables(tema):
    if tema not in TEMAS:
        raise ErrorOperacion(f"Tema desconocido: {tema}. Use uno de: {', '.join(TEMAS)}.")
    return [c["nombre"] for c in CONTRATO["vistas"][tema]["columnas"] if c["nombre"] not in AUTOMATICAS]


def nuevo_gid():
    return PREFIJO + uuid.uuid4().hex


def describir(error):
    texto = getattr(error, "pgerror", None) or str(error)
    codigo = getattr(error, "pgcode", None)
    linea = (texto.strip().splitlines() or [type(error).__name__])[0].replace("ERROR:", "").strip()
    return f"[{codigo}] {linea}" if codigo else linea


def cargar_password():
    if not CREDENCIALES.exists():
        raise SystemExit("Falta .local/coordinador_2pc.json. Ejecutar primero: bash sigtec.sh 2pc instalar")
    return json.loads(CREDENCIALES.read_text(encoding="utf-8"))[ROL]


def sql_admin(nodo, sentencia):
    """SQL administrativo dentro del contenedor, igual que los scripts de Kay y Andrés."""
    resultado = subprocess.run(["docker", "exec", "-i", f"sigtec-{nodo}", "psql", "-U", "postgres", "-d", "sigtec",
                                "-At", "-v", "ON_ERROR_STOP=1"], input=sentencia, text=True, capture_output=True,
                               encoding="utf-8")
    if resultado.returncode:
        raise RuntimeError(f"{nodo}: {resultado.stderr.strip()}")
    return resultado.stdout.strip()


def literal(valor):
    return "'" + valor.replace("'", "''") + "'"


# ---------------------------------------------------------------- instalación

def instalar(salida=print):
    """Instala bitácora, registros locales, rol y permisos. Es idempotente."""
    CREDENCIALES.parent.mkdir(exist_ok=True)
    if CREDENCIALES.exists():
        password = json.loads(CREDENCIALES.read_text(encoding="utf-8"))[ROL]
    else:
        if sql_admin("central", f"SELECT count(*) FROM pg_roles WHERE rolname={literal(ROL)};") != "0":
            raise SystemExit(f"Ya existe el rol {ROL}, pero falta {CREDENCIALES}. Recuperá ese archivo.")
        password = secrets.token_urlsafe(24)
        with os.fdopen(os.open(CREDENCIALES, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as archivo:
            json.dump({ROL: password}, archivo, indent=2)
    for nodo in ("central", *CAMPUS):
        if sql_admin(nodo, f"SELECT count(*) FROM pg_roles WHERE rolname={literal(ROL)};") == "0":
            sql_admin(nodo, f'CREATE ROLE "{ROL}" LOGIN PASSWORD {literal(password)};')
    sql_admin("central", (ROOT / "integracion" / "03_2pc_central.sql").read_text(encoding="utf-8"))
    sql_admin("central", f'''GRANT USAGE ON SCHEMA sigtec_2pc TO "{ROL}";
        GRANT SELECT, INSERT, UPDATE ON sigtec_2pc.transacciones, sigtec_2pc.participantes TO "{ROL}";
        GRANT SELECT, INSERT ON sigtec_2pc.eventos TO "{ROL}";
        GRANT SELECT ON sigtec_2pc.resumen TO "{ROL}";
        GRANT USAGE ON SEQUENCE sigtec_2pc.eventos_id_seq TO "{ROL}";''')
    salida("central: bitácora sigtec_2pc y permisos del coordinador")
    participante = (ROOT / "integracion" / "04_2pc_participante.sql").read_text(encoding="utf-8")
    for nodo, (_, esquema) in CAMPUS.items():
        sql_admin(nodo, participante)
        # Lectura global, escritura solo en el esquema propio (igual que los usuarios de campus).
        sql_admin(nodo, f'''GRANT USAGE ON SCHEMA public, {ESQUEMA_VISTAS}, sigtec_2pc,
                cartago, san_jose, san_carlos, alajuela, limon TO "{ROL}";
            GRANT SELECT ON ALL TABLES IN SCHEMA cartago, san_jose, san_carlos, alajuela, limon TO "{ROL}";
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {ESQUEMA_VISTAS} TO "{ROL}";
            GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "{esquema}" TO "{ROL}";
            GRANT USAGE, SELECT ON SEQUENCE "{esquema}".seq_id_global TO "{ROL}";
            GRANT SELECT ON public.campus, public.nodo_local TO "{ROL}";
            GRANT SELECT, INSERT ON sigtec_2pc.registro_local TO "{ROL}";''')
        prepared = sql_admin(nodo, "SHOW max_prepared_transactions;")
        if int(prepared) < 1:
            raise RuntimeError(f"{nodo}: max_prepared_transactions está deshabilitado.")
        salida(f"{nodo}: participante 2PC (escritura solo en {esquema}; max_prepared_transactions={prepared})")
    salida(f"Rol {ROL} listo; su contraseña está en .local/ y no se imprime.")


# ---------------------------------------------------------------- operaciones

def ramas_traslado(tema, id_objeto, destino):
    """Traslada un objeto al campus destino: DELETE en el origen + INSERT en el destino."""
    id_objeto = int(id_objeto)
    origen = nodo_de_id(id_objeto)
    if destino not in CAMPUS:
        raise ErrorOperacion(f"Campus destino desconocido: {destino}.")
    if destino == origen:
        raise ErrorOperacion("El objeto ya pertenece al campus destino.")
    columnas = columnas_editables(tema)
    from psycopg2 import sql
    compartido = {}

    def rama_origen(cursor):
        cursor.execute(sql.SQL("SELECT {}, public.ST_AsHexEWKB(geom) FROM {}.{} WHERE id = %s FOR UPDATE").format(
            sql.SQL(", ").join(map(sql.Identifier, columnas)), sql.Identifier(CAMPUS[origen][1]), sql.Identifier(tema)),
            (id_objeto,))
        fila = cursor.fetchone()
        if fila is None:
            raise ErrorOperacion(f"No existe {tema} {id_objeto} en {origen}.")
        compartido["valores"], compartido["geom"] = list(fila[:-1]), fila[-1]
        cursor.execute(sql.SQL("DELETE FROM {}.{} WHERE id = %s").format(
            sql.Identifier(ESQUEMA_VISTAS), sql.Identifier(tema)), (id_objeto,))
        if cursor.rowcount != 1:
            raise ErrorOperacion(f"No se pudo eliminar {tema} {id_objeto} en {origen}.")
        return {"accion": "eliminar", "tema": tema, "id": id_objeto}

    def rama_destino(cursor):
        cursor.execute(sql.SQL("INSERT INTO {}.{} ({}, geom) VALUES ({}, public.ST_GeomFromEWKB(decode(%s, 'hex'))) RETURNING id").format(
            sql.Identifier(ESQUEMA_VISTAS), sql.Identifier(tema), sql.SQL(", ").join(map(sql.Identifier, columnas)),
            sql.SQL(", ").join(sql.Placeholder() * len(columnas))), [*compartido["valores"], compartido["geom"]])
        return {"accion": "insertar", "tema": tema, "id": cursor.fetchone()[0], "id_origen": id_objeto}

    detalle = {"tema": tema, "id_origen": id_objeto, "origen": origen, "destino": destino}
    return detalle, [(origen, rama_origen), (destino, rama_destino)]


def validar_lote(lote):
    operaciones = lote.get("operaciones") if isinstance(lote, dict) else None
    if not operaciones or not isinstance(operaciones, list):
        raise ErrorOperacion("El lote debe tener una lista 'operaciones' no vacía.")
    validas = []
    for numero, op in enumerate(operaciones, 1):
        prefijo = f"Operación {numero}:"
        if not isinstance(op, dict):
            raise ErrorOperacion(f"{prefijo} debe ser un objeto.")
        nodo, tema, accion = op.get("campus"), op.get("tema"), op.get("accion")
        if nodo not in CAMPUS:
            raise ErrorOperacion(f"{prefijo} campus desconocido {nodo!r}.")
        columnas = columnas_editables(tema)
        if accion not in ("insertar", "actualizar", "eliminar"):
            raise ErrorOperacion(f"{prefijo} acción inválida {accion!r}.")
        atributos = op.get("atributos") or {}
        if not isinstance(atributos, dict) or set(atributos) - set(columnas):
            raise ErrorOperacion(f"{prefijo} atributos no editables en {tema}: {sorted(set(atributos) - set(columnas))}.")
        if accion == "insertar":
            if "id" in op:
                raise ErrorOperacion(f"{prefijo} el id lo asigna la secuencia del campus.")
            if not op.get("geom_wkt"):
                raise ErrorOperacion(f"{prefijo} insertar requiere geom_wkt en EPSG:5367.")
        else:
            if not isinstance(op.get("id"), int):
                raise ErrorOperacion(f"{prefijo} {accion} requiere un id entero.")
            dueño = nodo_de_id(op["id"])
            if dueño != nodo:
                raise ErrorOperacion(f"{prefijo} el id {op['id']} pertenece a {dueño}; "
                                     f"{nodo} solo modifica sus propios objetos.")
            if accion == "actualizar" and not atributos and not op.get("geom_wkt"):
                raise ErrorOperacion(f"{prefijo} actualizar requiere atributos o geom_wkt.")
        validas.append({"campus": nodo, "tema": tema, "accion": accion, "id": op.get("id"),
                        "atributos": atributos, "geom_wkt": op.get("geom_wkt")})
    return validas


def ramas_lote(lote):
    """Agrupa un lote institucional por campus; cada rama escribe solo en su nodo."""
    operaciones = validar_lote(lote)
    from psycopg2 import sql
    orden = list(dict.fromkeys(op["campus"] for op in operaciones))

    def construir(nodo):
        propias = [op for op in operaciones if op["campus"] == nodo]

        def rama(cursor):
            hechas = []
            for op in propias:
                vista = sql.SQL("{}.{}").format(sql.Identifier(ESQUEMA_VISTAS), sql.Identifier(op["tema"]))
                nombres = list(op["atributos"])
                valores = [op["atributos"][n] for n in nombres]
                if op["accion"] == "insertar":
                    cursor.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
                        vista, sql.SQL(", ").join(map(sql.Identifier, [*nombres, "geom"])),
                        sql.SQL(", ").join([*(sql.Placeholder() * len(nombres)),
                                            sql.SQL("public.ST_GeomFromText(%s, 5367)")])),
                        [*valores, op["geom_wkt"]])
                    hechas.append({"accion": "insertar", "tema": op["tema"], "id": cursor.fetchone()[0]})
                    continue
                if op["accion"] == "actualizar":
                    asignaciones = [sql.SQL("{} = %s").format(sql.Identifier(n)) for n in nombres]
                    if op["geom_wkt"]:
                        asignaciones.append(sql.SQL("geom = public.ST_GeomFromText(%s, 5367)"))
                        valores.append(op["geom_wkt"])
                    cursor.execute(sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
                        vista, sql.SQL(", ").join(asignaciones)), [*valores, op["id"]])
                else:
                    cursor.execute(sql.SQL("DELETE FROM {} WHERE id = %s").format(vista), (op["id"],))
                if cursor.rowcount != 1:
                    raise ErrorOperacion(f"{nodo}: no existe {op['tema']} {op['id']}.")
                hechas.append({"accion": op["accion"], "tema": op["tema"], "id": op["id"]})
            return {"operaciones": hechas}
        return rama

    detalle = {"descripcion": lote.get("descripcion"), "operaciones": len(operaciones), "campus": orden}
    return detalle, [(nodo, construir(nodo)) for nodo in orden]


# ---------------------------------------------------------------- coordinador

class Coordinador:
    def __init__(self, fallo=None, solicitante=None, salida=print):
        if fallo is not None and fallo not in FALLOS:
            raise ErrorOperacion(f"Fallo simulado desconocido: {fallo}. Opciones: {', '.join(FALLOS)}.")
        self.pg = psycopg2_modulo()
        self.fallo, self.salida = fallo, salida
        self.solicitante = solicitante or getpass.getuser()
        self.password = cargar_password()
        self.log = self.conectar("central")
        self.log.autocommit = True

    def cerrar(self):
        self.log.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()

    def conectar(self, nodo):
        datos = endpoint(nodo)
        return self.pg.connect(host=datos["host"], port=datos["port"], dbname=datos["database"], user=ROL,
                               password=self.password, connect_timeout=5, application_name="SIGTEC-2PC",
                               options="-c lock_timeout=5000 -c statement_timeout=20000")

    # -- bitácora del central
    def bitacora(self, consulta, args=()):
        with self.log.cursor() as cursor:
            cursor.execute(consulta, args)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def evento(self, gid, nodo, texto):
        self.salida(f"  [{nodo or 'coordinador'}] {texto}")
        try:
            self.bitacora("INSERT INTO sigtec_2pc.eventos (gid, nodo, evento) VALUES (%s, %s, %s)", (gid, nodo, texto))
        except self.pg.Error:
            pass  # el evento es informativo; la decisión se registra aparte

    def participante(self, gid, nodo, estado, error=None):
        self.bitacora("""UPDATE sigtec_2pc.participantes SET estado = %s, error = %s, actualizado_en = clock_timestamp()
                         WHERE gid = %s AND nodo = %s""", (estado, error, gid, nodo))

    def simular(self, punto):
        if self.fallo == punto:
            self.salida(f"!! Fallo simulado del coordinador ({punto}): el proceso termina aquí.")
            sys.stdout.flush()
            os._exit(SALIDA_FALLO)

    # -- protocolo
    def ejecutar(self, operacion, detalle, ramas):
        nodos = [nodo for nodo, _ in ramas]
        if len(set(nodos)) != len(nodos) or not nodos:
            raise ErrorOperacion("Cada participante debe aparecer una sola vez.")
        Json = self.pg.extras.Json
        gid = nuevo_gid()
        self.bitacora("INSERT INTO sigtec_2pc.transacciones (gid, operacion, solicitante, detalle) VALUES (%s, %s, %s, %s)",
                      (gid, operacion, self.solicitante, Json(detalle)))
        for orden, nodo in enumerate(nodos, 1):
            self.bitacora("INSERT INTO sigtec_2pc.participantes (gid, nodo, orden) VALUES (%s, %s, %s)", (gid, nodo, orden))
        self.salida(f"Transacción {gid} · {operacion} · participantes: {', '.join(nodos)}")
        self.evento(gid, None, "estado iniciada; comienza la fase 1 (preparación)")

        conexiones, preparados, resultados, actual = {}, [], {}, None
        try:
            for nodo, rama in ramas:
                actual = nodo
                conexion = self.conectar(nodo)
                conexion.autocommit = True  # BEGIN/PREPARE explícitos
                conexiones[nodo] = conexion
                with conexion.cursor() as cursor:
                    cursor.execute("BEGIN")
                    resultados[nodo] = rama(cursor) or {}
                    if self.fallo == f"participante:{nodo}":
                        raise RuntimeError(f"fallo simulado en {nodo} antes de PREPARE")
                    cursor.execute("INSERT INTO sigtec_2pc.registro_local (gid, operacion, resultado) VALUES (%s, %s, %s)",
                                   (gid, operacion, Json(resultados[nodo])))
                    cursor.execute("PREPARE TRANSACTION %s", (gid,))
                preparados.append(nodo)
                self.participante(gid, nodo, "preparado")
                self.evento(gid, nodo, "PREPARE TRANSACTION → voto SÍ")
        except Exception as error:  # cualquier fallo de fase 1 es un voto NO
            motivo = f"{actual}: {describir(error)}"
            self.evento(gid, actual, f"voto NO → {describir(error)}")
            try:
                self.participante(gid, actual, "error", describir(error))
            except self.pg.Error:
                pass
            self.abortar(gid, conexiones, preparados, motivo)
            raise TransaccionAbortada(gid, motivo) from None

        self.simular("antes_decision")
        try:
            filas = self.bitacora("""UPDATE sigtec_2pc.transacciones SET estado = 'confirmada', decidida_en = clock_timestamp(),
                                     detalle = detalle || %s WHERE gid = %s AND estado = 'iniciada'""",
                                  (Json({"resultados": resultados}), gid))
        except self.pg.Error as error:
            estado = self.estado_registrado(gid)
            if estado is None:
                self.cerrar_todas(conexiones)
                raise EstadoIncierto(f"No se pudo leer la decisión de {gid} ({describir(error)}). "
                                     "Las ramas quedan preparadas; ejecutar 'recuperar' cuando el central responda.") from None
            filas = 1 if estado == "confirmada" else 0
        if filas != 1:  # la recuperación la abortó por inactividad
            self.abortar(gid, conexiones, preparados, "la recuperación abortó la transacción antes de la decisión")
            raise TransaccionAbortada(gid, "abortada por la recuperación antes de la decisión")
        self.evento(gid, None, "decisión global COMMIT registrada (punto de no retorno); comienza la fase 2")
        self.simular("despues_decision")

        pendientes = []
        for posicion, nodo in enumerate(preparados):
            try:
                self.confirmar_rama(conexiones, nodo, gid)
                self.participante(gid, nodo, "confirmado")
                self.evento(gid, nodo, "COMMIT PREPARED")
            except self.pg.Error as error:
                pendientes.append(nodo)
                self.participante(gid, nodo, "preparado", describir(error))
                self.evento(gid, nodo, f"COMMIT PREPARED pendiente → {describir(error)}")
            if posicion == 0:
                self.simular("durante_confirmacion")
        self.cerrar_todas(conexiones)
        if pendientes:
            self.salida(f"Decisión COMMIT registrada; ramas pendientes en {', '.join(pendientes)}. Ejecutar 'recuperar'.")
            return {"gid": gid, "estado": "confirmada", "pendientes": pendientes, "resultados": resultados}
        self.bitacora("UPDATE sigtec_2pc.transacciones SET estado = 'completada', finalizada_en = clock_timestamp() WHERE gid = %s", (gid,))
        self.evento(gid, None, "transacción completada en todos los participantes")
        return {"gid": gid, "estado": "completada", "pendientes": [], "resultados": resultados}

    def confirmar_rama(self, conexiones, nodo, gid):
        conexion = conexiones.get(nodo)
        try:
            with conexion.cursor() as cursor:
                cursor.execute("COMMIT PREPARED %s", (gid,))
        except (self.pg.InterfaceError, self.pg.OperationalError):
            # La sesión se perdió (p. ej. el nodo se reinició): la transacción preparada sobrevive.
            conexiones[nodo] = self.conectar(nodo)
            conexiones[nodo].autocommit = True
            with conexiones[nodo].cursor() as cursor:
                cursor.execute("COMMIT PREPARED %s", (gid,))

    def estado_registrado(self, gid):
        try:
            self.log.close()
            self.log = self.conectar("central")
            self.log.autocommit = True
            filas = self.bitacora("SELECT estado FROM sigtec_2pc.transacciones WHERE gid = %s", (gid,))
            return filas[0][0] if filas else None
        except self.pg.Error:
            return None

    def abortar(self, gid, conexiones, preparados, motivo):
        sin_resolver = []
        for nodo, conexion in conexiones.items():
            try:
                with conexion.cursor() as cursor:
                    if nodo in preparados:
                        cursor.execute("ROLLBACK PREPARED %s", (gid,))
                        self.participante(gid, nodo, "revertido")
                        self.evento(gid, nodo, "ROLLBACK PREPARED")
                    else:
                        cursor.execute("ROLLBACK")
                        self.evento(gid, nodo, "ROLLBACK de la rama sin preparar")
            except self.pg.Error as error:
                if nodo in preparados:
                    sin_resolver.append(nodo)
                    self.evento(gid, nodo, f"ROLLBACK PREPARED pendiente → {describir(error)}")
        self.cerrar_todas(conexiones)
        try:
            self.bitacora("""UPDATE sigtec_2pc.transacciones SET estado = 'abortada', motivo = %s,
                             decidida_en = coalesce(decidida_en, clock_timestamp()),
                             finalizada_en = CASE WHEN %s THEN clock_timestamp() END
                             WHERE gid = %s AND estado IN ('iniciada', 'abortada')""", (motivo, not sin_resolver, gid))
            self.bitacora("""UPDATE sigtec_2pc.participantes SET estado = 'revertido', actualizado_en = clock_timestamp()
                             WHERE gid = %s AND estado = 'pendiente'""", (gid,))
            self.evento(gid, None, "decisión global ROLLBACK")
        except self.pg.Error:
            pass  # sin decisión registrada, la recuperación aplica abort presunto

    @staticmethod
    def cerrar_todas(conexiones):
        for conexion in conexiones.values():
            try:
                conexion.close()
            except Exception:
                pass

    # -- recuperación
    def preparadas(self):
        encontradas, inaccesibles = {}, []
        for nodo in CAMPUS:
            try:
                # psycopg2 >= 2.9: `with conexion` abre un bloque transaccional; se usa closing().
                with closing(self.conectar(nodo)) as conexion:
                    conexion.autocommit = True
                    with conexion.cursor() as cursor:
                        cursor.execute(r"""SELECT gid, extract(epoch FROM now() - prepared)::float FROM pg_prepared_xacts
                                           WHERE database = current_database() AND gid LIKE 'sigtec2pc\_%' ORDER BY prepared""")
                        encontradas[nodo] = dict(cursor.fetchall())
            except self.pg.OperationalError:
                inaccesibles.append(nodo)
        return encontradas, inaccesibles

    def resolver_rama(self, nodo, gid, comando):
        with closing(self.conectar(nodo)) as conexion:
            conexion.autocommit = True  # COMMIT/ROLLBACK PREPARED no admiten un bloque transaccional
            with conexion.cursor() as cursor:
                cursor.execute(f"{comando} PREPARED %s", (gid,))

    def rama_aplicada(self, nodo, gid):
        with closing(self.conectar(nodo)) as conexion:
            conexion.autocommit = True
            with conexion.cursor() as cursor:
                cursor.execute("SELECT 1 FROM sigtec_2pc.registro_local WHERE gid = %s", (gid,))
                return cursor.fetchone() is not None

    def recuperar(self, gracia=30.0, forzar=False):
        acciones = []

        def anotar(gid, nodo, texto):
            acciones.append({"gid": gid, "nodo": nodo, "accion": texto})
            self.evento(gid, nodo, f"recuperación: {texto}")

        preparadas, inaccesibles = self.preparadas()
        for nodo in inaccesibles:
            self.salida(f"  [{nodo}] no disponible; sus ramas se resolverán en otra ejecución")
        # 1. Abort presunto: transacciones sin decisión cuyo coordinador ya no está activo.
        limite = 0 if forzar else gracia
        for (gid,) in self.bitacora("""SELECT gid FROM sigtec_2pc.transacciones WHERE estado = 'iniciada'
                                       AND clock_timestamp() - creada_en > make_interval(secs => %s)""", (limite,)):
            if self.bitacora("""UPDATE sigtec_2pc.transacciones SET estado = 'abortada', decidida_en = clock_timestamp(),
                                motivo = 'abort presunto: el coordinador no registró la decisión'
                                WHERE gid = %s AND estado = 'iniciada'""", (gid,)):
                anotar(gid, None, "sin decisión registrada → abort presunto")
        # 2. Resolver cada rama preparada según la bitácora.
        todos = sorted({gid for gids in preparadas.values() for gid in gids})
        estados = dict(self.bitacora("SELECT gid, estado FROM sigtec_2pc.transacciones WHERE gid = ANY(%s)", (todos,))) if todos else {}
        for nodo, gids in preparadas.items():
            for gid, edad in gids.items():
                estado = estados.get(gid)
                if estado in ("confirmada", "completada", "revision"):
                    self.resolver_rama(nodo, gid, "COMMIT")
                    self.participante(gid, nodo, "confirmado")
                    anotar(gid, nodo, "decisión COMMIT registrada → COMMIT PREPARED")
                elif estado == "abortada" or (estado is None and (forzar or edad > gracia)):
                    self.resolver_rama(nodo, gid, "ROLLBACK")
                    if estado:
                        self.participante(gid, nodo, "revertido")
                    anotar(gid, nodo, "decisión ROLLBACK" + (" registrada" if estado else " presunta (gid sin bitácora)")
                           + " → ROLLBACK PREPARED")
                else:
                    self.salida(f"  [{nodo}] {gid} sigue en curso; no se modifica")
        # 3. Cerrar las transacciones decididas cuyas ramas ya no están preparadas.
        preparadas, inaccesibles = self.preparadas()
        for gid, estado in self.bitacora("""SELECT gid, estado FROM sigtec_2pc.transacciones
                                            WHERE estado IN ('confirmada', 'abortada') AND finalizada_en IS NULL ORDER BY creada_en"""):
            abiertas, perdidas = [], []
            for nodo, estado_rama in self.bitacora("SELECT nodo, estado FROM sigtec_2pc.participantes WHERE gid = %s ORDER BY orden", (gid,)):
                if nodo in inaccesibles or gid in preparadas.get(nodo, {}):
                    abiertas.append(nodo)
                elif estado == "confirmada" and estado_rama != "confirmado":
                    if self.rama_aplicada(nodo, gid):
                        self.participante(gid, nodo, "confirmado")
                        anotar(gid, nodo, "rama confirmada según el registro local")
                    else:
                        self.participante(gid, nodo, "perdido", "sin transacción preparada ni registro local")
                        perdidas.append(nodo)
                elif estado == "abortada" and estado_rama in ("pendiente", "preparado"):
                    self.participante(gid, nodo, "revertido")
            if abiertas:
                continue
            if perdidas:
                self.bitacora("""UPDATE sigtec_2pc.transacciones SET estado = 'revision', finalizada_en = clock_timestamp(),
                                 motivo = %s WHERE gid = %s""", (f"rama perdida en {', '.join(perdidas)}; revisar con el respaldo", gid))
                anotar(gid, None, f"COMMIT sin evidencia en {', '.join(perdidas)} → revisión manual")
            else:
                final = "completada" if estado == "confirmada" else "abortada"
                self.bitacora("UPDATE sigtec_2pc.transacciones SET estado = %s, finalizada_en = clock_timestamp() WHERE gid = %s", (final, gid))
                anotar(gid, None, f"todas las ramas resueltas → {final}")
        if not acciones:
            self.salida("  No hay transacciones distribuidas pendientes.")
        return {"acciones": acciones, "inaccesibles": inaccesibles}

    def estado(self, limite=15):
        preparadas, inaccesibles = self.preparadas()
        self.salida("Transacciones preparadas en los participantes:")
        for nodo in CAMPUS:
            if nodo in inaccesibles:
                self.salida(f"  {nodo:10} no disponible")
            else:
                gids = preparadas.get(nodo, {})
                self.salida(f"  {nodo:10} {len(gids)}" + "".join(f"\n      {g} ({e:.0f} s)" for g, e in gids.items()))
        self.salida(f"Bitácora del coordinador (últimas {limite}):")
        for gid, operacion, estado, participantes, motivo in self.bitacora(
                """SELECT gid, operacion, estado, participantes, motivo FROM sigtec_2pc.resumen
                   ORDER BY creada_en DESC LIMIT %s""", (limite,)):
            self.salida(f"  {gid}  {operacion:8} {estado:10} {participantes}" + (f"  · {motivo}" if motivo else ""))
        return preparadas


# ---------------------------------------------------------------- CLI

def main(argv=None):
    parser = argparse.ArgumentParser(description="Coordinador 2PC de SIG-TEC (nodo central)")
    acciones = parser.add_subparsers(dest="accion", required=True)
    acciones.add_parser("instalar", help="Instala bitácora, registros locales, rol y permisos")
    acciones.add_parser("estado", help="Muestra ramas preparadas y la bitácora")
    recuperar = acciones.add_parser("recuperar", help="Resuelve transacciones preparadas pendientes")
    recuperar.add_argument("--gracia", type=float, default=30.0, help="Segundos antes de abortar una transacción sin decisión")
    recuperar.add_argument("--forzar", action="store_true", help="No esperar la gracia (solo sin coordinadores activos)")
    trasladar = acciones.add_parser("trasladar", help="Traslada un objeto a otro campus de forma atómica")
    trasladar.add_argument("--tema", required=True, choices=TEMAS)
    trasladar.add_argument("--id", required=True, type=int)
    trasladar.add_argument("--destino", required=True, choices=tuple(CAMPUS))
    lote = acciones.add_parser("lote", help="Aplica un lote institucional en varios campus de forma atómica")
    lote.add_argument("archivo")
    for sub in (trasladar, lote):
        sub.add_argument("--fallo", choices=FALLOS, help="Simula un fallo para la demostración")
        sub.add_argument("--solicitante", help="Responsable registrado en la bitácora")
    args = parser.parse_args(argv)

    if args.accion == "instalar":
        instalar()
        return 0
    try:
        if args.accion == "trasladar":
            detalle, ramas = ramas_traslado(args.tema, args.id, args.destino)
            operacion = "traslado"
        elif args.accion == "lote":
            detalle, ramas = ramas_lote(json.loads(Path(args.archivo).read_text(encoding="utf-8")))
            operacion = "lote"
        with Coordinador(fallo=getattr(args, "fallo", None), solicitante=getattr(args, "solicitante", None)) as coordinador:
            if args.accion == "estado":
                coordinador.estado()
            elif args.accion == "recuperar":
                coordinador.recuperar(args.gracia, args.forzar)
            else:
                resultado = coordinador.ejecutar(operacion, detalle, ramas)
                print(json.dumps(resultado, ensure_ascii=False, default=str))
                return 0 if resultado["estado"] == "completada" else 3
    except ErrorOperacion as error:
        print(f"Solicitud rechazada: {error}", file=sys.stderr)
        return 2
    except TransaccionAbortada as error:
        print(str(error), file=sys.stderr)
        return 1
    except EstadoIncierto as error:
        print(str(error), file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
