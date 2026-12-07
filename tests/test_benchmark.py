"""Garde-fous et mesures nearest ; --integration utilise uniquement son PostGIS jetable."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
spec = importlib.util.spec_from_file_location("nearest_benchmark", ROOT / "benchmarks" / "nearest.py")
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def row(id_, distance=1.0, name=None):
    return (id_, name or f"FICTIF {id_}", "Fictif", True, None, None, distance, None, 33.59, -7.62)


class BenchmarkTests(unittest.TestCase):
    def test_reproducible_positions_categories_and_explicit_counts(self):
        anchor = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for rate in benchmark.RATES:
            with self.subTest(rate=rate):
                a = benchmark.fictitious_rows(1_000, rate, benchmark.SEED, anchor)
                b = benchmark.fictitious_rows(1_000, rate, benchmark.SEED, anchor)
                self.assertEqual(a, b)
                pharmacies, duties, counts = a
                self.assertEqual(counts["active"], 10 * rate)
                self.assertEqual(counts["active_24h"], 5 * rate)
                self.assertEqual(counts["expired"], 200)
                self.assertEqual(len({d[0] for d in duties}), len(duties))
                self.assertTrue(all(p[3] is None and p[1].startswith("BENCH FICTIF ") for p in pharmacies))
                for _, start, end, _ in duties:
                    self.assertIn(end - start, (timedelta(hours=12), timedelta(hours=24)))
                    if start <= anchor < end:
                        self.assertGreaterEqual(end - anchor, timedelta(hours=6))
                    else:
                        self.assertLessEqual(end, anchor - timedelta(hours=24))
                shifted = benchmark.fictitious_rows(1_000, rate, benchmark.SEED, anchor + timedelta(days=1))
                self.assertEqual(counts["sha256"], shifted[2]["sha256"])
        self.assertNotEqual(a[2]["sha256"], benchmark.fictitious_rows(1_000, 50, 17, anchor)[2]["sha256"])

    def test_positions_same_for_both_rates(self):
        anchor = datetime.now(timezone.utc)
        low = benchmark.fictitious_rows(1_000, 5, 1, anchor)[0]
        high = benchmark.fictitious_rows(1_000, 50, 1, anchor)[0]
        self.assertEqual(low, high)
        self.assertEqual(len(benchmark.POSITIONS), 3)

    def test_query_is_exactly_the_api_query_and_file_is_unchanged(self):
        from backend.features.nearest import nearest
        original = benchmark.QUERY_FILE.read_bytes()
        for mode in ("open", "24h"):
            connection = MagicMock()
            connection.execute.return_value.fetchall.return_value = []
            with patch("backend.features.nearest.connect_readonly") as connect:
                connect.return_value.__enter__.return_value = connection
                nearest(33.59, -7.62, mode)
            query, params = connection.execute.call_args.args
            self.assertEqual(benchmark.nearest_query(mode), query)
            self.assertEqual(params, {"lat": 33.59, "lon": -7.62, "limit": 3})
            self.assertNotIn("statement_timestamp", query)
        self.assertEqual(original, benchmark.QUERY_FILE.read_bytes())

    def test_refuse_non_test_project_before_docker_or_files(self):
        for project in ("main", "pharmacy", "pharmacy-step0-test-123456abcdef", "pharmacy-nearest-test-bad"):
            with self.subTest(project=project), patch.object(benchmark.NearestEnvironment, "run") as run:
                with self.assertRaises(ValueError):
                    benchmark.main(["--project", project])
                run.assert_not_called()

    def test_no_external_connection_or_invalid_options(self):
        with self.assertRaises(ValueError):
            benchmark.ProtectedDatabase(object())
        for args in (["--sizes", "99"], ["--sizes", "100001"], ["--sizes", "100", "100"],
                     ["--warmup", "0"], ["--repeats", "1"], ["--database-url", "fake"]):
            with self.subTest(args=args), patch("sys.stderr", new_callable=io.StringIO):
                with self.assertRaises(SystemExit):
                    benchmark.main(args)

    def test_inherited_personal_connection_and_compose_settings_are_ignored(self):
        with patch.dict("os.environ", {"DATABASE_URL": "NEVER_CONNECT", "PGHOST": "personal",
                                       "COMPOSE_PROJECT_NAME": "personal"}):
            env = benchmark.NearestEnvironment()
        for key in ("DATABASE_URL", "PGHOST", "COMPOSE_PROJECT_NAME"):
            self.assertNotIn(key, env.env)

    def test_guard_denies_ddl_before_it_is_executed(self):
        db = object.__new__(benchmark.ProtectedDatabase)
        db.conn = MagicMock()
        with patch.object(db, "guard", side_effect=RuntimeError("REFUSED")):
            for enabled in (True, False):
                with self.assertRaises(RuntimeError):
                    db.set_spatial_index(enabled)
            with self.assertRaises(RuntimeError):
                db.load(100, 5, 1)
            with self.assertRaises(RuntimeError):
                db.analyze()
        db.conn.execute.assert_not_called()

    def test_environment_not_started_is_refused_before_any_docker_command(self):
        env = benchmark.NearestEnvironment()
        with patch.object(env, "run") as command:
            with self.assertRaisesRegex(RuntimeError, "namespace not claimed"):
                benchmark.ProtectedDatabase(env)
        command.assert_not_called()

    def test_failure_restores_only_the_spatial_index(self):
        db = MagicMock()
        with patch.object(benchmark, "measure", side_effect=RuntimeError("measurement failed")):
            with self.assertRaisesRegex(RuntimeError, "measurement failed"):
                benchmark.run_scenario(db, 1_000, 5, benchmark.SEED, 1, 2)
        self.assertEqual([c.args for c in db.set_spatial_index.call_args_list], [(True,), (True,)])

    def test_cleanup_failure_never_publishes_a_success_report(self):
        with patch.object(benchmark, "NearestEnvironment") as environment, \
                patch.object(benchmark, "ProtectedDatabase"), patch.object(benchmark, "machine_info"), \
                patch.object(benchmark, "run_scenario", return_value=({}, [])), \
                patch.object(benchmark, "REPORT") as output, \
                patch("sys.stderr", new_callable=io.StringIO), patch("sys.stdout", new_callable=io.StringIO):
            environment.return_value.close.side_effect = RuntimeError("cleanup failed")
            self.assertEqual(benchmark.main(["--sizes", "100"]), 1)
        output.write_text.assert_not_called()

    def test_only_spatial_index_changes_and_analyze_follows(self):
        db = object.__new__(benchmark.ProtectedDatabase)
        db.conn = MagicMock()
        original = {"pharmacies_geom_idx": "CREATE INDEX pharmacies_geom_idx ON public.pharmacies USING gist (geom)",
                    "duty_rota_pharmacy_id_starts_at_key": "unchanged"}
        without = {k: v for k, v in original.items() if k != benchmark.INDEX}
        for enabled, before, after, sql in ((False, original, without, "DROP INDEX public.pharmacies_geom_idx"),
                                           (True, without, original, "CREATE INDEX pharmacies_geom_idx ON public.pharmacies USING gist (geom)")):
            db.conn.reset_mock()
            with patch.object(db, "guard"), patch.object(db, "indexes", side_effect=[before, after]), patch.object(db, "analyze") as analyze:
                db.set_spatial_index(enabled)
            db.conn.execute.assert_called_once_with(sql)
            analyze.assert_called_once()

    def test_compare_order_and_equal_distance_boundary(self):
        self.assertTrue(benchmark.equivalent_results([row(1), row(2)], [row(2), row(1)]))
        self.assertTrue(benchmark.equivalent_results([row(1)], [row(2)]))
        self.assertFalse(benchmark.equivalent_results([row(1, 1), row(2, 2)], [row(2, 2), row(1, 1)]))
        self.assertFalse(benchmark.equivalent_results([row(1)], [row(1, 2)]))
        self.assertFalse(benchmark.equivalent_results([row(1)], [row(1, name="different")]))
        self.assertFalse(benchmark.equivalent_results([row(1)], []))

    def test_plans_detect_executed_index_not_just_its_presence(self):
        base = ["Planning Time: 0.5 ms", "Execution Time: 1.25 ms"]
        self.assertEqual(benchmark.explain_details(base), (1.25, 0.5, False))
        executed = "Index Scan using pharmacies_geom_idx on pharmacies (actual time=0.01..0.02 rows=3 loops=1)"
        self.assertEqual(benchmark.explain_details([executed, *base]), (1.25, 0.5, True))
        not_executed = "Index Scan using pharmacies_geom_idx on pharmacies (never executed)"
        self.assertFalse(benchmark.explain_details([not_executed, *base])[2])
        with self.assertRaises(RuntimeError):
            benchmark.explain_details(["Missing timings"])

    def test_measure_uses_unchanged_sql_separate_client_and_server_samples(self):
        db = MagicMock()
        db.conn.execute.return_value.fetchall.side_effect = lambda: [row(1)]
        def execute(sql, *args, **kwargs):
            cursor = MagicMock()
            cursor.fetchall.return_value = [("Planning Time: 0.1 ms",), ("Execution Time: 0.2 ms",)] if sql.startswith("EXPLAIN") else [row(1)]
            return cursor
        db.conn.execute.side_effect = execute
        rows = benchmark.measure(db, 100, 5, True, 1, 2, float("inf"))
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(len(r["client"]) == 2 and r["server"] == [0.2, 0.2] for r in rows))
        self.assertEqual(db.conn.execute.call_count, 6 * (1 + 2 * 2))
        with self.assertRaises(RuntimeError):
            benchmark.measure(db, 100, 5, True, 1, 2, 0)

    def test_report_keeps_client_server_and_actual_index_use_distinct(self):
        rows = []
        for rate in benchmark.RATES:
            for indexed in (True, False):
                for mode in ("open", "24h"):
                    rows.append({"size": 100, "rate": rate, "indexed": indexed, "mode": mode,
                                 "position": "centre", "client": [2.0, 4.0], "server": [0.2, 0.4],
                                 "planning": [0.1, 0.1], "used": [indexed, indexed],
                                 "plan": ["EXPLAIN FICTIF UNIQUEMENT POUR LE TEST DU RAPPORT"]})
        args = SimpleNamespace(sizes=[100], seed=1, warmup=1, repeats=2)
        text = benchmark.report(rows, [], {"machine": "TEST FICTIF"}, args, 1.0,
                                datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertIn("3.000 / 2.000 / 4.000", text)
        self.assertIn("0.300 / 0.200 / 0.400", text)
        self.assertIn("Cache chaud", text)
        self.assertIn("GiST exécuté 2/2", text)
        self.assertEqual(text.count("<details>"), len(rows))
        self.assertIn("Planning Time", text)


class IsolatedBenchmarkTests(unittest.TestCase):
    environment = None

    def test_complete_comparison_owned_guard_and_cleanup_contract(self):
        env = self.environment
        if env is None:
            self.fail("Lancer ce test avec python -B tests/test_benchmark.py --integration")
        db = benchmark.ProtectedDatabase(env)
        initial_view = env.conn.execute("SELECT pg_get_viewdef('v_open_now')").fetchone()
        initial_query = hashlib.sha256(benchmark.QUERY_FILE.read_bytes()).digest()
        for rate in benchmark.RATES:
            with self.subTest(rate=rate):
                counts, measured = benchmark.run_scenario(db, 1_000, rate, benchmark.SEED, 1, 2)
                self.assertEqual(len(measured), 12)
                self.assertEqual(counts["active"], 10 * rate)
                self.assertIn(benchmark.INDEX, db.indexes())
                self.assertTrue(all(len(r["rows"]) == 3 for r in measured))
                self.assertTrue(all(not any(r["used"]) for r in measured if not r["indexed"]))
        self.assertEqual(initial_view, env.conn.execute("SELECT pg_get_viewdef('v_open_now')").fetchone())
        self.assertEqual(initial_query, hashlib.sha256(benchmark.QUERY_FILE.read_bytes()).digest())
        # Vérification réelle : un jeton étranger interdit le DROP et laisse l'index intact.
        old = env.token
        try:
            env.token = "wrong-owner-token"
            with self.assertRaises(RuntimeError):
                db.set_spatial_index(False)
        finally:
            env.token = old
        self.assertIn(benchmark.INDEX, db.indexes())
        print("PASS intégration benchmark : taux 5/50 %, résultats identiques, vue/requête/autres index conservés, DROP étranger refusé.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", action="store_true")
    args = parser.parse_args()
    runner = unittest.TextTestRunner(verbosity=2)
    unit = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(BenchmarkTests))
    if not unit.wasSuccessful():
        return 1
    if not args.integration:
        print("NOT RUN: intégration Docker (ajouter --integration).", flush=True)
        return 0
    env = benchmark.NearestEnvironment()
    failed = False
    try:
        env.start()
        IsolatedBenchmarkTests.environment = env
        result = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(IsolatedBenchmarkTests))
        failed = not result.wasSuccessful()
    except Exception as exc:
        failed = True
        print(f"FAIL intégration : {type(exc).__name__}: {exc}", file=sys.stderr)
    finally:
        try:
            env.close()
        except Exception as exc:
            failed = True
            print(f"FAIL cleanup : {type(exc).__name__}: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
