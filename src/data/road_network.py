"""Download, cache, and prepare the real OpenStreetMap drive network."""

import re
from functools import lru_cache
from pathlib import Path

import networkx as nx
import osmnx as ox


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_FOLDER = PROJECT_ROOT / "data" / "processed"
GRAPH_FILE = DATA_FOLDER / "gulberg_liberty_drive_2500m.graphml"
LOCATION = "Liberty Market, Lahore, Pakistan"
DEFAULT_DESTINATION = "Kalma Chowk, Lahore, Pakistan"
RADIUS_METERS = 2500


def _configure_osmnx():
    """Keep OSMnx request caching relative to this project."""
    cache_folder = PROJECT_ROOT / ".cache" / "osmnx"
    cache_folder.mkdir(parents=True, exist_ok=True)
    ox.settings.cache_folder = str(cache_folder)
    ox.settings.use_cache = True
    ox.settings.log_console = False


def _has_numeric_maxspeed(value):
    """Return true if OpenStreetMap supplied a parseable numeric speed tag."""
    if isinstance(value, (list, tuple, set)):
        return any(_has_numeric_maxspeed(item) for item in value)
    if value is None:
        return False

    for part in str(value).split(";"):
        if re.fullmatch(
            r"\s*\d+(?:\.\d+)?\s*(?:mph|km/?h|kph)?\s*",
            part,
            flags=re.IGNORECASE,
        ):
            return True
    return False


def _prepare_graph(graph):
    """Add distance/time fields while preserving OSM nodes and directed edges."""
    # Record which highway types have a valid maxspeed before OSMnx fills gaps.
    tagged_highway_types = set()
    for _, _, _, edge in graph.edges(keys=True, data=True):
        if _has_numeric_maxspeed(edge.get("maxspeed")):
            highway = edge.get("highway", "unknown")
            if isinstance(highway, (list, tuple, set)):
                highway = next(iter(highway), "unknown")
            tagged_highway_types.add(str(highway))

    # OSMnx estimates missing speeds by highway type when possible, otherwise
    # it uses a graph-wide fallback. Imputed values are not posted speed limits.
    for _, _, _, edge in graph.edges(keys=True, data=True):
        known_limit = _has_numeric_maxspeed(edge.get("maxspeed"))
        edge["speed_limit_known"] = known_limit
        highway = edge.get("highway", "unknown")
        if isinstance(highway, (list, tuple, set)):
            highway_values = [str(item) for item in highway]
            primary_highway = highway_values[0] if highway_values else "unknown"
            edge["road_type"] = ";".join(highway_values)
        else:
            primary_highway = str(highway)
            edge["road_type"] = primary_highway
        if known_limit:
            edge["speed_source"] = "OpenStreetMap maxspeed"
        elif primary_highway in tagged_highway_types:
            edge["speed_source"] = "OSMnx highway-type estimate"
        else:
            edge["speed_source"] = "OSMnx graph-wide fallback estimate"
        edge["road_name"] = str(edge.get("name", "unnamed"))
        edge["oneway_restriction"] = str(edge.get("oneway", False))

    graph = ox.routing.add_edge_speeds(graph)
    graph = ox.routing.add_edge_travel_times(graph)

    for _, _, _, edge in graph.edges(keys=True, data=True):
        edge["distance_m"] = float(edge["length"])
        edge["distance_km"] = float(edge["length"]) / 1000.0
        edge["travel_time_seconds"] = float(edge["travel_time"])
        edge["normal_travel_time"] = float(edge["travel_time"]) / 60.0
        edge["travel_time"] = edge["normal_travel_time"]
        edge["condition"] = "normal"
        edge["traffic_multiplier"] = 1.0

    graph.graph["coordinate_system"] = "WGS84"
    graph.graph["osm_data_source"] = "OpenStreetMap contributors via OSMnx/Overpass"
    graph.graph["network_type"] = "drive"
    graph.graph["osm_attribution"] = "OpenStreetMap contributors, ODbL 1.0"
    graph.graph["traffic_source"] = "free-flow estimate from OSM speed data"
    graph.graph["coverage_location"] = LOCATION
    graph.graph["requested_radius_m"] = RADIUS_METERS
    return graph


def download_road_network():
    """Download the real directed driving network around Liberty Market."""
    _configure_osmnx()
    center_latitude, center_longitude = ox.geocode(LOCATION)
    destination_latitude, destination_longitude = ox.geocode(DEFAULT_DESTINATION)

    graph = ox.graph.graph_from_point(
        (center_latitude, center_longitude),
        dist=RADIUS_METERS,
        network_type="drive",
        simplify=True,
        retain_all=True,
    )
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise RuntimeError("OpenStreetMap returned an empty driving network.")

    graph = _prepare_graph(graph)
    start_node = ox.distance.nearest_nodes(
        graph, X=center_longitude, Y=center_latitude
    )
    destination_node = ox.distance.nearest_nodes(
        graph, X=destination_longitude, Y=destination_latitude
    )
    center_to_destination_m = ox.distance.great_circle(
        center_latitude,
        center_longitude,
        destination_latitude,
        destination_longitude,
    )
    if center_to_destination_m > RADIUS_METERS:
        raise ValueError(
            f"{DEFAULT_DESTINATION} is outside the requested {RADIUS_METERS} m coverage. "
            "Choose a destination inside the downloaded map."
        )

    graph.graph["query_center_lat"] = float(center_latitude)
    graph.graph["query_center_lon"] = float(center_longitude)
    graph.graph["demo_start_node"] = int(start_node)
    graph.graph["demo_start_place"] = LOCATION
    graph.graph["demo_destination_node"] = int(destination_node)
    graph.graph["demo_destination_place"] = DEFAULT_DESTINATION
    return graph


def _restore_graph_types(graph):
    """Restore numeric attributes that GraphML readers may return as strings."""
    numeric_node_fields = ["x", "y", "street_count"]
    for _, data in graph.nodes(data=True):
        for field in numeric_node_fields:
            if field in data:
                data[field] = float(data[field]) if field in ("x", "y") else int(float(data[field]))

    numeric_edge_fields = [
        "length", "distance_m", "distance_km", "speed_kph",
        "travel_time_seconds", "travel_time", "normal_travel_time",
        "traffic_multiplier",
    ]
    boolean_edge_fields = ["speed_limit_known"]
    for _, _, _, data in graph.edges(keys=True, data=True):
        for field in numeric_edge_fields:
            if field in data:
                data[field] = float(data[field])
        for field in boolean_edge_fields:
            if field in data and isinstance(data[field], str):
                data[field] = data[field].lower() == "true"
        data.setdefault("condition", "normal")
        data.setdefault("speed_source", "unknown")

    for field in [
        "requested_radius_m", "query_center_lat", "query_center_lon",
        "demo_start_node", "demo_destination_node",
    ]:
        if field in graph.graph:
            graph.graph[field] = float(graph.graph[field])
    for field in ["demo_start_node", "demo_destination_node"]:
        if field in graph.graph:
            graph.graph[field] = int(graph.graph[field])
    graph.graph.setdefault(
        "osm_data_source", "OpenStreetMap contributors via OSMnx/Overpass"
    )
    graph.graph.setdefault("network_type", "drive")
    graph.graph.setdefault("osm_attribution", "OpenStreetMap contributors, ODbL 1.0")
    return graph


@lru_cache(maxsize=3)
def _read_cached_graph(path, modified_ns, file_size):
    """Keep one unmodified GraphML template in memory for this file version."""
    graph = ox.load_graphml(filepath=path)
    needs_metadata_save = "osm_data_source" not in graph.graph
    graph = _restore_graph_types(graph)
    if needs_metadata_save:
        ox.save_graphml(graph, filepath=path)
    return graph


def load_road_network(force_download=False, graph_file=GRAPH_FILE):
    """Load the local GraphML cache or fetch the network on first use."""
    _configure_osmnx()
    graph_file = Path(graph_file)
    if graph_file.exists() and not force_download:
        file_stat = graph_file.stat()
        template = _read_cached_graph(
            str(graph_file.resolve()), file_stat.st_mtime_ns, file_stat.st_size
        )
        # Copy node/edge dictionaries so one caller cannot change the template.
        return template.copy()

    _read_cached_graph.cache_clear()
    graph = download_road_network()
    graph_file.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(graph, filepath=graph_file)
    return graph


def get_graph_positions(graph):
    """Return graph node positions as (longitude, latitude) pairs."""
    return {
        node: (float(data["x"]), float(data["y"]))
        for node, data in graph.nodes(data=True)
    }


def count_physical_road_connections(graph):
    """Count direction-independent OSM road segments without collapsing graph edges."""
    return len({
        _physical_connection_signature(start, end, data)
        for start, end, _, data in graph.edges(keys=True, data=True)
    })


def _physical_connection_signature(start, end, data):
    """Build a direction-independent key for a physical OSM road connection."""
    osm_ids = data.get("osmid", "unknown")
    if isinstance(osm_ids, (list, tuple, set)):
        osm_ids = tuple(sorted(str(value) for value in osm_ids))
    else:
        osm_ids = (str(osm_ids),)
    return frozenset((start, end)), osm_ids


def graph_summary(graph):
    """Return basic coverage and speed-source counts for the loaded graph."""
    all_edges = list(graph.edges(keys=True, data=True))
    known_speed_edges = sum(
        1 for _, _, _, data in all_edges if data.get("speed_limit_known", False)
    )
    physical_speed_status = {}
    for start, end, _, data in all_edges:
        signature = _physical_connection_signature(start, end, data)
        physical_speed_status[signature] = (
            physical_speed_status.get(signature, False)
            or bool(data.get("speed_limit_known", False))
        )
    intersection_nodes = sum(
        1 for _, data in graph.nodes(data=True)
        if int(data.get("street_count", 0)) >= 3
    )
    latitudes = [float(data["y"]) for _, data in graph.nodes(data=True)]
    longitudes = [float(data["x"]) for _, data in graph.nodes(data=True)]
    return {
        "node_count": graph.number_of_nodes(),
        "intersection_count": intersection_nodes,
        "directed_edge_count": graph.number_of_edges(),
        "physical_road_connection_count": count_physical_road_connections(graph),
        "known_speed_limit_edges": known_speed_edges,
        "estimated_speed_edges": len(all_edges) - known_speed_edges,
        "known_speed_limit_connections": sum(physical_speed_status.values()),
        "estimated_speed_connections": len(physical_speed_status) - sum(physical_speed_status.values()),
        "latitude_bounds": (min(latitudes), max(latitudes)),
        "longitude_bounds": (min(longitudes), max(longitudes)),
        "location": graph.graph.get("coverage_location", LOCATION),
        "radius_m": graph.graph.get("requested_radius_m", RADIUS_METERS),
    }
