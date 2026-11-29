"""Escenario destructivo: PITR de un campus con una transacción 2PC en vuelo.

1. Respaldo físico de Limón (pg_basebackup, script de Andrés).
2. Objeto A en Limón (confirmado antes del instante T).
3. Traslado 2PC de M: Limón → Cartago; el coordinador cae después de decidir
   COMMIT, así que en T la rama de Limón está PREPARADA.
4. Instante T. Luego: recuperación 2PC normal, borrado accidental de A y alta de B.
5. PITR de Limón a T y recuperación integral.

Resultado esperado: A existe (se deshizo el borrado), B no existe (posterior a
T) y M no reaparece en Limón: la rama preparada restaurada por el PITR se
confirma según la bitácora, de modo que M existe una sola vez (en Cartago).

Uso: python pruebas/escenario_pitr_2pc.py --confirmar
"""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from coordinador_2pc import Coordinador, ramas_lote, sql_admin  # noqa: E402

NODO = "limon"
MARCA = f"PITR {uuid.uuid4().hex[:6]}"


def py(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def crear(nombre, x):
    detalle, ramas = ramas_lote({"operaciones": [{"campus": NODO, "tema": "puntos_interes", "accion": "insertar",
                                                  "atributos": {"nombre": nombre, "tipo": "prueba"},
                                                  "geom_wkt": f"POINT({606345 + x} 1105789)"}]})
    with Coordinador(salida=lambda *_: None) as coordinador:
        return coordinador.ejecutar("lote", detalle, ramas)["resultados"][NODO]["operaciones"][0]["id"]


def contar(nodo, condicion):
    return int(sql_admin(nodo, f"SELECT count(*) FROM sigtec_qgis.puntos_interes WHERE {condicion};"))


def main():
    if "--confirmar" not in sys.argv:
        raise SystemExit("Escenario destructivo sobre Limón: agregar --confirmar")
    print(f"== 1. Respaldo físico de {NODO}")
    antes = set((ROOT / "respaldos" / NODO).glob("base_*")) if (ROOT / "respaldos" / NODO).exists() else set()
    py(ROOT / "scripts" / "sistema.py", "respaldar", NODO)
    base = sorted(set((ROOT / "respaldos" / NODO).glob("base_*")) - antes)[-1].name

    print("== 2. Objeto A confirmado antes del instante")
    id_a = crear(f"{MARCA} A", 1)
    print("== 3. Traslado 2PC de M con caída del coordinador después de decidir")
    id_m = crear(f"{MARCA} M", 2)
    proceso = subprocess.run([sys.executable, str(ROOT / "scripts" / "coordinador_2pc.py"), "trasladar", "--tema", "puntos_interes",
                              "--id", str(id_m), "--destino", "cartago", "--fallo", "despues_decision"],
                             capture_output=True, text=True, encoding="utf-8")
    gid = next(p for p in proceso.stdout.split() if p.startswith("sigtec2pc_"))
    assert sql_admin(NODO, f"SELECT count(*) FROM pg_prepared_xacts WHERE gid = '{gid}';") == "1"
    time.sleep(2)
    instante = sql_admin(NODO, "SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00';")
    print(f"== 4. Instante T = {instante} (rama {gid} preparada en {NODO})")
    time.sleep(2)
    with Coordinador(salida=lambda *_: None) as coordinador:
        coordinador.recuperar()
    sql_admin(NODO, f"DELETE FROM limon.puntos_interes WHERE id = {id_a};")  # error humano posterior a T
    id_b = crear(f"{MARCA} B", 3)
    sql_admin(NODO, "SELECT pg_switch_wal();")
    objetivo = sql_admin(NODO, "SELECT pg_walfile_name(pg_current_wal_lsn());")
    limite = time.monotonic() + 90
    while sql_admin(NODO, "SELECT coalesce(last_archived_wal, '') FROM pg_stat_archiver;") < objetivo:
        if time.monotonic() > limite:
            raise SystemExit("El WAL posterior a T no se archivó a tiempo")
        sql_admin(NODO, "SELECT pg_switch_wal();")
        time.sleep(1)
    print(f"   A={id_a} borrado, B={id_b} creado y M={id_m} trasladado; WAL archivado")

    print(f"== 5. PITR de {NODO} a T y recuperación integral")
    py(ROOT / "scripts" / "recuperacion_integral.py", "pitr", NODO, base, instante, "--confirmar")

    resultado = {
        "instante": instante, "gid_en_vuelo": gid, "base": base,
        "A_restaurado": contar(NODO, f"id = {id_a}") == 1 and contar("central", f"id = {id_a}") == 1,
        "B_descartado": contar(NODO, f"id = {id_b}") == 0 and contar("central", f"id = {id_b}") == 0,
        "M_no_reaparece_en_limon": contar(NODO, f"id = {id_m}") == 0,
        "M_una_vez_en_cartago": contar("cartago", f"campus_id = 1 AND nombre = '{MARCA} M'") == 1,
        "rama_preparada_resuelta": sql_admin(NODO, f"SELECT count(*) FROM pg_prepared_xacts WHERE gid = '{gid}';") == "0",
        "bitacora": sql_admin("central", f"SELECT estado FROM sigtec_2pc.transacciones WHERE gid = '{gid}';"),
    }
    for nodo, esquema in (("limon", "limon"), ("cartago", "cartago")):
        sql_admin(nodo, f"DELETE FROM {esquema}.puntos_interes WHERE nombre LIKE '{MARCA}%';")
    resultado["correcto"] = all(v for k, v in resultado.items() if isinstance(v, bool)) and resultado["bitacora"] == "completada"
    archivo = ROOT / "docs" / "pitr_limon_verificado.json"
    datos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    datos["escenario_2pc"] = resultado
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    if not resultado["correcto"]:
        raise SystemExit("El escenario PITR + 2PC no cumplió lo esperado")
    print("PITR + 2PC correcto: borrado deshecho, cambio posterior descartado y traslado atómico preservado.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
