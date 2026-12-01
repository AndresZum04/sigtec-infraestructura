"""Recuperación integral de un nodo de campus SIG-TEC.

Coordina los scripts originales de Andrés con todo lo que la replicación
lógica no transporta (DDL, roles, permisos, estilos, objetos locales y 2PC):

  reconstruir <nodo>   Pérdida total del nodo: nuevo volumen, datos propios
                       desde la copia del central (recuperar_nodo.sh de Andrés)
                       y reaplicación integral.
  pitr <nodo> <base> <instante>
                       Recuperación a un instante (restaurar_pitr.sh y
                       resincronizar.sh de Andrés) y reaplicación integral.
  reaplicar <nodo>     Solo reaplicación integral y verificación, p. ej. después
                       de una restauración manual.
  verificar            Comprobación global sin cambios.

La reaplicación integral: espera el nodo, reinstala vistas/disparadores, roles
y permisos de QGIS (integrar_qgis.py), la bitácora/registro 2PC y su rol,
restaura los esquemas locales no replicados desde el último respaldo lógico,
re-suscribe los estilos, resuelve transacciones preparadas según la bitácora
del coordinador y verifica conteos, contrato y suscripciones.

Las acciones destructivas exigen --confirmar. Nunca se ejecutan desde QGIS.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coordinador_2pc import CAMPUS, Coordinador, instalar as instalar_2pc, sql_admin  # noqa: E402
from estilos_distribucion import distribuir as distribuir_estilos  # noqa: E402
from sistema import THEMES, check_cluster, modern_bash  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ESQUEMAS = {nodo: esquema for nodo, (_, esquema) in CAMPUS.items()}
LOCALES = ("sigtec_importacion",)  # esquemas propios del nodo que no se replican
ENV = dict(os.environ, MSYS_NO_PATHCONV="1")


def paso(texto):
    print(f"\n== {texto}", flush=True)


def ejecutar(comando, **kwargs):
    subprocess.run([str(parte) for parte in comando], cwd=ROOT, env=ENV, check=True, **kwargs)


def compose(*args):
    archivos = ["-f", "docker-compose.yml"]
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        archivos += ["-f", "config/compose.macos.yml"]
    ejecutar(["docker", "compose", *archivos, *args])


def bash(script, *args):
    ejecutar([modern_bash(), ROOT / "scripts" / script, *args])


def esperar_nodo(nodo, segundos=180):
    limite = time.monotonic() + segundos
    while subprocess.run(["docker", "exec", f"sigtec-{nodo}", "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres",
                          "-d", "sigtec"], capture_output=True).returncode:
        if time.monotonic() > limite:
            raise RuntimeError(f"{nodo} no aceptó conexiones en {segundos} s")
        time.sleep(1)
    if sql_admin(nodo, "SELECT to_regprocedure('public.campus_local()') IS NOT NULL;") != "t":
        ejecutar(["docker", "exec", f"sigtec-{nodo}", "bash", "/docker-entrypoint-initdb.d/30_nodo.sh"])


def foto(nodo):
    """Conteo e identificadores por esquema y capa, para comparar nodos."""
    partes = [f"SELECT '{e}.{t}' AS k, count(*) AS n, coalesce(sum(id), 0) AS s FROM {e}.{t}"
              for e in ESQUEMAS.values() for t in THEMES]
    filas = sql_admin(nodo, f"SELECT json_object_agg(k, json_build_array(n, s)) FROM ({' UNION ALL '.join(partes)}) x;")
    return json.loads(filas)


def ultimo_dump(nodo):
    listado = subprocess.run(["docker", "exec", f"sigtec-{nodo}", "sh", "-c", "ls -1 /respaldos/logico_sigtec_*.dump 2>/dev/null"],
                             capture_output=True, text=True).stdout.split()
    return sorted(listado)[-1] if listado else None


def restaurar_locales(nodo):
    """Recupera desde el último pg_dump del nodo lo que no llega por replicación."""
    dump = ultimo_dump(nodo)
    if not dump:
        print(f"   {nodo}: sin respaldo lógico previo; los esquemas locales quedan vacíos")
        return []
    contenido = subprocess.run(["docker", "exec", f"sigtec-{nodo}", "pg_restore", "-l", dump],
                               capture_output=True, text=True, encoding="utf-8", check=True).stdout
    restaurados = []
    for esquema in LOCALES:
        if f"SCHEMA - {esquema} " in contenido and sql_admin(nodo, f"SELECT to_regnamespace('{esquema}') IS NULL;") == "t":
            # pg_restore -n restaura los objetos, pero no crea el esquema ni su ACL:
            # se seleccionan del índice del dump todas las entradas del esquema.
            entradas = [linea for linea in contenido.splitlines() if not linea.startswith(";")
                        and f" {esquema} " in linea]
            ejecutar(["docker", "exec", "-i", f"sigtec-{nodo}", "pg_restore", "-U", "postgres", "-d", "sigtec",
                      "--single-transaction", "-L", "/dev/stdin", dump],
                     input="\n".join(entradas) + "\n", text=True, encoding="utf-8")
            restaurados.append(esquema)
    if "TABLE DATA sigtec_2pc registro_local" in contenido and sql_admin(nodo, "SELECT count(*) FROM sigtec_2pc.registro_local;") == "0":
        ejecutar(["docker", "exec", f"sigtec-{nodo}", "pg_restore", "-U", "postgres", "-d", "sigtec", "-a",
                  "-n", "sigtec_2pc", "-t", "registro_local", dump])
        restaurados.append("sigtec_2pc.registro_local")
    # recuperar_nodo.sh ajusta la secuencia a max(id); si se borraron los objetos más
    # recientes eso reutilizaría ids. Se toma el mayor entre el valor actual y el respaldado.
    esquema = ESQUEMAS[nodo]
    secuencia = subprocess.run(["docker", "exec", f"sigtec-{nodo}", "pg_restore", "-f", "-", "-a", "-n", esquema,
                                "-t", "seq_id_global", dump], capture_output=True, text=True, encoding="utf-8").stdout
    respaldado = next((linea.split(",")[1].strip() for linea in secuencia.splitlines() if "setval(" in linea), None)
    if respaldado and respaldado.isdigit():
        valor = sql_admin(nodo, f"""SELECT setval('{esquema}.seq_id_global', greatest({respaldado},
            (SELECT CASE WHEN is_called THEN last_value ELSE last_value - 1 END FROM {esquema}.seq_id_global)));""")
        restaurados.append(f"{esquema}.seq_id_global={valor}")
    print(f"   {nodo}: restaurado desde {dump}: {', '.join(restaurados) or 'nada pendiente'}")
    return restaurados


def esperar_convergencia(nodo, segundos=120):
    """El nodo recuperado y el central deben tener los mismos objetos en los cinco esquemas."""
    limite = time.monotonic() + segundos
    while True:
        central, local = foto("central"), foto(nodo)
        diferencias = sorted(k for k in central if central[k] != local.get(k))
        if not diferencias:
            return central
        if time.monotonic() > limite:
            raise RuntimeError(f"{nodo} no converge con el central en: {', '.join(diferencias)}")
        time.sleep(1)


def verificar(nodo=None):
    from validar_contrato import validate_contract
    if nodo:
        esperar_convergencia(nodo)
    estado = check_cluster(wait=90)
    contrato = validate_contract()
    with Coordinador(salida=lambda *_: None) as coordinador:
        preparadas, inaccesibles = coordinador.preparadas()
        pendientes = coordinador.bitacora("SELECT count(*) FROM sigtec_2pc.transacciones WHERE estado IN ('iniciada', 'confirmada')")[0][0]
        revision = coordinador.bitacora("SELECT count(*) FROM sigtec_2pc.transacciones WHERE estado = 'revision'")[0][0]
    ramas = sum(len(g) for g in preparadas.values())
    if ramas or inaccesibles or pendientes:
        raise RuntimeError(f"2PC sin resolver: ramas preparadas={ramas}, decisiones abiertas={pendientes}, inaccesibles={inaccesibles}")
    print(f"2PC: sin ramas preparadas ni decisiones abiertas; transacciones en revisión manual: {revision}")
    return {"cluster": estado["correcto"], "contrato": contrato["correcto"], "ramas_preparadas": ramas, "revision_2pc": revision}


def reaplicar(nodo, gracia=30.0):
    paso(f"Esperando {nodo}")
    esperar_nodo(nodo)
    paso("Vistas, disparadores, roles y permisos de QGIS (integrar_qgis.py)")
    ejecutar([sys.executable, ROOT / "scripts" / "integrar_qgis.py"])
    paso("Bitácora, registro local y rol del coordinador 2PC")
    instalar_2pc()
    paso("Esquemas locales no replicados desde el último respaldo lógico")
    restaurar_locales(nodo)
    paso("Suscripción de estilos institucionales")
    distribuir_estilos((nodo,))
    paso("Transacciones distribuidas pendientes")
    with Coordinador() as coordinador:
        coordinador.recuperar(gracia)
    paso("Verificación integral")
    return verificar(nodo)


def evidencia(nombre, datos):
    datos["verificado_en_utc"] = datetime.now(timezone.utc).isoformat()
    ruta = ROOT / "docs" / nombre
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Evidencia guardada en docs/{nombre}")


def reconstruir(nodo, simular):
    paso(f"Estado de referencia en el central antes del fallo de {nodo}")
    antes = foto("central")
    print(f"   {sum(v[0] for v in antes.values())} objetos en los cinco esquemas del central")
    if simular:
        paso(f"Falla simulada: se destruye el contenedor y el volumen de datos de {nodo}")
        compose("stop", nodo)
        compose("rm", "-f", nodo)
        ejecutar(["docker", "volume", "rm", f"sigtec_pg_{nodo}"])
    paso(f"Nodo {nodo} nuevo (initdb + capas de Andrés)")
    compose("up", "-d", "--wait", nodo)
    esperar_nodo(nodo)
    paso("Datos propios desde el central y replicación (recuperar_nodo.sh de Andrés)")
    bash("recuperar_nodo.sh", nodo)
    resultado = reaplicar(nodo)
    despues = foto(nodo)
    perdidos = sorted(k for k in antes if antes[k] != despues.get(k))
    if perdidos:
        raise RuntimeError(f"El nodo recuperado difiere del estado previo en: {', '.join(perdidos)}")
    print(f"\nRecuperación integral de {nodo} correcta: {sum(v[0] for v in despues.values())} objetos, idénticos al estado previo.")
    evidencia(f"recuperacion_{nodo}_verificada.json", {"nodo": nodo, "tipo": "reconstruccion", "falla_simulada": simular,
              "objetos_antes": sum(v[0] for v in antes.values()), "objetos_despues": sum(v[0] for v in despues.values()),
              "capas_iguales": not perdidos, **resultado})


def pitr(nodo, base, instante):
    paso(f"PITR de {nodo} a {instante} con {base} (restaurar_pitr.sh de Andrés)")
    bash("restaurar_pitr.sh", nodo, base, instante)
    esperar_nodo(nodo)
    # El PITR restaura como PREPARADAS las ramas 2PC abiertas en el instante.
    # Hay que resolverlas ANTES de resincronizar: CREATE_REPLICATION_SLOT espera a
    # que terminen todas las transacciones en curso, incluidas las preparadas,
    # y la suscripción del central quedaría bloqueada indefinidamente.
    # Sin gracia: la caída del nodo ya cortó la sesión de cualquier coordinador activo.
    paso("Ramas 2PC restauradas por el PITR (antes de crear slots de replicación)")
    with Coordinador() as coordinador:
        coordinador.recuperar(gracia=0)
    paso("Resincronizar la replicación con el estado restaurado (resincronizar.sh de Andrés)")
    bash("resincronizar.sh", nodo)
    resultado = reaplicar(nodo)
    evidencia(f"pitr_{nodo}_verificado.json", {"nodo": nodo, "tipo": "pitr", "instante": instante, "base": base, **resultado})


def main():
    parser = argparse.ArgumentParser(description="Recuperación integral de un nodo SIG-TEC")
    acciones = parser.add_subparsers(dest="accion", required=True)
    r = acciones.add_parser("reconstruir")
    r.add_argument("nodo", choices=tuple(CAMPUS))
    r.add_argument("--simular-perdida", action="store_true", help="Destruye contenedor y volumen antes de recuperar")
    r.add_argument("--confirmar", action="store_true")
    p = acciones.add_parser("pitr")
    p.add_argument("nodo", choices=tuple(CAMPUS))
    p.add_argument("base", help="Carpeta base_XXXX dentro de respaldos/<nodo>/")
    p.add_argument("instante", help="'YYYY-MM-DD HH:MM:SS+00'")
    p.add_argument("--confirmar", action="store_true")
    a = acciones.add_parser("reaplicar")
    a.add_argument("nodo", choices=tuple(CAMPUS))
    a.add_argument("--gracia", type=float, default=30.0)
    acciones.add_parser("verificar")
    args = parser.parse_args()
    if args.accion in ("reconstruir", "pitr") and not args.confirmar:
        parser.error("operación destructiva: agregar --confirmar")
    if args.accion == "reconstruir":
        reconstruir(args.nodo, args.simular_perdida)
    elif args.accion == "pitr":
        pitr(args.nodo, args.base, args.instante)
    elif args.accion == "reaplicar":
        evidencia(f"reaplicacion_{args.nodo}_verificada.json", {"nodo": args.nodo, **reaplicar(args.nodo, args.gracia)})
    else:
        verificar()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Recuperación incompleta: {error}") from None
