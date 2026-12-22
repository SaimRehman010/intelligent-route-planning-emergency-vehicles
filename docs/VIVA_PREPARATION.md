# Viva Preparation: Intelligent Emergency Route Planning

These short answers describe the current Candidate A implementation. They are written so a student can explain the idea in their own words.

## 1. What problem does this project solve?

It demonstrates how an ambulance can find a fast road route to an incident and how the system can recommend a reachable hospital by estimated travel time.

## 2. Why did we select Gulberg?

Gulberg is a real Lahore area with mapped roads in OpenStreetMap. It also has a central Gulberg zone in the historical traffic dataset, so it is a useful local study area for a university demonstration.

## 3. Why did we select Candidate A?

The complete union of all six selected zones is too large for a small academic route demonstration. Candidate A is about 10.52 square kilometres and includes road coverage from all six zones. We add about 250 metres of surrounding road context to keep boundary connections.

## 4. What are the six zones?

The selected IDs are **8, 2, 6, 23, 9, and 19**. Their names are taken from the dataset’s GeoJSON: Gullberg, cantt; modelTown/FaisalTown/GardenTown/KotLakhpat/PindiRajputan; ferozepur spine; canal road; central gulberg; and Ichra-kalma. Zone names can be broad or overlapping, so the program uses the actual polygon geometry rather than guessing from a name.

## 5. What is a directed graph?

A directed graph records which way travel is allowed on each edge. If a street is one-way, the graph does not automatically allow travel in the reverse direction.

## 6. Why do we use a MultiDiGraph?

`MultiDiGraph` means directed graph with multiple edges allowed between the same nodes. Real road networks can have parallel links, such as separate road segments or carriageways. Keeping them allows the route search to choose the lowest-cost usable directed edge.

## 7. What is A*?

A* is a path-search algorithm. It prioritizes a node using the cost already spent plus an estimate of the remaining cost: `f(n) = g(n) + h(n)`. In this project, the cost is estimated travel time.

## 8. What is a heuristic, and why is this one admissible?

A heuristic estimates the remaining route cost. The project uses straight-line geographic distance with a safe lower-bound time-per-distance factor from the road graph. Straight-line distance cannot be longer than road distance, so this estimate does not overstate the remaining time. If a safe estimate cannot be formed, A* uses zero for the heuristic and remains optimal.

## 9. How is travel time calculated?

The base edge time in minutes is road length in kilometres divided by estimated speed in kilometres per hour, multiplied by 60. The graph uses an OSM `maxspeed` tag when it is parseable; otherwise a documented estimate based on road type is used.

## 10. What is a congestion multiplier?

It is a factor applied to a base travel time. For example, a multiplier of 1.5 makes the contextual time one and a half times the base time. The project uses a historical median multiplier only when the edge’s zone-pair mapping is defensible. Unsupported edges keep multiplier 1.0.

## 11. How does the historical dataset affect routing?

The dataset contains historical trips between zones, time slots, and weather conditions. The program groups records and uses their median multiplier. The dataset does not identify individual OSM roads, so the system does not apply its values to every road in a zone. In the recorded default example, zero route edges received a non-neutral multiplier, so that particular route used base OSM speed estimates.

## 12. How is the hospital selected?

The system runs A* from the incident to each candidate hospital’s nearest road-access node. It recommends the reachable hospital with the lowest estimated travel time, then uses that exact node as the destination of the second route.

## 13. Why is the system not using live traffic?

No verified, authorized provider is configured that supplies current road conditions and an exact mapping to OSM road IDs. Showing historical or simulated data as live would be misleading, so the app labels the current estimates as historical-data-based or OSM-based, not live.

## 14. What are the project’s limitations?

Most OSM roads need estimated speed values, historical zone data cannot be mapped to most individual road segments, and the graph contains disconnected components. The system also lacks ambulance GPS, live traffic, hospital capacity/status, and a real dispatch connection. It is an academic prototype, not an operational emergency service.

## Quick numbers to remember

- Candidate A core: approximately **10.52 km²**, plus about **250 m** road context.
- Cached Candidate A graph: **2,017 nodes**, **4,960 directed edges**, **2,791 physical road signatures**.
- Weakly connected components: **4**; largest component: **2,001 nodes**.
- Dataset: **8,500 records** from [`HaajraMumtaz/LahoreTrafficData`](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData).
- Default example: ambulance-to-incident **3.565 km / 5.386 min**; incident-to-United Christian Hospital **2.080 km / 2.736 min**; combined estimate **8.123 min**.
- Current test suite: **59 tests** (see [System validation](SYSTEM_VALIDATION.md)).
