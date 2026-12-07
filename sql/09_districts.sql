-- Coverage per arrondissement. Idempotent: the table is created once, and the APPROXIMATE
-- zones are inserted only while the table is empty.
--
-- IMPORTANT: these 16 zones are NOT the official boundaries. They are a Voronoi diagram
-- (ST_VoronoiPolygons) built from one approximate centre per arrondissement, clipped to a
-- bounding box around Casablanca. Good enough to compare areas in a demo.
-- To use the official limits:  python zones/import_districts.py <file.geojson> --name-field name
CREATE TABLE IF NOT EXISTS districts (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    geom        geometry(MultiPolygon, 4326) NOT NULL,
    approximate BOOLEAN NOT NULL DEFAULT TRUE,
    source      TEXT NOT NULL DEFAULT 'approx-voronoi'
);
CREATE INDEX IF NOT EXISTS districts_geom_idx ON districts USING GIST (geom);

WITH seeds(name, lon, lat) AS (VALUES
    ('Anfa',            -7.655, 33.590),
    ('Maârif',          -7.634, 33.580),
    ('Sidi Belyout',    -7.613, 33.600),
    ('Al Fida',         -7.607, 33.572),
    ('Mers Sultan',     -7.615, 33.584),
    ('Hay Hassani',     -7.672, 33.560),
    ('Aïn Chock',       -7.590, 33.540),
    ('Ben M''Sick',     -7.567, 33.553),
    ('Sbata',           -7.575, 33.571),
    ('Hay Mohammadi',   -7.555, 33.590),
    ('Roches Noires',   -7.585, 33.597),
    ('Aïn Sebaâ',       -7.534, 33.602),
    ('Sidi Bernoussi',  -7.497, 33.612),
    ('Sidi Moumen',     -7.500, 33.590),
    ('Sidi Othmane',    -7.545, 33.560),
    ('Moulay Rachid',   -7.526, 33.578)
),
pts AS (
    SELECT name, ST_SetSRID(ST_MakePoint(lon, lat), 4326) AS geom FROM seeds
),
env AS (
    SELECT ST_MakeEnvelope(-7.72, 33.50, -7.45, 33.65, 4326) AS geom
),
cells AS (
    SELECT (ST_Dump(ST_VoronoiPolygons((SELECT ST_Collect(geom) FROM pts), 0.0,
                                       (SELECT geom FROM env)))).geom AS cell
)
INSERT INTO districts (name, geom)
SELECT p.name,
       ST_Multi(ST_CollectionExtract(ST_Intersection(c.cell, env.geom), 3))
FROM cells c
JOIN pts p ON ST_Contains(c.cell, p.geom)
CROSS JOIN env
WHERE NOT EXISTS (SELECT 1 FROM districts)
ON CONFLICT (name) DO NOTHING;
