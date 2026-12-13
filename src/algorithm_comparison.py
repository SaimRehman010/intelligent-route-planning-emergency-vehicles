"""Repeatable BFS, UCS, and A* comparisons over identical road scenarios."""

import statistics
import time

import pandas as pd

from astar import a_star_search
from bfs import breadth_first_search
from city_map import create_city_map
from road_conditions import set_road_condition
from ucs import uniform_cost_search


def run_search(algorithm, road_graph, positions, start, goal):
    """Run one of the three shared search implementations."""
    if algorithm == "BFS":
        route, _, expanded = breadth_first_search(road_graph, start, [goal])
    elif algorithm == "UCS / Dijkstra":
        route, _, expanded, _ = uniform_cost_search(road_graph, start, [goal])
    else:
        route, _, expanded, _ = a_star_search(
            road_graph, positions, start, [goal]
        )
    return route, expanded


def route_summary(road_graph, route):
    """Calculate current travel time and distance for a found path."""
    if not route:
        return None, None

    total_time = 0
    total_distance = 0.0
    for first, second in zip(route, route[1:]):
        total_time += road_graph[first][second]["travel_time"]
        total_distance += road_graph[first][second]["distance_km"]
    return total_time, round(total_distance, 2)


def compare_one_scenario(road_graph, positions, start, goal, scenario, repeats=21):
    """Compare all algorithms using repeated median execution-time measurements."""
    rows = []

    for algorithm in ("BFS", "UCS / Dijkstra", "A* Search"):
        timings = []
        route = []
        expanded = 0

        for _ in range(max(1, repeats)):
            start_time = time.perf_counter()
            route, expanded = run_search(
                algorithm, road_graph, positions, start, goal
            )
            timings.append((time.perf_counter() - start_time) * 1000)

        total_time, distance = route_summary(road_graph, route)
        rows.append({
            "Scenario": scenario,
            "Algorithm": algorithm,
            "Path": " -> ".join(str(node) for node in route) if route else "No route",
            "Travel time (min)": total_time if route else "N/A",
            "Distance (km)": distance if route else "N/A",
            "Expanded nodes": expanded,
            "Median time (ms)": round(statistics.median(timings), 3),
        })

    return rows


def evaluate_scenarios(road_graph, positions, start, goal, repeats=21):
    """Measure normal, congested, and blocked versions of the same trip."""
    rows = []
    scenarios = [
        ("Normal (simulated)", None),
        ("Congestion on road 2-3 (simulated)", "congested"),
        ("Road 2-3 blocked", "blocked"),
    ]

    for scenario_name, condition in scenarios:
        scenario_graph = road_graph.copy()
        if condition:
            set_road_condition(scenario_graph, 2, 3, condition)
        else:
            for first, second in scenario_graph.edges:
                set_road_condition(scenario_graph, first, second, "normal")
        rows.extend(compare_one_scenario(
            scenario_graph, positions, start, goal, scenario_name, repeats
        ))

    return pd.DataFrame(rows)


def build_comparison_table(
    road_graph, positions, start, emergency, hospital, repeats=21
):
    """Keep the earlier mission comparison API for other project modules."""
    rows = []
    for algorithm in ("BFS", "UCS / Dijkstra", "A* Search"):
        timings = []
        full_route = []
        expanded_total = 0

        for _ in range(max(1, repeats)):
            before = time.perf_counter()
            first, first_expanded = run_search(
                algorithm, road_graph, positions, start, emergency
            )
            second, second_expanded = ([], 0)
            if first:
                second, second_expanded = run_search(
                    algorithm, road_graph, positions, emergency, hospital
                )
            timings.append((time.perf_counter() - before) * 1000)
            expanded_total = first_expanded + second_expanded
            full_route = first + second[1:] if first and second else []

        total_time, distance = route_summary(road_graph, full_route)
        rows.append({
            "Algorithm name": algorithm,
            "Path found": " -> ".join(str(node) for node in full_route) if full_route else "No route",
            "Total travel cost (min)": total_time if full_route else "N/A",
            "Distance (km)": distance if full_route else "N/A",
            "Nodes expanded": expanded_total,
            "Median execution time (ms)": round(statistics.median(timings), 3),
        })
    return pd.DataFrame(rows)


def demonstrate_bfs(road_graph, start, goal):
    """Return the BFS route and search details for the educational section."""
    route, visited, expanded = breadth_first_search(road_graph, start, [goal])
    total_time, distance = route_summary(road_graph, route)
    return {
        "path": route,
        "visited": visited,
        "expanded_nodes": expanded,
        "travel_time": total_time,
        "distance_km": distance,
    }


def compare_algorithms():
    """Print the repeated comparison for the project's default mission."""
    road_graph, positions, start, emergency, _ = create_city_map()
    table = evaluate_scenarios(
        road_graph, positions, start, emergency, repeats=21
    )
    print(f"Start: {start}; emergency: {emergency}; timings are medians of 21 runs.\n")
    print(table.to_string(index=False))
    return table


if __name__ == "__main__":
    compare_algorithms()
