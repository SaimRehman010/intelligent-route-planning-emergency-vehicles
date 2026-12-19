"""Six requested A* dispatch scenarios on the real Gulberg road graph."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from astar import a_star_search
from data.places import load_hospitals
from data.road_network import GRAPH_FILE, load_road_network
from graph_utils import best_open_edge, graph_positions
from route_planning import plan_leg, route_distance, route_time
from web_dashboard import create_app


@unittest.skipUnless(GRAPH_FILE.exists(), "Cached Gulberg OSM road graph is required.")
class DispatchWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_road_network()
        cls.positions = graph_positions(cls.graph)
        cls.hospitals = load_hospitals(cls.graph)
        cls.start = int(cls.graph.graph["demo_start_node"])
        cls.incident = int(cls.graph.graph["demo_destination_node"])

    def setUp(self):
        self.graph = self.__class__.graph.copy()
        self.hospitals = load_hospitals(self.graph)
        self.client = TestClient(create_app(self.graph, self.hospitals))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def send_dispatch(self, start=None, incident=None, hospital_id="auto", recalculate=False):
        endpoint = "/api/route/recalculate" if recalculate else "/api/dispatch"
        return self.client.post(endpoint, json={
            "start_node": self.start if start is None else start,
            "emergency_node": self.incident if incident is None else incident,
            "hospital_id": hospital_id,
        })

    def assert_leg_is_valid(self, leg, start, destination):
        self.assertIsNotNone(leg)
        self.assertEqual(leg["start_node"], start)
        self.assertEqual(leg["destination_node"], destination)
        self.assertEqual(leg["path"][0], start)
        self.assertEqual(leg["path"][-1], destination)
        for first, second in zip(leg["path"], leg["path"][1:]):
            self.assertTrue(self.graph.has_edge(first, second), f"Missing directed link {first}->{second}")
            self.assertIsNotNone(best_open_edge(self.graph, first, second))
        self.assertAlmostEqual(leg["travel_time_min"], route_time(self.graph, leg["path"]))
        self.assertAlmostEqual(leg["distance_km"], route_distance(self.graph, leg["path"]))

    def test_1_ambulance_incident_hospital_a(self):
        hospital_a = self.hospitals[0]
        result = self.send_dispatch(hospital_id=hospital_a["id"]).json()
        self.assertTrue(result["success"])
        self.assert_leg_is_valid(result["response_route"], self.start, self.incident)
        self.assertEqual(result["selected_hospital"]["id"], hospital_a["id"])
        self.assertEqual(result["hospital_route"]["hospital"]["id"], hospital_a["id"])
        self.assert_leg_is_valid(
            result["hospital_route"], self.incident, hospital_a["access_node"]
        )

    def test_2_ambulance_incident_hospital_b(self):
        hospital_b = self.hospitals[1]
        result = self.send_dispatch(hospital_id=hospital_b["id"]).json()
        self.assertTrue(result["success"])
        self.assertEqual(result["selected_hospital"]["id"], hospital_b["id"])
        self.assertEqual(result["hospital_route"]["hospital"]["id"], hospital_b["id"])
        self.assert_leg_is_valid(
            result["hospital_route"], self.incident, hospital_b["access_node"]
        )

    def test_3_unreachable_fastest_hospital_is_skipped(self):
        initial = self.send_dispatch().json()
        fastest = initial["selected_hospital"]
        snapshot = {
            (u, v, key): copy.deepcopy(data)
            for u, v, key, data in self.graph.edges(keys=True, data=True)
        }
        access = fastest["access_node"]
        for first, second, _key in (
            list(self.graph.in_edges(access, keys=True))
            + list(self.graph.out_edges(access, keys=True))
        ):
            for data in self.graph[first][second].values():
                data["condition"] = "blocked"
        try:
            result = self.send_dispatch().json()
            self.assertTrue(result["success"])
            self.assertNotEqual(result["selected_hospital"]["id"], fastest["id"])
            self.assertEqual(result["hospital_route"]["hospital"]["id"], result["selected_hospital"]["id"])
            self.assert_leg_is_valid(
                result["hospital_route"], self.incident,
                result["selected_hospital"]["access_node"],
            )
        finally:
            for (first, second, key), data in snapshot.items():
                self.graph[first][second][key].clear()
                self.graph[first][second][key].update(data)

    def test_4_new_incident_recalculates_both_legs(self):
        first = self.send_dispatch().json()
        old_incident = first["emergency_node"]
        candidates = list(self.graph.predecessors(old_incident)) + list(self.graph.successors(old_incident))
        new_incident = None
        for candidate in candidates:
            if candidate == old_incident:
                continue
            ambulance_leg = plan_leg(self.graph, self.positions, self.start, candidate)
            hospital_leg = None
            for hospital in self.hospitals:
                candidate_leg = plan_leg(
                    self.graph, self.positions, candidate, hospital["access_node"]
                )
                if candidate_leg["path"]:
                    hospital_leg = candidate_leg
                    break
            if ambulance_leg["path"] and hospital_leg and hospital_leg["path"]:
                new_incident = candidate
                break
        self.assertIsNotNone(new_incident)
        updated = self.send_dispatch(incident=new_incident, recalculate=True).json()
        self.assertEqual(updated["emergency_node"], new_incident)
        self.assert_leg_is_valid(updated["response_route"], self.start, new_incident)
        self.assert_leg_is_valid(
            updated["hospital_route"], new_incident,
            updated["selected_hospital"]["access_node"],
        )

    def test_5_changing_hospital_changes_exact_second_route_destination(self):
        hospital_a, hospital_b = self.hospitals[:2]
        result_a = self.send_dispatch(hospital_id=hospital_a["id"]).json()
        result_b = self.send_dispatch(hospital_id=hospital_b["id"], recalculate=True).json()
        self.assertEqual(result_a["hospital_route"]["destination_node"], hospital_a["access_node"])
        self.assertEqual(result_b["hospital_route"]["destination_node"], hospital_b["access_node"])
        self.assertEqual(result_b["selected_hospital"]["id"], hospital_b["id"])
        self.assertEqual(result_b["hospital_route"]["hospital"]["id"], hospital_b["id"])
        self.assert_leg_is_valid(result_b["response_route"], self.start, self.incident)
        self.assert_leg_is_valid(
            result_b["hospital_route"], self.incident, hospital_b["access_node"]
        )

    def test_6_blocked_response_road_is_avoided_by_a_star(self):
        first = self.send_dispatch().json()
        original_path = first["response_route"]["path"]
        start, end = original_path[0], original_path[1]
        old_conditions = {
            key: data.get("condition", "normal")
            for key, data in self.graph[start][end].items()
        }
        for data in self.graph[start][end].values():
            data["condition"] = "blocked"
        try:
            result = self.send_dispatch(recalculate=True).json()
            new_path = result["response_route"]["path"]
            self.assertNotEqual(new_path, original_path)
            self.assertNotEqual(new_path[:2], [start, end])
            self.assert_leg_is_valid(result["response_route"], self.start, self.incident)
            self.assert_leg_is_valid(
                result["hospital_route"], self.incident,
                result["selected_hospital"]["access_node"],
            )
        finally:
            for key, condition in old_conditions.items():
                self.graph[start][end][key]["condition"] = condition


if __name__ == "__main__":
    unittest.main()
