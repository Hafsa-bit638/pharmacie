"""Zones à renforcer: which pharmacies should be put on duty to cover the most uncovered area?

Usage:
    python zones/reinforce.py                    # the 3 best pharmacies to add, at 3 km
    python zones/reinforce.py --count 5 --radius-km 2

Greedy "maximum coverage" heuristic, all spatial work done by PostGIS:
    1. uncovered = study area − union of the circles around the pharmacies on duty (v_open_now)
    2. candidates = pharmacies that are NOT open now
    3. pick the candidate whose circle covers the largest part of `uncovered`
       (ST_Area of ST_Intersection), remove that circle from `uncovered`, repeat
A greedy choice is not always the mathematical optimum, but it is simple, fast and guaranteed to
reach at least ~63% of the best possible gain (classic result for maximum coverage).
"""

import argparse
import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)
DEFAULT_RADIUS_M = 3000
DEFAULT_COUNT = 3
MAX_COUNT = 5
# A recommendation that adds less than this share of the study area is not worth listing.
MIN_GAIN_PCT = 0.1

UNCOVERED_SQL = """
WITH
area AS (
    SELECT ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry) AS geom FROM pharmacies
),
open_zone AS (
    SELECT COALESCE(ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry),
                    ST_GeomFromText('GEOMETRYCOLLECTION EMPTY', 4326)) AS geom
    FROM v_open_now
)
SELECT
    ST_Area(a.geom::geography)                           AS area_m2,
    ST_Area(ST_Intersection(a.geom, o.geom)::geography)  AS covered_m2,
    ST_AsEWKB(ST_Difference(a.geom, o.geom))             AS uncovered
FROM area a CROSS JOIN open_zone o
"""

# {district} is a trusted fixed fragment (never user input): the district column only exists
# when the `districts` table does.
BEST_SQL = """
WITH
u AS (SELECT ST_GeomFromEWKB(%(uncovered)s) AS g),
scored AS (
    SELECT p.id, p.name, p.address, p.geom,
           ST_Area(ST_Intersection(ST_Buffer(p.geom, %(radius)s::float8)::geometry, u.g)::geography) AS gain_m2
    FROM pharmacies p CROSS JOIN u
    WHERE p.id NOT IN (SELECT id FROM v_open_now)
      AND p.id <> ALL(%(excluded)s::int[])
      AND ST_DWithin(p.geom, u.g::geography, %(radius)s::float8)
),
best AS (
    SELECT * FROM scored WHERE gain_m2 > 0 ORDER BY gain_m2 DESC, id LIMIT 1
)
SELECT b.id, b.name, b.address,
       ST_Y(b.geom::geometry) AS lat,
       ST_X(b.geom::geometry) AS lon,
       b.gain_m2,
       {district} AS district,
       ST_AsEWKB(ST_Difference(u.g, ST_Buffer(b.geom, %(radius)s::float8)::geometry)) AS remaining
FROM best b CROSS JOIN u
"""

DISTRICT_FRAGMENT = "(SELECT d.name FROM districts d WHERE ST_Contains(d.geom, b.geom::geometry) LIMIT 1)"
NO_DISTRICT_FRAGMENT = "NULL::text"

BEST_FIELDS = ("id", "name", "address", "lat", "lon", "gain_m2", "district", "remaining")
UNCOVERED_FIELDS = ("area_m2", "covered_m2", "uncovered")


def _values(row, fields):
    return [row[field] for field in fields] if hasattr(row, "keys") else list(row)


def _first(row):
    """First column of a row, whether the connection returns tuples or dicts."""
    return list(row.values())[0] if hasattr(row, "keys") else row[0]


def compute_reinforcements(conn, radius_m=DEFAULT_RADIUS_M, count=DEFAULT_COUNT):
    """The pharmacies to put on duty first, with the coverage gained by each.

    {
      "radius_m": 3000,
      "current_covered_pct": 62.0,
      "final_covered_pct": 81.4,         # if ALL recommendations were put on duty
      "recommendations": [
        {"rank": 1, "id": 4, "name": "...", "address": "...", "district": "Aïn Chock" | None,
         "lat": 33.54, "lon": -7.59, "gain_pct": 9.3, "covered_pct_after": 71.3}, ...
      ],
    }
    """
    count = max(1, min(int(count), MAX_COUNT))
    area_m2, covered_m2, uncovered = _values(conn.execute(UNCOVERED_SQL, {"radius": radius_m}).fetchone(),
                                             UNCOVERED_FIELDS)
    if not area_m2:
        return {"radius_m": radius_m, "current_covered_pct": 0.0, "final_covered_pct": 0.0,
                "recommendations": []}

    current_pct = min(max(covered_m2 / area_m2, 0.0), 1.0) * 100
    has_districts = bool(_first(conn.execute("SELECT to_regclass('districts') IS NOT NULL").fetchone()))
    best_sql = BEST_SQL.format(district=DISTRICT_FRAGMENT if has_districts else NO_DISTRICT_FRAGMENT)

    recommendations, excluded, covered_pct, remaining = [], [], current_pct, uncovered
    for rank in range(1, count + 1):
        row = conn.execute(best_sql, {"uncovered": remaining, "radius": radius_m,
                                      "excluded": excluded}).fetchone()
        if row is None:
            break
        id_, name, address, lat, lon, gain_m2, district, remaining = _values(row, BEST_FIELDS)
        gain_pct = gain_m2 / area_m2 * 100
        if gain_pct < MIN_GAIN_PCT:
            break
        covered_pct = min(covered_pct + gain_pct, 100.0)
        excluded.append(id_)
        recommendations.append({
            "rank": rank, "id": id_, "name": name, "address": address, "district": district,
            "lat": lat, "lon": lon,
            "gain_pct": round(gain_pct, 1), "covered_pct_after": round(covered_pct, 1),
        })

    return {
        "radius_m": radius_m,
        "current_covered_pct": round(current_pct, 1),
        "final_covered_pct": round(covered_pct, 1),
        "recommendations": recommendations,
    }


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--radius-km", type=float, default=DEFAULT_RADIUS_M / 1000)
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    args = parser.parse_args()

    with psycopg.connect(DATABASE_URL) as conn:
        result = compute_reinforcements(conn, args.radius_km * 1000, args.count)

    print(f"Coverage now: {result['current_covered_pct']}% within {args.radius_km:g} km")
    if not result["recommendations"]:
        print("Nothing to add: no off-duty pharmacy would cover more of the uncovered area.")
    for item in result["recommendations"]:
        where = f" ({item['district']})" if item["district"] else ""
        print(f"  {item['rank']}. {item['name']}{where}: +{item['gain_pct']} points "
              f"-> {item['covered_pct_after']}%")
    print(f"If all were on duty: {result['final_covered_pct']}%")


if __name__ == "__main__":
    main()
