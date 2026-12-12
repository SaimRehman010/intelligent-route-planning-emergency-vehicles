import matplotlib.pyplot as plt
import networkx as nx


def draw_city(road_graph, positions, route, ambulance_start, accident_location, hospitals):
    """Display the roads, locations, and selected ambulance route."""
    plt.figure(figsize=(9, 6))

    # Use each road's existing condition attribute for its display color.
    road_colors = {
        "normal": "green",
        "congested": "orange",
        "blocked": "red",
    }

    # Draw a dark route outline first so condition colors remain visible on it.
    if route and len(route) > 1:
        route_edges = list(zip(route, route[1:]))
        nx.draw_networkx_edges(
            road_graph,
            positions,
            edgelist=route_edges,
            edge_color="black",
            width=6,
        )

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
                width=2,
            )
        # Keep every condition visible in the legend, even before it is used.
        plt.plot([], [], color=color, linewidth=2, label=f"{condition.title()} road")
    nx.draw_networkx_edge_labels(
        road_graph,
        positions,
        edge_labels=nx.get_edge_attributes(road_graph, "travel_time"),
        font_size=8,
    )

    nx.draw_networkx_nodes(
        road_graph, positions, node_color="skyblue", node_size=550
    )
    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=hospitals,
        node_color="green",
        node_size=650,
        label="Hospital",
    )
    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=[accident_location],
        node_color="red",
        node_size=650,
        label="Accident",
    )
    nx.draw_networkx_nodes(
        road_graph,
        positions,
        nodelist=[ambulance_start],
        node_color="orange",
        node_size=650,
        label="Ambulance start",
    )
    nx.draw_networkx_labels(road_graph, positions, font_size=9)

    if route:
        route_edges = list(zip(route, route[1:]))
        plt.plot([], [], color="black", linewidth=6, label="Selected route outline")

    plt.title("Emergency Vehicle Route Planning - A* Route")
    plt.legend(loc="center left", bbox_to_anchor=(1.02, 0.5))
    plt.axis("off")
    plt.subplots_adjust(left=0.03, right=0.78, top=0.92, bottom=0.05)
    plt.show()
