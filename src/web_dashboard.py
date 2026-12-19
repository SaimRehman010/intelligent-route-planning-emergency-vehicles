"""FastAPI backend for the real Gulberg emergency dispatch dashboard."""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import osmnx as ox
from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from data.places import load_hospitals
from data.road_network import graph_summary, load_road_network
from graph_utils import best_open_edge, graph_positions
from route_planning import plan_emergency_route, plan_leg, route_distance, route_time
from services.traffic_providers import JsonTrafficFeedProvider, apply_live_observations
from services.traffic_service import real_time_status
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
                "traffic_status": str(data.get("condition", "normal"))
                if data.get("traffic_source") else "unavailable",
                "traffic_source": str(data.get("traffic_source", "no road-level observation mapped")),
                "traffic_observed_at": data.get("traffic_observed_at"),
                "traffic_speed_kph": data.get("observed_speed_kph"),
                "traffic_incident": data.get("traffic_incident"),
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


def _route_summary(graph, route, expanded=0):
    return {
        "path": [int(node) for node in route],
        "coordinates": _path_coordinates(graph, route),
        "start_node": int(route[0]) if route else None,
        "destination_node": int(route[-1]) if route else None,
        "distance_km": route_distance(graph, route) if route else None,
        "travel_time_min": route_time(graph, route) if route else None,
        "expanded_nodes": int(expanded),
    }


def create_app(graph=None, hospitals=None, traffic_provider=None):
    """Create the dashboard app; graph/hospital parameters help offline tests."""

    @asynccontextmanager
    async def lifespan(application):
        if application.state.graph is None:
            application.state.graph = load_road_network()
        if application.state.hospitals is None:
            application.state.hospitals = load_hospitals(application.state.graph)
        application.state.positions = graph_positions(application.state.graph)
        application.state.network_geojson = _feature_collection(application.state.graph)
        application.state.network_geojson_json = json.dumps(
            application.state.network_geojson, separators=(",", ":")
        ).encode("utf-8")
        application.state.graph_summary = graph_summary(application.state.graph)
        application.state.current_dispatch = None
        application.state.current_dispatch_request = None
        application.state.traffic_provider = application.state.traffic_provider or JsonTrafficFeedProvider()
        application.state.traffic_summary = {
            "source": None,
            "observed_at": None,
            "observation_count": 0,
            "mapped_edge_count": 0,
            "skipped_osm_way_ids": [],
            "condition_counts": {name: 0 for name in ("normal", "congested", "heavy", "blocked")},
            "incidents": [],
            "changed": False,
        }
        if application.state.traffic_provider.configured:
            refresh_traffic_graph()
        yield

    application = FastAPI(
        title="Gulberg Emergency Dispatch Dashboard",
        version="1.0.0",
        description="Local dashboard using the cached OpenStreetMap Gulberg drive graph.",
        lifespan=lifespan,
    )
    # Compress the multi-megabyte OSM GeoJSON response on the wire.
    application.add_middleware(GZipMiddleware, minimum_size=1000)
    application.state.graph = graph
    application.state.hospitals = hospitals
    application.state.traffic_provider = traffic_provider
    application.mount("/static", StaticFiles(directory=WEB_FOLDER / "static"), name="static")

    def refresh_traffic_graph(force=False):
        """Fetch through the provider cache and apply only exact OSM way matches."""
        provider = application.state.traffic_provider
        feed = provider.fetch(force=force)
        if feed is None:
            if provider.configured and application.state.traffic_summary.get("mapped_edge_count", 0):
                cleared = apply_live_observations(
                    application.state.graph,
                    {"source": "traffic feed unavailable", "observations": []},
                )
                cleared["changed"] = True
                application.state.traffic_summary = cleared
                application.state.network_geojson = _feature_collection(application.state.graph)
                application.state.network_geojson_json = json.dumps(
                    application.state.network_geojson, separators=(",", ":")
                ).encode("utf-8")
                cleared["map_updated"] = True
            else:
                application.state.traffic_summary["map_updated"] = False
            return application.state.traffic_summary

        previous_observation = application.state.traffic_summary.get("observed_at")
        summary = apply_live_observations(application.state.graph, feed)
        summary["provider"] = provider.source_name
        summary["map_updated"] = bool(
            summary.get("changed") or summary.get("observed_at") != previous_observation
        )
        application.state.traffic_summary = summary
        if summary["map_updated"]:
            application.state.network_geojson = _feature_collection(application.state.graph)
            application.state.network_geojson_json = json.dumps(
                application.state.network_geojson, separators=(",", ":")
            ).encode("utf-8")
        return summary

    @application.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(WEB_FOLDER / "index.html")

    @application.get("/api/health")
    def health():
        road_graph = application.state.graph
        summary = application.state.graph_summary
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
            "traffic_source": "live observations" if application.state.traffic_summary.get("mapped_edge_count") else "OSM free-flow estimate; current traffic unavailable",
            "last_traffic_observation": application.state.traffic_summary.get("observed_at"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    @application.get("/api/map/network")
    def map_network():
        return Response(
            content=application.state.network_geojson_json,
            media_type="application/geo+json",
        )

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
        summary = application.state.traffic_summary
        provider = application.state.traffic_provider.status()
        live = real_time_status(provider, summary)
        counts = summary.get("condition_counts", {})
        return {
            "current_source": "real_time" if live["available"] else "unavailable",
            "current_label": f"Live observations · {live['provider']}" if live["available"] else "No live traffic feed",
            "map_road_statuses": "partially observed" if live["available"] else "unknown",
            "road_level_observations": live["road_level_observations"],
            "mapped_edges": live["mapped_edges"],
            "congested_roads_known": counts.get("congested", 0) + counts.get("heavy", 0),
            "blocked_roads_known": counts.get("blocked", 0),
            "last_update": live["last_update"],
            "incidents": live["incidents"],
            "skipped_osm_way_ids": live["skipped_osm_way_ids"],
            "error": live["error"],
            "reason": live["reason"],
            "changed": summary.get("changed", False),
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
                "real_time": {
                    **live,
                    "setup": "Set GULBERG_TRAFFIC_FEED_URL only for an authorized JSON provider that reports exact OpenStreetMap way IDs.",
                },
                "simulated": {
                    "available": False,
                    "scope": "tests only; no simulated values are drawn as actual traffic",
                    "is_live": False,
                },
            },
        }

    def dispatch(request: DispatchRequest, recalculating=False, update_feed=True):
        road_graph = application.state.graph
        positions = application.state.positions
        hospitals_list = application.state.hospitals
        traffic_update = application.state.traffic_summary
        if update_feed:
            traffic_update = refresh_traffic_graph()
        if request.start_node not in road_graph or request.emergency_node not in road_graph:
            raise HTTPException(status_code=400, detail="Start or emergency intersection is not on the cached map.")

        plan = plan_emergency_route(
            road_graph, positions, request.start_node,
            request.emergency_node, hospitals_list,
        )
        response_leg = plan["response_leg"]
        if not response_leg["path"]:
            application.state.current_dispatch = None
            application.state.current_dispatch_request = None
            return {
                "success": False,
                "message": response_leg["message"],
                "route_changed": None,
                "response_route": None,
                "recommended_hospital": None,
                "hospital_route": None,
                "hospital_options": [],
                "map_updated": bool(traffic_update.get("map_updated")),
            }

        options = plan["hospital_options"]
        recommended = options[0] if options else None
        selected = recommended
        if request.hospital_id and request.hospital_id != "auto":
            selected = next(
                (option for option in options
                 if option["hospital"]["id"] == request.hospital_id),
                None,
            )
            if selected is None:
                raise HTTPException(
                    status_code=400,
                    detail="That hospital is not reachable from the emergency location.",
                )

        old_route = application.state.current_dispatch
        old_key = tuple(old_route["response_route"]["path"]) if old_route else None
        current_key = tuple(response_leg["path"])
        route_changed = old_key != current_key if recalculating and old_key is not None else None
        arrival = datetime.now(timezone.utc) + timedelta(minutes=response_leg["travel_time"])
        chosen_facility = selected["hospital"] if selected else None
        hospital_route = None
        if selected:
            selected_leg = plan_leg(
                road_graph, positions, request.emergency_node,
                chosen_facility["access_node"],
            )
            if not selected_leg["path"]:
                raise HTTPException(
                    status_code=400,
                    detail="The selected hospital became unreachable; choose another hospital.",
                )
            hospital_route = _route_summary(
                road_graph,
                selected_leg["path"],
                selected_leg["expanded_nodes"],
            )
            hospital_route["hospital"] = _hospital_payload(chosen_facility)

        result = {
            "success": True,
            "message": "Both A* routes are calculated with the selected hospital access node.",
            "algorithm": response_leg["algorithm"],
            "response_route": _route_summary(
                road_graph,
                response_leg["path"],
                response_leg["expanded_nodes"],
            ),
            "estimated_arrival_at": arrival.isoformat(),
            "ambulance_node": int(request.start_node),
            "emergency_node": int(request.emergency_node),
            "recommended_hospital": _hospital_payload(recommended["hospital"]) if recommended else None,
            "selected_hospital": _hospital_payload(chosen_facility) if chosen_facility else None,
            "hospital_route": hospital_route,
            "hospital_options": [
                {
                    "hospital": _hospital_payload(option["hospital"]),
                    "travel_time_min": option["travel_time"],
                    "distance_km": option["distance_km"],
                }
                for option in options
            ],
            "route_changed": route_changed,
            "map_updated": bool(traffic_update.get("map_updated")),
            "traffic_source": "free-flow OSM speed estimate; no live road observations",
            "traffic": real_time_status(application.state.traffic_provider.status(), application.state.traffic_summary),
        }
        if application.state.traffic_summary.get("mapped_edge_count"):
            result["traffic_source"] = f"live observations from {application.state.traffic_summary.get('source')} plus OSM free-flow estimates on unobserved roads"
            result["message"] = "Both A* routes use the latest mapped traffic observations."
        application.state.current_dispatch = result
        application.state.current_dispatch_request = request.model_dump()
        return result

    @application.post("/api/dispatch")
    def dispatch_endpoint(request: DispatchRequest):
        return dispatch(request)

    @application.post("/api/route/recalculate")
    def recalculate_endpoint(request: DispatchRequest):
        return dispatch(request, recalculating=True)

    @application.post("/api/traffic/refresh")
    def refresh_traffic_endpoint():
        old_route = application.state.current_dispatch
        summary = refresh_traffic_graph(force=True)
        route_result = None
        if summary.get("changed") and application.state.current_dispatch_request:
            request = DispatchRequest(**application.state.current_dispatch_request)
            route_result = dispatch(request, recalculating=True, update_feed=False)
        provider = application.state.traffic_provider.status()
        live = real_time_status(provider, summary)
        return {
            "traffic": live,
            "route_recalculated": route_result is not None,
            "route_changed": route_result.get("route_changed") if route_result else None,
            "map_updated": bool(summary.get("map_updated")),
            "route": route_result,
            "message": (
                "Traffic conditions changed; the active route was recalculated."
                if route_result is not None
                else "Traffic refresh completed. No routable road-weight change was found."
            ),
        }

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web_dashboard:app", host="127.0.0.1", port=8000, reload=False)
