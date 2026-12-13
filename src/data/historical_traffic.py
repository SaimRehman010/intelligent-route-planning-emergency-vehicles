"""Historical, zone-level traffic summaries for the Lahore dataset.

These estimates describe historical zone-to-zone records. They are not live
traffic measurements and are not attached to individual OSM road edges.
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from huggingface_hub import hf_hub_download
from shapely.geometry import Point, shape

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_FOLDER = PROJECT_ROOT / "src"
if str(SRC_FOLDER) not in sys.path:
    sys.path.insert(0, str(SRC_FOLDER))
from dataset_loader import DATASET_ID, load_lahore_traffic_data


OUTPUT_FOLDER = PROJECT_ROOT / "output" / "historical_traffic"
GULBERG_ZONE_ID = 9
COMPANION_FILES = [
    "lahore-zones.geojson",
    "lahore_graph_zoned.graphml",
    "edges_with_zones.gpkg",
]


def filter_zone_records(data, zone_id=GULBERG_ZONE_ID):
    """Select rows that start or end in a named dataset zone."""
    return data[
        data["origin_zone"].eq(zone_id) | data["dest_zone"].eq(zone_id)
    ].copy()


def summarize_historical_traffic(data, zone_id=GULBERG_ZONE_ID):
    """Summarize zone-pair travel time and congestion context."""
    relevant = filter_zone_records(data, zone_id)
    weekday = relevant[relevant["is_weekend"].eq(0)]
    weekend = relevant[relevant["is_weekend"].eq(1)]

    def by_group(frame, column):
        summary = frame.groupby(column, dropna=False).agg(
            records=("congestion_multiplier", "size"),
            median_congestion_multiplier=("congestion_multiplier", "median"),
            mean_congestion_multiplier=("congestion_multiplier", "mean"),
            median_estimated_travel_time_min=("estimated_travel_time_min", "median"),
        )
        return summary.sort_values("median_congestion_multiplier", ascending=False)

    pairs = relevant.groupby(["origin_zone", "dest_zone"], as_index=False).agg(
        records=("congestion_multiplier", "size"),
        median_congestion_multiplier=("congestion_multiplier", "median"),
        median_estimated_travel_time_min=("estimated_travel_time_min", "median"),
    ).sort_values("records", ascending=False)

    return {
        "zone_id": int(zone_id),
        "records": int(len(relevant)),
        "dataset_records": int(len(data)),
        "share_percent": float(100 * len(relevant) / len(data)) if len(data) else 0.0,
        "unique_directed_zone_pairs": int(pairs.shape[0]),
        "median_congestion_multiplier": float(relevant["congestion_multiplier"].median()) if len(relevant) else None,
        "median_estimated_travel_time_min": float(relevant["estimated_travel_time_min"].median()) if len(relevant) else None,
        "time_slot": by_group(relevant, "time_slot"),
        "weekday_vs_weekend": pd.DataFrame([
            {
                "day_group": name,
                "records": len(frame),
                "median_congestion_multiplier": frame["congestion_multiplier"].median(),
                "median_estimated_travel_time_min": frame["estimated_travel_time_min"].median(),
            }
            for name, frame in [("weekday", weekday), ("weekend", weekend)]
        ]).set_index("day_group"),
        "weather": by_group(relevant, "weather_condition"),
        "construction": by_group(relevant, "is_construction"),
        "zone_pairs": pairs,
    }


def save_historical_charts(summary, output_folder=OUTPUT_FOLDER):
    """Save simple congestion charts for time, weather, and construction."""
    output_folder = Path(output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)
    chart_specs = [
        ("time_slot", "median_congestion_multiplier", "Historical congestion by time slot"),
        ("weather", "median_congestion_multiplier", "Historical congestion by weather"),
        ("construction", "median_congestion_multiplier", "Historical congestion by construction"),
    ]
    paths = []
    for name, column, title in chart_specs:
        values = summary[name][column].sort_values(ascending=False)
        figure, axis = plt.subplots(figsize=(8, 4.5))
        values.plot(kind="bar", color="#d97706", ax=axis)
        axis.set_title(title + " (zone 9 records; historical, not live)")
        axis.set_ylabel("Median congestion multiplier")
        axis.set_xlabel(name.replace("_", " ").title())
        axis.grid(axis="y", alpha=0.25)
        figure.tight_layout()
        path = output_folder / f"{name}_congestion.png"
        figure.savefig(path, dpi=150)
        plt.close(figure)
        paths.append(path)
    return paths


def _download_companion_file(filename, cache_dir):
    """Load a published geography artifact into the project-local HF cache."""
    return hf_hub_download(
        repo_id=DATASET_ID,
        filename=filename,
        repo_type="dataset",
        cache_dir=str(cache_dir),
    )


def inspect_companion_geography(graph, cache_dir=None):
    """Compare companion files to the current OSM graph without assigning costs.

    The large GraphML and GeoPackage are downloaded only when this diagnostic
    is run. The function checks zone polygons, shared OSM identifiers, and the
    GeoPackage's zone-field quality. It never transfers multipliers to edges.
    """
    import networkx as nx

    cache_dir = Path(cache_dir or PROJECT_ROOT / ".cache" / "huggingface")
    paths = {
        name: _download_companion_file(name, cache_dir)
        for name in COMPANION_FILES
    }
    with open(paths["lahore-zones.geojson"], encoding="utf-8") as zone_file:
        zone_document = json.load(zone_file)

    polygons = {}
    names = {}
    for feature in zone_document.get("features", []):
        properties = feature.get("properties", {})
        try:
            zone_id = int(properties.get("zoneId"))
        except (TypeError, ValueError):
            continue
        if feature.get("geometry"):
            polygons.setdefault(zone_id, shape(feature["geometry"]))
            names.setdefault(zone_id, str(properties.get("name", "")).strip())

    companion = nx.read_graphml(paths["lahore_graph_zoned.graphml"])
    current_node_ids = {str(node) for node in graph.nodes}
    companion_node_ids = {str(node) for node in companion.nodes}
    current_ways = {
        str(way)
        for _, _, data in graph.edges(data=True)
        for way in _as_values(data.get("osmid"))
    }
    companion_ways = {
        str(way)
        for _, _, data in companion.edges(data=True)
        for way in _as_values(data.get("osmid"))
    }
    shared_nodes = current_node_ids & companion_node_ids
    shared_ways = current_ways & companion_ways
    current_directed_edges = {
        (str(start), str(end), tuple(sorted(str(value) for value in _as_values(data.get("osmid")))))
        for start, end, data in graph.edges(data=True)
    }
    companion_directed_edges = {
        (str(start), str(end), tuple(sorted(str(value) for value in _as_values(data.get("osmid")))))
        for start, end, data in companion.edges(data=True)
    }
    shared_directed_edges = current_directed_edges & companion_directed_edges

    zone_id = GULBERG_ZONE_ID
    zone_polygon = polygons.get(zone_id)
    nodes_inside_zone = 0
    edges_inside_zone = 0
    if zone_polygon is not None:
        nodes_inside_zone = sum(
            zone_polygon.covers(Point(float(data["x"]), float(data["y"])))
            for _, data in graph.nodes(data=True)
        )
        for start, end, _key, _data in graph.edges(keys=True, data=True):
            start_data, end_data = graph.nodes[start], graph.nodes[end]
            midpoint = Point(
                (float(start_data["x"]) + float(end_data["x"])) / 2,
                (float(start_data["y"]) + float(end_data["y"])) / 2,
            )
            if zone_polygon.covers(midpoint):
                edges_inside_zone += 1

    with sqlite3.connect(paths["edges_with_zones.gpkg"]) as connection:
        layer_name = connection.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type='features' LIMIT 1"
        ).fetchone()[0]
        gpkg_srs_id = connection.execute(
            "SELECT srs_id FROM gpkg_contents WHERE table_name=?", (layer_name,)
        ).fetchone()[0]
        zone_counts = connection.execute(
            f'SELECT "zoneId", COUNT(*) FROM "{layer_name}" GROUP BY "zoneId"'
        ).fetchall()
        gpkg_edge_count = int(connection.execute(
            f'SELECT COUNT(*) FROM "{layer_name}"'
        ).fetchone()[0])

    normalized_zone_counts = {
        "missing": sum(count for zone, count in zone_counts if zone is None),
        "zero_or_unassigned": sum(count for zone, count in zone_counts if zone == 0),
        "nonzero_zone_ids": {
            str(zone): int(count) for zone, count in zone_counts
            if zone not in (None, 0)
        },
    }
    companion_zone9_nodes = sum(
        str(data.get("zone_id")) == str(zone_id)
        for _, data in companion.nodes(data=True)
    )
    companion_zone9_edges = sum(
        str(data.get("zone_id")) == str(zone_id)
        for _, _, data in companion.edges(data=True)
    )
    companion_nodes_in_polygon = 0
    companion_edges_in_polygon = 0
    if zone_polygon is not None:
        companion_nodes_in_polygon = sum(
            zone_polygon.covers(Point(float(data["x"]), float(data["y"])))
            for _, data in companion.nodes(data=True)
        )
        for start, end, _data in companion.edges(data=True):
            start_data, end_data = companion.nodes[start], companion.nodes[end]
            midpoint = Point(
                (float(start_data["x"]) + float(end_data["x"])) / 2,
                (float(start_data["y"]) + float(end_data["y"])) / 2,
            )
            if zone_polygon.covers(midpoint):
                companion_edges_in_polygon += 1

    return {
        "companion_graph_nodes": companion.number_of_nodes(),
        "companion_graph_directed_edges": companion.number_of_edges(),
        "current_graph_nodes": graph.number_of_nodes(),
        "current_graph_directed_edges": graph.number_of_edges(),
        "shared_osm_node_ids": len(shared_nodes),
        "shared_osm_node_id_percent_of_current": 100 * len(shared_nodes) / max(1, len(current_node_ids)),
        "shared_osm_way_ids": len(shared_ways),
        "current_unique_osm_way_ids": len(current_ways),
        "shared_directed_osm_edge_signatures": len(shared_directed_edges),
        "zone_names": names,
        "zone_9_name": names.get(zone_id),
        "current_graph_zone_9_nodes_by_polygon": nodes_inside_zone,
        "current_graph_zone_9_edges_by_midpoint": edges_inside_zone,
        "companion_zone_9_nodes": companion_zone9_nodes,
        "companion_zone_9_edges": companion_zone9_edges,
        "companion_nodes_in_zone_9_polygon": companion_nodes_in_polygon,
        "companion_edges_in_zone_9_polygon": companion_edges_in_polygon,
        "gpkg_edges": gpkg_edge_count,
        "gpkg_srs_id": gpkg_srs_id,
        "gpkg_zone_id_counts": normalized_zone_counts,
        "road_level_traffic_mapping": False,
        "limitation": (
            "The zone polygons and shared OSM identifiers support geographic/topology comparison. "
            "Dataset records identify zone pairs, not OSM ways or route geometry. The companion "
            "GraphML labels only 40 nodes/85 edges as zone 9, although 855 nodes/2,165 edges fall "
            "inside the zone 9 polygon; the GeoPackage edge zoneId field is 0 or missing. Do not "
            "treat those edge zone tags as a complete crosswalk or apply multipliers to individual "
            "road edges."
        ),
    }


def _as_values(value):
    if isinstance(value, (list, tuple, set)):
        return value
    return [value]


def print_summary(summary):
    """Print a compact report with explicit historical labeling."""
    print("Historical Lahore traffic summary (not live observations)")
    print(f"Zone {summary['zone_id']} rows: {summary['records']:,}/{summary['dataset_records']:,} ({summary['share_percent']:.2f}%)")
    print(f"Directed zone pairs: {summary['unique_directed_zone_pairs']}")
    print(f"Median congestion multiplier: {summary['median_congestion_multiplier']:.3f}")
    print(f"Median estimated zone-trip time: {summary['median_estimated_travel_time_min']:.2f} minutes")
    for key, title in [("time_slot", "Time slots"), ("weekday_vs_weekend", "Weekday/weekend"), ("weather", "Weather"), ("construction", "Construction")]:
        print(f"\n{title}:")
        print(summary[key].round(3).to_string())
    print("\nZone-pair estimates use distance / speed_limit * 60 * congestion_multiplier.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect-geography", action="store_true", help="download and compare all three large/small companion geography files")
    parser.add_argument("--show", action="store_true", help="also display saved charts")
    args = parser.parse_args()

    data = load_lahore_traffic_data()
    summary = summarize_historical_traffic(data)
    paths = save_historical_charts(summary)
    print_summary(summary)
    print("Charts:", *(str(path.relative_to(PROJECT_ROOT)) for path in paths), sep="\n  ")

    if args.inspect_geography:
        from data.road_network import load_road_network
        report = inspect_companion_geography(load_road_network())
        print("\nGeographical companion inspection:")
        for key, value in report.items():
            print(f"{key}: {value}")

    if args.show:
        for path in paths:
            image = plt.imread(path)
            plt.figure(figsize=(8, 4.5))
            plt.imshow(image)
            plt.axis("off")
        plt.show()


if __name__ == "__main__":
    main()
