import heapq
import math

from graph_utils import best_open_edge, iter_edges, outgoing_neighbors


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
    """Find the minimum-travel-time route with A* search."""
    if start not in road_graph:
        return [], [], 0, None

    hospitals = [hospital for hospital in hospitals if hospital in road_graph]
    if not hospitals:
        return [], [], 0, None

    if heuristic_context is None:
        heuristic_context = build_heuristic(road_graph, positions, hospitals)
    heuristic_valid, heuristic = heuristic_context
    if not heuristic_valid:
        # A zero estimate preserves optimality without guiding the search.
        heuristic = lambda intersection: 0.0

    # Each heap item is (estimated total cost f, known cost g, intersection).
    priority_queue = [(heuristic(start), 0, start)]
    best_cost = {start: 0}
    parent = {start: None}
    visited_order = []
    expanded_count = 0
    destination = None

    while priority_queue:
        estimated_total, current_cost, current = heapq.heappop(priority_queue)

        # Skip an outdated heap item if a cheaper route was found later.
        if current_cost > best_cost[current]:
            continue

        visited_order.append(current)

        # A* reaches the best hospital when it is removed from the priority queue.
        if current in hospitals:
            destination = current
            break

        # This node is expanded when we examine its neighboring roads.
        expanded_count += 1
        for neighbor in outgoing_neighbors(road_graph, current):
            edge = best_open_edge(road_graph, current, neighbor)
            if edge is None:
                continue
            road_time = float(edge["travel_time"])
            new_cost = current_cost + road_time

            if neighbor not in best_cost or new_cost < best_cost[neighbor]:
                best_cost[neighbor] = new_cost
                parent[neighbor] = current
                estimated_cost = new_cost + heuristic(neighbor)
                heapq.heappush(
                    priority_queue,
                    (estimated_cost, new_cost, neighbor),
                )

    if destination is None:
        return [], visited_order, expanded_count, None

    # Rebuild the route by following the saved parent intersections.
    route = []
    current = destination
    while current is not None:
        route.append(current)
        current = parent[current]

    route.reverse()
    return route, visited_order, expanded_count, best_cost[destination]
