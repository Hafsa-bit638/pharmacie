"""Slice B, feature 7: coverage map. Which parts of the city have an on-duty pharmacy within 3 km?

Usage:
    pip install "psycopg[binary]"
    python zones/coverage_map.py                     # the sentence: "38% of the area has no ..."
    python zones/coverage_map.py --radius-km 2       # same, with another radius
    python zones/coverage_map.py --geojson zones.geojson   # also save the zones (open it on geojson.io)

How it works (all in PostGIS, one query):
    green (covered)   = union of the 3 km circles around every pharmacy in v_open_now
    study area        = union of the 3 km circles around EVERY pharmacy we know
                        (= the part of the city where people live; the sea is left out)
    amber (uncovered) = study area minus green

Everything goes through the view v_open_now (data contract: nobody rewrites "open now"),
so a pharmacy reported closed, or whose duty ended, leaves the green zone by itself.
Kafka is not used here: the map asks the database directly.
"""

import argparse
import json
import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)

DEFAULT_RADIUS_M = 3000

# Drawing every tiny corner of a circle is pointless on a phone screen. This removes points
# that are closer than ~30 m (0.0003 degrees) to the outline: much lighter, same look.
SIMPLIFY_DEGREES = 0.0003

# ST_Buffer on a GEOGRAPHY works in metres: a real 3 km circle, wherever we are on Earth.
# ST_Union glues all the circles into one shape (overlaps disappear).
# Areas are measured on the GEOGRAPHY too, so the percentages are real square metres.
# ST_Difference(area, covered) is the amber part; ST_CollectionExtract(..., 3) keeps polygons only.
COVERAGE_SQL = """
WITH
all_zone AS (
    SELECT ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry) AS geom FROM pharmacies
),
open_zone AS (
    SELECT ST_Union(ST_Buffer(geom, %(radius)s::float8)::geometry) AS geom FROM v_open_now
),
zones AS (
    SELECT
        a.geom AS area,
        ST_CollectionExtract(
            COALESCE(o.geom, ST_GeomFromText('GEOMETRYCOLLECTION EMPTY', 4326)), 3
        ) AS covered
    FROM all_zone a, open_zone o
),
split AS (
    SELECT area, covered, ST_CollectionExtract(ST_Difference(area, covered), 3) AS uncovered
    FROM zones
)
SELECT
    (SELECT count(*) FROM v_open_now)                    AS open_count,
    ST_Area(area::geography)                             AS area_m2,
    ST_Area(covered::geography)                          AS covered_m2,
    ST_AsGeoJSON(ST_SimplifyPreserveTopology(covered,   %(simplify)s), 5) AS covered_geojson,
    ST_AsGeoJSON(ST_SimplifyPreserveTopology(uncovered, %(simplify)s), 5) AS uncovered_geojson,
    ST_IsEmpty(covered)                                  AS covered_empty,
    ST_IsEmpty(uncovered)                                AS uncovered_empty
FROM split
"""


# The pharmacies that make up the green zone, as points, so the app can draw a pin on each.
# ST_X = longitude, ST_Y = latitude (x first, like ST_MakePoint).
OPEN_POINTS_SQL = """
SELECT id, name, ST_Y(geom::geometry) AS lat, ST_X(geom::geometry) AS lon
FROM v_open_now
ORDER BY id
"""


def compute_coverage(conn, radius_m=DEFAULT_RADIUS_M):
    """Return the coverage right now, as a plain dict (the API sends it as JSON).

    {
      "radius_m": 3000,
      "open_count": 8,            # pharmacies open now (from v_open_now)
      "covered_pct": 62.0,        # share of the study area within radius_m of an open pharmacy
      "uncovered_pct": 38.0,
      "covered":   GeoJSON geometry (green) or None if nothing is covered,
      "uncovered": GeoJSON geometry (amber) or None if everything is covered,
      "open_pharmacies": [{"id": 1, "name": "...", "lat": 33.589, "lon": -7.635}, ...],
    }
    """
    row = conn.execute(COVERAGE_SQL, {"radius": radius_m, "simplify": SIMPLIFY_DEGREES}).fetchone()
    fields = (
        "open_count", "area_m2", "covered_m2", "covered_geojson",
        "uncovered_geojson", "covered_empty", "uncovered_empty",
    )
    if hasattr(row, "keys"):
        values = [row[field] for field in fields]
    else:
        values = row
    open_count, area_m2, covered_m2, covered_json, uncovered_json, covered_empty, uncovered_empty = values

    points = conn.execute(OPEN_POINTS_SQL).fetchall()
    if points and hasattr(points[0], "keys"):
        open_pharmacies = [
            {"id": point["id"], "name": point["name"], "lat": point["lat"], "lon": point["lon"]}
            for point in points
        ]
    else:
        open_pharmacies = [
            {"id": id_, "name": name, "lat": lat, "lon": lon}
            for id_, name, lat, lon in points
        ]

    # No pharmacy in the database at all: nothing to measure.
    if not area_m2:
        return {"radius_m": radius_m, "open_count": open_count, "covered_pct": 0.0,
                "uncovered_pct": 0.0, "covered": None, "uncovered": None,
                "open_pharmacies": open_pharmacies}

    # Clamp: floating point can give 100.00000001 when every circle overlaps perfectly.
    covered_share = min(max(covered_m2 / area_m2, 0.0), 1.0)
    return {
        "radius_m": radius_m,
        "open_count": open_count,
        "covered_pct": round(covered_share * 100, 1),
        "uncovered_pct": round((1 - covered_share) * 100, 1),
        "covered": None if covered_empty else json.loads(covered_json),
        "uncovered": None if uncovered_empty else json.loads(uncovered_json),
        "open_pharmacies": open_pharmacies,
    }


def to_feature_collection(coverage):
    """The two zones + a pin per open pharmacy, as GeoJSON (colours: 'simplestyle' keys, shown by geojson.io)."""
    features = []
    for zone, color in (("covered", "#2e9e5b"), ("uncovered", "#f0a020")):
        if coverage[zone] is not None:
            features.append({
                "type": "Feature",
                "properties": {"zone": zone, "fill": color, "fill-opacity": 0.4, "stroke": color},
                "geometry": coverage[zone],
            })
    for p in coverage["open_pharmacies"]:
        features.append({
            "type": "Feature",
            "properties": {"title": p["name"], "marker-color": "#2e9e5b"},
            "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
        })
    return {"type": "FeatureCollection", "features": features}


def describe(coverage):
    """The sentence of the brief: '38% of the area has no on-duty pharmacy within 3 km tonight.'"""
    km = coverage["radius_m"] / 1000
    km_text = f"{km:g}"
    return (f"{coverage['uncovered_pct']:g}% of the area has no on-duty pharmacy within {km_text} km "
            f"tonight ({coverage['open_count']} pharmacies open now).")


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--radius-km", type=float, default=DEFAULT_RADIUS_M / 1000)
    parser.add_argument("--geojson", metavar="PATH", help="also save the two zones to this file")
    args = parser.parse_args()

    with psycopg.connect(DATABASE_URL) as conn:
        coverage = compute_coverage(conn, args.radius_km * 1000)

    print(describe(coverage))
    print(f"  green (covered)  : {coverage['covered_pct']}%")
    print(f"  amber (uncovered): {coverage['uncovered_pct']}%")

    if args.geojson:
        with open(args.geojson, "w", encoding="utf-8") as f:
            json.dump(to_feature_collection(coverage), f)
        print(f"Zones saved to {args.geojson} (drag the file onto https://geojson.io to see it).")


if __name__ == "__main__":
    main()
