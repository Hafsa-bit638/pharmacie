"""Tests du socle HTTP uniquement, sans Docker, PostgreSQL ni Kafka.

Depuis la racine : python -m unittest discover -s tests -p test_api.py -v
"""

import unittest

from fastapi.testclient import TestClient

from backend.main import app


class ApiTests(unittest.TestCase):
    def test_health(self):
        with TestClient(app) as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_no_other_endpoint(self):
        with TestClient(app) as client:
            for path in ("/", "/docs", "/openapi.json", "/pharmacies"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(path).status_code, 404)


if __name__ == "__main__":
    unittest.main()
