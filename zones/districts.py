"""Coverage per arrondissement: which parts of the city are served tonight, and where it is worst.

Usage:
    python zones/districts.py                 # table sorted from the least covered arrondissement
    python zones/districts.py --radius-km 2

How it works (all in PostGIS):
    study area   = union of the circles around EVERY pharmacy (same definition as zones/coverage_map.py)
    covered      = union of the circles around the pharmacies of v_open_now
    per district = area(district ∩ study area ∩ covered) / area(district ∩ study area)

The district polygons come from the table `districts` (sql/09_districts.sql). By default they are
APPROXIMATE (Voronoi cells around one centre per arrondissement), not the official boundaries:
load the official ones with zones/import_districts.py.
"""

import argparse
import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)
DEFAULT_RADIUS_M = 3000

DISTRICTS_SQL = """
WITH
area AS (
    SELECT ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry) AS geom FROM pharmacies
),
open_zone AS (
    SELECT COALESCE(ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry),
                    ST_GeomFromText('GEOMETRYCOLLECTION EMPTY', 4326)) AS geom
    FROM v_open_now
),
cells AS (
    SELECT d.id, d.name, d.approximate, d.geom, ST_Intersection(d.geom, a.geom) AS served
    FROM districts d CROSS JOIN area a
)
SELECT
    c.id,
    c.name,
    c.approximate,
    ST_Area(c.served::geography)                                   AS area_m2,
    ST_Area(ST_Intersection(c.served, o.geom)::geography)          AS covered_m2,
    (SELECT count(*) FROM v_open_now v WHERE ST_Intersects(v.geom::geometry, c.geom)) AS open_pharmacies,
    (SELECT count(*) FROM pharmacies p WHERE ST_Intersects(p.geom::geometry, c.geom)) AS total_pharmacies
FROM cells c CROSS JOIN open_zone o
ORDER BY c.name
"""

FIELDS = ("id", "name", "approximate", "area_m2", "covered_m2", "open_pharmacies", "total_pharmacies")


def _as_dict(row):
    return {field: row[field] for field in FIELDS} if hasattr(row, "keys") else dict(zip(FIELDS, row))


def compute_districts(conn, radius_m=DEFAULT_RADIUS_M):
    """Coverage of every arrondissement, least covered first.

    {
      "radius_m": 3000,
      "approximate": True,               # polygons are approximations, not official limits
      "districts": [
        {"id": 7, "name": "Aïn Chock", "area_km2": 31.2, "covered_pct": 12.5,
         "open_pharmacies": 1, "total_pharmacies": 3}, ...
      ],
    }
    Arrondissements with no served area at all (no pharmacy within the radius) are left out.
    """
    rows = [_as_dict(row) for row in conn.execute(DISTRICTS_SQL, {"radius": radius_m}).fetchall()]
    districts = []
    for row in rows:
        area = row["area_m2"] or 0.0
        if area <= 0:
            continue
        share = min(max((row["covered_m2"] or 0.0) / area, 0.0), 1.0)  # clamp float noise
        districts.append({
            "id": row["id"],
            "name": row["name"],
            "area_km2": round(area / 1_000_000, 1),
            "covered_pct": round(share * 100, 1),
            "open_pharmacies": int(row["open_pharmacies"]),
            "total_pharmacies": int(row["total_pharmacies"]),
        })
    districts.sort(key=lambda item: (item["covered_pct"], item["name"]))
    return {
        "radius_m": radius_m,
        "approximate": any(row["approximate"] for row in rows) if rows else True,
        "districts": districts,
    }


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--radius-km", type=float, default=DEFAULT_RADIUS_M / 1000)
    args = parser.parse_args()

    with psycopg.connect(DATABASE_URL) as conn:
        result = compute_districts(conn, args.radius_km * 1000)

    note = " (approximate zones)" if result["approximate"] else ""
    print(f"Coverage by arrondissement within {args.radius_km:g} km{note}")
    for item in result["districts"]:
        print(f"  {item['name']:<16} {item['covered_pct']:>5.1f}%   "
              f"{item['open_pharmacies']} open / {item['total_pharmacies']} pharmacies   {item['area_km2']} km²")


if __name__ == "__main__":
    main()
