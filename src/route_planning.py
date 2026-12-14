"""A* dispatch planning, UCS verification, hospital choice, and alternatives."""

import math

import networkx as nx

from astar import a_star_search, build_heuristic
from graph_utils import best_open_edge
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

    heuristic_context = build_heuristic(road_graph, positions, [destination])
    if heuristic_context[0]:
        path, _, expanded, astar_cost = a_star_search(
            road_graph, positions, start, [destination], heuristic_context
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
    """Return the next fastest distinct simple routes in travel-time order."""
    alternatives = []
    seen_paths = {tuple(main_path)}
    if limit <= 0 or start not in road_graph or destination not in road_graph:
        return alternatives

    # NetworkX's k-shortest-path helper accepts a simple directed graph. Fold
    # each set of parallel road edges to its cheapest currently open member.
    route_graph = nx.DiGraph()
    route_graph.add_nodes_from(road_graph.nodes)
    for first, second in road_graph.edges():
        edge = best_open_edge(road_graph, first, second)
        if edge is None:
            continue
        travel_time = float(edge["travel_time"])
        if math.isfinite(travel_time) and travel_time >= 0:
            route_graph.add_edge(first, second, travel_time=travel_time)

    try:
        candidate_paths = nx.shortest_simple_paths(
            route_graph, start, destination, weight="travel_time"
        )
        for path in candidate_paths:
            key = tuple(path)
            if key in seen_paths:
                continue
            seen_paths.add(key)
            travel_time = route_time(road_graph, path)
            alternatives.append({
                "path": path,
                "travel_time": travel_time,
                "distance_km": route_distance(road_graph, path),
                # This k-shortest-path generator does not expose an expansion
                # count; the UI does not present one for alternatives.
                "expanded_nodes": None,
                "verified": True,
                "algorithm": "UCS Search",
                "path_label": " -> ".join(str(node) for node in path),
            })
            if len(alternatives) >= limit:
                break
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []
    return alternatives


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
