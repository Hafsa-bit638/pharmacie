"""Slice B, feature 5: consume the `confirmations` topic and write it to the database.

Usage:
    pip install confluent-kafka "psycopg[binary]"
    python confirm/consumer.py

What it does, per message (see docs/data-contract.md):
    1. decode + validate         -> bad message: log it, skip it, never crash
    2. insert into confirmations -> same event_id twice is harmless (ignored)
    3. commit the Kafka offset   -> ONLY after the database write succeeded

Same pattern as load/consumer.py (Slice A): only the topic, the validation and the SQL change.
"""

import json
import logging
import os
import re
import signal
import time
import uuid
from datetime import datetime, timedelta, timezone

# --- Configuration -----------------------------------------------------------

BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)
TOPIC = "confirmations"
# Own consumer group: it has its own committed offsets, independent from duty-rota-consumer.
GROUP_ID = os.environ.get("GROUP_ID", "confirmations-consumer")

ALLOWED_STATUSES = {"open", "closed"}

# Anonymous per-installation id (optional): 8 to 64 characters among letters, digits, - and _.
# It only serves to count DIFFERENT reporters for the "closed" quorum. (The demo seed rows
# 'seed-a' / 'seed-b' are inserted by SQL, not through Kafka.)
REPORTER_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{8,64}")

# A phone clock can be a little wrong. We accept a small shift, but not a report "from the
# future": a "closed" dated tomorrow would block the pharmacy in v_open_now for a whole day.
MAX_FUTURE = timedelta(minutes=5)

log = logging.getLogger("confirmations-consumer")


def masked_url(url):
    """postgresql://user:secret@host/db -> postgresql://user:***@host/db"""
    return re.sub(r"(://[^:/@]+):[^@]*@", r"\1:***@", url)


# --- Step 1: validation (pure function, no Kafka, no database) ---------------

class BadMessage(Exception):
    """The message breaks the data contract. It will be logged and skipped."""


def parse_utc(value, field):
    """Parse '2026-11-20T19:00:00Z'. The contract demands UTC with a trailing Z."""
    if not isinstance(value, str) or not value.endswith("Z"):
        raise BadMessage(f"{field} must be an ISO 8601 UTC string ending with Z, got {value!r}")
    try:
        # fromisoformat does not accept "Z" on every Python version, so swap it for +00:00.
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError:
        raise BadMessage(f"{field} is not a valid timestamp: {value!r}")


def parse_event_id(value):
    """The contract demands a UUID string."""
    if isinstance(value, str):
        try:
            return uuid.UUID(value)
        except ValueError:
            pass
    raise BadMessage(f"event_id must be a UUID string, got {value!r}")


def validate(raw_value, now=None):
    """Turn the raw bytes of a Kafka message into a clean dict, or raise BadMessage."""
    if raw_value is None:
        raise BadMessage("empty message")

    try:
        data = json.loads(raw_value.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadMessage(f"not valid UTF-8 JSON: {exc}")

    if not isinstance(data, dict):
        raise BadMessage(f"expected a JSON object, got {type(data).__name__}")

    missing = {"event_id", "pharmacy_id", "status", "confirmed_at"} - data.keys()
    if missing:
        raise BadMessage(f"missing fields: {sorted(missing)}")

    event_id = parse_event_id(data["event_id"])

    pharmacy_id = data["pharmacy_id"]
    # bool is a subclass of int in Python, so True would sneak through without this check.
    if not isinstance(pharmacy_id, int) or isinstance(pharmacy_id, bool):
        raise BadMessage(f"pharmacy_id must be an integer, got {pharmacy_id!r}")

    if data["status"] not in ALLOWED_STATUSES:
        raise BadMessage(f"status must be one of {sorted(ALLOWED_STATUSES)}, got {data['status']!r}")

    reporter_id = data.get("reporter_id")
    if reporter_id is not None and not (
        isinstance(reporter_id, str) and REPORTER_ID_PATTERN.fullmatch(reporter_id)
    ):
        raise BadMessage(f"reporter_id must be 8-64 characters among letters, digits, - and _, got {reporter_id!r}")

    confirmed_at = parse_utc(data["confirmed_at"], "confirmed_at")
    now = now or datetime.now(timezone.utc)
    if confirmed_at > now + MAX_FUTURE:
        raise BadMessage(f"confirmed_at is in the future: {data['confirmed_at']!r}")

    return {
        "event_id": event_id,
        "pharmacy_id": pharmacy_id,
        "status": data["status"],
        "confirmed_at": confirmed_at,
        "reporter_id": reporter_id,
    }


# --- Step 2: database write --------------------------------------------------

# The rule from the contract: if event_id already exists, ignore the message.
# Kafka can deliver a message twice; the UNIQUE constraint on event_id makes that harmless.
INSERT_SQL = """
INSERT INTO confirmations (event_id, pharmacy_id, status, confirmed_at, reporter_id)
VALUES (%(event_id)s, %(pharmacy_id)s, %(status)s, %(confirmed_at)s, %(reporter_id)s)
ON CONFLICT (event_id) DO NOTHING
"""


def connect_db():
    import psycopg
    # autocommit: each message is a single statement, so it is its own transaction.
    return psycopg.connect(DATABASE_URL, autocommit=True)


# --- Step 3: the loop --------------------------------------------------------

running = True


def stop(signum, frame):
    global running
    running = False


def handle(msg, conn):
    """Process one message. Returns normally when the message is DONE (written or skipped).

    Raises psycopg.OperationalError when the database is unavailable: that is NOT the
    message's fault, so the caller must retry instead of skipping.
    """
    import psycopg

    where = f"partition={msg.partition()} offset={msg.offset()} key={msg.key()!r}"
    try:
        row = validate(msg.value())
        cur = conn.execute(INSERT_SQL, row)
        if cur.rowcount == 0:
            log.info("ignored %s: event %s was already stored (duplicate)", where, row["event_id"])
        else:
            log.info("stored  %s -> pharmacy %s reported %s at %s",
                     where, row["pharmacy_id"], row["status"], row["confirmed_at"].isoformat())
    except BadMessage as exc:
        log.warning("SKIPPED %s: %s | raw=%r", where, exc, msg.value())
    except psycopg.errors.ForeignKeyViolation:
        # The contract says pharmacy_id must exist. The database enforces it for us,
        # so we do not need a separate SELECT: we just handle the refusal.
        log.warning("SKIPPED %s: pharmacy_id does not exist | raw=%r", where, msg.value())


def main():
    import psycopg
    from confluent_kafka import Consumer, KafkaError

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "group.id": GROUP_ID,
        # Used only when the group has NO committed offset yet (first run, or new group id).
        "auto.offset.reset": "earliest",
        # We commit by hand, after the database write: at-least-once delivery.
        # A crash between write and commit means a replay, which ON CONFLICT DO NOTHING
        # makes harmless.
        "enable.auto.commit": False,
    })
    consumer.subscribe([TOPIC])
    conn = connect_db()
    log.info("Consuming %r as group %r (Ctrl+C to stop)", TOPIC, GROUP_ID)
    log.info("Database: %s | Kafka: %s", masked_url(DATABASE_URL), BOOTSTRAP_SERVERS)

    try:
        while running:
            msg = consumer.poll(1.0)  # wait up to 1 s for a message
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    log.error("Kafka error: %s", msg.error())
                continue

            # Retry the SAME message until the database accepts it or we are told to stop.
            while running:
                try:
                    handle(msg, conn)
                    # Done (stored, duplicate or skipped as bad): move past this message.
                    # Skipped messages are committed too, otherwise a bad message would
                    # be replayed forever after every restart.
                    consumer.commit(message=msg, asynchronous=False)
                    break
                except psycopg.OperationalError as exc:
                    log.error("Database unavailable (%s). Retrying in 3 s, offset NOT committed.", exc)
                    time.sleep(3)
                    try:
                        conn.close()
                        conn = connect_db()
                    except psycopg.OperationalError:
                        pass
    finally:
        log.info("Shutting down.")
        consumer.close()  # leaves the group cleanly so partitions are reassigned quickly
        conn.close()


if __name__ == "__main__":
    main()
