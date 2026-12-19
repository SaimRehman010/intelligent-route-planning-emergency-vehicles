"""Change a road condition in a NetworkX road graph for simple scenarios."""


CONGESTION_MULTIPLIER = 1.5


def set_road_condition(road_graph, start, end, condition,
                       congestion_multiplier=CONGESTION_MULTIPLIER):
    """Set normal, congested, or blocked on the directed road segment."""
    condition = condition.strip().lower()
    if condition not in {"normal", "congested", "blocked"}:
        raise ValueError("Condition must be normal, congested, or blocked.")
    if not road_graph.has_edge(start, end):
        raise ValueError(f"No directed road exists from {start} to {end}.")
    if congestion_multiplier < 1:
        raise ValueError("Congestion multiplier must be at least 1.")

    edges = road_graph.get_edge_data(start, end)
    roads = edges.values() if road_graph.is_multigraph() else (edges,)
    for road in roads:
        normal_time = float(road.get("normal_travel_time", road["travel_time"]))
        road["condition"] = condition
        road["traffic_multiplier"] = congestion_multiplier if condition == "congested" else 1.0
        road["travel_time"] = (
            normal_time * congestion_multiplier if condition == "congested" else normal_time
        )
