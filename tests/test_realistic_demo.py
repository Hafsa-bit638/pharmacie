"""Fictitious OSM only. --integration creates its own reserved Docker project."""

import argparse
from contextlib import redirect_stdout
import copy
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("realistic_demo", ROOT/"demo"/"realistic.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
FIXTURE = ROOT/"tests"/"fixtures"/"realistic-osm-small.json"


def payload():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def population():
    return {"elements":[{"type":"node","id":8100000+i,"lat":33.50+(i%10)*0.01,
        "lon":-7.70+(i//10)*0.01,"tags":{"amenity":"pharmacy","name":f"PHARMACIE FICTIVE {i}",
        **({"phone":"0000000000"} if i==0 else {})}} for i in range(100)]}


def active(messages, moment):
    return [m for m in messages if datetime.fromisoformat(m["starts_at"].replace("Z","+00:00")) <= moment
            < datetime.fromisoformat(m["ends_at"].replace("Z","+00:00"))]


class StrictDemoTests(unittest.TestCase):
    def test_empty_address_and_name_fallbacks_without_fabrication(self):
        rows, counts = demo.import_osm.parse_demo(payload(), demo.AGGLO_BBOX)
        by_id = {r["osm_id"]:r for r in rows}
        self.assertEqual(len(rows), 5)
        self.assertEqual(counts["excluded_no_name"], 1)
        self.assertEqual(counts["invalid_position"], 2)
        self.assertEqual(counts["outside"], 1)
        self.assertEqual(by_id["node/8000002"]["name"], "PHARMACIE FICTIVE FR")
        self.assertEqual(by_id["node/8000003"]["name"], "صيدلية تجريبية")
        self.assertEqual(by_id["node/8000004"]["name"], "FICTIONAL PHARMACY")
        self.assertEqual(by_id["node/8000002"]["address"], "")
        self.assertEqual(by_id["node/8000003"]["address"], "1 Rue fictive")
        self.assertEqual(by_id["node/8000001"]["phone"], "0000000000")
        self.assertTrue(all(r["phone"] is None for r in rows if r["osm_id"] != "node/8000001"))

    def test_duplicate_osm_object_and_conflicting_copy(self):
        p = payload()
        p["elements"].append(copy.deepcopy(p["elements"][0]))
        rows, counts = demo.import_osm.parse_demo(p, demo.AGGLO_BBOX)
        self.assertEqual(len(rows), 5)
        self.assertEqual(counts["duplicate_osm_id"], 1)
        p["elements"][-1]["tags"]["name"] = "AUTRE NOM FICTIF"
        with self.assertRaises(ValueError):
            demo.import_osm.parse_demo(p, demo.AGGLO_BBOX)

    def test_possible_physical_duplicates_are_excluded_not_merged(self):
        p = payload()
        duplicate = copy.deepcopy(p["elements"][0])
        duplicate["type"], duplicate["id"] = "way", 8999999
        duplicate["center"] = {"lat":duplicate.pop("lat"),"lon":duplicate.pop("lon")}
        p["elements"].append(duplicate)
        rows, counts = demo.import_osm.parse_demo(p, demo.AGGLO_BBOX)
        self.assertEqual(counts["possible_duplicates_excluded"], 2)
        self.assertNotIn("node/8000001", [r["osm_id"] for r in rows])

    def test_malformed_positions_nonfinite_and_bounds(self):
        for value in (float("nan"), float("inf"), "33.59", True, None):
            p = payload()
            p["elements"][0]["lat"] = value
            rows, _ = demo.import_osm.parse_demo(p, demo.AGGLO_BBOX)
            self.assertNotIn("node/8000001", [r["osm_id"] for r in rows])
        with self.assertRaises(ValueError):
            demo.import_osm.parse_demo({}, demo.AGGLO_BBOX)
        for box in ((-90,-180,90,180), (34,-7,33,-6), (33,-7,34,float("inf"))):
            with self.assertRaises(ValueError):
                demo.checked_bbox(box)

    def test_review_counts_both_scopes_from_same_offline_file(self):
        with redirect_stdout(io.StringIO()) as output:
            agglo = demo.review(payload(), demo.AGGLO_BBOX)
            commune = demo.review(payload(), demo.AGGLO_BBOX, 990001, "commune")
        self.assertEqual(len(agglo), 5)
        self.assertEqual(len(commune), 4)
        self.assertIn('"excluded_no_name": 1', output.getvalue())
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            demo.review(payload(), demo.AGGLO_BBOX, scope="commune")

    def test_boundary_hole_missing_geometry_and_extract_coverage(self):
        relation = copy.deepcopy(payload()["elements"][-1])
        relation["members"].append({"type":"way","role":"inner","geometry":[
            {"lon":-7.63,"lat":33.58},{"lon":-7.61,"lat":33.58},
            {"lon":-7.61,"lat":33.60},{"lon":-7.63,"lat":33.60},{"lon":-7.63,"lat":33.58}]})
        contains = demo.commune_predicate(relation)
        self.assertFalse(contains(-7.62,33.59))
        self.assertTrue(contains(-7.64,33.59))
        relation["members"][0]["geometry"] = []
        with self.assertRaises(ValueError):
            demo.commune_predicate(relation)
        p = payload()
        p["_demo_extract"] = {"bbox":[33.5,-7.7,33.6,-7.6]}
        with self.assertRaises(ValueError):
            demo.review(p, demo.AGGLO_BBOX)

    def test_one_mocked_download_then_cache_without_http(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(demo,"CACHE",Path(temp)/"osm"), \
                patch.object(demo.urllib.request,"build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(payload()).encode()
            path = demo.download_once(demo.AGGLO_BBOX)
            same = demo.download_once(demo.AGGLO_BBOX)
            self.assertEqual(path, same)
            opener.return_value.open.assert_called_once()
            request = opener.return_value.open.call_args.args[0]
            self.assertIn("NightPharmacyFinder", request.get_header("User-agent"))
            self.assertEqual(request.get_method(), "POST")
            query = demo.urllib.parse.parse_qs(request.data.decode())["data"][0]
            self.assertIn('out center tags',query)
            self.assertIn('out geom',query)
            self.assertEqual(demo.NoRedirect().redirect_request(None,None,None,None,None,None), None)
            with self.assertRaises(ValueError):
                demo.download_once((33.4,-7.8,33.9,-7.2))
            opener.return_value.open.assert_called_once()

    def test_preview_never_downloads_or_connects(self):
        with patch.object(demo,"download_once",side_effect=AssertionError("No network")), \
                patch.object(demo,"DemoProject",side_effect=AssertionError("No Docker/DB")), redirect_stdout(io.StringIO()):
            self.assertEqual(demo.main(["review","--file",str(FIXTURE)]), 0)
        with patch.object(demo.import_osm,"download",side_effect=AssertionError("No network")), \
                patch.object(demo.import_osm,"save",side_effect=AssertionError("No write")), \
                patch.object(sys,"argv",["import_osm.py","--demo-preview","--file",str(FIXTURE)]), redirect_stdout(io.StringIO()):
            demo.import_osm.main()

    def test_rotation_day_night_exact_durations_and_reproducibility(self):
        pharmacies = [(i,f"node/{8100000+i}") for i in range(100)]
        now = datetime(2026,1,1,1,tzinfo=timezone.utc)
        messages, counts = demo.rota_schedule(pharmacies, now)
        self.assertEqual(messages, demo.rota_schedule(list(reversed(pharmacies)), now+timedelta(minutes=1))[0])
        self.assertEqual((counts["active"],counts["active_12h"],counts["active_24h"]),(8,6,2))
        for hour in range(72):
            moment = now.replace(hour=0)+timedelta(hours=hour,minutes=30)
            current = active(messages,moment)
            self.assertEqual(len(current),8)
            self.assertEqual(len({m["pharmacy_id"] for m in current}),8)
            self.assertEqual(sum((datetime.fromisoformat(m["ends_at"].replace("Z","+00:00"))-
                                 datetime.fromisoformat(m["starts_at"].replace("Z","+00:00"))).total_seconds()==86400 for m in current),2)
        for m in messages:
            self.assertEqual(m["source"],"simulator")
            start,end = (datetime.fromisoformat(m[k].replace("Z","+00:00")) for k in ("starts_at","ends_at"))
            self.assertIn(end-start,(timedelta(hours=12),timedelta(hours=24)))
            self.assertTrue(m["starts_at"].endswith("Z") and m["ends_at"].endswith("Z"))
        first = {m["pharmacy_id"] for m in active(messages,now)}
        noon = {m["pharmacy_id"] for m in active(messages,now.replace(hour=13))}
        tomorrow = {m["pharmacy_id"] for m in active(messages,now+timedelta(days=1))}
        self.assertNotEqual(first,noon)
        self.assertNotEqual(first,tomorrow)
        self.assertEqual(len(first & noon),2)

    def test_rounding_timezone_and_no_fake_non_osm_ids(self):
        now = datetime(2026,1,2,0,30,tzinfo=timezone(timedelta(hours=1)))
        pharmacies = [(i,f"node/{i}") for i in range(20)]
        _, counts = demo.rota_schedule(pharmacies,now)
        self.assertTrue(counts["coverage_until_utc"].startswith("2026-01-04T00:00"))
        with self.assertRaises(ValueError):
            demo.rota_schedule([(1,None)],now)
        with self.assertRaises(ValueError):
            demo.rota_schedule(pharmacies,datetime(2026,1,1))

    def test_kafka_key_uses_existing_simulator_function(self):
        producer = MagicMock()
        message = demo.simulator.duty_message(1,datetime(2026,1,1,tzinfo=timezone.utc),datetime(2026,1,2,tzinfo=timezone.utc))
        demo.simulator.send(producer,1,message)
        self.assertEqual(producer.produce.call_args.kwargs["key"],b"1")
        self.assertEqual(producer.produce.call_args.args[0],"duty-rota")

    def test_protected_names_and_no_inherited_personal_connections(self):
        for name in ("main","pharmacy", "night-pharmacy-demo-other", "night-pharmacy-demo-test-bad"):
            with self.assertRaises(ValueError):
                demo.DemoProject(name)
        with self.assertRaises(ValueError):
            demo.require_project(demo.PROJECT,test_only=True)
        with patch.dict("os.environ",{"DATABASE_URL":"NEVER_CONNECT","KAFKA_BOOTSTRAP":"NEVER_CONNECT",
                                      "PGHOST":"personal","COMPOSE_FILE":"personal"}):
            project = demo.DemoProject("night-pharmacy-demo-test-123456abcdef")
            try:
                self.assertNotIn("DATABASE_URL",project.env)
                self.assertNotIn("KAFKA_BOOTSTRAP",project.env)
                self.assertNotIn("PGHOST",project.env)
                self.assertNotIn("COMPOSE_FILE",project.env)
            finally:
                project.close()

    def test_refusal_before_removal_or_connection(self):
        with demo_project_for_unit() as project:
            with patch.object(project,"validate_config"), patch.object(project,"guard",side_effect=ValueError("REFUSED")), \
                    patch.object(project,"compose") as compose:
                with self.assertRaises(ValueError): project.remove()
                compose.assert_not_called()
                with self.assertRaises(ValueError): project.connect()

    def test_mount_guard_accepts_only_explicit_owned_volume_and_declared_tmpfs(self):
        project = "night-pharmacy-demo-test-123456abcdef"
        data = {"Mounts":[{"Type":"volume","Name":project+"_kafka_data","Destination":"/var/lib/kafka/data"}],
                "HostConfig":{"Tmpfs":{"/etc/kafka/secrets":"","/mnt/shared/config":""}}}
        demo.check_mounts(data,project,"kafka")
        for extra in ({"Type":"bind","Destination":"/private"},
                      {"Type":"volume","Name":"anonymous","Destination":"/private"},
                      {"Type":"tmpfs","Destination":"/private"}):
            malformed = copy.deepcopy(data)
            malformed["Mounts"].append(extra)
            with self.assertRaises(ValueError): demo.check_mounts(malformed,project,"kafka")
        missing = copy.deepcopy(data)
        missing["HostConfig"]["Tmpfs"] = {}
        with self.assertRaises(ValueError): demo.check_mounts(missing,project,"kafka")

    def test_config_refuses_foreign_resources_and_advertised_port_mismatch(self):
        with demo_project_for_unit() as project:
            config = {"name":project.project,"services":{},"volumes":{},"networks":{}}
            for service in demo.IMAGES:
                spec = {"image":demo.IMAGES[service],"labels":{demo.LABEL:demo.MARKER},"networks":{"default":None},
                        "volumes":[{"type":"volume","source":k,"target":v} for k,v in demo.MOUNTS[service].items()],
                        "tmpfs":sorted(demo.TMPFS[service])}
                if service != "kafka-init":
                    spec["ports"] = [{"target":5432 if service=="db" else 9092,"host_ip":"127.0.0.1",
                                      "published":str(project.db_port if service=="db" else project.kafka_port)}]
                if service == "kafka":
                    spec["environment"] = {"KAFKA_ADVERTISED_LISTENERS":f"HOST://127.0.0.1:{project.kafka_port},INTERNAL://kafka:29092"}
                config["services"][service] = spec
            for kind,names in (("volumes",("pgdata","kafka_data")),("networks",("default",))):
                config[kind] = {name:{"name":f"{project.project}_{name}","labels":{demo.LABEL:demo.MARKER}} for name in names}
            with patch.object(project,"compose",return_value=json.dumps(config)):
                project.validate_config()
            for alteration in ("external","bind","port","kafka_port","privileged","volume_name"):
                broken = copy.deepcopy(config)
                if alteration=="external": broken["volumes"]["pgdata"]["external"]=True
                if alteration=="bind": broken["services"]["db"]["volumes"][0]["type"]="bind"
                if alteration=="port": broken["services"]["db"]["ports"][0]["host_ip"]="0.0.0.0"
                if alteration=="kafka_port": broken["services"]["kafka"]["environment"]["KAFKA_ADVERTISED_LISTENERS"]="HOST://127.0.0.1:9092"
                if alteration=="privileged": broken["services"]["db"]["privileged"]=True
                if alteration=="volume_name": broken["volumes"]["pgdata"]["name"]="existing_data"
                with self.subTest(alteration=alteration), patch.object(project,"compose",return_value=json.dumps(broken)):
                    with self.assertRaises(ValueError): project.validate_config()

    def test_legacy_parser_still_uses_its_existing_defaults(self):
        element = {"type":"node","id":1,"lat":33.59,"lon":-7.62,"tags":{"amenity":"pharmacy"}}
        legacy = demo.import_osm.parse_element(element)
        self.assertEqual(legacy["name"],demo.import_osm.DEFAULT_NAME)
        self.assertEqual(legacy["address"],demo.import_osm.DEFAULT_ADDRESS)
        rows,counts = demo.import_osm.parse_demo({"elements":[element]},demo.AGGLO_BBOX)
        self.assertEqual(rows,[])
        self.assertEqual(counts["excluded_no_name"],1)

    def test_init_accepts_only_empty_business_schema_not_legacy_or_partial_tables(self):
        self.assertEqual(demo.STRUCTURE,("01_schema.sql","03_duty_and_confirmations.sql","05_osm_id.sql","06_open_now_without_is_24h.sql",
                                         "08_closed_quorum.sql","09_districts.sql"))
        with demo_project_for_unit() as project:
            conn = MagicMock()
            def execute(sql,*args):
                result = MagicMock()
                result.fetchall.return_value = [("spatial_ref_sys",)]
                result.fetchone.return_value = (0,0,0)
                return result
            conn.execute.side_effect = execute
            with patch.object(project,"connect") as connect, redirect_stdout(io.StringIO()):
                connect.return_value.__enter__.return_value = conn
                project.initialize()
            executed = [c.args[0] for c in conn.execute.call_args_list]
            for name in demo.STRUCTURE:
                self.assertIn((ROOT/"sql"/name).read_text(encoding="utf-8"),executed)
            conn.reset_mock()
            conn.execute.side_effect = None
            conn.execute.return_value.fetchall.return_value = [("pharmacies",)]
            with patch.object(project,"connect") as connect:
                connect.return_value.__enter__.return_value = conn
                with self.assertRaises(ValueError): project.initialize()
            self.assertFalse(any("DROP TABLE" in c.args[0] for c in conn.execute.call_args_list))

    def test_stopped_kafka_or_reused_unpublished_port_is_refused(self):
        with demo_project_for_unit() as project:
            broker = {"Config":{"Labels":{"com.docker.compose.service":"kafka"}},
                      "State":{"Running":False},"NetworkSettings":{"Ports":{}}}
            with patch.object(project,"guard",return_value=([broker],{})):
                with self.assertRaises(ValueError): project.broker_address()
                broker["State"]["Running"] = True
                with self.assertRaises(ValueError): project.broker_address()
                broker["NetworkSettings"]["Ports"]["9092/tcp"] = [{"HostIp":"127.0.0.1","HostPort":str(project.kafka_port)}]
                self.assertEqual(project.broker_address(),f"127.0.0.1:{project.kafka_port}")


class demo_project_for_unit:
    def __enter__(self):
        self.project = demo.DemoProject("night-pharmacy-demo-test-123456abcdef")
        return self.project
    def __exit__(self,*args):
        self.project.close()


class IsolatedDemoTests(unittest.TestCase):
    project = None

    def test_full_protected_demo(self):
        from confluent_kafka import Consumer, TopicPartition
        from confluent_kafka.admin import AdminClient
        project = self.project
        if project is None:
            self.skipTest("Use --integration for protected Docker integration")
        demo.require_project(project.project,test_only=True)
        with project.connect() as conn:
            self.assertEqual(conn.execute("SELECT (SELECT count(*) FROM pharmacies),(SELECT count(*) FROM duty_rota),"
                                          "(SELECT count(*) FROM confirmations)").fetchone(),(0,0,0))
            self.assertEqual(conn.execute("SELECT is_nullable FROM information_schema.columns WHERE table_name='pharmacies' AND column_name='address'").fetchone(),("NO",))
            self.assertIsNone(conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name='pharmacies' AND column_name='is_24h'").fetchone())
        self.assertEqual(project.validate_config()["services"]["kafka"]["environment"]["KAFKA_ADVERTISED_LISTENERS"],
                         f"HOST://127.0.0.1:{project.kafka_port},INTERNAL://kafka:29092")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"osm-fictional.json"
            path.write_text(json.dumps(population()),encoding="utf-8")
            self.assertEqual(project.import_file(path,demo.AGGLO_BBOX,"agglo",None),100)
            self.assertEqual(project.import_file(path,demo.AGGLO_BBOX,"agglo",None),0)
            changed = population()
            changed["elements"][0]["tags"]["name"] = "AUTRE FICTIF"
            path.write_text(json.dumps(changed),encoding="utf-8")
            with self.assertRaises(ValueError):
                project.import_file(path,demo.AGGLO_BBOX,"agglo",None)
        client_env = project.process_env()
        admin = AdminClient({"bootstrap.servers":client_env["KAFKA_BOOTSTRAP"]})
        metadata = admin.list_topics(timeout=15)
        for topic in ("duty-rota","confirmations"):
            self.assertEqual(len(metadata.topics[topic].partitions),3)
            self.assertTrue(all(len(p.replicas)==1 for p in metadata.topics[topic].partitions.values()))
        with tempfile.TemporaryFile(mode="w+t",encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable,"-B",str(ROOT/"load"/"consumer.py")],cwd=ROOT,
                                       env=client_env,stdout=log,stderr=log,
                                       **({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
            try:
                sent = project.refresh()
                self.assertGreater(sent,0)
                with project.connect() as conn:
                    def fingerprint():
                        return conn.execute("SELECT json_agg(t ORDER BY id) FROM duty_rota t").fetchone()
                    before = fingerprint()
                    self.assertEqual(conn.execute("SELECT count(*),count(*) FILTER(WHERE has_active_24h_duty) FROM v_open_now").fetchone(),(8,2))
                    self.assertEqual(conn.execute("SELECT count(*) FROM confirmations").fetchone(),(0,))
                    self.assertEqual(conn.execute("SELECT count(*) FROM pharmacies WHERE osm_id IS NULL OR address<>'' OR phone IS NOT NULL AND phone<>'0000000000'").fetchone(),(0,))
                    auditor = Consumer({"bootstrap.servers":client_env["KAFKA_BOOTSTRAP"],"group.id":project.project+"-audit",
                                        "enable.auto.commit":False})
                    try:
                        def offsets():
                            return [auditor.get_watermark_offsets(TopicPartition("duty-rota",p),timeout=10)[1] for p in range(3)]
                        high = offsets()
                        self.assertEqual(project.refresh(),0)
                        self.assertEqual(offsets(),high)
                        self.assertEqual(fingerprint(),before)
                        auditor.assign([TopicPartition("duty-rota",p,0) for p in range(3)])
                        seen = 0
                        import time
                        deadline = time.monotonic()+20
                        while seen < sum(high) and time.monotonic() < deadline:
                            message = auditor.poll(1)
                            if message is None or message.error(): continue
                            value = json.loads(message.value())
                            self.assertEqual(message.key(),str(value["pharmacy_id"]).encode())
                            self.assertEqual(value["source"],"simulator")
                            seen += 1
                        self.assertEqual(seen,sum(high))
                    finally:
                        auditor.close()
                project.start()  # Existing volumes, topics and imported data must survive a second start.
                with project.connect() as conn:
                    self.assertEqual(conn.execute("SELECT count(*) FROM pharmacies").fetchone(),(100,))
                    self.assertEqual(fingerprint(),before)
                project.status()  # Actual memory sample, no estimated measurement presented as real.
            except Exception:
                log.seek(0)
                print(log.read(),file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration",action="store_true")
    args = parser.parse_args()
    # No real HTTP in any automated test, including all failure paths.
    with patch("urllib.request.OpenerDirector.open",side_effect=AssertionError("REAL HTTP FORBIDDEN IN TESTS")):
        runner = unittest.TextTestRunner(verbosity=2)
        unit = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(StrictDemoTests))
        if not unit.wasSuccessful(): return 1
        if not args.integration:
            print("NOT RUN: protected Docker integration (--integration).")
            return 0
        ports = []
        for _ in range(2):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                ports.append(sock.getsockname()[1])
        name = "night-pharmacy-demo-test-"+uuid.uuid4().hex[:12]
        demo.require_project(name,test_only=True)
        project = demo.DemoProject(name,*ports)
        baseline = None
        failed = False
        try:
            baseline = project.resources()
            self_resources = project.owned_resources()
            if any(self_resources.values()): raise RuntimeError("REFUSED: test namespace not empty")
            project.start()
            IsolatedDemoTests.project = project
            result = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(IsolatedDemoTests))
            failed = not result.wasSuccessful()
        except Exception as exc:
            failed = True
            print(f"FAIL integration: {exc}",file=sys.stderr)
        finally:
            try:
                if project.attempted_start:
                    project.remove()
                    project.remove()
                if baseline is not None:
                    after = project.resources()
                    if any(not baseline[k] <= after[k] for k in baseline):
                        raise RuntimeError("Pre-existing resources disappeared")
                    print("PASS cleanup: pre-existing resources preserved; repeated removal has no effect.")
            except Exception as exc:
                failed = True
                print(f"FAIL cleanup: {exc}",file=sys.stderr)
            project.close()
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
