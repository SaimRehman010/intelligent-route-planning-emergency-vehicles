"""Congestion-aware A* dispatch service for the Candidate A road graph.

Run the example from the project root with:
    python -m src.emergency_dispatch
"""

import argparse
import json
import math
from pathlib import Path

import osmnx as ox

try:  # Support both `python -m src.emergency_dispatch` and direct script imports.
    from .astar import a_star_route
    from .data.candidate_a_network import GRAPH_FILE, load_zone_polygons
    from .data.historical_congestion_lookup import (
        apply_historical_context,
        build_historical_lookup,
    )
    from .data.places import HOSPITAL_CACHE
    from .dataset_loader import load_lahore_traffic_data
except ImportError:  # `python src/web_dashboard.py` puts src/ on sys.path.
    from astar import a_star_route
    from data.candidate_a_network import GRAPH_FILE, load_zone_polygons
    from data.historical_congestion_lookup import (
        apply_historical_context,
        build_historical_lookup,
    )
    from data.places import HOSPITAL_CACHE
    from dataset_loader import load_lahore_traffic_data


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_SNAP_DISTANCE_M = 250.0
DEFAULT_AMBULANCE = {"latitude": 31.5118161, "longitude": 74.3461589}
DEFAULT_INCIDENT = {"latitude": 31.5073609, "longitude": 74.3305800}


def _read_location(location):
    """Accept a latitude/longitude dict or a (latitude, longitude) pair."""
    if isinstance(location, dict):
        latitude = location.get("latitude", location.get("lat"))
        longitude = location.get("longitude", location.get("lon"))
    else:
        try:
            latitude, longitude = location
        except (TypeError, ValueError):
            raise ValueError("Location must contain latitude and longitude.")

    latitude = float(latitude)
    longitude = float(longitude)
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise ValueError("Location coordinates must be finite numbers.")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Location coordinates are outside WGS84 bounds.")
    return latitude, longitude


def snap_to_road_node(graph, location, max_distance_m=MAX_SNAP_DISTANCE_M):
    """Snap a coordinate to its nearest OSM node and check the snap distance."""
    latitude, longitude = _read_location(location)
    if graph.number_of_nodes() == 0:
        raise ValueError("The road graph contains no nodes.")
    node = ox.distance.nearest_nodes(graph, X=longitude, Y=latitude)
    node_data = graph.nodes[node]
    distance_m = ox.distance.great_circle(
        latitude,
        longitude,
        float(node_data["y"]),
        float(node_data["x"]),
    )
    if distance_m > max_distance_m:
        raise ValueError(
            f"Nearest road node is {distance_m:.1f} m away; the maximum allowed "
            f"snap distance is {max_distance_m:.0f} m."
        )
    return {
        "node": node,
        "latitude": latitude,
        "longitude": longitude,
        "snap_distance_m": float(distance_m),
    }


def _hospital_name(hospital, number):
    return str(hospital.get("name") or f"Candidate hospital {number}")


def _hospital_identifier(hospital, number):
    return str(
        hospital.get("id")
        or hospital.get("osm_id")
        or hospital.get("name")
        or f"hospital-{number}"
    )


def plan_emergency_dispatch(
    road_graph,
    historical_lookup,
    zone_polygons,
    ambulance_location,
    incident_location,
    hospitals,
    time_slot,
    weather_condition,
    max_snap_distance_m=MAX_SNAP_DISTANCE_M,
):
    """Plan ambulance-to-incident, then recommend the fastest reachable hospital.

    Historical traffic is applied once to a graph copy. Both route legs use
    exactly the same time slot and weather scenario. The returned hospital leg
    is the route to the same hospital record that was selected as fastest.
    """
    if not hospitals:
        return {
            "success": False,
            "message": "No candidate hospitals were supplied.",
            "response_leg": None,
            "hospital_options": [],
            "recommended_hospital": None,
            "incident_to_hospital_leg": None,
        }
    if not road_graph.is_directed() or not road_graph.is_multigraph():
        return {
            "success": False,
            "message": "Candidate A routing requires the directed MultiDiGraph road network.",
            "response_leg": None,
            "hospital_options": [],
            "recommended_hospital": None,
            "incident_to_hospital_leg": None,
        }

    historical_graph, traffic_context = apply_historical_context(
        road_graph,
        historical_lookup,
        zone_polygons,
        time_slot,
        weather_condition,
    )

    try:
        ambulance = snap_to_road_node(
            historical_graph, ambulance_location, max_snap_distance_m
        )
        incident = snap_to_road_node(
            historical_graph, incident_location, max_snap_distance_m
        )
    except (TypeError, ValueError) as error:
        return {
            "success": False,
            "message": f"Could not map a dispatch location to a nearby road: {error}",
            "response_leg": None,
            "hospital_options": [],
            "recommended_hospital": None,
            "incident_to_hospital_leg": None,
        }

    response_leg = a_star_route(
        historical_graph,
        ambulance["node"],
        incident["node"],
        weight="historical_context_time_min",
    )
    response_leg["leg_type"] = "ambulance_to_incident"
    response_leg["start_location"] = ambulance
    response_leg["destination_location"] = incident
    if not response_leg["found"]:
        return {
            "success": False,
            "message": "No directed road route is available from the ambulance to the incident.",
            "response_leg": response_leg,
            "hospital_options": [],
            "recommended_hospital": None,
            "incident_to_hospital_leg": None,
            "traffic_context": traffic_context,
        }

    hospital_options = []
    hospital_status = []
    for number, hospital in enumerate(hospitals, start=1):
        name = _hospital_name(hospital, number)
        identifier = _hospital_identifier(hospital, number)
        try:
            snapped_hospital = snap_to_road_node(
                historical_graph, hospital, max_snap_distance_m
            )
        except (TypeError, ValueError) as error:
            hospital_status.append({
                "id": identifier,
                "name": name,
                "reachable": False,
                "reason": str(error),
            })
            continue

        route = a_star_route(
            historical_graph,
            incident["node"],
            snapped_hospital["node"],
            weight="historical_context_time_min",
        )
        route["leg_type"] = "incident_to_hospital"
        route["start_location"] = incident
        route["destination_location"] = snapped_hospital
        route["hospital_id"] = identifier
        route["hospital_name"] = name
        route["hospital"] = dict(hospital)
        hospital_status.append({
            "id": identifier,
            "name": name,
            "reachable": bool(route["found"]),
            "snap_distance_m": snapped_hospital["snap_distance_m"],
            "travel_time_min": route["travel_time_min"],
            "distance_km": route["distance_km"],
            "reason": None if route["found"] else route["message"],
        })
        if route["found"]:
            hospital_options.append(route)

    hospital_options.sort(
        key=lambda option: (
            option["travel_time_min"],
            option["distance_km"],
            option["hospital_id"],
        )
    )
    if not hospital_options:
        return {
            "success": False,
            "message": "The incident is reachable, but no candidate hospital has a reachable directed road route.",
            "response_leg": response_leg,
            "hospital_options": [],
            "hospital_status": hospital_status,
            "recommended_hospital": None,
            "incident_to_hospital_leg": None,
            "traffic_context": traffic_context,
        }

    incident_to_hospital_leg = hospital_options[0]
    recommended_hospital = incident_to_hospital_leg["hospital"]
    # Tie the exact selected record to the route destination; never substitute.
    if incident_to_hospital_leg["hospital_id"] != _hospital_identifier(
        recommended_hospital, 1
    ):
        raise AssertionError("Selected hospital does not match its route.")

    return {
        "success": True,
        "message": "A* planned the ambulance route and selected the fastest reachable hospital by estimated travel time.",
        "time_slot": traffic_context["time_slot"],
        "weather_condition": traffic_context["weather_condition"],
        "response_leg": response_leg,
        "hospital_options": hospital_options,
        "hospital_status": hospital_status,
        "recommended_hospital": recommended_hospital,
        "incident_to_hospital_leg": incident_to_hospital_leg,
        "total_distance_km": (
            response_leg["distance_km"] + incident_to_hospital_leg["distance_km"]
        ),
        "total_estimated_travel_time_min": (
            response_leg["travel_time_min"]
            + incident_to_hospital_leg["travel_time_min"]
        ),
        "traffic_context": traffic_context,
    }


def _load_candidate_hospitals():
    """Read the existing OSM-labeled hospital coordinate cache."""
    if not HOSPITAL_CACHE.is_file():
        raise FileNotFoundError(f"Candidate hospital cache is missing: {HOSPITAL_CACHE}")
    return json.loads(HOSPITAL_CACHE.read_text(encoding="utf-8"))


def _print_leg(title, leg):
    print(f"{title}:")
    if not leg or not leg["found"]:
        print("  No route found.")
        return
    print(f"  Road distance: {leg['distance_km']:.3f} km")
    print(f"  Estimated travel time: {leg['travel_time_min']:.2f} minutes")
    print(f"  Expanded nodes: {leg['expanded_nodes']}")
    print(f"  Route intersections: {len(leg['path_nodes'])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--time-slot", default="evening_peak")
    parser.add_argument("--weather", default="clear")
    args = parser.parse_args()

    if not GRAPH_FILE.is_file():
        raise FileNotFoundError(
            f"Candidate A graph is missing: {GRAPH_FILE}. Build Phase 2 first."
        )
    graph = ox.io.load_graphml(GRAPH_FILE)
    data = load_lahore_traffic_data()
    lookup = build_historical_lookup(data)
    zone_polygons, _, _ = load_zone_polygons()
    hospitals = _load_candidate_hospitals()
    result = plan_emergency_dispatch(
        graph,
        lookup,
        zone_polygons,
        DEFAULT_AMBULANCE,
        DEFAULT_INCIDENT,
        hospitals,
        args.time_slot,
        args.weather,
    )

    if not result["success"]:
        print("Dispatch failed:", result["message"])
        return 1

    print(f"A* dispatch scenario: {args.time_slot}, {args.weather} (historical lookup)")
    _print_leg("Ambulance to incident", result["response_leg"])
    print("Reachable hospital options (ordered by incident-to-hospital travel time):")
    for option in result["hospital_options"]:
        print(
            f"  {option['hospital_name']}: {option['travel_time_min']:.2f} min, "
            f"{option['distance_km']:.3f} km"
        )
    print("Recommended hospital:", result["recommended_hospital"].get("name"))
    _print_leg("Incident to selected hospital", result["incident_to_hospital_leg"])
    print(f"Two-leg total distance: {result['total_distance_km']:.3f} km")
    print(
        "Two-leg total estimated travel time: "
        f"{result['total_estimated_travel_time_min']:.2f} minutes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
