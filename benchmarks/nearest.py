"""Mesure réelle de nearest, exclusivement dans le PostGIS jetable des tests.

Exécution : python -B benchmarks/nearest.py ; aucune URL de base n'est acceptée.
"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from nearest_environment import NearestEnvironment, require_test_project, validate_config

QUERY_FILE = ROOT / "queries" / "nearest.sql"
REPORT = ROOT / "benchmarks" / "RESULTS.md"
INDEX = "pharmacies_geom_idx"
POSITIONS = (("centre", 33.59, -7.62), ("nord-est", 33.72, -7.43), ("sud-ouest", 33.43, -7.84))
RATES = (5, 50)
SEED = 240024
MAX_WINDOW_SECONDS = 600


def nearest_query(mode):
    """Exactement les fragments de l'API ; la vue et le fichier restent inchangés."""
    where = {"open": "", "24h": "WHERE has_active_24h_duty"}[mode]
    return QUERY_FILE.read_text(encoding="utf-8").format(
        distance_expression="geom <-> here.pt", where=where,
        extra_columns=(", phone, ST_Y(geom::geometry) AS latitude, ST_X(geom::geometry) AS longitude,"
                       " CASE WHEN last_confirmed_at IS NULL THEN NULL"
                       " ELSE GREATEST(floor(extract(epoch FROM now() - last_confirmed_at) / 60), 0)::int"
                       " END AS minutes_ago,"
                       " closed_reports"),
    )


def fictitious_rows(size, rate, seed, anchor):
    if size < 100 or size > 100_000 or rate not in RATES:
        raise ValueError("Taille 100..100000 ; taux 5 ou 50 seulement")
    if anchor.tzinfo is None:
        raise ValueError("La référence de chargement doit être UTC aware")
    rng = random.Random(seed)
    ids = list(range(1, size + 1))
    rng.shuffle(ids)
    active_count = size * rate // 100
    expired_count = size // 5
    active = set(ids[:active_count])
    long_duties = set(ids[:active_count // 2])
    expired = set(ids[active_count:active_count + expired_count])
    pharmacies, duties = [], []
    digest = hashlib.sha256()
    for id_ in range(1, size + 1):
        lat, lon = round(rng.uniform(33.39, 33.79), 8), round(rng.uniform(-7.92, -7.32), 8)
        pharmacies.append((id_, f"BENCH FICTIF {id_}", "Adresse fictive, Casablanca", None,
                           f"SRID=4326;POINT({lon} {lat})"))
        hours = 24 if id_ in long_duties else 12
        category = "active" if id_ in active else "expired" if id_ in expired else "none"
        if category != "none":
            start = anchor - timedelta(hours=6 if category == "active" else 48)
            duties.append((id_, start, start + timedelta(hours=hours), "seed"))
        digest.update(f"{id_}:{lat}:{lon}:{category}:{hours}\n".encode())
    return pharmacies, duties, {
        "active": active_count, "active_24h": len(long_duties), "expired": expired_count,
        "without_duty": size - active_count - expired_count, "sha256": digest.hexdigest(),
    }


class ProtectedDatabase:
    """Aucune connexion externe : vérification Docker ET connexion avant chaque DDL."""

    def __init__(self, environment):
        if not isinstance(environment, NearestEnvironment):
            raise ValueError("REFUSED: NearestEnvironment obligatoire")
        self.environment = environment
        self.conn = environment.conn
        self.guard()
        self.conn.prepare_threshold = None  # Pas de plan préparé réutilisé entre les deux cas.
        self.conn.execute("SET statement_timeout = '30s'")

    def guard(self):
        env = self.environment
        require_test_project(env.project)
        validate_config(env.configuration(), env.project, env.token)
        env.assert_owned()
        containers = env.labelled("containers")
        if len(containers) != 1 or len(env.labelled("networks")) != 1:
            raise RuntimeError("REFUSED: un conteneur et un réseau possédés sont nécessaires")
        data = json.loads(env.run("docker", "inspect", containers[0]))[0]
        bindings = data["NetworkSettings"]["Ports"].get("5432/tcp", [])
        if (not self.conn or self.conn is not env.conn or self.conn.closed or not self.conn.autocommit
                or len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1"):
            raise RuntimeError("REFUSED: connexion ou publication inattendue")
        params = self.conn.info
        if (params.host != "127.0.0.1" or params.port != int(bindings[0]["HostPort"])
                or params.dbname != "nearest_test" or params.user != "nearest_test"):
            raise RuntimeError("REFUSED: connexion hors du conteneur possédé")
        if self.conn.execute("SELECT current_database(), current_user, inet_server_port()").fetchone() != (
                "nearest_test", "nearest_test", 5432):
            raise RuntimeError("REFUSED: identité PostgreSQL inattendue")

    def indexes(self):
        return dict(self.conn.execute(
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY indexname"
        ).fetchall())

    def analyze(self):
        self.guard()
        for table in ("pharmacies", "duty_rota", "confirmations"):
            self.conn.execute("ANALYZE public." + table)

    def set_spatial_index(self, enabled):
        self.guard()  # Obligatoire AVANT tout DROP/CREATE INDEX.
        before = self.indexes()
        present = INDEX in before
        if present and "USING gist (geom)" not in before[INDEX]:
            raise RuntimeError("REFUSED: définition inattendue de l'index spatial")
        if present == enabled:
            return
        self.conn.execute("CREATE INDEX pharmacies_geom_idx ON public.pharmacies USING gist (geom)"
                          if enabled else "DROP INDEX public.pharmacies_geom_idx")
        self.analyze()
        after = self.indexes()
        if ({k: v for k, v in before.items() if k != INDEX}
                != {k: v for k, v in after.items() if k != INDEX} or (INDEX in after) != enabled):
            raise RuntimeError("Autres index modifiés ou état spatial inattendu")

    def load(self, size, rate, seed):
        self.guard()
        anchor = self.conn.execute("SELECT now()").fetchone()[0]
        pharmacies, duties, counts = fictitious_rows(size, rate, seed, anchor)
        self.conn.execute("TRUNCATE public.confirmations, public.duty_rota, public.pharmacies RESTART IDENTITY")
        with self.conn.cursor() as cur:
            with cur.copy("COPY pharmacies(id,name,address,phone,geom) FROM STDIN") as copy:
                for row in pharmacies:
                    copy.write_row(row)
            with cur.copy("COPY duty_rota(pharmacy_id,starts_at,ends_at,source) FROM STDIN") as copy:
                for row in duties:
                    copy.write_row(row)
        self.analyze()
        actual = self.conn.execute("""SELECT count(*), count(*) FILTER (WHERE has_active_24h_duty)
            FROM v_open_now""").fetchone()
        if actual != (counts["active"], counts["active_24h"]):
            raise RuntimeError("Jeu de données inattendu dans v_open_now")
        return counts

    def fingerprint(self):
        return tuple(self.conn.execute(
            "SELECT count(*), md5(COALESCE(string_agg(t::text, '' ORDER BY id), '')) FROM public." + table + " t"
        ).fetchone() for table in ("pharmacies", "duty_rota", "confirmations"))


def equivalent_results(left, right):
    """ORDER BY sans deuxième clé : permutations et frontière LIMIT autorisées aux seules égalités."""
    if len(left) != len(right):
        return False
    if any(not math.isclose(a[6], b[6], rel_tol=1e-12, abs_tol=1e-7) for a, b in zip(left, right)):
        return False
    # distance_m est la 7e colonne ; pour les identifiants communs, toutes les données doivent être égales.
    shared = {r[0]: r for r in left}.keys() & {r[0]: r for r in right}.keys()
    return all(next(r for r in left if r[0] == id_) == next(r for r in right if r[0] == id_) for id_ in shared)


def explain_details(lines):
    text = "\n".join(lines)
    def timing(label):
        match = re.search(rf"{label} Time: ([0-9.]+) ms", text)
        if not match:
            raise RuntimeError("EXPLAIN sans durée serveur")
        return float(match[1])
    used = any(re.search(r"(?:Index(?: Only)? Scan|Bitmap Index Scan).*\b" + INDEX + r"\b", line)
               and "never executed" not in line for line in lines)
    return timing("Execution"), timing("Planning"), used


def summary(values):
    return statistics.median(values), min(values), max(values)


def measure(db, size, rate, indexed, warmup, repeats, deadline):
    measurements = []
    for mode in ("open", "24h"):
        query = nearest_query(mode)
        for position, lat, lon in POSITIONS:
            params = {"lat": lat, "lon": lon, "limit": 3}
            def fetch():
                if time.monotonic() > deadline:
                    raise RuntimeError("Fenêtre de mesure de 600 s dépassée ; rapport non publié")
                return db.conn.execute(query, params, prepare=False).fetchall()
            for _ in range(warmup):
                fetch()
            clients, servers, plannings, usages = [], [], [], []
            expected = None
            for _ in range(repeats):
                started = time.perf_counter()
                rows = fetch()
                clients.append((time.perf_counter() - started) * 1000)
                if expected is not None and not equivalent_results(expected, rows):
                    raise RuntimeError("Résultats instables pendant les répétitions")
                expected = rows
                lines = [r[0] for r in db.conn.execute(
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + query, params, prepare=False).fetchall()]
                server, planning, used = explain_details(lines)
                servers.append(server)
                plannings.append(planning)
                usages.append(used)
            measurements.append({
                "size": size, "rate": rate, "indexed": indexed, "mode": mode, "position": position,
                "client": clients, "server": servers, "planning": plannings, "used": usages,
                "plan": lines, "rows": expected,
            })
    return measurements


def run_scenario(db, size, rate, seed, warmup, repeats):
    db.set_spatial_index(True)
    counts = db.load(size, rate, seed)
    fingerprint = db.fingerprint()
    deadline = time.monotonic() + MAX_WINDOW_SECONDS
    before = db.indexes()
    try:
        with_index = measure(db, size, rate, True, warmup, repeats, deadline)
        db.set_spatial_index(False)
        without_index = measure(db, size, rate, False, warmup, repeats, deadline)
        for left, right in zip(with_index, without_index):
            if (left["position"], left["mode"]) != (right["position"], right["mode"]) or not equivalent_results(left["rows"], right["rows"]):
                raise RuntimeError("Résultats différents avec/sans index")
        if fingerprint != db.fingerprint():
            raise RuntimeError("Les données ont changé entre les deux cas")
        if time.monotonic() > deadline:
            raise RuntimeError("Fenêtre de 600 s dépassée")
    finally:
        db.set_spatial_index(True)  # Seulement l'index possédé, même en cas d'erreur de mesure.
    if before != db.indexes():
        raise RuntimeError("Les définitions d'index n'ont pas été conservées")
    return counts, with_index + without_index


def machine_info(env):
    docker = json.loads(env.run("docker", "info", "--format", "{{json .}}"))
    conn = env.conn
    return {
        "host": platform.platform(), "processor": platform.processor(), "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "docker": {key: docker.get(key) for key in ("ServerVersion", "NCPU", "MemTotal", "Architecture", "OSType")},
        "postgresql": conn.execute("SELECT version()").fetchone()[0],
        "postgis": conn.execute("SELECT postgis_full_version()").fetchone()[0],
        "settings": {key: conn.execute("SHOW " + key).fetchone()[0] for key in
                     ("shared_buffers", "effective_cache_size", "work_mem", "max_parallel_workers_per_gather", "jit")},
    }


def table(rows):
    lines = ["| Taille | Garde active | Filtre | Position fictive | GiST présent | Client méd./min/max ms | Serveur méd./min/max ms | GiST exécuté |",
             "|---:|---:|---|---|---|---|---|---|"]
    for row in rows:
        client = " / ".join(f"{v:.3f}" for v in summary(row["client"]))
        server = " / ".join(f"{v:.3f}" for v in summary(row["server"]))
        lines.append(f"| {row['size']} | {row['rate']} % | {row['mode']} | {row['position']} | "
                     f"{'oui' if row['indexed'] else 'non'} | {client} | {server} | "
                     f"{sum(row['used'])}/{len(row['used'])} |")
    return "\n".join(lines)


def report(rows, datasets, info, args, elapsed, started):
    sha = hashlib.sha256(QUERY_FILE.read_bytes()).hexdigest()
    text = ["# Benchmark nearest — données entièrement fictives", "",
            f"Mesuré le {started.isoformat()} (UTC). Durée totale : {elapsed:.1f} s, démarrage et nettoyage inclus.", "",
            "## Méthode", "",
            f"Commande : `python -B benchmarks/nearest.py --sizes {' '.join(map(str, args.sizes))} "
            f"--seed {args.seed} --warmup {args.warmup} --repeats {args.repeats}`.", "",
            f"- Graine Python fixe : **{args.seed}**. Points uniformes dans le rectangle fictif "
            "latitude 33.39..33.79, longitude -7.92..-7.32 (autour de Casablanca, y compris en mer).",
            "- Deux scénarios : **5 % puis 50 %** des pharmacies en garde ; la moitié de ces gardes "
            "durent exactement 24 h, les autres 12 h. En plus, **20 %** ont une garde expirée ; le reste n'a aucune garde. "
            "Une seule garde par pharmacie concernée, aucune confirmation, aucun vrai téléphone.",
            "- Gardes actives démarrées 6 h avant le chargement (fin au moins 6 h plus tard) ; "
            "gardes expirées depuis au moins 24 h. `now()` reste celui de la vraie vue, en autocommit. "
            "Fenêtre plafonnée à 600 s par paire avec/sans index ; aucune vue ni requête modifiée pour figer le temps.",
            f"- Trois positions : {POSITIONS}. Deux filtres : open et 24h ; LIMIT 3, mêmes fragments que l'API.",
            f"- Requête partagée inchangée : `queries/nearest.sql`, SHA-256 `{sha}`.",
            f"- Pour chaque position/filtre/état : {args.warmup} échauffements, {args.repeats} répétitions. "
            "Chaque répétition mesure un SELECT normal côté client, puis un EXPLAIN ANALYZE séparé côté serveur. "
            "Préparation automatique désactivée dans les deux cas.",
            "- **Client** : temps monotone `execute + fetchall`, incluant échanges Python/Docker/PostgreSQL "
            "et planification, hors connexion, chargement, ANALYZE et affichage. **Serveur** : `Execution Time` "
            "d'EXPLAIN, hors `Planning Time`, transport et décodage Python ; instrumentation EXPLAIN incluse. "
            "Les deux mesures sont distinctes et ne doivent pas être soustraites pour déduire le coût réseau.",
            "- **Cache chaud** : chargement et ANALYZE préalables, échauffements et répétitions ; "
            "pas de purge des caches ni redémarrage. Ordre fixe : index présent puis absent. "
            "ANALYZE sur les trois tables après chargement et après chaque DROP/CREATE du seul GiST.",
            "- Schéma installé par l'environnement existant : SQL 01, 03, 05 et 06, sans seed 02/04/07. "
            "Données du benchmark chargées exclusivement dans un PostGIS tmpfs possédé et vérifié. "
            "Index GiST recréé à la fin de chaque scénario ; tous les autres index conservés.",
            "- Vérifications réussies : mêmes résultats triés à égalité de distance près ; empreintes des "
            "trois tables et définitions des autres index inchangées ; nettoyage limité aux ressources possédées, "
            "ressources Docker préexistantes préservées.", "", "## Machine et versions", "", "```json",
            json.dumps(info, ensure_ascii=False, indent=2), "```", "", "## Jeux fictifs", "",
            "| Taille | Garde active | Actives 12 h | Actives 24 h | Expirées | Sans garde | Empreinte reproductible |",
            "|---:|---:|---:|---:|---:|---:|---|"]
    for size, rate, counts in datasets:
        text.append(f"| {size} | {rate} % | {counts['active']-counts['active_24h']} | "
                    f"{counts['active_24h']} | {counts['expired']} | {counts['without_duty']} | `{counts['sha256']}` |")
    text += ["", "## Mesures", "", "Médiane / minimum / maximum ; chaque ligne garde sa position de test. "
             "« GiST exécuté » compte les EXPLAIN qui exécutent réellement `pharmacies_geom_idx`.", "", table(rows),
             "", "## Lecture des résultats et limites", ""]
    for rate in RATES:
        for size in args.sizes:
            for mode in ("open", "24h"):
                group = [r for r in rows if r["size"] == size and r["rate"] == rate and r["mode"] == mode]
                yes = [r for r in group if r["indexed"]]
                no = [r for r in group if not r["indexed"]]
                a = statistics.median(v for r in yes for v in r["client"])
                b = statistics.median(v for r in no for v in r["client"])
                used, total = sum(sum(r["used"]) for r in yes), sum(len(r["used"]) for r in yes)
                text.append(f"- {size} pharmacies, {rate} % actives, {mode} : médianes client regroupées "
                            f"{a:.3f} ms avec / {b:.3f} ms sans ; ratio sans/avec {b/a:.2f} ; "
                            f"GiST exécuté {used}/{total} fois quand présent.")
    text += ["", "La présence du GiST ne garantit pas son utilisation. `v_open_now` impose aussi les tests "
             "de garde et la dernière confirmation. Le planificateur peut sélectionner d'abord les gardes, "
             "joindre les pharmacies puis trier les distances ; un parcours KNN GiST devient alors moins utile. "
             "Un faible taux de garde peut favoriser cette stratégie ; le scénario à 50 % permet de l'observer.",
             "", "Même avec un parcours GiST, la projection `has_active_24h_duty` peut ajouter un sous-plan "
             "de lecture de duty_rota. Dans les plans contenant `Seq Scan on duty_rota`, ce travail reste "
             "à effectuer ; l'index spatial ne l'accélère pas. Examiner les temps de ces sous-plans "
             "permet d'expliquer une partie du coût résiduel.",
             "", "Si le gain est faible ou le GiST absent des plans, piste à discuter en équipe : étudier un index "
             "sur duty_rota adapté aux périodes de garde. L'unicité existante (pharmacy_id, starts_at) "
             "fournit déjà un index : une nouvelle proposition doit être motivée par ces plans et "
             "une mesure séparée. Aucun index supplémentaire ni migration n'est appliqué ici.",
             "", "Ces données uniformes et sans confirmations ne reproduisent pas une charge réelle. "
             "Stockage tmpfs, caches chauds, statistiques échantillonnées par ANALYZE, ordre des essais, "
             "ordonnanceur, Docker Desktop et charge de la machine influencent les chiffres. "
             "Ce n'est ni un test disque à froid, ni un test de concurrence, ni un temps de réponse mobile/API. "
             "Aucun objectif chiffré du brief n'est présenté comme mesure.",
             "", "## EXPLAIN (ANALYZE, BUFFERS)", "",
             "Dernier EXPLAIN de chaque ligne ; tous les EXPLAIN contribuent aux statistiques serveur ci-dessus."]
    for row in rows:
        text += ["", "<details>", f"<summary>{row['size']} · {row['rate']} % · {row['mode']} · "
                 f"{row['position']} · GiST {'présent' if row['indexed'] else 'absent'}</summary>", "", "```text",
                 *row["plan"], "```", "", "</details>"]
    return "\n".join(text) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1_000, 10_000, 100_000])
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--project", default=None, help="Nom réservé pharmacy-nearest-test-<12 hex> ; jamais une base existante")
    args = parser.parse_args(argv)
    if (any(not 100 <= size <= 100_000 for size in args.sizes) or len(set(args.sizes)) != len(args.sizes)
            or not 1 <= args.warmup <= 10 or not 2 <= args.repeats <= 50):
        parser.error("Tailles uniques 100..100000, warmup 1..10, repeats 2..50")
    environment = NearestEnvironment(args.project)  # Refus avant toute création ou accès Docker.
    started, tick = datetime.now(timezone.utc), time.monotonic()
    rows, datasets = [], []
    failed = False
    try:
        environment.start()
        db = ProtectedDatabase(environment)
        info = machine_info(environment)
        for size in args.sizes:
            for rate in RATES:
                print(f"Données FICTIVES : {size} pharmacies, {rate} % de garde...", flush=True)
                counts, measured = run_scenario(db, size, rate, args.seed, args.warmup, args.repeats)
                rows.extend(measured)
                datasets.append((size, rate, counts))
                print(table(measured), flush=True)
                print("PASS mêmes résultats, mêmes données et autres index conservés.", flush=True)
    except (Exception, KeyboardInterrupt) as exc:
        failed = True
        print(f"FAIL benchmark : {type(exc).__name__} : {exc}", file=sys.stderr, flush=True)
    finally:
        try:
            environment.close()
        except Exception as exc:
            failed = True
            print(f"FAIL cleanup : {type(exc).__name__} : {exc}", file=sys.stderr, flush=True)
    if failed:
        print("RESULTS.md non mis à jour ; aucune mesure partielle présentée comme complète.", flush=True)
        return 1
    REPORT.write_text(report(rows, datasets, info, args, time.monotonic() - tick, started), encoding="utf-8")
    print("Rapport réel écrit : benchmarks/RESULTS.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
