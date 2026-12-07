"""Location check of POST /confirmations (geofence + demo switch) with a fake database."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app

REPORTER = "device-abc12345"


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    """Answers the existence query, and the distance query with a fixed distance."""

    def __init__(self, distance_m=42.4, exists=True):
        self.distance_m = distance_m
        self.exists = exists
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.queries.append((query, params))
        if "ST_Distance" in query:
            return FakeResult({"distance_m": self.distance_m} if self.exists else None)
        if "SELECT 1 FROM pharmacies" in query:
            return FakeResult((1,) if self.exists else None)
        raise AssertionError(f"Unexpected SQL: {query}")


class GeofenceTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        env = patch.dict(os.environ, {"DEMO_MODE": "1", "CONFIRM_GEOFENCE_M": "300"})
        env.start()
        self.addCleanup(env.stop)

    def post(self, connection, body):
        with patch("backend.features.confirmations.connect_readonly", return_value=connection), \
             patch("backend.features.confirmations.publish_confirmation") as publish:
            response = self.client.post("/confirmations", json={
                "pharmacy_id": 2, "status": "closed", "reporter_id": REPORTER, **body})
        return response, publish

    def test_demo_mode_without_switch_does_not_check_the_position(self):
        connection = FakeConnection()
        response, publish = self.post(connection, {})
        self.assertEqual(response.status_code, 202)
        self.assertNotIn("verified", response.json())
        self.assertFalse(any("ST_Distance" in query for query, _ in connection.queries))
        publish.assert_called_once()

    def test_switch_on_close_enough_is_verified_and_reports_the_distance(self):
        response, publish = self.post(FakeConnection(distance_m=42.4),
                                      {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 202)
        self.assertEqual((response.json()["verified"], response.json()["distance_m"]), (True, 42))
        publish.assert_called_once()

    def test_switch_on_too_far_is_refused_and_nothing_is_published(self):
        response, publish = self.post(FakeConnection(distance_m=4810.6),
                                      {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 403)
        detail = response.json()["detail"]
        self.assertEqual((detail["code"], detail["distance_m"], detail["radius_m"]), ("too_far", 4811, 300))
        publish.assert_not_called()

    def test_exactly_at_the_radius_is_accepted(self):
        response, _ = self.post(FakeConnection(distance_m=300.0),
                                {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 202)

    def test_switch_on_without_position_is_refused(self):
        response, publish = self.post(FakeConnection(), {"verify_location": True})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "location_required")
        publish.assert_not_called()

    def test_radius_comes_from_the_environment(self):
        with patch.dict(os.environ, {"CONFIRM_GEOFENCE_M": "5000"}):
            response, _ = self.post(FakeConnection(distance_m=4810.6),
                                    {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 202)

    def test_production_mode_always_checks_even_if_the_client_says_no(self):
        with patch.dict(os.environ, {"DEMO_MODE": "0"}):
            missing, _ = self.post(FakeConnection(), {"verify_location": False})
            far, publish = self.post(FakeConnection(distance_m=9000),
                                     {"verify_location": False, "latitude": 33.59, "longitude": -7.63})
            near, _ = self.post(FakeConnection(distance_m=10),
                                {"verify_location": False, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(far.status_code, 403)
        publish.assert_not_called()
        self.assertEqual(near.status_code, 202)

    def test_unknown_pharmacy_is_a_404_even_with_a_position(self):
        response, publish = self.post(FakeConnection(exists=False),
                                      {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 404)
        publish.assert_not_called()

    def test_coordinates_never_reach_kafka(self):
        response, publish = self.post(FakeConnection(),
                                      {"verify_location": True, "latitude": 33.59, "longitude": -7.63})
        self.assertEqual(response.status_code, 202)
        message = publish.call_args.args[0]
        self.assertEqual(message["reporter_id"], REPORTER)
        self.assertFalse({"latitude", "longitude", "distance_m", "verify_location"} & set(message))

    def test_invalid_inputs_are_rejected(self):
        for body in ({"verify_location": "yes"}, {"latitude": 91, "longitude": 0},
                     {"latitude": 0, "longitude": 181}, {"reporter_id": "bad id!"},
                     {"reporter_id": "short"}, {"latitude": "NaN", "longitude": 0}):
            with self.subTest(body=body):
                response, publish = self.post(FakeConnection(), body)
                self.assertEqual(response.status_code, 422)
                publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
