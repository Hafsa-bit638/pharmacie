import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.features.confirmation_producer import PublishError


class FakeResult:
    def __init__(self, *, row=None, rows=None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, pharmacy_exists=True):
        self.pharmacy_exists = pharmacy_exists

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, _params=None):
        if "SELECT 1 FROM pharmacies" in query:
            return FakeResult(row=(1,) if self.pharmacy_exists else None)
        if "FROM v_open_now" in query:
            return FakeResult(rows=[{
                "id": 2, "name": "Pharmacie Test", "address": "Casablanca",
                "phone": None, "last_status": "open", "last_confirmed_at": None,
                "minutes_ago": None,
            }])
        if "FROM confirmations c" in query:
            return FakeResult(rows=[{
                "id": 3, "name": "Pharmacie Test", "status": "closed",
                "confirmed_at": "2026-12-03T19:00:00Z", "minutes_ago": 2,
            }])
        raise AssertionError(f"Unexpected SQL: {query}")


class SliceBApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_existing_health_and_nearest_routes_remain_registered(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/api/pharmacies/nearest").status_code, 422)

    def test_open_now_and_recent_reports_use_shared_api(self):
        with patch("backend.features.confirmations.connect_readonly", return_value=FakeConnection()):
            open_response = self.client.get("/open-now")
            recent_response = self.client.get("/confirmations/recent", params={"limit": 8})
        self.assertEqual(open_response.status_code, 200)
        self.assertEqual(open_response.json()[0]["minutes_ago"], None)
        self.assertEqual(recent_response.status_code, 200)
        self.assertEqual(recent_response.json()[0]["status"], "closed")

    def test_confirmation_is_queued_and_unknown_pharmacy_is_rejected(self):
        with patch("backend.features.confirmations.connect_readonly", return_value=FakeConnection()), \
             patch("backend.features.confirmations.publish_confirmation") as publish:
            response = self.client.post("/confirmations", json={"pharmacy_id": 2, "status": "open"})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "open")
        publish.assert_called_once()

        with patch("backend.features.confirmations.connect_readonly",
                   return_value=FakeConnection(pharmacy_exists=False)), \
             patch("backend.features.confirmations.publish_confirmation") as publish:
            missing = self.client.post("/confirmations", json={"pharmacy_id": 99, "status": "closed"})
        self.assertEqual(missing.status_code, 404)
        publish.assert_not_called()

    def test_confirmation_errors_do_not_expose_kafka_details(self):
        secret = "private-kafka-error"
        with patch("backend.features.confirmations.connect_readonly", return_value=FakeConnection()), \
             patch("backend.features.confirmations.publish_confirmation",
                   side_effect=PublishError(secret)):
            response = self.client.post("/confirmations", json={"pharmacy_id": 2, "status": "closed"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(secret, response.text)

    def test_coverage_endpoint_passes_radius_to_shared_calculation(self):
        expected = {"radius_m": 2000, "open_count": 1}
        with patch("backend.features.coverage.connect_readonly", return_value=FakeConnection()), \
             patch("backend.features.coverage.compute_coverage", return_value=expected) as compute:
            response = self.client.get("/coverage", params={"radius_km": 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        compute.assert_called_once()
        self.assertEqual(compute.call_args.args[1], 2000)

    def test_invalid_confirmation_and_coverage_inputs_are_rejected(self):
        self.assertEqual(self.client.post(
            "/confirmations", json={"pharmacy_id": 1, "status": "maybe"}
        ).status_code, 422)
        self.assertEqual(self.client.post(
            "/confirmations", json={"pharmacy_id": True, "status": "open"}
        ).status_code, 422)
        self.assertEqual(self.client.get("/coverage", params={"radius_km": 50}).status_code, 422)
        self.assertEqual(self.client.get("/coverage", params={"radius_km": "NaN"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
