"""Quorum rule of sql/08_closed_quorum.sql, tested on the real view v_open_now.

Needs a PostGIS database that already has the project schema (docker compose up, or sql-seed):
    PHARMACY_TEST_DATABASE_URL=postgresql://pharma:pharma@localhost:5432/pharmacy \
        python -B -m unittest tests.test_quorum -v

Everything happens inside ONE transaction that is rolled back: fake pharmacies (negative ids) and
the temporary quorum setting never survive, so it is safe on a development database.
Without the variable the tests are skipped.
"""

import os
import unittest
import uuid

URL = os.environ.get("PHARMACY_TEST_DATABASE_URL")
PHARMACY = -80001


@unittest.skipUnless(URL, "set PHARMACY_TEST_DATABASE_URL to run the quorum tests")
class QuorumTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        self.conn = psycopg.connect(URL)
        self.addCleanup(self.conn.close)
        self.addCleanup(self.conn.rollback)
        self.conn.execute(
            "INSERT INTO pharmacies(id,name,address,geom) VALUES (%s,'QUORUM TEST','test',"
            "ST_SetSRID(ST_MakePoint(-7.62,33.59),4326)::geography)", (PHARMACY,))
        self.conn.execute(
            "INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source) "
            "VALUES (%s, now()-interval '1 hour', now()+interval '11 hours', 'test')", (PHARMACY,))
        self.set_quorum(2)

    def set_quorum(self, value):
        self.conn.execute("UPDATE app_settings SET value=%s WHERE key='closed_quorum'", (value,))

    def report(self, status, minutes_ago, reporter):
        self.conn.execute(
            "INSERT INTO confirmations(event_id,pharmacy_id,status,confirmed_at,reporter_id) "
            "VALUES (%s,%s,%s,now()+%s*interval '1 minute',%s)",
            (uuid.uuid4(), PHARMACY, status, -minutes_ago, reporter))

    def row(self):
        return self.conn.execute(
            "SELECT last_status, closed_reports FROM v_open_now WHERE id=%s", (PHARMACY,)).fetchone()

    def visible(self):
        return self.row() is not None

    def test_one_closed_report_is_not_enough(self):
        self.report("closed", 5, "A")
        self.assertEqual(self.row(), (None, 1))  # still listed, one pending "closed" vote

    def test_two_different_reporters_hide_the_pharmacy(self):
        self.report("closed", 5, "A")
        self.report("closed", 4, "B")
        self.assertFalse(self.visible())

    def test_same_reporter_twice_counts_once(self):
        for minutes in (10, 8, 6):
            self.report("closed", minutes, "A")
        self.assertEqual(self.row(), (None, 1))

    def test_anonymous_reports_are_one_shared_reporter(self):
        for minutes in (10, 8, 6):
            self.report("closed", minutes, None)
        self.assertEqual(self.row(), (None, 1))

    def test_open_votes_can_outweigh_closed_votes(self):
        self.report("closed", 9, "A")
        self.report("closed", 8, "B")
        self.report("open", 7, "C")
        self.assertFalse(self.visible())  # 2 closed vs 1 open
        self.report("open", 6, "D")
        self.assertTrue(self.visible())   # 2 vs 2: closed no longer wins

    def test_reporter_who_changes_their_mind_only_flips_their_own_vote(self):
        self.report("closed", 9, "A")
        self.report("closed", 8, "B")
        self.assertFalse(self.visible())
        self.report("open", 2, "A")       # A corrects themselves: 1 closed vs 1 open
        self.assertEqual(self.row()[0], "open")
        self.assertTrue(self.visible())

    def test_last_status_is_the_latest_open_report(self):
        self.report("open", 20, "A")
        self.report("open", 3, "B")
        self.report("closed", 1, "C")
        self.assertEqual(self.row(), ("open", 1))

    def test_old_and_future_reports_are_ignored(self):
        self.report("closed", 61, "A")
        self.report("closed", 62, "B")
        self.report("closed", -10, "C")   # in the future
        self.report("closed", -11, "D")
        self.assertEqual(self.row(), (None, 0))

    def test_quorum_one_keeps_the_previous_rule(self):
        # The same scenario as the original step-0 tests, with a single anonymous reporter.
        self.set_quorum(1)
        self.report("closed", 61, None)
        self.assertTrue(self.visible())          # too old
        self.report("closed", 30, None)
        self.assertFalse(self.visible())         # one closed report hides it
        self.report("open", 40, None)
        self.assertFalse(self.visible())         # an OLDER open does not cancel closed
        self.report("open", 20, None)
        self.assertTrue(self.visible())          # a newer open does
        self.report("closed", 20, None)
        self.assertFalse(self.visible())         # closed wins timestamp ties
        self.report("open", 10, None)
        self.report("closed", -60, None)         # closed in the future: ignored
        self.assertTrue(self.visible())

    def test_missing_setting_falls_back_to_two(self):
        self.conn.execute("DELETE FROM app_settings WHERE key='closed_quorum'")
        self.report("closed", 5, "A")
        self.assertTrue(self.visible())
        self.report("closed", 4, "B")
        self.assertFalse(self.visible())


if __name__ == "__main__":
    unittest.main()
