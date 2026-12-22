import heapq
import itertools
import math

try:  # Support both `python -m src.emergency_dispatch` and legacy direct imports.
    from .graph_utils import iter_edges
except ImportError:
    from graph_utils import iter_edges


def geographic_distance_m(positions, first, second):
    """Return great-circle distance in metres for WGS84 node positions."""
    longitude_1, latitude_1 = positions[first]
    longitude_2, latitude_2 = positions[second]
    earth_radius_m = 6_371_000
    latitude_1 = math.radians(latitude_1)
    latitude_2 = math.radians(latitude_2)
    latitude_change = latitude_2 - latitude_1
    longitude_change = math.radians(longitude_2 - longitude_1)
    value = (
        math.sin(latitude_change / 2) ** 2
        + math.cos(latitude_1) * math.cos(latitude_2)
        * math.sin(longitude_change / 2) ** 2
    )
    return 2 * earth_radius_m * math.asin(min(1.0, math.sqrt(value)))


def build_heuristic(road_graph, positions, hospitals):
    """Return (valid, heuristic), scanning edges once for a safe scale.

    The scale is the smallest observed time per road-distance unit. A straight
    line is never longer than a road path, so this is an admissible lower bound.
    """
    hospitals = [node for node in hospitals if node in road_graph]
    if not hospitals or any(node not in positions for node in road_graph):
        return False, lambda _node: 0.0

    minimum_time_per_unit = float("inf")
    if road_graph.graph.get("coordinate_system") != "WGS84":
        return False, lambda _node: 0.0
    for start, end, _, data in iter_edges(road_graph):
        if data.get("condition", "normal") == "blocked" or data.get("blocked", False):
            continue
        try:
            road_distance = float(data.get("distance_m", data.get("length", 0)))
            travel_time = float(data["travel_time"])
        except (KeyError, TypeError, ValueError):
            return False, lambda _node: 0.0
        if (not math.isfinite(road_distance) or road_distance <= 0
                or not math.isfinite(travel_time) or travel_time < 0):
            return False, lambda _node: 0.0
        minimum_time_per_unit = min(minimum_time_per_unit, travel_time / road_distance)

    if minimum_time_per_unit == float("inf"):
        return False, lambda _node: 0.0

    def estimate_time(node):
        return min(
            geographic_distance_m(positions, node, hospital)
            for hospital in hospitals
        ) * minimum_time_per_unit

    return True, estimate_time


def heuristic_is_admissible(road_graph, positions):
    """Check whether the graph supports a non-zero, safe distance scale."""
    return build_heuristic(road_graph, positions, list(road_graph.nodes)[:1])[0]


def a_star_search(road_graph, positions, start, hospitals, heuristic_context=None):
    """Legacy A* interface backed by the single edge-key-aware A* search.

    This compatibility wrapper preserves the older four-value return shape.
    Multiple destinations are checked with the same A* implementation and
    the minimum-cost reachable destination is returned.
    """
    del heuristic_context  # The core search builds a lower bound for its weight.
    if start not in road_graph:
        return [], [], 0, None
    goals = [goal for goal in hospitals if goal in road_graph]
    if not goals:
        return [], [], 0, None

    # Older graphs use `travel_time`; Candidate A uses the separate historical
    # context time through the richer a_star_route entry point.
    weight = "travel_time"
    best_result = None
    all_expanded = []
    for goal in goals:
        result = a_star_route(road_graph, start, goal, weight=weight)
        all_expanded.extend(result.get("expanded_order", []))
        if result["found"] and (
            best_result is None
            or result["travel_time_min"] < best_result["travel_time_min"]
        ):
            best_result = result
    if best_result is None:
        return [], all_expanded, len(all_expanded), None
    return (
        best_result["path_nodes"],
        all_expanded,
        len(all_expanded),
        best_result["travel_time_min"],
    )


def _usable_edge_cost(data, weight):
    """Return a positive edge cost, or None for a blocked/invalid edge."""
    if data.get("condition", "normal") == "blocked" or data.get("blocked", False):
        return None
    try:
        cost = float(data[weight])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(cost) or cost <= 0:
        return None
    return cost


def _best_parallel_edge(road_graph, start, end, weight):
    """Choose the least-cost usable directed edge for one neighbor pair."""
    options = road_graph.get_edge_data(start, end)
    if options is None:
        return None

    if road_graph.is_multigraph():
        edge_items = options.items()
    else:
        edge_items = [(None, options)]

    best = None
    for key, data in edge_items:
        cost = _usable_edge_cost(data, weight)
        if cost is None:
            continue
        candidate = (cost, str(key), key, data)
        if best is None or candidate[:2] < best[:2]:
            best = candidate
    return best


def _safe_geographic_heuristic(road_graph, weight):
    """Build an admissible minute lower bound from the fastest usable edge.

    For each edge, effective speed is its stored length divided by its route
    cost. Straight-line distance cannot exceed route distance. Therefore,
    dividing straight-line distance by the graph-wide maximum effective speed
    cannot overestimate the remaining route time. If coordinates or usable
    costs are missing, a zero heuristic is returned and A* still stays optimal.
    """
    coordinate_system = str(
        road_graph.graph.get("coordinate_system", "")
    ).upper()
    crs = str(road_graph.graph.get("crs", "")).lower()
    if coordinate_system != "WGS84" and "4326" not in crs:
        return (lambda _node, _goal: 0.0), "zero heuristic (unknown coordinate system)"

    maximum_effective_speed_kmh = 0.0
    for start, end, _, data in iter_edges(road_graph):
        cost = _usable_edge_cost(data, weight)
        if cost is None:
            continue
        try:
            length_m = float(data.get("road_length_m", data.get("length", 0)))
        except (TypeError, ValueError):
            return (lambda _node, _goal: 0.0), "zero heuristic (invalid edge length)"
        if not math.isfinite(length_m) or length_m <= 0:
            return (lambda _node, _goal: 0.0), "zero heuristic (invalid edge length)"
        maximum_effective_speed_kmh = max(
            maximum_effective_speed_kmh,
            length_m / 1000.0 / (cost / 60.0),
        )

    if maximum_effective_speed_kmh <= 0:
        return (lambda _node, _goal: 0.0), "zero heuristic (no usable edges)"
    if any(
        "x" not in data or "y" not in data
        for _, data in road_graph.nodes(data=True)
    ):
        return (lambda _node, _goal: 0.0), "zero heuristic (missing coordinates)"

    def estimate_minutes(node, goal):
        distance_m = geographic_distance_m(
            {
                node: (float(road_graph.nodes[node]["x"]), float(road_graph.nodes[node]["y"])),
                goal: (float(road_graph.nodes[goal]["x"]), float(road_graph.nodes[goal]["y"])),
            },
            node,
            goal,
        )
        return distance_m / 1000.0 / maximum_effective_speed_kmh * 60.0

    return estimate_minutes, "great-circle lower-bound heuristic"


def a_star_route(road_graph, start, goal, weight="historical_context_time_min"):
    """Find the minimum-time route on a directed graph, retaining chosen edges.

    The function respects edge direction, excludes blocked or invalid edges,
    and picks the cheapest parallel edge for each outgoing neighbor.
    """
    result = {
        "found": False,
        "path_nodes": [],
        "path_edges": [],
        "distance_m": None,
        "distance_km": None,
        "travel_time_min": None,
        "expanded_nodes": 0,
        "heuristic": "not run",
        "cost_attribute": weight,
    }
    if start not in road_graph or goal not in road_graph:
        result["message"] = "Start or destination node is not in the road graph."
        return result
    if start == goal:
        result.update({
            "found": True,
            "path_nodes": [start],
            "path_edges": [],
            "distance_m": 0.0,
            "distance_km": 0.0,
            "travel_time_min": 0.0,
            "heuristic": "not needed (start equals destination)",
            "message": "Route found.",
        })
        return result

    heuristic, heuristic_name = _safe_geographic_heuristic(road_graph, weight)
    sequence = itertools.count()
    queue = [(heuristic(start, goal), 0.0, next(sequence), start)]
    best_cost = {start: 0.0}
    parent = {}
    expanded_nodes = 0
    expanded_order = []

    while queue:
        _, current_cost, _, current = heapq.heappop(queue)
        if current_cost > best_cost.get(current, float("inf")):
            continue
        if current == goal:
            break

        expanded_nodes += 1
        expanded_order.append(current)
        neighbors = (
            road_graph.successors(current)
            if road_graph.is_directed()
            else road_graph.neighbors(current)
        )
        for neighbor in neighbors:
            edge = _best_parallel_edge(road_graph, current, neighbor, weight)
            if edge is None:
                continue
            edge_cost, _, edge_key, edge_data = edge
            new_cost = current_cost + edge_cost
            if new_cost < best_cost.get(neighbor, float("inf")):
                best_cost[neighbor] = new_cost
                parent[neighbor] = (current, edge_key)
                priority = new_cost + heuristic(neighbor, goal)
                heapq.heappush(
                    queue,
                    (priority, new_cost, next(sequence), neighbor),
                )

    if goal not in best_cost:
        result.update({
            "expanded_nodes": expanded_nodes,
            "expanded_order": expanded_order,
            "heuristic": heuristic_name,
            "message": "No directed route is available.",
        })
        return result

    path_nodes = [goal]
    path_edges = []
    current = goal
    while current != start:
        previous, edge_key = parent[current]
        edge_data = road_graph[previous][current]
        if road_graph.is_multigraph():
            edge_data = edge_data[edge_key]
        path_edges.append({
            "start_node": previous,
            "end_node": current,
            "edge_key": edge_key,
            "distance_m": float(edge_data.get("road_length_m", edge_data.get("length", 0.0))),
            "travel_time_min": float(edge_data[weight]),
            "congestion_multiplier": float(
                edge_data.get("historical_congestion_multiplier", 1.0)
            ),
            "road_name": edge_data.get("road_name", edge_data.get("name", "unnamed")),
            "osmid": edge_data.get("osmid"),
        })
        path_nodes.append(previous)
        current = previous
    path_nodes.reverse()
    path_edges.reverse()
    distance_m = sum(edge["distance_m"] for edge in path_edges)

    result.update({
        "found": True,
        "path_nodes": path_nodes,
        "path_edges": path_edges,
        "distance_m": distance_m,
        "distance_km": distance_m / 1000.0,
        "travel_time_min": best_cost[goal],
        "expanded_nodes": expanded_nodes,
        "expanded_order": expanded_order,
        "heuristic": heuristic_name,
        "message": "Route found with A*.",
    })
    return result
