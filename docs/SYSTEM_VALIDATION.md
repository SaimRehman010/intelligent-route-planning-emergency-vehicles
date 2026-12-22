# System Validation Report

**Project:** Intelligent Emergency Route Planning System
**Validation date:** 23 December 2026
**Final automated result:** 59 tests passed, 0 failed
**Scope:** Candidate A road graph, historical data, A* dispatch service, API, startup, and result/map contracts

## 1. Road network

The app loads the approved Candidate A boundary (west `74.319185`, east `74.355856`, south `31.507129`, north `31.534385`) plus approximately 250 m of context roads. Validation used the local OSMnx GraphML snapshot.

| Check | Measured result |
|---|---:|
| Graph type | Directed `MultiDiGraph` |
| Nodes | 2,017 |
| Directed edges | 4,960 |
| Direction-independent physical road signatures | 2,791 |
| Parallel directed endpoint pairs | 16 |
| One-way-tagged directed edges | 622 |
| Weakly connected components | 4 |
| Nodes in largest weak component | 2,001 (99.21%) |
| Context physical road signatures | 93 |
| Invalid/non-positive lengths or speeds | 0 |

All six original zones loaded: IDs **8, 2, 6, 23, 9, 19**. Each had at least one physical road signature. Every cached directed road’s saved zone set was compared with intersections between its geometry and the six source polygons; **0 membership mismatches** were found. Overlapping memberships are retained.

The three directed distance-only place checks were reachable:

| Directed trip | Road distance |
|---|---:|
| Liberty Market → proposed incident | 3.553 km |
| Proposed incident → Amanat Eye Hospital | 2.000 km |
| Proposed incident → United Christian Hospital | 1.871 km |

Of 4,960 directed edges, **4,738 (95.5%)** used an estimated rather than parseable tagged speed. **2,978 (60.0%)** lacked a road name. The documented fallback is not presented as a posted speed.

## 2. Historical dataset

The Hugging Face loader returned **8,500 cleaned records**. All observed dataset zone IDs were present in the companion GeoJSON ID space, and the six selected IDs were present. Tests check positive-value cleaning, missing fields, median multiplier calculation, all lookup fallback levels, time-slot/weather selection, and neutral behavior when no usable combination exists.

The data identifies zone-to-zone records, not individual OSM road IDs. The dispatcher applies a non-neutral factor only when the edge’s geometry and endpoint zone memberships form an unambiguous mapping. Unsupported mappings stay neutral. Historical values are not described as live.

## 3. Routing and dispatch

The suite checks directed paths, one-way links, parallel-edge selection, blocked/unreachable destinations, historical weights, hospital ranking, and exact route endpoints. Both candidate hospitals are evaluated. The selected hospital access node is checked against the destination node of the incident-to-hospital route.

The measured default dispatch used `evening_peak` and `clear`:

| Leg | Distance | Estimated travel time |
|---|---:|---:|
| Liberty Market → proposed incident | 3.565 km | 5.386 min |
| Incident → United Christian Hospital | 2.080 km | 2.736 min |
| **Combined** | **5.645 km** | **8.123 min** |

United Christian Hospital was recommended over Amanat Eye Hospital (approximately **2.877 min** from the incident). The second route ended at United Christian Hospital’s access node. In this example, **0 route edges had a non-neutral historical multiplier**, so the route time used base road estimates for those links.

Four time/weather combinations were executed. Their whole-graph lookup fallback counts differed, but the default selected paths and ETA did not. A unit routing test also confirms that a changed congestion multiplier can change route choice in a graph where it affects competing paths.

## 4. Interface and startup checks

The documented direct command was executed:

```powershell
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

The server completed startup using the Candidate A graph. `GET /api/health` returned 2,017 nodes and 4,960 directed edges. `GET /api/map/network` returned road, intersection, zone, and study-area features. A real `POST /api/candidate/dispatch` returned both routes, hospital options, selected-hospital access node, travel times, and the non-live traffic label.

Dashboard source checks cover the time/weather controls, ambulance and incident marker classes, both route colors, historical-data label, and readable validation errors. A current live-browser screenshot was not captured in this validation run. The static route image in `../output/phase7_candidate_a_dispatch.png` was generated from the measured Candidate A dispatch output.

## 5. Bugs found and fixed

- Custom GraphML numeric edge fields could be strings; `validate_graph()` passed them directly to NetworkX and raised a type error. The validator now uses a numeric weight function that also handles parallel edges.
- GraphML serialized `is_context_road` as text, where the string `"False"` is truthy. The candidate graph loader restores boolean and numeric types.
- A fresh dashboard run could not import the dispatch service through the direct script entrypoint. Imports now support both module and direct-script execution.
- A fresh clone had no Candidate A GraphML or hospital cache. Startup now builds and saves the Candidate A cache when absent and uses the existing hospital loader instead of requiring a pre-existing JSON file.
- FastAPI validation details arrived as an array; the dashboard now turns them into readable input messages.

## 6. Automated test and environment results

Run from the project root:

```powershell
$env:MPLBACKEND = "Agg"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check .\src\web\static\app.js
.\.venv\Scripts\python.exe -m compileall -q src tests
.\.venv\Scripts\python.exe -m pip check
```

The final complete suite ran **59 tests in 95.931 seconds: 59 passed, 0 failed**. JavaScript syntax checking and Python compilation passed. `pip check` reported no broken requirements. The tests printed an unauthenticated Hugging Face warning and expected mocked traffic-provider failure messages; neither was a test failure.

## 7. Limitations

- There is no verified live traffic feed or actual emergency service connection.
- Most edges have estimated speeds; only a small number of edges can receive a defensible historical zone-pair context, and the default route had no non-neutral historical adjustment.
- Four weak graph components remain. Some directed routes can be unreachable.
- OSM hospital status, emergency capability, capacity, and availability are unknown.
- OSM, Hugging Face, Nominatim, and map tiles may require internet access on a fresh clone.
- No ML predictor or accuracy result is part of the current dispatcher.
