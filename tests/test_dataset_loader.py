"""Offline tests for the Lahore historical traffic dataset processor."""

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dataset_loader import (
    EXPECTED_COLUMNS,
    estimate_historical_zone_trip,
    validate_and_process,
)


def make_sample_data():
    """Build representative input without requiring an internet connection."""
    return pd.DataFrame({
        "origin_zone": [9, 9, 1],
        "dest_zone": [2, 2, 9],
        "road_type": [" Main_Road ", "main_road", "street"],
        "speed_limit_kmh": [60, 60, 30],
        "num_lanes": [2, 2, 1],
        "is_one_way": [0, 0, 1],
        "distance_km": [10.0, 10.0, 3.0],
        "road_curvature": [1.2, 1.2, 1.1],
        "has_signal": [1, 1, 0],
        "is_construction": [0, 0, 0],
        "weather_condition": [" Clear ", "clear", "rain"],
        "day_of_week": ["Mon", "Tue", "Wed"],
        "time_slot": ["morning_peak", "morning_peak", "night"],
        "is_weekend": [0, 0, 0],
        "is_holiday": [0, 0, 0],
        "day_type": ["weekday", "weekday", "weekday"],
        "congestion_multiplier": [2.0, 1.0, 1.5],
    })


class DatasetLoaderTests(unittest.TestCase):
    def test_schema_is_complete_and_fields_are_processed(self):
        data = validate_and_process(make_sample_data())
        self.assertTrue(set(EXPECTED_COLUMNS).issubset(data.columns))
        self.assertEqual(data.loc[0, "road_type"], "main_road")
        self.assertEqual(data.loc[0, "weather_condition"], "clear")
        self.assertAlmostEqual(data.loc[0, "free_flow_time_min"], 10.0)
        self.assertAlmostEqual(data.loc[0, "estimated_travel_time_min"], 20.0)
        self.assertEqual(data.attrs["cleaning_summary"]["output_rows"], 3)

    def test_invalid_speed_or_distance_rows_are_removed(self):
        raw_data = make_sample_data()
        raw_data.loc[0, "speed_limit_kmh"] = 0
        raw_data.loc[1, "distance_km"] = -2
        data = validate_and_process(raw_data)
        self.assertEqual(len(data), 1)
        self.assertEqual(data.attrs["cleaning_summary"]["rows_with_invalid_positive_values"], 2)

    def test_missing_optional_values_are_retained_safely(self):
        raw_data = make_sample_data()
        raw_data.loc[0, "weather_condition"] = None
        raw_data.loc[0, "num_lanes"] = None
        data = validate_and_process(raw_data)
        self.assertEqual(data.loc[0, "weather_condition"], "unknown")
        self.assertTrue(pd.isna(data.loc[0, "num_lanes"]))
        self.assertEqual(len(data), 3)

    def test_exact_zone_pair_returns_historical_contextual_estimate(self):
        data = validate_and_process(make_sample_data())
        result = estimate_historical_zone_trip(
            data, 9, 2, weather_condition="clear", time_slot="morning_peak"
        )
        self.assertEqual(result["records"], 2)
        self.assertAlmostEqual(result["median_estimated_travel_time_min"], 15.0)
        self.assertIn("not live", result["source"])

    def test_unknown_zone_pair_has_no_estimate(self):
        data = validate_and_process(make_sample_data())
        self.assertIsNone(estimate_historical_zone_trip(data, 9, 19))

    def test_missing_expected_column_is_rejected(self):
        raw_data = make_sample_data().drop(columns=["origin_zone"])
        with self.assertRaisesRegex(ValueError, "origin_zone"):
            validate_and_process(raw_data)


if __name__ == "__main__":
    unittest.main()
