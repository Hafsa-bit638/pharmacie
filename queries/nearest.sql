SELECT
    id, name, address, has_active_24h_duty, last_status, last_confirmed_at,
    {distance_expression} AS distance_m{extra_columns}
FROM v_open_now,
     (SELECT ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography AS pt) AS here
{where}
ORDER BY geom <-> here.pt          -- sphere for geography; same ordering for API and CLI
LIMIT %(limit)s
