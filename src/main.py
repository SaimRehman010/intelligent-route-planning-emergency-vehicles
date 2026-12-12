from city_map import create_city_map
from search_algorithms import astar_route, bfs_route, route_travel_time, ucs_route
from visualize_map import draw_city


def show_route(name, road_graph, route):
    if route:
        travel_time = route_travel_time(road_graph, route)
        print(f"{name}: {route}")
        print(f"  Estimated travel time: {travel_time} minutes")
    else:
        print(f"{name}: no route found")


def main():
    road_graph, positions, ambulance_start, accident_location, hospitals = (
        create_city_map()
    )

    print("Intelligent Route Planning for Emergency Vehicles")
    print(f"Ambulance starts at intersection {ambulance_start}.")
    print(f"Accident is at intersection {accident_location}.")
    print(f"Hospitals are at intersections {hospitals}.\n")

    bfs_path = bfs_route(road_graph, ambulance_start, accident_location)
    ucs_path = ucs_route(road_graph, ambulance_start, accident_location)
    astar_path = astar_route(
        road_graph, positions, ambulance_start, accident_location
    )

    show_route("BFS (fewest roads)", road_graph, bfs_path)
    show_route("UCS / Dijkstra (lowest travel time)", road_graph, ucs_path)
    show_route("A* (lowest travel time estimate)", road_graph, astar_path)

    draw_city(
        road_graph,
        positions,
        astar_path,
        ambulance_start,
        accident_location,
        hospitals,
    )


if __name__ == "__main__":
    main()
