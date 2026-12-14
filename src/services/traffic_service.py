"""Keep historical, predicted, live, and simulated traffic values distinct."""

from datetime import datetime, timezone
import math
from pathlib import Path

import joblib
from functools import lru_cache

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
    bundle = _load_model_bundle(str(Path(model_path).resolve()), Path(model_path).stat().st_mtime_ns)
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


def real_time_status(provider=None, applied=None):
    """Describe the configured feed and the last validated road-edge update."""
    provider = provider or {}
    applied = applied or {}
    available = bool(
        provider.get("configured")
        and provider.get("last_success")
        and applied.get("mapped_edge_count", 0) > 0
    )
    reason = None
    if not provider.get("configured"):
        reason = (
            "No authorized road-level feed is configured. Lahore Traffic Police's "
            "Rasta app publishes advisories for users but no public developer feed "
            "was found. Historical datasets remain separate from road weights."
        )
    elif not provider.get("last_success"):
        reason = provider.get("error") or "The configured provider has not returned a valid feed."
    elif applied.get("mapped_edge_count", 0) == 0:
        reason = "The feed returned no observations that match this OSM road graph."
    return {
        "source": "real_time",
        "available": available,
        "provider": provider.get("provider"),
        "last_update": applied.get("observed_at") or provider.get("last_success"),
        "road_level_observations": applied.get("observation_count", 0),
        "mapped_edges": applied.get("mapped_edge_count", 0),
        "condition_counts": applied.get("condition_counts", {}),
        "incidents": applied.get("incidents", []),
        "skipped_osm_way_ids": applied.get("skipped_osm_way_ids", []),
        "error": provider.get("error"),
        "reason": reason,
    }


@lru_cache(maxsize=3)
def _load_model_bundle(model_path, modified_ns):
    """Cache a local model in memory until its file is replaced."""
    return joblib.load(model_path)


def simulated_value(multiplier, label="manual test value"):
    """Create an explicitly simulated value for repeatable tests only."""
    return make_traffic_record(
        multiplier,
        "simulated",
        context={"label": label, "is_live": False},
    )
