"""PostGIS jetable réservé aux tests nearest ; indépendant du Compose du dépôt.

Aucun montage du dépôt, aucun volume persistant, aucun accès à DATABASE_URL hérité.
Les seuls conteneurs/réseaux supprimables portent le projet ET le jeton du test.
"""

import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
PROJECT_PATTERN = r"pharmacy-nearest-test-[0-9a-f]{12}"
OWNER_LABEL = "night-pharmacy.nearest-test"


def require_test_project(project):
    if not re.fullmatch(PROJECT_PATTERN, project):
        raise ValueError("REFUSED: project must be pharmacy-nearest-test-<12 hex digits>")
    if not __debug__:
        raise ValueError("REFUSED: safety checks require Python without -O")


def validate_config(config, project, token):
    require_test_project(project)
    if config.get("name") != project or set(config.get("services", {})) != {"db"}:
        raise ValueError("REFUSED: unexpected Compose project/services")
    service = config["services"]["db"]
    expected_keys = {"image", "environment", "command", "tmpfs", "ports", "labels", "healthcheck"}
    if service.get("image") != "postgis/postgis:16-3.4" or set(service) - expected_keys:
        raise ValueError("REFUSED: unexpected image or service options")
    if service.get("container_name") or service.get("volumes"):
        raise ValueError("REFUSED: named container or volume/bind mount")
    if service.get("tmpfs") != ["/var/lib/postgresql/data"]:
        raise ValueError("REFUSED: database must use disposable tmpfs")
    ports = service.get("ports", [])
    if ports != [{"target": 5432, "host_ip": "127.0.0.1"}]:
        raise ValueError("REFUSED: only a dynamic loopback port is allowed")
    if service.get("labels", {}).get(OWNER_LABEL) != token:
        raise ValueError("REFUSED: missing test ownership label")
    if config.get("volumes"):
        raise ValueError("REFUSED: persistent volumes")
    networks = config.get("networks", {})
    if set(networks) != {"default"}:
        raise ValueError("REFUSED: unexpected networks")
    network = networks["default"]
    if network.get("name") or network.get("external") or network.get("labels", {}).get(OWNER_LABEL) != token:
        raise ValueError("REFUSED: shared or unlabelled network")


class NearestEnvironment:
    def __init__(self, project=None):
        self.project = "pharmacy-nearest-test-" + uuid.uuid4().hex[:12] if project is None else project
        require_test_project(self.project)  # Before any file, Docker or DB operation.
        self.token = uuid.uuid4().hex
        self.password = secrets.token_urlsafe(24)
        self.claimed = False
        self.conn = None
        self.url = None
        self.temp = None
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("COMPOSE_", "PG")) and k != "DATABASE_URL"}

    def run(self, *args, **kwargs):
        result = subprocess.run(args, cwd=ROOT, env=self.env, text=True,
                                capture_output=True, timeout=kwargs.pop("timeout", 120), **kwargs)
        if result.returncode:
            # No DSN or password is ever passed as a command argument.
            raise RuntimeError(f"Test command failed ({result.returncode}): {result.stderr}")
        return result.stdout

    def compose(self, *args):
        require_test_project(self.project)
        return self.run("docker", "compose", "--project-name", self.project,
                        "--env-file", str(self.empty_env), "-f", str(self.compose_file), *args,
                        timeout=240)

    def resources(self):
        return {
            "containers": set(self.run("docker", "ps", "-aq", "--no-trunc").split()),
            "networks": set(self.run("docker", "network", "ls", "-q", "--no-trunc").split()),
            "volumes": set(self.run("docker", "volume", "ls", "-q").split()),
        }

    def labelled(self, kind):
        command = {"containers": ("ps", "-aq", "--no-trunc"),
                   "networks": ("network", "ls", "-q", "--no-trunc"),
                   "volumes": ("volume", "ls", "-q")}[kind]
        return self.run("docker", *command, "--filter", f"label=com.docker.compose.project={self.project}").split()

    def assert_owned(self):
        require_test_project(self.project)
        if not self.claimed:
            raise RuntimeError("REFUSED: test namespace not claimed")
        containers = self.labelled("containers")
        for container in containers:
            data = json.loads(self.run("docker", "inspect", container))[0]
            labels = data["Config"]["Labels"]
            if container in self.baseline["containers"] or labels.get(OWNER_LABEL) != self.token:
                raise RuntimeError("REFUSED: container is not owned by this test")
            if any(m["Type"] != "tmpfs" for m in data["Mounts"]):
                raise RuntimeError("REFUSED: database has a non-tmpfs mount")
        if self.labelled("volumes"):
            raise RuntimeError("REFUSED: unexpected project volume")
        for network in self.labelled("networks"):
            data = json.loads(self.run("docker", "network", "inspect", network))[0]
            if network in self.baseline["networks"] or data["Labels"].get(OWNER_LABEL) != self.token:
                raise RuntimeError("REFUSED: network is not owned by this test")
            if not set((data.get("Containers") or {}).keys()) <= set(containers):
                raise RuntimeError("REFUSED: foreign container attached to test network")

    def configuration(self):
        require_test_project(self.project)
        return {
            "name": self.project,
            "services": {"db": {
                "image": "postgis/postgis:16-3.4",
                "environment": {"POSTGRES_DB": "nearest_test", "POSTGRES_USER": "nearest_test",
                                "POSTGRES_PASSWORD": self.password},
                "command": ["postgres", "-c", "timezone=UTC"],
                "tmpfs": ["/var/lib/postgresql/data"],
                "ports": [{"target": 5432, "host_ip": "127.0.0.1"}],
                "labels": {OWNER_LABEL: self.token},
                # The image's temporary init server only listens on its Unix socket.
                # Wait for TCP, the same transport used by the API and test client.
                "healthcheck": {"test": ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U nearest_test -d nearest_test"],
                                "interval": "2s", "timeout": "3s", "retries": 40},
            }},
            "networks": {"default": {"labels": {OWNER_LABEL: self.token}}},
        }

    def start(self):
        config = self.configuration()
        validate_config(config, self.project, self.token)
        self.baseline = self.resources()  # Also fails safely if Docker is stopped.
        if any(self.labelled(kind) for kind in self.baseline):
            raise RuntimeError("REFUSED: test project already has resources")
        names = self.run("docker", "ps", "-a", "--format", "{{.Names}}").split()
        if any(name.startswith(self.project + "-") for name in names):
            raise RuntimeError("REFUSED: container name collision")
        network_names = self.run("docker", "network", "ls", "--format", "{{.Name}}").split()
        if self.project + "_default" in network_names:
            raise RuntimeError("REFUSED: network name collision")
        self.temp = tempfile.TemporaryDirectory(prefix=self.project + "-")
        self.directory = Path(self.temp.name)
        self.empty_env = self.directory / "empty.env"
        self.empty_env.write_text("# Test-owned environment\n", encoding="utf-8")
        self.compose_file = self.directory / "compose.json"
        self.compose_file.write_text(json.dumps(config), encoding="utf-8")
        self.claimed = True
        self.compose("up", "-d", "--wait", "--wait-timeout", "120", "db")
        self.assert_owned()
        container = self.labelled("containers")[0]
        data = json.loads(self.run("docker", "inspect", container))[0]
        bindings = data["NetworkSettings"]["Ports"]["5432/tcp"]
        if len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1":
            raise RuntimeError("REFUSED: unexpected published database address")
        self.port = int(bindings[0]["HostPort"])
        self.url = make_conninfo(host="127.0.0.1", port=self.port, dbname="nearest_test",
                                 user="nearest_test", password=self.password, connect_timeout=3)
        deadline = time.monotonic() + 30
        while True:
            try:
                self.conn = psycopg.connect(self.url, autocommit=True)
                break
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)
        if self.conn.execute("SELECT current_database(), to_regclass('pharmacies')").fetchone() != ("nearest_test", None):
            raise RuntimeError("REFUSED: test database was not empty")
        for filename in ("01_schema.sql", "03_duty_and_confirmations.sql", "05_osm_id.sql", "06_open_now_without_is_24h.sql",
                         "08_closed_quorum.sql"):
            self.conn.execute((ROOT / "sql" / filename).read_text(encoding="utf-8"))
        self.seed_four()
        print(f"Isolated PostGIS ready: {self.project}; loopback port {self.port}; tmpfs only.", flush=True)

    def seed_four(self):
        self.assert_owned()
        # Only this test-owned DB. No root seed, OSM data or developer DB is used.
        self.conn.execute("DELETE FROM confirmations; DELETE FROM duty_rota; DELETE FROM pharmacies")
        for id_, lat, phone, hours in ((1, 33.600, None, 24), (2, 33.610, "0000000000", 12),
                                       (3, 33.620, None, 12), (4, 33.630, "0000000000", 24)):
            self.conn.execute("""INSERT INTO pharmacies(id,name,address,phone,geom)
                VALUES (%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(-7.62,%s),4326)::geography)""",
                (id_, f"NEAREST DEMO {id_}", "Adresse fictive de test", phone, lat))
            self.conn.execute("""INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source)
                VALUES (%s,now()-interval '1 hour',now()-interval '1 hour'+%s*interval '1 hour','seed')""",
                (id_, hours))

    def close(self):
        if self.conn:
            self.conn.close()
        try:
            if self.claimed:
                self.assert_owned()
                self.compose("down", "--timeout", "5")
                if any(self.labelled(kind) for kind in self.baseline):
                    raise RuntimeError("Test resources remain")
                after = self.resources()
                for kind, previous in self.baseline.items():
                    if not previous <= after[kind]:
                        raise RuntimeError(f"Pre-existing {kind} disappeared")
                print("PASS cleanup: only test-owned resources removed; pre-existing resources preserved.", flush=True)
        finally:
            if self.temp:
                self.temp.cleanup()
