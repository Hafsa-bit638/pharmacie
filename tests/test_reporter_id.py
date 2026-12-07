"""reporter_id travels API -> Kafka message -> consumer validation -> INSERT."""

import json
import unittest
from datetime import datetime, timezone

from backend.features.confirmation_producer import build_message
from confirm.consumer import INSERT_SQL, BadMessage, validate

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def raw(**changes):
    message = {"event_id": "3f2b8c1e-6d1a-4c53-9a39-0b7e4a5d9f10", "pharmacy_id": 3,
               "status": "closed", "confirmed_at": "2026-12-06T11:59:00Z"}
    message.update(changes)
    return json.dumps({k: v for k, v in message.items() if v is not None}).encode()


class ReporterIdTests(unittest.TestCase):
    def test_message_without_reporter_is_unchanged(self):
        self.assertNotIn("reporter_id", build_message(3, "open"))

    def test_message_with_reporter(self):
        self.assertEqual(build_message(3, "open", "device-abc12345")["reporter_id"], "device-abc12345")

    def test_consumer_keeps_a_valid_reporter(self):
        self.assertEqual(validate(raw(reporter_id="device-abc12345"), NOW)["reporter_id"], "device-abc12345")

    def test_consumer_accepts_old_messages_without_reporter(self):
        self.assertIsNone(validate(raw(), NOW)["reporter_id"])

    def test_consumer_rejects_a_malformed_reporter(self):
        for value in ("short", "has space in it", 12345678, "x" * 65, "semi;colon-1234"):
            with self.subTest(value=value), self.assertRaises(BadMessage):
                validate(raw(reporter_id=value), NOW)

    def test_insert_writes_the_reporter(self):
        self.assertIn("reporter_id", INSERT_SQL)
        self.assertIn("%(reporter_id)s", INSERT_SQL)


if __name__ == "__main__":
    unittest.main()
