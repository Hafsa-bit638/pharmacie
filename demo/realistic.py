"""Dedicated OSM demo: no developer database, no implicit network download.

Use --help. Only the download subcommand contacts Overpass, exactly once.
"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from load import import_osm, simulator

PROJECT = "night-pharmacy-demo-casablanca"
TEST_PATTERN = r"night-pharmacy-demo-test-[0-9a-f]{12}"
LABEL = "org.nightpharmacy.demo"
MARKER = "casablanca-osm-v1"
COMPOSE = ROOT / "demo" / "compose.realistic.yml"
CACHE = ROOT / ".local-demo" / "osm"
AGGLO_BBOX = (33.42, -7.82, 33.82, -7.25)
STRUCTURE = ("01_schema.sql", "03_duty_and_confirmations.sql", "05_osm_id.sql", "06_open_now_without_is_24h.sql",
             "08_closed_quorum.sql", "09_districts.sql")
IMAGES = {"db": "postgis/postgis:16-3.4", "kafka": "apache/kafka:3.8.0", "kafka-init": "apache/kafka:3.8.0"}
MOUNTS = {"db": {"pgdata": "/var/lib/postgresql/data"}, "kafka": {"kafka_data": "/var/lib/kafka/data"}, "kafka-init": {}}
TMPFS = {"db": set(), "kafka": {"/etc/kafka/secrets", "/mnt/shared/config"},
         "kafka-init": {"/etc/kafka/secrets", "/mnt/shared/config", "/var/lib/kafka/data"}}
LOCK = 842024
SEED = 240024


def check_mounts(data, project, service):
    expected = {f"{project}_{k}": v for k,v in MOUNTS[service].items()}
    mounts = data["Mounts"]
    volumes = [m for m in mounts if m["Type"] == "volume"]
    tmpfs = [m for m in mounts if m["Type"] == "tmpfs"]
    # Docker may report tmpfs only here, not in the Mounts list.
    configured_tmpfs = data["HostConfig"].get("Tmpfs") or {}
    if (len(volumes) != len(expected) or any(expected.get(m.get("Name")) != m["Destination"] for m in volumes)
            or set(configured_tmpfs) != TMPFS[service] or any(configured_tmpfs.values())
            or not {m["Destination"] for m in tmpfs} <= TMPFS[service]
            or len(mounts) != len(volumes)+len(tmpfs)):
        raise ValueError("REFUSED: foreign volume/bind attached")


def require_project(project, test_only=False):
    if not __debug__:
        raise ValueError("REFUSED: Python -O/PYTHONOPTIMIZE forbidden")
    if not (re.fullmatch(TEST_PATTERN, project) or (project == PROJECT and not test_only)):
        raise ValueError("REFUSED: reserved demo project required")


def checked_bbox(values):
    values = tuple(values)
    if (len(values) != 4 or not all(math.isfinite(v) for v in values)
            or not 20 <= values[0] < values[2] <= 37 or not -18 <= values[1] < values[3] <= 0
            or values[2] - values[0] > 3 or values[3] - values[1] > 3):
        raise ValueError("Expected a limited Morocco bounding box: south west north east")
    return values


def overpass_query(bbox):
    box = ",".join(str(v) for v in checked_bbox(bbox))
    return ('[out:json][timeout:120];\n'
            f'nwr["amenity"="pharmacy"]({box});out center tags;\n'
            f'rel["boundary"="administrative"]["name"~"Casablanca|الدار البيضاء",i]({box});out geom;\n')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # No hidden second request or automatic retry.


def download_once(bbox):
    bbox = checked_bbox(bbox)
    existing = sorted(CACHE.glob("casablanca-mohammedia-*.json")) if CACHE.exists() else []
    if existing:
        previous = json.loads(existing[-1].read_text(encoding="utf-8"))
        if tuple(previous.get("_demo_extract", {}).get("bbox", [])) != bbox:
            raise ValueError("Cached extract has a different bbox; no second download was made")
        print("Local dated OSM extract reused; no HTTP request.")
        return existing[-1]
    query = overpass_query(bbox)
    request = urllib.request.Request(import_osm.OVERPASS_URL,
        data=urllib.parse.urlencode({"data": query}).encode(),
        headers={"User-Agent": "NightPharmacyFinder/0.1 (student demo; OSM extract)", "Accept": "application/json"})
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=150) as response:
        raw = response.read(64 * 1024 * 1024 + 1)
    if len(raw) > 64 * 1024 * 1024:
        raise ValueError("Overpass extract exceeds 64 MiB")
    payload = json.loads(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list) or payload.get("remark"):
        raise ValueError("Incomplete/invalid Overpass extract; nothing saved, no retry")
    now = datetime.now(timezone.utc)
    # Download metadata is not an ownership manifest; OSM facts remain untouched.
    payload["_demo_extract"] = {"bbox": bbox, "downloaded_at": now.isoformat(),
                                 "query_sha256": hashlib.sha256(query.encode()).hexdigest()}
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / ("casablanca-mohammedia-" + now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)
    return path


def rings_from_relation(element):
    """Assemble complete OSM way geometries; fail closed on gaps/ambiguities."""
    segments = {"outer": [], "inner": []}
    for member in element.get("members", []):
        role = member.get("role") or "outer"
        if member.get("type") == "node":
            continue
        if role not in segments:
            continue
        geometry = member.get("geometry")
        if member.get("type") != "way" or not isinstance(geometry, list) or len(geometry) < 2:
            raise ValueError("Unsupported or incomplete commune boundary")
        points = []
        for point in geometry:
            if not isinstance(point, dict) or not all(isinstance(point.get(k), (float, int))
                    and not isinstance(point[k], bool) and math.isfinite(point[k]) for k in ("lon", "lat")):
                raise ValueError("Invalid commune geometry")
            if not -180 <= point["lon"] <= 180 or not -90 <= point["lat"] <= 90:
                raise ValueError("Invalid commune coordinates")
            points.append((point["lon"], point["lat"]))
        segments[role].append(points)
    result = {}
    for role, remaining in segments.items():
        rings = []
        while remaining:
            chain = remaining.pop(0)
            while chain[0] != chain[-1]:
                matches = [(i, p if p[0] == chain[-1] else list(reversed(p)))
                           for i, p in enumerate(remaining) if chain[-1] in (p[0], p[-1])]
                if len(matches) != 1:
                    raise ValueError("Open/ambiguous commune boundary; count unavailable")
                index, part = matches[0]
                remaining.pop(index)
                chain.extend(part[1:])
            if len(chain) < 4:
                raise ValueError("Invalid commune ring")
            rings.append(chain)
        result[role] = rings
    if not result["outer"]:
        raise ValueError("Missing commune outer boundary")
    return result


def ring_location(lon, lat, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        cross = (lon-x1)*(y2-y1) - (lat-y1)*(x2-x1)
        if abs(cross) < 1e-12 and min(x1,x2) <= lon <= max(x1,x2) and min(y1,y2) <= lat <= max(y1,y2):
            return 2  # Boundary included.
        if (y1 > lat) != (y2 > lat) and lon < (x2-x1)*(lat-y1)/(y2-y1)+x1:
            inside = not inside
    return int(inside)


def commune_predicate(element):
    rings = rings_from_relation(element)
    return lambda lon, lat: any(ring_location(lon, lat, r) for r in rings["outer"]) and not any(
        ring_location(lon, lat, r) == 1 for r in rings["inner"])


def review(payload, bbox, commune_id=None, scope="agglo"):
    bbox = checked_bbox(bbox)
    extract = payload.get("_demo_extract", {})
    if extract:
        original = extract.get("bbox", [])
        if len(original) != 4 or not (original[0] <= bbox[0] < bbox[2] <= original[2]
                                      and original[1] <= bbox[1] < bbox[3] <= original[3]):
            raise ValueError("Requested bbox is not covered by the saved extract")
    rows, counts = import_osm.parse_demo(payload, bbox)
    print("Agglomeration rectangle (not an official boundary): " + json.dumps(counts, ensure_ascii=False))
    candidates = [e for e in payload.get("elements", []) if isinstance(e, dict) and e.get("type") == "relation"
                  and isinstance(e.get("tags"), dict) and e["tags"].get("boundary") == "administrative"]
    selected = None
    if not candidates:
        print("Commune: NOT MEASURED (no administrative boundary in local extract).")
    for candidate in candidates:
        tags = candidate["tags"]
        try:
            local_rows, local_counts = import_osm.parse_demo(payload, bbox, commune_predicate(candidate))
            print(f"Commune candidate relation/{candidate['id']}, admin_level={tags.get('admin_level', '?')}: "
                  + json.dumps(local_counts, ensure_ascii=False))
            if candidate["id"] == commune_id:
                selected = local_rows
        except ValueError as exc:
            print(f"Commune candidate relation/{candidate.get('id')}: NOT MEASURED ({exc})")
    if scope == "commune":
        if commune_id is None or selected is None:
            raise ValueError("Choose and verify --commune-id from the local extract; no guessed boundary")
        rows = selected
    return rows


def rota_schedule(pharmacies, now, days=3):
    """8% at all slots in the prepared horizon; a quarter of those last 24h."""
    if now.tzinfo is None or days != 3:
        raise ValueError("UTC-aware time and three-day horizon required")
    now = now.astimezone(timezone.utc)
    ids = {osm_id: id_ for id_, osm_id in pharmacies}
    if len(ids) != len(pharmacies) or any(not osm_id for osm_id in ids):
        raise ValueError("Only unique OSM pharmacies are accepted")
    total = (len(ids)*8+50)//100
    long_count = (total+2)//4
    short_count = total-long_count
    if not total:
        raise ValueError("Too few pharmacies for an 8% duty cohort")
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    messages = []
    for offset in range(days):
        day = midnight + timedelta(days=offset)
        ranked = sorted(ids, key=lambda osm_id: hashlib.sha256(
            f"{SEED}:{day.date().isoformat()}:{osm_id}".encode()).digest())
        for osm_id in ranked[:long_count]:
            messages.append(simulator.duty_message(ids[osm_id], day, day+timedelta(hours=24)))
        pool = ranked[long_count:]
        for half in range(2):
            start = day+timedelta(hours=12*half)
            for osm_id in pool[half*short_count:(half+1)*short_count]:
                messages.append(simulator.duty_message(ids[osm_id], start, start+timedelta(hours=12)))
    return messages, {"pharmacies": len(ids), "active": total, "active_24h": long_count,
                      "active_12h": short_count, "actual_percent": total*100/len(ids),
                      "coverage_until_utc": (midnight+timedelta(days=3)).isoformat()}


class DemoProject:
    def __init__(self, project=PROJECT, db_port=55432, kafka_port=59092):
        require_project(project)
        if not (1024 <= db_port <= 65535 and 1024 <= kafka_port <= 65535 and db_port != kafka_port):
            raise ValueError("Distinct unprivileged demo ports required")
        self.project, self.db_port, self.kafka_port = project, db_port, kafka_port
        self.env = {k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_", "PG", "DEMO_", "REALISTIC_"))
                    and k not in ("DATABASE_URL", "KAFKA_BOOTSTRAP", "GROUP_ID")}
        self.temp = tempfile.TemporaryDirectory(prefix="night-pharmacy-demo-config-")
        self.empty_env = Path(self.temp.name)/"empty.env"
        self.empty_env.write_text("# No inherited Compose environment\n", encoding="utf-8")
        self.attempted_start = False

    def close(self):
        self.temp.cleanup()  # No container deletion here; removal is explicit.

    def run(self, *args, timeout=180):
        result = subprocess.run(args, cwd=ROOT, env=self.env, text=True, encoding="utf-8", errors="replace",
                                capture_output=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError("Demo command failed: " + result.stderr)
        return result.stdout

    def compose(self, *args):
        require_project(self.project)
        self.env.update(REALISTIC_PROJECT=self.project, DEMO_POSTGRES_PORT=str(self.db_port), DEMO_KAFKA_PORT=str(self.kafka_port))
        return self.run("docker", "compose", "--project-name", self.project, "--env-file", str(self.empty_env),
                        "-f", str(COMPOSE), *args, timeout=240)

    def resources(self):
        return {"containers": set(self.run("docker", "ps", "-aq", "--no-trunc").split()),
                "networks": set(self.run("docker", "network", "ls", "-q", "--no-trunc").split()),
                "volumes": set(self.run("docker", "volume", "ls", "-q").split())}

    def owned_resources(self):
        require_project(self.project)
        suffix = ("--filter", f"label=com.docker.compose.project={self.project}")
        return {"containers": self.run("docker", "ps", "-aq", "--no-trunc", *suffix).split(),
                "networks": self.run("docker", "network", "ls", "-q", "--no-trunc", *suffix).split(),
                "volumes": self.run("docker", "volume", "ls", "-q", *suffix).split()}

    def validate_config(self):
        config = json.loads(self.compose("config", "--format", "json"))
        if config.get("name") != self.project or set(config.get("services", {})) != set(IMAGES):
            raise ValueError("REFUSED: unexpected Compose project/services")
        for service, spec in config["services"].items():
            allowed = {"image", "environment", "command", "ports", "labels", "mem_limit", "volumes",
                       "healthcheck", "depends_on", "entrypoint", "networks", "tmpfs"}
            if set(spec)-allowed or spec.get("image") != IMAGES[service] or spec.get("labels", {}).get(LABEL) != MARKER:
                raise ValueError("REFUSED: unsafe service configuration")
            if set(spec.get("networks", {})) != {"default"}:
                raise ValueError("REFUSED: foreign service network")
            mounts = spec.get("volumes", [])
            if any(m.get("type") != "volume" or MOUNTS[service].get(m.get("source")) != m.get("target") for m in mounts) or len(mounts) != len(MOUNTS[service]):
                raise ValueError("REFUSED: unexpected mount")
            if set(spec.get("tmpfs", [])) != TMPFS[service]:
                raise ValueError("REFUSED: unexpected temporary mounts")
            ports = spec.get("ports", [])
            expected = [] if service == "kafka-init" else [(5432, self.db_port)] if service == "db" else [(9092, self.kafka_port)]
            if len(ports) != len(expected) or any(p.get("host_ip") != "127.0.0.1" or p.get("target") != target
                    or str(p.get("published")) != str(port) for p, (target, port) in zip(ports, expected)):
                raise ValueError("REFUSED: unsafe port")
        for kind, names in (("volumes", {"pgdata", "kafka_data"}), ("networks", {"default"})):
            if set(config.get(kind, {})) != names:
                raise ValueError("REFUSED: unexpected resource declarations")
            for name, spec in config[kind].items():
                if (spec.get("external") or spec.get("name") != f"{self.project}_{name}"
                        or spec.get("labels", {}).get(LABEL) != MARKER or spec.get("driver_opts")):
                    raise ValueError("REFUSED: shared or external resource")
        advertised = config["services"]["kafka"]["environment"]["KAFKA_ADVERTISED_LISTENERS"]
        if advertised != f"HOST://127.0.0.1:{self.kafka_port},INTERNAL://kafka:29092":
            raise ValueError("REFUSED: Kafka advertised address mismatch")
        return config

    def guard(self):
        require_project(self.project)
        resources = self.owned_resources()
        containers = []
        if resources["containers"]:
            containers = json.loads(self.run("docker", "inspect", *resources["containers"]))
        for data in containers:
            labels = data["Config"].get("Labels") or {}
            service = labels.get("com.docker.compose.service")
            if labels.get(LABEL) != MARKER or service not in IMAGES or data["Config"]["Image"] != IMAGES[service]:
                raise ValueError("REFUSED: foreign container or image")
            check_mounts(data, self.project, service)
            if set(data["NetworkSettings"]["Networks"]) != {f"{self.project}_default"}:
                raise ValueError("REFUSED: foreign container network")
            if service in ("db", "kafka"):
                bindings = data["HostConfig"]["PortBindings"].get("5432/tcp" if service == "db" else "9092/tcp", [])
                if len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1":
                    raise ValueError("REFUSED: non-loopback demo port")
                port = int(bindings[0]["HostPort"])
                if service == "db":
                    self.db_port = port
                else:
                    self.kafka_port = port
                    settings = dict(item.split("=",1) for item in data["Config"]["Env"])
                    if settings.get("KAFKA_ADVERTISED_LISTENERS") != f"HOST://127.0.0.1:{port},INTERNAL://kafka:29092":
                        raise ValueError("REFUSED: foreign Kafka address")
        for kind, command, allowed in (("volumes", "volume", {f"{self.project}_pgdata", f"{self.project}_kafka_data"}),
                                       ("networks", "network", {f"{self.project}_default"})):
            for id_ in resources[kind]:
                data = json.loads(self.run("docker", command, "inspect", id_))[0]
                labels = data.get("Labels") or {}
                if data["Name"] not in allowed or labels.get(LABEL) != MARKER:
                    raise ValueError("REFUSED: foreign named resource")
                if kind == "volumes" and (data.get("Driver") != "local" or data.get("Options")):
                    raise ValueError("REFUSED: non-local or remapped demo volume")
                if kind == "networks" and not set((data.get("Containers") or {})) <= set(resources["containers"]):
                    raise ValueError("REFUSED: foreign container attached to demo network")
                if kind == "volumes":
                    attached = set(self.run("docker", "ps", "-aq", "--no-trunc", "--filter", "volume="+data["Name"]).split())
                    if not attached <= set(resources["containers"]):
                        raise ValueError("REFUSED: demo volume used by foreign container")
        # Catch name collisions that lack project labels, even before the first start.
        all_volumes = set(self.run("docker", "volume", "ls", "--format", "{{.Name}}").split())
        all_networks = set(self.run("docker", "network", "ls", "--format", "{{.Name}}").split())
        if ({f"{self.project}_pgdata", f"{self.project}_kafka_data"} & all_volumes) != set(resources["volumes"]):
            raise ValueError("REFUSED: unowned demo volume name collision")
        expected_network = f"{self.project}_default"
        if expected_network in all_networks and not resources["networks"]:
            raise ValueError("REFUSED: unowned demo network name collision")
        all_containers = self.run("docker", "ps", "-a", "--format", "{{.ID}} {{.Names}}")
        for line in all_containers.splitlines():
            id_, name = line.split(maxsplit=1)
            if name.startswith(self.project+"-") and not any(full.startswith(id_) for full in resources["containers"]):
                raise ValueError("REFUSED: unowned demo container name collision")
        return containers, resources

    def connection_parameters(self):
        containers, _ = self.guard()
        dbs = [c for c in containers if c["Config"]["Labels"].get("com.docker.compose.service") == "db"]
        if len(dbs) != 1 or not dbs[0]["State"]["Running"]:
            raise ValueError("REFUSED: exactly one running owned demo database required")
        binding = dbs[0]["NetworkSettings"]["Ports"].get("5432/tcp")
        if binding != [{"HostIp":"127.0.0.1", "HostPort":str(self.db_port)}]:
            raise ValueError("REFUSED: database port is not actively published by the owned container")
        settings = dict(item.split("=",1) for item in dbs[0]["Config"]["Env"])
        if any(settings.get(k) != v for k,v in {"POSTGRES_USER":"demo", "POSTGRES_DB":"pharmacy_demo", "POSTGRES_PASSWORD":"demo"}.items()):
            raise ValueError("REFUSED: unexpected demo database identity")
        return {"host":"127.0.0.1", "port":self.db_port, "dbname":"pharmacy_demo", "user":"demo", "password":"demo", "connect_timeout":3}

    def broker_address(self):
        containers, _ = self.guard()
        brokers = [c for c in containers if c["Config"]["Labels"].get("com.docker.compose.service") == "kafka"]
        if len(brokers) != 1 or not brokers[0]["State"]["Running"]:
            raise ValueError("REFUSED: exactly one running owned demo Kafka required")
        binding = brokers[0]["NetworkSettings"]["Ports"].get("9092/tcp")
        if binding != [{"HostIp":"127.0.0.1", "HostPort":str(self.kafka_port)}]:
            raise ValueError("REFUSED: Kafka port is not actively published by the owned container")
        return f"127.0.0.1:{self.kafka_port}"

    def connect(self):
        import psycopg
        conn = psycopg.connect(**self.connection_parameters(), autocommit=True)
        if conn.execute("SELECT current_database(), current_user, inet_server_port()").fetchone() != ("pharmacy_demo", "demo", 5432):
            conn.close()
            raise ValueError("REFUSED: wrong database connection")
        conn.execute("SET statement_timeout='15s'")
        return conn

    def initialize(self):
        with self.connect() as conn:
            present = {r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()}
            # The PostGIS image initializes its reference table before our business schema.
            if present <= {"spatial_ref_sys"}:
                for name in STRUCTURE:
                    conn.execute((ROOT/"sql"/name).read_text(encoding="utf-8"))
                if conn.execute("SELECT (SELECT count(*) FROM pharmacies),(SELECT count(*) FROM duty_rota),"
                                "(SELECT count(*) FROM confirmations)").fetchone() != (0,0,0):
                    raise RuntimeError("Unexpected seed rows")
                print("Structure 01/03/05/06/08/09 only: pharmacies=0, duty_rota=0, confirmations=0.")
            elif (not {"pharmacies","duty_rota","confirmations"} <= present
                  or conn.execute("SELECT to_regclass('v_open_now'),to_regclass('pharmacies_osm_id_key')").fetchone() != ("v_open_now", "pharmacies_osm_id_key")
                  or conn.execute("SELECT EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
                                  "AND table_name='v_open_now' AND column_name='has_active_24h_duty') AND NOT EXISTS("
                                  "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
                                  "AND table_name='pharmacies' AND column_name='is_24h')").fetchone() != (True,)):
                raise ValueError("Partial/unexpected demo schema: no destructive reinitialization")
            else:
                print("Existing demo schema preserved; no SQL replayed.")

    def start(self):
        self.validate_config()
        requested = (self.db_port, self.kafka_port)
        containers, resources = self.guard()
        if containers and requested != (self.db_port, self.kafka_port):
            raise ValueError("Existing demo ports differ; pass its original ports to start")
        if not any(resources.values()):
            for port in requested:
                with socket.socket() as sock:
                    try:
                        sock.bind(("127.0.0.1",port))
                    except OSError:
                        raise ValueError("Demo port busy; no existing process stopped") from None
        self.attempted_start = True
        self.compose("up", "-d", "--wait", "--wait-timeout", "180", "db", "kafka")
        self.guard()
        self.compose("run", "--rm", "kafka-init")
        self.initialize()
        print("Dedicated demo started; no OSM download or import performed.")

    def remove(self):
        self.validate_config()
        _, before = self.guard()
        if not any(before.values()):
            print("Demo absent; no effect.")
            return
        baseline = self.resources()
        self.compose("down", "--volumes", "--timeout", "10")
        if any(self.owned_resources().values()):
            raise RuntimeError("Demo resources remain; removal incomplete")
        after = self.resources()
        for kind in baseline:
            if not (baseline[kind]-set(before[kind])) <= after[kind]:
                raise RuntimeError("Pre-existing foreign resources disappeared")
        print("PASS removal: only this demo project and its volumes removed; foreign resources preserved.")

    def import_file(self, path, bbox, scope, commune_id):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        rows = review(payload, bbox, commune_id, scope)
        if not rows:
            raise ValueError("No accepted pharmacy; no insertion")
        print(f"Before insertion: {len(rows)} accepted; no invented address/name/phone.")
        with self.connect() as conn:
            if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()[0]:
                raise ValueError("Another demo import/renewal is running")
            try:
                inserted = import_osm.save_demo(rows, conn)
            finally:
                conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))
        print(f"Demo import: {inserted} inserted; unchanged snapshot is a no-op.")
        return inserted

    def refresh(self):
        from confluent_kafka import Producer
        broker = self.broker_address()
        with self.connect() as conn:
            if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()[0]:
                raise ValueError("Another demo import/renewal is running")
            try:
                now = conn.execute("SELECT now()").fetchone()[0]
                pharmacies = conn.execute("SELECT id,osm_id FROM pharmacies ORDER BY osm_id").fetchall()
                messages, counts = rota_schedule(pharmacies, now)
                def key(message):
                    return (message["pharmacy_id"], datetime.fromisoformat(message["starts_at"].replace("Z","+00:00")))
                expected = {key(m): datetime.fromisoformat(m["ends_at"].replace("Z","+00:00")) for m in messages}
                actual = {(id_, start):(end, source) for id_,start,end,source in conn.execute(
                    "SELECT pharmacy_id,starts_at,ends_at,source FROM duty_rota WHERE ends_at>%s", (now,)).fetchall()}
                if any(k not in expected or v != (expected[k],"simulator") for k,v in actual.items()):
                    raise ValueError("Unexpected active/future duty; renewal refused")
                # Today's morning may be expired at noon; don't retransmit old missing slots.
                missing = [m for m in messages if expected[key(m)] > now and key(m) not in actual]
                print("SIMULATED duties: " + json.dumps(counts) + f"; missing messages={len(missing)}")
                if not missing:
                    return 0
                producer = Producer({"bootstrap.servers":broker, "acks":"all",
                                     "enable.idempotence":True, "delivery.timeout.ms":10000})
                for message in missing:
                    simulator.send(producer, message["pharmacy_id"], message)
                if producer.flush(12):
                    raise RuntimeError("Pending Kafka messages; retry uses identical pharmacy/start keys")
                deadline = time.monotonic()+45
                wanted = {key(m): expected[key(m)] for m in missing}
                while True:
                    stored = {(id_, start):end for id_,start,end in conn.execute(
                        "SELECT pharmacy_id,starts_at,ends_at FROM duty_rota WHERE source='simulator' AND ends_at>%s", (now,)).fetchall()}
                    if all(stored.get(k) == end for k,end in wanted.items()):
                        break
                    if time.monotonic() > deadline:
                        raise RuntimeError("Messages sent but consumer not caught up: run the demo consumer, then retry")
                    time.sleep(0.25)
                print("PASS Kafka -> existing consumer -> demo database; simulated rota ready.")
                return len(missing)
            finally:
                conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))

    def process_env(self):
        self.connection_parameters()
        broker = self.broker_address()
        return {**self.env, "DATABASE_URL":f"postgresql://demo:demo@127.0.0.1:{self.db_port}/pharmacy_demo",
                "KAFKA_BOOTSTRAP":broker, "GROUP_ID":self.project+"-consumer",
                "PYTHONDONTWRITEBYTECODE":"1", "PYTHONUNBUFFERED":"1"}

    def status(self):
        containers, _ = self.guard()
        ids = [c["Id"] for c in containers if c["State"]["Running"]]
        if ids:
            print(self.run("docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}}", *ids).strip())
        with self.connect() as conn:
            print("Database counts (pharmacies/duties/confirmations):", conn.execute(
                "SELECT (SELECT count(*) FROM pharmacies),(SELECT count(*) FROM duty_rota),(SELECT count(*) FROM confirmations)").fetchone())
            print("Open now/24h:", conn.execute("SELECT count(*),count(*) FILTER(WHERE has_active_24h_duty) FROM v_open_now").fetchone())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=PROJECT)
    parser.add_argument("--db-port", type=int, default=55432)
    parser.add_argument("--kafka-port", type=int, default=59092)
    sub = parser.add_subparsers(dest="command", required=True)
    download = sub.add_parser("download", help="EXPLICIT one-time real Overpass request; never called by start/import/refresh")
    download.add_argument("--bbox", type=float, nargs=4, default=AGGLO_BBOX)
    for command in ("review", "import"):
        p = sub.add_parser(command)
        p.add_argument("--file", required=True)
        p.add_argument("--bbox", type=float, nargs=4, default=AGGLO_BBOX)
        p.add_argument("--scope", choices=("agglo", "commune"), default="agglo")
        p.add_argument("--commune-id", type=int)
    for command in ("start", "refresh", "remove", "status", "consumer"):
        sub.add_parser(command)
    env = sub.add_parser("env")
    env.add_argument("--shell", choices=("powershell", "sh"), default="powershell")
    args = parser.parse_args(argv)
    require_project(args.project)
    project = None
    try:
        if args.command == "download":
            print(download_once(args.bbox))
            return 0
        if args.command == "review":
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
            review(payload, args.bbox, args.commune_id, args.scope)
            return 0
        project = DemoProject(args.project, args.db_port, args.kafka_port)
        if args.command == "start":
            project.start()
        elif args.command == "remove":
            project.remove()
        elif args.command == "import":
            project.import_file(args.file, args.bbox, args.scope, args.commune_id)
        elif args.command == "refresh":
            project.refresh()
        elif args.command == "status":
            project.status()
        elif args.command in ("env", "consumer"):
            env = project.process_env()
            if args.command == "consumer":
                return subprocess.call([sys.executable,"-B",str(ROOT/"load"/"consumer.py")], cwd=ROOT, env=env)
            for name in ("DATABASE_URL", "KAFKA_BOOTSTRAP", "GROUP_ID"):
                print((f"$env:{name}='{env[name]}'" if args.shell == "powershell" else f"export {name}='{env[name]}'"))
        return 0
    except KeyboardInterrupt:
        print("Interrupted; dedicated demo data preserved. Removal remains explicit.")
        return 130
    except Exception as exc:
        print(f"FAIL demo: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if project:
            project.close()


if __name__ == "__main__":
    raise SystemExit(main())
