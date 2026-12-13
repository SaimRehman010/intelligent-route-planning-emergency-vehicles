# Project Summary

## What the project does

Intelligent Route Planning for Emergency Vehicles is a small educational dispatch simulator. It represents a city as a road graph, chooses a route for an ambulance to an emergency using estimated travel time, recommends the fastest reachable hospital, and can recalculate when simulated road conditions change.

The map contains 20 intersections, roads with distance and normal travel-time values, two hospitals, and an emergency location. Roads can be normal, congested, or blocked. Congested roads receive an increased estimated travel time; blocked roads are excluded from route searches. The dashboard labels these conditions as simulated because the application does not receive live traffic data.

## What it uses

- **Python** for the application and search algorithms.
- **NetworkX** to represent intersections and roads as a graph.
- **Matplotlib** to draw the city, routes, traffic conditions, and ambulance position.
- **Tkinter** for the dispatch dashboard.
- **Pandas** to display algorithm comparison results.
- **scikit-learn** for an optional historical traffic-volume prediction experiment.

## Route planning

- **A\*** is the primary route planner and minimizes estimated travel time. Its scaled Euclidean heuristic is checked for validity; UCS is used if the heuristic is not valid.
- **Uniform Cost Search (UCS/Dijkstra)** independently verifies the selected route cost and supplies a fallback if needed.
- **Breadth-First Search (BFS)** remains available as an educational demonstration. It minimizes the number of roads, not travel time.
- The comparison program measures all three algorithms on shared normal, congested, and blocked-road scenarios. Timing values are medians of repeated runs.

## Dataset note

The included Kaggle traffic dataset can predict historical vehicle counts, but its four junction IDs cannot be reliably matched to this project's synthetic intersections. Its forecasts are therefore kept separate from route-time calculations. The other included datasets do not provide suitable road or intersection mappings for this city. Original datasets remain unchanged.

## Run the project

From the project root in PowerShell, activate the virtual environment and launch the dashboard:

```powershell
.\.venv\Scripts\Activate.ps1
python src\route_planner_interface.py
```

The command-line demonstration is `python src\main.py`. The algorithm comparison is `python src\algorithm_comparison.py`. Run the automated checks with:

```powershell
python -B -m unittest discover -s tests -v
```
