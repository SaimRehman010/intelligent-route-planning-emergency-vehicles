# Intelligent Emergency Route Planning for Gulberg, Lahore

**Academic project report**
**Study area:** Gulberg, Lahore, Pakistan

## 1. Introduction

This project demonstrates how an AI search algorithm can plan an ambulance journey through a real mapped road network. The local dashboard uses OpenStreetMap roads around Liberty Market, Lahore, and the A* algorithm to calculate the ambulance's route to an incident and a second route from the incident to a hospital.

## 2. Problem statement

Given an ambulance road node, an incident road node, and a set of mapped hospitals, find a low estimated-travel-time route for each leg. The system must obey one-way streets, avoid blocked links, select only reachable hospitals, and make the selected hospital and transport route agree.

## 3. Objectives

- Build a directed geographical road graph from OpenStreetMap data.
- Use A* to minimize estimated road travel time.
- Snap selected map locations to road nodes.
- Recommend the reachable hospital with the lowest estimated incident-to-hospital time.
- Allow a manual choice of another reachable mapped hospital.
- Show both route geometries and their distance/time on one map.
- Keep historical traffic, simulated conditions, and live observations distinguishable.

## 4. Scope

The project is a local educational prototype. It supports a Gulberg road graph, map selection, two-leg route planning, hospital selection, basic traffic status, and separate historical data analysis. It does not connect to real ambulance GPS, emergency dispatch operations, patient triage, hospital capacity, or a verified live traffic service.

## 5. Literature and data sources

The road network comes from OpenStreetMap through OSMnx. The map is centered on Liberty Market with a requested 2,500 m radius. The cached graph used by this project contains 4,320 road nodes and 10,785 directed edge instances. These are community map records, not a government road inventory. The dashboard also uses two hospital places found through OpenStreetMap/Nominatim.

Historical data is loaded from Hugging Face dataset `HaajraMumtaz/LahoreTrafficData`. External references: [OpenStreetMap](https://www.openstreetmap.org/), [OSMnx documentation](https://osmnx.readthedocs.io/), [Lahore traffic dataset](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData).

## 6. PEAS description

| PEAS part | Project description |
|---|---|
| Performance | Find connected routes with low estimated travel time; avoid blocked roads; show route endpoints and time clearly. |
| Environment | Directed Gulberg road graph, ambulance start, incident, hospitals, and available road conditions. |
| Actuators | Display the ambulance route, hospital route, ETA/distance, and recommended/selected hospital. |
| Sensors | User map clicks, OSM road/place attributes, and any validated optional traffic-feed records. |

## 7. Intelligent agent design

The application is a goal-based planning agent. It receives road-node goals, explores reachable links with A*, and returns paths with accumulated estimated travel time. It compares each hospital route from the incident and selects the lowest-cost reachable one. It can recalculate after the user changes a location or hospital, or after a validated traffic update changes edge costs. It does not observe or control a physical ambulance.

## 8. Environment characteristics

The road graph is discrete, geographical, and directed. The base road topology changes infrequently, but traffic costs and closures can change. The real-world environment is partially observable because OpenStreetMap and an optional feed do not provide complete current road status. Travel times are estimates and can differ from actual emergency travel.

## 9. Geographical graph representation

NetworkX stores the map as a directed `MultiDiGraph`. Each node represents an OSM road point and includes longitude/latitude. Directed edges represent road segments and contain distance, estimated travel time, road name/type, speed source, and direction metadata. Parallel edges are preserved. Search follows outgoing edges only; blocked edges are skipped. A* uses the least-time open parallel segment between two consecutive nodes.

## 10. OSMnx and OpenStreetMap integration

`src/data/road_network.py` loads the GraphML cache or retrieves the Liberty Market drive graph with OSMnx. It derives distance and free-flow time, preserves direction, and distinguishes OSM `maxspeed` tags from OSMnx estimates. Most edges do not contain a posted speed tag, so their speed and travel time are estimates. The dashboard and command-line map use actual OSM road geometry where available.

## 11. Historical Lahore traffic dataset

`src/dataset_loader.py` loads the Hugging Face dataset, validates its fields, and converts it to Pandas for analysis. The inspected dataset has 8,500 records, of which 722 touch zone 9, identified as Central Gulberg in its companion geography. It contains origin and destination zones plus road/context information. It does not identify which individual OSM links a record describes.

Local Kaggle datasets are retained as source material and are not edited or uploaded. Their junction or incident identifiers do not provide a defensible crosswalk to these OSM road edges. Historical outputs therefore remain separate from dispatch edge weights.

## 12. Traffic processing

The historical analysis in `src/data/historical_traffic.py` summarizes zone-level records and derived trip-time estimates. It is a separate analysis, not current road speed data. `src/road_conditions.py` provides a small helper for normal, congested, and blocked test scenarios. Congestion multiplies the base edge time by 1.5; a blocked edge cannot be used by A*.

The optional JSON provider in `src/services/traffic_providers.py` validates source, timestamp, condition, numeric value, and exact OSM way ID before changing an edge. Invalid or unmatched observations do not alter road costs. The current installation has no live feed configured.

## 13. Machine-learning experiment

The earlier optional machine-learning experiments were removed to keep this version focused on route planning and historical data inspection. No model is trained or used by the dispatch application. The historical dataset's zone records are not mapped to individual roads, so using its congestion multiplier as an edge cost would imply an unsupported relationship.

## 14. Real-time traffic integration

An optional provider-neutral JSON adapter remains for a source that is authorized and reports exact OSM way identifiers or a documented crosswalk. It checks observation freshness and values, stores source/time information, and can apply verified closures to matching directed links. No such provider is configured in the current project. The dashboard reports traffic unavailable and uses estimated OSM free-flow travel times.

## 15. A* algorithm

A* uses `f(n) = g(n) + h(n)`. `g(n)` is the accumulated estimated travel time. `h(n)` is the great-circle distance to the goal multiplied by the smallest valid edge travel-time-per-distance ratio. The straight-line distance is no greater than the road distance, and the ratio is a lower bound derived from the graph, so the heuristic does not overestimate. If the graph lacks valid coordinates, distance, or costs, A* uses a zero heuristic, retaining optimality while providing less guidance.

The same A* implementation plans the first leg, every hospital candidate, and the selected second leg. No BFS or UCS/Dijkstra implementation remains in the active source tree.

## 16. Hospital selection and the two route legs

The backend maps each hospital's actual OSM place coordinates to its nearest road-access node. Hospital coordinates and graph node IDs are different values; the mapped access node is stored with each place. The dispatcher runs A* from the incident node to every reachable hospital access node, sorts routes by estimated time, and recommends the fastest. If the user selects a hospital ID, the backend retrieves that exact option and uses its route. The second route therefore starts at the selected incident node and ends at that hospital's exact access node.

## 17. Route visualization

`src/data/visualize_road_network.py` and the Leaflet dashboard draw route edges using OSM road geometry, not straight lines between locations. The response path is blue. The incident-to-hospital path is green. The hospital marker is placed on its road-access node so the route ends at that marker; the popup states the distance from the mapped place to road access. The map fits both route bounds.

## 18. System architecture

1. `src/data/road_network.py` loads the directed road graph.
2. `src/data/places.py` loads OSM hospital records and maps them to road nodes.
3. `src/astar.py` runs A*; `src/route_planning.py` plans each route leg and compares hospital times.
4. `src/web_dashboard.py` validates requests and returns route paths/coordinates.
5. `src/web/` provides the HTML, CSS, JavaScript, and Leaflet map.
6. `src/dataset_loader.py` and `src/data/historical_traffic.py` handle historical data separately.
7. `tests/` checks A*, road direction/conditions, two-leg dispatch, and provider validation.

## 19. Interface explanation

The simple dashboard has controls for ambulance location, incident location, and hospital choice; a dispatch button; a central interactive map; route distance/time for each leg; a reachable-hospital list; and a basic traffic-status card. Selecting a map point snaps it to the nearest suitable road node. Changing either location recalculates both legs. Changing the hospital choice recalculates the second leg. Old route lines are cleared while a new request is being processed.

![Desktop dashboard](../screenshots/phase6-dashboard-desktop.jpg)

![Narrow dashboard layout](../screenshots/phase6-dashboard-mobile.jpg)

## 20. Experimental scenarios

Automated dispatch tests cover: routes to Hospital A and Hospital B; an unreachable fastest hospital; a changed incident; a changed manual hospital choice; and a blocked road with an available detour. Tests verify path start/end nodes, hospital identity, path connectivity, travel time, distance, and that blocked links are avoided. Additional tests check one-way roads, geographic snapping, map geometry, and invalid traffic records.

## 21. Results

The final simplified test suite is run with `python -m unittest discover -s tests -v`. Its exact result is recorded in [the current validation report](SYSTEM_VALIDATION.md). The six required dispatch scenarios must all pass before release. The map/API tests also verify that route coordinates begin/end at the corresponding graph nodes and that the frontend draws the two route legs with distinct colors.

Route travel times are model estimates from mapped distances and speed attributes. No observed response-time or live-traffic accuracy is claimed. The optional historical dataset is not used as an edge-level predictor.

## 22. Limitations

- No verified live Gulberg traffic feed is configured.
- Most road speeds are estimates rather than posted limits or measured vehicle speeds.
- Historical traffic records are zone-level and cannot be assigned to individual road edges with current identifiers.
- Hospital capacity, current service status, and ambulance access beyond the nearest road node are unknown.
- OSM locations and roads may be incomplete or outdated; map tiles require internet access.
- The project is a university prototype, not an operational emergency-dispatch system.

## 23. Future improvements

The project could add an authorized road-level traffic source with verified OSM mapping, field calibration of travel-time estimates, and hospital status data if a reliable source becomes available. Any data integration should preserve provenance and test route selection with known cases.

## 24. Conclusion

The simplified application uses A* for both legs of a geographical emergency journey. It uses the exact selected hospital's road-access node as the second route destination, compares reachable hospitals by estimated travel time, and displays both routes along mapped road geometry. Historical traffic remains available for separate inspection, while unsupported predictions and live traffic claims are excluded from dispatch.
