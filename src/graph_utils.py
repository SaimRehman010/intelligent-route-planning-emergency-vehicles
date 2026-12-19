"""Small helpers for directed graphs with optional parallel road edges."""


def best_open_edge(road_graph, start, end, weight="travel_time"):
    """Choose the lowest-cost unblocked edge between two adjacent nodes."""
    edge_data = road_graph.get_edge_data(start, end)
    if edge_data is None:
        return None
    options = edge_data.values() if road_graph.is_multigraph() else (edge_data,)
    best = None
    best_cost = float("inf")
    for data in options:
        if data.get("condition", "normal") == "blocked" or data.get("blocked", False):
            continue
        cost = float(data.get(weight, float("inf")))
        if cost < best_cost:
            best = data
            best_cost = cost
    return best


def iter_edges(road_graph):
    """Yield every edge instance, including keys for a MultiGraph."""
    if road_graph.is_multigraph():
        yield from road_graph.edges(keys=True, data=True)
    else:
        for start, end, data in road_graph.edges(data=True):
            yield start, end, None, data


def outgoing_neighbors(road_graph, node):
    """Return nodes reachable by following edge direction."""
    if road_graph.is_directed():
        return road_graph.successors(node)
    return road_graph.neighbors(node)


def graph_positions(road_graph):
    """Make a longitude/latitude position dictionary from OSM node data."""
    return {
        node: (float(data["x"]), float(data["y"]))
        for node, data in road_graph.nodes(data=True)
        if "x" in data and "y" in data
    }
