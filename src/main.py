"""Run A* from an ambulance start to an incident and a reachable hospital."""

import argparse

from data.places import load_hospitals
from data.road_network import load_road_network
from data.visualize_road_network import draw_road_network
from graph_utils import graph_positions
from route_planning import plan_emergency_route, plan_leg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-node", type=int, help="OSM ambulance start node")
    parser.add_argument("--incident-node", type=int, help="OSM emergency node")
    parser.add_argument("--hospital-id", help="Optional exact OSM hospital ID")
    parser.add_argument("--no-map", action="store_true", help="Do not open the map window")
    args = parser.parse_args()

    graph = load_road_network()
    positions = graph_positions(graph)
    start = args.start_node or int(graph.graph["demo_start_node"])
    incident = args.incident_node or int(graph.graph["demo_destination_node"])
    if start not in graph or incident not in graph:
        parser.error("The start or incident node is outside the cached road graph.")

    hospitals = load_hospitals(graph)
    plan = plan_emergency_route(graph, positions, start, incident, hospitals)
    response = plan["response_leg"]
    if not plan["success"]:
        print("No open A* route is available from the ambulance to the incident.")
        return

    selected = next(
        (item for item in plan["hospital_options"]
         if item["hospital"]["id"] == args.hospital_id),
        None,
    ) if args.hospital_id else plan["hospital_leg"]
    if args.hospital_id and selected is None:
        parser.error("The requested hospital is not reachable from the incident.")

    hospital_route = None
    if selected:
        hospital_route = plan_leg(
            graph, positions, incident, selected["hospital"]["access_node"]
        )

    print("Gulberg emergency route — A* travel-time planning")
    print(f"Ambulance node: {start}")
    print(f"Incident node: {incident}")
    print(f"Ambulance → incident: {response['distance_km']:.2f} km, "
          f"{response['travel_time']:.2f} min")
    if selected:
        facility = selected["hospital"]
        print(f"Selected hospital: {facility['name']} ({facility['id']})")
        print(f"Hospital access node: {facility['access_node']}")
        print(f"Incident → hospital: {hospital_route['distance_km']:.2f} km, "
              f"{hospital_route['travel_time']:.2f} min")
    else:
        print("No hospital is reachable from this incident location.")
    print("Road times use OSM/OSMnx estimates; no live traffic feed is configured.")

    if not args.no_map:
        draw_road_network(
            graph,
            response_route=response["path"],
            start=start,
            emergency=incident,
            hospital_route=hospital_route["path"] if hospital_route else [],
            hospitals=hospitals,
            selected_hospital=selected["hospital"] if selected else None,
        )


if __name__ == "__main__":
    main()
