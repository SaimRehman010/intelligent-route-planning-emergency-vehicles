# Viva Preparation: Intelligent Emergency Route Planning

These answers describe the current implementation. Traffic estimates are not live observations unless an explicitly configured provider supplies validated, geographically matched data.

## AI and agent concepts

1. **What is Artificial Intelligence?**  AI is the design of systems that perform tasks requiring decision-making or problem solving. Here it searches for a low estimated-time route.
2. **What is an intelligent agent?**  An agent observes an environment and selects actions to achieve a goal. This application observes a graph and user-selected points, then recommends a route.
3. **What is the agent's goal?**  Reach the emergency location with minimum estimated travel time while respecting one-way roads and avoiding blocked edges.
4. **What does PEAS mean?**  Performance measure, Environment, Actuators, and Sensors. It is a framework for describing an agent's task.
5. **Describe the PEAS performance measure.**  Low route time, valid route, no blocked roads, and clear ETA/data status.
6. **What is the environment?**  The mapped directed road graph, start and emergency points, mapped hospitals, and any available traffic inputs.
7. **Is the environment fully observable?**  No. The graph and optional feed do not reveal every current road condition, so real-world state is only partially known.
8. **Is the environment static or dynamic?**  The map is mostly static, but closures and traffic costs can change, so the planning problem can be dynamic.

## Graphs and geographic data

9. **What is a graph?**  A set of vertices connected by edges. The project uses it to represent intersections and road segments.
10. **What is a node in this project?**  An OpenStreetMap node representing a mapped road point/intersection, with geographic coordinates and attributes.
11. **What is an edge?**  A directed road segment between nodes, with length, estimated time, and road metadata.
12. **Why is the graph directed?**  Road travel can be one-way. Directionality preserves the mapped permitted direction.
13. **Why use a MultiDiGraph?**  NetworkX's directed multigraph supports one-way direction and multiple road segments between the same pair of nodes.
14. **What does NetworkX do?**  It stores and operates on graphs, including graph traversal and shortest-path utilities.
15. **What does OSMnx do?**  It retrieves, constructs, enriches, and saves street networks from OpenStreetMap data.
16. **What is OpenStreetMap?**  A community-maintained geographic database. Its coverage can be incomplete or outdated.
17. **How many nodes and directed edges are in the local study graph?**  The cached snapshot used in validation has 4,320 nodes and 10,785 directed edges.
18. **What does GraphML provide?**  A file format used to store and reload the road graph without downloading it on every run.
19. **How are missing speed limits handled?**  OSMnx estimates speeds based on available road classes/data and fallbacks. The project labels these as estimates, not posted limits.
20. **What is a road's travel cost?**  Its estimated time in a consistent time unit (minutes in route results); total path cost is the sum of traversed edge times.

## Search algorithms

21. **What does BFS do?**  Breadth-First Search visits nodes level by level and finds a path with the fewest edges in an unweighted graph.
22. **Why is BFS not used for dispatch?**  Roads have different travel times. Fewest edges does not necessarily mean fastest arrival.
23. **What is UCS?**  Uniform Cost Search expands the frontier node with lowest accumulated path cost, using a priority queue.
24. **What is Dijkstra's algorithm?**  It is the standard nonnegative-weight shortest-path form of uniform cost search.
25. **Why use `heapq`?**  Python's `heapq` provides a simple min-priority queue so UCS/A* can select the lowest-cost candidate.
26. **What is A*?**  A best-first shortest-path algorithm that ranks candidates using known cost plus an estimate of remaining cost.
27. **Explain `g(n)`.**  `g(n)` is the accumulated estimated travel time from the start to node `n`.
28. **Explain `h(n)`.**  `h(n)` estimates the remaining travel time from `n` to the destination.
29. **Explain `f(n)`.**  `f(n) = g(n) + h(n)`, the priority used to order A* candidates.
30. **What is an admissible heuristic?**  It never estimates more remaining cost than the true minimum cost, which allows A* to return an optimal route.
31. **How is the geographical heuristic made admissible?**  Great-circle straight-line distance is scaled by a lower-bound time-per-distance ratio from usable edges. If validity cannot be established, the heuristic becomes zero.
32. **Why does zero heuristic still work?**  A* with `h=0` becomes UCS, which remains optimal for nonnegative edge weights.
33. **Why compare A* with UCS?**  UCS independently checks the minimum cost. Matching costs provide evidence that A* returns an optimal result for the same graph and weights.
34. **Is A* always faster than UCS?**  No. It may expand fewer nodes but heuristic preparation and Python overhead can affect runtime. The project reports measured timings rather than assuming a speed advantage.
35. **What happens to a blocked road?**  Its edge remains available for visualization but is skipped by route search.
36. **How are parallel roads handled?**  The planner chooses the least-time open edge for a transition while preserving directed links.

## Data and machine learning

37. **What is the Lahore traffic dataset?**  `HaajraMumtaz/LahoreTrafficData`, loaded via Hugging Face Datasets and converted to Pandas for validation and analysis.
38. **Why not apply its congestion multiplier to every Gulberg edge?**  Records are zone-to-zone and do not identify exact OSM road segments. That mapping would be invented.
39. **What is historical traffic in this system?**  Past data used for separate analysis; it is not a current observation.
40. **What is a prediction?**  A model output based on learned historical patterns. It is not the same as an observed current speed or closure.
41. **What does the optional congestion model predict?**  It models the dataset's congestion multiplier from historical contextual features. It is not assigned to individual road edges.
42. **What is regression?**  A machine-learning task that estimates a numerical value, such as a congestion multiplier or vehicle count.
43. **What is MAE?**  Mean Absolute Error: average absolute difference between predictions and actual test targets, in the target's units.
44. **What is RMSE?**  Root Mean Squared Error: square root of average squared error; it penalizes larger errors more strongly.
45. **What is R²?**  A score comparing model errors to prediction by the test-set target mean. It is not a percentage accuracy and depends on the test data.
46. **How do you avoid data leakage in the zone model?**  The split groups by directed origin/destination pair so the same pair is not shared across training and testing, and preprocessing is fitted inside the training pipeline.
47. **Does the Kaggle traffic-count file give current Gulberg traffic?**  No. It contains historical junction counts from 2015–2017 and its junction IDs are not mapped to this road graph.

## Traffic, backend, and interface

48. **What counts as live traffic?**  A recent, timestamped observation from a real provider, validated and mapped to the road. The current installation has no configured verified provider.
49. **How is simulated congestion labeled?**  As simulated. A multiplier is used for test scenarios, not represented as a measured traffic condition.
50. **What is FastAPI used for?**  It serves the dashboard and JSON API endpoints for map data, dispatch, traffic status, and analytics.
51. **How does the frontend communicate with the backend?**  JavaScript makes HTTP requests to FastAPI endpoints and renders the returned JSON on the page/map.
52. **What is Leaflet used for?**  It renders an interactive map, road geometry, markers, and routes in the browser.
53. **What happens if the traffic provider fails?**  The provider status is unavailable; the application logs the failure and continues with baseline estimated travel times.
54. **How are feed observations matched to roads?**  Exact OSM way identifiers are used. Unmatched observations do not change edge weights.
55. **How are hospital recommendations chosen?**  The planner calculates travel time to each mapped hospital and recommends the fastest reachable one. Capacity and operational status are unknown.
56. **Does the application control an ambulance?**  No. It is a local route recommendation and educational prototype.
57. **How was the system tested?**  The final `unittest` suite ran 55 tests successfully in 85.220 seconds, including one-way travel, closures, congestion, unreachable destinations, and API behavior.
58. **What are the main limitations?**  No verified live traffic feed, incomplete/uncertain OSM attributes, no verified hospital availability or capacity, and no vehicle GPS or operational dispatch integration.

## Useful code sections

- `src/data/road_network.py`: OSMnx download, GraphML cache, graph preparation, and speed/time attributes.
- `src/graph_utils.py`: handling parallel edges and blocked conditions.
- `src/astar.py`, `src/ucs.py`, `src/bfs.py`: separate readable search implementations.
- `src/route_planning.py`: dispatch route, independent UCS check, alternatives, and hospital comparison.
- `src/dataset_loader.py` and `src/data/historical_traffic.py`: dataset validation and historical analysis.
- `src/data/traffic_prediction.py`: optional historical regression experiment.
- `src/services/traffic_providers.py`: optional validated JSON traffic adapter.
- `src/web_dashboard.py`: FastAPI routes and cached graph/map services.
- `src/web/`: browser dashboard layout, styles, map and API calls.

## Why these technologies are used

| Technology | Purpose |
|---|---|
| Python | Main implementation language and readable algorithm modules. |
| NetworkX | Directed road graph and graph operations. |
| OSMnx | OpenStreetMap road-network acquisition and geographic graph attributes. |
| FastAPI/Uvicorn | Local web server and JSON API. |
| Leaflet/HTML/CSS/JavaScript | Interactive map and responsive dashboard. |
| Pandas | Dataset processing and comparison tables. |
| scikit-learn/joblib | Optional historical regression pipeline and model persistence. |
| Matplotlib | Earlier map visualizations and optional plots. |
| `unittest` | Automated checks included with Python. |
