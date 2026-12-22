# Intelligent Emergency Route Planning System

## Project overview

This university project demonstrates how an ambulance route can be planned on real OpenStreetMap roads in a small study area in Gulberg, Lahore. A FastAPI service loads a directed road graph and the Lahore historical traffic dataset. A* calculates the estimated fastest ambulance route to an incident, evaluates the reachable candidate hospitals, and returns a second route to the fastest one. A Leaflet dashboard displays the map, markers, route legs, distances, and estimated times.

This is a local educational prototype. It does not dispatch a real ambulance, connect to GPS, or provide verified live traffic or hospital availability.

## Problem statement

An emergency vehicle needs a practical road route from its current location to an incident. The route must follow road direction, avoid unusable or blocked links, and minimize estimated travel time. After the incident, the system should recommend a reachable hospital based on route time and calculate the route to that exact hospital.

## Objectives

- Represent mapped roads as a directed NetworkX `MultiDiGraph`.
- Keep one-way streets and parallel road links.
- Assign each road a length and estimated base travel time.
- Use A* as the project’s route-search algorithm.
- Use defensibly mapped historical congestion records as a limited cost context.
- Automatically recommend the fastest reachable candidate hospital.
- Display the two route legs on an interactive map.
- Keep historical estimates distinct from live observations.

## Study area

The approved Candidate A core is a compact **10.52 km²** WGS84 rectangle. OSMnx downloads driving roads for this rectangle plus about **250 metres** of road context around it. The rectangle is a study boundary; it is not itself treated as a traffic zone.

| Boundary | Coordinate |
|---|---:|
| West | 74.319185° E |
| East | 74.355856° E |
| South | 31.507129° N |
| North | 31.534385° N |

The six original zone polygons are loaded from the dataset companion GeoJSON and kept unchanged:

| Zone | Name in the source GeoJSON |
|---:|---|
| 8 | Gullberg, cantt |
| 2 | modelTown,FaisalTown, GardenTown, KotLakhpat, PindiRajputan |
| 6 | ferozepur spine |
| 23 | canal road |
| 9 | central gulberg |
| 19 | Ichra-kalma |

Road membership is determined by intersecting actual OSM road geometry with each original polygon. A road can belong to multiple zones. Roads outside all six polygons are context roads. The study area has four weakly connected components; its largest contains 2,001 of 2,017 nodes. Components are preserved and reported.

![Candidate A roads, zone memberships, places, and core boundary](output/phase2_candidate_a_road_network.png)

## Data and traffic information

The dispatcher uses the Hugging Face dataset [`HaajraMumtaz/LahoreTrafficData`](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData). Its dataset card lists an 8,500-row training split and Apache-2.0 license. The project reads it through `datasets`, caches it locally, validates its columns, and converts it to Pandas. Relevant columns include `origin_zone`, `dest_zone`, `time_slot`, `weather_condition`, and `congestion_multiplier`; the source also includes road type, speed limit, distance, lanes, and signal/construction fields.

The dataset’s zone IDs use the same `zoneId` space as its companion GeoJSON. Its records describe zone-to-zone trips, not identified OSM road links. The project does not assign those records to every road in a zone. A median multiplier is used only when geometry gives a defensible, unambiguous zone-pair mapping. Ambiguous, context, and unsupported same-zone roads keep a multiplier of 1.0.

| Information | How the project uses it | Status |
|---|---|---|
| OSM road length and speed | Base road travel-time estimate | Mapped data plus documented speed estimates |
| Historical congestion multiplier | Optional context for defensibly mapped zone pairs | Historical, not live; often not applicable to a selected route |
| Machine-learning prediction | Not used by the dispatcher | None |
| Live traffic observation | No verified provider configured | Unavailable |
| Simulated road condition | Test/helper scenarios only | Simulated, not observed |

The repository does not include the dataset CSV, road graph caches, or local hospital cache. They are loaded or created locally on first run; internet access is needed. Do not describe a historical estimate as current traffic.

### Road travel-time calculation

For each directed edge, the base estimate is:

```text
base_time_min = (road_length_m / 1000) / estimated_speed_kmh * 60
```

If OSM has a parseable `maxspeed` tag, that value is used. Otherwise, the project uses a documented estimate based on OSM highway type. When a valid historical zone-pair lookup applies:

```text
historical_context_time_min = base_time_min * median_congestion_multiplier
```

Base time remains stored separately. The lookup tries exact zone pair, time slot, and weather first, then pair/time, pair only, and overall median. If geometry does not support a road-to-zone-pair mapping, it leaves the edge at its base time.

## System architecture

```mermaid
flowchart TD
    User[Dispatcher inputs<br/>start, incident, time slot, weather] --> UI[Leaflet dashboard]
    UI --> API[FastAPI]
    OSM[OSM roads via OSMnx<br/>GraphML cache] --> G[Directed MultiDiGraph]
    Z[Original six zone polygons] --> M[Geometry-based zone membership]
    G --> M
    HF[Hugging Face historical records<br/>Pandas lookup] --> C[Historical cost context]
    M --> C
    C --> R[A* route service]
    API --> R
    R --> L1[Ambulance to incident]
    R --> H[Evaluate each reachable hospital]
    H --> L2[Incident to selected hospital]
    L1 --> API
    L2 --> API
    API --> UI
```

### Dispatch workflow

1. Load Candidate A from the local GraphML cache. On a fresh clone, download the OSM drive network, calculate attributes, and save the cache.
2. Load and validate the historical traffic records.
3. Load the six original zone polygons and keep the geometry-derived edge membership.
4. Calculate the base edge time. Apply a historical median only where the edge-to-zone-pair mapping is defensible; otherwise keep the base time.
5. Run A* from the snapped ambulance road node to the snapped incident node.
6. Run A* from the incident to each candidate hospital’s snapped road access node.
7. Select the reachable hospital with the lowest estimated route time.
8. Return the route to that exact hospital access node and display both legs.

## PEAS description

| Part | Description |
|---|---|
| **Performance** | Find reachable routes with low estimated travel time; avoid blocked links; show distances, times, and matching endpoints. |
| **Environment** | Candidate A road graph, six source zone polygons, ambulance location, incident, and candidate hospitals. |
| **Actuators** | Return route paths and display route lines, markers, hospital recommendation, and estimates. |
| **Sensors** | User-selected coordinates, OSM road/place attributes, and historical zone records. No live traffic sensor is connected. |

## A* and hospital selection

A* prioritizes nodes using:

```text
f(n) = g(n) + h(n)
```

`g(n)` is the route travel time accumulated so far. `h(n)` is a lower-bound estimate of remaining time calculated from straight-line geographic distance and the maximum effective speed supported by usable graph edges. A straight line is no longer than a road route, so this heuristic does not overestimate. If a safe geographic estimate cannot be built, the heuristic is zero; A* still finds an optimal route, though it may explore more nodes.

The graph is directed, so search follows only available edge directions. It is a `MultiDiGraph` because separate roads can connect the same two nodes. A* chooses the lowest-time usable parallel edge and skips blocked edges.

The app has no algorithm selector. It calculates A* routes from the incident to all candidate hospital access nodes, sorts reachable results by estimated time, and uses the selected result’s exact access node for the second leg. It does not claim hospital capacity or availability.

## Example results

The following is the measured default Candidate A run with `evening_peak` and `clear`. These are estimates, not observed response times.

| Route leg | Distance | Estimated time |
|---|---:|---:|
| Liberty Market ambulance start → proposed incident | 3.565 km | 5.386 min |
| Proposed incident → United Christian Hospital | 2.080 km | 2.736 min |
| **Combined journey** | **5.645 km** | **8.123 min** |

United Christian Hospital was recommended. Its incident-to-access route took about 2.736 minutes; Amanat Eye Hospital’s took about 2.877 minutes. In this example **zero route edges received a non-neutral historical multiplier**. The historical data therefore did not change this particular route estimate. The distance differs from the Phase 2 distance-only result because the dispatcher minimizes estimated time, not road distance.

![Measured Candidate A ambulance and hospital route example](output/phase7_candidate_a_dispatch.png)

The final automated suite currently contains **59 tests**. The most recent run is listed in [System validation](docs/SYSTEM_VALIDATION.md). No accuracy percentage is reported because the application does not train or evaluate a predictive traffic model.

## Installation and execution

Use Windows PowerShell from the project folder:

```powershell
cd "D:\AI Project"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The first startup needs internet access to obtain missing OSM and Hugging Face data and to look up candidate hospitals. The Candidate A GraphML and hospital cache are then saved locally under ignored `data/` paths; Hugging Face and OSMnx caches are under ignored `.cache/` paths.

The optional command-line demonstration uses the older Liberty Market radius graph and the OSM speed estimate route service. It is not the Candidate A dashboard workflow:

```powershell
.\.venv\Scripts\python.exe .\src\main.py --no-map
```

Run all automated tests with Matplotlib’s noninteractive backend:

```powershell
$env:MPLBACKEND = "Agg"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check .\src\web\static\app.js
```

## GitHub, files, and attribution

`.gitignore` excludes Python virtual environments, local graph/dataset data, Hugging Face/OSM caches, `.env`, secrets, generated model files, and temporary files. Keep the original datasets locally and consult their terms before redistribution. The active dataset source is linked above; no CSV is committed.

Road/map data comes from [OpenStreetMap](https://www.openstreetmap.org/), available under the [Open Database License (ODbL)](https://www.openstreetmap.org/copyright). Credit OpenStreetMap contributors in maps and derived materials. The interactive map also uses OpenStreetMap tiles and requires an internet connection.

## Main files

- `src/data/candidate_a_network.py` — Candidate A download, cache, road attributes, geometric zone memberships, validation.
- `src/data/historical_congestion_lookup.py` — historical median lookup and conservative edge context.
- `src/dataset_loader.py` — Hugging Face dataset loading and validation.
- `src/astar.py` — single A* implementation and admissible heuristic.
- `src/emergency_dispatch.py` — snapping, response route, hospital comparison, and exact hospital route.
- `src/web_dashboard.py` and `src/web/` — FastAPI backend and Leaflet user interface.
- `tests/` — unit, data, graph, dispatch, and dashboard API tests.
- `docs/FINAL_PROJECT_REPORT.md` and `docs/VIVA_PREPARATION.md` — academic report and viva answers.

## Limitations

- There is no verified live traffic feed, real ambulance telemetry, or emergency-service integration.
- Historical data is zone-to-zone. It has no road-edge ID crosswalk, so only a small subset of edges can receive a defensible contextual multiplier. Many roads and routes use base OSM speed estimates.
- Most OSM edges lack a posted speed tag; fallback speeds are estimates.
- The graph has four weakly connected components, so some origin/destination combinations can be unreachable.
- Candidate hospital names and coordinates come from OSM/Nominatim. Emergency suitability, current operation, capacity, and availability are not verified.
- The proposed incident location is a demonstration coordinate, not a real emergency report.
- First startup needs internet access for missing OSM, Hugging Face, and hospital data. OSM data and map tiles can be incomplete or unavailable.
