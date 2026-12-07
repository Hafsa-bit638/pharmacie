"""API nearest : python -B tests/test_nearest.py (PostGIS isolé obligatoire).

--unit-only : validation HTTP et garde-fous, aucun Docker.
--demo : quatre pharmacies fictives et API temporaires, nettoyage à la sortie.
"""

import argparse
import copy
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen
import uuid

# Keep direct execution from tests/ and discovery from the repository working.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

from fastapi.testclient import TestClient
import psycopg
from psycopg.conninfo import make_conninfo

from backend.db import connect_readonly
from backend.main import app
from nearest_environment import ROOT, NearestEnvironment, require_test_project, validate_config

URL = "/api/pharmacies/nearest"
POSITION = {"lat": 33.59, "lon": -7.62}


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {}, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_invalid_latitude(self):
        for value in ("", "abc", "NaN", "nan", "inf", "-inf", "Infinity", "-Infinity", "1e309", "90.001", "-90.001"):
            with self.subTest(lat=value):
                self.assertEqual(self.client.get(URL, params={**POSITION, "lat": value}).status_code, 422)

    def test_invalid_longitude(self):
        for value in ("", "abc", "NaN", "nan", "inf", "-inf", "Infinity", "-Infinity", "1e309", "180.001", "-180.001"):
            with self.subTest(lon=value):
                self.assertEqual(self.client.get(URL, params={**POSITION, "lon": value}).status_code, 422)

    def test_required_coordinates(self):
        for params in ({}, {"lat": 0}, {"lon": 0}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(URL, params=params).status_code, 422)

    def test_invalid_filter(self):
        for value in ("", "night", "all", "OPEN", "open; DROP TABLE pharmacies"):
            with self.subTest(filter=value):
                self.assertEqual(self.client.get(URL, params={**POSITION, "filter": value}).status_code, 422)

    def test_missing_database_configuration_and_health(self):
        response = self.client.get(URL, params=POSITION)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Service de recherche indisponible."})
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_sensitive_database_error_is_not_exposed_or_logged(self):
        secret = "TEST_ONLY_PASSWORD_AND_PRIVATE_HOST"
        with patch("backend.features.nearest.connect_readonly", side_effect=psycopg.OperationalError(secret)):
            with self.assertLogs("backend.features.nearest", level="WARNING") as logs:
                response = self.client.get(URL, params=POSITION)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(secret, response.text + " ".join(logs.output))

    def test_refuses_non_test_project(self):
        for value in ("pharmacy", "main", "pharmacy-step0-test-123456abcdef", "pharmacy-nearest-test-other", ""):
            with self.subTest(project=value):
                with self.assertRaises(ValueError):
                    NearestEnvironment(value)
        require_test_project("pharmacy-nearest-test-123456abcdef")

    def test_refuses_shared_compose_resources(self):
        project = "pharmacy-nearest-test-123456abcdef"
        environment = NearestEnvironment(project)
        token = environment.token
        base = environment.configuration()
        validate_config(base, project, token)
        for change in ("bind", "container", "port", "network", "volume", "privileged", "host_network"):
            config = copy.deepcopy(base)
            if change == "bind":
                config["services"]["db"]["volumes"] = ["./sql:/sql"]
            elif change == "container":
                config["services"]["db"]["container_name"] = "existing-db"
            elif change == "port":
                config["services"]["db"]["ports"][0]["host_ip"] = "0.0.0.0"
            elif change == "network":
                config["networks"]["default"]["external"] = True
            elif change == "volume":
                config["volumes"] = {"existing": {"external": True}}
            elif change == "privileged":
                config["services"]["db"]["privileged"] = True
            else:
                config["services"]["db"]["network_mode"] = "host"
            with self.subTest(resource=change), self.assertRaises(ValueError):
                validate_config(config, project, token)


class IntegrationTests(unittest.TestCase):
    environment = None

    def setUp(self):
        if self.environment is None:
            raise RuntimeError("REFUSED: use python -B tests/test_nearest.py to create its protected environment")
        self.env = self.environment
        self.env.seed_four()
        # These tests exercise the original rule (one closed report hides the pharmacy):
        # quorum 1 is exactly that rule. The quorum itself is tested separately below.
        self.env.conn.execute("UPDATE app_settings SET value = 1 WHERE key = 'closed_quorum'")
        self.settings = patch.dict(os.environ, {**self.env.env, "DATABASE_URL": self.env.url}, clear=True)
        self.settings.start()
        self.addCleanup(self.settings.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def get(self, **params):
        response = self.client.get(URL, params={**POSITION, **params})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def confirm(self, status, minutes, id_=1, reporter=None):
        return self.env.conn.execute("""INSERT INTO confirmations(event_id,pharmacy_id,status,confirmed_at,reporter_id)
            VALUES (%s,%s,%s,now()-%s*interval '1 minute',%s) RETURNING confirmed_at""",
            (uuid.uuid4(), id_, status, minutes, reporter)).fetchone()[0]

    def test_order_distance_and_default_filter(self):
        rows = self.get()
        self.assertEqual([r["id"] for r in rows], [1, 2, 3])
        self.assertEqual(rows, self.get(filter="open"))
        expected = self.env.conn.execute("""SELECT id,geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography
            FROM v_open_now ORDER BY 2 LIMIT 3""", (POSITION["lon"], POSITION["lat"])).fetchall()
        self.assertEqual([(r["id"], r["distance_m"]) for r in rows], expected)
        self.assertEqual(set(rows[0]), {"id", "name", "address", "phone", "latitude", "longitude",
                                      "distance_m", "has_active_24h_duty", "last_status", "last_confirmed_at",
                                      "minutes_ago", "closed_reports"})
        self.assertEqual(rows[0]["latitude"], 33.6)
        self.assertEqual(rows[0]["longitude"], -7.62)

    def test_limit_is_always_three(self):
        self.assertEqual(len(self.get(limit=100)), 3)

    def test_filter_24h(self):
        rows = self.get(filter="24h")
        self.assertEqual([r["id"] for r in rows], [1, 4])
        self.assertTrue(all(r["has_active_24h_duty"] for r in rows))

    def test_less_than_three(self):
        self.env.conn.execute("DELETE FROM pharmacies WHERE id IN (3,4)")
        self.assertEqual([r["id"] for r in self.get()], [1, 2])

    def test_zero_results(self):
        self.env.conn.execute("DELETE FROM duty_rota")
        self.assertEqual(self.get(), [])
        self.assertEqual(self.get(filter="24h"), [])

    def test_recent_closed(self):
        self.confirm("closed", 10)
        self.assertEqual([r["id"] for r in self.get()], [2, 3, 4])
        self.assertEqual([r["id"] for r in self.get(filter="24h")], [4])

    def test_closed_needs_a_quorum_of_different_reporters(self):
        self.env.conn.execute("UPDATE app_settings SET value = 2 WHERE key = 'closed_quorum'")
        self.confirm("closed", 10, reporter="device-aaaa1111")
        first = self.get()[0]
        self.assertEqual((first["id"], first["closed_reports"]), (1, 1))  # listed, one vote pending
        self.confirm("closed", 9, reporter="device-bbbb2222")
        self.assertEqual([r["id"] for r in self.get()], [2, 3, 4])        # two reporters: hidden

    def test_newer_open_and_utc(self):
        self.confirm("closed", 10)
        confirmed_at = self.confirm("open", 5)
        first = self.get()[0]
        self.assertEqual((first["id"], first["last_status"]), (1, "open"))
        self.assertTrue(first["last_confirmed_at"].endswith("Z"))
        self.assertEqual(datetime.fromisoformat(first["last_confirmed_at"]), confirmed_at.astimezone(timezone.utc))
        self.assertIsInstance(first["minutes_ago"], int)
        self.assertIn(first["minutes_ago"], (5, 6))  # age computed by the database clock

    def test_old_and_future_confirmations_ignored(self):
        self.confirm("closed", 61)
        self.confirm("closed", -10)
        first = self.get()[0]
        self.assertEqual(first["id"], 1)
        self.assertIsNone(first["last_status"])
        self.assertIsNone(first["last_confirmed_at"])
        self.assertIsNone(first["minutes_ago"])

    def test_missing_phone_and_confirmation(self):
        rows = self.get()
        self.assertIsNone(rows[0]["phone"])
        self.assertEqual(rows[1]["phone"], "0000000000")
        self.assertIsNone(rows[0]["last_status"])
        self.assertIsNone(rows[0]["last_confirmed_at"])
        self.assertIsNone(rows[0]["minutes_ago"])

    def test_multiple_active_duties_do_not_duplicate(self):
        self.env.conn.execute("""INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source)
            VALUES (1,now()-interval '2 hours',now()+interval '10 hours','seed')""")
        rows = self.get()
        self.assertEqual([r["id"] for r in rows], [1, 2, 3])
        self.assertTrue(rows[0]["has_active_24h_duty"])

    def test_coordinate_boundaries(self):
        for lat, lon in ((90, 180), (-90, -180), (0, 0)):
            with self.subTest(lat=lat, lon=lon):
                self.assertEqual(len(self.get(lat=lat, lon=lon)), 3)

    def test_database_connection_really_readonly(self):
        with connect_readonly() as conn:
            self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"], "on")
            self.assertEqual(conn.execute("SHOW timezone").fetchone()["TimeZone"], "UTC")
            with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
                conn.execute("DELETE FROM pharmacies")
            conn.rollback()
        self.assertEqual(self.env.conn.execute("SELECT count(*) FROM pharmacies").fetchone()[0], 4)

    def test_real_unavailable_database(self):
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))  # Reserved, not listening; cannot be another service.
            unavailable = make_conninfo(self.env.url, port=unused.getsockname()[1])
            with patch.dict(os.environ, {"DATABASE_URL": unavailable}):
                response = self.client.get(URL, params=POSITION)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Service de recherche indisponible."})
        self.assertNotIn(self.env.password, response.text)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_cli_before_after_same_database(self):
        # Baseline is the committed common base, never another working tree.
        legacy = self.env.directory / "legacy" / "filters.py"
        legacy.parent.mkdir()
        legacy.write_text(self.env.run("git", "show", "9e85672:load/filters.py"), encoding="utf-8")
        for id_ in range(5, 17):
            self.env.conn.execute("""INSERT INTO pharmacies(id,name,address,geom)
                VALUES (%s,%s,'Fictif',ST_SetSRID(ST_MakePoint(-7.62,%s),4326)::geography)""",
                (id_, f"NEAREST EXTRA {id_}", 33.63 + id_ * 0.001))
            self.env.conn.execute("""INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source)
                VALUES (%s,now()-interval '1 hour',now()+interval '23 hours','seed')""", (id_,))
        cli_env = {**self.env.env, "DATABASE_URL": self.env.url, "PYTHONDONTWRITEBYTECODE": "1"}
        def cli(script, args):
            return subprocess.run([sys.executable, "-B", str(script), *args], cwd=ROOT,
                                  env=cli_env, text=True, capture_output=True, check=True, timeout=30).stdout
        for args in (["open"], ["24h"], ["open", "--limit", "20"], ["24h", "--limit", "1"],
                     ["open", "--lat", "33.64", "--lon", "-7.62", "--limit", "5"], ["--help"]):
            with self.subTest(args=args):
                self.assertEqual(cli(legacy, args), cli(ROOT / "load/filters.py", args))
        self.assertIn("filter=open: 10 pharmacies", cli(ROOT / "load/filters.py", ["open"]))
        def normalize_explain(text):
            text = re.sub(r"actual time=[0-9.]+\.\.[0-9.]+", "actual time=<variable>", text)
            return re.sub(r"(Planning|Execution) Time: [0-9.]+ ms", r"\1 Time: <variable>", text)
        self.assertEqual(normalize_explain(cli(legacy, ["open", "--explain"])),
                         normalize_explain(cli(ROOT / "load/filters.py", ["open", "--explain"])))
        modules = []
        for index, script in enumerate((legacy, ROOT / "load/filters.py")):
            spec = importlib.util.spec_from_file_location(f"filters_comparison_{index}", script)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            modules.append(module)
        for mode in ("open", "24h"):
            params = {**POSITION, "limit": 20}
            before, after = [self.env.conn.execute(m.build_query(mode), params).fetchall() for m in modules]
            self.assertEqual(before, after)
        sphere, spheroid = self.env.conn.execute("""SELECT geom <-> ST_SetSRID(ST_MakePoint(-7.62,33.59),4326)::geography,
            ST_Distance(geom,ST_SetSRID(ST_MakePoint(-7.62,33.59),4326)::geography)
            FROM pharmacies WHERE id=1""").fetchone()
        print(f"Distance example: API sphere={sphere:.6f} m; CLI unchanged spheroid={spheroid:.6f} m.", flush=True)


def enable_demo_phone(environment):
    """Explicit option, restricted to this runner's four disposable fixtures."""
    require_test_project(environment.project)
    environment.assert_owned()
    info = environment.conn.info
    if info.dbname != "nearest_test" or info.host != "127.0.0.1" or info.port != environment.port:
        raise RuntimeError("REFUSED: demo phone requires the owned test database")
    with environment.conn.transaction():
        fixtures = environment.conn.execute("SELECT id,name FROM pharmacies ORDER BY id").fetchall()
        if fixtures != [(id_, f"NEAREST DEMO {id_}") for id_ in range(1, 5)]:
            raise RuntimeError("REFUSED: unexpected demo pharmacies")
        # Only one fictitious number in this opt-in mode; never run on the developer DB.
        environment.conn.execute("""UPDATE pharmacies SET phone = CASE WHEN id=1 THEN %s ELSE NULL END
            WHERE id IN (1,2,3,4)""", ("0000000000",))
    print("DEMO PHONE: only NEAREST DEMO 1 has fictitious 0000000000. Do not place a call.", flush=True)


def demo(environment, duration, host="127.0.0.1", port=None, demo_phone=False):
    with socket.socket() as sock:
        try:
            sock.bind((host, 0 if port is None else port))
        except OSError:
            raise RuntimeError("Demo API port unavailable; no existing process was stopped.") from None
        port = sock.getsockname()[1]
    if demo_phone:
        enable_demo_phone(environment)
    env = {**environment.env, "DATABASE_URL": environment.url, "PYTHONUNBUFFERED": "1"}
    with tempfile.TemporaryFile(mode="w+t") as log:
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", host, "--port", str(port), "--no-access-log"],
                               cwd=ROOT, env=env, stdout=log, stderr=log, **kwargs)
        try:
            # Process startup can be slow on Windows, especially during a Metro export.
            # This is not the mobile request deadline, which remains eight seconds.
            deadline = time.monotonic() + 60
            while True:
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health", timeout=1):
                        break
                except OSError:
                    if api.poll() is not None or time.monotonic() > deadline:
                        log.seek(0)
                        raise RuntimeError(f"Demo API did not start within 60s (exit={api.poll()}): " + log.read())
                    time.sleep(0.2)
            print("Demo fixtures: 1=24h active, 2=12h active, 3=12h active, 4=24h active; no confirmations.", flush=True)
            print("DATABASE_URL injected only into this API process, pointing to its disposable test database.", flush=True)
            print(f"Demo API base: http://127.0.0.1:{port}; access logs disabled.", flush=True)
            if host == "0.0.0.0":
                print(f"Private-network mobile URL: http://<IP_LAN_DU_PC>:{port}; firewall unchanged.", flush=True)
            for filter_name in ("open", "24h"):
                url = f"http://127.0.0.1:{port}{URL}?lat=33.59&lon=-7.62&filter={filter_name}"
                with urlopen(url, timeout=10) as response:
                    rows = json.load(response)
                print(f"Filter {filter_name}: expected IDs {([1,2,3] if filter_name == 'open' else [1,4])}; actual IDs {[r['id'] for r in rows]}", flush=True)
                if [r["id"] for r in rows] != ([1, 2, 3] if filter_name == "open" else [1, 4]):
                    raise RuntimeError("Unexpected demo response")
                if demo_phone and (rows[0]["phone"] != "0000000000" or any(r["phone"] is not None for r in rows[1:])):
                    raise RuntimeError("Unexpected opt-in demo phone response")
            print(f"Demo available for {duration} seconds; Ctrl+C also cleans up ONLY this test project.", flush=True)
            time.sleep(duration)
        finally:
            if api.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(api.pid), "/T", "/F"], check=True, capture_output=True)
                else:
                    import signal
                    os.killpg(api.pid, signal.SIGTERM)
            api.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="pharmacy-nearest-test-" + uuid.uuid4().hex[:12])
    parser.add_argument("--unit-only", action="store_true")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--demo-phone", action="store_true",
                        help="Only with --demo: fictitious 0000000000 on the first result; never place a call")
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--api-host", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1")
    parser.add_argument("--api-port", type=int)
    args = parser.parse_args()
    require_test_project(args.project)
    if not 1 <= args.duration <= 600 or (args.demo and args.unit_only):
        parser.error("duration must be 1..600; demo and unit-only are exclusive")
    if args.demo_phone and not args.demo:
        parser.error("demo-phone is reserved for --demo")
    if args.api_port is not None and not 1 <= args.api_port <= 65535:
        parser.error("api-port must be 1..65535")
    if not args.demo and (args.api_host != "127.0.0.1" or args.api_port is not None):
        parser.error("api-host and api-port are reserved for --demo")
    if not args.demo:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ValidationTests))
        if not result.wasSuccessful():
            return 1
        if args.unit_only:
            print("NOT RUN: PostGIS integration and CLI comparison (--unit-only).", flush=True)
            return 0
    environment = NearestEnvironment(args.project)
    failed = False
    try:
        environment.start()
        if args.demo:
            demo(environment, args.duration, args.api_host, args.api_port, args.demo_phone)
        else:
            IntegrationTests.environment = environment
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(IntegrationTests))
            failed = not result.wasSuccessful()
    except KeyboardInterrupt:
        print("Demo interrupted; cleaning only the test project.", flush=True)
    except Exception as exc:
        failed = True
        print(f"FAIL integration/demo: {exc}", file=sys.stderr, flush=True)
    finally:
        try:
            environment.close()
        except Exception as exc:
            failed = True
            print(f"FAIL cleanup for {environment.project}: {exc}", file=sys.stderr, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
