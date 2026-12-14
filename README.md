# Intelligent Emergency Route Planning System

**Academic prototype for time-aware emergency routing on the mapped Gulberg, Lahore road network.**

[Final academic report](docs/FINAL_PROJECT_REPORT.md) · [Viva preparation (58 questions)](docs/VIVA_PREPARATION.md) · [System validation](docs/SYSTEM_VALIDATION.md) · [Phase 6 measurements and screenshots](reports/Phase6_Performance.md)

A beginner-friendly emergency routing project. The project includes a real, directed OpenStreetMap drive graph around Liberty Market in Gulberg, Lahore, a FastAPI-backed web dispatch dashboard, and separate algorithm demonstrations. Dispatch chooses an estimated free-flow travel-time route using A*, checks it with UCS, and displays actual road geometry. The original synthetic city, Tkinter dashboard, and BFS teaching/comparison functions are preserved separately.

> **Scope:** This is a university project, not an operational emergency dispatch product. Roads and topology in the primary map come from OpenStreetMap, and travel times use free-flow estimates unless an authorized live feed is configured. No live feed, GPS feed, incident feed, or verified hospital availability is currently available.

## Phase 1: real Gulberg road network

`src/data/road_network.py` uses OSMnx to geocode Liberty Market, retrieve a 2,500 m radius **drive** network from OpenStreetMap, preserve its directed `MultiDiGraph` topology and parallel road edges, and save a GraphML cache at `data/processed/gulberg_liberty_drive_2500m.graphml`. The first run needs internet access to OpenStreetMap's Nominatim and Overpass services; later runs load the local GraphML file. The cache and OSMnx request cache are excluded from Git.

The current verified local snapshot has 4,320 OSM nodes, including 3,579 nodes with `street_count >= 3`, and 10,785 directed road edges (5,876 direction-independent road-connection signatures). Its node-coordinate bounds are latitude 31.489334-31.534281 and longitude 74.319792-74.372523. Of the directed edge records, 240 include a parseable OSM `maxspeed` tag; 10,545 use OSMnx estimates. Grouped physical connection signatures include 182 with at least one tagged speed and 5,694 without a tagged speed. OSMnx fills missing speeds from same-highway tagged values where possible and uses a graph-wide fallback for highway types without tagged values. Every edge records whether its speed is tagged or estimated; estimates are not presented as posted speed limits.

The OSM graph remains a directed multigraph. A* and UCS follow outgoing links, skip blocked edge records, and use the lowest-time available parallel edge for each adjacent node pair. A* uses straight-line great-circle distance divided by the maximum edge speed as a lower-bound time heuristic. The default demo routes from the node nearest Liberty Market to the node nearest Kalma Chowk. Both are real OSM-geocoded locations; the latter is a demonstration destination, not a claimed accident location.

OSM road geometry is shown with actual node coordinates in `src/data/visualize_road_network.py`, with OpenStreetMap attribution. The command-line entry point is `src/main.py`; the Phase 3 web dashboard is `src/web_dashboard.py`. The earlier Tkinter dashboard remains available as a synthetic-city research demo.

## Problem and objectives

An ambulance needs a low-time route from its current intersection to an emergency, then onward to a hospital. Each road has a distance and a simulated normal travel time. Congestion raises the time cost; a blocked road is never available to the search. The user does not select a search algorithm or hospital in the dispatch workflow.

- Model 20 intersections and 31 two-way roads as a NetworkX graph.
- Use A* to minimize the current estimated travel-time sum.
- Verify route costs with UCS/Dijkstra and fall back to UCS if the heuristic is unavailable or verification fails.
- Recommend the reachable hospital with the lowest current estimated travel time from the emergency.
- Show distance, travel-time estimate, alternative response routes, road conditions, and current ambulance position.
- Compare BFS, UCS, and A* on the same normal, congestion, and blockage scenarios using repeated timing measurements.
- Keep the existing Kaggle data local; use only the traffic-count dataset for a separate, optional traffic-volume forecasting exercise.

## City map and assumptions

The preserved generated 5-by-4 map has ambulance start intersection **1**, emergency intersection **13**, and hospitals **5** and **20**. It remains in `src/city_map.py` for the synthetic dashboard and existing algorithm comparisons. Roads are bidirectional, with illustrative distances and normal travel times; these are not used by the real Gulberg demo in `src/main.py`.

The fastest reachable hospital means fastest according to current simulated travel-time costs. Hospital capacity and availability are not present in the city graph and are therefore not estimated.

## Routing algorithms

- **A\*** is the primary route algorithm. On the OSM graph it adds elapsed travel time, `g(n)`, to a great-circle distance estimate divided by the maximum road speed, `h(n)`. If the geographic heuristic cannot be validated, dispatch uses UCS instead. On the preserved synthetic map, the existing scaled grid-distance heuristic is retained.
- **UCS / Dijkstra** finds the least current travel-time route. Dispatch runs it on the same problem as A* to verify the selected cost.
- **BFS** minimizes the number of road edges, not travel time. It is kept in the research tab as a teaching demonstration and is not used to make dispatch decisions.

`src/search_algorithms.py` now contains small compatibility wrappers around the dedicated implementations in `bfs.py`, `ucs.py`, and `astar.py`; it no longer contains a second copy of each algorithm.

## Congestion, roadblocks, and replanning

The dashboard and `src/road_conditions.py` use each edge's existing `condition` attribute:

- `normal`: restore its original travel time.
- `congested`: multiply normal travel time by **1.5**. This is an explicit simulated factor, not measured traffic.
- `blocked`: keep the edge visible in red, but all route searches skip it.

Changing a condition refreshes the route, alternative, and fastest reachable hospital. During movement, the ambulance remains at its current intersection while the route is recalculated.

## Kaggle dataset inspection and use

The Kaggle CSVs below remain local in the project root and are excluded from Git; no original dataset is changed.

| Dataset | Observed structure and quality | Relevance to this city |
| --- | --- | --- |
| `traffic.csv` | 48,120 rows; `DateTime`, `Junction`, `Vehicles`, `ID`; no missing or duplicate rows; hourly records from 2015-11 through 2017-06; `Junction` values 1–4. | Useful for a separate historical vehicle-count forecast. These IDs have no documented relationship to the generated 20-intersection map, so the predictions are **not** assigned to roads or used for routing. |
| `emergency_service_routing_with_timestamps.csv` | 368,065 rows and 24 columns; no duplicate rows; `Weather_Impact` is missing in about 70% of records. Contains `Response_Time`, `Distance_to_Incident`, and scenario categories, but no road, intersection, hospital, or route identifier. The measured correlation of `Distance_to_Incident` with `Response_Time` is about 0.001, and mean response time is nearly unchanged across traffic categories. | Not a defensible ETA model for this graph. Records cannot be matched to its roads; the response-time target shows little signal in the measured distance/traffic fields. No ETA model is trained from it. |
| `dataset_traffic_accident_prediction1.csv` | 840 rows; 14 columns including `Accident`, `Traffic_Density`, weather and driver fields; 42 missing values in each column (5%); 14 duplicate rows. | Can support a separate accident-classification exercise, but has no timestamp, route, road, or intersection IDs and no travel-time target. It is not used to set traffic or route costs. |

### Optional traffic-volume ML extension

`src/traffic_prediction.py` trains a beginner-friendly Random Forest regressor to estimate `Vehicles` from hour, weekday, month, junction ID, and observed lag counts (`1`, `24`, and `168` hours). It uses an earlier/later chronological train/test split, then compares against the 168-hour seasonal-lag baseline. Run it with:

```powershell
python .\src\traffic_prediction.py
```

On the checked local `traffic.csv`, the model used 37,956 training rows and 9,492 later test rows. Test metrics were approximately **MAE 2.98 vehicles**, **RMSE 4.87**, **R² 0.968**. The weekly-lag baseline measured **MAE 4.29**, **RMSE 7.11**, **R² 0.932**. These are historical traffic-count metrics, not route ETA or route-planning accuracy. The file ends in 2017, so its forecast is not current traffic.

### Optional Lahore traffic dataset from Hugging Face

The loader in `src/dataset_loader.py` retrieves `HaajraMumtaz/LahoreTrafficData` with `datasets.load_dataset` and caches it in the project-local `.cache/huggingface` folder. After installing requirements, run:

```powershell
python .\src\dataset_loader.py
```

It converts the `train` split to a Pandas DataFrame, validates the expected 17 columns, reports each column's type, missing values and examples, cleans numeric and categorical fields, and calculates an estimated historical trip duration as `distance_km / speed_limit_kmh * 60 * congestion_multiplier`. Weather, time slot and road type are retained for filtering. This derived value is historical, not a live observation.

The Hugging Face dataset includes a named zone GeoJSON. It identifies `central gulberg` as zone 9, allowing zone-level records touching that area to be recognized. The real OSM graph has geographical coordinates but no link from dataset records to OSM road-segment IDs; rows describe zone-to-zone trips rather than identified road segments. Therefore, its historical estimates are not assigned to individual graph edges or used by the emergency route planner. `estimate_historical_zone_trip` returns an estimate only for an exact zone pair represented in the dataset. Dataset details: [Hugging Face dataset page](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData).

The simplest valid path to using these counts in route weights is to provide a verified mapping from each source `Junction` to one or more actual graph roads, plus timestamped travel-time observations that calibrate vehicle counts to road delay. Until those links exist, applying the forecasts to any of the 31 synthetic roads would be an invented mapping, so the route planner labels road traffic **simulated** and does not use the ML output.

## Phase 2: zone-level historical traffic and model experiment

`src/data/historical_traffic.py` analyzes rows touching zone 9, which the published polygon names **central gulberg**. The currently cached dataset has 8,500 rows; 722 (8.49%) touch zone 9. Each row's historical estimated trip time is calculated as `distance_km / speed_limit_kmh * 60 * congestion_multiplier`. It groups those estimates by directed zone pair, time slot, weekday/weekend, weather, and construction. The generated PNG charts go in the ignored `output/historical_traffic` folder.

The Hugging Face repository's three geographical companions are inspected by running the module with `--inspect-geography`. The zoned GraphML contains 147,781 nodes and 384,477 directed edges, compared with 4,320 nodes and 10,785 directed edges in this project's 2.5 km drive graph. The two graph files share many OSM node and edge identifiers, and the project graph can be spatially intersected with the zone 9 polygon. However, the dataset rows identify origin/destination zones, not road or route IDs. The companion GeoPackage's `zoneId` field is 0 or missing for every edge. Thus this geography supports zone filtering and road coverage checks, but does **not** verify which individual roads the dataset's multipliers measured. No historical multiplier is applied to an OSM edge; unmapped OSM roads keep their original estimated travel times.

Run the separate historical analysis and optional companion-file check:

```powershell
python .\src\data\historical_traffic.py
python .\src\data\historical_traffic.py --inspect-geography
```

The geography check downloads the repository's three companions into `.cache/huggingface` if absent. The dataset card reports a repository size of about 253 MB, so the first geography check can require a substantial download.

`src/data/traffic_prediction.py` compares Ridge regression and Random Forest regression for `congestion_multiplier`. It groups the train/test split by directed zone pair (80/20), preventing the same origin/destination pair from appearing in both sets. Numeric imputation/scaling and categorical one-hot encoding are fitted within the training pipeline. It saves the fitted preprocessing/model pipeline to `models/historical_traffic_congestion.joblib` and metrics to `output/historical_traffic/model_metrics.json`. These are historical-context predictions, not observations of current traffic; they are not connected to OSM road-edge costs.

```powershell
python .\src\data\traffic_prediction.py
```

`src/services/traffic_service.py` keeps historical values, ML predictions, real-time observations, and simulated test values separately labeled. The current project's live provider status is **unavailable**. PSCA describes ITMS and camera-based traffic analytics but the public material reviewed did not document a public developer API or access method. Google Routes can return traffic-aware route durations, but requires an API key/OAuth and billing for production requests; exact live Lahore coverage has not been verified with an authenticated query. Its route response is not a full feed of this project's OSM edge costs. Current official documentation also lists no Pakistan coverage for TomTom Intermediate Traffic or HERE Traffic API. No live connector is enabled, and no real-time values are being supplied.

For optional provider setup guidance, see [.env.example](.env.example). It contains only an empty placeholder; no credential is required to run this project. The investigation and result details are in [reports/Phase2_Traffic_Integration.md](reports/Phase2_Traffic_Integration.md).

## Phase 3: emergency dispatch web dashboard

The dashboard in `src/web_dashboard.py` serves a responsive HTML/CSS/JavaScript interface from `src/web/` and a FastAPI JSON API. It loads the existing cached OSMnx `MultiDiGraph` once at startup, displays its roads and actual intersections on Leaflet/OpenStreetMap tiles, supports map-click snapping for the ambulance and emergency locations, and sends dispatch requests to the existing A*/UCS route planner. It shows alternative response routes and compares the reachable OSM-mapped hospitals by travel time from the emergency.

The two hospital facilities currently found inside the cached road coverage are Amanat Eye Hospital and United Christian Hospital. Their OSM features are cached locally at `data/processed/gulberg_hospitals.json`; the first run without that cache geocodes the named OSM places through Nominatim. Routes end at each facility's nearest mapped road node (18 m and 73 m away in this cache); the final access distance is not routed. Facility capacity and availability remain unknown.

Roads are displayed in neutral gray when no verified road-level observations are connected. Historical zone data and the historical ML model appear only in separate analytics cards. Phase 4 adds an optional authorized-feed adapter; when configured, the refresh button can update exact OSM-way matches and recalculate the selected route. No live provider is currently available, so the dashboard reports traffic as unavailable and uses baseline estimates. OSM tile attribution is shown on the map. This local prototype uses the public OpenStreetMap tile endpoint and should follow its [tile usage policy](https://operations.osmfoundation.org/policies/tiles/) if usage changes.

Start the dashboard from the project root in PowerShell:

```powershell
python .\src\web_dashboard.py
```

Then open `http://127.0.0.1:8000`. FastAPI's local endpoint reference is at `http://127.0.0.1:8000/docs`. Available endpoints include `/api/health`, `/api/map/network`, `/api/map/snap`, `/api/hospitals`, `/api/traffic`, `/api/dispatch`, `/api/route/recalculate`, and `/api/analytics`.

The dashboard screenshot is saved at [screenshots/gulberg-dispatch-dashboard.png](screenshots/gulberg-dispatch-dashboard.png).

## Phase 4: live traffic feed integration

The provider investigation did not find a public, authorized, road-level live feed for Gulberg with an OSM road identifier. PSCA and Lahore Traffic Police/Rasta describe operational or app-facing traffic information, but their public material does not expose an API contract for this project. Punjab's annual road traffic counts are historical volume data, not live speed or incident observations. Google Routes traffic-aware data has billing requirements and terms restricting its use with the dashboard's OpenStreetMap map. See [the Phase 4 investigation](reports/Phase4_Live_Traffic_Integration.md) for source-by-source findings and links.

`src/services/traffic_providers.py` implements a disabled-by-default JSON provider adapter. No provider is configured, no API key is needed for the application, and live road update count remains zero until an authorized feed with an exact OSM way ID or approved crosswalk is supplied. The dashboard labels traffic unavailable in the meantime and routes using OSMnx free-flow estimates. Historical and ML data remain separate.

For an authorized HTTPS feed that follows the schema in the Phase 4 report, set process environment variables before starting the app (do not paste credentials into source files):

```powershell
$env:GULBERG_TRAFFIC_FEED_URL = "https://provider.example/authorized-gulberg-feed"
$env:GULBERG_TRAFFIC_FEED_TOKEN = "<provider-issued-token-if-required>"
$env:GULBERG_TRAFFIC_PROVIDER = "Provider name"
$env:GULBERG_TRAFFIC_FEED_TIMEOUT_SECONDS = "8"
$env:GULBERG_TRAFFIC_FEED_CACHE_SECONDS = "60"
python .\src\web_dashboard.py
```

`.env.example` documents these optional settings; PowerShell environment variables must be set in the same terminal before starting the app.

The adapter validates timezone-aware timestamps (maximum age 10 minutes), positive speed/time values, provider identity, and verified closures. It matches OSM way IDs exactly and ignores unmatched observations. Numeric observed speeds or edge travel times change route cost; a category-only congestion observation colors a road but does not invent a delay value. Verified blockages are excluded from A*/UCS. Original edge distances and OSM free-flow weights remain available for comparison. Requests are cached for 60 seconds, and the dashboard refreshes every 60 seconds only after a live source has been successfully mapped. Manual refresh is always available.

Current live state: **no provider configured; zero real Gulberg roads updated**. Test feed records are generated in memory only and are not represented as real traffic.

## Data sources and information labels

The interface and reports distinguish these information types:

- **Actual mapped data:** road geometry, direction, coordinates, and mapped hospital locations from OpenStreetMap. This is real map data, but can be incomplete or outdated.
- **Historical data:** records from `HaajraMumtaz/LahoreTrafficData` and local Kaggle datasets. These support offline analysis only where fields permit. Zone-level records are not assigned to individual OSM edges.
- **Predicted data:** optional model estimates from historical records. Predictions are neither observations nor current road conditions.
- **Simulated data:** manually applied congestion/blockage scenarios, clearly identified for demonstrations and tests.
- **Live traffic observations:** none are connected in the validated setup. The optional feed adapter requires an authorized provider and exact OSM way matching; absent data is shown as unavailable.

Original Kaggle files are local-only, excluded from Git, and not changed by the project. Review each source's license and redistribution terms before sharing a local copy. The app does not require these files for the real OSM route demo. The Hugging Face dataset is downloaded and cached by its loader; first access needs internet. It is zone-level data and is not used as road-level traffic.

## Architecture and folder structure

```text
src/
  astar.py, ucs.py, bfs.py      # Separate readable search implementations
  route_planning.py             # Dispatch, UCS verification, hospitals, alternatives
  data/road_network.py          # OSMnx graph acquisition and GraphML cache
  data/historical_traffic.py    # Historical zone dataset analysis
  data/traffic_prediction.py    # Optional historical ML experiment
  services/                     # Traffic provider adapter and source labeling
  web_dashboard.py              # FastAPI application and API endpoints
  web/                          # HTML, CSS, JavaScript, Leaflet map
tests/                          # unittest coverage
docs/                           # Academic report, viva, system validation
reports/                        # Source investigations and performance results
screenshots/                    # Dashboard captures
data/                           # Local road graph and source data (not published)
```

Request flow: browser map and form → FastAPI endpoint → route-planning module → directed OSMnx/NetworkX graph → A* result independently cost-checked with UCS → JSON response rendered by the browser.

## Technologies

- Python 3
- NetworkX for the graph and search helpers
- OSMnx for the OpenStreetMap driving graph, geocoding, speed/time attributes, and GraphML cache
- FastAPI and Uvicorn for the local HTTP API and web server
- Leaflet.js for the interactive OpenStreetMap view
- HTML, CSS and JavaScript for the dashboard
- Matplotlib for the map and route display
- Tkinter for the desktop interface
- Pandas for comparison and dataset handling
- Hugging Face Datasets for optional cached Lahore historical traffic data
- scikit-learn and joblib for optional historical congestion model training and saving
- Python standard library modules such as `heapq`, `collections`, `statistics`, and `unittest`

## Installation on Windows (PowerShell)

From the project root in VS Code:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The application does not load `.env` automatically. `.env.example` documents optional variables; set them in the PowerShell session before launching, or use a local `.env` only with a separately configured loader. Never commit credentials.

If activation is blocked by the PowerShell execution policy, install and run through the virtual environment interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the project

Launch the real Gulberg dispatch dashboard (first run downloads the OSM graph and geocodes mapped hospital places):

```powershell
python .\src\web_dashboard.py
```

Open `http://127.0.0.1:8000` in a browser. The dashboard uses OSMnx free-flow speed estimates, not current traffic.

Equivalent explicit server command:

```powershell
python -m uvicorn web_dashboard:app --app-dir src --host 127.0.0.1 --port 8000
```

See the [Phase 6 performance report](reports/Phase6_Performance.md) for optimization timings, current limitations, and desktop/narrow viewport screenshots.

Run the command-line route demonstration separately:

```powershell
python .\src\main.py
```

Use `--start-node` and `--destination-node` to choose other OSM node IDs, or add `--no-map` to print route information without opening Matplotlib.

The preserved Tkinter dashboard still uses the original synthetic graph:

```powershell
python .\src\route_planner_interface.py
```

It remains available for the earlier simulated hospital, congestion, and algorithm-research demonstrations. It is not the real Gulberg map interface.

Other entry points:

```powershell
# Print an automatic A* dispatch and show the route map
python .\src\main.py

# Compare BFS/UCS/A* over normal, congestion, and blockage scenarios
python .\src\algorithm_comparison.py

# Change simulated road conditions in the terminal
python .\src\road_conditions.py

# Run the step-by-step terminal/Matplotlib ambulance simulation
python .\src\ambulance_simulation.py

# Demonstrate BFS separately
python .\src\bfs.py

# Evaluate the optional historical traffic-volume model
python .\src\traffic_prediction.py
```

## Algorithm evaluation

The comparison module uses identical start and emergency nodes per scenario and repeats each algorithm 21 times by default. It reports route travel time, distance, expanded nodes, and median execution time. Scenarios include normal roads, congestion on road 2–3, and road 2–3 blocked. A lower expansion count does not guarantee lower measured execution time; timings depend on the machine and Python process.

Run the project checks with:

```powershell
python -m unittest discover -s tests -v
```

Final validation on 14 December 2026: **55 tests passed in 85.220 seconds**. `node --check src/web/static/app.js`, `python -m compileall -q src`, and `python -m pip check` also passed. See [system validation](docs/SYSTEM_VALIDATION.md) and [performance report](reports/Phase6_Performance.md) for scope, measurements, and caveats.

## Screenshots

![Gulberg emergency dispatch dashboard](screenshots/gulberg-dispatch-dashboard.png)

![Desktop dashboard after Phase 6](screenshots/phase6-dashboard-desktop.jpg)

![Narrow dashboard viewport after Phase 6](screenshots/phase6-dashboard-mobile.jpg)

## Project files

- `src/web_dashboard.py`: FastAPI endpoints and the local emergency dispatch web application.
- `src/web/index.html`, `src/web/static/styles.css`, `src/web/static/app.js`: dashboard layout, styling, Leaflet map, and API integration.
- `src/data/places.py`: OSM/Nominatim hospital lookup, local cache, and nearest network access node.
- `src/data/road_network.py`: OSMnx download, local GraphML cache, real road attributes, and graph summary.
- `src/data/historical_traffic.py`, `src/data/traffic_prediction.py`: zone-level historical traffic analysis and congestion model evaluation.
- `src/services/traffic_service.py`: separate historical, model-predicted, simulated, and live traffic source labels.
- `src/data/visualize_road_network.py`: map drawing from OSM geometry and coordinates.
- `src/graph_utils.py`: directed and multi-edge helpers shared by search algorithms.
- `src/city_map.py`: preserved generated 20-node, 31-road city graph for synthetic demos.
- `src/astar.py`, `src/ucs.py`, `src/bfs.py`: the single implementations of the three searches, with their standalone teaching entry points.
- `src/route_planning.py`: A* route selection, UCS cost verification, fastest reachable hospital recommendation, and alternative route generation.
- `src/road_conditions.py`: simulated edge-condition updates and terminal controls.
- `src/route_planner_interface.py`: preserved earlier Tkinter synthetic-city dashboard and research tab.
- `src/algorithm_comparison.py`: repeated algorithm measurements and BFS demonstration helper.
- `src/traffic_prediction.py`: optional local Kaggle traffic-count model; not a live traffic feed and not applied to the synthetic roads.
- `src/search_algorithms.py`: compatibility wrappers for older route helper imports.
- `src/main.py`: real Liberty Market to Kalma Chowk command-line route demonstration.
- `src/visualize_map.py`: map rendering used by the command-line demonstration.
- `src/ambulance_simulation.py`: step-by-step ambulance simulation.
- `reports/Intelligent_Route_Planning_Project_Report.docx`: the existing university report and viva questions.
- `requirements.txt`: external Python packages.

## Known limitations

- No verified live road-level traffic provider is configured; current ETA is based on estimated free-flow road times.
- OSM speed tags are missing for most edges; OSMnx estimates are not posted limits.
- Historical zone traffic and model predictions cannot be mapped to individual road segments with current identifiers.
- Hospital capacity and operational availability are unknown; mapped locations are not confirmation of current service.
- The prototype does not ingest ambulance GPS, provide certified dispatch, or replace emergency-service judgment.
- The map tiles need an internet connection and must be used under the OpenStreetMap [tile usage policy](https://operations.osmfoundation.org/policies/tiles/).

## GitHub preparation

`.gitignore` excludes `.env`, virtual environments, datasets/CSV files, downloaded maps and caches, model artifacts, generated outputs, and IDE files. No API keys are required for normal operation. Before publishing, inspect `git status --short` and `git diff --cached`, ensure no local data or credentials are staged, and verify each dataset's license. The connected Git remote currently points to `https://github.com/SaimRehman010/intelligent-route-planning-emergency-vehicles.git`; the requested publication name `Intelligent-Emergency-Route-Planning` differs. Confirm the destination repository belongs to this project before changing a remote or publishing. No push has been performed.

After confirming the GitHub repository is the intended one, review and commit locally:

```powershell
git status --short
git diff --check
git add .gitignore .gitattributes .env.example README.md requirements.txt src tests docs reports screenshots
git status --short
git diff --cached --stat
git diff --cached
git commit -m "Prepare emergency route planning project for academic release"
git remote -v
```

Only after verifying the target remote, push the branch:

```powershell
git branch --show-current
git push -u origin HEAD
```

If creating the specifically named public repository is intended and it does not already exist, check first with `gh repo view SaimRehman010/Intelligent-Emergency-Route-Planning`. Create it only after confirming it is not an unrelated repository; then set the intended remote and push. Do not publish cached data, local datasets, private credentials, or large model files.

CSV files, downloaded graph/cache files, backups, virtual environments, bytecode, local model outputs, and IDE-specific files are ignored by Git. The first OSM graph download needs internet access; a cached run does not require it. No paid API or API key is used.
