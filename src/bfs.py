import matplotlib.pyplot as plt
import networkx as nx

from city_map import create_city_map
from graph_utils import open_edge_options, outgoing_neighbors


def breadth_first_search(road_graph, start, hospitals):
    """Return a route, visit order, and expanded-node count using BFS."""
    if start not in road_graph:
        return [], [], 0

    hospitals = [hospital for hospital in hospitals if hospital in road_graph]
    if not hospitals:
        return [], [], 0

    queue = [start]
    parent = {start: None}
    visited_order = []
    expanded_count = 0
    destination = None

    while queue:
        current = queue.pop(0)
        visited_order.append(current)

        # Stop when the first hospital reaches the front of the queue.
        if current in hospitals:
            destination = current
            break

        # This node is expanded because BFS checks its neighboring roads.
        expanded_count += 1
        for neighbor in outgoing_neighbors(road_graph, current):
            if not open_edge_options(road_graph, current, neighbor):
                continue
            if neighbor not in parent:
                parent[neighbor] = current
                queue.append(neighbor)

    if destination is None:
        return [], visited_order, expanded_count

    # Follow the parent links backward, then reverse to get the route.
    route = []
    current = destination
    while current is not None:
        route.append(current)
        current = parent[current]

    route.reverse()
    return route, visited_order, expanded_count


def calculate_route_distance(road_graph, route):
    """Add the distances for all roads on the selected route."""
    total_distance = 0
    for index in range(len(route) - 1):
        start = route[index]
        end = route[index + 1]
        edge = min(
            open_edge_options(road_graph, start, end),
            key=lambda data: float(data.get("distance_km", float("inf"))),
            default=None,
        )
        if edge is None:
            return float("inf")
        total_distance += float(edge["distance_km"])
    return total_distance


def display_bfs_route(
    road_graph, positions, route, visited_order, emergency_location, hospitals
):
    """Draw visited intersections and the selected BFS route."""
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
        road_graph, positions, edge_labels=road_labels, font_size=7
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
            label="Visited by BFS",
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
            label="Selected BFS route",
        )

    nx.draw_networkx_labels(road_graph, positions, font_size=9)
    plt.title("BFS Route from Emergency Location to a Hospital")
    plt.legend(loc="upper left")
    plt.axis("off")
    plt.tight_layout()
    plt.show()


def main():
    road_graph, positions, _, emergency_location, hospitals = create_city_map()

    route, visited_order, expanded_count = breadth_first_search(
        road_graph, emergency_location, hospitals
    )

    print("Breadth-First Search (BFS)")
    print(f"Emergency location: intersection {emergency_location}")
    print(f"Hospitals: {hospitals}")
    print(f"Nodes visited in order: {visited_order}")
    print(f"Expanded nodes: {expanded_count}")

    if route:
        distance = calculate_route_distance(road_graph, route)
        print(f"Selected hospital: intersection {route[-1]}")
        print(f"Route: {route}")
        print(f"Total route distance: {distance:.1f} km")
    else:
        print("No route to a hospital was found.")

    display_bfs_route(
        road_graph,
        positions,
        route,
        visited_order,
        emergency_location,
        hospitals,
    )


if __name__ == "__main__":
    main()
