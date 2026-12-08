import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from database import Database
from sync import SyncService


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def json(self):
        return self.payload


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tempdir.name))
        self.db.upsert_product("Chori", 3500, 160, tipo="Comida")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_sync_marca_ordenes_como_procesadas(self):
        self.db.save_order("Mesa", {"chori": 1}, "Transferencia", None, None)
        service = SyncService(self.db, lambda key: "https://example.test/exec")

        with patch("sync.requests.post", return_value=FakeResponse({"status": "ok", "procesadas": [1]})):
            service.sync_now()

        self.assertEqual(self.db.pending_count(), 0)

    def test_sync_sin_webhook_no_modifica_pendientes(self):
        self.db.save_order("Mesa", {"chori": 1}, "Transferencia", None, None)
        service = SyncService(self.db, lambda key: "")

        service.sync_now()

        self.assertEqual(self.db.pending_count(), 1)

    def test_fetch_products_descarga_catalogo(self):
        service = SyncService(self.db, lambda key: "https://example.test/exec")
        respuesta = {
            "status": "ok",
            "productos": [{
                "clave": "gaseosa_a",
                "nombre": "Gaseosa A",
                "tipo": "Bebida",
                "precio": 2500,
                "stock_inicial": 80,
            }],
        }

        with patch("sync.requests.get", return_value=FakeResponse(respuesta)):
            productos = service.fetch_products()

        self.assertEqual(productos[0]["nombre"], "Gaseosa A")
        self.assertEqual(productos[0]["tipo"], "Bebida")
        self.assertEqual(productos[0]["precio"], 2500)
        self.assertEqual(productos[0]["stock_inicial"], 80)

    def test_configuracion_sincronizacion_predeterminada(self):
        import json
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertIn(config["sync_mode"], ("cada_orden", "cada_tiempo", "cada_ordenes", "manual"))
        self.assertGreaterEqual(config["sync_interval_minutes"], 1)
        self.assertGreaterEqual(config["sync_every_orders"], 1)

    def test_configuracion_local_no_contiene_secretos(self):
        import json
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["webhook_url"], "")
        self.assertEqual(config["api_key"], "")
        self.assertTrue(str(config.get("pin_admin", "")).strip())


if __name__ == "__main__":
    unittest.main()
