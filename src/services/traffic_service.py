"""Keep historical, predicted, live, and simulated traffic values distinct."""

from datetime import datetime, timezone
import math
from pathlib import Path

import joblib

from data.historical_traffic import summarize_historical_traffic
from data.traffic_prediction import MODEL_PATH, predict_multiplier
from dataset_loader import estimate_historical_zone_trip


ALLOWED_SOURCES = {"historical", "ml_prediction", "real_time", "simulated"}


def make_traffic_record(value, source, timestamp=None, context=None):
    """Validate a traffic value and preserve the source and time metadata."""
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"Unknown traffic source: {source}")
    if value is None:
        raise ValueError("Traffic value cannot be missing.")
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Traffic multiplier must be a finite positive number.")
    if timestamp is not None:
        timestamp = timestamp.isoformat() if hasattr(timestamp, "isoformat") else str(timestamp)
        try:
            datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("Traffic timestamp must be ISO 8601.") from error
    if source == "real_time" and timestamp is None:
        raise ValueError("A real-time observation must include its observation timestamp.")

    now = datetime.now(timezone.utc).isoformat()
    return {
        "congestion_multiplier": value,
        "source": source,
        "timestamp": timestamp,
        "generated_at": now,
        "context": dict(context or {}),
    }


def historical_zone_value(data, origin_zone, dest_zone, weather=None, time_slot=None):
    """Return a contextual historical estimate without a fabricated timestamp."""
    estimate = estimate_historical_zone_trip(
        data,
        origin_zone,
        dest_zone,
        weather_condition=weather,
        time_slot=time_slot,
    )
    if estimate is None:
        return None
    record = make_traffic_record(
        estimate["median_congestion_multiplier"],
        "historical",
        context={
            **estimate,
            "estimated_travel_time_min": estimate["median_estimated_travel_time_min"],
            "observation_timestamp_available": False,
        },
    )
    return record


def historical_zone_summary(data, zone_id=9):
    """Wrap the zone summary with its source label and generation time."""
    summary = summarize_historical_traffic(data, zone_id)
    return {
        "source": "historical",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_live": False,
        "summary": summary,
    }


def predict_zone_context(features, model_path=MODEL_PATH):
    """Return an ML estimate labeled as a prediction, not an observation."""
    model_path = Path(model_path)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Historical model not found at {model_path}; run "
            "python -m data.traffic_prediction first."
        )
    bundle = joblib.load(model_path)
    value = predict_multiplier(bundle, features)
    return make_traffic_record(
        value,
        "ml_prediction",
        context={
            "target": "congestion_multiplier",
            "model": bundle.get("model_name", "unknown"),
            "training_data": bundle.get("training_source"),
            "is_live": False,
        },
    )


def real_time_status():
    """Describe whether an authenticated live-data provider is configured."""
    return {
        "source": "real_time",
        "available": False,
        "provider": None,
        "reason": (
            "No provider is configured. PSCA does not publish a public developer "
            "traffic API in the inspected material. Google Routes traffic-aware "
            "requests need credentials and billing; no credentials were supplied. "
            "TomTom and HERE published coverage lists do not include Pakistan."
        ),
    }


def simulated_value(multiplier, label="manual test value"):
    """Create an explicitly simulated value for repeatable tests only."""
    return make_traffic_record(
        multiplier,
        "simulated",
        context={"label": label, "is_live": False},
    )
