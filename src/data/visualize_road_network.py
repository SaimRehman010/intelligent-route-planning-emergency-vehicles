"""Draw OSM roads and an emergency route using actual node coordinates."""

import math
from pathlib import Path

import matplotlib.pyplot as plt
from shapely import wkt

from graph_utils import best_open_edge


def _edge_coordinates(graph, start, end, edge_data):
    """Use OSM road geometry, or endpoints when the geometry tag is absent."""
    geometry = edge_data.get("geometry")
    if isinstance(geometry, str):
        try:
            geometry = wkt.loads(geometry)
        except Exception:
            geometry = None
    if geometry is not None and hasattr(geometry, "coords"):
        coordinates = list(geometry.coords)
        start_point = (float(graph.nodes[start]["x"]), float(graph.nodes[start]["y"]))
        end_point = (float(graph.nodes[end]["x"]), float(graph.nodes[end]["y"]))
        first_distance = (coordinates[0][0] - start_point[0]) ** 2 + (coordinates[0][1] - start_point[1]) ** 2
        last_distance = (coordinates[-1][0] - end_point[0]) ** 2 + (coordinates[-1][1] - end_point[1]) ** 2
        if first_distance > last_distance:
            coordinates.reverse()
        return coordinates
    return [
        (float(graph.nodes[start]["x"]), float(graph.nodes[start]["y"])),
        (float(graph.nodes[end]["x"]), float(graph.nodes[end]["y"])),
    ]


def draw_road_network(graph, response_route=None, start=None, emergency=None,
                      hospital_route=None, hospitals=None, selected_hospital=None,
                      save_path=None, show=True):
    """Draw OSM roads and both A* legs with their actual road geometry."""
    response_route = response_route or []
    hospital_route = hospital_route or []
    hospitals = hospitals or []
    figure, axis = plt.subplots(figsize=(12, 10), facecolor="white")

    for first, second, _, data in graph.edges(keys=True, data=True):
        coordinates = _edge_coordinates(graph, first, second, data)
        longitudes, latitudes = zip(*coordinates)
        axis.plot(longitudes, latitudes, color="#aebbc6", linewidth=0.8, zorder=1)

    node_longitudes = [float(data["x"]) for _, data in graph.nodes(data=True)]
    node_latitudes = [float(data["y"]) for _, data in graph.nodes(data=True)]
    axis.scatter(
        node_longitudes, node_latitudes, s=6, color="#536b7c",
        label="OpenStreetMap intersections/nodes", zorder=2,
    )

    for route, color, label in (
        (response_route, "#0868ac", "Ambulance to incident (A*)"),
        (hospital_route, "#198754", "Incident to selected hospital (A*)"),
    ):
        for first, second in zip(route, route[1:]):
            data = best_open_edge(graph, first, second)
            if data is None:
                continue
            coordinates = _edge_coordinates(graph, first, second, data)
            longitudes, latitudes = zip(*coordinates)
            axis.plot(
                longitudes, latitudes, color=color, linewidth=3.2,
                solid_capstyle="round", zorder=4,
            )
        if len(route) > 1:
            axis.plot([], [], color=color, linewidth=3.2, label=label)

    if start in graph:
        point = graph.nodes[start]
        axis.scatter(
            [float(point["x"])], [float(point["y"])], s=115,
            marker="s", color="#1774bd", edgecolor="white", linewidth=1.2,
            label="Ambulance start", zorder=6,
        )
    if emergency in graph:
        point = graph.nodes[emergency]
        axis.scatter(
            [float(point["x"])], [float(point["y"])], s=175,
            marker="*", color="#d63f45", edgecolor="white", linewidth=1.0,
            label="Emergency incident", zorder=7,
        )

    for hospital in hospitals:
        access_node = hospital.get("access_node")
        if access_node not in graph:
            continue
        point = graph.nodes[access_node]
        is_selected = hospital.get("id") == (selected_hospital or {}).get("id")
        axis.scatter(
            [float(point["x"])], [float(point["y"])], s=135 if is_selected else 90,
            marker="s", color="#198754" if is_selected else "#7b9b89",
            edgecolor="white", linewidth=1.2,
            label="Selected hospital road access" if is_selected else "Hospital road access",
            zorder=7 if is_selected else 5,
        )

    center_latitude = sum(node_latitudes) / len(node_latitudes)
    axis.set_aspect(math.cos(math.radians(center_latitude)))
    axis.set_xlabel("Longitude")
    axis.set_ylabel("Latitude")
    axis.set_title("Gulberg, Lahore — A* emergency and hospital routes")
    axis.grid(color="#e8edf1", linewidth=0.5, alpha=0.8)
    axis.legend(loc="upper left", frameon=True, fontsize=8)
    figure.text(
        0.5, 0.015,
        "Map data: OpenStreetMap contributors (ODbL 1.0)",
        ha="center", fontsize=8, color="#607383",
    )
    figure.tight_layout()

    if save_path is not None:
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(save_path, dpi=180, bbox_inches="tight")
    if show:
        plt.show()
    return figure, axis
