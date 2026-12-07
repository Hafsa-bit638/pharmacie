"""Load the OFFICIAL arrondissement limits from a GeoJSON file, replacing the approximate zones.

Usage:
    python zones/import_districts.py arrondissements.geojson --name-field name
    python zones/import_districts.py arrondissements.geojson --name-field nom --dry-run

Where to find the limits: OpenStreetMap administrative boundaries of Casablanca (export the
relations with Overpass Turbo or the OSM extract tools, as GeoJSON), or any open-data portal that
publishes them. The file must be a FeatureCollection of Polygon / MultiPolygon features, in
WGS84 (longitude, latitude), each with a name property.

The whole replacement is ONE transaction: if one feature is invalid nothing changes.
"""

import argparse
import json
import os
from pathlib import Path

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pharma:pharma@localhost:5432/pharmacy"
)


class GeoJsonError(ValueError):
    """The file cannot be used as a list of arrondissements."""


def parse_geojson(data, name_field):
    """[(name, geometry_json_text)] from a parsed GeoJSON FeatureCollection, or raise GeoJsonError."""
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise GeoJsonError("The file must be a GeoJSON FeatureCollection.")
    features = data.get("features")
    if not isinstance(features, list) or not features:
        raise GeoJsonError("The FeatureCollection has no feature.")

    rows, seen = [], set()
    for index, feature in enumerate(features, start=1):
        if not isinstance(feature, dict):
            raise GeoJsonError(f"Feature {index} is not an object.")
        name = (feature.get("properties") or {}).get(name_field)
        if not isinstance(name, str) or not name.strip():
            raise GeoJsonError(f"Feature {index} has no text property {name_field!r}.")
        name = name.strip()
        if name in seen:
            raise GeoJsonError(f"The name {name!r} appears twice.")
        seen.add(name)
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
            raise GeoJsonError(f"{name!r}: the geometry must be a Polygon or a MultiPolygon.")
        rows.append((name, json.dumps(geometry)))
    return rows


REPLACE_SQL = """
INSERT INTO districts (name, geom, approximate, source)
VALUES (%s,
        ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)), 3)),
        FALSE, %s)
"""


def import_districts(conn, rows, source):
    """Replace every zone of the table by `rows`, atomically (the caller's transaction)."""
    conn.execute("DELETE FROM districts")
    for name, geometry in rows:
        conn.execute(REPLACE_SQL, (name, geometry, source))


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("geojson", type=Path)
    parser.add_argument("--name-field", default="name", help="property holding the arrondissement name")
    parser.add_argument("--dry-run", action="store_true", help="check the file, change nothing")
    args = parser.parse_args()

    rows = parse_geojson(json.loads(args.geojson.read_text(encoding="utf-8")), args.name_field)
    print(f"{len(rows)} arrondissements found: {', '.join(name for name, _ in rows)}")
    if args.dry_run:
        print("Dry run: nothing written.")
        return
    with psycopg.connect(DATABASE_URL) as conn:  # commits on success, rolls back on error
        import_districts(conn, rows, f"geojson:{args.geojson.name}")
    print("Done: the approximate zones were replaced by the official limits.")


if __name__ == "__main__":
    main()
