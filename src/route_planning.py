"""Small A* helpers for emergency and hospital routes."""

from astar import a_star_search, build_heuristic
from graph_utils import best_open_edge


def route_distance(road_graph, route):
    """Return route distance in kilometres."""
    total = 0.0
    for start, end in zip(route, route[1:]):
        edge = best_open_edge(road_graph, start, end)
        if edge is None:
            return float("inf")
        total += float(edge["distance_km"])
    return total


def route_time(road_graph, route):
    """Return estimated route time in minutes, or None for no route."""
    if not route:
        return None
    total = 0.0
    for start, end in zip(route, route[1:]):
        edge = best_open_edge(road_graph, start, end)
        if edge is None:
            return float("inf")
        total += float(edge["travel_time"])
    return total


def plan_leg(road_graph, positions, start, destination):
    """Use A* to find a minimum estimated travel-time route."""
    if start not in road_graph or destination not in road_graph:
        return {
            "path": [], "travel_time": None, "distance_km": 0.0,
            "expanded_nodes": 0, "algorithm": "A*",
            "message": "Location is not on the road map.",
        }

    heuristic_context = build_heuristic(road_graph, positions, [destination])
    path, _, expanded, travel_time = a_star_search(
        road_graph, positions, start, [destination], heuristic_context
    )
    if not path:
        return {
            "path": [], "travel_time": None, "distance_km": 0.0,
            "expanded_nodes": expanded, "algorithm": "A*",
            "message": "No open route is available.",
        }

    return {
        "path": path,
        "travel_time": float(travel_time),
        "distance_km": route_distance(road_graph, path),
        "expanded_nodes": expanded,
        "algorithm": "A*",
        "message": "Route found with A*.",
    }


def reachable_hospital_routes(road_graph, positions, origin, hospitals):
    """Return reachable hospital routes ordered by estimated travel time.

    Each hospital can be a node ID or a place record with an ``access_node``.
    """
    options = []
    for hospital in hospitals:
        hospital_node = hospital.get("access_node") if isinstance(hospital, dict) else hospital
        option = plan_leg(road_graph, positions, origin, hospital_node)
        if option["path"]:
            option["hospital"] = hospital
            options.append(option)
    return sorted(options, key=lambda option: (option["travel_time"], option["distance_km"]))


def plan_emergency_route(road_graph, positions, start, emergency, hospitals):
    """Plan ambulance-to-incident and incident-to-fastest-hospital legs."""
    response_leg = plan_leg(road_graph, positions, start, emergency)
    if not response_leg["path"]:
        return {"success": False, "message": response_leg["message"],
                "response_leg": response_leg, "hospital_options": [],
                "recommended_hospital": None, "hospital_leg": None}

    options = reachable_hospital_routes(road_graph, positions, emergency, hospitals)
    hospital_leg = options[0] if options else None
    return {
        "success": True,
        "message": "A* routes calculated using estimated road travel times.",
        "response_leg": response_leg,
        "hospital_options": options,
        "recommended_hospital": hospital_leg["hospital"] if hospital_leg else None,
        "hospital_leg": hospital_leg,
    }
