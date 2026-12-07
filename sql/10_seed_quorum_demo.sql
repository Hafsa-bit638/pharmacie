-- Demo data for the quorum rule. Run right after the other seeds, on a FRESH database only
-- (it is not a migration: the compose init script applies it only when it creates the schema).
--
-- 04_seed_duty.sql reported pharmacy 4 "closed" once, without a reporter. Give that report an
-- author and add a second, different author: the quorum (2) is reached and pharmacy 4 stays
-- hidden, as in the original demo.
UPDATE confirmations
SET reporter_id = 'seed-a'
WHERE pharmacy_id = 4 AND status = 'closed' AND reporter_id IS NULL;

INSERT INTO confirmations (event_id, pharmacy_id, status, confirmed_at, reporter_id)
SELECT gen_random_uuid(), 4, 'closed', now() - interval '8 minutes', 'seed-b'
WHERE EXISTS (SELECT 1 FROM pharmacies WHERE id = 4)
  AND NOT EXISTS (SELECT 1 FROM confirmations WHERE pharmacy_id = 4 AND reporter_id = 'seed-b');
