import unittest
from pathlib import Path


class AppsScriptTests(unittest.TestCase):
    def setUp(self):
        self.script_path = Path(__file__).resolve().parents[1] / "google_apps_script.js"
        self.script = self.script_path.read_text(encoding="utf-8")

    def test_do_get_lee_tipo_en_cuarta_columna(self):
        self.assertIn("ultimaFila - 1, 4", self.script)
        self.assertIn("tipo: String(fila[3]", self.script)

    def test_do_post_mapea_ordenes_flexibles(self):
        self.assertIn("function doPost(e)", self.script)
        self.assertIn("procesadas", self.script)
        self.assertIn("items_json", self.script)
        self.assertIn("filasPorOrden", self.script)
        self.assertIn("ANULADA", self.script)

    def test_api_key_validada_en_get_y_post(self):
        self.assertIn("apiAutorizada(payload.api_key)", self.script)
        self.assertIn("apiAutorizada(e.parameter", self.script)
        self.assertIn("CAJA_API_KEY", self.script)


if __name__ == "__main__":
    unittest.main()
