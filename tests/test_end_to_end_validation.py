"""End-to-end routing scenarios on the cached real Gulberg OSM graph."""

import sys
import unittest
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from astar import a_star_search, heuristic_is_admissible
from bfs import breadth_first_search
from data.places import load_hospitals
from data.road_network import GRAPH_FILE, load_road_network
from graph_utils import graph_positions
from road_conditions import set_road_condition
from route_planning import fastest_reachable_hospital, plan_leg, route_time
from ucs import uniform_cost_search


@unittest.skipUnless(GRAPH_FILE.exists(), "The cached Gulberg OSM graph is required.")
class GulbergScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_road_network()
        cls.positions = graph_positions(cls.graph)
        cls.start = int(cls.graph.graph["demo_start_node"])
        cls.emergency = int(cls.graph.graph["demo_destination_node"])
        cls.hospitals = load_hospitals(cls.graph)
        cls.hospital_nodes = [item["access_node"] for item in cls.hospitals]

    def setUp(self):
        self.graph = self.__class__.graph.copy()

    def test_scenario_a_normal_route_and_algorithm_objectives(self):
        self.assertTrue(heuristic_is_admissible(self.graph, self.positions))
        astar_path, _, _, astar_cost = a_star_search(
            self.graph, self.positions, self.start, [self.emergency]
        )
        ucs_path, _, _, ucs_cost = uniform_cost_search(
            self.graph, self.start, [self.emergency]
        )
        bfs_path, _, _ = breadth_first_search(
            self.graph, self.start, [self.emergency]
        )
        self.assertTrue(astar_path and ucs_path and bfs_path)
        self.assertAlmostEqual(astar_cost, ucs_cost, places=9)
        self.assertAlmostEqual(route_time(self.graph, astar_path), astar_cost)
        self.assertEqual(len(bfs_path) - 1, nx.shortest_path_length(
            self.graph, self.start, self.emergency
        ))
        self.assertGreaterEqual(astar_cost, 0)

    def test_scenario_b_congestion_increases_edge_cost_and_never_improves_optimum(self):
        normal = plan_leg(self.graph, self.positions, self.start, self.emergency)
        first, second = normal["path"][:2]
        edge = self.graph[first][second]
        normal_edge_time = min(float(data["travel_time"]) for data in edge.values())
        set_road_condition(self.graph, first, second, "congested")
        congested_edge_time = min(float(data["travel_time"]) for data in edge.values())
        congested = plan_leg(self.graph, self.positions, self.start, self.emergency)
        self.assertAlmostEqual(congested_edge_time, normal_edge_time * 1.5)
        self.assertGreaterEqual(congested["travel_time"], normal["travel_time"])

    def test_scenario_c_closure_replans_around_original_fastest_route(self):
        normal = plan_leg(self.graph, self.positions, self.start, self.emergency)
        closed_pairs = list(zip(normal["path"], normal["path"][1:]))
        for first, second in closed_pairs:
            set_road_condition(self.graph, first, second, "blocked")
        rerouted = plan_leg(self.graph, self.positions, self.start, self.emergency)
        self.assertTrue(rerouted["path"])
        self.assertNotEqual(rerouted["path"], normal["path"])
        for first, second in zip(rerouted["path"], rerouted["path"][1:]):
            self.assertNotIn((first, second), closed_pairs)

    def test_scenario_d_multiple_congested_roads_trigger_a_faster_alternative(self):
        normal = plan_leg(self.graph, self.positions, self.start, self.emergency)
        for first, second in zip(normal["path"], normal["path"][1:]):
            set_road_condition(self.graph, first, second, "congested")
        rerouted = plan_leg(self.graph, self.positions, self.start, self.emergency)
        self.assertTrue(rerouted["path"])
        self.assertNotEqual(rerouted["path"], normal["path"])
        self.assertGreater(rerouted["travel_time"], normal["travel_time"])

    def test_scenario_e_unreachable_emergency_is_reported(self):
        for first, second, key in list(self.graph.edges(keys=True)):
            self.graph[first][second][key]["condition"] = "blocked"
        result = plan_leg(self.graph, self.positions, self.start, self.emergency)
        self.assertEqual(result["path"], [])
        self.assertIsNone(result["travel_time"])

    def test_scenario_f_unreachable_fastest_hospital_selects_next_reachable(self):
        initial = fastest_reachable_hospital(
            self.graph, self.positions, self.emergency, self.hospital_nodes
        )
        self.assertGreaterEqual(len(initial), 2)
        first_hospital = initial[0]["hospital"]
        for first, second, key in (
            list(self.graph.in_edges(first_hospital, keys=True))
            + list(self.graph.out_edges(first_hospital, keys=True))
        ):
            self.graph[first][second][key]["condition"] = "blocked"
        remaining = fastest_reachable_hospital(
            self.graph, self.positions, self.emergency, self.hospital_nodes
        )
        self.assertTrue(remaining)
        self.assertNotEqual(remaining[0]["hospital"], first_hospital)


if __name__ == "__main__":
    unittest.main()
