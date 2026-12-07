"""Slice B, feature 5: confirmations simulator. Produces fake `confirmations` messages.

Usage:
    pip install confluent-kafka "psycopg[binary]"
    python confirm/simulator.py send --pharmacy 3 --status closed   # ONE report (the demo)
    python confirm/simulator.py burst --count 8                     # 8 random reports at once
    python confirm/simulator.py live                                # a report every 3 seconds
    python confirm/simulator.py live --interval 1 --bad-rate 0.2    # faster, with some garbage

Pharmacy ids are read from the database so messages point to pharmacies that exist.
No database at hand? Pass --ids 1,2,3,4,5 instead.

Messages follow docs/data-contract.md: JSON, UTC timestamps ending with Z, a fresh event_id
(UUID) per message, and the pharmacy_id as the Kafka key.
"""

import argparse
import json
import os
import random
import signal
import time
import uuid
from datetime import datetime, timezone

BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)
TOPIC = "confirmations"


# --- Building messages (pure functions, easy to test) ------------------------

def iso_utc(dt):
    """Contract format: ISO 8601 in UTC with a trailing Z, no microseconds."""
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def confirmation_message(pharmacy_id, status, now=None, reporter_id=None):
    message = {
        "event_id": str(uuid.uuid4()),
        "pharmacy_id": pharmacy_id,
        "status": status,
        "confirmed_at": iso_utc(now or datetime.now(timezone.utc)),
    }
    if reporter_id is not None:  # anonymous id: lets the "closed" quorum count different reporters
        message["reporter_id"] = reporter_id
    return message


def random_status(closed_rate):
    return "closed" if random.random() < closed_rate else "open"


def bad_message():
    """Deliberate garbage, to watch the consumer skip it instead of crashing."""
    return random.choice([
        b"this is not json",
        b'{"pharmacy_id": 1}',
        # status is neither "open" nor "closed"
        b'{"event_id": "3f2b8c1e-6d1a-4c53-9a39-0b7e4a5d9f10", "pharmacy_id": 1, '
        b'"status": "maybe", "confirmed_at": "2026-01-01T00:00:00Z"}',
        # event_id is not a UUID
        b'{"event_id": "123", "pharmacy_id": 1, "status": "open", '
        b'"confirmed_at": "2026-01-01T00:00:00Z"}',
        # the pharmacy does not exist
        b'{"event_id": "3f2b8c1e-6d1a-4c53-9a39-0b7e4a5d9f11", "pharmacy_id": 999999, '
        b'"status": "closed", "confirmed_at": "2026-01-01T00:00:00Z"}',
        # confirmed_at is not UTC with a Z
        b'{"event_id": "3f2b8c1e-6d1a-4c53-9a39-0b7e4a5d9f12", "pharmacy_id": 1, '
        b'"status": "open", "confirmed_at": "2026-01-01 00:00:00"}',
    ])


# --- Sending -----------------------------------------------------------------

def on_delivery(err, msg):
    """Called by the producer (from poll/flush) when Kafka confirms or rejects a message."""
    if err is not None:
        print(f"  DELIVERY FAILED key={msg.key()!r}: {err}")
    else:
        print(f"  delivered   key={msg.key().decode()} -> partition {msg.partition()} offset {msg.offset()}")


def send(producer, pharmacy_id, payload):
    # The key decides the partition: same pharmacy -> same partition -> reports stay in order.
    producer.produce(
        TOPIC,
        key=str(pharmacy_id).encode(),
        value=payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8"),
        on_delivery=on_delivery,
    )
    # produce() only queues the message. poll(0) lets the producer run delivery callbacks.
    producer.poll(0)


def load_pharmacy_ids():
    import psycopg
    with psycopg.connect(DATABASE_URL) as conn:
        return [row[0] for row in conn.execute("SELECT id FROM pharmacies ORDER BY id")]


# --- Modes -------------------------------------------------------------------

def send_one(producer, pharmacy_id, status, reporter_id=None):
    """One report: this is the 'send closed, the status changes' demo.

    The "closed" quorum needs DIFFERENT reporters: run it twice with two --reporter values.
    """
    message = confirmation_message(pharmacy_id, status, reporter_id=reporter_id)
    print(f"{status:<6}   pharmacy {pharmacy_id}" + (f"   reporter {reporter_id}" if reporter_id else ""))
    send(producer, pharmacy_id, message)


def burst(producer, ids, count, closed_rate):
    """Send `count` reports for random pharmacies, then exit. Shows a burst being absorbed."""
    for pharmacy_id in random.sample(ids, min(count, len(ids))):
        send_one(producer, pharmacy_id, random_status(closed_rate))


stop = False


def handle_stop(signum, frame):
    global stop
    stop = True


def live(producer, ids, interval, closed_rate, bad_rate):
    """Every `interval` seconds, send one random report, until Ctrl+C."""
    signal.signal(signal.SIGINT, handle_stop)
    print("Live mode. Ctrl+C to stop.")

    while not stop:
        if random.random() < bad_rate:
            print("sending GARBAGE")
            send(producer, random.choice(ids), bad_message())
        else:
            send_one(producer, random.choice(ids), random_status(closed_rate))
        time.sleep(interval)


def main():
    from confluent_kafka import Producer

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=["send", "burst", "live"])
    parser.add_argument("--pharmacy", type=int, help="send: the pharmacy id")
    parser.add_argument("--status", choices=["open", "closed"], help="send: what the user reports")
    parser.add_argument("--reporter", help="send: anonymous reporter id (8-64 letters, digits, - or _), "
                                           "e.g. demo-user-2; two different reporters reach the quorum")
    parser.add_argument("--count", type=int, default=8, help="burst: how many reports")
    parser.add_argument("--interval", type=float, default=3.0, help="live: seconds between messages")
    parser.add_argument("--closed-rate", type=float, default=0.3,
                        help="burst/live: share of 'closed' reports, 0 to 1")
    parser.add_argument("--bad-rate", type=float, default=0.0, help="live: share of garbage messages, 0 to 1")
    parser.add_argument("--ids", help="comma-separated pharmacy ids (skips the database)")
    args = parser.parse_args()

    if args.mode == "send":
        if args.pharmacy is None or args.status is None:
            parser.error("send needs --pharmacy and --status")
        ids = []
    else:
        ids = [int(x) for x in args.ids.split(",")] if args.ids else load_pharmacy_ids()
        if not ids:
            raise SystemExit("No pharmacies found. Did you run the seed?")

    producer = Producer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "acks": "all",  # wait until the broker has stored the message before calling it delivered
    })

    try:
        if args.mode == "send":
            send_one(producer, args.pharmacy, args.status, args.reporter)
        elif args.mode == "burst":
            burst(producer, ids, args.count, args.closed_rate)
        else:
            live(producer, ids, args.interval, args.closed_rate, args.bad_rate)
    finally:
        # flush() blocks until every queued message is delivered. Without it, a script
        # that exits right after produce() can silently lose its last messages.
        remaining = producer.flush(10)
        if remaining:
            print(f"WARNING: {remaining} message(s) were not delivered")


if __name__ == "__main__":
    main()
