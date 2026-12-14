# Intelligent Real-World Emergency Route Planning System

**Academic project report**
**Study area:** Gulberg, Lahore, Pakistan
**Validation date:** 14 December 2026

## 1. Introduction

Emergency response time depends partly on choosing a safe route through a real road network. This project demonstrates an AI search based dispatch prototype for the Gulberg area of Lahore. It uses OpenStreetMap road geometry, a directed NetworkX graph, travel-time search, and a browser dashboard. Its results are planning estimates and are not an operational ambulance dispatch service.

## 2. Problem statement

Given a starting road intersection, an emergency location, and changing road availability or travel costs, determine a reachable route with the lowest estimated travel time. The system must respect one-way connections and exclude blocked edges. It should recommend a reachable hospital after the emergency, explain current data status, and avoid presenting unverified conditions as live facts.

## 3. Objectives

- Represent actual mapped roads around Liberty Market, Gulberg III, as a directed road graph.
- Calculate minimum estimated-time routes with A* and independently verify costs with UCS/Dijkstra.
- Keep BFS as an educational comparison, since it optimizes edge count.
- Visualize ambulance, emergency, hospitals, road geometry, and route.
- Show historical analysis and model results separately from traffic observations.
- Handle missing feeds and unreachable destinations safely.

## 4. Scope

This is a local university prototype. It supports OSMnx graph caching, route planning, static OSM-mapped hospital places, optional traffic-feed configuration, historical dataset analysis, and a FastAPI/Leaflet interface. It has no GPS/dispatch integration, verified real-time provider, patient triage, road permit system, or hospital capacity feed.

## 5. Literature and data sources

The primary road data comes from OpenStreetMap through OSMnx. OSMnx retrieves and converts a drive network and preserves direction and parallel edges. The local cached graph contains 4,320 nodes and 10,785 directed edges for a 2,500 m network request centered at Liberty Market. Node bounds are latitude 31.489334–31.534281 and longitude 74.319792–74.372523. There are 3,579 nodes with `street_count >= 3`; the graph contains 5,876 direction-independent road-connection signatures. OSM is community mapping data and should not be interpreted as an authoritative emergency-services road inventory.

Sources used by the implementation include OpenStreetMap/OSMnx, the Hugging Face dataset `HaajraMumtaz/LahoreTrafficData`, and locally supplied Kaggle files. See the [README data section](../README.md#data-sources-and-dataset) and the Phase 4 traffic investigation for their exact roles. External documentation: [OSMnx](https://osmnx.readthedocs.io/), [OpenStreetMap](https://www.openstreetmap.org/), and [Hugging Face dataset](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData).

## 6. PEAS description

| Component | Description |
|---|---|
| Performance measure | Minimize estimated travel time; avoid blocked links; return valid routes; provide understandable ETA and data provenance. |
| Environment | Directed mapped roads in Gulberg, selected start/emergency points, mapped hospitals, and available traffic-condition inputs. |
| Actuators | Recommend a route and hospital, draw the route, report ETA/distance, and recalculate following meaningful condition changes. |
| Sensors | User-selected map locations, OSM graph attributes, optional provider response, and separately analyzed historical records. |

## 7. Intelligent agent design

The dashboard acts as a goal-based route-planning agent. It receives a start and goal, searches the graph for a low-cost sequence, checks A* cost with UCS, and returns a route recommendation. It responds to available graph-condition changes by planning again. It does not control an ambulance or sense physical traffic itself. With no configured live provider, the agent only has estimated free-flow costs.

## 8. Environment characteristics

The road network is partially observable because OSM attributes and the optional feed do not expose all current road state. The map is mostly static, while road cost/closure inputs can change. The route-planning problem is sequential and goal-based. Travel times are uncertain estimates; real-world traffic can change during travel. The graph is discrete (nodes/edges), but locations and road geometry are geographical and continuous.

## 9. Geographical graph representation

The primary graph is a directed NetworkX `MultiDiGraph`. Nodes are OSM identifiers with latitude/longitude (`y`, `x`) and intersection metadata. Edges are directed road segments with distance, estimated travel time, road metadata, and speed-source information. Parallel edges are kept because multiple mapped road links can connect the same pair of nodes. Searches only follow outgoing directed edges and ignore blocked edge records. When parallel links exist, the least-time usable edge represents that node transition for shortest-path calculations.

## 10. OSMnx and OpenStreetMap integration

`src/data/road_network.py` downloads or reads the cached Liberty Market 2,500 m drive graph and saves it as GraphML under `data/processed/`. Parsed graph templates are cached in process; callers receive isolated graph copies. Edge travel-time weights are based on edge length and speed. The snapshot reports 240 directed edge records with a parseable `maxspeed` tag and 10,545 with OSMnx-derived estimates. The estimates are explicitly distinguished from posted speed limits. One-way restrictions are represented by graph direction.

## 11. Historical Lahore traffic dataset

`src/dataset_loader.py` loads `HaajraMumtaz/LahoreTrafficData` using Hugging Face Datasets and caches it locally. The current copy has 8,500 records; 722 touch dataset zone 9, named Central Gulberg in its companion geography. It includes origin/destination zones and contextual fields such as congestion multiplier, road type, speed limit, distance, weather, and time slot. The zone-to-road mapping is not specific enough to assign individual observations to OSM edges, so the values are retained for historical analysis and not injected into edge weights.

The project also retains local Kaggle files. `traffic.csv` supports a separate historical vehicle-count forecasting experiment. Its junction IDs cannot be defensibly mapped to Gulberg roads. The emergency response dataset lacks road identifiers and showed no useful relationship between its simple distance feature and response time; the accident dataset has no travel-time target or road IDs. See the README dataset table for record counts and caveats. Original source files are not edited by this project and local datasets/caches are excluded from Git.

## 12. Traffic processing

Historical derived trip time is computed from distance, speed, and congestion multiplier, then grouped for analysis by zone pair and contextual categories. Missing/invalid numeric fields are validated. Historical context is not a current observation. Optional feed observations are checked for timestamps and valid values, indexed by OSM way ID, and applied only to exact OSM-way matches; verified closures can block matching directed links. Original distance and baseline weights are retained. Invalid batches are rejected without partial graph updates.

The dashboard distinguishes **actual** OSM topology, **historical** dataset values, **predicted** historical model outputs, **simulated** scenario conditions, and **live observations**. No live provider is configured in the validated environment, and no road-level live updates were received. Thus current dispatch uses OSMnx free-flow estimates. A category-only congestion observation does not fabricate a numeric delay.

## 13. Machine-learning experiment

The optional historical congestion experiment in `src/data/traffic_prediction.py` compares Ridge regression and Random Forest regression using an 80/20 split grouped by directed zone pair. Numeric preprocessing and categorical one-hot encoding are trained within the pipeline, and the saved pipeline uses joblib. The experiment predicts the dataset's `congestion_multiplier`; it does not forecast a live speed or a particular OSM road. Metrics are generated by running the experiment and written to the local ignored output directory. No unverified accuracy is asserted in this report. Separately, the legacy `traffic.csv` Random Forest experiment forecasts vehicle counts; the README records its measured split metrics and clarifies that these are not ETA accuracy.

For regression evaluation, MAE is the mean absolute prediction error, RMSE penalizes large errors more strongly, and R² compares model error with a mean-target baseline. These values are meaningful only for their stated test split and target.

## 14. Real-time traffic integration

`src/services/traffic_providers.py` provides a disabled-by-default JSON feed adapter with configurable timeout and caching. It validates observations, timestamps, provider identity, and road matching. `src/services/traffic_service.py` keeps live, historical, predicted, and simulated values separate. The public-source investigation did not verify a usable public road-level live feed for Gulberg. No paid service or key is required to run the local project. If an authorized feed with exact OSM way IDs is supplied, matching records can update weights; other records are ignored. The dashboard displays unavailable when no real feed is connected.

## 15. A* algorithm

A* prioritizes `f(n) = g(n) + h(n)`. Here `g(n)` is accumulated estimated travel time and `h(n)` is the great-circle straight-line distance to the destination multiplied by the minimum valid travel-time-per-distance ratio found across usable edges. Since straight-line distance is no greater than road distance, and the scale is a lower bound on edge time per distance, the heuristic does not overestimate. If edge weights or coordinates cannot support that bound, the implementation falls back to `h(n)=0`, which makes A* equivalent to UCS for optimality. The heuristic is recomputed when current edge costs change.

## 16. UCS algorithm

Uniform Cost Search uses a min-priority queue keyed by accumulated travel time. With nonnegative edge costs, it expands the lowest-cost frontier first and finds a minimum-time path. Dijkstra's algorithm is UCS for this weighted graph. UCS is run independently to verify A* route cost.

## 17. BFS comparison

BFS uses a first-in-first-out queue and visits the graph by number of edges from the start. It is useful as an educational baseline but does not account for different road times; therefore it is not used to choose the emergency dispatch route. The performance comparison runs the same scenarios for BFS, UCS, and A*, measuring cost, distance, expanded nodes, and repeated execution time.

## 18. System architecture

1. `src/data/road_network.py` supplies and caches the OSMnx graph.
2. `src/graph_utils.py`, `src/astar.py`, `src/ucs.py`, and `src/bfs.py` provide edge selection and search.
3. `src/route_planning.py` orchestrates A*, UCS verification, hospital ranking, alternatives, and scenario costs.
4. `src/services/` processes optional live traffic and historical/predicted context.
5. `src/web_dashboard.py` serves FastAPI endpoints and cached map data.
6. `src/web/` provides the HTML, CSS, JavaScript, and Leaflet display.
7. `tests/` validates the algorithms, traffic, data, API, and dispatch scenarios.

## 19. Interface explanation

The dashboard allows the operator to select ambulance and emergency locations on the map, request dispatch, and see a recommended route, estimated arrival time, distance, alternative routes, and the fastest reachable mapped hospital. It also reports traffic source and update status. Algorithm selection is absent from dispatch; BFS/UCS/A* comparison is in the separate research section. The interface does not claim hospital capacity or live traffic when unavailable.

![Desktop dispatch dashboard](../screenshots/phase6-dashboard-desktop.jpg)

![Narrow dashboard viewport](../screenshots/phase6-dashboard-mobile.jpg)

## 20. Experimental scenarios

The automated tests cover normal travel, congestion, a closure on the otherwise preferred route, multiple congested roads, an unreachable emergency, and an unreachable fastest hospital. They also check directed one-way travel, blocked-edge exclusion, geographic heuristic behavior, provider failures, bad observations, route-cost agreement, and dashboard endpoints.

## 21. Results

The final automated suite ran **55 tests in 85.220 seconds; all passed**. JavaScript syntax validation, Python source compilation, and `pip check` passed. The dashboard was visually inspected in Chrome at desktop and a narrow CSS viewport (~630 px). See [Phase 6 performance measurements](../reports/Phase6_Performance.md) for medians and caveats.

On the cached 4,320-node/10,785-edge graph, the recorded seven-run median A* search time for the default trip decreased from 113.29 ms to 76.43 ms; UCS decreased from 32.25 ms to 25.17 ms. Alternative route generation changed from 1,326.81 ms to 231.96 ms. These are local timings, not guarantees. Graph load copying did not demonstrate a measurable speedup, and the GeoJSON feature-builder microbenchmark was slower/noisy; API gains came from cached serialized data and gzip. A* and UCS agree on optimal route costs in tests.

The measured Kaggle `traffic.csv` Random Forest experiment (separate historical count task) is in the README. Its 2015–2017 vehicle counts are not live traffic and are not used in Gulberg edge weights. The zone dataset's historical model metrics are produced locally by the optional experiment; no metrics are claimed here without a current result artifact.

## 22. Limitations

- No verified live Gulberg traffic source is configured. Route travel time is estimated free-flow time unless test conditions are manually simulated.
- OSM topology and POIs may be incomplete or outdated. Map tiles need an internet connection.
- Speeds without OSM tags are estimates, not posted limits.
- Zone-level historical observations cannot be allocated to individual OSM road edges.
- Hospital capacity, operational status, emergency severity, GPS, and traffic-signal delay data are unavailable.
- Route endpoint snapping and hospital access distance have limited assumptions; final private access segments are not routed.
- Alternative routes are distinct node sequences and do not report expanded-node counts.
- This prototype is not certified or appropriate as the sole basis for emergency operations.

## 23. Future improvements

Obtain an authorized, timestamped road-level traffic feed with a verified OSM crosswalk; validate with field measurements; add dispatch/GPS integration only with institutional approval; calibrate travel-time estimates; add route safety/restriction data when sourced; and test deployment under controlled conditions.

## 24. Conclusion

The project demonstrates a real geographical graph, optimal travel-time search, route verification, road-condition replanning, a browser dashboard, separate historical analysis, and transparent data provenance. Its main operational limitation is the absence of verified live traffic and hospital availability. It presents estimates honestly and keeps unsupported historical or simulated values out of live route costs.
