"""Compatibility helpers that reuse the project's single search implementations."""

from astar import a_star_search
from bfs import breadth_first_search
from ucs import uniform_cost_search


def bfs_route(road_graph, start, goal):
    """Return a fewest-edges route using the dedicated BFS implementation."""
    route, _, _ = breadth_first_search(road_graph, start, [goal])
    return route


def ucs_route(road_graph, start, goal):
    """Return a minimum-travel-time route using the dedicated UCS implementation."""
    route, _, _, _ = uniform_cost_search(road_graph, start, [goal])
    return route


def astar_route(road_graph, positions, start, goal):
    """Return an A* route using the dedicated implementation and heuristic."""
    route, _, _, _ = a_star_search(road_graph, positions, start, [goal])
    return route


def route_travel_time(road_graph, route):
    """Add the current travel-time costs of the roads in a route."""
    if not route:
        return None

    total_time = 0
    for index in range(len(route) - 1):
        total_time += road_graph[route[index]][route[index + 1]]["travel_time"]
    return total_time
