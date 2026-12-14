"""Optional, provider-neutral adapter for an authorized live traffic feed.

The feed must identify OpenStreetMap way IDs directly. This avoids assigning
zone or place-level traffic reports to unrelated road edges.
"""

from datetime import datetime, timedelta, timezone
import logging
import math
import os
from urllib.parse import urlparse

import httpx


ALLOWED_CONDITIONS = {"normal", "congested", "heavy", "blocked"}
LOGGER = logging.getLogger(__name__)


class TrafficFeedError(ValueError):
    """Raised when a live provider response is missing or invalid."""


def _parse_timestamp(value):
    """Parse an ISO 8601 timestamp and require an explicit timezone."""
    if not isinstance(value, str):
        raise TrafficFeedError("Each traffic observation needs an ISO 8601 timestamp.")
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise TrafficFeedError("Traffic timestamps must use ISO 8601 format.") from error
    if timestamp.tzinfo is None:
        raise TrafficFeedError("Traffic timestamps must include a timezone.")
    return timestamp.astimezone(timezone.utc)


def validate_feed_payload(payload, now=None, max_age_seconds=600):
    """Validate an observation batch before changing any graph edge."""
    if not isinstance(payload, dict):
        raise TrafficFeedError("Traffic feed response must be a JSON object.")
    source = payload.get("source")
    observations = payload.get("observations")
    if not isinstance(source, str) or not source.strip():
        raise TrafficFeedError("Traffic feed must identify its source.")
    if not isinstance(observations, list):
        raise TrafficFeedError("Traffic feed must contain an observations list.")

    now = now or datetime.now(timezone.utc)
    normalized = []
    seen_observations = set()
    for index, item in enumerate(observations):
        if not isinstance(item, dict):
            raise TrafficFeedError(f"Observation {index} must be a JSON object.")
        try:
            way_id = int(item["osm_way_id"])
        except (KeyError, TypeError, ValueError) as error:
            raise TrafficFeedError(
                f"Observation {index} must include an OpenStreetMap way ID."
            ) from error
        if way_id <= 0:
            raise TrafficFeedError("OpenStreetMap way IDs must be positive integers.")

        condition = str(item.get("condition", "normal")).lower()
        if condition not in ALLOWED_CONDITIONS:
            raise TrafficFeedError(f"Unsupported traffic condition: {condition}.")
        timestamp = _parse_timestamp(item.get("observed_at", payload.get("observed_at")))
        age = (now - timestamp).total_seconds()
        if age < -60:
            raise TrafficFeedError("Traffic observation timestamp is in the future.")
        if age > max_age_seconds:
            raise TrafficFeedError("Traffic observation is too old to use for routing.")

        speed = item.get("speed_kph")
        if speed is not None:
            try:
                speed = float(speed)
            except (TypeError, ValueError) as error:
                raise TrafficFeedError("Observed speed must be numeric.") from error
            if not math.isfinite(speed) or speed <= 0 or speed > 250:
                raise TrafficFeedError("Observed speed must be between 0 and 250 km/h.")

        travel_time = item.get("travel_time_seconds")
        if travel_time is not None:
            try:
                travel_time = float(travel_time)
            except (TypeError, ValueError) as error:
                raise TrafficFeedError("Observed travel time must be numeric.") from error
            if not math.isfinite(travel_time) or travel_time <= 0:
                raise TrafficFeedError("Observed travel time must be a positive number.")
        if speed is not None and travel_time is not None:
            raise TrafficFeedError(
                "Provide observed speed or observed travel time, not both."
            )
        if condition == "blocked" and item.get("closure_verified") is not True:
            raise TrafficFeedError(
                "A blocked condition requires closure_verified=true from the provider."
            )

        from_node = item.get("from_node")
        to_node = item.get("to_node")
        if (from_node is None) != (to_node is None):
            raise TrafficFeedError("Directional observations need both from_node and to_node.")
        if from_node is not None:
            try:
                from_node, to_node = int(from_node), int(to_node)
            except (TypeError, ValueError) as error:
                raise TrafficFeedError("Directional endpoint IDs must be integers.") from error

        observation_key = (way_id, from_node, to_node)
        if observation_key in seen_observations:
            raise TrafficFeedError(
                f"Duplicate observation for OpenStreetMap way {way_id}."
            )
        seen_observations.add(observation_key)

        normalized.append({
            "osm_way_id": way_id,
            "condition": condition,
            "observed_at": timestamp,
            "speed_kph": speed,
            "travel_time_seconds": travel_time,
            "closure_verified": item.get("closure_verified") is True,
            "from_node": from_node,
            "to_node": to_node,
            "incident": str(item["incident"])[:240] if item.get("incident") else None,
        })

    return {
        "source": source.strip(),
        "observed_at": max(
            (item["observed_at"] for item in normalized),
            default=_parse_timestamp(payload.get("observed_at"))
            if payload.get("observed_at") else now,
        ),
        "observations": normalized,
    }


class JsonTrafficFeedProvider:
    """Fetch a JSON feed with a short cache and a request cooldown.

    Configure only for a feed whose publisher has authorized API access and
    provides OpenStreetMap way IDs (or a documented OSM ID crosswalk).
    """

    def __init__(self, url=None, token=None, source_name=None, cache_seconds=60,
                 timeout_seconds=8, transport=None):
        self.url = url or os.getenv("GULBERG_TRAFFIC_FEED_URL", "").strip()
        self.token = token if token is not None else os.getenv("GULBERG_TRAFFIC_FEED_TOKEN")
        self.source_name = source_name or os.getenv(
            "GULBERG_TRAFFIC_PROVIDER", "Authorized traffic feed"
        )
        try:
            configured_cache = int(os.getenv(
                "GULBERG_TRAFFIC_FEED_CACHE_SECONDS", cache_seconds
            ))
        except (TypeError, ValueError):
            LOGGER.warning("Invalid traffic cache setting; using the 60 second default.")
            configured_cache = 60
        try:
            configured_timeout = float(os.getenv(
                "GULBERG_TRAFFIC_FEED_TIMEOUT_SECONDS", timeout_seconds
            ))
        except (TypeError, ValueError):
            LOGGER.warning("Invalid traffic timeout setting; using the 8 second default.")
            configured_timeout = 8
        self.cache_seconds = max(30, configured_cache)
        self.timeout_seconds = max(1.0, configured_timeout)
        self.transport = transport
        self._cached_payload = None
        self._cached_at = None
        self._last_attempt = None
        self._last_error = None

    @property
    def configured(self):
        return bool(self.url)

    def fetch(self, force=False, now=None):
        """Return a validated cached or newly downloaded observation batch."""
        now = now or datetime.now(timezone.utc)
        if not self.url:
            return None
        parsed = urlparse(self.url)
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            self._last_error = "Traffic feed URLs must use HTTPS."
            return None

        cached_age = None
        if self._cached_payload and self._cached_at:
            cached_age = (now - self._cached_at).total_seconds()
            if not force and cached_age < self.cache_seconds:
                return self._cached_payload
        if self._last_attempt:
            since_attempt = (now - self._last_attempt).total_seconds()
            if since_attempt < 15:
                return self._cached_payload if cached_age is not None and cached_age < self.cache_seconds else None

        self._last_attempt = now
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
                response = client.get(self.url, headers=headers)
                response.raise_for_status()
                payload = response.json()
            validated = validate_feed_payload(payload, now=now)
            if validated["source"] != self.source_name:
                validated["provider"] = self.source_name
            self._cached_payload = validated
            self._cached_at = now
            self._last_error = None
            return validated
        except (httpx.HTTPError, ValueError, TrafficFeedError) as error:
            self._last_error = str(error)
            LOGGER.warning("Traffic provider fetch or validation failed (%s).", type(error).__name__)
            return None

    def status(self):
        """Return provider state without exposing its URL or access token."""
        return {
            "configured": self.configured,
            "provider": self.source_name if self.configured else None,
            "last_attempt": self._last_attempt.isoformat() if self._last_attempt else None,
            "last_success": self._cached_payload["observed_at"].isoformat()
            if self._cached_payload else None,
            "error": self._last_error,
        }


def apply_live_observations(graph, payload, now=None):
    """Apply fresh observations to edges matched by their exact OSM way IDs.

    Original OSMnx/free-flow costs are retained in ``normal_travel_time`` and
    ``travel_time_seconds``. The route cost is updated only when the feed gives
    a numeric edge speed or edge travel time. Categorical congestion is shown
    on the map; a verified closure is excluded from searches.
    """
    now = now or datetime.now(timezone.utc)
    normalized = validate_feed_payload(payload, now=now)
    before = {}
    for start, end, key, edge in graph.edges(keys=True, data=True):
        before[(start, end, key)] = (
            edge.get("condition", "normal"),
            float(edge.get("travel_time", edge.get("normal_travel_time", 0))),
        )
        edge["condition"] = "normal"
        edge["travel_time"] = float(edge.get("normal_travel_time", 0))
        edge["traffic_multiplier"] = 1.0
        edge.pop("observed_speed_kph", None)
        edge.pop("traffic_source", None)
        edge.pop("traffic_observed_at", None)
        edge.pop("traffic_incident", None)

    # Index edge records once; providers can send many observations, so a
    # repeated full-graph scan for each record is needlessly expensive.
    edges_by_way = {}
    for start, end, key, edge in graph.edges(keys=True, data=True):
        raw_ids = edge.get("osmid", [])
        if not isinstance(raw_ids, (list, tuple, set)):
            raw_ids = [raw_ids]
        for way_id in raw_ids:
            edges_by_way.setdefault(str(way_id), []).append((start, end, key, edge))

    mapped_edges = set()
    skipped_observations = []
    incidents = []
    for observation in normalized["observations"]:
        matching = edges_by_way.get(str(observation["osm_way_id"]), [])
        if observation["from_node"] is not None:
            matching = [
                item for item in matching
                if item[0] == observation["from_node"]
                and item[1] == observation["to_node"]
            ]
        if not matching:
            skipped_observations.append(observation["osm_way_id"])
            continue

        for start, end, key, edge in matching:
            edge["condition"] = observation["condition"]
            edge["traffic_source"] = normalized["source"]
            edge["traffic_observed_at"] = observation["observed_at"].isoformat()
            if observation["speed_kph"] is not None:
                edge["observed_speed_kph"] = observation["speed_kph"]
                length_m = float(edge.get("distance_m", edge.get("length", 0)))
                updated_minutes = length_m / (observation["speed_kph"] * 1000 / 60)
                edge["travel_time"] = updated_minutes
                baseline = float(edge.get("normal_travel_time", updated_minutes))
                edge["traffic_multiplier"] = updated_minutes / baseline if baseline else 1.0
            elif observation["travel_time_seconds"] is not None:
                updated_minutes = observation["travel_time_seconds"] / 60.0
                edge["travel_time"] = updated_minutes
                baseline = float(edge.get("normal_travel_time", updated_minutes))
                edge["traffic_multiplier"] = updated_minutes / baseline if baseline else 1.0
            if observation["incident"]:
                edge["traffic_incident"] = observation["incident"]
                incidents.append({
                    "osm_way_id": observation["osm_way_id"],
                    "road_name": str(edge.get("road_name", "Unnamed OSM road")),
                    "description": observation["incident"],
                    "observed_at": observation["observed_at"].isoformat(),
                    "source": normalized["source"],
                })
            mapped_edges.add((start, end, key))

    changed = any(
        before[edge_key] != (
            graph.edges[edge_key]["condition"],
            float(graph.edges[edge_key]["travel_time"]),
        )
        for edge_key in before
    )
    condition_counts = {condition: 0 for condition in ALLOWED_CONDITIONS}
    for start, end, key in mapped_edges:
        condition_counts[graph.edges[start, end, key]["condition"]] += 1
    return {
        "source": normalized["source"],
        "observed_at": normalized["observed_at"].isoformat(),
        "observation_count": len(normalized["observations"]),
        "mapped_edge_count": len(mapped_edges),
        "skipped_osm_way_ids": sorted(set(skipped_observations)),
        "condition_counts": condition_counts,
        "incidents": incidents,
        "changed": changed,
    }
