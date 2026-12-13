"""Load real OSM hospital features that are close to the cached drive graph."""

import json
from pathlib import Path

import osmnx as ox


PROJECT_ROOT = Path(__file__).resolve().parents[2]
HOSPITAL_CACHE = PROJECT_ROOT / "data" / "processed" / "gulberg_hospitals.json"
HOSPITAL_SEARCHES = [
    ("Amanat Eye Hospital", "Amanat Eye Hospital, Lahore, Pakistan"),
    ("United Christian Hospital", "United Christian Hospital, Lahore, Pakistan"),
]
MAX_ROAD_SNAP_METERS = 250


def _hospital_on_graph(graph, place):
    """Attach an OSM place point to its nearest road node when close enough."""
    latitude = float(place["latitude"])
    longitude = float(place["longitude"])
    node = ox.distance.nearest_nodes(graph, X=longitude, Y=latitude)
    node_data = graph.nodes[node]
    snap_distance = float(ox.distance.great_circle(
        latitude,
        longitude,
        float(node_data["y"]),
        float(node_data["x"]),
    ))
    if snap_distance > MAX_ROAD_SNAP_METERS:
        return None

    return {
        **place,
        "id": f"{place['osm_type']}:{place['osm_id']}",
        "osm_url": f"https://www.openstreetmap.org/{place['osm_type']}/{place['osm_id']}",
        "access_node": int(node),
        "access_latitude": float(node_data["y"]),
        "access_longitude": float(node_data["x"]),
        "snap_distance_m": round(snap_distance, 1),
        "availability": None,
        "capacity": None,
        "place_source": "OpenStreetMap via Nominatim",
    }


def load_hospitals(graph, cache_file=HOSPITAL_CACHE, force_refresh=False):
    """Load cached OSM hospitals or geocode the configured named OSM features.

    The cache contains only derived place metadata, not road-network data or
    traffic values. Hospital capacity and availability are deliberately unset.
    """
    cache_file = Path(cache_file)
    places = None
    if cache_file.exists() and not force_refresh:
        try:
            places = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            places = None

    if places is None:
        places = []
        for display_name, query in HOSPITAL_SEARCHES:
            try:
                result = ox.geocode_to_gdf(query, which_result=1).iloc[0]
                geometry = result.geometry
                point = geometry if geometry.geom_type == "Point" else geometry.representative_point()
                places.append({
                    "name": display_name,
                    "latitude": float(point.y),
                    "longitude": float(point.x),
                    "osm_type": str(result.get("osm_type", "unknown")),
                    "osm_id": str(result.get("osm_id", "unknown")),
                    "display_name": str(result.get("display_name", display_name)),
                })
            except Exception:
                # One missing search result should not stop the rest of the UI.
                continue

        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(places, indent=2), encoding="utf-8")

    hospitals = []
    for place in places:
        try:
            result = _hospital_on_graph(graph, place)
        except (KeyError, TypeError, ValueError):
            result = None
        if result:
            hospitals.append(result)
    return hospitals
