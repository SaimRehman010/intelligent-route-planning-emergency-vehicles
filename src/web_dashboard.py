"""FastAPI backend for the real Gulberg emergency dispatch dashboard."""

import statistics
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import osmnx as ox
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from astar import a_star_search
from bfs import breadth_first_search
from data.historical_traffic import summarize_historical_traffic
from data.places import load_hospitals
from data.road_network import graph_summary, load_road_network
from data.traffic_prediction import METRICS_PATH
from dataset_loader import load_lahore_traffic_data
from graph_utils import best_open_edge, graph_positions
from route_planning import (
    alternative_routes,
    fastest_reachable_hospital,
    plan_leg,
    route_distance,
    route_time,
)
from services.traffic_service import real_time_status
from ucs import uniform_cost_search
from data.visualize_road_network import _edge_coordinates


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_FOLDER = PROJECT_ROOT / "src" / "web"
MAX_SNAP_DISTANCE_METERS = 500


class MapPoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DispatchRequest(BaseModel):
    start_node: int
    emergency_node: int
    hospital_id: str | None = None


def _feature_collection(graph):
    """Build a cached GeoJSON road layer with one feature per physical link."""
    features = []
    seen = set()
    for start, end, _key, data in graph.edges(keys=True, data=True):
        osm_ids = data.get("osmid", "unknown")
        if not isinstance(osm_ids, (list, tuple, set)):
            osm_ids = [osm_ids]
        signature = (frozenset((start, end)), tuple(sorted(str(value) for value in osm_ids)))
        if signature in seen:
            continue
        seen.add(signature)

        coordinates = _edge_coordinates(graph, start, end, data)
        name = data.get("name", "Unnamed OSM road")
        if isinstance(name, (list, tuple, set)):
            name = ", ".join(str(item) for item in name)
        highway = data.get("highway", "unknown")
        if isinstance(highway, (list, tuple, set)):
            highway = ", ".join(str(item) for item in highway)
        maxspeed = data.get("maxspeed")
        if isinstance(maxspeed, (list, tuple, set)):
            maxspeed = ", ".join(str(item) for item in maxspeed)

        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coordinates},
            "properties": {
                "name": str(name),
                "highway": str(highway),
                "distance_m": float(data.get("distance_m", data.get("length", 0))),
                "speed_kph": float(data.get("speed_kph", 0)),
                "speed_source": str(data.get("speed_source", "unknown")),
                "maxspeed_tag": str(maxspeed or "not tagged"),
                "oneway": str(data.get("oneway_restriction", "unknown")),
                "free_flow_time_min": float(data.get("normal_travel_time", 0)),
                "traffic_status": "unavailable",
                "traffic_source": "no road-level observation mapped",
            },
        })
    for node, data in graph.nodes(data=True):
        if int(data.get("street_count", 0)) < 3:
            continue
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [float(data["x"]), float(data["y"])],
            },
            "properties": {
                "feature_type": "intersection",
                "node_id": int(node),
                "street_count": int(data.get("street_count", 0)),
            },
        })
    return {"type": "FeatureCollection", "features": features}


def _path_coordinates(graph, path):
    """Convert a directed node path to Leaflet's [latitude, longitude] points."""
    coordinates = []
    for first, second in zip(path, path[1:]):
        edge = best_open_edge(graph, first, second)
        if edge is None:
            return []
        segment = _edge_coordinates(graph, first, second, edge)
        points = [[float(latitude), float(longitude)] for longitude, latitude in segment]
        if coordinates and points and coordinates[-1] == points[0]:
            coordinates.extend(points[1:])
        else:
            coordinates.extend(points)
    if len(path) == 1 and path[0] in graph:
        node = graph.nodes[path[0]]
        coordinates = [[float(node["y"]), float(node["x"])]]
    return coordinates


def _hospital_payload(hospital):
    return {
        "id": hospital["id"],
        "name": hospital["name"],
        "latitude": hospital["latitude"],
        "longitude": hospital["longitude"],
        "access_node": hospital["access_node"],
        "access_latitude": hospital["access_latitude"],
        "access_longitude": hospital["access_longitude"],
        "snap_distance_m": hospital["snap_distance_m"],
        "source": hospital["place_source"],
        "osm_url": hospital.get("osm_url"),
        "availability": hospital["availability"],
        "capacity": hospital["capacity"],
    }


def _route_summary(graph, route, expanded=0, verified=False):
    return {
        "path": [int(node) for node in route],
        "coordinates": _path_coordinates(graph, route),
        "distance_km": route_distance(graph, route) if route else None,
        "travel_time_min": route_time(graph, route) if route else None,
        "expanded_nodes": int(expanded),
        "ucs_verified": bool(verified),
    }


def _algorithm_comparison(graph, positions, start, goal, repeats=7):
    """Measure the shared searches on the real OSM graph and one identical trip."""
    rows = []
    algorithms = ["BFS", "UCS / Dijkstra", "A* Search"]
    for algorithm in algorithms:
        timings = []
        route = []
        expanded = 0
        for _ in range(repeats):
            before = time.perf_counter()
            if algorithm == "BFS":
                route, _, expanded = breadth_first_search(graph, start, [goal])
            elif algorithm == "UCS / Dijkstra":
                route, _, expanded, _ = uniform_cost_search(graph, start, [goal])
            else:
                route, _, expanded, _ = a_star_search(graph, positions, start, [goal])
            timings.append((time.perf_counter() - before) * 1000)
        rows.append({
            "algorithm": algorithm,
            "path_found": bool(route),
            "travel_time_min": route_time(graph, route) if route else None,
            "distance_km": route_distance(graph, route) if route else None,
            "expanded_nodes": int(expanded),
            "median_ms": round(statistics.median(timings), 3),
        })
    return rows


def create_app(graph=None, hospitals=None):
    """Create the dashboard app; graph/hospital parameters help offline tests."""

    @asynccontextmanager
    async def lifespan(application):
        if application.state.graph is None:
            application.state.graph = load_road_network()
        if application.state.hospitals is None:
            application.state.hospitals = load_hospitals(application.state.graph)
        application.state.positions = graph_positions(application.state.graph)
        application.state.network_geojson = _feature_collection(application.state.graph)
        application.state.current_dispatch = None
        application.state.analytics_cache = None
        yield

    application = FastAPI(
        title="Gulberg Emergency Dispatch Dashboard",
        version="1.0.0",
        description="Local dashboard using the cached OpenStreetMap Gulberg drive graph.",
        lifespan=lifespan,
    )
    application.state.graph = graph
    application.state.hospitals = hospitals
    application.mount("/static", StaticFiles(directory=WEB_FOLDER / "static"), name="static")

    @application.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(WEB_FOLDER / "index.html")

    @application.get("/api/health")
    def health():
        road_graph = application.state.graph
        summary = graph_summary(road_graph)
        start_node = int(road_graph.graph["demo_start_node"])
        emergency_node = int(road_graph.graph["demo_destination_node"])
        start_point = road_graph.nodes[start_node]
        emergency_point = road_graph.nodes[emergency_node]
        return {
            "status": "ok",
            "map_loaded": True,
            "graph_nodes": summary["node_count"],
            "intersections": summary["intersection_count"],
            "road_segments": summary["physical_road_connection_count"],
            "default_start_node": start_node,
            "default_start_latitude": float(start_point["y"]),
            "default_start_longitude": float(start_point["x"]),
            "default_emergency_node": emergency_node,
            "default_emergency_latitude": float(emergency_point["y"]),
            "default_emergency_longitude": float(emergency_point["x"]),
            "traffic_source": "OSM free-flow estimate; current traffic unavailable",
            "last_traffic_observation": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    @application.get("/api/map/network")
    def map_network():
        return application.state.network_geojson

    @application.post("/api/map/snap")
    def snap_point(point: MapPoint):
        road_graph = application.state.graph
        node = ox.distance.nearest_nodes(
            road_graph, X=point.longitude, Y=point.latitude
        )
        node_data = road_graph.nodes[node]
        distance = float(ox.distance.great_circle(
            point.latitude,
            point.longitude,
            float(node_data["y"]),
            float(node_data["x"]),
        ))
        if distance > MAX_SNAP_DISTANCE_METERS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"That point is {distance:.0f} m from the road graph. "
                    "Choose a road within the mapped Gulberg area."
                ),
            )
        return {
            "node": int(node),
            "latitude": float(node_data["y"]),
            "longitude": float(node_data["x"]),
            "snap_distance_m": round(distance, 1),
        }

    @application.get("/api/hospitals")
    def hospitals_endpoint():
        return {
            "source": "OpenStreetMap via Nominatim",
            "availability_source": None,
            "hospitals": [
                _hospital_payload(item) for item in application.state.hospitals
            ],
            "note": "Facility capacity and current availability are not provided.",
        }

    @application.get("/api/traffic")
    def traffic_status():
        live = real_time_status()
        return {
            "current_source": "unavailable",
            "current_label": "No live traffic feed",
            "map_road_statuses": "unknown",
            "road_level_observations": 0,
            "congested_roads_known": 0,
            "blocked_roads_known": 0,
            "last_update": None,
            "sources": {
                "osm_free_flow": {
                    "available": True,
                    "source": "OpenStreetMap road speeds and OSMnx speed estimates",
                    "is_live": False,
                },
                "historical": {
                    "available": True,
                    "source": "HaajraMumtaz/LahoreTrafficData",
                    "scope": "zone-pair records; no verified road-edge mapping",
                    "is_live": False,
                },
                "ml_prediction": {
                    "available": (PROJECT_ROOT / "models" / "historical_traffic_congestion.joblib").exists(),
                    "scope": "historical congestion multiplier; not a live observation",
                    "is_live": False,
                },
                "real_time": live,
                "simulated": {
                    "available": False,
                    "scope": "tests only; no simulated values are drawn as actual traffic",
                    "is_live": False,
                },
            },
        }

    def dispatch(request: DispatchRequest, recalculating=False):
        road_graph = application.state.graph
        positions = application.state.positions
        hospitals_list = application.state.hospitals
        if request.start_node not in road_graph or request.emergency_node not in road_graph:
            raise HTTPException(status_code=400, detail="Start or emergency intersection is not on the cached map.")

        response_leg = plan_leg(
            road_graph, positions, request.start_node, request.emergency_node
        )
        if not response_leg["path"]:
            application.state.current_dispatch = None
            return {
                "success": False,
                "message": response_leg["message"],
                "route_changed": None,
                "response_route": None,
                "recommended_hospital": None,
                "hospital_route": None,
                "hospital_options": [],
                "alternatives": [],
            }

        options = fastest_reachable_hospital(
            road_graph,
            positions,
            request.emergency_node,
            [item["access_node"] for item in hospitals_list],
        )
        hospital_by_node = {item["access_node"]: item for item in hospitals_list}
        for option in options:
            option["facility"] = hospital_by_node[option["hospital"]]

        recommended = options[0] if options else None
        selected = recommended
        if request.hospital_id and request.hospital_id != "auto":
            selected = next(
                (option for option in options if option["facility"]["id"] == request.hospital_id),
                None,
            )
            if selected is None:
                raise HTTPException(
                    status_code=400,
                    detail="That hospital is not reachable from the emergency location.",
                )

        alternatives = alternative_routes(
            road_graph,
            positions,
            request.start_node,
            request.emergency_node,
            response_leg["path"],
            limit=2,
        )
        alt_payload = []
        for item in alternatives:
            alt_payload.append({
                "coordinates": _path_coordinates(road_graph, item["path"]),
                "distance_km": item["distance_km"],
                "travel_time_min": item["travel_time"],
                "path": [int(node) for node in item["path"]],
            })

        old_route = application.state.current_dispatch
        old_key = tuple(old_route["response_route"]["path"]) if old_route else None
        current_key = tuple(response_leg["path"])
        route_changed = old_key != current_key if recalculating and old_key is not None else None
        arrival = datetime.now(timezone.utc) + timedelta(minutes=response_leg["travel_time"])
        chosen_facility = selected["facility"] if selected else None
        hospital_route = None
        if selected:
            hospital_route = _route_summary(
                road_graph,
                selected["path"],
                selected["expanded_nodes"],
                selected["verified"],
            )
            hospital_route["hospital"] = _hospital_payload(chosen_facility)

        result = {
            "success": True,
            "message": "Route calculated and verified with UCS. Traffic uses free-flow estimates; current congestion is unavailable.",
            "algorithm": response_leg["algorithm"],
            "response_route": _route_summary(
                road_graph,
                response_leg["path"],
                response_leg["expanded_nodes"],
                response_leg["verified"],
            ),
            "estimated_arrival_at": arrival.isoformat(),
            "ambulance_node": int(request.start_node),
            "emergency_node": int(request.emergency_node),
            "recommended_hospital": _hospital_payload(recommended["facility"]) if recommended else None,
            "selected_hospital": _hospital_payload(chosen_facility) if chosen_facility else None,
            "hospital_route": hospital_route,
            "hospital_options": [
                {
                    "hospital": _hospital_payload(option["facility"]),
                    "travel_time_min": option["travel_time"],
                    "distance_km": option["distance_km"],
                }
                for option in options
            ],
            "alternatives": alt_payload,
            "route_changed": route_changed,
            "traffic_source": "free-flow OSM speed estimate; no live road observations",
        }
        application.state.current_dispatch = result
        return result

    @application.post("/api/dispatch")
    def dispatch_endpoint(request: DispatchRequest):
        return dispatch(request)

    @application.post("/api/route/recalculate")
    def recalculate_endpoint(request: DispatchRequest):
        return dispatch(request, recalculating=True)

    @application.get("/api/analytics")
    def analytics():
        if application.state.analytics_cache is not None:
            return application.state.analytics_cache
        road_graph = application.state.graph
        start = int(road_graph.graph["demo_start_node"])
        emergency = int(road_graph.graph["demo_destination_node"])
        result = {
            "scenario": {
                "label": "Default real OSM map trip; current free-flow edge costs",
                "start_node": start,
                "emergency_node": emergency,
                "timing_repeats": 7,
            },
            "algorithms": _algorithm_comparison(
                road_graph, application.state.positions, start, emergency
            ),
            "historical": None,
            "model_metrics": None,
        }
        try:
            historical_data = load_lahore_traffic_data()
            summary = summarize_historical_traffic(historical_data)
            result["historical"] = {
                "source": "HaajraMumtaz/LahoreTrafficData",
                "zone_id": 9,
                "zone_name": "Central Gulberg",
                "records": summary["records"],
                "dataset_records": summary["dataset_records"],
                "share_percent": summary["share_percent"],
                "time_slots": [
                    {
                        "name": str(row["time_slot"]),
                        "records": int(row["records"]),
                        "median_multiplier": float(row["median_congestion_multiplier"]),
                        "median_estimated_minutes": float(row["median_estimated_travel_time_min"]),
                    }
                    for row in summary["time_slot"].reset_index().to_dict("records")
                ],
                "weekday_weekend": [
                    {
                        "name": str(index),
                        "records": int(row["records"]),
                        "median_multiplier": float(row["median_congestion_multiplier"]),
                        "median_estimated_minutes": float(row["median_estimated_travel_time_min"]),
                    }
                    for index, row in summary["weekday_vs_weekend"].iterrows()
                ],
                "note": "Historical zone-pair estimates, not current traffic or road-level observations.",
            }
        except Exception as error:
            result["historical"] = {
                "available": False,
                "note": "Historical dataset could not be loaded.",
                "error": str(error),
            }

        if METRICS_PATH.exists():
            import json
            try:
                result["model_metrics"] = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                result["model_metrics"] = None
        if result["model_metrics"] is None:
            result["model_metrics"] = {
                "available": False,
                "note": "Run src/data/traffic_prediction.py to create a local historical model report.",
            }
        application.state.analytics_cache = result
        return result

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web_dashboard:app", host="127.0.0.1", port=8000, reload=False)
