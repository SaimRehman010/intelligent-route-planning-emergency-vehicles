"""Draw the city, simulated road conditions, and the recommended dispatch route."""

import matplotlib.pyplot as plt
import networkx as nx


ROAD_COLORS = {
    "normal": "#31936a",
    "congested": "#e99a35",
    "blocked": "#d94a4a",
}


def draw_city(
    road_graph,
    positions,
    route,
    ambulance_start,
    accident_location,
    hospitals,
    ambulance_position=None,
    recommended_hospital=None,
    alternative_routes=None,
):
    """Display roads, locations, current ambulance position, and route."""
    figure, axis = plt.subplots(figsize=(12, 7))
    ambulance_position = ambulance_position or ambulance_start
    alternative_routes = alternative_routes or []

    # A thick dark edge under the route makes the recommended path easy to see.
    route_edges = list(zip(route, route[1:])) if route else []
    if route_edges:
        nx.draw_networkx_edges(
            road_graph, positions, edgelist=route_edges,
            edge_color="#1c2838", width=8, ax=axis, label="Recommended route",
        )

    # Road color always comes from the graph's existing condition attribute.
    for condition, color in ROAD_COLORS.items():
        matching_edges = [
            (first, second)
            for first, second, details in road_graph.edges(data=True)
            if details.get("condition", "normal") == condition
        ]
        if matching_edges:
            nx.draw_networkx_edges(
                road_graph, positions, edgelist=matching_edges,
                edge_color=color, width=4, ax=axis,
            )
        axis.plot([], [], color=color, linewidth=4, label=f"{condition.title()} road")

    for alternative in alternative_routes:
        alternate_edges = list(zip(alternative, alternative[1:]))
        if alternate_edges:
            nx.draw_networkx_edges(
                road_graph, positions, edgelist=alternate_edges,
                edge_color="#77859a", width=2.5, style="dashed", ax=axis,
            )
    if alternative_routes:
        axis.plot([], [], color="#77859a", linewidth=2.5,
                  linestyle="dashed", label="Alternative route")

    blocked_labels = {}
    for first, second, details in road_graph.edges(data=True):
        if details.get("condition", "normal") == "blocked":
            blocked_labels[(first, second)] = "CLOSED"
        else:
            blocked_labels[(first, second)] = f"{details['travel_time']:g} min"
    nx.draw_networkx_edge_labels(
        road_graph, positions, edge_labels=blocked_labels,
        font_size=7, rotate=False, ax=axis,
    )

    normal_nodes = [
        node for node in road_graph.nodes
        if node not in hospitals and node != accident_location
    ]
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=normal_nodes,
        node_color="#dce8f4", edgecolors="#718096", node_size=520,
        label="Intersection", ax=axis,
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=hospitals,
        node_color="#46a878", node_shape="s", edgecolors="white",
        linewidths=1.5, node_size=760, label="Hospital", ax=axis,
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[accident_location],
        node_color="#dc4d58", node_shape="*", edgecolors="white",
        linewidths=1.5, node_size=1250, label="Emergency", ax=axis,
    )

    if recommended_hospital is not None:
        nx.draw_networkx_nodes(
            road_graph, positions, nodelist=[recommended_hospital],
            node_color="none", node_shape="s", edgecolors="#f2b544",
            linewidths=3, node_size=1050, label="Recommended hospital", ax=axis,
        )

    nx.draw_networkx_labels(road_graph, positions, font_size=9, ax=axis)
    ambulance = nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[ambulance_position],
        node_color="#2475d0", node_shape="D", edgecolors="white",
        linewidths=2.5, node_size=1050, label="Ambulance", ax=axis,
    )
    ambulance.set_zorder(6)

    axis.set_title("Emergency Dispatch Route | Traffic conditions are simulated", pad=14)
    axis.legend(
        loc="center left", bbox_to_anchor=(1.02, 0.5),
        borderaxespad=0, frameon=True, fontsize=9,
    )
    axis.axis("off")
    figure.subplots_adjust(left=0.03, right=0.77, top=0.92, bottom=0.05)
    plt.show()


if __name__ == "__main__":
    from city_map import create_city_map
    from route_planning import plan_emergency_route

    graph, positions, start, emergency, hospitals = create_city_map()
    plan = plan_emergency_route(graph, positions, start, emergency, hospitals)
    if plan["success"]:
        response_path = plan["response_leg"]["path"]
        hospital_leg = plan["hospital_leg"]
        full_path = response_path
        if hospital_leg:
            full_path += hospital_leg["path"][1:]
        draw_city(
            graph, positions, full_path, start, emergency, hospitals,
            recommended_hospital=plan["recommended_hospital"],
            alternative_routes=[item["path"] for item in plan["alternatives"]],
        )
