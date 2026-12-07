import json
import unittest

from zones.coverage_map import compute_coverage


class FakeConnection:
    def __init__(self, dict_rows):
        polygon = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
        values = {
            "open_count": 1,
            "area_m2": 100.0,
            "covered_m2": 40.0,
            "covered_geojson": json.dumps(polygon),
            "uncovered_geojson": json.dumps(polygon),
            "covered_empty": False,
            "uncovered_empty": False,
        }
        self.coverage_row = values if dict_rows else tuple(values.values())
        point = {"id": 7, "name": "Test", "lat": 33.6, "lon": -7.6}
        self.points = [point] if dict_rows else [(7, "Test", 33.6, -7.6)]

    def execute(self, query, _params=None):
        return FakeResult(self.coverage_row if "WITH" in query else self.points)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows

    def fetchall(self):
        return self.rows


class CoverageMapTests(unittest.TestCase):
    def test_supports_shared_dict_rows_and_cli_tuple_rows(self):
        for dict_rows in (True, False):
            with self.subTest(dict_rows=dict_rows):
                result = compute_coverage(FakeConnection(dict_rows), 2000)
                self.assertEqual(result["covered_pct"], 40.0)
                self.assertEqual(result["uncovered_pct"], 60.0)
                self.assertEqual(result["open_pharmacies"][0]["id"], 7)
                self.assertEqual(result["radius_m"], 2000)


if __name__ == "__main__":
    unittest.main()
