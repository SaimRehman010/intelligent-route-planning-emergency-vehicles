"""Command-line demonstration of automatic emergency dispatch planning."""

from city_map import create_city_map
from route_planning import plan_emergency_route
from visualize_map import draw_city


def main():
    road_graph, positions, ambulance_start, emergency, hospitals = create_city_map()
    plan = plan_emergency_route(
        road_graph, positions, ambulance_start, emergency, hospitals
    )

    print("Intelligent Emergency Route Planning")
    print(f"Ambulance location: intersection {ambulance_start}")
    print(f"Emergency location: intersection {emergency}")
    print("Traffic source: simulated; no live feed or city-matched traffic data.\n")

    if not plan["success"]:
        print(f"Dispatch warning: {plan['message']}")
        return

    response = plan["response_leg"]
    print(f"Recommended response route ({response['algorithm']}): {response['path']}")
    print(f"Estimated response time: {response['travel_time']:g} minutes")
    print(f"Route distance: {response['distance_km']:.2f} km")
    print(f"UCS verification: {'passed' if response['verified'] else 'failed'}")

    hospital_leg = plan["hospital_leg"]
    if hospital_leg:
        print(
            f"Fastest reachable hospital: intersection "
            f"{plan['recommended_hospital']}"
        )
        print(f"Hospital route from emergency: {hospital_leg['path']}")
        print(
            f"Hospital travel time: {hospital_leg['travel_time']:g} minutes; "
            f"distance: {hospital_leg['distance_km']:.2f} km"
        )
        print(
            f"Estimated full mission: {plan['mission_time']:g} minutes, "
            f"{plan['mission_distance_km']:.2f} km"
        )
        print("Hospital capacity and availability are not provided by this map.")
        full_route = response["path"] + hospital_leg["path"][1:]
    else:
        print("No hospital is reachable; capacity is not modeled.")
        full_route = response["path"]

    if plan["alternatives"]:
        alternate = plan["alternatives"][0]
        print(
            f"Alternative response route: {alternate['path']} "
            f"({alternate['travel_time']:g} min)"
        )

    draw_city(
        road_graph,
        positions,
        full_route,
        ambulance_start,
        emergency,
        hospitals,
        recommended_hospital=plan["recommended_hospital"],
        alternative_routes=[item["path"] for item in plan["alternatives"]],
    )


if __name__ == "__main__":
    main()
