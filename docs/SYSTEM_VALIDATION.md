# System Validation Report

**Project:** Intelligent Emergency Route Planning for Gulberg, Lahore
**Validation date:** 20 December 2026
**Result:** 46 automated tests passed.
**Scope:** Cached OpenStreetMap road graph, A* route planning, emergency dispatch and two-leg route display.

## Summary

The simplified project uses A* as its route planner. It finds an ambulance-to-incident route, then plans from the incident node to a reachable hospital access node. The fastest reachable hospital can be recommended automatically, or the operator can select one. The ambulance leg and hospital leg are drawn separately on the same map.

The tested cached Gulberg road graph contains 4,320 road nodes and 5,876 physical road links. It is a directed OpenStreetMap drive graph. Estimated travel times use OSM road speed attributes and documented fallback estimates where tags are absent. No verified live traffic feed is configured, so the dashboard correctly reports that live traffic is unavailable.

## Automated tests

The complete test command was:

```powershell
python -m unittest discover -s tests -v
```

Result: **46 tests passed in 74.539 seconds; no failures.**

Coverage included:

- Cached road graph loading, coordinates, directed roads, positive distances and map route geometry.
- A* travel-time route calculation and agreement with an independent Dijkstra/UCS cost check.
- Admissibility of the geographic heuristic and handling of blocked edges.
- Validated traffic source labels and graceful behavior when live traffic is unavailable.
- Dispatch API and frontend assets.
- Six two-leg dispatch cases: default hospital recommendation, selecting either hospital, fallback when a hospital is unreachable, changing the incident, and route recalculation after a road closure.
- Route endpoints, selected hospital access node, travel time and distance.

## Visual browser check

The local dashboard was opened at `http://127.0.0.1:8001/` and the default dispatch was run. The map visibly drew the ambulance-to-incident route in blue and the incident-to-hospital route in green. The two journey cards showed:

| Leg | Selected path endpoints | Estimated time | Distance |
|---|---|---:|---:|
| Ambulance → incident | `300852189 → 4086946395` | 3.9 min | 3.03 km |
| Incident → United Christian Hospital | `4086946395 → 5843541873` | 2.5 min | 2.13 km |

These are the dashboard's estimates for the cached OSM graph and its current speed assumptions, not live travel-time observations.

## Scenario outcomes

- **Hospital recommendation:** The app selected the fastest reachable hospital for the incident in the tested default scenario.
- **Manual hospital selection:** Selecting a different reachable hospital changed the exact second-leg destination and caused that leg to be recalculated.
- **Hospital unreachable:** When a candidate hospital was disconnected, the app recommended the next reachable option.
- **Incident changed:** Changing the incident caused both route legs to be planned again.
- **Road closed:** A* avoided blocked road edges and selected an alternate path when one existed.
- **No route:** The dispatch flow handles unreachable endpoints without reporting a successful route.

## Current data and limitations

- Road geometry is from the locally cached OpenStreetMap graph; map tiles require an internet connection in the browser.
- Travel times are estimates based on OSM speed data or documented estimates, not observed current traffic.
- The Lahore historical traffic dataset is not mapped to individual road edges and does not supply live observations. It is not used to assign road-specific current weights in this simplified application.
- Hospital operational status and capacity are unknown and are not inferred.
- Simulated conditions must remain clearly labelled as simulated; they are not presented as observations.
- BFS, UCS, ML traffic prediction and algorithm comparison source modules were removed from the active application. A* is the emergency planner; UCS is used by tests as an independent cost check.

## Startup and final checks

Start from the project root using the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn web_dashboard:app --app-dir src --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. If that port is already in use, choose another port, such as `8001`, and open the corresponding local address.

The full unit test suite passed. The dashboard was also exercised in a browser, where both route legs and their separate colors, markers, time and distance were confirmed visually.
