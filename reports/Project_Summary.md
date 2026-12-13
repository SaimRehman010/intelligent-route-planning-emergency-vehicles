# Project Summary

## What the project does

Intelligent Route Planning for Emergency Vehicles is a small educational dispatch project. Its primary route demo now uses an actual OpenStreetMap driving graph around Liberty Market, Gulberg, Lahore. It selects a route by estimated free-flow travel time and displays its OSM geometry. The previous synthetic city and its simulated hospital/traffic dashboard remain available as a separate research demonstration.

The real map preserves OpenStreetMap's directed multi-edge road topology and coordinates. OSM edge lengths and speed attributes provide free-flow time estimates; missing posted speeds are estimated by OSMnx from road type. This project has no live traffic data. In the separate synthetic demo, roads can be normal, congested, or blocked; those conditions are simulated.

## What it uses

- **Python** for the application and search algorithms.
- **NetworkX** to represent intersections and roads as a graph.
- **OSMnx** to retrieve, cache, and process the real OpenStreetMap drive graph.
- **Matplotlib** to draw the city, routes, traffic conditions, and ambulance position.
- **Tkinter** for the dispatch dashboard.
- **Pandas** to display algorithm comparison results.
- **scikit-learn** for an optional historical traffic-volume prediction experiment.

## Route planning

- **A\*** is the primary route planner and minimizes estimated travel time. On the real OSM graph it uses great-circle distance and the graph's maximum speed to form a lower-bound travel-time estimate; UCS is used if the heuristic is not valid.
- **Uniform Cost Search (UCS/Dijkstra)** independently verifies the selected route cost and supplies a fallback if needed.
- **Breadth-First Search (BFS)** remains available as an educational demonstration. It minimizes the number of roads, not travel time.
- The comparison program measures all three algorithms on shared normal, congested, and blocked-road scenarios. Timing values are medians of repeated runs.

## Dataset note

The included Kaggle traffic dataset can predict historical vehicle counts, but its four junction IDs cannot be reliably matched to project roads. Its forecasts are therefore kept separate from route-time calculations. The Hugging Face dataset maps zone 9 to central Gulberg at the zone level, but it does not identify individual road segments; its historical estimates are not applied to OSM edge weights. Original datasets remain unchanged.

The optional `src/dataset_loader.py` retrieves `HaajraMumtaz/LahoreTrafficData` using Hugging Face Datasets and caches it under `.cache/huggingface`. It validates and processes its zone, road, speed, distance, weather, time-slot, and congestion fields. Its zone GeoJSON identifies zone 9 as central Gulberg, which supports zone-level filtering. It does not identify individual segments in the synthetic graph, so its historical travel-time estimates are not used as graph edge costs or represented as live traffic.

## Run the project

From the project root in PowerShell, activate the virtual environment and launch the real OSM route demo:

```powershell
.\.venv\Scripts\Activate.ps1
python src\main.py
```

The first run retrieves the OSM graph and caches it as GraphML. The preserved synthetic dashboard is `python src\route_planner_interface.py`.

The command-line demonstration is `python src\main.py`. The algorithm comparison is `python src\algorithm_comparison.py`. Run the automated checks with:

```powershell
python -B -m unittest discover -s tests -v
```
