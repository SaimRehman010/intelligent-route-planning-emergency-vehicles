"""HTTP integration checks for the real Gulberg dispatch dashboard."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from data.places import load_hospitals
from data.road_network import load_road_network
from web_dashboard import create_app


class WebDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_road_network()
        cls.hospitals = load_hospitals(cls.graph)
        cls.application = create_app(cls.graph, cls.hospitals)
        cls.client = TestClient(cls.application)
        cls.client.__enter__()
        cls.health = cls.client.get("/api/health").json()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_dashboard_and_static_frontend_load(self):
        page = self.client.get("/")
        script = self.client.get("/static/app.js")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Gulberg response map", page.text)
        self.assertEqual(script.status_code, 200)
        self.assertIn("/api/dispatch", script.text)
        self.assertIn("L.canvas", script.text)
        self.assertIn("result.map_updated", script.text)
        styles = self.client.get("/static/styles.css")
        self.assertIn(".dispatch-section { display:block; }", styles.text)

    def test_health_map_and_intersection_features_use_cached_osm_graph(self):
        self.assertEqual(self.health["status"], "ok")
        self.assertEqual(self.health["graph_nodes"], self.graph.number_of_nodes())
        self.assertEqual(self.health["road_segments"], 5876)
        response = self.client.get(
            "/api/map/network", headers={"Accept-Encoding": "gzip"}
        )
        self.assertEqual(response.headers["content-type"], "application/geo+json")
        self.assertEqual(response.headers.get("content-encoding"), "gzip")
        geojson = response.json()
        line_count = sum(feature["geometry"]["type"] == "LineString" for feature in geojson["features"])
        point_count = sum(feature["properties"].get("feature_type") == "intersection" for feature in geojson["features"])
        self.assertEqual(line_count, self.health["road_segments"])
        self.assertEqual(point_count, self.health["intersections"])

    def test_hospital_places_are_osm_sourced_and_availability_is_unknown(self):
        response = self.client.get("/api/hospitals")
        self.assertEqual(response.status_code, 200)
        places = response.json()["hospitals"]
        self.assertGreaterEqual(len(places), 2)
        self.assertTrue(all(item["source"] == "OpenStreetMap via Nominatim" for item in places))
        self.assertTrue(all(item["availability"] is None for item in places))
        self.assertTrue(all(item["capacity"] is None for item in places))

    def test_traffic_endpoint_does_not_claim_live_observations(self):
        response = self.client.get("/api/traffic")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["current_source"], "unavailable")
        self.assertEqual(data["road_level_observations"], 0)
        self.assertIsNone(data["last_update"])
        self.assertFalse(data["sources"]["real_time"]["available"])

    def test_map_snap_rejects_points_far_from_covered_roads(self):
        hospital = self.hospitals[0]
        response = self.client.post("/api/map/snap", json={
            "latitude": hospital["latitude"],
            "longitude": hospital["longitude"],
        })
        self.assertEqual(response.status_code, 200)
        self.assertLess(response.json()["snap_distance_m"], 250)
        outside = self.client.post("/api/map/snap", json={
            "latitude": 30.0, "longitude": 75.0,
        })
        self.assertEqual(outside.status_code, 400)

    def test_default_ambulance_and_emergency_markers_snap_to_their_intersections(self):
        for node_key, latitude_key, longitude_key in (
            ("default_start_node", "default_start_latitude", "default_start_longitude"),
            ("default_emergency_node", "default_emergency_latitude", "default_emergency_longitude"),
        ):
            response = self.client.post("/api/map/snap", json={
                "latitude": self.health[latitude_key],
                "longitude": self.health[longitude_key],
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["node"], self.health[node_key])

    def test_dispatch_uses_astar_ucs_hospitals_and_alternatives_then_recalculates(self):
        payload = {
            "start_node": self.health["default_start_node"],
            "emergency_node": self.health["default_emergency_node"],
            "hospital_id": "auto",
        }
        response = self.client.post("/api/dispatch", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertTrue(result["success"])
        self.assertTrue(result["response_route"]["ucs_verified"])
        self.assertGreater(result["response_route"]["travel_time_min"], 0)
        self.assertGreater(result["response_route"]["distance_km"], 0)
        self.assertIsNotNone(result["recommended_hospital"])
        self.assertGreaterEqual(len(result["alternatives"]), 1)
        alternative_times = [
            item["travel_time_min"] for item in result["alternatives"]
        ]
        self.assertEqual(alternative_times, sorted(alternative_times))
        self.assertTrue(all(
            travel_time >= result["response_route"]["travel_time_min"]
            for travel_time in alternative_times
        ))

        recalculated = self.client.post("/api/route/recalculate", json=payload)
        self.assertEqual(recalculated.status_code, 200, recalculated.text)
        self.assertFalse(recalculated.json()["route_changed"])

    def test_dispatch_reports_no_route_and_invalid_intersections(self):
        payload = {
            "start_node": self.health["default_start_node"],
            "emergency_node": self.health["default_emergency_node"],
        }
        old_conditions = []
        for start, end, key, data in self.graph.edges(keys=True, data=True):
            old_conditions.append((start, end, key, data.get("condition", "normal")))
            data["condition"] = "blocked"
        try:
            no_route = self.client.post("/api/dispatch", json=payload)
        finally:
            for start, end, key, condition in old_conditions:
                self.graph[start][end][key]["condition"] = condition
        self.assertEqual(no_route.status_code, 200)
        self.assertFalse(no_route.json()["success"])

        invalid = self.client.post("/api/dispatch", json={
            "start_node": -1, "emergency_node": 123,
        })
        self.assertEqual(invalid.status_code, 400)

    def test_analytics_returns_dataset_model_and_real_graph_measurements(self):
        response = self.client.get("/api/analytics")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["historical"]["records"], 722)
        self.assertEqual(len(data["algorithms"]), 3)
        self.assertTrue(all("median_ms" in row for row in data["algorithms"]))
        self.assertIn("results", data["model_metrics"])


if __name__ == "__main__":
    unittest.main()
