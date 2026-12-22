# Final Project Report: Intelligent Emergency Route Planning System

**Course level:** Computer Science undergraduate project
**Study area:** Candidate A, Gulberg, Lahore, Pakistan
**Route method:** A* search on a directed OpenStreetMap graph

## 1. Introduction

An emergency vehicle must reach an incident quickly while following the road network. The shortest route by distance is not always the fastest route, and a one-way street cannot be travelled in both directions. This project builds an educational route-planning system using real mapped roads in Gulberg, Lahore. It calculates an ambulance route to an incident and recommends a reachable hospital by estimated travel time.

## 2. Problem statement

Given an ambulance location, an incident location, a directed road graph, and candidate hospitals, find a route with the lowest estimated travel time. Preserve one-way restrictions and parallel roads, do not use blocked edges, and make the second route end at the hospital selected by the system.

## 3. Objectives

- Obtain and cache a small real-world driving network.
- Model road intersections as nodes and directed road segments as edges.
- Store road length, speed information, and base travel-time estimates.
- Use A* to plan ambulance-to-incident and incident-to-hospital routes.
- Use historical traffic data only when its zone-level mapping to an edge is defensible.
- Recommend the reachable candidate hospital with the lowest estimated route time.
- Present both route legs, locations, distances, and times in a simple dashboard.

## 4. Scope

The application is a local academic prototype. It uses OSM road and place data, an interactive map, a historical dataset, and A*. It does not control an ambulance or connect to an emergency dispatch service. No verified live traffic provider, ambulance GPS, patient information, hospital capacity, or hospital availability is connected.

## 5. Data sources and licenses

### OpenStreetMap

OSMnx obtains the driving graph from OpenStreetMap. The network and mapped hospital places are community-maintained and can be incomplete or out of date. OSM data is licensed under the [Open Database License (ODbL)](https://www.openstreetmap.org/copyright); maps and derived materials should credit OpenStreetMap contributors.

### Historical traffic dataset

The project loads [`HaajraMumtaz/LahoreTrafficData`](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData) through Hugging Face Datasets and converts the train split to a Pandas DataFrame. The inspected, cleaned split contains 8,500 records. Its fields include origin/destination zones, road type, speed limit, distance, weather, time slot, and congestion multiplier. The dataset card states an Apache-2.0 license.

The dataset uses zone IDs that match the `zoneId` field in its companion GeoJSON. A record describes a zone-to-zone trip; it does not name an OSM road way or edge. This is why historical data is not applied to every road inside a zone. Local Kaggle datasets, if present, are not used by the active Candidate A dispatcher without a verified road-ID crosswalk.

## 6. PEAS description

| PEAS element | Description |
|---|---|
| **Performance** | Find reachable low-time routes; respect road direction and closures; match the selected hospital to the second route; report estimated time and distance. |
| **Environment** | Candidate A OSM road graph, selected zone polygons, ambulance location, incident, and candidate hospitals. |
| **Actuators** | Return A* routes and show route lines, markers, hospital recommendation, distance, and estimated time. |
| **Sensors** | User-selected coordinates, OSM road/place data, and historical zone-pair records. No live traffic observation is connected. |

## 7. Intelligent agent design

The system is a goal-based planning agent. The user supplies an ambulance start and incident goal. The agent maps both coordinates to nearby road nodes, calculates a route using edge time costs, and checks hospitals from the incident. It recommends the reachable hospital with the lowest estimated route time, then calculates the route to that hospital’s exact road access node. The agent plans routes; it does not control a physical ambulance.

## 8. Environment characteristics

The planning environment is:

- **Discrete:** the search moves between graph nodes.
- **Geographical:** nodes carry longitude and latitude, and edges follow OSM road geometry.
- **Directed:** road travel direction is represented.
- **Nondeterministic in real life:** actual travel times can differ from estimates.
- **Partially observable:** OSM tags do not report all current conditions, and no live feed is configured.
- **Mostly static in this prototype:** the cached road network is stable for a run. Historical scenario selection changes the contextual cost where a mapping is valid; it does not supply current traffic.

## 9. Study area and graph representation

Candidate A is the approved WGS84 core rectangle:

- West: `74.319185`
- East: `74.355856`
- South: `31.507129`
- North: `31.534385`
- Core area: approximately `10.52 km²`
- Download context: approximately `250 m` around the core

The study area was chosen as a compact demonstration region that includes representative road coverage from all six selected traffic zones without downloading their entire, much larger union. The original zone polygons remain separate from the rectangle. Zone 8 is not assumed to represent all of Gulberg.

The selected zone IDs and names from the source GeoJSON are:

| ID | Source name |
|---:|---|
| 8 | Gullberg, cantt |
| 2 | modelTown,FaisalTown, GardenTown, KotLakhpat, PindiRajputan |
| 6 | ferozepur spine |
| 23 | canal road |
| 9 | central gulberg |
| 19 | Ichra-kalma |

NetworkX represents roads as a directed `MultiDiGraph`. Multiple directed edges can connect the same pair of nodes, so a `MultiDiGraph` preserves parallel links rather than collapsing them. The extracted graph contains **2,017 nodes**, **4,960 directed edges**, and **2,791 direction-independent physical road signatures**. It has **16 parallel directed endpoint pairs** and **622 one-way-tagged directed edges**. There are **4 weakly connected components**; the largest has **2,001 nodes**. The components are retained and reported.

Road membership is computed by intersecting each road geometry with each original zone polygon. A road can belong to more than one zone. The Candidate A validation compared the stored membership against geometry intersections for the cached edges; no mismatch was found. There are **93 physical context-road signatures** outside all six polygons.

![Candidate A OSM road network and six-zone boundaries](../output/phase2_candidate_a_road_network.png)

## 10. Road attributes and base travel time

Every directed road edge preserves OSM geometry and available name, highway, way ID, and one-way tags. Positive road lengths are measured or read from OSM. A parseable `maxspeed` is used where present. When it is absent, a simple documented highway-type fallback estimates a speed.

In the validated snapshot, **4,738 of 4,960 directed edges (95.5%)** required estimated speeds, and **2,978 (60.0%)** lacked a road name. No invalid or non-positive length or estimated speed was found. A fallback speed is an estimate; it is not represented as a posted speed limit.

The base travel-time formula is:

```text
base_time_min = (road_length_m / 1000) / estimated_speed_kmh * 60
```

## 11. Historical traffic processing

`src/data/historical_congestion_lookup.py` groups records by origin zone, destination zone, time slot, and weather. It stores median congestion multipliers and observation counts. If a requested combination is missing, the lookup tries, in order:

1. Exact zone pair, time slot, and weather.
2. Zone pair and time slot.
3. Zone pair.
4. Overall historical median.
5. Neutral multiplier `1.0` if no data is available.

The selected time slot and weather are applied consistently to both route legs. The mapping step is conservative: an edge must have a suitable, unambiguous geometry-based zone-pair relationship. Ambiguous or context roads keep multiplier `1.0`. Same-zone roads also remain neutral when the source does not contain a supported same-zone pair.

For an eligible edge:

```text
historical_context_time_min = base_time_min * median_congestion_multiplier
```

The original base time is not overwritten. The dataset does not measure current traffic on a road; these costs are historical context only.

## 12. A* algorithm

A* ranks the frontier using:

```text
f(n) = g(n) + h(n)
```

- `g(n)` is the accumulated estimated travel time from the start node to `n`.
- `h(n)` is a lower-bound estimate of travel time from `n` to the goal.
- `f(n)` is the estimated total cost through `n`.

The heuristic uses great-circle distance and a safe lower-bound speed derived from usable graph edges. Straight-line distance cannot be longer than road distance, and the chosen speed is a valid upper limit on effective speed from the graph, so the estimate cannot overstate remaining time. If that bound cannot be established, A* uses `h(n)=0` and retains optimality with less search guidance.

For each directed neighbor pair, the algorithm chooses the least-cost usable parallel edge. It does not reverse one-way links. Blocked links are not expanded. If the goal cannot be reached, the API returns a clear no-route result.

## 13. Hospital selection logic

Hospital records come from the project’s OSM/Nominatim place loader. Their coordinates are snapped to nearby road nodes. The system runs A* from the incident to every candidate hospital access node, removes unreachable candidates, and selects the smallest estimated travel-time result. It then returns that route without substituting another hospital. The response includes the selected hospital’s access node so it can be checked against the second route destination.

The tested default recommendation was United Christian Hospital. Its route time was about **2.736 minutes**, compared with about **2.877 minutes** for Amanat Eye Hospital. The system has no evidence about hospital operating status or capacity.

## 14. System architecture and workflow

```mermaid
flowchart TD
    Input[Start, incident, time slot, weather] --> UI[Leaflet dashboard]
    UI --> API[FastAPI request validation]
    OSM[OSMnx driving graph and GraphML cache] --> Graph[Directed MultiDiGraph]
    Zones[Six original zone polygons] --> Membership[Geometry-based road memberships]
    Graph --> Membership
    HF[Hugging Face dataset] --> Lookup[Pandas historical median lookup]
    Membership --> Costs[Base time plus eligible historical context]
    Lookup --> Costs
    Costs --> Search[A* route service]
    API --> Search
    Search --> Response[Ambulance to incident]
    Search --> Compare[Route to each candidate hospital]
    Compare --> Hospital[Fastest reachable hospital]
    Hospital --> Transport[Incident to exact selected access node]
    Response --> API
    Transport --> API
    API --> UI
```

The implemented workflow is:

1. Load Candidate A from GraphML. On first run, download, annotate, and save it.
2. Load the historical dataset through the existing Hugging Face loader.
3. Load the original six zone polygons and use their geometry for memberships.
4. Calculate base times, then apply a median multiplier only when mapping is defensible.
5. Run A* from ambulance to incident.
6. Run A* from incident to every candidate hospital.
7. Select the reachable hospital with the smallest estimated travel time.
8. Run/return the route to that exact selected hospital access node.
9. Display both routes, estimates, scenario, and the historical/non-live status.

## 15. User interface

The FastAPI service serves an HTML/CSS/JavaScript dashboard with Leaflet. A user selects ambulance and incident points on the map, then chooses a time slot and weather scenario. The interface does not ask the user to choose an algorithm or hospital. It displays Candidate A roads, clipped views of the source zone boundaries, context roads, location markers, the two differently colored routes, each leg’s distance/time, the total, and the recommended hospital.

## 16. Experimental results

The default example uses Liberty Market as the ambulance location, the proposed Zone 2 coordinate as the incident, `evening_peak`, and `clear`.

| Result | Measured output |
|---|---:|
| Ambulance to incident distance | 3.565 km |
| Ambulance to incident estimated time | 5.386 min |
| Recommended hospital | United Christian Hospital |
| Incident to hospital distance | 2.080 km |
| Incident to hospital estimated time | 2.736 min |
| Total route distance | 5.645 km |
| Total estimated time | 8.123 min |
| Route edges with a non-neutral historical multiplier | 0 |

The Phase 2 distance-only checks also found directed paths of **3.553 km** to the incident, **2.000 km** to Amanat Eye Hospital, and **1.871 km** to United Christian Hospital. Those distances differ from the dispatch values because A* minimizes estimated time, not road distance.

Four requested time/weather scenarios were evaluated. The historical fallback counts changed, but the chosen routes and estimated route times did not change for this example. The route used no non-neutral historical multiplier. This is an actual limitation of the mapping coverage, not proof that historical conditions never matter elsewhere.

![Actual Candidate A A* route example with selected hospital](../output/phase7_candidate_a_dispatch.png)

## 17. Automated testing

The current `unittest` suite contains **59 tests**. The final run and specific areas checked are recorded in [System validation](SYSTEM_VALIDATION.md). Checks cover:

- Candidate A bounds, all six polygons, geometry-based memberships, road lengths/speeds, components, one-way links, and parallel edges.
- GraphML cache generation and reuse, including custom numeric and boolean attribute types.
- Dataset validation, zone ID compatibility, median/fallback behavior, time/weather categories, and missing combinations.
- A* direction, optimal costs on tested graphs, blocked/unreachable routes, and hospital ranking.
- Both route legs, exact selected-hospital endpoint, API validation, map data, and interface labels.

The run used `MPLBACKEND=Agg`. `pip check`, JavaScript syntax checking, and Python bytecode compilation were also run. No machine-learning accuracy score is reported because the current dispatcher has no trained ML predictor.

## 18. Limitations

- No verified live traffic observations, ambulance GPS, real dispatch integration, or actual incident feed.
- Zone-to-zone historical records lack individual road IDs. Many edges and tested route paths stay at base OSM estimates.
- Most graph edges lack posted speed values; fallback speeds are assumptions documented by highway type.
- The road graph has four weakly connected components. Some directed trips may have no path.
- Hospital capacity, emergency capability, and current operational status are unknown.
- OSM data and map tiles need internet access and can be incomplete or unavailable.
- The incident is a proposed demonstration point, not a real emergency.

## 19. Future work

Future work could use an authorized road-level traffic source with a verified OSM way-ID crosswalk, update travel times from actual observations, and validate the estimates against measured trips. Hospital status and emergency-service integrations would require reliable official sources and permissions. These are not part of the current implementation.

## 20. Conclusion

The project demonstrates real-world route planning with a directed OSM road graph, one A* implementation, historical-data context, and automatic hospital selection. It keeps the distinction between base speed estimates, historical data, simulated test conditions, and live observations clear. Its results are useful for an academic demonstration, but they are not operational emergency ETAs.
