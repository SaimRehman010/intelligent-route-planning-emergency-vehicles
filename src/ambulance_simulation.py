import matplotlib.pyplot as plt
import networkx as nx

from astar import a_star_search
from city_map import create_city_map
from road_conditions import set_road_condition


def draw_simulation_map(
    road_graph, positions, route, ambulance_position, destination, remaining_time, axis
):
    """Redraw road conditions, route, ambulance, and destination."""
    axis.clear()

    # Draw a dark outline underneath the current route.
    if route and len(route) > 1:
        route_edges = list(zip(route, route[1:]))
        nx.draw_networkx_edges(
            road_graph, positions, edgelist=route_edges,
            edge_color="black", width=7, ax=axis
        )

    road_colors = {"normal": "green", "congested": "orange", "blocked": "red"}
    for condition, color in road_colors.items():
        edges = [
            (start, end)
            for start, end, details in road_graph.edges(data=True)
            if details.get("condition", "normal") == condition
        ]
        if edges:
            nx.draw_networkx_edges(
                road_graph, positions, edgelist=edges,
                edge_color=color, width=4, ax=axis
            )

    normal_intersections = [
        node for node in road_graph.nodes
        if road_graph.nodes[node].get("kind") == "intersection"
    ]
    hospitals = [
        node for node in road_graph.nodes
        if road_graph.nodes[node].get("kind") == "hospital"
    ]
    emergency_locations = [
        node for node in road_graph.nodes
        if road_graph.nodes[node].get("kind") == "emergency"
    ]

    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=normal_intersections,
        node_color="skyblue", node_size=600, label="Intersection", ax=axis
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=hospitals,
        node_color="green", node_shape="s", node_size=800,
        label="Hospital", ax=axis
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=emergency_locations,
        node_color="red", node_shape="*", node_size=1100,
        label="Emergency location", ax=axis
    )

    if destination is not None:
        nx.draw_networkx_nodes(
            road_graph, positions, nodelist=[destination],
            node_color="none", edgecolors="gold", node_shape="s",
            node_size=1200, linewidths=3,
            label="Selected destination", ax=axis
        )

    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[ambulance_position],
        node_color="blue", node_shape="D", node_size=1000,
        label="Ambulance", ax=axis
    )
    nx.draw_networkx_labels(road_graph, positions, font_size=9, ax=axis)

    road_labels = {}
    for start, end, details in road_graph.edges(data=True):
        if details.get("condition", "normal") == "blocked":
            road_labels[(start, end)] = "BLOCKED"
        else:
            road_labels[(start, end)] = f"{details['travel_time']} min"
    nx.draw_networkx_edge_labels(
        road_graph, positions, edge_labels=road_labels,
        font_size=7, ax=axis
    )

    if route and len(route) > 1:
        axis.plot([], [], color="black", linewidth=7, label="Current route outline")

    axis.set_title(
        f"Ambulance at intersection {ambulance_position} | "
        f"Destination: {destination} | "
        f"Estimated remaining time: {remaining_time} min"
    )
    axis.legend(loc="upper left")
    axis.axis("off")
    axis.figure.tight_layout()
    axis.figure.canvas.draw()
    plt.pause(0.1)


def choose_start_intersection(road_graph, default_start):
    """Ask where the ambulance should start."""
    while True:
        answer = input(
            f"Ambulance start intersection [{default_start}]: "
        ).strip()

        if not answer:
            return default_start

        try:
            start = int(answer)
            if start in road_graph:
                return start
            print("That intersection is not on the map.")
        except ValueError:
            print("Enter an intersection number, or press Enter for the default.")


def main():
    road_graph, positions, default_start, _, hospitals = create_city_map()
    ambulance_position = choose_start_intersection(road_graph, default_start)

    route, _, _, remaining_time = a_star_search(
        road_graph, positions, ambulance_position, hospitals
    )
    if not route:
        print("No route to a hospital is currently available.")
        return

    destination = route[-1]
    print(f"Destination selected by A*: hospital at intersection {destination}.")
    print(f"Estimated travel time: {remaining_time} minutes.")
    print("At each intersection, press Enter to move one road.")
    print("To close a road and replan, type: block start end")
    print("Example: block 13 14. Type q to stop the simulation.")

    plt.ion()
    figure, axis = plt.subplots(figsize=(12, 7))
    plt.show(block=False)

    draw_simulation_map(
        road_graph, positions, route, ambulance_position,
        destination, remaining_time, axis
    )

    stopped = False
    while ambulance_position != destination and not stopped:
        answer = input(
            f"Ambulance is at {ambulance_position}. Enter to move, "
            "block A B to close a road, or q to stop: "
        ).strip()

        if answer.lower() == "q":
            stopped = True
            break

        if answer:
            parts = answer.split()
            if len(parts) != 3 or parts[0].lower() != "block":
                print("Use 'block start end', press Enter to move, or type q.")
                continue

            try:
                blocked_start = int(parts[1])
                blocked_end = int(parts[2])
                set_road_condition(
                    road_graph, blocked_start, blocked_end, "blocked"
                )
            except ValueError as error:
                print(f"Could not block that road: {error}")
                continue

            # The ambulance stays here while A* recalculates its route.
            print(f"Road {blocked_start}-{blocked_end} is blocked. Replanning...")
            route, _, _, remaining_time = a_star_search(
                road_graph, positions, ambulance_position, hospitals
            )
            if not route:
                destination = None
                remaining_time = 0
                print("No route to a hospital is currently available.")
                draw_simulation_map(
                    road_graph, positions, route, ambulance_position,
                    destination, remaining_time, axis
                )
                break

            destination = route[-1]
            print(f"New route: {route}")
            print(f"New destination: hospital at intersection {destination}")
            print(f"Estimated remaining travel time: {remaining_time} minutes")
            draw_simulation_map(
                road_graph, positions, route, ambulance_position,
                destination, remaining_time, axis
            )
            continue

        # Check the next road before moving.
        if len(route) < 2:
            break
        next_intersection = route[1]
        if road_graph[ambulance_position][next_intersection].get(
            "condition", "normal"
        ) == "blocked":
            print("The next road is blocked. Replanning from the current position.")
            route, _, _, remaining_time = a_star_search(
                road_graph, positions, ambulance_position, hospitals
            )
            if not route:
                destination = None
                print("No route to a hospital is currently available.")
                break
            destination = route[-1]
            continue

        road_time = road_graph[ambulance_position][next_intersection]["travel_time"]
        ambulance_position = next_intersection
        route = route[1:]
        remaining_time = max(0, remaining_time - road_time)

        print(f"Ambulance moved to intersection {ambulance_position}.")
        draw_simulation_map(
            road_graph, positions, route, ambulance_position,
            destination, remaining_time, axis
        )

    if ambulance_position == destination:
        print(f"Ambulance arrived at hospital intersection {destination}.")
    elif stopped:
        print(f"Simulation stopped at intersection {ambulance_position}.")

    plt.ioff()
    plt.show()


if __name__ == "__main__":
    main()
