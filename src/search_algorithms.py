from collections import deque

import networkx as nx


def bfs_route(road_graph, start, goal):
    """Find a route with the fewest roads, skipping blocked roads."""
    queue = deque([start])
    parent = {start: None}

    while queue:
        current = queue.popleft()
        if current == goal:
            break

        for neighbor in road_graph.neighbors(current):
            if road_graph[current][neighbor].get("condition", "normal") == "blocked":
                continue
            if neighbor not in parent:
                parent[neighbor] = current
                queue.append(neighbor)

    if goal not in parent:
        return []

    route = []
    current = goal
    while current is not None:
        route.append(current)
        current = parent[current]

    route.reverse()
    return route


def graph_without_blocked_roads(road_graph):
    """Return a copy of the graph with blocked roads removed."""
    usable_graph = road_graph.copy()
    blocked_roads = [
        (start, end)
        for start, end, details in usable_graph.edges(data=True)
        if details.get("condition", "normal") == "blocked"
    ]
    usable_graph.remove_edges_from(blocked_roads)
    return usable_graph


def ucs_route(road_graph, start, goal):
    """Find the lowest-travel-time route using Dijkstra's algorithm."""
    try:
        usable_graph = graph_without_blocked_roads(road_graph)
        return nx.shortest_path(
            usable_graph, start, goal, weight="travel_time", method="dijkstra"
        )
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []


def astar_route(road_graph, positions, start, goal):
    """Find a low-travel-time route using A* and a Manhattan estimate."""
    if start not in road_graph or goal not in road_graph:
        return []

    usable_graph = graph_without_blocked_roads(road_graph)
    if usable_graph.number_of_edges() == 0:
        return [start] if start == goal else []

    minimum_road_time = min(
        details["travel_time"]
        for _, _, details in usable_graph.edges(data=True)
    )

    def estimate_remaining_time(intersection, destination):
        x1, y1 = positions[intersection]
        x2, y2 = positions[destination]
        grid_steps = abs(x1 - x2) + abs(y1 - y2)
        return grid_steps * minimum_road_time

    try:
        return nx.astar_path(
            usable_graph,
            start,
            goal,
            heuristic=estimate_remaining_time,
            weight="travel_time",
        )
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []


def route_travel_time(road_graph, route):
    """Add the travel times for every road in a route."""
    total_time = 0
    for index in range(len(route) - 1):
        total_time += road_graph[route[index]][route[index + 1]]["travel_time"]
    return total_time
