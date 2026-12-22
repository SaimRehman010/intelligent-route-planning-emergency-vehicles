# Phase 4 — Congestion-aware A* emergency routing

The Candidate A dispatch service uses A* as its only route-search algorithm. It operates on the directed Phase 2 `MultiDiGraph`, applies the Phase 3 historical lookup once for the selected time slot and weather, and uses the resulting edge time for both dispatch legs.

## Route cost and heuristic

Each edge retains its Phase 2 base time in minutes. The Phase 3 lookup is stored separately as `historical_congestion_multiplier`, with its observation count and match level. A separate `historical_context_time_min` is calculated as:

```text
base_travel_time_min * historical_congestion_multiplier
```

The base time is not overwritten. Roads with ambiguous zone mapping, context roads, and single-zone roads without same-zone observations keep a multiplier of 1.0.

A* uses `g(n)` as accumulated adjusted travel time and `f(n) = g(n) + h(n)`. Its geographic heuristic uses great-circle distance divided by the fastest effective speed among usable edges. This is an admissible lower bound. If the graph's coordinate system, edge lengths, or costs do not support a safe bound, the search uses `h(n) = 0`.

The implementation follows outgoing directed edges only. It skips blocked or invalid-cost edges and chooses the cheapest usable parallel edge for each outgoing node pair, retaining the chosen key in the returned route.

## Example dispatch

Command used:

```powershell
cd "D:\AI Project"
.\.venv\Scripts\python.exe -m src.emergency_dispatch --time-slot evening_peak --weather clear
```

Measured on the current cached Candidate A graph and candidate location cache:

| Leg / hospital option | Road distance | Estimated travel time |
|---|---:|---:|
| Liberty Market to proposed incident | 3.565 km | 5.39 min |
| Incident to United Christian Hospital | 2.080 km | 2.74 min |
| Incident to Amanat Eye Hospital | 2.456 km | 2.88 min |
| Two selected legs combined | 5.646 km | 8.12 min |

United Christian Hospital was recommended because its directed road route from the incident had the lowest estimated travel time. The return leg ends at that exact hospital's snapped node. These are historical-context and OSM-speed estimates, not live traffic ETAs. Hospital capability and availability are not verified.

## Tests

`tests/test_candidate_a_routing.py` covers directed and one-way behavior, unreachable routes, blocked edges, parallel-edge selection, congestion-adjusted route choice, all four historical lookup fallback levels, preserving the base time, travel-time-based hospital choice, and no-reachable-hospital handling.

The full project test suite passed: **55 tests**. Rerun all tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

No UI changes or additional route-search algorithms were added.
