import tkinter as tk
from tkinter import messagebox, ttk

from matplotlib.figure import Figure
import networkx as nx
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from algorithm_comparison import build_comparison_table
from astar import a_star_search
from bfs import breadth_first_search
from city_map import create_city_map
from road_conditions import set_road_condition
from ucs import uniform_cost_search


road_graph, positions, default_start, default_emergency, hospitals = create_city_map()
all_intersections = list(road_graph.nodes)
road_choices = [f"{start}-{end}" for start, end in road_graph.edges]

state = {
    "position": default_start,
    "route": [],
    "remaining_time": 0,
    "running": False,
    "phase": "emergency",
}

root = tk.Tk()
root.title("Intelligent Emergency Route Planner")
root.geometry("1450x900")
root.minsize(1200, 760)
root.columnconfigure(1, weight=1)
root.rowconfigure(1, weight=1)

title = ttk.Label(
    root,
    text="Intelligent Route Planning for Emergency Vehicles",
    font=("Segoe UI", 16, "bold"),
)
title.grid(row=0, column=0, columnspan=2, padx=12, pady=10, sticky="w")

controls = ttk.Frame(root, padding=10)
controls.grid(row=1, column=0, sticky="nsew")
view = ttk.Frame(root, padding=(5, 8, 12, 8))
view.grid(row=1, column=1, sticky="nsew")
view.columnconfigure(0, weight=1)
view.rowconfigure(0, weight=4)
view.rowconfigure(1, weight=1)

start_var = tk.StringVar(value=str(default_start))
emergency_var = tk.StringVar(value=str(default_emergency))
hospital_var = tk.StringVar(value=str(hospitals[-1]))
algorithm_var = tk.StringVar(value="A* Search")
road_var = tk.StringVar(value=road_choices[0])
condition_var = tk.StringVar(value="normal")
route_info_var = tk.StringVar(value="Choose locations and an algorithm.")
road_info_var = tk.StringVar(value="Roads are normal until you change them.")

locations_box = ttk.LabelFrame(controls, text="Mission", padding=8)
locations_box.pack(fill="x", pady=(0, 8))

ttk.Label(locations_box, text="Ambulance starting location").pack(anchor="w")
start_box = ttk.Combobox(
    locations_box, textvariable=start_var, values=all_intersections,
    state="readonly", width=20
)
start_box.pack(fill="x", pady=(2, 6))

ttk.Label(locations_box, text="Emergency destination").pack(anchor="w")
emergency_box = ttk.Combobox(
    locations_box, textvariable=emergency_var, values=all_intersections,
    state="readonly", width=20
)
emergency_box.pack(fill="x", pady=(2, 6))

ttk.Label(locations_box, text="Hospital").pack(anchor="w")
hospital_box = ttk.Combobox(
    locations_box, textvariable=hospital_var, values=hospitals,
    state="readonly", width=20
)
hospital_box.pack(fill="x", pady=(2, 6))

ttk.Label(locations_box, text="Search algorithm").pack(anchor="w")
algorithm_box = ttk.Combobox(
    locations_box,
    textvariable=algorithm_var,
    values=["BFS", "UCS / Dijkstra", "A* Search"],
    state="readonly",
    width=20,
)
algorithm_box.pack(fill="x", pady=(2, 8))

start_button = ttk.Button(controls, text="Start simulation")
start_button.pack(fill="x", pady=(0, 8))

traffic_box = ttk.LabelFrame(controls, text="Traffic and roadblocks", padding=8)
traffic_box.pack(fill="x", pady=(0, 8))

ttk.Label(traffic_box, text="Road (intersection pair)").pack(anchor="w")
road_box = ttk.Combobox(
    traffic_box, textvariable=road_var, values=road_choices,
    state="readonly", width=20
)
road_box.pack(fill="x", pady=(2, 6))

ttk.Label(traffic_box, text="Condition").pack(anchor="w")
condition_box = ttk.Combobox(
    traffic_box,
    textvariable=condition_var,
    values=["normal", "congested", "blocked"],
    state="readonly",
    width=20,
)
condition_box.pack(fill="x", pady=(2, 8))

road_button = ttk.Button(traffic_box, text="Apply road condition")
road_button.pack(fill="x")
ttk.Label(
    traffic_box,
    text="Congestion doubles travel time. Blocked roads are closed.",
    wraplength=280,
).pack(anchor="w", pady=(6, 0))

status_box = ttk.LabelFrame(controls, text="Current route", padding=8)
status_box.pack(fill="both", expand=True)
route_info = ttk.Label(
    status_box, textvariable=route_info_var, wraplength=290, justify="left"
)
route_info.pack(anchor="w", fill="x")
ttk.Label(
    status_box,
    textvariable=road_info_var,
    wraplength=290,
    justify="left",
).pack(anchor="w", fill="x", pady=(10, 0))

figure = Figure(figsize=(10, 6))
axis = figure.add_subplot(111)
map_canvas = FigureCanvasTkAgg(figure, master=view)
map_canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

comparison_box = ttk.LabelFrame(
    view, text="Algorithm performance for the selected mission", padding=5
)
comparison_box.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
comparison_box.columnconfigure(0, weight=1)
comparison_table = ttk.Treeview(
    comparison_box,
    columns=("algorithm", "path", "cost", "expanded", "time"),
    show="headings",
    height=4,
)
comparison_table.heading("algorithm", text="Algorithm")
comparison_table.heading("path", text="Path")
comparison_table.heading("cost", text="Cost (min)")
comparison_table.heading("expanded", text="Expanded")
comparison_table.heading("time", text="Time (ms)")
comparison_table.column("algorithm", width=120, anchor="w")
comparison_table.column("path", width=360, anchor="w")
comparison_table.column("cost", width=85, anchor="center")
comparison_table.column("expanded", width=85, anchor="center")
comparison_table.column("time", width=85, anchor="center")
comparison_table.grid(row=0, column=0, sticky="nsew")


def selected_values():
    """Read the selected locations and algorithm from the controls."""
    return (
        int(start_var.get()),
        int(emergency_var.get()),
        int(hospital_var.get()),
        algorithm_var.get(),
    )


def route_for_leg(algorithm, start, goal):
    """Run the selected search algorithm for one part of the trip."""
    if start == goal:
        return [start], 0

    goals = [goal]
    if algorithm == "BFS":
        route, _, expanded = breadth_first_search(road_graph, start, goals)
    elif algorithm == "UCS / Dijkstra":
        route, _, expanded, _ = uniform_cost_search(
            road_graph, start, goals
        )
    else:
        route, _, expanded, _ = a_star_search(
            road_graph, positions, start, goals
        )
    return route, expanded


def route_cost(route):
    """Calculate the total travel time for a route."""
    total_time = 0
    for index in range(len(route) - 1):
        total_time += road_graph[route[index]][route[index + 1]]["travel_time"]
    return total_time


def plan_mission(algorithm, start, emergency, hospital):
    """Plan from the start to the emergency, then onward to the hospital."""
    first_leg, first_expanded = route_for_leg(algorithm, start, emergency)
    if not first_leg:
        return [], None, first_expanded

    second_leg, second_expanded = route_for_leg(
        algorithm, emergency, hospital
    )
    if not second_leg:
        return [], None, first_expanded + second_expanded

    full_route = first_leg + second_leg[1:]
    return (
        full_route,
        route_cost(full_route),
        first_expanded + second_expanded,
    )


def draw_map():
    """Draw the city, current route, selected locations, and ambulance."""
    axis.clear()
    route = state["route"]

    if len(route) > 1:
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
        axis.plot([], [], color=color, linewidth=4, label=f"{condition.title()} road")

    start, emergency, hospital, _ = selected_values()
    normal_nodes = [
        node for node in road_graph.nodes
        if node not in hospitals and node != emergency
    ]
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=normal_nodes,
        node_color="skyblue", node_size=500, label="Intersection", ax=axis
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=hospitals,
        node_color="green", node_shape="s", node_size=750,
        label="Hospital", ax=axis
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[emergency],
        node_color="red", node_shape="*", node_size=1050,
        label="Emergency destination", ax=axis
    )
    nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[hospital],
        node_color="none", edgecolors="gold", node_shape="s",
        node_size=1100, linewidths=3, label="Selected hospital", ax=axis
    )
    ambulance_marker = nx.draw_networkx_nodes(
        road_graph, positions, nodelist=[state["position"]],
        node_color="blue", node_shape="D", node_size=1250,
        edgecolors="white", linewidths=2.5,
        label="Ambulance", ax=axis
    )
    ambulance_marker.set_zorder(6)
    nx.draw_networkx_labels(road_graph, positions, font_size=9, ax=axis)

    labels = {}
    for first, second, details in road_graph.edges(data=True):
        if details.get("condition", "normal") == "blocked":
            labels[(first, second)] = "BLOCKED"
        else:
            labels[(first, second)] = f"{details['travel_time']} min"
    nx.draw_networkx_edge_labels(
        road_graph, positions, edge_labels=labels, font_size=7, ax=axis
    )

    if len(route) > 1:
        axis.plot([], [], color="black", linewidth=7, label="Current route outline")
    axis.set_title(
        f"Position: {state['position']} | Emergency: {emergency} | "
        f"Hospital: {hospital} | ETA: {state['remaining_time']} min"
    )
    # Keep the legend beside the map and reserve room for it in the figure.
    axis.legend(
        loc="center left", bbox_to_anchor=(1.02, 0.5),
        borderaxespad=0, fontsize=8
    )
    axis.axis("off")
    figure.subplots_adjust(left=0.03, right=0.77, top=0.92, bottom=0.05)
    map_canvas.draw_idle()


def update_route_text():
    """Show the active route and estimated travel time in the control panel."""
    route = state["route"]
    if route:
        route_text = " -> ".join(str(node) for node in route)
        route_info_var.set(
            f"Current position: {state['position']}\n"
            f"Route: {route_text}\n"
            f"Estimated travel time: {state['remaining_time']} minutes"
        )
    else:
        route_info_var.set(
            f"Current position: {state['position']}\nNo route is available."
        )


def update_comparison():
    """Refresh the Pandas comparison table for the selected mission."""
    start, emergency, hospital, _ = selected_values()
    table = build_comparison_table(
        road_graph, positions, start, emergency, hospital
    )

    for row_id in comparison_table.get_children():
        comparison_table.delete(row_id)

    for _, row in table.iterrows():
        comparison_table.insert(
            "",
            "end",
            values=(
                row["Algorithm name"],
                row["Path found"],
                row["Total travel cost (min)"],
                row["Nodes expanded"],
                row["Execution time (ms)"],
            ),
        )


def update_preview():
    """Plan a preview route when the user changes a selection."""
    if state["running"]:
        return

    start, emergency, hospital, algorithm = selected_values()
    state["position"] = start
    route, total_time, _ = plan_mission(
        algorithm, start, emergency, hospital
    )
    state["route"] = route
    state["remaining_time"] = total_time if total_time is not None else 0
    update_route_text()
    draw_map()
    update_comparison()


def recalculate_active_route():
    """Replan from the ambulance's current position after a road change."""
    start, emergency, hospital, algorithm = selected_values()
    current = state["position"]

    if state["phase"] == "emergency" and current != emergency:
        first_leg, _ = route_for_leg(algorithm, current, emergency)
        if not first_leg:
            state["route"] = []
            state["remaining_time"] = 0
            update_route_text()
            draw_map()
            stop_simulation()
            messagebox.showwarning("No route", "No route to the emergency is available.")
            return False

        second_leg, _ = route_for_leg(algorithm, emergency, hospital)
        if not second_leg:
            state["route"] = []
            state["remaining_time"] = 0
            update_route_text()
            draw_map()
            stop_simulation()
            messagebox.showwarning("No route", "No route from the emergency to the hospital is available.")
            return False

        state["route"] = first_leg + second_leg[1:]
    else:
        state["phase"] = "hospital"
        route, _ = route_for_leg(algorithm, current, hospital)
        state["route"] = route

    if not state["route"]:
        state["remaining_time"] = 0
        update_route_text()
        draw_map()
        stop_simulation()
        messagebox.showwarning("No route", "No route to the selected destination is available.")
        return False

    state["remaining_time"] = route_cost(state["route"])
    update_route_text()
    draw_map()
    return True


def set_controls_running(is_running):
    """Lock trip selections while moving but keep traffic controls available."""
    new_state = "disabled" if is_running else "readonly"
    for box in (start_box, emergency_box, hospital_box, algorithm_box):
        box.configure(state=new_state)


def stop_simulation():
    """Stop movement and restore the start button."""
    state["running"] = False
    start_button.configure(text="Start simulation")
    set_controls_running(False)


def move_one_step():
    """Move the ambulance one road, then schedule the next step."""
    if not state["running"]:
        return

    start, emergency, hospital, _ = selected_values()
    current = state["position"]

    if state["phase"] == "emergency" and current == emergency:
        state["phase"] = "hospital"
        if not recalculate_active_route():
            return

    if state["phase"] == "hospital" and current == hospital:
        stop_simulation()
        road_info_var.set(f"Arrived at hospital intersection {hospital}.")
        return

    route = state["route"]
    if len(route) < 2:
        if not recalculate_active_route():
            return
        route = state["route"]
        if len(route) < 2:
            stop_simulation()
            return

    next_node = route[1]
    if road_graph[current][next_node].get("condition", "normal") == "blocked":
        road_info_var.set("Next road is blocked. Recalculating route.")
        if recalculate_active_route():
            root.after(700, move_one_step)
        return

    road_time = road_graph[current][next_node]["travel_time"]
    state["position"] = next_node

    if state["phase"] == "emergency" and next_node == emergency:
        state["phase"] = "hospital"
        if not recalculate_active_route():
            return
    else:
        state["route"] = state["route"][1:]
        state["remaining_time"] = max(
            0, state["remaining_time"] - road_time
        )

    update_route_text()
    draw_map()

    if state["position"] == hospital:
        stop_simulation()
        road_info_var.set(f"Arrived at hospital intersection {hospital}.")
        return

    root.after(700, move_one_step)


def start_or_stop_simulation():
    """Start the trip or stop an active trip."""
    if state["running"]:
        stop_simulation()
        road_info_var.set(f"Simulation paused at intersection {state['position']}.")
        return

    start, emergency, hospital, algorithm = selected_values()
    state["position"] = start
    state["phase"] = "hospital" if start == emergency else "emergency"

    route, total_time, _ = plan_mission(
        algorithm, start, emergency, hospital
    )
    if not route:
        messagebox.showwarning("No route", "No complete route is available.")
        return

    state["route"] = route
    state["remaining_time"] = total_time
    state["running"] = True
    start_button.configure(text="Stop simulation")
    set_controls_running(True)
    road_info_var.set("Simulation running. Use road controls to update conditions.")
    update_route_text()
    draw_map()
    root.after(700, move_one_step)


def apply_road_condition():
    """Apply the selected condition and replan if a trip is active."""
    try:
        first, second = (int(value) for value in road_var.get().split("-"))
        condition = condition_var.get()
        set_road_condition(road_graph, first, second, condition)
    except (ValueError, KeyError) as error:
        messagebox.showerror("Road update failed", str(error))
        return

    road_info_var.set(f"Road {first}-{second} is now {condition}.")
    if state["running"]:
        recalculate_active_route()
    else:
        update_preview()
    update_comparison()


def selection_changed(event=None):
    """Update the route when a mission selection changes."""
    if not state["running"]:
        update_preview()


start_button.configure(command=start_or_stop_simulation)
road_button.configure(command=apply_road_condition)
for box in (start_box, emergency_box, hospital_box, algorithm_box):
    box.bind("<<ComboboxSelected>>", selection_changed)

update_preview()
root.mainloop()
