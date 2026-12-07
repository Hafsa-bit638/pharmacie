"""Coverage per arrondissement, zones à renforcer and the official-limits import.

The first three classes use fake connections (no database). The last one needs the project schema
and is skipped unless PHARMACY_TEST_DATABASE_URL is set (it works inside a transaction that is
rolled back, so nothing survives):
    PHARMACY_TEST_DATABASE_URL=postgresql://pharma:pharma@localhost:5432/pharmacy \
        python -B -m unittest tests.test_zones_districts -v
"""

import json
import os
import unittest
import uuid

from zones.districts import compute_districts
from zones.import_districts import GeoJsonError, parse_geojson
from zones.reinforce import MAX_COUNT, compute_reinforcements

URL = os.environ.get("PHARMACY_TEST_DATABASE_URL")


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class DistrictsPureTests(unittest.TestCase):
    def conn(self, rows):
        class Connection:
            def execute(self, query, params=None):
                return FakeResult(rows)
        return Connection()

    def test_sorted_from_the_least_covered_and_values_are_rounded(self):
        rows = [
            {"id": 1, "name": "Anfa", "approximate": True, "area_m2": 20e6, "covered_m2": 15e6,
             "open_pharmacies": 2, "total_pharmacies": 3},
            {"id": 2, "name": "Aïn Chock", "approximate": True, "area_m2": 30e6, "covered_m2": 3.34e6,
             "open_pharmacies": 0, "total_pharmacies": 1},
        ]
        result = compute_districts(self.conn(rows), 3000)
        self.assertEqual([d["name"] for d in result["districts"]], ["Aïn Chock", "Anfa"])
        self.assertEqual(result["districts"][0]["covered_pct"], 11.1)
        self.assertEqual(result["districts"][1]["area_km2"], 20.0)
        self.assertTrue(result["approximate"])

    def test_tuple_rows_clamp_and_zero_area_are_handled(self):
        rows = [(1, "A", False, 10e6, 10.0000001e6, 1, 1), (2, "B", False, 0, 0, 0, 0)]
        result = compute_districts(self.conn(rows), 3000)
        self.assertEqual([(d["name"], d["covered_pct"]) for d in result["districts"]], [("A", 100.0)])
        self.assertFalse(result["approximate"])  # official limits: no warning

    def test_empty_table(self):
        self.assertEqual(compute_districts(self.conn([]), 3000)["districts"], [])


class ReinforcePureTests(unittest.TestCase):
    """A scripted connection: UNCOVERED query, table check, then one answer per greedy step."""

    def conn(self, area=100.0, covered=40.0, steps=(), districts=True):
        script = {"steps": list(steps), "queries": []}

        class Connection:
            def execute(self, query, params=None):
                # Copy lists: the code under test keeps growing its own `excluded` list.
                copy = {k: (list(v) if isinstance(v, list) else v) for k, v in params.items()} if params else params
                script["queries"].append((query, copy))
                if "ST_AsEWKB(ST_Difference(a.geom" in query:
                    return FakeResult([{"area_m2": area, "covered_m2": covered, "uncovered": b"u0"}])
                if "to_regclass" in query:
                    return FakeResult([{"ok": districts}])
                return FakeResult([script["steps"].pop(0)] if script["steps"] else [])
        connection = Connection()
        connection.script = script
        return connection

    @staticmethod
    def step(id_, gain, district="Anfa"):
        return {"id": id_, "name": f"Pharma {id_}", "address": "x", "lat": 33.5, "lon": -7.6,
                "gain_m2": gain, "district": district, "remaining": f"r{id_}".encode()}

    def test_greedy_steps_accumulate_and_use_the_remaining_area(self):
        connection = self.conn(steps=[self.step(7, 20.0), self.step(9, 10.0)])
        result = compute_reinforcements(connection, 3000, 2)
        self.assertEqual(result["current_covered_pct"], 40.0)
        self.assertEqual([(r["rank"], r["id"], r["gain_pct"], r["covered_pct_after"])
                          for r in result["recommendations"]], [(1, 7, 20.0, 60.0), (2, 9, 10.0, 70.0)])
        self.assertEqual(result["final_covered_pct"], 70.0)
        calls = [params for query, params in connection.script["queries"] if "scored" in query]
        self.assertEqual(calls[0]["uncovered"], b"u0")      # first step starts from the uncovered zone
        self.assertEqual(calls[1]["uncovered"], b"r7")      # second step from what is STILL uncovered
        self.assertEqual(calls[1]["excluded"], [7])         # and never picks the same pharmacy

    def test_stops_when_nothing_adds_enough(self):
        result = compute_reinforcements(self.conn(steps=[self.step(7, 20.0), self.step(9, 0.05)]), 3000, 3)
        self.assertEqual([r["id"] for r in result["recommendations"]], [7])

    def test_stops_when_there_is_no_candidate(self):
        self.assertEqual(compute_reinforcements(self.conn(steps=[]), 3000, 3)["recommendations"], [])

    def test_count_is_clamped(self):
        steps = [self.step(i, 5.0) for i in range(1, 10)]
        result = compute_reinforcements(self.conn(steps=steps), 3000, 99)
        self.assertEqual(len(result["recommendations"]), MAX_COUNT)

    def test_no_pharmacy_at_all(self):
        result = compute_reinforcements(self.conn(area=0, covered=0), 3000, 3)
        self.assertEqual((result["current_covered_pct"], result["recommendations"]), (0.0, []))

    def test_without_the_districts_table_the_query_has_no_district(self):
        connection = self.conn(steps=[self.step(7, 20.0, district=None)], districts=False)
        result = compute_reinforcements(connection, 3000, 1)
        self.assertIsNone(result["recommendations"][0]["district"])
        scored = [q for q, _ in connection.script["queries"] if "scored" in q][0]
        self.assertNotIn("FROM districts", scored)

    def test_percentage_never_exceeds_100(self):
        result = compute_reinforcements(self.conn(area=100, covered=90, steps=[self.step(7, 50.0)]), 3000, 1)
        self.assertEqual(result["final_covered_pct"], 100.0)


class ImportGeoJsonTests(unittest.TestCase):
    @staticmethod
    def collection(*features):
        return {"type": "FeatureCollection", "features": list(features)}

    @staticmethod
    def feature(name, geometry_type="Polygon", key="name"):
        coordinates = [[[0, 0], [1, 0], [1, 1], [0, 0]]]
        return {"type": "Feature", "properties": {key: name} if name is not None else {},
                "geometry": {"type": geometry_type, "coordinates": coordinates}}

    def test_valid_file(self):
        rows = parse_geojson(self.collection(self.feature(" Anfa "), self.feature("Maârif", "MultiPolygon")), "name")
        self.assertEqual([name for name, _ in rows], ["Anfa", "Maârif"])
        self.assertEqual(json.loads(rows[0][1])["type"], "Polygon")

    def test_custom_name_field(self):
        self.assertEqual(parse_geojson(self.collection(self.feature("Anfa", key="nom")), "nom")[0][0], "Anfa")

    def test_invalid_files_are_refused(self):
        bad = {
            "not a collection": {"type": "Feature"},
            "no feature": self.collection(),
            "no name": self.collection(self.feature(None)),
            "duplicate": self.collection(self.feature("A"), self.feature("A")),
            "a point": self.collection(self.feature("A", "Point")),
        }
        for label, data in bad.items():
            with self.subTest(label), self.assertRaises(GeoJsonError):
                parse_geojson(data, "name")


@unittest.skipUnless(URL, "set PHARMACY_TEST_DATABASE_URL to run the database tests")
class SpatialDatabaseTests(unittest.TestCase):
    """Three isolated pharmacies: one on duty, two off duty, circles that do not overlap at 2 km."""

    RADIUS = 2000

    def setUp(self):
        import psycopg
        self.conn = psycopg.connect(URL)
        self.addCleanup(self.conn.close)
        self.addCleanup(self.conn.rollback)
        # Inside the transaction only: the whole table is emptied, then rolled back.
        self.conn.execute("DELETE FROM pharmacies")
        self.ids = {}
        for key, lon, lat in (("open", -7.634, 33.580), ("east", -7.534, 33.602), ("west", -7.672, 33.560)):
            self.ids[key] = self.conn.execute(
                "INSERT INTO pharmacies(name,address,geom) VALUES (%s,'test',"
                "ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) RETURNING id",
                (f"ZONES TEST {key}", lon, lat)).fetchone()[0]
        self.conn.execute(
            "INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source) "
            "VALUES (%s, now()-interval '1 hour', now()+interval '11 hours', 'test')", (self.ids["open"],))

    def test_districts_report_coverage_and_counts(self):
        result = compute_districts(self.conn, self.RADIUS)
        by_name = {d["name"]: d for d in result["districts"]}
        self.assertGreater(by_name["Maârif"]["covered_pct"], 0)
        self.assertEqual((by_name["Maârif"]["open_pharmacies"], by_name["Maârif"]["total_pharmacies"]), (1, 1))
        self.assertEqual(by_name["Aïn Sebaâ"]["covered_pct"], 0.0)
        self.assertEqual(by_name["Aïn Sebaâ"]["open_pharmacies"], 0)
        percentages = [d["covered_pct"] for d in result["districts"]]
        self.assertEqual(percentages, sorted(percentages))  # least covered first

    def test_reinforcements_pick_the_two_off_duty_pharmacies(self):
        result = compute_reinforcements(self.conn, self.RADIUS, 3)
        self.assertAlmostEqual(result["current_covered_pct"], 33.3, delta=1.0)
        self.assertEqual({r["id"] for r in result["recommendations"]}, {self.ids["east"], self.ids["west"]})
        self.assertEqual(result["final_covered_pct"], 100.0)  # nothing else to add after both
        self.assertNotIn(self.ids["open"], [r["id"] for r in result["recommendations"]])
        gains = sum(r["gain_pct"] for r in result["recommendations"])
        self.assertAlmostEqual(result["current_covered_pct"] + gains, 100.0, delta=0.3)

    def test_reinforcements_count_one(self):
        result = compute_reinforcements(self.conn, self.RADIUS, 1)
        self.assertEqual(len(result["recommendations"]), 1)
        self.assertAlmostEqual(result["recommendations"][0]["gain_pct"], 33.3, delta=1.0)

    def test_district_name_of_the_recommendation(self):
        east = [r for r in compute_reinforcements(self.conn, self.RADIUS, 3)["recommendations"]
                if r["id"] == self.ids["east"]][0]
        self.assertEqual(east["district"], "Aïn Sebaâ")

    def test_import_replaces_the_zones_atomically(self):
        from zones.import_districts import import_districts
        square = {"type": "Polygon", "coordinates": [[[-7.70, 33.54], [-7.50, 33.54], [-7.50, 33.64],
                                                       [-7.70, 33.64], [-7.70, 33.54]]]}
        import_districts(self.conn, [("Zone officielle", json.dumps(square))], "geojson:test")
        self.assertEqual(self.conn.execute("SELECT name, approximate FROM districts").fetchall(),
                         [("Zone officielle", False)])
        result = compute_districts(self.conn, self.RADIUS)
        self.assertEqual([d["name"] for d in result["districts"]], ["Zone officielle"])
        self.assertFalse(result["approximate"])

    def test_no_off_duty_pharmacy_means_no_recommendation(self):
        self.conn.execute("INSERT INTO duty_rota(pharmacy_id,starts_at,ends_at,source) "
                          "SELECT id, now()-interval '1 hour', now()+interval '5 hours', 'test' FROM pharmacies "
                          "WHERE id <> %s", (self.ids["open"],))
        result = compute_reinforcements(self.conn, self.RADIUS, 3)
        self.assertEqual(result["recommendations"], [])
        self.assertEqual(result["current_covered_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
