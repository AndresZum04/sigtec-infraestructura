"""Comprobaciones del coordinador 2PC que no necesitan bases activas (CI)."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import coordinador_2pc as c2pc  # noqa: E402


class FuentesCoordinador(unittest.TestCase):
    def test_gid_cumple_la_restriccion_sql(self):
        central = (ROOT / "integracion/03_2pc_central.sql").read_text(encoding="utf-8")
        patron = re.search(r"gid ~ '([^']+)'", central).group(1)
        for _ in range(20):
            self.assertRegex(c2pc.nuevo_gid(), patron)
        self.assertLessEqual(len(c2pc.nuevo_gid()), 200)  # límite de gid de PREPARE TRANSACTION

    def test_estados_de_python_existen_en_sql(self):
        central = (ROOT / "integracion/03_2pc_central.sql").read_text(encoding="utf-8")
        fuente = (ROOT / "scripts/coordinador_2pc.py").read_text(encoding="utf-8")
        for estado in ("iniciada", "confirmada", "completada", "abortada", "revision"):
            self.assertIn(f"'{estado}'", central)
            self.assertIn(f"'{estado}'", fuente)
        for estado in ("pendiente", "preparado", "confirmado", "revertido", "error", "perdido"):
            self.assertIn(f"'{estado}'", central)

    def test_sql_instalable_sin_operaciones_destructivas(self):
        for nombre in ("03_2pc_central.sql", "04_2pc_participante.sql"):
            texto = (ROOT / "integracion" / nombre).read_text(encoding="utf-8").upper()
            for prohibido in ("DROP ", "TRUNCATE", "DELETE FROM"):
                self.assertNotIn(prohibido, texto, nombre)
            self.assertIn("IF NOT EXISTS", texto)

    def test_rangos_de_id_por_campus(self):
        self.assertEqual(c2pc.nodo_de_id(1000001), "cartago")
        self.assertEqual(c2pc.nodo_de_id(3999999), "sancarlos")
        self.assertEqual(c2pc.nodo_de_id(5000001), "limon")
        for invalido in (999999, 3000000, 6000001):
            with self.assertRaises(c2pc.ErrorOperacion):
                c2pc.nodo_de_id(invalido)

    def test_columnas_automaticas_no_son_editables(self):
        for tema in c2pc.TEMAS:
            columnas = c2pc.columnas_editables(tema)
            self.assertFalse(set(columnas) & set(c2pc.AUTOMATICAS), tema)
            self.assertTrue(columnas, tema)

    def test_lote_respeta_la_propiedad_por_campus(self):
        with self.assertRaisesRegex(c2pc.ErrorOperacion, "pertenece a cartago"):
            c2pc.validar_lote({"operaciones": [{"campus": "limon", "tema": "edificios", "accion": "actualizar",
                                                "id": 1000005, "atributos": {"nombre": "x"}}]})
        with self.assertRaisesRegex(c2pc.ErrorOperacion, "lo asigna la secuencia"):
            c2pc.validar_lote({"operaciones": [{"campus": "limon", "tema": "iluminacion", "accion": "insertar",
                                                "id": 5000009, "geom_wkt": "POINT(0 0)"}]})
        with self.assertRaisesRegex(c2pc.ErrorOperacion, "no vacía"):
            c2pc.validar_lote({"operaciones": []})
        valido = c2pc.validar_lote({"operaciones": [{"campus": "limon", "tema": "iluminacion", "accion": "eliminar", "id": 5000009}]})
        self.assertEqual(valido[0]["campus"], "limon")

    def test_ejemplo_de_lote_es_valido(self):
        import json
        lote = json.loads((ROOT / "integracion/ejemplos/lote_accesibilidad.json").read_text(encoding="utf-8"))
        operaciones = c2pc.validar_lote(lote)
        self.assertEqual({op["campus"] for op in operaciones}, set(c2pc.CAMPUS))

    def test_fallos_simulados_documentados(self):
        documento = (ROOT / "docs/TRANSACCIONES_2PC.md").read_text(encoding="utf-8")
        for fallo in ("antes_decision", "despues_decision", "durante_confirmacion", "participante:"):
            self.assertIn(fallo, documento)


if __name__ == "__main__":
    unittest.main(verbosity=2)
