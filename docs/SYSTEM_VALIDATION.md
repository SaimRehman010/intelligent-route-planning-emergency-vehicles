# System Validation Report

**Project:** Intelligent Emergency Route Planning for Gulberg, Lahore
**Validation date:** 14 December 2026
**Result:** 55 automated tests passed (final Phase 6 run).
**Scope:** Cached OpenStreetMap drive graph, route planning, traffic handling, dispatch API, and dashboard assets. No live traffic provider is configured.

## Summary

The cached graph is a directed OSMnx `MultiDiGraph` centered on Liberty Market with a requested 2,500 m radius. A* and UCS returned the same minimum travel-time cost on the demonstration emergency trip. The added end-to-end scenarios passed for normal roads, congestion, road closures, no-route handling, and hospital fallback. The dashboard/API test suite and live-feed failure tests passed.

One performance issue was fixed during validation. Alternative-route generation previously repeated A* heuristic validation, UCS verification, and full graph copies for each candidate road. It now runs UCS once per candidate on one private graph copy, restoring temporary road closures after each search. On the same cached graph, median route recalculation fell from 17.6 seconds before the change to 1.22 seconds after it.

## Tests performed

The final complete test command was:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Result: **55 tests passed in 85.220 seconds; 0 failures**. This final run includes the graph-cache and map-response checks added during Phase 6.

Coverage included:

- OSM node coordinates, graph directionality, positive road distance/travel costs, tagged versus estimated speed limits, and route rendering.
- One-way roads in the permitted and prohibited direction.
- A* and UCS cost equivalence, admissibility checks, live-speed fallback to UCS, BFS shortest-hop behavior, and expanded-node counts.
- Blocked-road avoidance, congestion cost changes, route recalculation, and unreachable destinations.
- Historical/model/simulated/live source labels, timestamp validation, exact OSM way matching, verified closures, unmatched observations, invalid provider responses, and no partial graph mutation on invalid batches.
- Hospital selection and fallback when the fastest hospital is unreachable.
- FastAPI health, map GeoJSON, snapping, hospitals, traffic status, dispatch, route recalculation, analytics, traffic refresh, and static dashboard assets.

`node --check src/web/static/app.js`, `python -m compileall -q src`, and `python -m pip check` passed. The local dashboard was inspected in Chrome at desktop dimensions and a narrow CSS viewport of about 630 px; route, markers, dispatch details, traffic status, and single-column mobile dispatch form were visible. See the Phase 6 screenshots linked below. The map-click emergency selector snapped a click to intersection `563646488` at 74.8 m; the recommended route and hospital appeared, and manual traffic refresh correctly kept traffic unavailable.

The suite emitted one Hugging Face Hub warning because the historical companion-data test makes an unauthenticated Hub request. The test completed successfully; this warning did not cause a failure. No provider API credentials or live traffic requests were used.

## Geographical validation

The cached graph metadata identifies the source center as **Liberty Market, Lahore, Pakistan**, `network_type=drive`, `coordinate_system=WGS84`, and `requested_radius_m=2500`.

| Graph measure | Observed value |
| --- | ---: |
| OSM nodes | 4,320 |
| Nodes with `street_count >= 3` (intersection measure) | 3,579 |
| Directed edge instances | 10,785 |
| Physical connections in the dashboard map | 5,876 |
| Latitude extent | 31.4893344 to 31.5342815 |
| Longitude extent | 74.3197916 to 74.3725235 |
| Edges with OSM `maxspeed` tags | 240 |
| Edges using estimated speeds | 10,545 |

Every graph node had valid longitude/latitude ranges. An audit of all 10,785 edges found **zero** cases where the stored road distance was shorter than the great-circle distance between its endpoint nodes (with a 1 m tolerance). OSMnx preserves directed connections, and tests found a one-way link that was reachable forward but not backward.

The 2.5 km radius is centered on Liberty Market; it is not a strict Gulberg administrative-boundary polygon and includes nearby areas. The map topology is OpenStreetMap community data, so this validation checks coordinate and graph consistency, not survey-grade positional accuracy or current road access.

### Hospital records

The dashboard loads these OSM/Nominatim place records and links each facility to its nearest road node:

| Facility | OSM record | Place-to-road snap |
| --- | --- | ---: |
| Amanat Eye Hospital | [OSM node 5255673574](https://www.openstreetmap.org/node/5255673574) | 18.0 m |
| United Christian Hospital | [OSM way 363567266](https://www.openstreetmap.org/way/363567266) | 72.7 m |

These records are directly inspectable in OpenStreetMap and their coordinates fall within the graph coverage. This does not independently verify present-day operating status, emergency intake, capacity, or availability; those values remain unknown. The API snapping check confirmed that the default ambulance and emergency coordinates resolve to their configured intersection IDs. User-selected map points are snapped to a nearby road node, subject to a 500 m maximum distance.

## Algorithms and route comparison

The demonstration trip runs from the configured Liberty Market start node `300852189` to the Kalma Chowk destination node `4086946395`, with the same graph and edge weights for all algorithms.

| Algorithm | Objective/result | Route edges | Expanded nodes | Estimated travel time |
| --- | --- | ---: | ---: | ---: |
| BFS | Fewest road links | 34 | 1,828 | 4.0944 min |
| UCS / Dijkstra | Minimum travel time | 35 | 1,468 | 3.9328 min |
| A* | Minimum travel time; admissible geographic heuristic | 35 | 392 | 3.9328 min |

The A* route distance was **3.0335 km**. A* and UCS costs matched to the checked precision. BFS used one fewer road link but took about 9.7 seconds longer in this measured scenario, illustrating why BFS is retained as an educational comparison rather than used for emergency dispatch.

The heuristic audit passed on the baseline graph. A separate test applied an observed speed that violated the baseline geographic bound; A* correctly selected its zero-heuristic UCS fallback and still returned a verified optimal route.

## Dispatch scenarios

Traffic modifications below are **simulated test conditions**, not traffic observations.

| Scenario | Outcome |
| --- | --- |
| A — Normal | A* and UCS both return 3.9328 min, 3.0335 km, 35 edges. |
| B — One congested road on the fastest route | The selected route remained the same; its estimated time rose to 4.0392 min. The planner did not switch where the alternative was still slower. |
| C — Original route closed | Blocking all 35 roads on the original route caused a valid 55-edge detour at 7.7997 min. The detour avoided the closed directed edges. |
| D — Several roads on the original route congested | Congesting all original-route edges changed the recommended path; estimated response became 4.7074 min. |
| E — Emergency unreachable | Blocking every directed edge returned an empty route and a no-open-route response. |
| F — Fastest hospital unreachable | United Christian Hospital was initially fastest from the emergency (2.4690 min). Blocking its incident road links removed it from reachable options; Amanat Eye Hospital became the recommendation (3.3338 min). |

## Traffic and data integrity

- Historical traffic summaries and model predictions remain labeled historical/predicted; they are not treated as live observations or assigned to individual road edges.
- Simulated road-condition tests are explicitly simulated and do not populate live status.
- A live observation requires a source, timezone-aware recent timestamp, exact OSM way ID, and a valid positive speed or travel time to change a numeric edge weight. Verified closures also require `closure_verified: true`.
- Invalid batches are validated before graph mutation. A test with a valid record followed by an invalid speed left all edge weights and conditions unchanged.
- Unmatched OSM IDs are ignored, and a failed provider leaves routing available on the existing free-flow estimates.
- The configured JSON provider remains an adapter for a separately authorized source. **No actual live source was configured; zero actual roads received live traffic updates.**

## Performance measurements (Phase 5 validation snapshot)

Measurements used the cached graph on this Windows machine, Python 3.12, in-process FastAPI `TestClient`, `time.perf_counter`, and repeated runs. Values are elapsed time; algorithm timings include the current heuristic validity checks. Graph parsing used three runs; A*/UCS and lightweight endpoints used seven; GeoJSON and route recalculation used three and seven runs, respectively. Reported medians are specific to this machine and graph cache.

| Operation | Runs | Median | Mean |
| --- | ---: | ---: | ---: |
| Cached GraphML load | 3 | 2,909.83 ms | 2,941.99 ms |
| A* search | 7 | 127.25 ms | 125.93 ms |
| UCS search | 7 | 35.47 ms | 35.63 ms |
| Dashboard app startup with graph/hospitals already loaded | 1 | 485.79 ms | — |
| Dashboard HTML endpoint | 7 | 11.60 ms | 11.86 ms |
| `/api/health` | 7 | 182.30 ms | 229.19 ms |
| `/api/map/network` GeoJSON | 3 | 1,479.52 ms | 1,517.84 ms |
| `/api/route/recalculate` including alternatives and hospital options | 7 | 1,217.40 ms | 1,170.00 ms |
| `/api/traffic/refresh` with no configured provider | 7 | 6.65 ms | 7.36 ms |

A* expanded fewer nodes than UCS in the demonstration, but took longer in wall-clock time because checking the geographic heuristic scans the road graph. This report does not claim that A* is always faster. The map GeoJSON endpoint is also the slowest lightweight API operation because it serializes thousands of road/intersection features. The route recalculation optimization reduced measured median time by about 93% compared with the 17.6 s pre-optimization measurement.

During the desktop browser check, the dashboard's own seven-run comparison displayed medians of 27.89 ms for BFS, 37.61 ms for UCS, and 289.04 ms for A*. This is a separate timing sample from the direct-search benchmark above; execution timings varied with process load. Both samples show why node expansions alone do not predict elapsed time.

The HTML/API timings do not include a real browser's JavaScript execution, map tile download, or visual paint. They are not full user-perceived dashboard load timings. Updated Phase 6 repeated measurements are documented below and in [reports/Phase6_Performance.md](../reports/Phase6_Performance.md).

### Phase 6 repeated measurements

The final Phase 6 report records seven-run medians on the same local graph: A* 76.43 ms, UCS 25.17 ms, alternative routes 231.96 ms; API `/api/health` 1.64 ms, `/api/map/network` 134.52 ms, `/api/route/recalculate` 320.82 ms, and `/api/traffic/refresh` 1.66 ms. These are machine-specific and should not be compared as direct full-page browser-load times. The report also discloses where isolated operations did not improve.

## Known limitations and remaining issues

1. There is no verified public, authorized road-level live traffic feed for this graph. Live closures and incident reports are unavailable; route times use free-flow OSM/OSMnx estimates unless a compatible authorized feed is configured.
2. Only 240 of 10,785 directed edge instances carry an OSM speed-limit tag; the remaining 10,545 use explicitly estimated speeds. Thus route times are estimates, not measured emergency travel times.
3. Historical records are zone-level. No defensible mapping to individual OSM edges is applied.
4. Hospital status, emergency intake, capacity, and ambulance entrance/access route are not verified. The nearest-road snap segment is not included as a routed facility-access leg.
5. A* spends more elapsed time validating its heuristic than UCS spends on the measured route, although it expands fewer nodes. Heuristic audit optimization is a possible future improvement; UCS currently independently verifies the route.
6. The dashboard was visually checked at desktop and a narrow viewport; other browser/device combinations were not tested.
7. The historical companion-data test emits an unauthenticated Hugging Face Hub warning but passed. It may require network availability and could be slower without cached files or Hub credentials.

## Reproduce

Run the full test suite:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Check the dashboard JavaScript syntax:

```powershell
node --check .\src\web\static\app.js
```

Run the local dashboard:

```powershell
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

Then open `http://127.0.0.1:8000`. Live traffic remains unavailable unless an authorized compatible provider is configured.
