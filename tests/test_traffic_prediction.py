"""Offline checks for the historical congestion regression experiment."""

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from data.traffic_prediction import evaluate_models, predict_multiplier
from test_dataset_loader import make_sample_data
from dataset_loader import validate_and_process


class TrafficPredictionTests(unittest.TestCase):
    def test_models_use_distinct_zone_pairs_for_test_and_save_pipeline(self):
        raw = pd.concat([make_sample_data()] * 10, ignore_index=True)
        raw["origin_zone"] = list(range(1, len(raw) + 1))
        raw["dest_zone"] = list(range(101, 101 + len(raw)))
        data = validate_and_process(raw)

        with tempfile.TemporaryDirectory() as folder:
            report = evaluate_models(
                data,
                Path(folder) / "pipeline.joblib",
                Path(folder) / "metrics.json",
            )
            self.assertEqual(len(report["results"]), 2)
            self.assertEqual(
                {result["model"] for result in report["results"]},
                {"Ridge regression", "Random forest"},
            )
            self.assertFalse(report["zone_pairs_overlap"])
            self.assertTrue(Path(report["saved_pipeline"]).exists())
            bundle = joblib.load(report["saved_pipeline"])
            sample = validate_and_process(make_sample_data()).iloc[[0]]
            prediction = predict_multiplier(bundle, sample)
            self.assertGreater(prediction, 0)
            for metric in report["results"]:
                self.assertTrue(all(key in metric for key in ["mae", "rmse", "r2"]))
                self.assertGreaterEqual(metric["mae"], 0)
                self.assertGreaterEqual(metric["rmse"], 0)
            self.assertTrue((Path(folder) / "metrics.json").exists())


if __name__ == "__main__":
    unittest.main()
