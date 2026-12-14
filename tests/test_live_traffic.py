"""Tests for live-feed validation, OSM matching, API refresh, and replanning."""

from datetime import datetime, timedelta, timezone
import sys
import unittest
from pathlib import Path

import networkx as nx
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient
from astar import heuristic_is_admissible
from route_planning import plan_leg
from services.traffic_providers import (
    JsonTrafficFeedProvider,
    TrafficFeedError,
    apply_live_observations,
    validate_feed_payload,
)
from web_dashboard import create_app


def feed(observations, source="Test Traffic Authority"):
    return {
        "source": source,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "observations": observations,
    }


def observation(way_id, **values):
    return {"osm_way_id": way_id, **values}


def small_graph():
    graph = nx.MultiDiGraph(crs="EPSG:4326")
    graph.graph.update({
        "demo_start_node": 1,
        "demo_destination_node": 4,
        "coverage_location": "Test Gulberg graph",
        "requested_radius_m": 2500,
    })
    for node, (longitude, latitude) in {
        1: (74.34, 31.51), 2: (74.341, 31.51),
        3: (74.34, 31.511), 4: (74.341, 31.511),
    }.items():
        graph.add_node(node, x=longitude, y=latitude, street_count=3)

    def add_edge(start, end, way_id, distance_m=100, minutes=0.5):
        graph.add_edge(
            start, end, key=0, osmid=way_id, length=distance_m,
            distance_m=distance_m, distance_km=distance_m / 1000,
            speed_kph=12, speed_limit_known=False, speed_source="test estimate",
            road_type="residential", road_name=f"Test Road {way_id}",
            highway="residential", maxspeed=None, oneway=False,
            oneway_restriction="False", travel_time_seconds=minutes * 60,
            normal_travel_time=minutes, travel_time=minutes,
            condition="normal", traffic_multiplier=1.0,
        )

    add_edge(1, 2, 101)
    add_edge(2, 4, 102)
    add_edge(1, 3, 103, 300, 1.5)
    add_edge(3, 4, 104, 300, 1.5)
    return graph


class FakeProvider:
    configured = True
    source_name = "Authorized sample feed"

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.current = None
        self.error = None

    def fetch(self, force=False):
        if self.current is None or (force and self.payloads):
            if self.payloads:
                self.current = self.payloads.pop(0)
            else:
                self.current = None
                self.error = "sample provider failure"
        return self.current

    def status(self):
        return {
            "configured": True,
            "provider": self.source_name,
            "last_success": self.current.get("observed_at") if self.current else None,
            "last_attempt": None,
            "error": self.error,
        }


class LiveTrafficTests(unittest.TestCase):
    def test_observation_validation_rejects_stale_unzoned_or_unverified_closures(self):
        stale = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with self.assertRaisesRegex(TrafficFeedError, "too old"):
            validate_feed_payload(feed([observation(101, observed_at=stale)]))
        with self.assertRaisesRegex(TrafficFeedError, "OpenStreetMap way ID"):
            validate_feed_payload(feed([{"condition": "congested"}]))
        with self.assertRaisesRegex(TrafficFeedError, "closure_verified"):
            validate_feed_payload(feed([observation(101, condition="blocked")]))

    def test_exact_osm_way_speed_updates_cost_but_preserves_distance_and_baseline(self):
        graph = small_graph()
        result = apply_live_observations(
            graph,
            feed([observation(101, condition="congested", speed_kph=2.0)]),
        )
        edge = graph[1][2][0]
        self.assertEqual(result["mapped_edge_count"], 1)
        self.assertEqual(edge["condition"], "congested")
        self.assertAlmostEqual(edge["distance_m"], 100)
        self.assertAlmostEqual(edge["normal_travel_time"], 0.5)
        self.assertAlmostEqual(edge["travel_time"], 3.0)
        self.assertEqual(edge["traffic_source"], "Test Traffic Authority")

    def test_unmatched_osm_id_is_skipped_without_changing_any_edge(self):
        graph = small_graph()
        result = apply_live_observations(
            graph, feed([observation(999_999, condition="heavy", speed_kph=4)])
        )
        self.assertEqual(result["mapped_edge_count"], 0)
        self.assertEqual(result["skipped_osm_way_ids"], [999_999])
        self.assertEqual(graph[1][2][0]["travel_time"], 0.5)

    def test_invalid_batch_cannot_partially_change_graph_weights(self):
        graph = small_graph()
        before = graph[1][2][0]["travel_time"]
        with self.assertRaises(TrafficFeedError):
            apply_live_observations(graph, feed([
                observation(101, condition="heavy", speed_kph=4),
                observation(102, condition="congested", speed_kph=-1),
            ]))
        self.assertEqual(graph[1][2][0]["travel_time"], before)
        self.assertEqual(graph[1][2][0]["condition"], "normal")

    def test_scaled_heuristic_remains_admissible_after_live_speed_change(self):
        graph = small_graph()
        graph.graph["coordinate_system"] = "WGS84"
        apply_live_observations(
            graph, feed([observation(101, condition="normal", speed_kph=250)])
        )
        positions = {node: (data["x"], data["y"]) for node, data in graph.nodes(data=True)}
        # The route-cost/distance scale adapts to the fastest observed edge
        # and remains a valid lower bound, so A* need not fall back to UCS.
        self.assertTrue(heuristic_is_admissible(graph, positions))
        result = plan_leg(graph, positions, 1, 4)
        self.assertEqual(result["algorithm"], "A* Search")
        self.assertTrue(result["path"])
        self.assertTrue(result["verified"])

    def test_verified_closure_blocks_only_matching_directed_edge(self):
        graph = small_graph()
        graph.add_edge(2, 1, key=0, **dict(graph[1][2][0]))
        result = apply_live_observations(
            graph,
            feed([observation(
                101, condition="blocked", closure_verified=True,
                from_node=1, to_node=2,
            )]),
        )
        self.assertEqual(result["condition_counts"]["blocked"], 1)
        self.assertEqual(graph[1][2][0]["condition"], "blocked")
        self.assertEqual(graph[2][1][0]["condition"], "normal")

    def test_json_provider_caches_and_handles_http_and_schema_errors(self):
        now = datetime.now(timezone.utc)
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(503, json={"error": "offline"})

        provider = JsonTrafficFeedProvider(
            url="https://feed.example/traffic",
            source_name="feed.example",
            transport=httpx.MockTransport(handler),
        )
        self.assertIsNone(provider.fetch(now=now))
        self.assertIn("503", provider.status()["error"])
        self.assertEqual(len(calls), 1)

        invalid_provider = JsonTrafficFeedProvider(
            url="https://feed.example/traffic",
            source_name="feed.example",
            transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={"oops": True})),
        )
        self.assertIsNone(invalid_provider.fetch(now=now))
        self.assertIn("source", invalid_provider.status()["error"])

    def test_dashboard_traffic_refresh_replans_after_live_weight_change(self):
        graph = small_graph()
        provider = FakeProvider([
            feed([observation(101, condition="normal", speed_kph=12)]),
            feed([observation(101, condition="heavy", speed_kph=1)]),
        ])
        application = create_app(graph, [], provider)
        with TestClient(application) as client:
            first = client.post("/api/dispatch", json={"start_node": 1, "emergency_node": 4}).json()
            self.assertEqual(first["response_route"]["path"], [1, 2, 4])
            refreshed = client.post("/api/traffic/refresh").json()
            self.assertTrue(refreshed["route_recalculated"])
            self.assertTrue(refreshed["route_changed"])
            self.assertEqual(refreshed["route"]["response_route"]["path"], [1, 3, 4])
            status = client.get("/api/traffic").json()
            self.assertEqual(status["mapped_edges"], 1)
            self.assertEqual(status["congested_roads_known"], 1)
            features = client.get("/api/map/network").json()["features"]
            observed = [item for item in features if item["properties"].get("traffic_status") == "heavy"]
            self.assertEqual(len(observed), 1)

    def test_provider_failure_returns_unavailable_without_crashing_dashboard(self):
        application = create_app(small_graph(), [], FakeProvider([]))
        with TestClient(application) as client:
            status = client.get("/api/traffic")
            self.assertEqual(status.status_code, 200)
            result = client.post("/api/traffic/refresh")
            self.assertEqual(result.status_code, 200)
            self.assertFalse(result.json()["traffic"]["available"])
            self.assertIn("sample provider failure", result.json()["traffic"]["error"])


if __name__ == "__main__":
    unittest.main()
