"""Checks that source labels and timestamps remain explicit."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from services.traffic_service import make_traffic_record, real_time_status, simulated_value


class TrafficServiceTests(unittest.TestCase):
    def test_historical_and_simulated_sources_are_labeled(self):
        historical = make_traffic_record(1.4, "historical")
        simulation = simulated_value(1.5)
        self.assertEqual(historical["source"], "historical")
        self.assertIsNone(historical["timestamp"])
        self.assertEqual(simulation["source"], "simulated")
        self.assertIn("generated_at", simulation)

    def test_real_time_values_require_an_observation_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timestamp"):
            make_traffic_record(1.2, "real_time")
        stamp = datetime.now(timezone.utc).isoformat()
        record = make_traffic_record(1.2, "real_time", timestamp=stamp)
        self.assertEqual(record["timestamp"], stamp)

    def test_invalid_or_missing_multipliers_are_rejected(self):
        for value in [None, 0, -1, float("nan"), float("inf")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    make_traffic_record(value, "simulated")

    def test_live_provider_is_not_claimed_available(self):
        status = real_time_status()
        self.assertFalse(status["available"])
        self.assertEqual(status["source"], "real_time")


if __name__ == "__main__":
    unittest.main()
