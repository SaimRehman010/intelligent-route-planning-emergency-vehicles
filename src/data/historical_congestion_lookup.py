"""Build a small historical zone-to-zone congestion lookup.

The lookup describes historical zone-pair context. It is not a live traffic
feed and it does not claim to measure individual roads.
"""

import pandas as pd


LOOKUP_COLUMNS = [
    "origin_zone",
    "dest_zone",
    "time_slot",
    "weather_condition",
    "congestion_multiplier",
]


def normalize_category(value):
    """Normalize a user supplied category the same way as the loader."""
    if value is None or pd.isna(value):
        return "unknown"
    return str(value).strip().lower() or "unknown"


def _group_lookup(data, group_columns):
    """Return medians and sample counts indexed by a tuple of group keys."""
    groups = data.groupby(group_columns, dropna=False)["congestion_multiplier"].agg(
        median_multiplier="median",
        observations="size",
    )
    result = {}
    for key, row in groups.iterrows():
        if not isinstance(key, tuple):
            key = (key,)
        # Keep zone IDs as the integer values already used by the source data.
        normalized_key = tuple(
            int(value) if column in {"origin_zone", "dest_zone"} else normalize_category(value)
            for column, value in zip(group_columns, key)
        )
        result[normalized_key] = {
            "median_multiplier": float(row["median_multiplier"]),
            "observations": int(row["observations"]),
        }
    return result


def build_historical_lookup(data):
    """Build exact, pair/time, pair-only, and overall median lookups.

    The dataset loader already checks required values. This function still
    validates the fields it needs so it can be safely called on other frames.
    """
    missing_columns = [column for column in LOOKUP_COLUMNS if column not in data.columns]
    if missing_columns:
        raise ValueError("Missing lookup columns: " + ", ".join(missing_columns))

    usable = data[LOOKUP_COLUMNS].copy()
    usable["origin_zone"] = pd.to_numeric(usable["origin_zone"], errors="coerce")
    usable["dest_zone"] = pd.to_numeric(usable["dest_zone"], errors="coerce")
    usable["congestion_multiplier"] = pd.to_numeric(
        usable["congestion_multiplier"], errors="coerce"
    )
    usable["time_slot"] = usable["time_slot"].map(normalize_category)
    usable["weather_condition"] = usable["weather_condition"].map(normalize_category)
    usable = usable.dropna(
        subset=["origin_zone", "dest_zone", "congestion_multiplier"]
    )
    usable = usable[
        (usable["origin_zone"] > 0)
        & (usable["dest_zone"] > 0)
        & (usable["origin_zone"] % 1 == 0)
        & (usable["dest_zone"] % 1 == 0)
        & (usable["congestion_multiplier"] > 0)
    ].copy()
    usable["origin_zone"] = usable["origin_zone"].astype(int)
    usable["dest_zone"] = usable["dest_zone"].astype(int)

    exact_columns = [
        "origin_zone", "dest_zone", "time_slot", "weather_condition"
    ]
    pair_time_columns = ["origin_zone", "dest_zone", "time_slot"]
    pair_columns = ["origin_zone", "dest_zone"]
    overall_median = (
        float(usable["congestion_multiplier"].median()) if not usable.empty else None
    )

    return {
        "exact": _group_lookup(usable, exact_columns),
        "pair_time": _group_lookup(usable, pair_time_columns),
        "pair": _group_lookup(usable, pair_columns),
        "overall": {
            "median_multiplier": overall_median,
            "observations": int(len(usable)),
        },
        "record_count": int(len(usable)),
        "source": "HaajraMumtaz/LahoreTrafficData; historical zone-to-zone records",
    }


def lookup_historical_multiplier(
    lookup, origin_zone, dest_zone, time_slot, weather_condition
):
    """Find a median using the requested fallback order.

    Returns the median, observation count, and which fallback level matched.
    """
    origin_zone = int(origin_zone)
    dest_zone = int(dest_zone)
    time_slot = normalize_category(time_slot)
    weather_condition = normalize_category(weather_condition)
    candidates = [
        (
            "exact_zone_pair_time_weather",
            lookup["exact"],
            (origin_zone, dest_zone, time_slot, weather_condition),
        ),
        (
            "zone_pair_time",
            lookup["pair_time"],
            (origin_zone, dest_zone, time_slot),
        ),
        (
            "zone_pair",
            lookup["pair"],
            (origin_zone, dest_zone),
        ),
    ]
    for level, table, key in candidates:
        if key in table:
            return {
                **table[key],
                "match_level": level,
                "origin_zone": origin_zone,
                "dest_zone": dest_zone,
                "time_slot": time_slot,
                "weather_condition": weather_condition,
            }

    overall = lookup["overall"]
    if overall["median_multiplier"] is not None:
        return {
            **overall,
            "match_level": "overall_historical_median",
            "origin_zone": origin_zone,
            "dest_zone": dest_zone,
            "time_slot": time_slot,
            "weather_condition": weather_condition,
        }

    return {
        "median_multiplier": 1.0,
        "observations": 0,
        "match_level": "no_historical_data_neutral_multiplier",
        "origin_zone": origin_zone,
        "dest_zone": dest_zone,
        "time_slot": time_slot,
        "weather_condition": weather_condition,
    }


def _edge_zone_ids(edge):
    """Read the Phase 2 semicolon list of actual geometric memberships."""
    raw = edge.get("zone_ids", "")
    if isinstance(raw, (list, tuple, set)):
        return {int(zone_id) for zone_id in raw}
    return {int(value) for value in str(raw).split(";") if value.strip()}


def _node_zone_ids(node_data, zone_polygons):
    """Find all source polygons covering an OSM endpoint coordinate."""
    from shapely.geometry import Point

    point = Point(float(node_data["x"]), float(node_data["y"]))
    return {
        zone_id
        for zone_id, polygon in zone_polygons.items()
        if polygon.covers(point)
    }


def apply_historical_context(
    graph, lookup, zone_polygons, time_slot, weather_condition
):
    """Return a graph copy with separate, explainable historical fields.

    A zone-pair median is used only for an edge whose endpoint polygons give
    one unambiguous origin and destination and whose Phase 2 geometry belongs
    to exactly that pair. Single-zone roads can use same-zone records if they
    exist. The current dataset has no same-zone records, so those roads retain
    multiplier 1.0. Ambiguous geometry also retains 1.0.

    `base_travel_time_min` is never overwritten. A separate
    `historical_context_time_min` is added for demonstration only.
    """
    result_graph = graph.copy()
    fallback_counts = {}
    edge_class_counts = {
        "unambiguous_cross_zone": 0,
        "single_zone": 0,
        "ambiguous_or_context": 0,
    }

    for start, end, _, edge in result_graph.edges(keys=True, data=True):
        geometry_zones = _edge_zone_ids(edge)
        start_zones = _node_zone_ids(result_graph.nodes[start], zone_polygons)
        end_zones = _node_zone_ids(result_graph.nodes[end], zone_polygons)
        mapping = None

        if (
            len(start_zones) == 1
            and start_zones == end_zones
            and geometry_zones == start_zones
        ):
            zone_id = next(iter(start_zones))
            edge_class_counts["single_zone"] += 1
            mapping = (zone_id, zone_id, "single_zone")
        elif (
            len(start_zones) == 1
            and len(end_zones) == 1
            and start_zones != end_zones
            and geometry_zones == start_zones | end_zones
        ):
            origin_zone = next(iter(start_zones))
            dest_zone = next(iter(end_zones))
            edge_class_counts["unambiguous_cross_zone"] += 1
            mapping = (origin_zone, dest_zone, "cross_zone_proxy")
        else:
            edge_class_counts["ambiguous_or_context"] += 1

        if mapping is None:
            result = {
                "median_multiplier": 1.0,
                "observations": 0,
                "match_level": "ambiguous_mapping_neutral_multiplier",
            }
            scope = "no defensible edge-to-zone-pair mapping"
        else:
            origin_zone, dest_zone, scope = mapping
            # A global median cannot justify a within-zone road multiplier.
            # Only use a single-zone estimate when this exact Z -> Z pair is
            # actually represented in the historical source.
            if scope == "single_zone" and (origin_zone, dest_zone) not in lookup["pair"]:
                result = {
                    "median_multiplier": 1.0,
                    "observations": 0,
                    "match_level": "no_same_zone_data_neutral_multiplier",
                }
            else:
                result = lookup_historical_multiplier(
                    lookup,
                    origin_zone,
                    dest_zone,
                    time_slot,
                    weather_condition,
                )

        match_level = result["match_level"]
        fallback_counts[match_level] = fallback_counts.get(match_level, 0) + 1
        base_time = float(edge.get("base_travel_time_min", 0.0))
        multiplier = float(result["median_multiplier"])
        edge["historical_congestion_multiplier"] = multiplier
        edge["historical_observations"] = int(result["observations"])
        edge["historical_match_level"] = match_level
        edge["historical_mapping_scope"] = scope
        edge["historical_time_slot"] = normalize_category(time_slot)
        edge["historical_weather_condition"] = normalize_category(weather_condition)
        edge["historical_context_time_min"] = base_time * multiplier

    return result_graph, {
        "edge_classes": edge_class_counts,
        "fallback_counts": fallback_counts,
        "time_slot": normalize_category(time_slot),
        "weather_condition": normalize_category(weather_condition),
    }
