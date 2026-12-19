# Viva Preparation: Gulberg Emergency Route Planning

## AI and agent design

1. **What is Artificial Intelligence?**  AI is the design of systems that perform tasks such as reasoning, planning, and decision-making. This project uses search to plan road routes.
2. **What is an intelligent agent?**  An agent receives information about a problem and chooses actions to reach a goal. Here it receives road nodes and returns an ambulance route.
3. **What is the agent's main goal?**  Find a route with the lowest estimated travel time to the incident, followed by a route to a suitable reachable hospital.
4. **What is PEAS?**  Performance measure, Environment, Actuators, and Sensors. It is a way to describe an agent's task.
5. **Describe the project's performance measure.**  Return connected routes with low estimated time, avoid blocked roads, respect road direction, and identify the exact hospital destination.
6. **What is the environment?**  The Gulberg road graph, selected ambulance and incident points, mapped hospitals, and any valid road-condition data.
7. **Is the environment fully observable?**  No. OpenStreetMap and the optional traffic adapter may not describe all current closures or conditions.
8. **Does this program control an ambulance?**  No. It is an educational route recommendation system, not a real dispatch controller.

## Road graph and geography

9. **What is a graph?**  A mathematical structure containing nodes and edges. The project represents roads and intersections as a graph.
10. **What is a node here?**  An OpenStreetMap road point, with a node ID and latitude/longitude.
11. **What is an edge?**  A road segment connecting two nodes. It stores direction, length, estimated time, and road attributes.
12. **Why is the road graph directed?**  A one-way street permits travel in one direction only; a directed graph represents this restriction.
13. **Why use a NetworkX MultiDiGraph?**  It stores a directed network and allows multiple mapped road edges between the same node pair.
14. **What is NetworkX used for?**  It stores the graph and provides graph operations used by the search and map code.
15. **What is OSMnx used for?**  It retrieves and processes OpenStreetMap streets, adds road attributes, and reads/writes GraphML.
16. **What is OpenStreetMap?**  A community-created geographic database. Some roads or attributes may be missing or out of date.
17. **How large is the local road graph?**  The cached study graph used for validation has 4,320 nodes and 10,785 directed edge instances.
18. **What is GraphML?**  A file format that stores the road graph locally so it does not need to be downloaded for every run.
19. **How does the program choose a road node from a map click?**  It asks OSMnx for the nearest graph node and rejects clicks more than 500 metres from the mapped roads.
20. **How is a hospital linked to the road graph?**  Its OSM place coordinates are snapped to the nearest road node, which is saved as its access node.
21. **Are a hospital's OSM ID and road-node ID the same?**  No. The hospital ID describes the mapped place; its `access_node` is the NetworkX node used as the route destination.

## A* and route costs

22. **What is A*?**  A* is a search method that prioritizes paths using known cost plus an estimate of remaining cost.
23. **What does `g(n)` mean?**  The total estimated travel time from the route start to node `n`.
24. **What does `h(n)` mean?**  The estimated minimum remaining travel time from `n` to the goal.
25. **What does `f(n)` mean?**  `f(n) = g(n) + h(n)`, the score used to prioritize the search frontier.
26. **What makes a heuristic admissible?**  It never overestimates the true least remaining route cost.
27. **How is the project's heuristic built?**  It multiplies great-circle distance by the smallest travel-time-per-distance ratio observed on usable roads.
28. **Why is the straight-line heuristic a lower bound?**  A straight line cannot be longer than the road distance; the graph-wide ratio is a lower bound on time per road distance.
29. **What happens if the heuristic cannot be validated?**  A* uses zero as its estimate. The search remains optimal but gets less guidance from the heuristic.
30. **Why does the application use A* only?**  It keeps the university project focused on one travel-time search algorithm that uses the map's geographic positions.
31. **How does A* avoid blocked roads?**  The shared edge helper filters blocked edges before the search considers a connection.
32. **How are parallel edges handled?**  For a node-to-node move, the search selects the lowest-time unblocked parallel road in the permitted direction.
33. **What are the route cost units?**  Edge travel time is stored in minutes, and a route's time is the sum of its edge times. Distance is reported in kilometres.
34. **Does a lower route time guarantee the same real ambulance arrival time?**  No. The program uses estimated speeds, and real congestion and driving conditions may differ.

## Hospital and two-leg workflow

35. **What are the two route legs?**  First, ambulance node to incident node; second, the exact incident node to the selected hospital's road access node.
36. **How does automatic hospital selection work?**  A* calculates a route from the incident to every reachable hospital access node, then the lowest estimated travel-time route is recommended.
37. **What if the user chooses a different hospital?**  The backend uses that hospital's ID to find the chosen place and runs A* again from the incident to that place's access node.
38. **How do you ensure the selected hospital and route match?**  The selected place record and its access node are passed together to the second A* call; the API returns that same place ID with the route.
39. **What happens when the fastest hospital is unreachable?**  It is omitted from reachable choices. The next fastest reachable hospital is recommended.
40. **What happens if no hospital can be reached?**  The first route can still be shown, but the second route is reported unavailable and no hospital is recommended.

## Traffic, data, interface, and tests

41. **What is the Lahore historical dataset?**  `HaajraMumtaz/LahoreTrafficData`, loaded with Hugging Face Datasets and analyzed separately as historical zone records.
42. **Why is the historical congestion value not put on each road?**  The records identify zone pairs, not exact OSM road segments, so mapping them to edges would be unsupported.
43. **What is the difference between historical, simulated, and live traffic?**  Historical is past data; simulated conditions are test inputs; live traffic must be a recent observation from a configured provider. The current setup has no live provider.
44. **How does a blocked road affect a route?**  It stays in the map graph but A* cannot traverse it. If a detour exists, A* can find it.
45. **What does FastAPI do?**  It serves the dashboard and endpoints for map data, snapping, hospitals, traffic, and route requests.
46. **What does Leaflet do?**  It displays the interactive map, road geometry, location markers, and route lines in a browser.
47. **How are the route legs drawn?**  The API returns the actual OSM edge geometry along each A* path. The response leg is blue, and the hospital leg is green.
48. **Why is the hospital marker on a road node?**  The route ends at the closest road-access node. The popup also shows how far that node is from the mapped hospital place.
49. **When do routes recalculate?**  When the user changes ambulance or incident location, chooses another hospital, dispatches again, or a validated traffic update changes route costs.
50. **How are the six requested dispatch cases tested?**  Tests dispatch to two hospitals, block the fastest hospital, change incident location, change selected hospital, and block a road to check rerouting. They verify path endpoints, costs, and connected directed edges.
51. **How are travel-time and distance values checked?**  The tests sum the edge times and distances along each returned path and compare them with the API result.
52. **What are the main limitations?**  No verified live feed, estimated road speeds, unmapped historical zone observations, unknown hospital capacity/status, and no GPS/real dispatch connection.

## Important code files

- `src/astar.py`: A* and the geographic heuristic.
- `src/route_planning.py`: route costs, A* leg calculation, and hospital ranking.
- `src/data/road_network.py`: road-network download/cache and graph attributes.
- `src/data/places.py`: hospital records and road-access node mapping.
- `src/data/visualize_road_network.py`: Matplotlib route visualization using OSM geometry.
- `src/web_dashboard.py`: API and dispatch/hospital data flow.
- `src/web/static/app.js`: map markers, both colored route lines, and automatic recalculation after selection changes.
- `src/dataset_loader.py` and `src/data/historical_traffic.py`: separate historical dataset loading and summaries.

## Why these technologies are used

| Technology | Purpose |
|---|---|
| Python | Search, application, and data processing. |
| NetworkX | Directed multigraph representation of the road network. |
| OSMnx / OpenStreetMap | Geographical roads, intersections, names, speeds, and places. |
| FastAPI / Uvicorn | Local web API and server. |
| Leaflet / HTML / CSS / JavaScript | Interactive route map and simple dashboard. |
| Pandas / Hugging Face Datasets | Historical dataset loading and analysis. |
| Matplotlib | Optional command-line map plot. |
| `unittest` | Automated route, API, and provider checks. |
