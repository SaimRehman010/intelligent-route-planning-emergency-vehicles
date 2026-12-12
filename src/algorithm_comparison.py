import time

import pandas as pd

from astar import a_star_search
from bfs import breadth_first_search
from city_map import create_city_map
from ucs import uniform_cost_search


def route_for_algorithm(name, road_graph, positions, start, destination):
    """Run one algorithm for a single leg and return its path and expansions."""
    if start == destination:
        return [start], 0

    goals = [destination]
    if name == "BFS":
        route, _, expanded = breadth_first_search(road_graph, start, goals)
    elif name == "UCS / Dijkstra":
        route, _, expanded, _ = uniform_cost_search(road_graph, start, goals)
    else:
        route, _, expanded, _ = a_star_search(
            road_graph, positions, start, goals
        )
    return route, expanded


def calculate_travel_cost(road_graph, route):
    """Add the travel-time costs for the roads in a route."""
    total_cost = 0
    for index in range(len(route) - 1):
        start = route[index]
        end = route[index + 1]
        total_cost += road_graph[start][end]["travel_time"]
    return total_cost


def build_comparison_table(
    road_graph, positions, start, emergency, hospital
):
    """Compare the three algorithms over the same two-leg mission."""
    rows = []
    algorithm_names = ["BFS", "UCS / Dijkstra", "A* Search"]

    for name in algorithm_names:
        search_name = name
        if name == "A* Search":
            search_name = "A* Search"

        start_time = time.perf_counter()

        first_leg, first_expanded = route_for_algorithm(
            search_name, road_graph, positions, start, emergency
        )
        if first_leg:
            second_leg, second_expanded = route_for_algorithm(
                search_name, road_graph, positions, emergency, hospital
            )
        else:
            second_leg = []
            second_expanded = 0

        execution_ms = (time.perf_counter() - start_time) * 1000
        expanded_count = first_expanded + second_expanded

        if first_leg and second_leg:
            full_route = first_leg + second_leg[1:]
            path_text = " -> ".join(str(node) for node in full_route)
            total_cost = calculate_travel_cost(road_graph, full_route)
        else:
            path_text = "No route"
            total_cost = "N/A"

        rows.append(
            {
                "Algorithm name": name,
                "Path found": path_text,
                "Total travel cost (min)": total_cost,
                "Nodes expanded": expanded_count,
                "Execution time (ms)": round(execution_ms, 3),
            }
        )

    return pd.DataFrame(rows)


def compare_algorithms():
    """Run and print the default comparison from start to emergency to hospital."""
    road_graph, positions, start, emergency, hospitals = create_city_map()
    hospital = hospitals[-1]
    comparison_table = build_comparison_table(
        road_graph, positions, start, emergency, hospital
    )

    print(f"Start: intersection {start}")
    print(f"Emergency destination: intersection {emergency}")
    print(f"Hospital: intersection {hospital}\n")
    print(comparison_table.to_string(index=False))
    return comparison_table


if __name__ == "__main__":
    compare_algorithms()
