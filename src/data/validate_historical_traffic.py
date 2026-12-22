"""Validate the historical traffic lookup against the Candidate A graph.

Run from the project root:
    python -m src.data.validate_historical_traffic
"""

import argparse
from pathlib import Path

import networkx as nx
import osmnx as ox

from src.dataset_loader import load_lahore_traffic_data
from src.data.candidate_a_network import (
    GRAPH_FILE,
    load_zone_polygons,
)
from src.data.historical_congestion_lookup import (
    apply_historical_context,
    build_historical_lookup,
    lookup_historical_multiplier,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_FILE = PROJECT_ROOT / "docs" / "PHASE3_HISTORICAL_TRAFFIC.md"
DEFAULT_TIME_SLOT = "evening_peak"
DEFAULT_WEATHER = "clear"


def summarize_dataset(data, lookup):
    """Return counts needed to explain lookup coverage and missing groups."""
    zone_ids = sorted(
        set(data["origin_zone"].dropna().astype(int))
        | set(data["dest_zone"].dropna().astype(int))
    )
    time_slots = sorted(data["time_slot"].dropna().astype(str).str.lower().unique())
    weather = sorted(
        data["weather_condition"].dropna().astype(str).str.lower().unique()
    )
    observed_pairs = data[["origin_zone", "dest_zone"]].drop_duplicates()
    observed_exact = data[
        ["origin_zone", "dest_zone", "time_slot", "weather_condition"]
    ].drop_duplicates()
    pair_time = data[["origin_zone", "dest_zone", "time_slot"]].drop_duplicates()
    same_zone_rows = data[data["origin_zone"] == data["dest_zone"]]
    possible_pair_count = len(zone_ids) ** 2
    possible_exact_count = possible_pair_count * len(time_slots) * len(weather)
    return {
        "records": int(len(data)),
        "zone_ids": zone_ids,
        "time_slots": time_slots,
        "weather_conditions": weather,
        "observed_pairs": int(len(observed_pairs)),
        "possible_pairs": possible_pair_count,
        "missing_pairs": possible_pair_count - int(len(observed_pairs)),
        "pair_time_groups": int(len(pair_time)),
        "exact_groups": int(len(observed_exact)),
        "possible_exact_groups": possible_exact_count,
        "missing_exact_groups": possible_exact_count - int(len(observed_exact)),
        "same_zone_records": int(len(same_zone_rows)),
        "same_zone_pairs": int(
            same_zone_rows[["origin_zone", "dest_zone"]].drop_duplicates().shape[0]
        ),
        "same_zone_ids_with_data": sorted(
            set(same_zone_rows["origin_zone"].dropna().astype(int))
        ),
        "overall_median": float(data["congestion_multiplier"].median()),
        "overall_min": float(data["congestion_multiplier"].min()),
        "overall_max": float(data["congestion_multiplier"].max()),
        "cleaning_summary": data.attrs.get("cleaning_summary", {}),
        "lookup_pair_count": len(lookup["pair"]),
        "lookup_pair_time_count": len(lookup["pair_time"]),
        "lookup_exact_count": len(lookup["exact"]),
    }


def count_fallbacks_over_full_grid(lookup, summary):
    """Check all observed-domain combinations, including every fallback tier."""
    counts = {}
    for origin_zone in summary["zone_ids"]:
        for dest_zone in summary["zone_ids"]:
            for time_slot in summary["time_slots"]:
                for weather in summary["weather_conditions"]:
                    result = lookup_historical_multiplier(
                        lookup,
                        origin_zone,
                        dest_zone,
                        time_slot,
                        weather,
                    )
                    level = result["match_level"]
                    counts[level] = counts.get(level, 0) + 1
    return counts


def write_report(summary, edge_summary, time_slot, weather):
    """Write a measured report with dataset and edge-mapping limitations."""
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Phase 3 — Historical traffic lookup validation",
        "",
        "This report uses the existing Hugging Face dataset through `src/dataset_loader.py`. Values are historical zone-to-zone records, not live measurements, and are not road-level observations.",
        "",
        "## Dataset coverage",
        "",
        f"- Source: `HaajraMumtaz/LahoreTrafficData`.",
        f"- Valid rows returned by the existing loader: {summary['records']:,}.",
        f"- Loader cleaning summary: `{summary['cleaning_summary']}`.",
        f"- Original zone IDs represented: {', '.join(map(str, summary['zone_ids']))}.",
        f"- Time slots: {', '.join(summary['time_slots'])}.",
        f"- Weather categories: {', '.join(summary['weather_conditions'])}.",
        f"- Observed directed zone pairs: {summary['observed_pairs']:,} of {summary['possible_pairs']:,}; missing pairs: {summary['missing_pairs']:,}.",
        f"- Observed zone-pair/time groups: {summary['pair_time_groups']:,}.",
        f"- Pair-only lookup groups: {summary['lookup_pair_count']:,}; pair/time lookup groups: {summary['lookup_pair_time_count']:,}.",
        f"- Observed exact zone-pair/time/weather groups: {summary['exact_groups']:,} of {summary['possible_exact_groups']:,} possible; missing exact groups: {summary['missing_exact_groups']:,}.",
        f"- Same-zone records: {summary['same_zone_records']:,} across {summary['same_zone_pairs']:,} same-zone pairs.",
        f"- Overall historical median multiplier: {summary['overall_median']:.4f}; range: {summary['overall_min']:.4f}–{summary['overall_max']:.4f}.",
        "",
        "The possible combination count is based on the 23 zone IDs, four observed time slots, and five observed weather categories. Missing exact groups mean no row exists for that combination; they are not fabricated.",
        "",
        "## Lookup and fallback rules",
        "",
        "For a requested directed pair `(origin_zone, dest_zone)`, time slot, and weather condition, the module returns the **median `congestion_multiplier`** and the number of records used in this order:",
        "",
        "1. Exact zone pair, time slot, and weather.",
        "2. Zone pair and time slot, across weather conditions.",
        "3. Zone pair, across time and weather.",
        "4. Overall historical median.",
        "",
        "The multiplier is stored separately from `base_travel_time_min`. A separate `historical_context_time_min` is calculated for eligible edges; the base value is unchanged.",
        f"For the selected edge scenario, {edge_summary['edges_with_historical_observations']:,} directed edges matched at least one dataset record; the observations used per matched edge ranged from {edge_summary['minimum_observations_used']:,} to {edge_summary['maximum_observations_used']:,}. The per-edge `historical_observations` attribute records the count for the selected fallback group.",
        "",
        "## Candidate A edge mapping",
        "",
        f"The validation scenario is `{time_slot}` with `{weather}`. This is a historical lookup query only; it does not represent current Lahore time or weather.",
        "",
        "A cross-zone proxy is applied only where the actual Phase 2 geometry membership is exactly the two endpoint zones, and each directed endpoint lies in exactly one of those zones. The directed edge determines origin and destination. Ambiguous or context edges receive multiplier 1.0. Single-zone edges can use a same-zone lookup only if a same-zone pair exists in the dataset; none exists here, so they also remain at 1.0.",
        "",
        "| Mapping class | Directed edges |",
        "|---|---:|",
    ]
    for name, count in edge_summary["edge_classes"].items():
        lines.append(f"| {name.replace('_', ' ')} | {count:,} |")
    lines.extend([
        "",
        "### Lookup fallback usage for the validation scenario",
        "",
        "| Lookup result | Directed edges |",
        "|---|---:|",
    ])
    for name, count in sorted(edge_summary["fallback_counts"].items()):
        lines.append(f"| {name.replace('_', ' ')} | {count:,} |")
    lines.extend([
        "",
        "### Fallback coverage across all possible source-domain combinations",
        "",
        "The table below checks all combinations of the 23 source zone IDs, four time slots, and five weather categories. It validates that missing exact combinations fall back in the specified order; it is not a count of real road observations.",
        "",
        "| Lookup level | Combinations |",
        "|---|---:|",
    ])
    for name, count in sorted(edge_summary["full_grid_fallback_counts"].items()):
        lines.append(f"| {name.replace('_', ' ')} | {count:,} |")
    lines.extend([
        "",
        "## Interpretation and limitations",
        "",
        "- The dataset has directed zone-pair trip records, but no OSM way IDs or road geometry. A zone-pair median remains a coarse historical proxy even on an unambiguously mapped boundary-crossing edge; it is not measured congestion on that edge.",
        "- There are no within-zone (`Z → Z`) observations. The lookup therefore does not invent a zone-level within-zone multiplier; those edges use 1.0.",
        "- Roads with ambiguous memberships, roads in multiple overlapping polygons, and context roads use 1.0 rather than receiving a guessed zone pair.",
        "- The overall median fallback is used only for a cross-zone edge whose direction and two-zone geometry membership are unambiguous but whose zone pair lacks data.",
        "- No ML model, live feed, frontend change, or A* integration is included in this phase.",
    ])
    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return REPORT_FILE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--time-slot", default=DEFAULT_TIME_SLOT)
    parser.add_argument("--weather", default=DEFAULT_WEATHER)
    args = parser.parse_args()

    data = load_lahore_traffic_data()
    lookup = build_historical_lookup(data)
    summary = summarize_dataset(data, lookup)

    if not GRAPH_FILE.exists():
        raise FileNotFoundError(
            f"Candidate A graph not found at {GRAPH_FILE}. Run the Phase 2 build first."
        )
    graph = ox.io.load_graphml(GRAPH_FILE)
    if not isinstance(graph, nx.MultiDiGraph):
        raise TypeError("Candidate A graph must remain a directed MultiDiGraph.")
    zone_polygons, _, _ = load_zone_polygons()
    historical_graph, edge_summary = apply_historical_context(
        graph,
        lookup,
        zone_polygons,
        args.time_slot,
        args.weather,
    )
    matched_observations = [
        int(edge["historical_observations"])
        for _, _, _, edge in historical_graph.edges(keys=True, data=True)
        if int(edge.get("historical_observations", 0)) > 0
    ]
    edge_summary["edges_with_historical_observations"] = len(matched_observations)
    edge_summary["minimum_observations_used"] = min(matched_observations, default=0)
    edge_summary["maximum_observations_used"] = max(matched_observations, default=0)
    edge_summary["full_grid_fallback_counts"] = count_fallbacks_over_full_grid(
        lookup, summary
    )
    if sum(edge_summary["full_grid_fallback_counts"].values()) != summary["possible_exact_groups"]:
        raise AssertionError("Fallback coverage does not span the full combination grid.")
    if edge_summary["full_grid_fallback_counts"].get(
        "exact_zone_pair_time_weather", 0
    ) != summary["exact_groups"]:
        raise AssertionError("Exact lookup coverage differs from grouped dataset records.")
    expected_lookup_levels = {
        "exact_zone_pair_time_weather",
        "zone_pair_time",
        "zone_pair",
        "overall_historical_median",
    }
    missing_lookup_levels = expected_lookup_levels - set(
        edge_summary["full_grid_fallback_counts"]
    )
    if missing_lookup_levels:
        raise AssertionError(
            "The dataset did not exercise these fallback levels: "
            + ", ".join(sorted(missing_lookup_levels))
        )

    # Confirm the historical context did not overwrite Phase 2 base estimates.
    base_times_preserved = all(
        float(graph[start][end][key]["base_travel_time_min"])
        == float(historical_graph[start][end][key]["base_travel_time_min"])
        for start, end, key in graph.edges(keys=True)
    )
    edge_summary["base_travel_time_preserved"] = base_times_preserved
    if not base_times_preserved:
        raise AssertionError("Historical lookup changed a base travel time.")

    report = write_report(summary, edge_summary, args.time_slot, args.weather)
    print(f"Dataset records: {summary['records']:,}")
    print(f"Observed pairs: {summary['observed_pairs']:,}/{summary['possible_pairs']:,}")
    print(
        "Exact combinations: "
        f"{summary['exact_groups']:,}/{summary['possible_exact_groups']:,}"
    )
    print(f"Same-zone records: {summary['same_zone_records']:,}")
    print(f"Scenario: {args.time_slot}, {args.weather}")
    print("Edge mapping classes:", edge_summary["edge_classes"])
    print("Fallback usage:", edge_summary["fallback_counts"])
    print("Fallback over all zone/time/weather combinations:", edge_summary["full_grid_fallback_counts"])
    print("Base travel times preserved:", base_times_preserved)
    print("Report:", report)


if __name__ == "__main__":
    main()
