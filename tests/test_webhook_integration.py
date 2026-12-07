import json
import unittest
from pathlib import Path

import requests


class WebhookIntegrationTests(unittest.TestCase):
    def setUp(self):
        config_path = Path(__file__).resolve().parents[1] / "config.json"
        self.config = json.loads(config_path.read_text(encoding="utf-8"))
        self.url = str(self.config.get("webhook_url", "")).strip()
        self.api_key = str(self.config.get("api_key", "")).strip()
        if not self.url:
            self.skipTest("Webhook local no configurado")

    def test_webhook_url_responde_doGet_con_json(self):
        self.assertTrue(self.url.endswith("/exec"))
        response = requests.get(
            self.url,
            params={"api_key": self.api_key},
            timeout=10,
            allow_redirects=True,
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload.get("status"), "ok")
        self.assertIsInstance(payload.get("productos"), list)

    def test_webhook_acepta_post_vacio(self):
        response = requests.post(
            self.url,
            json={"ordenes": [], "api_key": self.api_key},
            timeout=10,
            allow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload.get("status"), "ok")
        self.assertEqual(payload.get("procesadas"), [])


if __name__ == "__main__":
    unittest.main()
