"""Slice A, feature 1: load the real pharmacies of Casablanca from OpenStreetMap.

Usage:
    pip install "psycopg[binary]"
    python load/import_osm.py                 # download from Overpass, then import
    python load/import_osm.py --dry-run       # download and show what WOULD be imported
    python load/import_osm.py --file osm.json # reuse a saved download (no network)

Running it twice is safe: rows are matched on osm_id and updated, not duplicated.
"""

import argparse
from collections import Counter
import json
import math
import os
import sys
import urllib.parse
import urllib.request

# --- Configuration -----------------------------------------------------------

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Bounding box around Casablanca: (south, west, north, east).
# Simple and robust. A more precise alternative is to ask Overpass for the city's
# administrative area, but that needs the right boundary relation to be found first.
BBOX = (33.45, -7.75, 33.68, -7.45)

# Overpass QL, the query language of Overpass.
#   nwr = node + way + relation (a pharmacy can be a point OR a building outline)
#   out center tags = give every object a single point ("center") plus its tags
OVERPASS_QUERY = """
[out:json][timeout:60];
nwr["amenity"="pharmacy"]({s},{w},{n},{e});
out center tags;
""".format(s=BBOX[0], w=BBOX[1], n=BBOX[2], e=BBOX[3])

# Fallbacks, because our table has name and address as NOT NULL but OSM is incomplete.
DEFAULT_NAME = "Pharmacie (sans nom)"
DEFAULT_ADDRESS = "Casablanca"


# --- Step 1: download --------------------------------------------------------

def download():
    """Send the query to Overpass and return the parsed JSON."""
    data = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode()
    request = urllib.request.Request(
        OVERPASS_URL,
        data=data,  # giving data makes this a POST
        headers={"User-Agent": "night-pharmacy-finder-student-project/0.1"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)


# --- Step 2: turn OSM elements into rows -------------------------------------

def build_address(tags):
    """Build a readable address from OSM address tags, or fall back."""
    street = tags.get("addr:street")
    number = tags.get("addr:housenumber")
    area = tags.get("addr:suburb") or tags.get("addr:neighbourhood")
    city = tags.get("addr:city")

    street_part = " ".join(p for p in (number, street) if p)
    parts = [p for p in (street_part, area, city) if p]
    return ", ".join(parts) if parts else DEFAULT_ADDRESS


def parse_element(element):
    """Convert one OSM element to a dict ready for the database.

    Returns None if the element has no usable position.
    """
    tags = element.get("tags", {})

    # Nodes carry lat/lon directly. Ways and relations carry a computed "center".
    if element["type"] == "node":
        lat, lon = element.get("lat"), element.get("lon")
    else:
        center = element.get("center", {})
        lat, lon = center.get("lat"), center.get("lon")

    if lat is None or lon is None:
        return None

    return {
        "osm_id": f"{element['type']}/{element['id']}",
        "name": tags.get("name") or tags.get("name:fr") or DEFAULT_NAME,
        "address": build_address(tags),
        "phone": tags.get("phone") or tags.get("contact:phone"),
        "lat": lat,
        "lon": lon,
    }


def parse_all(payload):
    rows, skipped = [], 0
    for element in payload.get("elements", []):
        row = parse_element(element)
        if row is None:
            skipped += 1
        else:
            rows.append(row)
    return rows, skipped


def parse_demo(payload, bbox, contains=None):
    """Strict, offline demo parsing. Never fabricate a name, address or phone.

    The legacy parser and CLI keep their existing behaviour. `contains` is an
    optional verified commune polygon predicate; bbox order is south,west,north,east.
    """
    if (len(bbox) != 4 or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                and math.isfinite(v) for v in bbox)
            or not -90 <= bbox[0] < bbox[2] <= 90 or not -180 <= bbox[1] < bbox[3] <= 180):
        raise ValueError("Invalid bounding box")
    elements = payload.get("elements") if isinstance(payload, dict) else None
    if not isinstance(elements, list):
        raise ValueError("Expected OSM elements list")
    counts = Counter({key: 0 for key in ("elements", "invalid", "not_pharmacy", "invalid_position", "outside",
                      "excluded_no_name", "duplicate_osm_id", "possible_duplicates_excluded", "accepted",
                      "missing_address", "missing_phone")})
    by_id = {}
    def text(tags, key):
        value = tags.get(key)
        return value.strip() if isinstance(value, str) else ""
    for element in elements:
        counts["elements"] += 1
        if not isinstance(element, dict) or not isinstance(element.get("tags"), dict):
            counts["invalid"] += 1
            continue
        tags = element["tags"]
        if tags.get("amenity") != "pharmacy":
            counts["not_pharmacy"] += 1
            continue
        kind, id_ = element.get("type"), element.get("id")
        if kind not in ("node", "way", "relation") or not isinstance(id_, int) or isinstance(id_, bool) or id_ <= 0:
            counts["invalid"] += 1
            continue
        point = element if kind == "node" else element.get("center", {})
        if not isinstance(point, dict):
            point = {}
        lat, lon = point.get("lat"), point.get("lon")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (lat, lon)):
            counts["invalid_position"] += 1
            continue
        if not (bbox[0] <= lat <= bbox[2] and bbox[1] <= lon <= bbox[3]):
            counts["outside"] += 1
            continue
        if contains is not None and not contains(lon, lat):
            counts["outside"] += 1
            continue
        name = next((text(tags, k) for k in ("name", "name:fr", "name:ar", "name:en") if text(tags, k)), "")
        if not name:
            counts["excluded_no_name"] += 1
            continue
        street = " ".join(filter(None, (text(tags, "addr:housenumber"), text(tags, "addr:street"))))
        address = text(tags, "addr:full") or ", ".join(filter(None, (
            street, text(tags, "addr:suburb") or text(tags, "addr:neighbourhood"), text(tags, "addr:city"))))
        row = {"osm_id": f"{kind}/{id_}", "name": name, "address": address,
               "phone": text(tags, "phone") or text(tags, "contact:phone") or None,
               "lat": lat, "lon": lon}
        if row["osm_id"] in by_id:
            if by_id[row["osm_id"]] != row:
                raise ValueError("Conflicting copies of the same OSM object; import refused")
            counts["duplicate_osm_id"] += 1
        else:
            by_id[row["osm_id"]] = row
    # Conservative candidates, not a claim that all physical duplicates can be found.
    groups = {}
    for row in by_id.values():
        key = (row["name"].casefold(), round(row["lat"], 4), round(row["lon"], 4))
        groups.setdefault(key, []).append(row["osm_id"])
    ambiguous = {id_ for ids in groups.values() if len(ids) > 1 for id_ in ids}
    counts["possible_duplicates_excluded"] = len(ambiguous)
    rows = sorted((r for id_, r in by_id.items() if id_ not in ambiguous), key=lambda r: r["osm_id"])
    counts["accepted"] = len(rows)
    counts["missing_address"] = sum(not r["address"] for r in rows)
    counts["missing_phone"] = sum(r["phone"] is None for r in rows)
    return rows, dict(counts)


def save_demo(rows, conn):
    """Caller supplies its guarded demo connection. Frozen snapshot, no implicit DSN."""
    existing = conn.execute("SELECT osm_id,name,address,phone,ST_Y(geom::geometry),ST_X(geom::geometry) "
                            "FROM pharmacies ORDER BY osm_id").fetchall()
    wanted = sorted((r["osm_id"], r["name"], r["address"], r["phone"], r["lat"], r["lon"]) for r in rows)
    if existing:
        if existing != wanted:
            raise ValueError("Demo snapshot differs: remove/recreate the dedicated demo before changing its population")
        return 0
    if conn.execute("SELECT EXISTS(SELECT 1 FROM duty_rota) OR EXISTS(SELECT 1 FROM confirmations)").fetchone()[0]:
        raise ValueError("Demo was not empty")
    with conn.transaction():
        for row in rows:
            conn.execute(UPSERT_SQL, row)
    return len(rows)


# --- Step 3: write to the database -------------------------------------------

# ST_MakePoint takes (LONGITUDE, latitude): x first, then y. Easy to get backwards!
# ON CONFLICT (osm_id) DO UPDATE is the "upsert": insert, or update if it exists.
# (xmax = 0) is a PostgreSQL trick: true for a fresh insert, false for an update.
UPSERT_SQL = """
INSERT INTO pharmacies (osm_id, name, address, phone, geom)
VALUES (
    %(osm_id)s, %(name)s, %(address)s, %(phone)s,
    ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography
)
ON CONFLICT (osm_id) DO UPDATE SET
    name    = EXCLUDED.name,
    address = EXCLUDED.address,
    phone   = EXCLUDED.phone,
    geom    = EXCLUDED.geom
RETURNING (xmax = 0) AS inserted;
"""


def save(rows):
    import psycopg  # imported here so --dry-run works without it installed

    inserted = updated = 0
    # "with connect" wraps everything in ONE transaction: all rows or none.
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(UPSERT_SQL, row)
                if cur.fetchone()[0]:
                    inserted += 1
                else:
                    updated += 1
    return inserted, updated


# --- Main --------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--file", help="read this saved Overpass JSON instead of downloading")
    parser.add_argument("--save-raw", metavar="PATH", help="also save the raw download to this file")
    parser.add_argument("--dry-run", action="store_true", help="parse and report, do not touch the database")
    parser.add_argument("--demo-preview", action="store_true", help="strict offline report only; --file required")
    parser.add_argument("--bbox", type=float, nargs=4, default=BBOX, metavar=("S", "W", "N", "E"))
    args = parser.parse_args()

    if args.demo_preview:
        if not args.file or args.save_raw:
            parser.error("--demo-preview requires --file and never downloads or writes")
        with open(args.file, encoding="utf-8") as stream:
            _, counts = parse_demo(json.load(stream), args.bbox)
        print(json.dumps(counts, ensure_ascii=False, indent=2))
        return

    if args.file:
        with open(args.file, encoding="utf-8") as f:
            payload = json.load(f)
    else:
        print("Downloading from Overpass...")
        payload = download()
        if args.save_raw:
            with open(args.save_raw, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)

    rows, skipped = parse_all(payload)

    no_name = sum(r["name"] == DEFAULT_NAME for r in rows)
    no_phone = sum(r["phone"] is None for r in rows)
    no_address = sum(r["address"] == DEFAULT_ADDRESS for r in rows)

    print(f"OSM elements parsed : {len(rows)} (skipped without position: {skipped})")
    print(f"  without a name    : {no_name}")
    print(f"  without a phone   : {no_phone}")
    print(f"  without an address: {no_address}")

    if args.dry_run:
        print("Dry run: database not touched.")
        return

    inserted, updated = save(rows)
    print(f"Database: {inserted} inserted, {updated} updated.")


if __name__ == "__main__":
    sys.exit(main())
