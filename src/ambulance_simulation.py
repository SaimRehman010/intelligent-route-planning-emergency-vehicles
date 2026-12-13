"""Step-by-step command-line ambulance movement using the shared dispatch planner."""

import matplotlib.pyplot as plt
import networkx as nx

from city_map import create_city_map
from road_conditions import set_road_condition
from route_planning import fastest_reachable_hospital, plan_emergency_route


def draw_simulation_map(
    road_graph, positions, route, ambulance_position, emergency,
    hospitals, recommended_hospital, remaining_time, axis,
):
    """Redraw road conditions, the active route, and dispatch markers."""
    axis.clear()
    if route and len(route) > 1:
        nx.draw_networkx_edges(
            road_graph, positions, edgelist=list(zip(route, route[1:])),
            edge_color="#1c2838", width=8, ax=axis,
        )

    colors = {"normal": "#31936a", "congested": "#e99a35", "blocked": "#d94a4a"}
    for condition, color in colors.items():
        edges = [(first, second) for first, second, data in road_graph.edges(data=True)
                 if data.get("condition", "normal") == condition]
        if edges:
            nx.draw_networkx_edges(road_graph, positions, edgelist=edges, edge_color=color, width=4, ax=axis)
        axis.plot([], [], color=color, linewidth=4, label=f"{condition.title()} road")

    normal_nodes = [node for node in road_graph.nodes
                    if node not in hospitals and node != emergency]
    nx.draw_networkx_nodes(road_graph, positions, nodelist=normal_nodes,
                           node_color="#dce8f4", node_size=500,
                           label="Intersection", ax=axis)
    nx.draw_networkx_nodes(road_graph, positions, nodelist=hospitals,
                           node_color="#46a878", node_shape="s", node_size=760,
                           label="Hospital", ax=axis)
    nx.draw_networkx_nodes(road_graph, positions, nodelist=[emergency],
                           node_color="#dc4d58", node_shape="*", node_size=1200,
                           label="Emergency", ax=axis)
    if recommended_hospital is not None:
        nx.draw_networkx_nodes(road_graph, positions, nodelist=[recommended_hospital],
                               node_color="none", node_shape="s", edgecolors="#f2b544",
                               linewidths=3, node_size=1050,
                               label="Fastest reachable hospital", ax=axis)
    nx.draw_networkx_labels(road_graph, positions, font_size=9, ax=axis)
    ambulance = nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[ambulance_position],
        node_color="#2475d0", node_shape="D", edgecolors="white",
        linewidths=2.5, node_size=1000, label="Ambulance", ax=axis,
    )
    ambulance.set_zorder(6)

    axis.set_title(f"Ambulance at {ambulance_position} | Emergency {emergency} | Remaining {remaining_time:g} min | Traffic simulated")
    axis.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), fontsize=8)
    axis.axis("off")
    axis.figure.subplots_adjust(left=0.03, right=0.78, top=0.92, bottom=0.04)
    axis.figure.canvas.draw_idle()
    plt.pause(0.1)


def choose_intersection(road_graph, prompt, default_value):
    """Ask for a valid intersection number or accept the default."""
    while True:
        answer = input(f"{prompt} [{default_value}]: ").strip()
        if not answer:
            return default_value
        try:
            value = int(answer)
            if value in road_graph:
                return value
            print("That intersection is not on the map.")
        except ValueError:
            print("Enter an intersection number, or press Enter for the default.")


def main():
    road_graph, positions, default_start, default_emergency, hospitals = create_city_map()
    start = choose_intersection(road_graph, "Ambulance location", default_start)
    emergency = choose_intersection(road_graph, "Emergency location", default_emergency)
    plan = plan_emergency_route(road_graph, positions, start, emergency, hospitals)
    if not plan["success"]:
        print(f"No dispatch: {plan['message']}")
        return

    position = start
    stage = "incident"
    route = plan["response_leg"]["path"]
    remaining_time = plan["response_leg"]["travel_time"]
    recommended_hospital = plan["recommended_hospital"]
    print(f"A* response route: {route} ({remaining_time:g} simulated minutes)")
    print(f"UCS verification: {'passed' if plan['response_leg']['verified'] else 'failed'}")
    if recommended_hospital is not None:
        hospital_leg = plan["hospital_leg"]
        print(f"Fastest reachable hospital from incident: {recommended_hospital} ({hospital_leg['travel_time']:g} simulated minutes)")
    else:
        print("No hospital is currently reachable from the emergency.")
    print("Press Enter to move; enter 'condition A B normal|congested|blocked' to update a road; enter q to quit.")

    plt.ion()
    figure, axis = plt.subplots(figsize=(12, 7))
    plt.show(block=False)
    draw_simulation_map(road_graph, positions, route, position, emergency,
                        hospitals, recommended_hospital, remaining_time, axis)

    while True:
        if stage == "hospital" and position == recommended_hospital:
            print(f"Ambulance arrived at hospital {recommended_hospital}.")
            break

        answer = input(f"At {position} ({stage}). Enter to move, update a road, or q: ").strip()
        if answer.lower() == "q":
            print(f"Simulation stopped at intersection {position}.")
            break

        if answer:
            parts = answer.split()
            if len(parts) != 4 or parts[0].lower() != "condition":
                print("Use: condition start end normal|congested|blocked; press Enter to move, or q to quit.")
                continue
            try:
                first, second = int(parts[1]), int(parts[2])
                set_road_condition(road_graph, first, second, parts[3])
            except ValueError as error:
                print(f"Could not update road: {error}")
                continue

            if stage == "incident":
                plan = plan_emergency_route(road_graph, positions, position, emergency, hospitals)
                if not plan["success"]:
                    print(f"No route after change: {plan['message']}")
                    route = []
                    break
                route = plan["response_leg"]["path"]
                remaining_time = plan["response_leg"]["travel_time"]
                recommended_hospital = plan["recommended_hospital"]
            else:
                options = fastest_reachable_hospital(road_graph, positions, position, hospitals)
                if not options:
                    print("No hospital is reachable after this road change.")
                    route = []
                    break
                route = options[0]["path"]
                remaining_time = options[0]["travel_time"]
                recommended_hospital = options[0]["hospital"]
            print(f"Road changed; new route: {route}; ETA {remaining_time:g} simulated minutes.")
            draw_simulation_map(road_graph, positions, route, position, emergency,
                                hospitals, recommended_hospital, remaining_time, axis)
            continue

        if len(route) < 2:
            if stage == "incident" and position == emergency:
                stage = "hospital"
                options = fastest_reachable_hospital(road_graph, positions, position, hospitals)
                if not options:
                    print("Reached the emergency, but no hospital is reachable.")
                    break
                route = options[0]["path"]
                remaining_time = options[0]["travel_time"]
                recommended_hospital = options[0]["hospital"]
                print(f"At emergency. Fastest reachable hospital: {recommended_hospital}; new route: {route}.")
                continue
            print("No route remains for the current leg.")
            break

        next_node = route[1]
        if road_graph[position][next_node].get("condition", "normal") == "blocked":
            print("The next road is blocked; recalculating.")
            continue

        road_time = road_graph[position][next_node]["travel_time"]
        position = next_node
        route = route[1:]
        remaining_time = max(0, remaining_time - road_time)
        print(f"Moved to intersection {position}.")
        if stage == "incident" and position == emergency:
            stage = "hospital"
            options = fastest_reachable_hospital(road_graph, positions, position, hospitals)
            if not options:
                print("Reached the emergency, but no hospital is reachable.")
                break
            route = options[0]["path"]
            remaining_time = options[0]["travel_time"]
            recommended_hospital = options[0]["hospital"]
            print(f"Fastest reachable hospital: {recommended_hospital}; hospital leg: {route}.")
        draw_simulation_map(road_graph, positions, route, position, emergency,
                            hospitals, recommended_hospital, remaining_time, axis)

    plt.ioff()
    plt.show()


if __name__ == "__main__":
    main()
