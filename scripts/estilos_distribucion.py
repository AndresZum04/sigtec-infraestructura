"""Distribución de `public.layer_styles` sin depender de PyQGIS.

`publicar_estilos.py` (Kay) publica los estilos desde QGIS. Este módulo cubre
dos casos operativos que no deben requerir QGIS:

* `cargar_qml()`: en una instalación sin QGIS (p. ej. Windows con Docker), carga
  en el central los QML institucionales del paquete, con la estructura nativa
  de QGIS para `layer_styles`. Conserva estilos predeterminados existentes.
* `distribuir()`: asegura la publicación dedicada del central, la tabla y la
  suscripción en cada campus, y limpia el slot huérfano que deja un nodo
  reconstruido. Es la pieza de estilos de la recuperación integral.
"""
import argparse
from pathlib import Path
import time

from coordinador_2pc import CAMPUS, literal, sql_admin

ROOT = Path(__file__).resolve().parents[1]
THEMES = ("edificios", "carreteras", "aceras", "parqueos", "zonas_verdes", "puntos_interes", "iluminacion", "accesibilidad")
TIPOS = {"edificios": "Polygon", "parqueos": "Polygon", "zonas_verdes": "Polygon", "puntos_interes": "Point",
         "iluminacion": "Point", "carreteras": "Line", "aceras": "Line", "accesibilidad": "Line"}
USUARIOS = {"cartago": "demo_cartago", "sanjose": "demo_san_jose", "sancarlos": "kay", "alajuela": "demo_alajuela", "limon": "demo_limon"}
# Estructura que crea QGIS 3.44 al guardar el primer estilo en PostgreSQL.
DDL = """CREATE TABLE IF NOT EXISTS public.layer_styles (
    id serial PRIMARY KEY, f_table_catalog varchar, f_table_schema varchar, f_table_name varchar,
    f_geometry_column varchar, stylename text, styleqml xml, stylesld xml, useasdefault boolean,
    description text, owner varchar(63) DEFAULT CURRENT_USER, ui xml,
    update_time timestamp DEFAULT CURRENT_TIMESTAMP, type varchar, r_raster_column varchar);"""


def cargar_qml(salida=print):
    sql_admin("central", DDL)
    existentes = set(sql_admin("central", """SELECT f_table_name FROM public.layer_styles
        WHERE f_table_catalog='sigtec' AND f_table_schema='sigtec_qgis' AND useasdefault;""").splitlines())
    for tema in THEMES:
        if tema in existentes:
            salida(f"central: estilo {tema} existente conservado")
            continue
        qml = (ROOT / "complemento" / "sigtec" / "styles" / f"{tema}.qml").read_text(encoding="utf-8")
        sql_admin("central", f"""INSERT INTO public.layer_styles (f_table_catalog, f_table_schema, f_table_name,
            f_geometry_column, stylename, styleqml, stylesld, useasdefault, description, type)
            VALUES ('sigtec', 'sigtec_qgis', {literal(tema)}, 'geom', {literal(f'SIGTEC_{tema}_v1')},
            XMLPARSE(DOCUMENT {literal(qml)}), NULL, true,
            'Simbología institucional v1; cargada desde el QML del paquete (sin QGIS).', {literal(TIPOS[tema])});""")
        salida(f"central: estilo {tema} cargado desde QML")


def distribuir(nodos=tuple(CAMPUS), salida=print, espera=60):
    if sql_admin("central", "SELECT to_regclass('public.layer_styles') IS NOT NULL;") != "t":
        raise RuntimeError("El central no tiene public.layer_styles. Publicar estilos con QGIS o usar --cargar-qml.")
    if sql_admin("central", "SELECT count(*) FROM pg_publication WHERE pubname='pub_sigtec_qgis_estilos';") == "0":
        sql_admin("central", "CREATE PUBLICATION pub_sigtec_qgis_estilos FOR TABLE public.layer_styles;")
    estructura = None
    for nodo in nodos:
        if sql_admin(nodo, "SELECT to_regclass('public.layer_styles') IS NOT NULL;") == "f":
            estructura = estructura or DDL
            sql_admin(nodo, estructura)
        usuario = USUARIOS[nodo]
        if sql_admin(nodo, f"SELECT count(*) FROM pg_roles WHERE rolname={literal(usuario)};") == "1":
            sql_admin(nodo, f'GRANT SELECT ON public.layer_styles TO "{usuario}";')
        if sql_admin(nodo, "SELECT count(*) FROM pg_subscription WHERE subname='sub_sigtec_qgis_estilos';") != "0":
            continue
        slot = f"sub_sigtec_estilos_{nodo}"
        # Un nodo reconstruido deja en el central el slot de su suscripción anterior.
        sql_admin("central", f"""SELECT pg_drop_replication_slot(slot_name) FROM pg_replication_slots
            WHERE slot_name = {literal(slot)} AND NOT active;""")
        sql_admin(nodo, "TRUNCATE public.layer_styles;")  # la copia de un campus es solo de consulta
        sql_admin(nodo, f"""CREATE SUBSCRIPTION sub_sigtec_qgis_estilos
            CONNECTION 'host=central port=5432 dbname=sigtec user=postgres password=sigtec2026'
            PUBLICATION pub_sigtec_qgis_estilos WITH (slot_name = {literal(slot)});""")
        salida(f"{nodo}: suscripción de estilos creada")
    esperado = sql_admin("central", "SELECT count(*) FROM public.layer_styles;")
    limite = time.monotonic() + espera
    while True:
        conteos = {nodo: sql_admin(nodo, "SELECT count(*) FROM public.layer_styles;") for nodo in nodos}
        if all(valor == esperado for valor in conteos.values()):
            salida(f"Estilos distribuidos a {len(nodos)} campus: {esperado} por nodo")
            return
        if time.monotonic() > limite:
            raise RuntimeError(f"La distribución de estilos no terminó: {conteos}")
        time.sleep(0.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Distribuye layer_styles del central a los campus sin QGIS")
    parser.add_argument("--cargar-qml", action="store_true", help="Carga en el central los QML del paquete si faltan")
    parser.add_argument("nodos", nargs="*", help="Campus a revisar; por defecto los cinco")
    args = parser.parse_args()
    desconocidos = set(args.nodos) - set(CAMPUS)
    if desconocidos:
        parser.error(f"campus desconocidos: {', '.join(sorted(desconocidos))}")
    if args.cargar_qml:
        cargar_qml()
    distribuir(tuple(args.nodos) or tuple(CAMPUS))
