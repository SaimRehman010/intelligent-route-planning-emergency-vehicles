"""Focused checks for routing, traffic conditions, and search comparison."""

import unittest
import sys
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from algorithm_comparison import evaluate_scenarios
from astar import a_star_search
from bfs import breadth_first_search
from city_map import create_city_map
from road_conditions import set_road_condition
from route_planning import (
    fastest_reachable_hospital,
    plan_emergency_route,
    plan_leg,
    route_time,
)
from search_algorithms import astar_route, bfs_route, ucs_route
from ucs import uniform_cost_search


class RoutePlanningTests(unittest.TestCase):
    def setUp(self):
        self.graph, self.positions, self.start, self.emergency, self.hospitals = create_city_map()

    def test_a_star_matches_ucs_cost_for_every_pair(self):
        for start in self.graph.nodes:
            for goal in self.graph.nodes:
                route, _, _, cost = a_star_search(
                    self.graph, self.positions, start, [goal]
                )
                expected = nx.shortest_path_length(
                    self.graph, start, goal, weight="travel_time"
                )
                self.assertTrue(route)
                self.assertEqual(cost, expected)

    def test_dispatch_selects_route_and_fastest_reachable_hospital(self):
        plan = plan_emergency_route(
            self.graph, self.positions, self.start, self.emergency, self.hospitals
        )
        self.assertTrue(plan["success"])
        self.assertTrue(plan["response_leg"]["verified"])
        options = fastest_reachable_hospital(
            self.graph, self.positions, self.emergency, self.hospitals
        )
        self.assertTrue(options)
        self.assertEqual(plan["recommended_hospital"], options[0]["hospital"])
        self.assertEqual(plan["response_leg"]["travel_time"], route_time(self.graph, plan["response_leg"]["path"]))

    def test_congestion_changes_edge_time_and_is_reversible(self):
        normal = self.graph[2][3]["normal_travel_time"]
        set_road_condition(self.graph, 2, 3, "congested")
        self.assertEqual(self.graph[2][3]["condition"], "congested")
        self.assertEqual(self.graph[2][3]["travel_time"], normal * 1.5)
        set_road_condition(self.graph, 2, 3, "normal")
        self.assertEqual(self.graph[2][3]["travel_time"], normal)

    def test_blocked_roads_are_skipped_and_replanning_finds_an_alternative(self):
        initial = plan_leg(self.graph, self.positions, self.start, self.emergency)
        first, second = initial["path"][0], initial["path"][1]
        set_road_condition(self.graph, first, second, "blocked")
        replanned = plan_leg(self.graph, self.positions, self.start, self.emergency)
        self.assertTrue(replanned["path"])
        self.assertNotEqual(replanned["path"], initial["path"])
        for a, b in zip(replanned["path"], replanned["path"][1:]):
            self.assertNotEqual(self.graph[a][b]["condition"], "blocked")

    def test_no_route_is_reported_when_all_roads_are_blocked(self):
        for first, second in list(self.graph.edges):
            set_road_condition(self.graph, first, second, "blocked")
        plan = plan_emergency_route(
            self.graph, self.positions, self.start, self.emergency, self.hospitals
        )
        self.assertFalse(plan["success"])
        self.assertIn("No open route", plan["message"])

    def test_compatibility_helpers_reuse_the_dedicated_searches(self):
        self.assertEqual(
            bfs_route(self.graph, self.start, self.emergency),
            breadth_first_search(self.graph, self.start, [self.emergency])[0],
        )
        self.assertEqual(
            ucs_route(self.graph, self.start, self.emergency),
            uniform_cost_search(self.graph, self.start, [self.emergency])[0],
        )
        self.assertEqual(
            astar_route(self.graph, self.positions, self.start, self.emergency),
            a_star_search(self.graph, self.positions, self.start, [self.emergency])[0],
        )

    def test_comparison_repeats_all_algorithms_in_each_scenario(self):
        table = evaluate_scenarios(
            self.graph, self.positions, self.start, self.emergency, repeats=2
        )
        self.assertEqual(len(table), 9)
        self.assertEqual(table["Algorithm"].nunique(), 3)
        self.assertEqual(table["Scenario"].nunique(), 3)
        self.assertTrue((table["Median time (ms)"] >= 0).all())


if __name__ == "__main__":
    unittest.main()
