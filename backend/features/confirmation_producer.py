"""Kafka producer for the confirmations API.

The API never writes the report to the database itself: it drops it in the mailbox
(Kafka) and confirm/consumer.py stores it. That is what absorbs the night-time bursts.
"""

import json
import os
import uuid
from datetime import datetime, timezone

from confluent_kafka import KafkaException

BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC = "confirmations"

# How long a tap waits for Kafka to answer. After this the user gets an error and can tap again.
PUBLISH_TIMEOUT_S = 5

_producer = None


class PublishError(Exception):
    """Kafka did not accept the message (down, too slow...)."""


def get_producer():
    """Create the producer once. Creating it does not connect: Kafka may start later."""
    global _producer
    if _producer is None:
        from confluent_kafka import Producer
        _producer = Producer({
            "bootstrap.servers": BOOTSTRAP_SERVERS,
            "acks": "all",  # wait until the broker has stored the message
            # Give up on a message after the same delay we wait for. Without this, a message the
            # user was told "failed" would still be delivered later, and a retry would count twice.
            "message.timeout.ms": PUBLISH_TIMEOUT_S * 1000,
        })
    return _producer


def iso_utc(dt):
    """Contract format: ISO 8601 in UTC with a trailing Z, no microseconds."""
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_message(pharmacy_id, status, reporter_id=None):
    """One report, as the data contract describes it.

    The SERVER stamps event_id and confirmed_at: a phone clock can be wrong, ours cannot.
    reporter_id (optional) is an anonymous per-installation id: it lets the database count
    DIFFERENT reporters for the "closed" quorum. It never contains a name, a phone or a position.
    """
    message = {
        "event_id": str(uuid.uuid4()),
        "pharmacy_id": pharmacy_id,
        "status": status,
        "confirmed_at": iso_utc(datetime.now(timezone.utc)),
    }
    if reporter_id is not None:
        message["reporter_id"] = reporter_id
    return message


def publish_confirmation(message):
    """Send the message and wait until Kafka has stored it. Raises PublishError otherwise."""
    result = {}

    def on_delivery(err, msg):
        result["error"] = err

    try:
        producer = get_producer()
        producer.produce(
            TOPIC,
            key=str(message["pharmacy_id"]).encode(),  # same pharmacy -> same partition -> in order
            value=json.dumps(message).encode("utf-8"),
            on_delivery=on_delivery,
        )
        producer.flush(PUBLISH_TIMEOUT_S)
    except (BufferError, KafkaException):
        raise PublishError("Kafka publish failed") from None

    if "error" not in result:
        raise PublishError("Kafka did not answer in time")
    if result["error"] is not None:
        raise PublishError(str(result["error"]))
