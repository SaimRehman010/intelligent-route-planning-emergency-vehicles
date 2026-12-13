"""Offline checks for zone-based historical traffic analysis."""

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from data.historical_traffic import (
    filter_zone_records,
    inspect_companion_geography,
    save_historical_charts,
    summarize_historical_traffic,
)
from data.road_network import load_road_network
from test_dataset_loader import make_sample_data
from dataset_loader import validate_and_process


class HistoricalTrafficTests(unittest.TestCase):
    def setUp(self):
        self.data = validate_and_process(make_sample_data())

    def test_zone_filter_includes_origin_or_destination_zone(self):
        selected = filter_zone_records(self.data, zone_id=9)
        self.assertEqual(len(selected), 3)
        self.assertTrue((selected.origin_zone.eq(9) | selected.dest_zone.eq(9)).all())

    def test_summaries_calculate_historical_groups_and_route_pairs(self):
        summary = summarize_historical_traffic(self.data, zone_id=9)
        self.assertEqual(summary["records"], 3)
        self.assertEqual(summary["unique_directed_zone_pairs"], 2)
        self.assertEqual(set(summary["time_slot"].index), {"morning_peak", "night"})
        self.assertIn("weekday", summary["weekday_vs_weekend"].index)
        self.assertIn("weekend", summary["weekday_vs_weekend"].index)

    def test_charts_are_saved_without_changing_input_data(self):
        summary = summarize_historical_traffic(self.data, zone_id=9)
        with tempfile.TemporaryDirectory() as folder:
            paths = save_historical_charts(summary, folder)
            self.assertEqual(len(paths), 3)
            self.assertTrue(all(path.exists() and path.stat().st_size > 1000 for path in paths))
        self.assertEqual(len(self.data), 3)

    @unittest.skipUnless(
        any(
            (Path(__file__).resolve().parents[1] / ".cache" / "huggingface"
             / "datasets--HaajraMumtaz--LahoreTrafficData" / "snapshots").glob(
                "*/lahore_graph_zoned.graphml"
            )
        ),
        "Companion geography files have not been downloaded.",
    )
    def test_companion_geography_maps_zone_but_not_zone_pairs_to_edges(self):
        report = inspect_companion_geography(load_road_network())
        self.assertEqual(report["zone_9_name"], "central gulberg")
        self.assertGreater(report["shared_osm_node_ids"], 0)
        self.assertGreater(report["shared_directed_osm_edge_signatures"], 0)
        self.assertGreater(report["current_graph_zone_9_edges_by_midpoint"], 0)
        self.assertFalse(report["road_level_traffic_mapping"])
        unassigned = report["gpkg_zone_id_counts"]
        self.assertEqual(unassigned["nonzero_zone_ids"], {})
        self.assertEqual(
            unassigned["missing"] + unassigned["zero_or_unassigned"],
            report["gpkg_edges"],
        )


if __name__ == "__main__":
    unittest.main()
