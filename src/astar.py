import heapq
import math

import matplotlib.pyplot as plt
import networkx as nx

from city_map import create_city_map
from graph_utils import best_open_edge, iter_edges, outgoing_neighbors


def euclidean_distance(positions, first, second):
    """Measure the straight-line distance between two map positions."""
    x1, y1 = positions[first]
    x2, y2 = positions[second]
    return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)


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
    WGS84 distances use metres and the Haversine formula; synthetic maps use
    their own Euclidean coordinate units.
    """
    hospitals = [node for node in hospitals if node in road_graph]
    if not hospitals or any(node not in positions for node in road_graph):
        return False, lambda _node: 0.0

    minimum_time_per_unit = float("inf")
    is_geographic = road_graph.graph.get("coordinate_system") == "WGS84"
    for start, end, _, data in iter_edges(road_graph):
        if data.get("condition", "normal") == "blocked" or data.get("blocked", False):
            continue
        try:
            road_distance = (
                float(data.get("distance_m", data.get("length", 0)))
                if is_geographic
                else euclidean_distance(positions, start, end)
            )
            travel_time = float(data["travel_time"])
        except (KeyError, TypeError, ValueError):
            return False, lambda _node: 0.0
        if (not math.isfinite(road_distance) or road_distance <= 0
                or not math.isfinite(travel_time) or travel_time < 0):
            return False, lambda _node: 0.0
        minimum_time_per_unit = min(minimum_time_per_unit, travel_time / road_distance)

    if minimum_time_per_unit == float("inf"):
        return False, lambda _node: 0.0

    distance = geographic_distance_m if is_geographic else euclidean_distance

    def estimate_time(node):
        return min(distance(positions, node, hospital) for hospital in hospitals) * minimum_time_per_unit

    return True, estimate_time


def make_heuristic(road_graph, positions, hospitals):
    """Build an admissible estimate of time remaining to one of the goals."""
    return build_heuristic(road_graph, positions, hospitals)[1]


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
        # A zero estimate preserves optimality and makes A* behave like UCS.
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


def display_a_star_route(
    road_graph, positions, route, visited_order, emergency_location, hospitals
):
    """Draw the visited intersections and selected A* route."""
    plt.figure(figsize=(12, 7))

    nx.draw_networkx_edges(
        road_graph, positions, edge_color="lightgray", width=2
    )

    road_labels = {}
    for start, end, details in road_graph.edges(data=True):
        road_labels[(start, end)] = (
            f"{details['distance_km']:.1f} km, "
            f"{details['travel_time']} min"
        )
    nx.draw_networkx_edge_labels(
        road_graph,
        positions,
        edge_labels=road_labels,
        font_size=7,
    )

    normal_intersections = [
        node
        for node in road_graph.nodes
        if node not in hospitals and node != emergency_location
    ]
    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=normal_intersections,
        node_color="skyblue",
        node_size=600,
        label="Intersection",
    )
    if visited_order:
        nx.draw_networkx_nodes(
            road_graph,
            positions,
            nodelist=visited_order,
            node_color="gold",
            node_size=650,
            label="Visited by A*",
        )

    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=hospitals,
        node_color="green",
        node_shape="s",
        node_size=800,
        label="Hospital",
    )
    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=[emergency_location],
        node_color="red",
        node_shape="*",
        node_size=1100,
        label="Emergency location",
    )

    if route:
        route_edges = list(zip(route, route[1:]))
        nx.draw_networkx_edges(
            road_graph,
            positions,
            edgelist=route_edges,
            edge_color="blue",
            width=4,
            label="Selected A* route",
        )

    nx.draw_networkx_labels(road_graph, positions, font_size=9)
    plt.title("A* Route from Emergency Location to a Hospital")
    plt.legend(loc="upper left")
    plt.axis("off")
    plt.tight_layout()
    plt.show()


def main():
    road_graph, positions, _, emergency_location, hospitals = create_city_map()

    route, visited_order, expanded_count, total_time = a_star_search(
        road_graph, positions, emergency_location, hospitals
    )

    print("A* Search")
    print(f"Emergency location: intersection {emergency_location}")
    print(f"Hospitals: {hospitals}")
    print(f"Nodes visited in order: {visited_order}")
    print(f"Expanded nodes: {expanded_count}")

    if route:
        print(f"Selected hospital: intersection {route[-1]}")
        print(f"Route: {route}")
        print(f"Estimated total travel time: {total_time} minutes")
    else:
        print("No route to a hospital was found.")

    display_a_star_route(
        road_graph,
        positions,
        route,
        visited_order,
        emergency_location,
        hospitals,
    )


if __name__ == "__main__":
    main()
