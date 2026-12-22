"""Web API and two-leg route-display checks for the real Gulberg map."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from data.places import load_hospitals
from data.road_network import load_road_network
from route_planning import route_distance, route_time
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


    def dispatch(self, start=None, emergency=None, hospital_id="auto"):
        return self.client.post("/api/dispatch", json={
            "start_node": start if start is not None else self.health["default_start_node"],
            "emergency_node": emergency if emergency is not None else self.health["default_emergency_node"],
            "hospital_id": hospital_id,
        })

    def test_page_and_frontend_show_two_a_star_routes(self):
        page = self.client.get("/")
        script = self.client.get("/static/app.js")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Lahore Dispatch", page.text)
        self.assertIn("Ambulance → incident", page.text)
        self.assertIn("Incident → hospital", page.text)
        self.assertNotIn("analytics", page.text.lower())
        self.assertEqual(script.status_code, 200)
        self.assertIn('routeLine(result.response_route, "#1976d2")', script.text)
        self.assertIn('routeLine(result.hospital_route, "#198754")', script.text)
        self.assertIn('"/api/candidate/dispatch"', script.text)
        self.assertNotIn("hospital-select", page.text)
        self.assertIn('id="time-slot"', page.text)
        self.assertIn('id="weather"', page.text)
        self.assertIn("Historical zone-pair congestion medians", script.text)
        styles = self.client.get("/static/styles.css")
        self.assertIn(".response-card", styles.text)
        self.assertIn("@media (max-width: 700px)", styles.text)

    def test_health_and_geographical_snap(self):
        self.assertEqual(self.health["status"], "ok")
        self.assertEqual(self.health["graph_nodes"], self.graph.number_of_nodes())
        self.assertEqual(self.health["road_segments"], 5876)
        for node_key, latitude_key, longitude_key in (
            ("default_start_node", "default_start_latitude", "default_start_longitude"),
            ("default_emergency_node", "default_emergency_latitude", "default_emergency_longitude"),
        ):
            snap = self.client.post("/api/map/snap", json={
                "latitude": self.health[latitude_key],
                "longitude": self.health[longitude_key],
            })
            self.assertEqual(snap.status_code, 200)
            self.assertEqual(snap.json()["node"], self.health[node_key])

    def test_map_geojson_contains_actual_roads_and_intersections(self):
        response = self.client.get("/api/map/network", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(response.headers["content-type"], "application/geo+json")
        self.assertEqual(response.headers.get("content-encoding"), "gzip")
        features = response.json()["features"]
        self.assertTrue(any(item["geometry"]["type"] == "LineString" for item in features))
        self.assertTrue(any(item["properties"].get("feature_type") == "intersection" for item in features))

    def test_hospital_locations_use_valid_road_access_nodes(self):
        response = self.client.get("/api/hospitals")
        hospitals = response.json()["hospitals"]
        self.assertGreaterEqual(len(hospitals), 2)
        for hospital in hospitals:
            self.assertIn(hospital["access_node"], self.graph)
            node = self.graph.nodes[hospital["access_node"]]
            self.assertAlmostEqual(hospital["access_latitude"], float(node["y"]))
            self.assertAlmostEqual(hospital["access_longitude"], float(node["x"]))
            self.assertIsNone(hospital["availability"])
            self.assertIsNone(hospital["capacity"])

    def test_automatic_hospital_is_fastest_and_both_route_endpoints_match(self):
        start = self.health["default_start_node"]
        incident = self.health["default_emergency_node"]
        response = self.dispatch(start, incident)
        self.assertEqual(response.status_code, 200, response.text)
        plan = response.json()
        self.assertTrue(plan["success"])
        self.assertEqual(plan["response_route"]["path"][0], start)
        self.assertEqual(plan["response_route"]["path"][-1], incident)
        self.assertEqual(plan["response_route"]["start_node"], start)
        self.assertEqual(plan["response_route"]["destination_node"], incident)

        selected = plan["selected_hospital"]
        hospital_route = plan["hospital_route"]
        self.assertEqual(selected["id"], plan["recommended_hospital"]["id"])
        self.assertEqual(hospital_route["hospital"]["id"], selected["id"])
        self.assertEqual(hospital_route["path"][0], incident)
        self.assertEqual(hospital_route["path"][-1], selected["access_node"])
        self.assertEqual(hospital_route["destination_node"], selected["access_node"])
        self.assertAlmostEqual(
            plan["response_route"]["travel_time_min"],
            route_time(self.graph, plan["response_route"]["path"]),
        )
        self.assertAlmostEqual(
            hospital_route["travel_time_min"], route_time(self.graph, hospital_route["path"])
        )
        self.assertAlmostEqual(
            hospital_route["distance_km"], route_distance(self.graph, hospital_route["path"])
        )
        first_point = hospital_route["coordinates"][0]
        last_point = hospital_route["coordinates"][-1]
        self.assertEqual(first_point, [float(self.graph.nodes[incident]["y"]), float(self.graph.nodes[incident]["x"])])
        self.assertEqual(last_point, [selected["access_latitude"], selected["access_longitude"]])

    def test_manually_selected_hospital_id_matches_second_route(self):
        start = self.health["default_start_node"]
        incident = self.health["default_emergency_node"]
        for hospital in self.hospitals:
            with self.subTest(hospital=hospital["id"]):
                response = self.dispatch(start, incident, hospital["id"])
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual(result["selected_hospital"]["id"], hospital["id"])
                self.assertEqual(result["hospital_route"]["hospital"]["id"], hospital["id"])
                self.assertEqual(result["hospital_route"]["start_node"], incident)
                self.assertEqual(result["hospital_route"]["destination_node"], hospital["access_node"])

    def test_traffic_status_does_not_claim_a_live_feed(self):
        traffic = self.client.get("/api/traffic").json()
        self.assertEqual(traffic["current_source"], "unavailable")
        self.assertEqual(traffic["road_level_observations"], 0)
        self.assertFalse(traffic["sources"]["real_time"]["available"])

    def test_invalid_or_off_map_nodes_return_clear_errors(self):
        invalid = self.client.post("/api/dispatch", json={"start_node": -1, "emergency_node": 123})
        self.assertEqual(invalid.status_code, 400)
        far_away = self.client.post("/api/map/snap", json={"latitude": 30, "longitude": 75})
        self.assertEqual(far_away.status_code, 400)


class CandidateDashboardTests(unittest.TestCase):
    """Exercise the dashboard's Candidate A UI API against local cached data."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(create_app(candidate_mode=True))
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_candidate_map_and_historical_dispatch(self):
        collection = self.client.get("/api/map/network").json()
        kinds = {feature["properties"].get("feature_type") for feature in collection["features"]}
        self.assertTrue({"road", "intersection", "zone", "study_area"}.issubset(kinds))
        self.assertTrue(any(feature["properties"].get("is_context_road") for feature in collection["features"] if feature["properties"].get("feature_type") == "road"))
        result = self.client.post("/api/candidate/dispatch", json={
            "ambulance_location": {"latitude": 31.5118161, "longitude": 74.3461589},
            "incident_location": {"latitude": 31.5073609, "longitude": 74.3305800},
            "time_slot": "evening_peak", "weather_condition": "clear",
        })
        self.assertEqual(result.status_code, 200, result.text)
        plan = result.json()
        self.assertTrue(plan["success"])
        self.assertLess(abs(plan["response_route"]["coordinates"][0][0] - 31.5118161), 0.001)
        self.assertEqual(plan["selected_hospital"]["access_node"], plan["hospital_route"]["destination_node"])
        self.assertEqual(plan["selected_hospital"]["id"], plan["recommended_hospital"]["id"])
        self.assertAlmostEqual(plan["total_estimated_travel_time_min"],
                               plan["response_route"]["travel_time_min"] + plan["hospital_route"]["travel_time_min"])
        self.assertIn("not live", plan["traffic_source"].lower())


if __name__ == "__main__":
    unittest.main()
