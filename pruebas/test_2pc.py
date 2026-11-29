"""Pruebas reales del coordinador 2PC sobre los seis nodos locales.

Simulan la caída del coordinador con procesos reales que terminan en mitad
del protocolo, reinician y detienen contenedores de campus, y comprueban la
atomicidad, la propiedad por campus, la replicación y la recuperación.
Eliminan sus objetos temporales (marcados «PRUEBA 2PC»). Consumen ids.
"""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import psycopg2  # noqa: E402
from coordinador_2pc import (CAMPUS, ROL, SALIDA_FALLO, Coordinador, ErrorOperacion, TransaccionAbortada,  # noqa: E402
                             endpoint, nuevo_gid, ramas_lote, ramas_traslado, sql_admin, validar_lote)

MARCA = "PRUEBA 2PC"
PUNTOS = {"cartago": (509586, 1089785), "sanjose": (491776, 1098997), "sancarlos": (444009, 1145913),
          "alajuela": (476804, 1107553), "limon": (606345, 1105789)}
CUENTAS = json.loads((ROOT / ".local" / "cuentas_demo.json").read_text(encoding="utf-8"))
USUARIO = {"cartago": "demo_cartago", "sanjose": "demo_san_jose", "sancarlos": "kay", "alajuela": "demo_alajuela", "limon": "demo_limon"}


def silencioso():
    return Coordinador(salida=lambda *_: None)


def punto(nodo, desplazamiento=0):
    x, y = PUNTOS[nodo]
    return f"POINT({x + desplazamiento} {y})"


def crear_punto(nodo, etiqueta):
    detalle, ramas = ramas_lote({"operaciones": [{"campus": nodo, "tema": "puntos_interes", "accion": "insertar",
                                                  "atributos": {"nombre": f"{MARCA} {etiqueta}", "tipo": "prueba"},
                                                  "geom_wkt": punto(nodo, len(etiqueta))}]})
    with silencioso() as coordinador:
        resultado = coordinador.ejecutar("lote", detalle, ramas)
    return resultado["resultados"][nodo]["operaciones"][0]["id"]


def contar(nodo, condicion, args=()):
    consulta = f"SELECT count(*) FROM sigtec_qgis.puntos_interes WHERE {condicion}"
    with closing(psycopg2.connect(**conexion_admin(nodo))) as conexion, conexion.cursor() as cursor:
        cursor.execute(consulta, args)
        return cursor.fetchone()[0]


def conexion_admin(nodo):
    datos = endpoint(nodo)
    return {"host": datos["host"], "port": datos["port"], "dbname": datos["database"], "user": "postgres",
            "password": "sigtec2026", "connect_timeout": 5}


def esperar(nodo, condicion, args, esperado, segundos=40):
    limite = time.monotonic() + segundos
    while True:
        valor = contar(nodo, condicion, args)
        if valor == esperado:
            return
        if time.monotonic() > limite:
            raise AssertionError(f"{nodo}: esperado {esperado}, obtenido {valor} para {condicion} {args}")
        time.sleep(0.25)


def preparadas(nodo):
    return sql_admin(nodo, r"SELECT gid FROM pg_prepared_xacts WHERE gid LIKE 'sigtec2pc\_%' ORDER BY gid;").split()


def bitacora(gid):
    estado = sql_admin("central", f"SELECT estado FROM sigtec_2pc.transacciones WHERE gid = '{gid}';")
    ramas = sql_admin("central", f"SELECT nodo || ':' || estado FROM sigtec_2pc.participantes WHERE gid = '{gid}' ORDER BY orden;")
    return estado, ramas.split()


def cli(*args):
    resultado = subprocess.run([sys.executable, str(ROOT / "scripts" / "coordinador_2pc.py"), *args],
                               capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    gid = next((p for linea in resultado.stdout.splitlines() for p in linea.split() if p.startswith("sigtec2pc_")), None)
    return resultado, gid


def esperar_listo(nodo, segundos=120):
    limite = time.monotonic() + segundos
    while subprocess.run(["docker", "exec", f"sigtec-{nodo}", "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"],
                         capture_output=True).returncode:
        if time.monotonic() > limite:
            raise AssertionError(f"{nodo} no volvió a estar disponible")
        time.sleep(1)


class Pruebas2PC(unittest.TestCase):
    def tearDown(self):
        with silencioso() as coordinador:
            coordinador.recuperar(forzar=True)
        for nodo in CAMPUS:
            self.assertEqual(preparadas(nodo), [], f"{nodo} quedó con ramas preparadas")

    @classmethod
    def tearDownClass(cls):
        for nodo, (_, esquema) in CAMPUS.items():
            # Limpieza en el nodo propietario de cada objeto temporal.
            sql_admin(nodo, f"DELETE FROM {esquema}.puntos_interes WHERE nombre LIKE '{MARCA}%';")
        sql_admin("central", "DELETE FROM sigtec_2pc.transacciones WHERE detalle->>'prueba' = 'revision';")

    def test_01_instalacion_y_privilegios_minimos(self):
        for nodo in ("central", *CAMPUS):
            self.assertEqual(sql_admin(nodo, f"SELECT count(*) FROM pg_roles WHERE rolname = '{ROL}';"), "1", nodo)
        self.assertEqual(sql_admin("central", "SELECT count(*) FROM pg_tables WHERE schemaname = 'sigtec_2pc';"), "3")
        for nodo, (_, propio) in CAMPUS.items():
            self.assertGreaterEqual(int(sql_admin(nodo, "SHOW max_prepared_transactions;")), 1)
            self.assertEqual(sql_admin(nodo, "SELECT to_regclass('sigtec_2pc.registro_local') IS NOT NULL;"), "t")
            for _, ajeno in CAMPUS.values():
                permiso = sql_admin(nodo, f"SELECT has_table_privilege('{ROL}', '{ajeno}.edificios', 'INSERT');")
                self.assertEqual(permiso, "t" if ajeno == propio else "f", f"{nodo}/{ajeno}")

    def test_02_traslado_completo_y_replicado(self):
        origen_id = crear_punto("sanjose", f"traslado {uuid.uuid4().hex[:6]}")
        antes = sql_admin("sanjose", f"SELECT nombre || '|' || ST_AsText(geom) FROM san_jose.puntos_interes WHERE id = {origen_id};")
        detalle, ramas = ramas_traslado("puntos_interes", origen_id, "limon")
        with silencioso() as coordinador:
            resultado = coordinador.ejecutar("traslado", detalle, ramas)
        nuevo_id = resultado["resultados"]["limon"]["id"]
        self.assertEqual(resultado["estado"], "completada")
        self.assertTrue(5_000_001 <= nuevo_id <= 5_999_999)
        self.assertEqual(bitacora(resultado["gid"]), ("completada", ["sanjose:confirmado", "limon:confirmado"]))
        for nodo in ("sanjose", "limon"):
            self.assertEqual(sql_admin(nodo, f"SELECT count(*) FROM sigtec_2pc.registro_local WHERE gid = '{resultado['gid']}';"), "1")
        # Escritura en el esquema propietario y difusión por la replicación de Andrés.
        for nodo in ("central", "sancarlos", "sanjose", "limon"):
            esperar(nodo, "id = %s", (origen_id,), 0)
            esperar(nodo, "id = %s AND campus_id = 5", (nuevo_id,), 1)
        despues = sql_admin("limon", f"SELECT nombre || '|' || ST_AsText(geom) FROM limon.puntos_interes WHERE id = {nuevo_id};")
        self.assertEqual(despues, antes)  # mismos atributos y geometría, nuevo dueño e id

    def test_03_lote_es_atomico_si_un_campus_vota_no(self):
        etiqueta = f"{MARCA} lote {uuid.uuid4().hex[:6]}"
        lote = {"operaciones": [
            {"campus": "cartago", "tema": "puntos_interes", "accion": "insertar", "atributos": {"nombre": etiqueta},
             "geom_wkt": punto("cartago")},
            {"campus": "alajuela", "tema": "edificios", "accion": "insertar", "atributos": {"nombre": etiqueta, "pisos": 2},
             "geom_wkt": "POLYGON((476804 1107553,476824 1107573,476824 1107553,476804 1107573,476804 1107553))"}]}
        detalle, ramas = ramas_lote(lote)
        with silencioso() as coordinador, self.assertRaises(TransaccionAbortada) as error:
            coordinador.ejecutar("lote", detalle, ramas)
        self.assertIn("23514", error.exception.motivo)  # geometría inválida rechazada por el disparador
        self.assertEqual(bitacora(error.exception.gid), ("abortada", ["cartago:revertido", "alajuela:error"]))
        self.assertEqual(contar("cartago", "nombre = %s", (etiqueta,)), 0)
        self.assertEqual(preparadas("cartago"), [])

    def test_04_propiedad_y_validacion_antes_de_iniciar(self):
        with self.assertRaisesRegex(ErrorOperacion, "pertenece a cartago"):
            validar_lote({"operaciones": [{"campus": "sanjose", "tema": "edificios", "accion": "eliminar", "id": 1000001}]})
        with self.assertRaisesRegex(ErrorOperacion, "ya pertenece"):
            ramas_traslado("edificios", 3000001, "sancarlos")
        with self.assertRaisesRegex(ErrorOperacion, "no editables"):
            validar_lote({"operaciones": [{"campus": "limon", "tema": "edificios", "accion": "insertar",
                                           "atributos": {"campus_id": 1}, "geom_wkt": "POINT(0 0)"}]})
        with self.assertRaisesRegex(ErrorOperacion, "Tema desconocido"):
            ramas_traslado("aulas", 1000001, "limon")

    def test_05_caida_antes_de_decidir_bloquea_y_recupera_con_abort_presunto(self):
        origen_id = crear_punto("sancarlos", f"en duda {uuid.uuid4().hex[:6]}")
        proceso, gid = cli("trasladar", "--tema", "puntos_interes", "--id", str(origen_id), "--destino", "alajuela",
                           "--fallo", "antes_decision")
        self.assertEqual(proceso.returncode, SALIDA_FALLO, proceso.stderr)
        self.assertEqual(preparadas("sancarlos"), [gid])
        self.assertEqual(preparadas("alajuela"), [gid])
        self.assertEqual(bitacora(gid)[0], "iniciada")
        # La rama preparada conserva el bloqueo del objeto: la edición local espera y falla.
        datos = endpoint("sancarlos")
        with closing(psycopg2.connect(host=datos["host"], port=datos["port"], dbname="sigtec", user="kay",
                                      password=CUENTAS["kay"], options="-c lock_timeout=1000")) as conexion:
            with self.assertRaises(psycopg2.errors.LockNotAvailable), conexion.cursor() as cursor:
                cursor.execute("UPDATE sigtec_qgis.puntos_interes SET tipo = 'x' WHERE id = %s", (origen_id,))
        # Una recuperación con período de gracia no interfiere con un coordinador que podría seguir activo.
        with silencioso() as coordinador:
            coordinador.recuperar(gracia=3600)
        self.assertEqual(preparadas("sancarlos"), [gid])
        with silencioso() as coordinador:
            coordinador.recuperar(gracia=0)
        self.assertEqual(bitacora(gid), ("abortada", ["sancarlos:revertido", "alajuela:revertido"]))
        self.assertEqual(contar("sancarlos", "id = %s", (origen_id,)), 1)
        self.assertEqual(contar("alajuela", "campus_id = 4 AND nombre LIKE %s", (f"{MARCA} en duda%",)), 0)

    def test_06_caida_tras_decidir_y_reinicio_del_participante(self):
        origen_id = crear_punto("cartago", f"durable {uuid.uuid4().hex[:6]}")
        proceso, gid = cli("trasladar", "--tema", "puntos_interes", "--id", str(origen_id), "--destino", "sanjose",
                           "--fallo", "despues_decision")
        self.assertEqual(proceso.returncode, SALIDA_FALLO, proceso.stderr)
        self.assertEqual(bitacora(gid)[0], "confirmada")
        # PREPARE TRANSACTION es durable: sobrevive al reinicio del servidor del participante.
        subprocess.run(["docker", "restart", "sigtec-sanjose"], check=True, capture_output=True)
        esperar_listo("sanjose")
        self.assertEqual(preparadas("sanjose"), [gid])
        self.assertEqual(preparadas("cartago"), [gid])
        with silencioso() as coordinador:
            coordinador.recuperar()
        self.assertEqual(bitacora(gid), ("completada", ["cartago:confirmado", "sanjose:confirmado"]))
        esperar("central", "id = %s", (origen_id,), 0)
        esperar("central", "campus_id = 2 AND nombre LIKE %s", (f"{MARCA} durable%",), 1)

    def test_07_caida_durante_la_confirmacion(self):
        origen_id = crear_punto("alajuela", f"fase2 {uuid.uuid4().hex[:6]}")
        proceso, gid = cli("trasladar", "--tema", "puntos_interes", "--id", str(origen_id), "--destino", "cartago",
                           "--fallo", "durante_confirmacion")
        self.assertEqual(proceso.returncode, SALIDA_FALLO, proceso.stderr)
        self.assertEqual(preparadas("alajuela"), [])
        self.assertEqual(preparadas("cartago"), [gid])
        with silencioso() as coordinador:
            coordinador.recuperar()
        self.assertEqual(bitacora(gid), ("completada", ["alajuela:confirmado", "cartago:confirmado"]))
        self.assertEqual(contar("alajuela", "id = %s", (origen_id,)), 0)
        self.assertEqual(contar("cartago", "campus_id = 1 AND nombre LIKE %s", (f"{MARCA} fase2%",)), 1)

    def test_08_participante_caido_en_fase_1(self):
        origen_id = crear_punto("limon", f"caido {uuid.uuid4().hex[:6]}")
        subprocess.run(["docker", "stop", "sigtec-sancarlos"], check=True, capture_output=True)
        try:
            detalle, ramas = ramas_traslado("puntos_interes", origen_id, "sancarlos")
            with silencioso() as coordinador, self.assertRaises(TransaccionAbortada) as error:
                coordinador.ejecutar("traslado", detalle, ramas)
            self.assertIn("sancarlos", error.exception.motivo)
            self.assertEqual(bitacora(error.exception.gid)[0], "abortada")
            self.assertEqual(preparadas("limon"), [])
            self.assertEqual(contar("limon", "id = %s", (origen_id,)), 1)
        finally:
            subprocess.run(["docker", "start", "sigtec-sancarlos"], check=True, capture_output=True)
            esperar_listo("sancarlos")

    def test_09_gid_sin_bitacora_se_revierte(self):
        gid = nuevo_gid()
        with Coordinador(salida=lambda *_: None) as coordinador:
            conexion = coordinador.conectar("limon")
            conexion.autocommit = True
            with conexion.cursor() as cursor:
                cursor.execute("BEGIN")
                cursor.execute("INSERT INTO sigtec_2pc.registro_local (gid, operacion) VALUES (%s, 'huerfana')", (gid,))
                cursor.execute("PREPARE TRANSACTION %s", (gid,))
            conexion.close()
            self.assertEqual(preparadas("limon"), [gid])
            coordinador.recuperar(forzar=True)
        self.assertEqual(preparadas("limon"), [])
        self.assertEqual(sql_admin("limon", f"SELECT count(*) FROM sigtec_2pc.registro_local WHERE gid = '{gid}';"), "0")

    def test_10_rama_confirmada_sin_evidencia_pasa_a_revision(self):
        gid = nuevo_gid()
        sql_admin("central", f"""INSERT INTO sigtec_2pc.transacciones (gid, operacion, estado, solicitante, detalle, decidida_en)
                                VALUES ('{gid}', 'lote', 'confirmada', 'prueba', '{{"prueba": "revision"}}', now());
                                INSERT INTO sigtec_2pc.participantes (gid, nodo, orden, estado) VALUES ('{gid}', 'limon', 1, 'preparado');""")
        with silencioso() as coordinador:
            coordinador.recuperar()
        self.assertEqual(bitacora(gid), ("revision", ["limon:perdido"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
