# Intelligent Route Planning for Emergency Vehicles

A beginner-friendly Python project that models a small city as a road graph and plans emergency vehicle routes. It demonstrates Breadth-First Search (BFS), Uniform Cost Search (UCS/Dijkstra), and A* Search, with an interactive map, simulated road conditions, and route replanning.

## Problem statement

An ambulance needs to travel through a city to an emergency location and then to a hospital. Roads have different travel times, and congestion or roadblocks can change which route is best. The project models these situations and compares basic search algorithms.

## Objectives

- Represent about 20 intersections and their connecting roads as a graph.
- Find routes to an emergency location or hospital.
- Compare an unweighted search with searches that minimize travel time.
- Simulate congestion and blocked roads and recalculate routes after changes.
- Show the road network, locations, routes, and search results visually.

## City model

The map is a 5-by-4 grid with 20 intersections and 31 roads. Intersections are graph nodes and roads are edges. Each road stores a distance, a normal travel time, a current travel time, and a `condition` attribute. The default ambulance start is intersection 1, the emergency is intersection 13, and hospitals are intersections 5 and 20.

## Algorithms

- **BFS (`src/bfs.py`)** explores roads in layers and returns a route with the fewest edges. It does not minimize travel time, because it treats each road step equally.
- **UCS / Dijkstra (`src/ucs.py`)** uses a priority queue and returns the reachable hospital route with the lowest sum of road travel times.
- **A* (`src/astar.py`)** uses the same travel-time cost as UCS and prioritizes nodes using `f(n) = g(n) + h(n)`. Here, `g(n)` is the time already spent and `h(n)` is an admissible estimate of the time remaining. The implementation scales straight-line distance by a lower bound on road time.
- **Shared route helpers (`src/search_algorithms.py`)** provide the BFS, UCS, and A* functions used by the command-line demonstration in `src/main.py`.

UCS and A* aim to minimize travel time. BFS is included as a simple baseline and can choose a slower route when edge costs differ.

## Congestion, roadblocks, and replanning

Road conditions are stored directly on each graph edge in its `condition` field:

- `normal`: travel time is restored to its original value.
- `congested`: travel time is doubled.
- `blocked`: search algorithms skip that edge, so routes cannot use it.

Use `src/road_conditions.py` to enter road changes in the terminal, or use the traffic controls in `src/route_planner_interface.py`. The interface and ambulance simulation recalculate a route when the conditions change.

## Technologies

- Python 3
- NetworkX for the graph and graph operations
- Matplotlib for city and route visualizations
- Pandas for the algorithm comparison table
- Tkinter for the desktop interface (included with most standard Windows Python installations)
- Python standard library modules including `heapq` and `collections`

The Kaggle CSV files in the local project folder are not loaded by the current classical search implementation. They are intentionally excluded from Git; no machine learning extension is included in this version.

## Installation on Windows

Open this folder in VS Code, then open a PowerShell terminal in the project root. Create and activate a virtual environment and install the requirements:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell prevents activation, use the virtual environment's Python directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the project

Run the main demonstration and display the city map with the A* route:

```powershell
python .\src\main.py
```

Open the desktop route planner:

```powershell
python .\src\route_planner_interface.py
```

Other useful modules:

```powershell
# Compare BFS, UCS/Dijkstra, and A* for a start-emergency-hospital mission
python .\src\algorithm_comparison.py

# Interactively update roads and recalculate the route
python .\src\road_conditions.py

# Run the step-by-step ambulance simulation
python .\src\ambulance_simulation.py
```

For the road conditions command, enter a road pair and condition, for example `13 14 congested`, or enter `q` to quit. In the GUI, choose the start, emergency, hospital, and algorithm, then use the road controls and start button.

## Example results

With the default map and all roads normal, the main demonstration finds this route from intersection 1 to emergency intersection 13:

```text
1 -> 2 -> 3 -> 8 -> 13
Estimated travel time: 19 minutes
```

The comparison module evaluates the full mission from intersection 1 to emergency 13 and then hospital 20. In a sample run, all three methods returned `1 -> 2 -> 3 -> 8 -> 13 -> 14 -> 15 -> 20` with a total travel time of 35 minutes. BFS expanded 29 nodes, UCS expanded 28, and A* expanded 14. Execution-time measurements vary between runs and machines.

## Screenshots

Screenshots are optional. To add one, create a `screenshots` folder in the project root, save an image such as `route-planner-interface.png` there, then add it to this section using a relative link:

```markdown
![Route planner interface](screenshots/route-planner-interface.png)
```

## Project report

The university-level report and viva questions are included in `reports/Intelligent_Route_Planning_Project_Report.docx`.

## Data and privacy

CSV datasets, including the Kaggle files, are kept local and ignored by Git. Do not add API keys, passwords, personal credentials, or private data to the repository. The application currently uses a small generated graph and does not connect to traffic services or load the CSV files.
