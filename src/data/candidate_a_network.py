"""Build and inspect the Candidate A directed OSM drive network.

Run from the project root with:
    python -m src.data.candidate_a_network

Use --refresh to request a fresh OSM snapshot. The existing 2.5 km graph is
not read for this build and is never changed.
"""

import argparse
import json
import math
import re
from pathlib import Path

import networkx as nx
import osmnx as ox
from pyproj import Transformer
from shapely import transform as shapely_transform
from shapely.geometry import LineString, Point, box, shape
from shapely.ops import unary_union


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ZONE_IDS = [8, 2, 6, 23, 9, 19]
CORE_BOUNDS = (74.319185, 31.507129, 74.355856, 31.534385)
CONTEXT_METERS = 250
CORE_CRS = "EPSG:32643"  # UTM zone 43N, metres, appropriate for Lahore.

GRAPH_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "gulberg_candidate_a_drive_context_250m.graphml"
)
REPORT_FILE = PROJECT_ROOT / "docs" / "PHASE2_CANDIDATE_A_NETWORK.md"
MAP_FILE = PROJECT_ROOT / "output" / "phase2_candidate_a_road_network.png"

ZONE_NAMES_FALLBACK = {
    8: "Gullberg, cantt",
    2: "modelTown,FaisalTown, GardenTown, KotLakhpat, PindiRajputan",
    6: "ferozepur spine",
    23: "canal road",
    9: "central gulberg",
    19: "Ichra-kalma",
}

# These are explicitly estimates for edges without a usable OSM maxspeed tag.
SPEED_FALLBACK_KMH = {
    "motorway": 80.0,
    "motorway_link": 40.0,
    "trunk": 70.0,
    "trunk_link": 35.0,
    "primary": 50.0,
    "primary_link": 30.0,
    "secondary": 45.0,
    "secondary_link": 25.0,
    "tertiary": 40.0,
    "tertiary_link": 25.0,
    "unclassified": 30.0,
    "residential": 30.0,
    "living_street": 15.0,
    "service": 20.0,
    "road": 30.0,
    "track": 20.0,
}
DEFAULT_SPEED_KMH = 30.0

PLACE_CANDIDATES = [
    ("Liberty Market", 31.5118161, 74.3461589, "ambulance"),
    ("Zone 2 incident (proposed)", 31.5073609, 74.3305800, "incident"),
    ("Amanat Eye Hospital (OSM label)", 31.5183213, 74.3404069, "hospital"),
    ("United Christian Hospital (OSM label)", 31.5077753, 74.3412076, "hospital"),
]

TO_METRES = Transformer.from_crs("EPSG:4326", CORE_CRS, always_xy=True).transform
TO_WGS84 = Transformer.from_crs(CORE_CRS, "EPSG:4326", always_xy=True).transform


def project_geometry(geometry, projection):
    """Project a Shapely geometry without relying on deprecated ops.transform."""
    return shapely_transform(geometry, projection, interleaved=False)


def configure_osmnx():
    """Put OSMnx's HTTP response cache inside this project."""
    cache_folder = PROJECT_ROOT / ".cache" / "osmnx"
    cache_folder.mkdir(parents=True, exist_ok=True)
    ox.settings.cache_folder = str(cache_folder)
    ox.settings.use_cache = True
    ox.settings.log_console = False


def find_zone_geojson():
    """Find the existing dataset GeoJSON without changing its contents."""
    candidates = [
        PROJECT_ROOT / "data" / "raw" / "lahore-zones.geojson",
        PROJECT_ROOT / "data" / "processed" / "lahore-zones.geojson",
    ]
    cache_root = (
        PROJECT_ROOT
        / ".cache"
        / "huggingface"
        / "datasets--HaajraMumtaz--LahoreTrafficData"
        / "snapshots"
    )
    if cache_root.exists():
        candidates.extend(sorted(cache_root.glob("*/lahore-zones.geojson")))

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "Could not find the existing lahore-zones.geojson in data/ or the "
        "Hugging Face cache. No replacement zone polygons were created."
    )


def load_zone_polygons(zone_file=None):
    """Load the original selected zone geometries and their source names."""
    zone_file = Path(zone_file) if zone_file else find_zone_geojson()
    document = json.loads(zone_file.read_text(encoding="utf-8"))
    parts = {zone_id: [] for zone_id in ZONE_IDS}
    names = dict(ZONE_NAMES_FALLBACK)

    for feature in document.get("features", []):
        properties = feature.get("properties", {})
        try:
            zone_id = int(properties.get("zoneId"))
        except (TypeError, ValueError):
            continue
        if zone_id not in parts or not feature.get("geometry"):
            continue
        geometry = shape(feature["geometry"])
        if not geometry.is_valid:
            raise ValueError(
                f"Zone {zone_id} has invalid source geometry in {zone_file}; "
                "the original polygon was left unchanged."
            )
        parts[zone_id].append(geometry)
        if properties.get("name"):
            names[zone_id] = str(properties["name"]).strip()

    missing = [zone_id for zone_id, geometries in parts.items() if not geometries]
    if missing:
        raise ValueError(f"Zone GeoJSON is missing required IDs: {missing}")

    return {zone_id: unary_union(geometries) for zone_id, geometries in parts.items()}, names, zone_file


def make_core_and_context_polygons():
    """Make the approved rectangle plus a 250 m projected context buffer."""
    west, south, east, north = CORE_BOUNDS
    core = project_geometry(box(west, south, east, north), TO_METRES)
    buffered = core.buffer(CONTEXT_METERS)
    return core, project_geometry(buffered, TO_WGS84)


def download_candidate_graph():
    """Download a directed drive graph for the buffered Candidate A boundary."""
    configure_osmnx()
    _, context_polygon_wgs84 = make_core_and_context_polygons()
    graph = ox.graph.graph_from_polygon(
        context_polygon_wgs84,
        network_type="drive",
        simplify=True,
        retain_all=True,
        truncate_by_edge=True,
    )
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise RuntimeError("OSM returned an empty drive network for Candidate A.")

    graph.graph["study_area_name"] = "Lahore Candidate A"
    graph.graph["study_area_bounds_wgs84"] = ",".join(map(str, CORE_BOUNDS))
    graph.graph["context_buffer_m"] = CONTEXT_METERS
    graph.graph["zone_ids_used_for_membership"] = ";".join(map(str, ZONE_IDS))
    graph.graph["osm_data_source"] = "OpenStreetMap via OSMnx/Overpass"
    graph.graph["traffic_source"] = "No traffic data; estimated base travel time only"
    graph.graph["attribution"] = "OpenStreetMap contributors, ODbL 1.0"
    return graph


def numeric_osm_speed(value):
    """Parse a numeric OSM speed; return km/h or None when not reliable."""
    if isinstance(value, (list, tuple, set)):
        values = [numeric_osm_speed(item) for item in value]
        values = [item for item in values if item is not None]
        return min(values) if values else None
    if value is None:
        return None

    match = re.search(r"(\d+(?:\.\d+)?)\s*(mph|km/?h|kph)?", str(value), re.I)
    if not match:
        return None
    speed = float(match.group(1))
    unit = (match.group(2) or "km/h").lower()
    if unit == "mph":
        speed *= 1.609344
    if not math.isfinite(speed) or speed <= 0 or speed > 200:
        return None
    return speed


def highway_text(value):
    """Convert OSM highway tags to a short consistent string."""
    if isinstance(value, (list, tuple, set)):
        return ";".join(str(item) for item in value)
    return str(value) if value not in (None, "") else "unknown"


def fallback_speed(highway):
    """Return the documented speed estimate for a highway tag."""
    if isinstance(highway, (list, tuple, set)):
        highway_values = [str(value) for value in highway]
    else:
        highway_values = [str(highway)] if highway else []
    for value in highway_values:
        if value in SPEED_FALLBACK_KMH:
            return SPEED_FALLBACK_KMH[value]
    return DEFAULT_SPEED_KMH


def add_route_attributes(graph, zone_polygons):
    """Add lengths, speeds, time estimates, and geometric zone memberships."""
    zone_polygons_m = {
        zone_id: project_geometry(polygon, TO_METRES)
        for zone_id, polygon in zone_polygons.items()
    }

    for start, end, _, edge in graph.edges(keys=True, data=True):
        geometry = edge.get("geometry")
        if geometry is None:
            geometry = LineString(
                [
                    (float(graph.nodes[start]["x"]), float(graph.nodes[start]["y"])),
                    (float(graph.nodes[end]["x"]), float(graph.nodes[end]["y"])),
                ]
            )
            edge["geometry"] = geometry

        length_m = edge.get("length")
        if length_m is None or float(length_m) <= 0:
            length_m = project_geometry(geometry, TO_METRES).length
        length_m = float(length_m)

        source_speed = numeric_osm_speed(edge.get("maxspeed"))
        if source_speed is None:
            speed_kmh = fallback_speed(edge.get("highway"))
            speed_source = "estimated fallback by highway type"
        else:
            speed_kmh = source_speed
            speed_source = "OSM maxspeed tag"

        line_m = project_geometry(geometry, TO_METRES)
        memberships = [
            zone_id
            for zone_id, polygon in zone_polygons_m.items()
            if line_m.intersects(polygon)
        ]
        time_min = length_m / 1000.0 / speed_kmh * 60.0

        edge["road_length_m"] = length_m
        edge["estimated_speed_kmh"] = float(speed_kmh)
        edge["speed_source"] = speed_source
        edge["base_travel_time_min"] = float(time_min)
        edge["road_name"] = edge.get("name") or "unnamed"
        edge["highway_type"] = highway_text(edge.get("highway"))
        edge["zone_ids"] = ";".join(map(str, memberships))
        edge["is_context_road"] = not bool(memberships)

    graph.graph["distance_units"] = "metres"
    graph.graph["speed_units"] = "km/h"
    graph.graph["base_travel_time_units"] = "minutes"
    graph.graph["zone_membership_method"] = "OSM edge geometry intersects original zone polygon"
    graph.graph["zone_membership_source"] = "Original LahoreTrafficData lahore-zones.geojson"
    graph.graph["speed_fallback"] = json.dumps(SPEED_FALLBACK_KMH, sort_keys=True)
    graph.graph["default_fallback_speed_kmh"] = DEFAULT_SPEED_KMH
    return graph


def physical_signature(start, end, data):
    """Make a direction-independent physical edge key, retaining OSM way IDs."""
    osm_id = data.get("osmid", "unknown")
    if isinstance(osm_id, (list, tuple, set)):
        osm_id = tuple(sorted(map(str, osm_id)))
    else:
        osm_id = (str(osm_id),)
    return frozenset((start, end)), osm_id


def edge_zone_ids(edge):
    """Read membership saved in GraphML's portable semicolon string."""
    raw = edge.get("zone_ids", "")
    if isinstance(raw, (list, tuple, set)):
        return {int(value) for value in raw}
    return {int(value) for value in str(raw).split(";") if value.strip()}


def normalize_graphml_road_attributes(graph):
    """Restore stable numeric and boolean types for custom GraphML attributes."""
    numeric_fields = (
        "road_length_m", "estimated_speed_kmh", "base_travel_time_min",
    )
    for _, _, _, edge in graph.edges(keys=True, data=True):
        for field in numeric_fields:
            if field in edge:
                edge[field] = float(edge[field])
        if "is_context_road" in edge and isinstance(edge["is_context_road"], str):
            edge["is_context_road"] = edge["is_context_road"].strip().lower() in {
                "true", "yes", "1",
            }
    return graph


def load_candidate_graph(graph_file=GRAPH_FILE, zone_polygons=None):
    """Load Candidate A GraphML, or download, annotate, and cache it once."""
    graph_file = Path(graph_file)
    if graph_file.is_file():
        return normalize_graphml_road_attributes(ox.io.load_graphml(graph_file))

    if zone_polygons is None:
        zone_polygons, _, _ = load_zone_polygons()
    graph = add_route_attributes(download_candidate_graph(), zone_polygons)
    graph_file.parent.mkdir(parents=True, exist_ok=True)
    ox.io.save_graphml(graph, graph_file)
    return graph


def get_nearest_node(graph, latitude, longitude):
    """Return the nearest OSM node and its straight-line snap distance."""
    node = ox.distance.nearest_nodes(graph, X=float(longitude), Y=float(latitude))
    node_data = graph.nodes[node]
    distance_m = ox.distance.great_circle(
        float(latitude),
        float(longitude),
        float(node_data["y"]),
        float(node_data["x"]),
    )
    return node, float(distance_m)


def validate_graph(graph, zone_polygons, zone_names, zone_file):
    """Summarize topology, zone coverage, speeds, and requested route checks."""
    weak_components = sorted(
        nx.weakly_connected_components(graph), key=len, reverse=True
    )
    physical_by_zone = {zone_id: set() for zone_id in ZONE_IDS}
    context_physical = set()
    all_physical = set()
    missing_name_edges = 0
    estimated_speed_edges = 0
    oneway_tagged_edges = 0

    for start, end, _, edge in graph.edges(keys=True, data=True):
        signature = physical_signature(start, end, edge)
        all_physical.add(signature)
        memberships = edge_zone_ids(edge)
        for zone_id in memberships:
            physical_by_zone[zone_id].add(signature)
        if not memberships:
            context_physical.add(signature)
        if not edge.get("name"):
            missing_name_edges += 1
        if edge.get("speed_source") != "OSM maxspeed tag":
            estimated_speed_edges += 1
        if str(edge.get("oneway", "")).strip().lower() in {"true", "yes", "1"}:
            oneway_tagged_edges += 1

    zone_polygons_m = {
        zone_id: project_geometry(polygon, TO_METRES)
        for zone_id, polygon in zone_polygons.items()
    }
    projected_nodes = {
        node: project_geometry(
            Point(float(data["x"]), float(data["y"])), TO_METRES
        )
        for node, data in graph.nodes(data=True)
    }
    zone_counts = {}
    for zone_id in ZONE_IDS:
        nodes = 0
        intersections = 0
        for node, data in graph.nodes(data=True):
            if projected_nodes[node].intersects(zone_polygons_m[zone_id]):
                nodes += 1
                if int(data.get("street_count", 0)) >= 3:
                    intersections += 1
        zone_counts[zone_id] = {
            "name": zone_names[zone_id],
            "nodes": nodes,
            "intersections": intersections,
            "physical_roads": len(physical_by_zone[zone_id]),
        }

    locations = []
    node_for_place = {}
    for name, latitude, longitude, place_type in PLACE_CANDIDATES:
        node, snap_distance = get_nearest_node(graph, latitude, longitude)
        node_for_place[name] = node
        locations.append({
            "name": name,
            "type": place_type,
            "latitude": latitude,
            "longitude": longitude,
            "nearest_node": node,
            "snap_distance_m": snap_distance,
        })

    path_checks = []
    route_pairs = [
        ("Liberty Market", "Zone 2 incident (proposed)"),
        ("Zone 2 incident (proposed)", "Amanat Eye Hospital (OSM label)"),
        ("Zone 2 incident (proposed)", "United Christian Hospital (OSM label)"),
    ]
    for start_name, end_name in route_pairs:
        start_node = node_for_place[start_name]
        end_node = node_for_place[end_name]
        try:
            def road_length_weight(_start, _end, edge_data):
                """Return a numeric minimum length, including parallel roads."""
                if graph.is_multigraph():
                    road_edges = edge_data.values()
                else:
                    road_edges = [edge_data]
                lengths = [
                    float(edge.get("road_length_m", edge.get("length", 0)))
                    for edge in road_edges
                ]
                return min(lengths)

            path = nx.shortest_path(
                graph, start_node, end_node, weight=road_length_weight
            )
            distance_m = 0.0
            for first, second in zip(path, path[1:]):
                distance_m += min(
                    float(data["road_length_m"])
                    for data in graph[first][second].values()
                )
            path_checks.append({
                "from": start_name,
                "to": end_name,
                "reachable": True,
                "distance_m": distance_m,
                "path_nodes": len(path),
            })
        except nx.NetworkXNoPath:
            path_checks.append({
                "from": start_name,
                "to": end_name,
                "reachable": False,
                "distance_m": None,
                "path_nodes": 0,
            })

    return {
        "zone_file": str(zone_file),
        "node_count": graph.number_of_nodes(),
        "directed_edge_count": graph.number_of_edges(),
        "physical_road_signatures": len(all_physical),
        "parallel_directed_endpoint_pairs": sum(
            1 for start, end in set(graph.edges())
            if graph.number_of_edges(start, end) > 1
        ),
        "oneway_tagged_directed_edges": oneway_tagged_edges,
        "weak_component_count": len(weak_components),
        "largest_component_nodes": len(weak_components[0]) if weak_components else 0,
        "largest_component_percent": (
            100 * len(weak_components[0]) / graph.number_of_nodes()
            if weak_components and graph.number_of_nodes()
            else 0.0
        ),
        "zone_counts": zone_counts,
        "context_physical_roads": len(context_physical),
        "context_directed_edges": sum(
            1 for _, _, _, edge in graph.edges(keys=True, data=True)
            if not edge_zone_ids(edge)
        ),
        "missing_speed_edges": estimated_speed_edges,
        "missing_speed_percent": 100 * estimated_speed_edges / max(1, graph.number_of_edges()),
        "missing_name_edges": missing_name_edges,
        "missing_name_percent": 100 * missing_name_edges / max(1, graph.number_of_edges()),
        "locations": locations,
        "path_checks": path_checks,
    }


def draw_candidate_map(graph, zone_polygons, zone_names, validation):
    """Save a clean overview of roads, zone membership, and locations."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    core, _ = make_core_and_context_polygons()
    zone_colors = {
        8: "#e76f51",
        2: "#2a9d8f",
        6: "#457b9d",
        23: "#f4a261",
        9: "#9b5de5",
        19: "#e9c46a",
    }
    multi_color = "#6f42c1"
    context_color = "#9aa0a6"
    fig, ax = plt.subplots(figsize=(13, 9), dpi=160)

    # Draw zone outlines separately so overlap remains visible.
    for zone_id in ZONE_IDS:
        projected = project_geometry(zone_polygons[zone_id], TO_METRES).intersection(
            core.buffer(CONTEXT_METERS)
        )
        parts = list(projected.geoms) if projected.geom_type == "MultiPolygon" else [projected]
        first_part = True
        for part in parts:
            if part.is_empty or part.geom_type != "Polygon":
                continue
            x_values, y_values = part.exterior.xy
            ax.plot(
                x_values,
                y_values,
                color=zone_colors[zone_id],
                linewidth=1.8,
                alpha=0.85,
                label=f"Zone {zone_id}: {zone_names[zone_id]}" if first_part else None,
                zorder=2,
            )
            first_part = False

    # Draw one representative of a physical road signature to avoid doubled lines.
    seen = set()
    for start, end, _, edge in graph.edges(keys=True, data=True):
        signature = physical_signature(start, end, edge)
        if signature in seen:
            continue
        seen.add(signature)
        geometry = edge.get("geometry")
        if geometry is None:
            geometry = LineString([
                (graph.nodes[start]["x"], graph.nodes[start]["y"]),
                (graph.nodes[end]["x"], graph.nodes[end]["y"]),
            ])
        geometry_m = project_geometry(geometry, TO_METRES)
        memberships = edge_zone_ids(edge)
        if not memberships:
            color, width, zorder = context_color, 0.55, 1
        elif len(memberships) > 1:
            color, width, zorder = multi_color, 0.8, 3
        else:
            color, width, zorder = zone_colors[next(iter(memberships))], 0.65, 2
        if geometry_m.geom_type == "LineString":
            x_values, y_values = geometry_m.xy
            ax.plot(x_values, y_values, color=color, linewidth=width, alpha=0.8, zorder=zorder)

    core_x, core_y = core.exterior.xy
    ax.plot(core_x, core_y, color="#111827", linewidth=2.7, label="Candidate A core boundary", zorder=4)

    markers = {
        "ambulance": ("o", "#1d3557"),
        "incident": ("*", "#f77f00"),
        "hospital": ("s", "#d62828"),
    }
    text_offsets = {
        "Liberty Market": (8, 8),
        "Zone 2 incident (proposed)": (-112, 10),
        "Amanat Eye Hospital (OSM label)": (8, 10),
        "United Christian Hospital (OSM label)": (8, -24),
    }
    for location in validation["locations"]:
        point = project_geometry(
            Point(location["longitude"], location["latitude"]),
            TO_METRES,
        )
        marker, color = markers[location["type"]]
        ax.scatter(
            point.x,
            point.y,
            marker=marker,
            s=125 if marker == "*" else 80,
            color=color,
            edgecolors="white",
            linewidths=1.0,
            zorder=6,
        )
        ax.annotate(
            location["name"],
            (point.x, point.y),
            xytext=text_offsets[location["name"]],
            textcoords="offset points",
            fontsize=8,
            color=color,
            weight="bold",
            arrowprops={"arrowstyle": "-", "color": color, "lw": 0.7},
            zorder=7,
        )

    legend_items = [
        Line2D([0], [0], color=zone_colors[z], lw=2, label=f"Zone {z} boundary")
        for z in ZONE_IDS
    ]
    legend_items.extend([
        Line2D([0], [0], color=multi_color, lw=2, label="Road intersects multiple zones"),
        Line2D([0], [0], color=context_color, lw=2, label="Context road (outside all six zones)"),
        Line2D([0], [0], color="#111827", lw=2.7, label="Candidate A core boundary"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#1d3557", label="Ambulance", markersize=8),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#f77f00", label="Proposed incident", markersize=11),
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#d62828", label="OSM-labeled hospital", markersize=7),
    ])
    ax.legend(handles=legend_items, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)
    ax.set_xlim(core.bounds[0] - 450, core.bounds[2] + 450)
    ax.set_ylim(core.bounds[1] - 450, core.bounds[3] + 450)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title("Candidate A: OSM drive roads and six-zone membership", weight="bold")
    ax.set_xlabel("UTM 43N easting (km)")
    ax.set_ylabel("UTM 43N northing (km)")
    ax.set_xticks(ax.get_xticks())
    ax.set_yticks(ax.get_yticks())
    ax.set_xticklabels([f"{value / 1000:.1f}" for value in ax.get_xticks()])
    ax.set_yticklabels([f"{value / 1000:.1f}" for value in ax.get_yticks()])
    ax.grid(alpha=0.15)
    fig.text(
        0.01,
        0.01,
        "Zone boundaries can overlap. Road membership is assigned by geometry intersection; the study rectangle is not a zone polygon.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.03, 0.78, 1))
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(MAP_FILE, bbox_inches="tight")
    plt.close(fig)
    return MAP_FILE


def write_validation_report(validation, graph):
    """Write a concise report using only values measured from this graph."""
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Phase 2 — Candidate A road-network validation",
        "",
        "This report describes the cached OSM drive-network snapshot used for the Candidate A academic demonstration. OSM data can change and may be incomplete. Base travel times are estimates, not traffic observations.",
        "",
        "## Study boundary and sources",
        "",
        f"- Core WGS84 bounds: west {CORE_BOUNDS[0]}, east {CORE_BOUNDS[2]}, south {CORE_BOUNDS[1]}, north {CORE_BOUNDS[3]}.",
        f"- Core area: {project_geometry(box(CORE_BOUNDS[0], CORE_BOUNDS[1], CORE_BOUNDS[2], CORE_BOUNDS[3]), TO_METRES).area / 1_000_000:.2f} km².",
        f"- Road context: approximately {CONTEXT_METERS} m around the core, projected in {CORE_CRS} before buffering.",
        "- Original zone source: cached `lahore-zones.geojson` from the Hugging Face dataset. Zone polygons were loaded but not edited.",
        "- Road-zone membership uses intersection between each road geometry and each selected original polygon. Multiple zone memberships are allowed; no matching zone means context road.",
        "- The source GraphML and GeoPackage zone labels are not used for membership.",
        "",
        "## Graph summary",
        "",
        f"- Nodes: {validation['node_count']:,}.",
        f"- Directed edges: {validation['directed_edge_count']:,}.",
        f"- Direction-independent physical road signatures: {validation['physical_road_signatures']:,}.",
        f"- Parallel directed endpoint pairs: {validation['parallel_directed_endpoint_pairs']:,}; one-way-tagged directed edges: {validation['oneway_tagged_directed_edges']:,}.",
        f"- Weakly connected components: {validation['weak_component_count']:,}.",
        f"- Largest component: {validation['largest_component_nodes']:,} nodes ({validation['largest_component_percent']:.2f}% of all nodes).",
        f"- Context roads: {validation['context_physical_roads']:,} physical signatures, {validation['context_directed_edges']:,} directed edges.",
        f"- Edges estimated without a parseable OSM maxspeed: {validation['missing_speed_edges']:,} ({validation['missing_speed_percent']:.1f}%).",
        f"- Edges without an OSM road name: {validation['missing_name_edges']:,} ({validation['missing_name_percent']:.1f}%).",
        "",
        "## Zone coverage",
        "",
        "Counts overlap where road geometries or nodes are in multiple source polygons. Intersections are nodes with `street_count >= 3`.",
        "",
        "| Zone | Source name | Nodes | Intersections | Physical road signatures |",
        "|---:|---|---:|---:|---:|",
    ]
    for zone_id in ZONE_IDS:
        item = validation["zone_counts"][zone_id]
        lines.append(
            f"| {zone_id} | {item['name']} | {item['nodes']:,} | {item['intersections']:,} | {item['physical_roads']:,} |"
        )

    lines.extend([
        "",
        "## Location snapping and directed paths",
        "",
        "Snap distances are straight-line distance from the supplied place coordinate to its nearest graph node. Road distances use the shortest directed path by `road_length_m`.",
        "",
        "| Location | Type | Nearest OSM node | Snap distance (m) |",
        "|---|---|---:|---:|",
    ])
    for place in validation["locations"]:
        lines.append(
            f"| {place['name']} | {place['type']} | {place['nearest_node']} | {place['snap_distance_m']:.1f} |"
        )
    lines.extend([
        "",
        "| Directed trip | Reachable | Road distance (km) | Path nodes |",
        "|---|:---:|---:|---:|",
    ])
    for route in validation["path_checks"]:
        distance = "—" if route["distance_m"] is None else f"{route['distance_m'] / 1000:.3f}"
        lines.append(
            f"| {route['from']} → {route['to']} | {'yes' if route['reachable'] else 'no'} | {distance} | {route['path_nodes']} |"
        )

    lines.extend([
        "",
        "## Estimated speed rule",
        "",
        "A numeric OSM `maxspeed` tag is used when parseable. Otherwise, an explicit estimate is assigned by the OSM `highway` type using the table below. These estimates are not claimed posted limits. Travel time is `length_m / 1000 / estimated_speed_kmh * 60`.",
        "",
        "| Highway type | Fallback km/h |",
        "|---|---:|",
    ])
    for highway, speed in SPEED_FALLBACK_KMH.items():
        lines.append(f"| {highway} | {speed:g} |")
    lines.extend([
        f"| Unknown or other | {DEFAULT_SPEED_KMH:g} |",
        "",
        "## Map preview",
        "",
        f"![Candidate A road network and zone memberships](../output/{MAP_FILE.name})",
        "",
        "## Limitations",
        "",
        "- OSM coverage and tags are community-maintained and may be incomplete or out of date.",
        "- Hospital names are OSM labels; operating status, emergency capability, capacity, and availability were not verified.",
        "- The incident coordinate is a proposed demonstration point, not a real reported emergency.",
        "- No historical traffic multiplier, ML prediction, live traffic observation, or A* route calculation is applied in this phase.",
        "- Parallel edges and directed edges are retained. Disconnected components are reported rather than discarded.",
    ])
    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return REPORT_FILE


def build_candidate_a(refresh=False):
    """Load or download the Candidate A graph, then validate and visualize it."""
    zone_polygons, zone_names, zone_file = load_zone_polygons()
    if GRAPH_FILE.exists() and not refresh:
        graph = load_candidate_graph(GRAPH_FILE, zone_polygons)
    else:
        graph = download_candidate_graph()

    graph = add_route_attributes(graph, zone_polygons)
    validation = validate_graph(graph, zone_polygons, zone_names, zone_file)
    draw_candidate_map(graph, zone_polygons, zone_names, validation)

    # Rewrite only the separate Candidate A cache. Do not touch the old radius graph.
    GRAPH_FILE.parent.mkdir(parents=True, exist_ok=True)
    ox.io.save_graphml(graph, GRAPH_FILE)
    write_validation_report(validation, graph)
    return graph, validation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="request a fresh OSM snapshot instead of using the Candidate A cache",
    )
    args = parser.parse_args()
    graph, validation = build_candidate_a(refresh=args.refresh)
    print(f"Graph: {GRAPH_FILE}")
    print(f"Map: {MAP_FILE}")
    print(f"Report: {REPORT_FILE}")
    print(json.dumps(validation, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
