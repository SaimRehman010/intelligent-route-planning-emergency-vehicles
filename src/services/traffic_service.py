"""Label estimated, historical, simulated, and live traffic values clearly."""

from datetime import datetime, timezone
import math


ALLOWED_SOURCES = {"historical", "real_time", "simulated"}


def make_traffic_record(value, source, timestamp=None, context=None):
    """Validate a positive multiplier and keep its source information."""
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
    return {
        "congestion_multiplier": value,
        "source": source,
        "timestamp": timestamp,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "context": dict(context or {}),
    }


def real_time_status(provider=None, applied=None):
    """Describe whether a provider updated road links in this graph."""
    provider = provider or {}
    applied = applied or {}
    available = bool(
        provider.get("configured")
        and provider.get("last_success")
        and applied.get("mapped_edge_count", 0) > 0
    )
    if not provider.get("configured"):
        reason = "No authorized road-level traffic feed is configured."
    elif not provider.get("last_success"):
        reason = provider.get("error") or "The provider has not returned a valid traffic update."
    elif applied.get("mapped_edge_count", 0) == 0:
        reason = "No provider observations matched roads in this map."
    else:
        reason = None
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


def simulated_value(multiplier, label="manual test value"):
    """Create an explicitly simulated value for a test scenario."""
    return make_traffic_record(
        multiplier,
        "simulated",
        context={"label": label, "is_live": False},
    )
