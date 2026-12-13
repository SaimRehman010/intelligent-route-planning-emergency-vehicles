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
        return list(geometry.coords)
    return [
        (float(graph.nodes[start]["x"]), float(graph.nodes[start]["y"])),
        (float(graph.nodes[end]["x"]), float(graph.nodes[end]["y"])),
    ]


def draw_road_network(graph, route=None, start=None, destination=None,
                      save_path=None, show=True):
    """Draw real OSM road geometry, intersections, markers, and route."""
    route = route or []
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

    for first, second in zip(route, route[1:]):
        data = best_open_edge(graph, first, second)
        if data is None:
            continue
        coordinates = _edge_coordinates(graph, first, second, data)
        longitudes, latitudes = zip(*coordinates)
        axis.plot(
            longitudes, latitudes, color="#0868ac", linewidth=3.2,
            solid_capstyle="round", zorder=4,
        )
    if len(route) > 1:
        axis.plot([], [], color="#0868ac", linewidth=3.2, label="A* recommended route")

    if start in graph:
        point = graph.nodes[start]
        axis.scatter(
            [float(point["x"])], [float(point["y"])], s=115,
            marker="s", color="#1774bd", edgecolor="white", linewidth=1.2,
            label="Ambulance start", zorder=6,
        )
    if destination in graph:
        point = graph.nodes[destination]
        axis.scatter(
            [float(point["x"])], [float(point["y"])], s=175,
            marker="*", color="#d63f45", edgecolor="white", linewidth=1.0,
            label="Emergency destination", zorder=7,
        )

    center_latitude = sum(node_latitudes) / len(node_latitudes)
    axis.set_aspect(math.cos(math.radians(center_latitude)))
    axis.set_xlabel("Longitude")
    axis.set_ylabel("Latitude")
    axis.set_title("Gulberg, Lahore - OpenStreetMap driving network")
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
