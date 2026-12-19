# Intelligent Emergency Route Planning for Gulberg, Lahore

A simple Python route-planning application for a simulated ambulance trip through real mapped roads in Gulberg, Lahore. The dashboard uses A* to calculate **Ambulance → Incident**, selects the reachable hospital with the lowest estimated travel time from the incident, then runs A* again for **Incident → Selected Hospital**. It displays the two road-following routes in blue and green.

This is an academic demonstration. It does not dispatch a real vehicle and it has no verified live traffic source or hospital availability feed.

## What it does

- Loads the directed OpenStreetMap driving graph around Liberty Market with OSMnx and caches it as GraphML.
- Snaps ambulance and incident map clicks to nearby road nodes.
- Uses A* travel-time search for both journey legs and respects one-way roads and blocked links.
- Compares route costs to every reachable mapped hospital and recommends the fastest; an operator can choose a different reachable hospital.
- Recalculates both legs when a location changes and recalculates the hospital leg when hospital selection changes.
- Draws the returned OSM road geometry, ambulance and incident markers, mapped hospital road-access markers, and basic traffic status.
- Keeps historical Lahore zone data separate from road-level route costs.

## Information sources

- **Mapped road and place data:** OpenStreetMap via OSMnx/Nominatim. These community-maintained records may be incomplete or out of date. Hospitals are mapped locations; capacity and availability are unknown.
- **Estimated travel times:** OSM/OSMnx road speeds and lengths. Speeds without a posted `maxspeed` tag are estimates.
- **Historical traffic:** `HaajraMumtaz/LahoreTrafficData`, loaded by `src/dataset_loader.py` and analyzed separately by `src/data/historical_traffic.py`. The dataset has 8,500 records; 722 touch zone 9 (Central Gulberg). Its records name zone pairs, not the individual OSM road links, so its multipliers are not applied to road weights.
- **Live traffic:** unavailable unless an authorized provider is configured with validated OSM way IDs. No live provider is configured in the normal setup.
- **Simulated conditions:** the small `road_conditions.py` helper supports explicit normal, congested, and blocked values for tests or simple scenarios. These are not real observations.

Kaggle source data and original datasets are not edited or included in Git. Review the source licenses before distributing copies. The Hugging Face loader downloads/caches its dataset on first use, which requires internet access.

## A* route planning

For a node `n`, A* uses `f(n) = g(n) + h(n)`. `g(n)` is estimated travel time already accumulated. `h(n)` uses straight-line geographic distance times a safe lower-bound time-per-distance value derived from the road graph. The straight-line distance cannot exceed road distance, making the heuristic admissible. If the graph cannot support a valid estimate, the heuristic becomes zero while the search still runs as A*.

The application uses A* as its only route-search algorithm. BFS, UCS/Dijkstra, algorithm comparisons, and the older synthetic-city interfaces have been removed from the active source tree.

## Project structure

```text
src/
  astar.py                       # A* search and admissible geographic heuristic
  route_planning.py              # One route leg and fastest reachable hospital
  graph_utils.py                 # Directed roads and parallel-edge selection
  road_conditions.py             # Small normal/congested/blocked helper
  main.py                        # Command-line two-leg A* demonstration
  dataset_loader.py              # Historical Lahore dataset loader
  data/
    road_network.py              # OSMnx network download and local GraphML cache
    places.py                    # Hospital lookup and road-access node mapping
    historical_traffic.py        # Separate historical zone analysis
    visualize_road_network.py    # Actual OSM road geometry plotting
  services/
    traffic_providers.py         # Optional validated road-level feed adapter
    traffic_service.py           # Traffic source labels and validation
  web_dashboard.py               # FastAPI backend and map API
  web/                           # Simple browser dashboard
tests/                           # A* route, dispatch, data, and traffic checks
docs/                            # Academic report, viva, and validation notes
reports/                         # Earlier data-source and performance investigations
screenshots/                     # Dashboard examples
backups/phase7_simplification_20261220/  # Pre-cleanup source backup (local, ignored)
```

## Install on Windows

Open PowerShell in VS Code and run from the project directory:

```powershell
cd "D:\AI Project"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `.venv` already exists, skip `py -m venv .venv` and install requirements with its interpreter as shown above.

## Run the dashboard

```powershell
cd "D:\AI Project"
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

Keep the terminal open and visit [http://127.0.0.1:8000](http://127.0.0.1:8000). First launch on a fresh project copy needs internet access to obtain the road graph and mapped hospitals. Later launches use local caches. If port 8000 is busy, stop the other server with Ctrl+C before restarting.

The command-line A* demonstration prints both leg summaries and opens a map:

```powershell
.\.venv\Scripts\python.exe .\src\main.py
```

Optional node and hospital selection:

```powershell
.\.venv\Scripts\python.exe .\src\main.py --start-node 300852189 --incident-node 4086946395 --hospital-id "node:5255673574"
```

Add `--no-map` to print the route without opening Matplotlib. Inspect the historical dataset separately with:

```powershell
.\.venv\Scripts\python.exe .\src\dataset_loader.py
.\.venv\Scripts\python.exe .\src\data\historical_traffic.py
```

## Optional traffic feed settings

The application does not load `.env` automatically. For an authorized JSON feed only, set these variables in the same PowerShell window before starting the dashboard. The feed must provide timestamps and exact OpenStreetMap way IDs (or a documented crosswalk):

```powershell
$env:GULBERG_TRAFFIC_FEED_URL = "https://provider.example/authorized-feed"
$env:GULBERG_TRAFFIC_FEED_TOKEN = "<provider-issued-token-if-required>"
$env:GULBERG_TRAFFIC_PROVIDER = "Provider name"
$env:GULBERG_TRAFFIC_FEED_TIMEOUT_SECONDS = "8"
$env:GULBERG_TRAFFIC_FEED_CACHE_SECONDS = "60"
.\.venv\Scripts\python.exe .\src\web_dashboard.py
```

Leave the variables unset when no approved provider is available. Never put a real credential in source files or commit it. `.env.example` contains empty placeholders only.

## Tests

```powershell
cd "D:\AI Project"
$env:MPLBACKEND = "Agg"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check .\src\web\static\app.js
```

The tests check A* optimal costs, directed edges, road closures, hospital routing, traffic-provider validation, and the six dispatch scenarios described in [the validation report](docs/SYSTEM_VALIDATION.md).

## Screenshots

![Gulberg dispatch dashboard](screenshots/phase6-dashboard-desktop.jpg)

![Narrow dashboard layout](screenshots/phase6-dashboard-mobile.jpg)

## Key documentation

- [Final project report](docs/FINAL_PROJECT_REPORT.md)
- [Viva preparation](docs/VIVA_PREPARATION.md)
- [System validation](docs/SYSTEM_VALIDATION.md)
- [Traffic-source investigation](reports/Phase4_Live_Traffic_Integration.md)

## Known limitations

- No verified live traffic feed is configured. Route times are OSM/OSMnx estimates, and traffic conditions are unknown where no observation exists.
- Historical data is zone-based and cannot be assigned to individual road links with the available identifiers.
- Hospital capacity, operation status, ambulance GPS, and emergency-service integration are unavailable.
- The hospital route ends at the nearest mapped road access node. The hospital location can be a short distance from that node; the dashboard shows the snap distance.
- OpenStreetMap map tiles need internet access and must follow the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
- The local cached road graph, Kaggle datasets, Hugging Face cache, and old ML artifact are not published. A pre-cleanup source backup is kept under the ignored `backups` directory.
