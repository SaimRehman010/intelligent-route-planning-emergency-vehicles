# Phase 6 – Performance and Reliability Report

**Run date:** 14 December 2026
**Machine and environment:** Windows, project `.venv`, cached Gulberg OpenStreetMap graph (4,320 nodes, 10,785 directed edges).
**Traffic status:** No live traffic provider is configured. Route costs use the graph's free-flow estimates.

## Changes made

- Parsed GraphML is cached in process by file version. Every caller still gets an isolated graph copy so one dispatch cannot alter another caller's graph.
- A* now computes its admissible time-per-distance scale in one edge pass and `plan_leg` passes that prepared heuristic into A*. The heuristic uses each open edge's current travel-time/distance ratio and straight-line distance. Invalid costs or missing coordinates make A* use a zero heuristic, preserving UCS-equivalent optimality.
- `best_open_edge` filters blocked edges and selects the cheapest parallel edge without allocating a temporary list.
- Alternative routes are generated in travel-time order with `networkx.shortest_simple_paths`. The temporary directed graph keeps one cheapest unblocked edge for each ordered node pair, preserving one-way restrictions. Route distance and time are then read from the original graph.
- Live-feed observations are indexed by OSM way ID once per update instead of scanning every road for every observation.
- The dashboard builds and serializes its GeoJSON once at startup and again only when mapped conditions or observation timestamps change. The map endpoint returns cached bytes with gzip compression.
- Leaflet draws roads and intersections on a Canvas renderer. Intersection dots appear at zoom 17 and above; this keeps the area overview clearer while retaining intersections at street zoom.
- Traffic and historical dataset/model loading use in-process caches. DataFrame callers receive a copy. The browser has a 20-second request timeout, and traffic provider timeout/cache intervals can be configured in `.env`.
- The mobile dispatch form now stacks fields in a single column. Repeated traffic refreshes no longer refetch or redraw the road map unless observations changed.

## Measured performance

Search and graph measurements used seven runs and median wall time. API timings used seven sequential HTTP requests to the local running dashboard and median wall time. API timing includes local serialization, compression, and transfer; the map response body was decoded by the benchmark client.

| Operation | Phase 6 baseline | After optimization | Change |
|---|---:|---:|---:|
| A* search, same default trip | 113.29 ms | 76.43 ms | 32.5% faster |
| UCS search, same default trip | 32.25 ms | 25.17 ms | 21.9% faster |
| Alternative route generation, 36-node trip | 1,326.81 ms | 231.96 ms | 82.5% faster |
| `/api/health` | Phase 5: 182.30 ms | 1.64 ms | 99.1% lower |
| `/api/map/network` | Phase 5: 1,479.52 ms | 134.52 ms | 90.9% lower |
| `/api/route/recalculate` | Phase 5: 1,217.40 ms | 320.82 ms | 73.6% lower |
| `/api/traffic` | Phase 5: 6.65 ms | 1.92 ms | 71.1% lower |
| `/api/traffic/refresh` | Phase 5: 6.65 ms | 1.66 ms | 75.0% lower |
| Cached GraphML load vs isolated in-process copy | 272.75 ms | 284.25 ms | No measurable speedup |
| Historical dataset first load vs cached DataFrame copy | 4,986.74 ms | 1.47 ms | 99.97% lower |

The API figures from Phase 5 are the previous validation report's recorded medians; local runs can vary. Current `/api/map/network` responses contain 3,872,152 decoded bytes and use gzip (`Content-Length: 329,628`), reducing transfer size by about 91.5%.

The GraphML template cache prevents repeated XML parsing, but producing an isolated copy costs about as much as parsing the file on this machine. This is reported as no measurable load-time gain. Likewise, the isolated GeoJSON feature-builder microbenchmark was noisy (261 ms before, 432 ms after); the improvement is in cached serialization and compressed HTTP delivery, not in feature construction itself.

## Validation

- Full final test suite: **55 tests passed in 85.220 seconds** (`unittest discover`). This includes the graph cache, response assertions, route alternatives, end-to-end dispatch scenarios, traffic provider errors, and historical data checks.
- JavaScript syntax check (`node --check src/web/static/app.js`), Python compile check (`python -m compileall -q src`), and dependency consistency check (`pip check`) passed.
- Real graph A* and UCS costs remain equal for the default route; directed edge behavior and blocked-road exclusion remain covered by tests.
- Local dashboard was loaded in Chrome at desktop size and at a narrow CSS viewport (~630 px, achieved in a 788 px browser window at 125% zoom). Dispatch, route rendering, hospitals, analytics, and the no-live-feed status were visually inspected.

Screenshots:

- Desktop: [`screenshots/phase6-dashboard-desktop.jpg`](../screenshots/phase6-dashboard-desktop.jpg)
- Narrow viewport: [`screenshots/phase6-dashboard-mobile.jpg`](../screenshots/phase6-dashboard-mobile.jpg)

## Remaining limitations

- No authorized, verified live Gulberg traffic feed is configured. Traffic cards correctly show that road conditions are unknown; no live status or closure is fabricated.
- The map tiles require an internet connection to OpenStreetMap. The cached road graph remains available locally.
- Road speeds without OSM `maxspeed` tags are OSMnx estimates, not posted speed limits.
- Historical Lahore traffic records are zone-level and cannot be assigned to individual road edges without a verified crosswalk.
- Hospital capacity and real-time availability are unavailable and are displayed as unknown.
- Alternative paths use the fastest distinct node sequences and do not currently report an expanded-node count; the dashboard displays only their route distance and estimated time.
- The browser uses a locally configured optional JSON traffic-feed adapter. It is not a provider-specific Punjab or Google integration.
