"""Tkinter dashboard for automatic emergency dispatch and route research."""

import tkinter as tk
from tkinter import messagebox, ttk

import networkx as nx
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from algorithm_comparison import demonstrate_bfs, evaluate_scenarios
from city_map import create_city_map
from road_conditions import set_road_condition
from route_planning import fastest_reachable_hospital, plan_emergency_route, route_distance


road_graph, positions, default_start, default_emergency, hospitals = create_city_map()
intersections = list(road_graph.nodes)
road_choices = [f"{first}-{second}" for first, second in road_graph.edges]
state = {
    "position": default_start, "route": [], "plan": None,
    "running": False, "stage": "preview", "remaining_time": 0,
    "selected_hospital": None,
}

root = tk.Tk()
root.title("Synthetic City Research Dashboard | Intelligent Route Planning")
root.geometry("1540x940")
root.minsize(1280, 800)
root.configure(background="#eef2f7")
style = ttk.Style(root)
try:
    style.theme_use("clam")
except tk.TclError:
    pass
style.configure("TFrame", background="#eef2f7")
style.configure("Panel.TFrame", background="#ffffff")
style.configure("TLabel", background="#eef2f7", foreground="#233247", font=("Segoe UI", 10))
style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#142338")
style.configure("Subtitle.TLabel", font=("Segoe UI", 10), foreground="#5b6b80")
style.configure("Card.TFrame", background="#ffffff", relief="solid", borderwidth=1)
style.configure("CardTitle.TLabel", background="#ffffff", foreground="#637188", font=("Segoe UI", 9, "bold"))
style.configure("CardValue.TLabel", background="#ffffff", foreground="#142338", font=("Segoe UI", 15, "bold"))
style.configure("Section.TLabelframe", background="#ffffff", bordercolor="#d8e0ea")
style.configure("Section.TLabelframe.Label", background="#ffffff", foreground="#233247", font=("Segoe UI", 10, "bold"))
style.configure("Section.TLabel", background="#ffffff", foreground="#233247", font=("Segoe UI", 10))
style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), padding=(10, 8))
style.configure("TNotebook", background="#eef2f7", borderwidth=0)
style.configure("TNotebook.Tab", padding=(18, 10), font=("Segoe UI", 10, "bold"))

root.columnconfigure(0, weight=1)
root.rowconfigure(1, weight=1)
header = ttk.Frame(root, padding=(22, 14, 22, 8))
header.grid(row=0, column=0, sticky="ew")
ttk.Label(header, text="Synthetic City Research Dashboard", style="Title.TLabel").pack(anchor="w")
ttk.Label(header, text="This preserved dashboard uses the original generated map. Run src/main.py for the real OpenStreetMap Gulberg route demo.", style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))

tabs = ttk.Notebook(root)
tabs.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 16))
dispatch_tab = ttk.Frame(tabs, padding=14)
research_tab = ttk.Frame(tabs, padding=14)
tabs.add(dispatch_tab, text="Live dispatch")
tabs.add(research_tab, text="Algorithm and data lab")

dispatch_tab.columnconfigure(1, weight=1)
dispatch_tab.rowconfigure(0, weight=1)
sidebar = ttk.Frame(dispatch_tab, style="Panel.TFrame", padding=14, width=315)
sidebar.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
sidebar.grid_propagate(False)
map_panel = ttk.Frame(dispatch_tab, style="Panel.TFrame", padding=12)
map_panel.grid(row=0, column=1, sticky="nsew")
map_panel.columnconfigure(0, weight=1)
map_panel.rowconfigure(1, weight=1)

start_var = tk.StringVar(value=str(default_start))
emergency_var = tk.StringVar(value=str(default_emergency))
road_var = tk.StringVar(value=road_choices[0])
condition_var = tk.StringVar(value="normal")
status_var = tk.StringVar(value="Ready. Review the recommended route.")
eta_var = tk.StringVar(value="—")
distance_var = tk.StringVar(value="—")
hospital_var = tk.StringVar(value="—")
route_summary_var = tk.StringVar(value="No route calculated yet.")
traffic_summary_var = tk.StringVar(value="Traffic is simulated. Congestion increases road time by 1.5×.")

mission_box = ttk.LabelFrame(sidebar, text="Incident details", style="Section.TLabelframe", padding=11)
mission_box.pack(fill="x", pady=(0, 10))
ttk.Label(mission_box, text="Ambulance location", style="Section.TLabel").pack(anchor="w")
start_box = ttk.Combobox(mission_box, textvariable=start_var, values=intersections, state="readonly")
start_box.pack(fill="x", pady=(3, 9))
ttk.Label(mission_box, text="Emergency location", style="Section.TLabel").pack(anchor="w")
emergency_box = ttk.Combobox(mission_box, textvariable=emergency_var, values=intersections, state="readonly")
emergency_box.pack(fill="x", pady=(3, 8))
dispatch_button = ttk.Button(mission_box, text="Dispatch ambulance")
dispatch_button.pack(fill="x", pady=(4, 0))

traffic_box = ttk.LabelFrame(sidebar, text="Road condition controls", style="Section.TLabelframe", padding=11)
traffic_box.pack(fill="x", pady=(0, 10))
ttk.Label(traffic_box, text="Road", style="Section.TLabel").pack(anchor="w")
road_box = ttk.Combobox(traffic_box, textvariable=road_var, values=road_choices, state="readonly")
road_box.pack(fill="x", pady=(3, 8))
ttk.Label(traffic_box, text="Simulated condition", style="Section.TLabel").pack(anchor="w")
condition_box = ttk.Combobox(traffic_box, textvariable=condition_var, values=["normal", "congested", "blocked"], state="readonly")
condition_box.pack(fill="x", pady=(3, 8))
road_button = ttk.Button(traffic_box, text="Apply and recalculate")
road_button.pack(fill="x")
ttk.Label(traffic_box, text="Road conditions are simulated; there is no live traffic feed.", style="Section.TLabel", wraplength=260, justify="left").pack(anchor="w", pady=(8, 0))

status_box = ttk.LabelFrame(sidebar, text="Dispatch status", style="Section.TLabelframe", padding=11)
status_box.pack(fill="both", expand=True)
ttk.Label(status_box, textvariable=status_var, style="Section.TLabel", wraplength=270, justify="left").pack(anchor="w", fill="x")
ttk.Separator(status_box).pack(fill="x", pady=10)
ttk.Label(status_box, textvariable=route_summary_var, style="Section.TLabel", wraplength=270, justify="left").pack(anchor="w", fill="x")
ttk.Separator(status_box).pack(fill="x", pady=10)
ttk.Label(status_box, textvariable=traffic_summary_var, style="Section.TLabel", wraplength=270, justify="left").pack(anchor="w", fill="x")

cards = ttk.Frame(map_panel, style="Panel.TFrame")
cards.grid(row=0, column=0, sticky="ew", pady=(0, 8))
for column in range(3):
    cards.columnconfigure(column, weight=1, uniform="card")


def make_card(parent, column, title, variable):
    """Create one compact route summary card."""
    card = ttk.Frame(parent, style="Card.TFrame", padding=(13, 8))
    card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
    ttk.Label(card, text=title.upper(), style="CardTitle.TLabel").pack(anchor="w")
    ttk.Label(card, textvariable=variable, style="CardValue.TLabel").pack(anchor="w", pady=(3, 0))


make_card(cards, 0, "Response ETA", eta_var)
make_card(cards, 1, "Response distance", distance_var)
make_card(cards, 2, "Fastest reachable hospital", hospital_var)
figure = Figure(figsize=(11, 7), dpi=100, facecolor="#ffffff")
axis = figure.add_subplot(111)
map_canvas = FigureCanvasTkAgg(figure, master=map_panel)
map_canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew")


def selected_locations():
    """Read the selected ambulance and emergency intersections."""
    return int(start_var.get()), int(emergency_var.get())


def set_mission_controls_enabled(enabled):
    """Lock location choices while the ambulance is moving."""
    value = "readonly" if enabled else "disabled"
    start_box.configure(state=value)
    emergency_box.configure(state=value)


def draw_map():
    """Draw the traffic-colored city, recommended route, and key markers."""
    axis.clear()
    _, emergency = selected_locations()
    plan = state["plan"] or {}
    route = state["route"]

    if len(route) > 1:
        nx.draw_networkx_edges(road_graph, positions, edgelist=list(zip(route, route[1:])), edge_color="#1c2838", width=8, ax=axis)

    road_colors = {"normal": "#31936a", "congested": "#e99a35", "blocked": "#d94a4a"}
    for condition, color in road_colors.items():
        edges = [(first, second) for first, second, data in road_graph.edges(data=True) if data.get("condition", "normal") == condition]
        if edges:
            nx.draw_networkx_edges(road_graph, positions, edgelist=edges, edge_color=color, width=4, ax=axis)
        axis.plot([], [], color=color, linewidth=4, label=f"{condition.title()} road")

    alternatives = [row["path"] for row in plan.get("alternatives", [])[:1]]
    for path in alternatives:
        if len(path) > 1:
            nx.draw_networkx_edges(road_graph, positions, edgelist=list(zip(path, path[1:])), edge_color="#77859a", width=2.5, style="dashed", ax=axis)
    if alternatives:
        axis.plot([], [], color="#77859a", linewidth=2.5, linestyle="dashed", label="Alternative response route")

    hospital_leg = plan.get("hospital_leg")
    if hospital_leg and state["stage"] != "hospital":
        path = hospital_leg["path"]
        if len(path) > 1:
            nx.draw_networkx_edges(road_graph, positions, edgelist=list(zip(path, path[1:])), edge_color="#9aa5b4", width=2, style="dotted", ax=axis)
            axis.plot([], [], color="#9aa5b4", linewidth=2, linestyle="dotted", label="Hospital leg")

    labels = {}
    for first, second, data in road_graph.edges(data=True):
        labels[(first, second)] = "CLOSED" if data.get("condition") == "blocked" else f"{data['travel_time']:g} min"
    nx.draw_networkx_edge_labels(road_graph, positions, edge_labels=labels, font_size=7, rotate=False, ax=axis)

    normal_nodes = [node for node in road_graph.nodes if node not in hospitals and node != emergency]
    nx.draw_networkx_nodes(road_graph, positions, nodelist=normal_nodes, node_color="#dce8f4", edgecolors="#718096", node_size=520, label="Intersection", ax=axis)
    nx.draw_networkx_nodes(road_graph, positions, nodelist=hospitals, node_color="#46a878", node_shape="s", edgecolors="white", linewidths=1.5, node_size=760, label="Hospital", ax=axis)
    nx.draw_networkx_nodes(road_graph, positions, nodelist=[emergency], node_color="#dc4d58", node_shape="*", edgecolors="white", linewidths=1.5, node_size=1250, label="Emergency", ax=axis)
    selected_hospital = plan.get("recommended_hospital")
    if selected_hospital is not None:
        nx.draw_networkx_nodes(road_graph, positions, nodelist=[selected_hospital], node_color="none", node_shape="s", edgecolors="#f2b544", linewidths=3, node_size=1050, label="Fastest reachable hospital", ax=axis)
    nx.draw_networkx_labels(road_graph, positions, font_size=9, ax=axis)
    ambulance = nx.draw_networkx_nodes(road_graph, positions, nodelist=[state["position"]], node_color="#2475d0", node_shape="D", edgecolors="white", linewidths=2.5, node_size=1050, label="Ambulance", ax=axis)
    ambulance.set_zorder(6)

    axis.set_title(f"Ambulance {state['position']}  |  Emergency {emergency}  |  Stage: {state['stage'].title()}  |  Traffic: simulated", color="#233247", pad=14)
    axis.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), fontsize=8, borderaxespad=0)
    axis.axis("off")
    figure.subplots_adjust(left=0.03, right=0.78, top=0.92, bottom=0.04)
    map_canvas.draw_idle()


def update_summary():
    """Update ETA, distance, hospital, and route information."""
    plan = state["plan"]
    if not plan or not plan.get("success"):
        eta_var.set("Unavailable")
        distance_var.set("Unavailable")
        hospital_var.set("None reachable")
        route_summary_var.set(plan.get("message", "No route calculated.") if plan else "No route calculated yet.")
        return

    response = plan["response_leg"]
    if state["stage"] == "hospital":
        eta_var.set(f"{state['remaining_time']:g} min to hospital")
        distance_var.set(f"{route_distance(road_graph, state['route']):.2f} km")
        route_summary_var.set(f"Hospital leg: {' -> '.join(map(str, state['route']))}\nCapacity/availability: unknown")
    else:
        eta = state["remaining_time"] if state["running"] else response["travel_time"]
        eta_var.set(f"{eta:g} min")
        distance_var.set(f"{response['distance_km']:.2f} km")
        text = f"Response route: {' -> '.join(map(str, state['route'])) or 'No route'}"
        if plan["alternatives"]:
            alt = plan["alternatives"][0]
            text += f"\nAlternative: {alt['path_label']} ({alt['travel_time']:g} min)"
        text += f"\nA* route verified by UCS: {'yes' if response['verified'] else 'no'}"
        route_summary_var.set(text)

    hospital_leg = plan.get("hospital_leg")
    hospital_var.set(f"{plan['recommended_hospital']} · {hospital_leg['travel_time']:g} min" if hospital_leg else "None reachable")


def update_preview():
    """Plan and display the recommended route before dispatch starts."""
    if state["running"]:
        return
    start, emergency = selected_locations()
    plan = plan_emergency_route(road_graph, positions, start, emergency, hospitals)
    state.update(position=start, stage="preview", plan=plan, route=plan["response_leg"]["path"], selected_hospital=plan["recommended_hospital"])
    state["remaining_time"] = plan["response_leg"]["travel_time"] or 0
    status_var.set(plan["message"] if not plan["success"] else "Fastest reachable hospital recommended; capacity and availability are unknown.")
    update_summary()
    draw_map()


def stop_dispatch():
    """Stop ambulance movement and unlock the incident locations."""
    state["running"] = False
    dispatch_button.configure(text="Dispatch ambulance")
    set_mission_controls_enabled(True)


def recalculate_active_route():
    """Replan from the current position whenever a road condition changes."""
    _, emergency = selected_locations()
    if state["stage"] == "incident":
        plan = plan_emergency_route(road_graph, positions, state["position"], emergency, hospitals)
        if not plan["success"]:
            state["plan"] = plan
            state["route"] = []
            state["remaining_time"] = 0
            update_summary()
            draw_map()
            stop_dispatch()
            messagebox.showwarning("No route", plan["message"])
            return False
        state["plan"] = plan
        state["route"] = plan["response_leg"]["path"]
        state["remaining_time"] = plan["response_leg"]["travel_time"]
        state["selected_hospital"] = plan["recommended_hospital"]
    else:
        options = fastest_reachable_hospital(road_graph, positions, state["position"], hospitals)
        if not options:
            state["route"] = []
            state["remaining_time"] = 0
            stop_dispatch()
            status_var.set("No reachable hospital remains under current road conditions.")
            update_summary()
            draw_map()
            messagebox.showwarning("No reachable hospital", status_var.get())
            return False
        best = options[0]
        state["selected_hospital"] = best["hospital"]
        state["route"] = best["path"]
        state["remaining_time"] = best["travel_time"]
        state["plan"]["recommended_hospital"] = best["hospital"]
        state["plan"]["hospital_leg"] = best
    status_var.set("Road condition changed; route recalculated from the ambulance's current location.")
    update_summary()
    draw_map()
    return True


def move_one_step():
    """Move one road, then advance to the hospital leg or replan if needed."""
    if not state["running"]:
        return
    _, emergency = selected_locations()
    if state["stage"] == "incident" and state["position"] == emergency:
        state["stage"] = "hospital"
        if not recalculate_active_route():
            return
    if state["stage"] == "hospital" and state["position"] == state["selected_hospital"]:
        stop_dispatch()
        status_var.set(f"Arrived at fastest reachable hospital {state['selected_hospital']}.")
        update_summary()
        draw_map()
        return
    if len(state["route"]) < 2:
        if not recalculate_active_route() or len(state["route"]) < 2:
            stop_dispatch()
            return

    current = state["position"]
    next_node = state["route"][1]
    if road_graph[current][next_node].get("condition", "normal") == "blocked":
        status_var.set("Next road is blocked. Recalculating from the current intersection.")
        if recalculate_active_route():
            root.after(700, move_one_step)
        return

    road_time = road_graph[current][next_node]["travel_time"]
    state["position"] = next_node
    state["route"] = state["route"][1:]
    state["remaining_time"] = max(0, state["remaining_time"] - road_time)
    if state["stage"] == "incident" and next_node == emergency:
        state["stage"] = "hospital"
        if not recalculate_active_route():
            return
    else:
        status_var.set(f"Ambulance moved to intersection {next_node}.")
    update_summary()
    draw_map()

    if state["stage"] == "hospital" and state["position"] == state["selected_hospital"]:
        stop_dispatch()
        status_var.set(f"Arrived at fastest reachable hospital {state['selected_hospital']}.")
        update_summary()
        return
    root.after(700, move_one_step)


def start_or_stop_dispatch():
    """Start or stop the automatically planned ambulance simulation."""
    if state["running"]:
        stop_dispatch()
        status_var.set(f"Dispatch paused at intersection {state['position']}.")
        return
    update_preview()
    if not state["plan"] or not state["plan"]["success"]:
        messagebox.showwarning("Dispatch unavailable", "No route to the emergency is available.")
        return
    state["position"] = int(start_var.get())
    state["stage"] = "incident"
    state["route"] = state["plan"]["response_leg"]["path"]
    state["remaining_time"] = state["plan"]["response_leg"]["travel_time"]
    state["selected_hospital"] = state["plan"]["recommended_hospital"]
    state["running"] = True
    dispatch_button.configure(text="Stop dispatch")
    set_mission_controls_enabled(False)
    status_var.set("Ambulance dispatched. Road controls remain available for automatic replanning.")
    update_summary()
    draw_map()
    root.after(700, move_one_step)


def apply_road_condition():
    """Change an edge's condition and refresh the route recommendation."""
    try:
        first, second = (int(value) for value in road_var.get().split("-"))
        condition = condition_var.get()
        set_road_condition(road_graph, first, second, condition)
    except (ValueError, KeyError) as error:
        messagebox.showerror("Road update failed", str(error))
        return
    traffic_summary_var.set(f"Road {first}-{second}: {condition}. Congestion multiplier: 1.5× (simulated).")
    if state["running"]:
        recalculate_active_route()
    else:
        update_preview()
        status_var.set(f"Road {first}-{second} is {condition}; route and hospital recommendation updated.")


def selection_changed(event=None):
    """Refresh the route preview after a location changes."""
    update_preview()


dispatch_button.configure(command=start_or_stop_dispatch)
road_button.configure(command=apply_road_condition)
start_box.bind("<<ComboboxSelected>>", selection_changed)
emergency_box.bind("<<ComboboxSelected>>", selection_changed)

# Search algorithms are presented separately from the live dispatch workflow.
research_tab.columnconfigure(0, weight=1)
research_tab.rowconfigure(0, weight=1)
research_columns = ttk.Frame(research_tab)
research_columns.grid(row=0, column=0, sticky="nsew")
research_columns.columnconfigure(0, weight=3)
research_columns.columnconfigure(1, weight=2)
research_columns.rowconfigure(0, weight=1)
comparison_box = ttk.LabelFrame(research_columns, text="Repeated algorithm comparison", style="Section.TLabelframe", padding=12)
comparison_box.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
comparison_box.columnconfigure(0, weight=1)
comparison_box.rowconfigure(1, weight=1)
ttk.Label(comparison_box, text="BFS, UCS, and A* use the same origin and emergency. Timings are medians over repeated runs.", style="Section.TLabel", wraplength=700).grid(row=0, column=0, sticky="w", pady=(0, 9))
comparison_table = ttk.Treeview(comparison_box, columns=("scenario", "algorithm", "travel", "distance", "expanded", "median"), show="headings", height=12)
for column, title, width in (("scenario", "Scenario", 205), ("algorithm", "Algorithm", 115), ("travel", "Time (min)", 82), ("distance", "Distance (km)", 95), ("expanded", "Expanded", 76), ("median", "Median (ms)", 88)):
    comparison_table.heading(column, text=title)
    comparison_table.column(column, width=width, anchor="w" if column in ("scenario", "algorithm") else "center")
comparison_table.grid(row=1, column=0, sticky="nsew")
comparison_status_var = tk.StringVar(value="No comparison has been run yet.")


def run_comparison():
    """Show all algorithm metrics for the normal, congestion, and blocked cases."""
    try:
        start, emergency = selected_locations()
        table = evaluate_scenarios(road_graph, positions, start, emergency, repeats=21)
    except (ValueError, KeyError) as error:
        messagebox.showerror("Comparison failed", str(error))
        return
    for row in comparison_table.get_children():
        comparison_table.delete(row)
    for _, row in table.iterrows():
        comparison_table.insert("", "end", values=(row["Scenario"], row["Algorithm"], row["Travel time (min)"], row["Distance (km)"], row["Expanded nodes"], row["Median time (ms)"]))
    comparison_status_var.set("Normal, congestion on road 2-3, and blockage of road 2-3. Timings vary by machine; fewer expansions do not guarantee lower wall-clock time.")


ttk.Button(comparison_box, text="Run 21-repeat comparison", command=run_comparison).grid(row=2, column=0, sticky="w", pady=(9, 4))
ttk.Label(comparison_box, textvariable=comparison_status_var, style="Section.TLabel", wraplength=700).grid(row=3, column=0, sticky="w", pady=(4, 0))

bfs_box = ttk.LabelFrame(research_columns, text="BFS demonstration", style="Section.TLabelframe", padding=12)
bfs_box.grid(row=0, column=1, sticky="nsew")
bfs_box.columnconfigure(1, weight=1)
ttk.Label(bfs_box, text="Start", style="Section.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=5)
bfs_start_var = tk.StringVar(value=str(default_start))
bfs_start_box = ttk.Combobox(bfs_box, textvariable=bfs_start_var, values=intersections, state="readonly", width=8)
bfs_start_box.grid(row=0, column=1, sticky="ew", pady=5)
ttk.Label(bfs_box, text="Destination", style="Section.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=5)
bfs_goal_var = tk.StringVar(value=str(default_emergency))
bfs_goal_box = ttk.Combobox(bfs_box, textvariable=bfs_goal_var, values=intersections, state="readonly", width=8)
bfs_goal_box.grid(row=1, column=1, sticky="ew", pady=5)
bfs_result_var = tk.StringVar(value="BFS is an educational fewest-roads demonstration; it does not choose dispatch routes.")


def run_bfs_demo():
    """Run BFS only when requested in the research tab."""
    try:
        result = demonstrate_bfs(road_graph, int(bfs_start_var.get()), int(bfs_goal_var.get()))
    except (ValueError, KeyError) as error:
        messagebox.showerror("BFS demonstration failed", str(error))
        return
    if not result["path"]:
        bfs_result_var.set("No open route exists for these intersections.")
        return
    bfs_result_var.set(f"Fewest-edges path: {' -> '.join(map(str, result['path']))}\nTravel time on it: {result['travel_time']:g} min\nDistance: {result['distance_km']:.2f} km\nExpanded nodes: {result['expanded_nodes']}\nBFS minimizes edges, not travel time.")


ttk.Button(bfs_box, text="Run BFS demonstration", command=run_bfs_demo).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 3))
ttk.Label(bfs_box, textvariable=bfs_result_var, style="Section.TLabel", wraplength=340, justify="left").grid(row=3, column=0, columnspan=2, sticky="nw", pady=(8, 0))

data_box = ttk.LabelFrame(research_columns, text="Kaggle data and ML status", style="Section.TLabelframe", padding=12)
data_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
ttk.Label(data_box, text=("Run `python .\\src\\traffic_prediction.py` for an optional hourly vehicle-count forecast. "
    "traffic.csv covers four external Junction IDs and ends in 2017; none maps to this synthetic city, so forecasts do not change route costs. "
    "The response-time dataset has near-zero measured association between distance and response time (r≈0.001). "
    "The accident dataset has no route IDs or travel-time target. Current traffic and congestion remain simulated."),
    style="Section.TLabel", wraplength=1100, justify="left").pack(anchor="w")


update_preview()
root.mainloop()
