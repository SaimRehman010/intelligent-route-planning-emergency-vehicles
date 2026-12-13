"""Run a real Gulberg dispatch-route demonstration from Liberty Market."""

import argparse

from astar import a_star_search, heuristic_is_admissible
from data.road_network import graph_summary, load_road_network
from data.visualize_road_network import draw_road_network
from graph_utils import graph_positions
from route_planning import route_distance
from ucs import uniform_cost_search


def main():
    """Load the cached OSM network, compare A* with UCS, and draw the route."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--start-node", type=int,
        help="OpenStreetMap node ID (default: nearest node to Liberty Market)",
    )
    parser.add_argument(
        "--destination-node", type=int,
        help="OpenStreetMap node ID (default: nearest node to Kalma Chowk)",
    )
    parser.add_argument(
        "--no-map", action="store_true", help="Print route data without opening a plot."
    )
    arguments = parser.parse_args()

    graph = load_road_network()
    positions = graph_positions(graph)
    summary = graph_summary(graph)
    start = arguments.start_node or int(graph.graph["demo_start_node"])
    destination = arguments.destination_node or int(graph.graph["demo_destination_node"])
    if start not in graph or destination not in graph:
        parser.error("Start or destination node is not in the cached OSM network.")

    route, _, expanded_nodes, astar_cost = a_star_search(
        graph, positions, start, [destination]
    )
    ucs_route, _, ucs_expanded, ucs_cost = uniform_cost_search(
        graph, start, [destination]
    )

    print("Real Gulberg emergency route demonstration")
    print(f"Map source: OpenStreetMap driving roads; OSMnx cache: local GraphML")
    print(f"Coverage center: {summary['location']}")
    print(f"Requested radius: {summary['radius_m']:.0f} m")
    print(
        "Latitude range: "
        f"{summary['latitude_bounds'][0]:.6f} to {summary['latitude_bounds'][1]:.6f}"
    )
    print(
        "Longitude range: "
        f"{summary['longitude_bounds'][0]:.6f} to {summary['longitude_bounds'][1]:.6f}"
    )
    print(f"OSM nodes: {summary['node_count']}; intersections (street_count >= 3): {summary['intersection_count']}")
    print(
        f"Directed road edges: {summary['directed_edge_count']}; "
        f"physical connections: {summary['physical_road_connection_count']}"
    )
    print(
        f"Edges with OSM speed limits: {summary['known_speed_limit_edges']}; "
        f"edges with OSMnx estimated speeds: {summary['estimated_speed_edges']}"
    )
    print(
        f"Physical connections with any tagged speed: "
        f"{summary['known_speed_limit_connections']}; "
        f"without tagged speed: {summary['estimated_speed_connections']}"
    )
    print(f"Ambulance start: {graph.graph.get('demo_start_place')} (node {start})")
    print(f"Emergency demo destination: {graph.graph.get('demo_destination_place')} (node {destination})")
    print("Traffic: no live traffic feed; route uses free-flow estimates from OSM speeds.")

    if not route:
        print("No directed driving route is available between these nodes.")
        return

    print(f"A* heuristic admissible: {heuristic_is_admissible(graph, positions)}")
    print(f"A* route: {route}")
    print(f"A* estimated free-flow travel time: {astar_cost:.2f} minutes")
    print(f"A* road distance: {route_distance(graph, route):.2f} km")
    print(f"A* expanded nodes: {expanded_nodes}")
    print(f"UCS route cost: {ucs_cost:.2f} minutes; expanded nodes: {ucs_expanded}")
    print(f"A* and UCS costs match: {astar_cost == ucs_cost}")

    if not arguments.no_map:
        draw_road_network(graph, route, start, destination)


if __name__ == "__main__":
    main()
