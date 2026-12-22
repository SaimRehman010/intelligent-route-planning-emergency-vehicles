"""Web API and two-leg route-display checks for the real Gulberg map."""

import sys
import json
import unittest
from pathlib import Path

import networkx as nx
from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from data.places import load_hospitals
from data.road_network import load_road_network
from route_planning import route_distance, route_time
from web_dashboard import create_app
from data.candidate_a_network import (
    CORE_BOUNDS, ZONE_IDS, edge_zone_ids, load_candidate_graph,
    load_zone_polygons, validate_graph,
)
from dataset_loader import load_lahore_traffic_data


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
        self.assertIn("historical_adjusted_route_edges", script.text)
        self.assertIn("ambulance-marker", script.text)
        self.assertIn("emergency-marker", script.text)
        self.assertIn("historical-data-based travel-time estimates", page.text.lower())
        self.assertIn("Array.isArray(body.detail)", script.text)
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
        self.assertEqual(
            {option["name"] for option in plan["hospital_options"]},
            {"Amanat Eye Hospital", "United Christian Hospital"},
        )
        self.assertLess(abs(plan["response_route"]["coordinates"][0][0] - 31.5118161), 0.001)
        self.assertEqual(plan["selected_hospital"]["access_node"], plan["hospital_route"]["destination_node"])
        self.assertEqual(plan["selected_hospital"]["id"], plan["recommended_hospital"]["id"])
        fastest_option = min(plan["hospital_options"], key=lambda option: option["travel_time_min"])
        self.assertEqual(plan["selected_hospital"]["name"], fastest_option["name"])
        self.assertAlmostEqual(plan["total_estimated_travel_time_min"],
                               plan["response_route"]["travel_time_min"] + plan["hospital_route"]["travel_time_min"])
        self.assertAlmostEqual(plan["total_distance_km"],
                               plan["response_route"]["distance_km"] + plan["hospital_route"]["distance_km"])
        self.assertIn("not live", plan["traffic_source"].lower())

    def test_candidate_graph_uses_all_zone_geometries_and_valid_attributes(self):
        graph = self.client.app.state.graph
        zones = self.client.app.state.zone_polygons
        self.assertIsInstance(graph, nx.MultiDiGraph)
        self.assertTrue(graph.is_directed())
        self.assertEqual(CORE_BOUNDS, (74.319185, 31.507129, 74.355856, 31.534385))
        self.assertEqual(set(zones), set(ZONE_IDS))
        for start, end, _key, edge in graph.edges(keys=True, data=True):
            geometry = edge["geometry"]
            actual_memberships = {
                zone_id for zone_id, polygon in zones.items()
                if geometry.intersects(polygon)
            }
            self.assertEqual(edge_zone_ids(edge), actual_memberships, (start, end))
            self.assertGreater(float(edge["road_length_m"]), 0)
            self.assertGreater(float(edge["estimated_speed_kmh"]), 0)
            self.assertEqual(bool(edge["is_context_road"]), not actual_memberships)
        report = validate_graph(
            graph, zones, self.client.app.state.zone_names, "cached Candidate A zones"
        )
        self.assertEqual(report["weak_component_count"], nx.number_weakly_connected_components(graph))
        self.assertEqual(report["largest_component_nodes"], max(map(len, nx.weakly_connected_components(graph))))
        self.assertGreater(report["oneway_tagged_directed_edges"], 0)
        self.assertGreater(report["parallel_directed_endpoint_pairs"], 0)
        self.assertTrue(all(report["zone_counts"][zone]["physical_roads"] > 0 for zone in ZONE_IDS))
        self.assertTrue(all(check["reachable"] for check in report["path_checks"]))

    def test_fresh_candidate_graph_is_saved_and_reused_as_graphml(self):
        import tempfile
        from unittest.mock import patch

        source_graph = nx.MultiDiGraph(crs="epsg:4326")
        source_graph.add_node(1, x=74.0, y=31.0)
        source_graph.add_node(2, x=74.001, y=31.0)
        source_graph.add_edge(
            1, 2, key=0, length=100.0, highway="residential",
            geometry=LineString([(74.0, 31.0), (74.001, 31.0)]),
        )
        zones = {8: box(73.999, 30.999, 74.002, 31.001)}
        with tempfile.TemporaryDirectory() as temp_dir:
            graph_file = Path(temp_dir) / "candidate.graphml"
            with patch("data.candidate_a_network.download_candidate_graph", return_value=source_graph) as download:
                created = load_candidate_graph(graph_file, zones)
                reopened = load_candidate_graph(graph_file, zones)
            self.assertEqual(download.call_count, 1)
            self.assertTrue(graph_file.is_file())
            self.assertTrue(created[1][2][0]["is_context_road"] is False)
            self.assertFalse(reopened[1][2][0]["is_context_road"])
            self.assertIsInstance(reopened[1][2][0]["road_length_m"], float)

    def test_dataset_zone_ids_match_zone_geojson_and_missing_filter_is_rejected(self):
        data = load_lahore_traffic_data()
        data_zone_ids = set(data.origin_zone.dropna().astype(int)) | set(data.dest_zone.dropna().astype(int))
        _, _, zone_file = load_zone_polygons()
        zone_document = json.loads(zone_file.read_text(encoding="utf-8"))
        geojson_zone_ids = {
            int(feature["properties"]["zoneId"])
            for feature in zone_document["features"]
            if feature.get("properties", {}).get("zoneId") not in (None, "")
        }
        self.assertTrue(set(ZONE_IDS).issubset(data_zone_ids))
        self.assertTrue(data_zone_ids.issubset(geojson_zone_ids))
        self.assertEqual(data.attrs["cleaning_summary"]["output_rows"], len(data))
        invalid = self.client.post("/api/candidate/dispatch", json={
            "ambulance_location": {"latitude": 31.5118161, "longitude": 74.3461589},
            "incident_location": {"latitude": 31.5073609, "longitude": 74.3305800},
            "time_slot": "rush_hour_typo", "weather_condition": "clear",
        })
        self.assertEqual(invalid.status_code, 422)


if __name__ == "__main__":
    unittest.main()
