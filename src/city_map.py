import matplotlib.pyplot as plt
import networkx as nx


# These locations use the intersection numbers shown on the city map.
HOSPITALS = [5, 20]
EMERGENCY_LOCATION = 13
AMBULANCE_START = 1


def create_city_map():
    """Create a grid city with roads and their normal travel costs."""
    road_graph = nx.Graph()
    road_graph.graph["traffic_source"] = "simulated"
    positions = {}

    # Add 20 intersections in five columns and four rows.
    for row in range(4):
        for column in range(5):
            intersection = row * 5 + column + 1
            positions[intersection] = (column, 3 - row)
            road_graph.add_node(intersection, kind="intersection")

    # Connect neighboring intersections and save each road's original cost.
    for row in range(4):
        for column in range(5):
            intersection = row * 5 + column + 1

            if column < 4:
                right_neighbor = intersection + 1
                distance = 1.0 + ((intersection + right_neighbor) % 4) * 0.5
                travel_time = 3 + ((intersection + right_neighbor) % 5)
                road_graph.add_edge(
                    intersection,
                    right_neighbor,
                    distance_km=distance,
                    normal_travel_time=travel_time,
                    travel_time=travel_time,
                    condition="normal",
                    traffic_multiplier=1.0,
                )

            if row < 3:
                lower_neighbor = intersection + 5
                distance = 1.0 + ((intersection + lower_neighbor) % 4) * 0.5
                travel_time = 4 + ((intersection + lower_neighbor) % 5)
                road_graph.add_edge(
                    intersection,
                    lower_neighbor,
                    distance_km=distance,
                    normal_travel_time=travel_time,
                    travel_time=travel_time,
                    condition="normal",
                    traffic_multiplier=1.0,
                )

    # Mark the special locations so other code can identify them.
    for hospital in HOSPITALS:
        road_graph.nodes[hospital]["kind"] = "hospital"
    road_graph.nodes[EMERGENCY_LOCATION]["kind"] = "emergency"

    return (
        road_graph,
        positions,
        AMBULANCE_START,
        EMERGENCY_LOCATION,
        HOSPITALS,
    )


def display_city_map(road_graph=None, route=None):
    """Draw roads in condition colors and show the selected route if given."""
    if road_graph is None:
        road_graph, positions, _, emergency_location, hospitals = create_city_map()
    else:
        _, positions, _, emergency_location, hospitals = create_city_map()

    plt.figure(figsize=(12, 7))

    # Draw a dark outline underneath the selected route.
    if route and len(route) > 1:
        route_edges = list(zip(route, route[1:]))
        nx.draw_networkx_edges(
            road_graph,
            positions,
            edgelist=route_edges,
            edge_color="black",
            width=7,
        )

    # Color roads according to their current condition.
    road_colors = {
        "normal": "green",
        "congested": "orange",
        "blocked": "red",
    }
    for condition, color in road_colors.items():
        matching_edges = [
            (start, end)
            for start, end, details in road_graph.edges(data=True)
            if details.get("condition", "normal") == condition
        ]
        if matching_edges:
            nx.draw_networkx_edges(
                road_graph,
                positions,
                edgelist=matching_edges,
                edge_color=color,
                width=4,
            )

    # Keep a compact legend for all road conditions and the route outline.
    for condition, color in road_colors.items():
        plt.plot([], [], color=color, linewidth=4, label=f"{condition.title()} road")
    if route and len(route) > 1:
        plt.plot([], [], color="black", linewidth=7, label="Selected route outline")

    road_labels = {}
    for start, end, details in road_graph.edges(data=True):
        condition = details.get("condition", "normal")
        if condition == "blocked":
            road_labels[(start, end)] = "BLOCKED"
        else:
            road_labels[(start, end)] = (
                f"{details['distance_km']:.1f} km\n"
                f"{details['travel_time']} min"
            )
    nx.draw_networkx_edge_labels(
        road_graph,
        positions,
        edge_labels=road_labels,
        font_size=7,
        rotate=False,
        label_pos=0.5,
    )

    # Use different shapes and colors for each kind of intersection.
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
        node_shape="o",
        node_size=600,
        label="Intersection",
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
    nx.draw_networkx_labels(road_graph, positions, font_size=9)

    plt.title("City Road Conditions and Emergency Vehicle Route")
    plt.legend(loc="upper left")
    plt.axis("off")
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    display_city_map()
