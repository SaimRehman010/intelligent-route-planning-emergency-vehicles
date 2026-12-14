"""Checks for the downloaded Gulberg OpenStreetMap drive graph."""

import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import networkx as nx
import osmnx as ox

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from astar import a_star_search, heuristic_is_admissible
from bfs import breadth_first_search
from data.road_network import (
    GRAPH_FILE,
    _read_cached_graph,
    graph_summary,
    load_road_network,
)
from data.visualize_road_network import draw_road_network
from graph_utils import graph_positions
from road_conditions import set_road_condition
from ucs import uniform_cost_search


@unittest.skipUnless(
    GRAPH_FILE.exists(),
    "Run python src/main.py once to download/cache the real OSM road graph.",
)
class RealRoadNetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_road_network()
        cls.positions = graph_positions(cls.graph)
        cls.start = int(cls.graph.graph["demo_start_node"])
        cls.destination = int(cls.graph.graph["demo_destination_node"])

    def test_cached_graph_is_a_geographical_directed_multigraph(self):
        self.assertIsInstance(self.graph, nx.MultiDiGraph)
        self.assertTrue(self.graph.is_directed())
        self.assertGreater(self.graph.number_of_nodes(), 100)
        self.assertEqual(len(self.positions), self.graph.number_of_nodes())
        self.assertTrue(all(-180 <= lon <= 180 for lon, _ in self.positions.values()))
        self.assertTrue(all(-90 <= lat <= 90 for _, lat in self.positions.values()))

    def test_graphml_template_is_cached_but_each_load_is_isolated(self):
        _read_cached_graph.cache_clear()
        with patch("data.road_network.ox.load_graphml", wraps=ox.load_graphml) as reader:
            first = load_road_network()
            second = load_road_network()
        self.assertEqual(reader.call_count, 1)
        first_edge = next(iter(first.edges(keys=True)))
        second_edge = first_edge
        first[first_edge[0]][first_edge[1]][first_edge[2]]["condition"] = "blocked"
        self.assertEqual(
            second[second_edge[0]][second_edge[1]][second_edge[2]]["condition"],
            "normal",
        )

    def test_all_roads_have_positive_distance_and_travel_cost(self):
        self.assertGreater(self.graph.number_of_edges(), 0)
        for _, _, _, data in self.graph.edges(keys=True, data=True):
            self.assertGreater(float(data["distance_km"]), 0)
            self.assertGreater(float(data["travel_time"]), 0)
            self.assertGreater(float(data["speed_kph"]), 0)

    def test_osm_speed_tags_are_distinguished_from_estimates(self):
        summary = graph_summary(self.graph)
        self.assertGreater(summary["known_speed_limit_edges"], 0)
        self.assertGreater(summary["estimated_speed_edges"], 0)
        self.assertEqual(
            summary["known_speed_limit_edges"] + summary["estimated_speed_edges"],
            self.graph.number_of_edges(),
        )
        self.assertEqual(
            summary["known_speed_limit_connections"]
            + summary["estimated_speed_connections"],
            summary["physical_road_connection_count"],
        )

    def test_a_star_and_ucs_return_equal_optimal_costs(self):
        self.assertTrue(heuristic_is_admissible(self.graph, self.positions))
        astar_route, _, _, astar_cost = a_star_search(
            self.graph, self.positions, self.start, [self.destination]
        )
        ucs_route, _, _, ucs_cost = uniform_cost_search(
            self.graph, self.start, [self.destination]
        )
        self.assertTrue(astar_route)
        self.assertTrue(ucs_route)
        self.assertAlmostEqual(astar_cost, ucs_cost, places=9)

    def test_search_follows_an_actual_one_way_link(self):
        one_way_pair = None
        for start, end, _, data in self.graph.edges(keys=True, data=True):
            is_one_way = str(data.get("oneway_restriction", "")).lower() in {
                "true", "yes", "1"
            }
            if is_one_way and not self.graph.has_edge(end, start):
                one_way_pair = (start, end)
                break
        self.assertIsNotNone(one_way_pair, "No one-way road link found in OSM graph.")

        start, destination = one_way_pair
        small_graph = self.graph.subgraph([start, destination]).copy()
        forward, _, _, _ = uniform_cost_search(small_graph, start, [destination])
        reverse, _, _, _ = uniform_cost_search(small_graph, destination, [start])
        bfs_forward, _, _ = breadth_first_search(small_graph, start, [destination])
        bfs_reverse, _, _ = breadth_first_search(small_graph, destination, [start])
        astar_forward, _, _, _ = a_star_search(
            small_graph, graph_positions(small_graph), start, [destination]
        )
        astar_reverse, _, _, _ = a_star_search(
            small_graph, graph_positions(small_graph), destination, [start]
        )
        self.assertEqual(forward, [start, destination])
        self.assertEqual(reverse, [])
        self.assertEqual(bfs_forward, [start, destination])
        self.assertEqual(bfs_reverse, [])
        self.assertEqual(astar_forward, [start, destination])
        self.assertEqual(astar_reverse, [])

    def test_road_condition_multiplier_and_blocking_on_real_edge(self):
        start, destination = next(
            (u, v) for u, v, _, _ in self.graph.edges(keys=True, data=True)
            if not self.graph.has_edge(v, u)
        )
        small_graph = self.graph.subgraph([start, destination]).copy()
        normal_time = float(next(iter(small_graph[start][destination].values()))[
            "normal_travel_time"
        ])
        set_road_condition(small_graph, start, destination, "congested")
        congested_time = float(next(iter(small_graph[start][destination].values()))[
            "travel_time"
        ])
        self.assertAlmostEqual(congested_time, normal_time * 1.5)
        set_road_condition(small_graph, start, destination, "blocked")
        route, _, _, cost = uniform_cost_search(small_graph, start, [destination])
        self.assertEqual(route, [])
        self.assertIsNone(cost)

    def test_blocked_road_is_not_traversed(self):
        start, destination = next(
            (u, v) for u, v, _, _ in self.graph.edges(keys=True, data=True)
            if not self.graph.has_edge(v, u)
        )
        small_graph = self.graph.subgraph([start, destination]).copy()
        for data in small_graph[start][destination].values():
            data["condition"] = "blocked"
        route, _, _, cost = uniform_cost_search(small_graph, start, [destination])
        self.assertEqual(route, [])
        self.assertIsNone(cost)

    def test_real_route_can_be_drawn(self):
        route, _, _, _ = a_star_search(
            self.graph, self.positions, self.start, [self.destination]
        )
        with tempfile.TemporaryDirectory() as temporary_folder:
            image_path = Path(temporary_folder) / "gulberg-route.png"
            figure, axis = draw_road_network(
                self.graph,
                route,
                self.start,
                self.destination,
                save_path=image_path,
                show=False,
            )
            self.assertTrue(image_path.exists())
            self.assertGreater(image_path.stat().st_size, 1000)
            self.assertEqual(len(figure.axes), 1)
            self.assertIn("OpenStreetMap driving network", axis.get_title())
            import matplotlib.pyplot as plt
            plt.close(figure)


if __name__ == "__main__":
    unittest.main()
