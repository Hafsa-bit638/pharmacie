"""Slice B, feature 6: the "Confirmed 12 min ago" label.

Usage:
    pip install "psycopg[binary]"
    python confirm/freshness.py              # every pharmacy open now, with its label
    python confirm/freshness.py --recent     # also the 10 latest reports (open AND closed)

The data comes from the view v_open_now (data contract: nobody rewrites "open now").
The view already gives `last_status` and `last_confirmed_at` (latest report of the last
60 minutes, or NULL). This file only turns them into a sentence.

Why the age is computed by the DATABASE (now() - last_confirmed_at) and not by the phone:
a phone with a wrong clock would show "Confirmed 3 hours ago" for a report made a minute ago.
"""

import argparse
import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)

# Open now + how old the latest report is, in whole minutes. Nothing is hidden here:
# the 60-minute rule lives in the view, we only read what it gives us.
OPEN_NOW_QUERY = """
SELECT
    id, name, address, phone, last_status, last_confirmed_at,
    floor(extract(epoch FROM now() - last_confirmed_at) / 60)::int AS minutes_ago
FROM v_open_now
ORDER BY name
"""

# The latest reports, including "closed" ones (those pharmacies are NOT in v_open_now).
# Reads our own table `confirmations`, so it does not redefine "open now".
RECENT_QUERY = """
SELECT
    p.id, p.name, c.status, c.confirmed_at,
    GREATEST(floor(extract(epoch FROM now() - c.confirmed_at) / 60), 0)::int AS minutes_ago
FROM confirmations c
JOIN pharmacies p ON p.id = c.pharmacy_id
ORDER BY c.confirmed_at DESC
LIMIT %(limit)s
"""


# --- The label (pure function, easy to test) ---------------------------------

def freshness_label(status, minutes_ago):
    """Turn (last_status, minutes_ago) into the sentence shown next to a pharmacy.

    - no report in the last 60 min -> "Not confirmed recently, call first"
    - a report                     -> "Confirmed open 12 min ago"
    """
    if status is None or minutes_ago is None:
        return "Not confirmed recently, call first"
    # Reports are never "in the future" (the consumer rejects them), but a tiny negative value
    # can appear if the database clock and the message clock differ by a few seconds.
    minutes_ago = max(minutes_ago, 0)
    when = "just now" if minutes_ago < 1 else f"{minutes_ago} min ago"
    return f"Confirmed {status} {when}"


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--recent", action="store_true", help="also list the latest reports")
    parser.add_argument("--limit", type=int, default=10, help="how many latest reports with --recent")
    args = parser.parse_args()

    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(OPEN_NOW_QUERY).fetchall()
        recent = conn.execute(RECENT_QUERY, {"limit": args.limit}).fetchall() if args.recent else []

    print(f"{len(rows)} pharmacies open now")
    for id_, name, address, phone, status, confirmed_at, minutes_ago in rows:
        print(f"  {id_:>4}  {name:<24} {freshness_label(status, minutes_ago)}")

    if args.recent:
        print(f"\nLatest {len(recent)} reports")
        for id_, name, status, confirmed_at, minutes_ago in recent:
            print(f"  {id_:>4}  {name:<24} reported {status} {max(minutes_ago, 0)} min ago")


if __name__ == "__main__":
    main()
