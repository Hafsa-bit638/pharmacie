-- Anti-abuse: a pharmacy leaves "open now" only when SEVERAL DIFFERENT reporters say "closed".
-- Idempotent migration: safe on a fresh seed AND on an existing database (rows are kept).
--
-- Rule (one vote per reporter = the reporter's latest report of the last 60 minutes):
--   hidden  <=>  closed votes >= closed_quorum  AND  closed votes > open votes
-- A reporter who changes their mind only flips THEIR OWN vote. Reports without a reporter_id
-- (old clients, simulators) all count as ONE shared "anonymous" reporter.
--
-- With closed_quorum = 1 the rule is exactly the previous one ("latest report decides, closed
-- wins ties"). Solo demo:  UPDATE app_settings SET value = 1 WHERE key = 'closed_quorum';
BEGIN;

ALTER TABLE confirmations ADD COLUMN IF NOT EXISTS reporter_id TEXT;
CREATE INDEX IF NOT EXISTS confirmations_reporter_idx
    ON confirmations (pharmacy_id, reporter_id, confirmed_at DESC);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value INT  NOT NULL CHECK (value >= 1)
);
INSERT INTO app_settings (key, value) VALUES ('closed_quorum', 2) ON CONFLICT (key) DO NOTHING;

-- Drop only this view, never its dependants (same safety as migration 06).
DROP VIEW IF EXISTS v_open_now;

CREATE VIEW v_open_now AS
WITH votes AS (
    SELECT DISTINCT ON (c.pharmacy_id, COALESCE(c.reporter_id, 'anonymous'))
           c.pharmacy_id, c.status
    FROM confirmations c
    WHERE c.confirmed_at > now() - interval '60 minutes'
      AND c.confirmed_at <= now()
    ORDER BY c.pharmacy_id, COALESCE(c.reporter_id, 'anonymous'),
             c.confirmed_at DESC, (c.status = 'closed') DESC, c.id DESC
),
tally AS (
    SELECT pharmacy_id,
           count(*) FILTER (WHERE status = 'closed') AS closed_votes,
           count(*) FILTER (WHERE status = 'open')   AS open_votes
    FROM votes
    GROUP BY pharmacy_id
)
SELECT
    p.id,
    p.name,
    p.address,
    p.phone,
    p.geom,
    lo.status       AS last_status,        -- 'open' (latest open report of the last 60 min) or NULL
    lo.confirmed_at AS last_confirmed_at,
    EXISTS (
        SELECT 1
        FROM duty_rota d
        WHERE d.pharmacy_id = p.id
          AND d.starts_at <= now()
          AND now() < d.ends_at
          AND d.ends_at - d.starts_at = interval '24 hours'
    ) AS has_active_24h_duty,
    COALESCE(t.closed_votes, 0)::int AS closed_reports   -- pending "closed" votes (below the quorum)
FROM pharmacies p
LEFT JOIN tally t ON t.pharmacy_id = p.id
LEFT JOIN LATERAL (
    SELECT c.status, c.confirmed_at
    FROM confirmations c
    WHERE c.pharmacy_id = p.id
      AND c.status = 'open'
      AND c.confirmed_at > now() - interval '60 minutes'
      AND c.confirmed_at <= now()
    ORDER BY c.confirmed_at DESC, c.id DESC
    LIMIT 1
) lo ON TRUE
WHERE EXISTS (
    SELECT 1
    FROM duty_rota d
    WHERE d.pharmacy_id = p.id
      AND d.starts_at <= now()
      AND now() < d.ends_at
)
AND NOT (
    COALESCE(t.closed_votes, 0) >= COALESCE((SELECT value FROM app_settings WHERE key = 'closed_quorum'), 2)
    AND COALESCE(t.closed_votes, 0) > COALESCE(t.open_votes, 0)
);

COMMIT;
