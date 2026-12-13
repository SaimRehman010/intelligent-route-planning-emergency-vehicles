"""A* dispatch planning, UCS verification, hospital choice, and alternatives."""

from astar import a_star_search, heuristic_is_admissible
from graph_utils import best_open_edge, set_edge_pair_condition
from ucs import uniform_cost_search


def route_distance(road_graph, route):
    """Return the total distance in kilometres for a route."""
    if not route:
        return 0.0

    distance = 0.0
    for index in range(len(route) - 1):
        first = route[index]
        second = route[index + 1]
        edge = best_open_edge(road_graph, first, second)
        if edge is None:
            return float("inf")
        distance += float(edge["distance_km"])
    return distance


def route_time(road_graph, route):
    """Return the current estimated travel time for a route."""
    if not route:
        return None

    total_time = 0
    for index in range(len(route) - 1):
        first = route[index]
        second = route[index + 1]
        edge = best_open_edge(road_graph, first, second)
        if edge is None:
            return float("inf")
        total_time += float(edge["travel_time"])
    return total_time


def plan_leg(road_graph, positions, start, destination):
    """Plan one leg with A*, then verify its cost with UCS."""
    if start not in road_graph or destination not in road_graph:
        return {
            "path": [], "travel_time": None, "distance_km": 0.0,
            "expanded_nodes": 0, "verified": False,
            "algorithm": "A* Search", "message": "Location is not on the city map.",
        }

    if heuristic_is_admissible(road_graph, positions):
        path, _, expanded, astar_cost = a_star_search(
            road_graph, positions, start, [destination]
        )
        algorithm = "A* Search"
    else:
        path, _, expanded, astar_cost = uniform_cost_search(
            road_graph, start, [destination]
        )
        algorithm = "UCS fallback (A* heuristic unavailable)"

    ucs_path, _, _, ucs_cost = uniform_cost_search(
        road_graph, start, [destination]
    )

    if not path:
        return {
            "path": [], "travel_time": None, "distance_km": 0.0,
            "expanded_nodes": expanded, "verified": not ucs_path,
            "algorithm": algorithm, "message": "No open route is available.",
        }

    verified = bool(ucs_path) and astar_cost == ucs_cost
    if not verified and ucs_path:
        # Keep the dispatcher safe and optimal if a future heuristic change fails.
        path = ucs_path
        algorithm = "UCS fallback (verification mismatch)"

    return {
        "path": path,
        "travel_time": route_time(road_graph, path),
        "distance_km": route_distance(road_graph, path),
        "expanded_nodes": expanded,
        "verified": verified,
        "algorithm": algorithm,
        "message": "A* and UCS travel times match." if verified else "UCS supplied the fallback route.",
    }


def fastest_reachable_hospital(road_graph, positions, origin, hospitals):
    """Return reachable hospital routes sorted by estimated travel time."""
    options = []
    for hospital in hospitals:
        option = plan_leg(road_graph, positions, origin, hospital)
        if option["path"]:
            option["hospital"] = hospital
            options.append(option)

    options.sort(key=lambda option: (option["travel_time"], option["distance_km"]))
    return options


def alternative_routes(road_graph, positions, start, destination, main_path, limit=2):
    """Find simple alternative routes by temporarily closing each main-route road."""
    alternatives = []
    seen_paths = {tuple(main_path)}

    for first, second in zip(main_path, main_path[1:]):
        changed_graph = road_graph.copy()
        set_edge_pair_condition(changed_graph, first, second, "blocked")
        candidate = plan_leg(changed_graph, positions, start, destination)
        key = tuple(candidate["path"])

        if candidate["path"] and key not in seen_paths:
            candidate["path_label"] = " -> ".join(str(node) for node in candidate["path"])
            seen_paths.add(key)
            alternatives.append(candidate)

    alternatives.sort(key=lambda item: (item["travel_time"], item["distance_km"]))
    return alternatives[:limit]


def plan_emergency_route(road_graph, positions, start, emergency, hospitals):
    """Plan the emergency response and recommend the fastest reachable hospital."""
    response_leg = plan_leg(road_graph, positions, start, emergency)
    if not response_leg["path"]:
        return {
            "success": False,
            "message": response_leg["message"],
            "response_leg": response_leg,
            "hospital_options": [],
            "recommended_hospital": None,
            "hospital_leg": None,
            "alternatives": [],
            "mission_time": None,
            "mission_distance_km": None,
        }

    hospital_options = fastest_reachable_hospital(
        road_graph, positions, emergency, hospitals
    )
    recommended = hospital_options[0] if hospital_options else None
    alternatives = alternative_routes(
        road_graph, positions, start, emergency, response_leg["path"]
    )

    mission_time = None
    mission_distance = None
    if recommended:
        mission_time = response_leg["travel_time"] + recommended["travel_time"]
        mission_distance = response_leg["distance_km"] + recommended["distance_km"]

    message = "Route verified with UCS. Traffic values are simulated."
    if recommended is None:
        message = "Route to the emergency is available, but no hospital is reachable."

    return {
        "success": True,
        "message": message,
        "response_leg": response_leg,
        "hospital_options": hospital_options,
        "recommended_hospital": recommended["hospital"] if recommended else None,
        "hospital_leg": recommended,
        "alternatives": alternatives,
        "mission_time": mission_time,
        "mission_distance_km": mission_distance,
    }
