"""Unit tests for congestion-aware A* and the Candidate A dispatch service."""

import sys
import unittest
from pathlib import Path

import networkx as nx
import pandas as pd
from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from astar import a_star_route
from data.historical_congestion_lookup import (
    apply_historical_context,
    build_historical_lookup,
    lookup_historical_multiplier,
)
from emergency_dispatch import plan_emergency_dispatch


def add_edge(graph, start, end, key, length_m, minutes, **extra):
    """Add one directed edge with the attributes used by the route planner."""
    graph.add_edge(
        start,
        end,
        key=key,
        road_length_m=float(length_m),
        base_travel_time_min=float(minutes),
        historical_congestion_multiplier=1.0,
        historical_context_time_min=float(minutes),
        zone_ids=extra.pop("zone_ids", ""),
        road_name=extra.pop("road_name", "test road"),
        **extra,
    )


def basic_graph():
    graph = nx.MultiDiGraph(crs="epsg:4326")
    graph.add_node(1, x=74.0000, y=31.0000)
    graph.add_node(2, x=74.0010, y=31.0000)
    graph.add_node(3, x=74.0020, y=31.0000)
    return graph


def empty_lookup():
    return build_historical_lookup(pd.DataFrame(columns=[
        "origin_zone", "dest_zone", "time_slot", "weather_condition",
        "congestion_multiplier",
    ]))


class CandidateAAStarTests(unittest.TestCase):
    def test_uses_directed_edges_and_does_not_reverse_one_way_road(self):
        graph = basic_graph()
        add_edge(graph, 1, 2, 0, 1000, 2)
        forward = a_star_route(graph, 1, 2)
        reverse = a_star_route(graph, 2, 1)
        self.assertTrue(forward["found"])
        self.assertEqual(forward["path_nodes"], [1, 2])
        self.assertFalse(reverse["found"])

    def test_unreachable_destination_returns_clear_no_route_result(self):
        graph = basic_graph()
        add_edge(graph, 1, 2, 0, 1000, 2)
        result = a_star_route(graph, 1, 3)
        self.assertFalse(result["found"])
        self.assertEqual(result["path_nodes"], [])
        self.assertIsNone(result["travel_time_min"])
        self.assertIn("No directed route", result["message"])

    def test_blocked_edges_are_not_used(self):
        graph = basic_graph()
        add_edge(graph, 1, 2, 0, 1000, 2)
        graph[1][2][0]["condition"] = "blocked"
        result = a_star_route(graph, 1, 2)
        self.assertFalse(result["found"])
        self.assertEqual(result["path_edges"], [])

    def test_selects_lowest_cost_parallel_edge_and_reports_its_key(self):
        graph = basic_graph()
        add_edge(graph, 1, 2, "slow", 1000, 8)
        add_edge(graph, 1, 2, "fast", 1500, 3)
        result = a_star_route(graph, 1, 2)
        self.assertTrue(result["found"])
        self.assertEqual(result["path_edges"][0]["edge_key"], "fast")
        self.assertEqual(result["distance_m"], 1500)
        self.assertEqual(result["travel_time_min"], 3)

    def test_congestion_adjusted_time_changes_route_choice(self):
        graph = basic_graph()
        graph.add_node(4, x=74.0010, y=31.0010)
        add_edge(graph, 1, 3, 0, 2200, 4)
        add_edge(graph, 1, 2, 0, 1100, 3)
        add_edge(graph, 2, 3, 0, 1100, 3)
        graph[1][3][0]["historical_congestion_multiplier"] = 3.0
        graph[1][3][0]["historical_context_time_min"] = 12.0

        result = a_star_route(graph, 1, 3)
        self.assertTrue(result["found"])
        self.assertEqual(result["path_nodes"], [1, 2, 3])
        self.assertAlmostEqual(result["travel_time_min"], 6.0)

    def test_historical_lookup_uses_all_fallback_levels(self):
        data = pd.DataFrame([
            (8, 2, "evening_peak", "clear", 2.0),
            (8, 2, "evening_peak", "rain", 4.0),
            (8, 2, "midday", "clear", 6.0),
        ], columns=[
            "origin_zone", "dest_zone", "time_slot", "weather_condition",
            "congestion_multiplier",
        ])
        lookup = build_historical_lookup(data)
        exact = lookup_historical_multiplier(lookup, 8, 2, "evening_peak", "clear")
        rainy = lookup_historical_multiplier(lookup, 8, 2, "evening_peak", "rain")
        midday = lookup_historical_multiplier(lookup, 8, 2, "midday", "clear")
        pair_time = lookup_historical_multiplier(lookup, 8, 2, "evening_peak", "fog")
        pair = lookup_historical_multiplier(lookup, 8, 2, "night", "fog")
        overall = lookup_historical_multiplier(lookup, 6, 9, "night", "fog")
        self.assertEqual(exact["median_multiplier"], 2.0)
        self.assertEqual(rainy["median_multiplier"], 4.0)
        self.assertEqual(midday["median_multiplier"], 6.0)
        self.assertEqual(exact["observations"], 1)
        self.assertEqual(exact["match_level"], "exact_zone_pair_time_weather")
        self.assertEqual(pair_time["match_level"], "zone_pair_time")
        self.assertEqual(pair["match_level"], "zone_pair")
        self.assertEqual(overall["match_level"], "overall_historical_median")

    def test_geometry_mapped_historical_factor_is_separate_from_base_time(self):
        graph = nx.MultiDiGraph(crs="epsg:4326")
        graph.add_node(1, x=73.999, y=31.0)
        graph.add_node(2, x=74.001, y=31.0)
        graph.add_edge(
            1, 2, key=0,
            geometry=LineString([(73.999, 31.0), (74.001, 31.0)]),
            road_length_m=200.0,
            base_travel_time_min=10.0,
            historical_context_time_min=10.0,
            historical_congestion_multiplier=1.0,
            zone_ids="8;2",
        )
        data = pd.DataFrame([
            (8, 2, "evening_peak", "clear", 2.0),
            (8, 2, "evening_peak", "clear", 4.0),
            (8, 2, "evening_peak", "rain", 8.0),
        ], columns=[
            "origin_zone", "dest_zone", "time_slot", "weather_condition",
            "congestion_multiplier",
        ])
        lookup = build_historical_lookup(data)
        polygons = {
            8: box(73.998, 30.99, 74.0, 31.01),
            2: box(74.0, 30.99, 74.002, 31.01),
        }
        adjusted, _ = apply_historical_context(
            graph, lookup, polygons, "evening_peak", "clear"
        )
        edge = adjusted[1][2][0]
        self.assertEqual(edge["historical_congestion_multiplier"], 3.0)
        self.assertEqual(edge["historical_observations"], 2)
        self.assertEqual(edge["historical_context_time_min"], 30.0)
        self.assertEqual(edge["base_travel_time_min"], 10.0)
        self.assertEqual(graph[1][2][0]["base_travel_time_min"], 10.0)

    def test_hospital_is_selected_by_route_time_not_geographic_distance(self):
        graph = basic_graph()
        graph.add_node(4, x=74.0012, y=31.0)  # closer hospital
        graph.add_node(5, x=74.0040, y=31.0)  # farther hospital
        add_edge(graph, 1, 2, 0, 1000, 2)
        add_edge(graph, 2, 4, 0, 300, 10)
        add_edge(graph, 2, 5, 0, 2000, 5)
        hospitals = [
            {"id": "near", "name": "Near hospital", "latitude": 31.0, "longitude": 74.0012},
            {"id": "fast", "name": "Fast hospital", "latitude": 31.0, "longitude": 74.0040},
        ]

        result = plan_emergency_dispatch(
            graph,
            empty_lookup(),
            {},
            {"latitude": 31.0, "longitude": 74.0},
            {"latitude": 31.0, "longitude": 74.001},
            hospitals,
            "evening_peak",
            "clear",
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["recommended_hospital"]["id"], "fast")
        self.assertEqual(result["incident_to_hospital_leg"]["hospital_id"], "fast")
        self.assertEqual(result["incident_to_hospital_leg"]["path_nodes"][-1], 5)
        self.assertEqual(result["incident_to_hospital_leg"]["travel_time_min"], 5)

    def test_no_reachable_hospital_returns_error_without_substitution(self):
        graph = basic_graph()
        graph.add_node(4, x=74.003, y=31.0)
        add_edge(graph, 1, 2, 0, 1000, 2)
        hospital = {
            "id": "unreachable",
            "name": "Unreachable hospital",
            "latitude": 31.0,
            "longitude": 74.003,
        }
        result = plan_emergency_dispatch(
            graph,
            empty_lookup(),
            {},
            (31.0, 74.0),
            (31.0, 74.001),
            [hospital],
            "evening_peak",
            "clear",
        )
        self.assertFalse(result["success"])
        self.assertIsNone(result["recommended_hospital"])
        self.assertIsNone(result["incident_to_hospital_leg"])
        self.assertIn("no candidate hospital", result["message"].lower())


if __name__ == "__main__":
    unittest.main()
