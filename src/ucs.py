import heapq

import matplotlib.pyplot as plt
import networkx as nx

from bfs import breadth_first_search
from city_map import create_city_map
from graph_utils import best_open_edge, outgoing_neighbors


def uniform_cost_search(road_graph, start, hospitals):
    """Find the minimum travel-time route with a heap priority queue."""
    if start not in road_graph:
        return [], [], 0, None

    hospitals = [hospital for hospital in hospitals if hospital in road_graph]
    if not hospitals:
        return [], [], 0, None

    priority_queue = [(0, start)]
    best_cost = {start: 0}
    parent = {start: None}
    visited_order = []
    expanded_count = 0
    destination = None

    while priority_queue:
        current_cost, current = heapq.heappop(priority_queue)

        # Ignore an older, more expensive entry for this intersection.
        if current_cost > best_cost[current]:
            continue

        visited_order.append(current)

        # The cheapest hospital is found when it is removed from the heap.
        if current in hospitals:
            destination = current
            break

        # This intersection is expanded when its neighboring roads are checked.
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
                heapq.heappush(priority_queue, (new_cost, neighbor))

    if destination is None:
        return [], visited_order, expanded_count, None

    # Rebuild the route by following parent intersections backward.
    route = []
    current = destination
    while current is not None:
        route.append(current)
        current = parent[current]

    route.reverse()
    return route, visited_order, expanded_count, best_cost[destination]


def calculate_route_time(road_graph, route):
    """Add the travel-time weights along a route."""
    total_time = 0
    for index in range(len(route) - 1):
        start = route[index]
        end = route[index + 1]
        edge = best_open_edge(road_graph, start, end)
        if edge is None:
            return float("inf")
        total_time += float(edge["travel_time"])
    return total_time


def display_ucs_route(
    road_graph, positions, route, visited_order, emergency_location, hospitals
):
    """Draw the UCS visited nodes and the selected route."""
    plt.figure(figsize=(12, 7))

    nx.draw_networkx_edges(
        road_graph, positions, edge_color="lightgray", width=2
    )
    road_labels = nx.get_edge_attributes(road_graph, "travel_time")
    nx.draw_networkx_edge_labels(
        road_graph,
        positions,
        edge_labels={edge: f"{time} min" for edge, time in road_labels.items()},
        font_size=8,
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
            label="Visited by UCS",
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
            label="Selected UCS route",
        )

    nx.draw_networkx_labels(road_graph, positions, font_size=9)
    plt.title("UCS / Dijkstra Route to the Lowest-Cost Hospital")
    plt.legend(loc="upper left")
    plt.axis("off")
    plt.tight_layout()
    plt.show()


def main():
    road_graph, positions, _, emergency_location, hospitals = create_city_map()

    bfs_route, _, _ = breadth_first_search(
        road_graph, emergency_location, hospitals
    )
    ucs_route, visited_order, expanded_count, ucs_time = uniform_cost_search(
        road_graph, emergency_location, hospitals
    )

    print("BFS and Uniform Cost Search comparison")
    if bfs_route:
        bfs_time = calculate_route_time(road_graph, bfs_route)
        print(f"BFS route: {bfs_route}")
        print(f"BFS travel time: {bfs_time} minutes")
    else:
        bfs_time = None
        print("BFS did not find a hospital route.")

    print(f"\nUCS nodes visited in order: {visited_order}")
    print(f"UCS expanded nodes: {expanded_count}")
    if ucs_route:
        print(f"UCS selected hospital: intersection {ucs_route[-1]}")
        print(f"UCS route: {ucs_route}")
        print(f"UCS total travel time: {ucs_time} minutes")
        if bfs_time is not None:
            difference = bfs_time - ucs_time
            print(f"BFS minus UCS travel time: {difference} minutes")
    else:
        print("UCS did not find a hospital route.")

    display_ucs_route(
        road_graph,
        positions,
        ucs_route,
        visited_order,
        emergency_location,
        hospitals,
    )


if __name__ == "__main__":
    main()
