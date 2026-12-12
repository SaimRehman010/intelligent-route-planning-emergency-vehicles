from astar import a_star_search
from city_map import create_city_map, display_city_map


def set_road_condition(road_graph, start, end, condition):
    """Set a road to normal, congested, or blocked."""
    condition = condition.lower()
    allowed_conditions = ["normal", "congested", "blocked"]

    if condition not in allowed_conditions:
        raise ValueError("Condition must be normal, congested, or blocked.")
    if not road_graph.has_edge(start, end):
        raise ValueError(f"There is no road between intersections {start} and {end}.")

    road = road_graph[start][end]
    normal_time = road["normal_travel_time"]
    road["condition"] = condition

    if condition == "normal":
        road["travel_time"] = normal_time
    elif condition == "congested":
        road["travel_time"] = normal_time * 2
    else:
        # The original cost is retained so the road can be reopened later.
        road["travel_time"] = normal_time


def show_current_route(road_graph, positions, emergency, hospitals, show_map=True):
    """Recalculate and print the best route under current road conditions."""
    route, visited, expanded, total_time = a_star_search(
        road_graph, positions, emergency, hospitals
    )

    if route:
        print(f"Route: {route}")
        print(f"Hospital: intersection {route[-1]}")
        print(f"Estimated travel time: {total_time} minutes")
    else:
        print("No route to a hospital is currently available.")

    if show_map:
        display_city_map(road_graph, route)

    return route


def main():
    road_graph, positions, _, emergency, hospitals = create_city_map()

    print("Dynamic emergency route planning")
    print("Road conditions: normal, congested, or blocked.")
    print("Enter: start_intersection end_intersection condition")
    print("Example: 13 14 congested")
    print("Enter q to quit.\n")

    print("Initial route:")
    show_current_route(road_graph, positions, emergency, hospitals)

    while True:
        user_input = input("Change a road (or q to quit): ").strip()
        if user_input.lower() == "q":
            break

        parts = user_input.split()
        if len(parts) != 3:
            print("Enter two intersection numbers and a condition, for example: 13 14 blocked")
            continue

        try:
            start = int(parts[0])
            end = int(parts[1])
            set_road_condition(road_graph, start, end, parts[2])
        except ValueError as error:
            print(f"Could not change road: {error}")
            continue

        print(f"\nUpdated road {start}-{end} to {parts[2].lower()}.")
        print("Recalculating route:")
        show_current_route(road_graph, positions, emergency, hospitals)


if __name__ == "__main__":
    main()
