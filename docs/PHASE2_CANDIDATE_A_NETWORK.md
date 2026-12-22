# Phase 2 — Candidate A road-network validation

This report describes the cached OSM drive-network snapshot used for the Candidate A academic demonstration. OSM data can change and may be incomplete. Base travel times are estimates, not traffic observations.

## Study boundary and sources

- Core WGS84 bounds: west 74.319185, east 74.355856, south 31.507129, north 31.534385.
- Core area: 10.52 km².
- Road context: approximately 250 m around the core, projected in EPSG:32643 before buffering.
- Original zone source: cached `lahore-zones.geojson` from the Hugging Face dataset. Zone polygons were loaded but not edited.
- Road-zone membership uses intersection between each road geometry and each selected original polygon. Multiple zone memberships are allowed; no matching zone means context road.
- The source GraphML and GeoPackage zone labels are not used for membership.

## Graph summary

- Nodes: 2,017.
- Directed edges: 4,960.
- Direction-independent physical road signatures: 2,791.
- Parallel directed endpoint pairs: 16; one-way-tagged directed edges: 622.
- Weakly connected components: 4.
- Largest component: 2,001 nodes (99.21% of all nodes).
- Context roads: 93 physical signatures, 170 directed edges.
- Edges estimated without a parseable OSM maxspeed: 4,738 (95.5%).
- Edges without an OSM road name: 2,978 (60.0%).

## Zone coverage

Counts overlap where road geometries or nodes are in multiple source polygons. Intersections are nodes with `street_count >= 3`.

| Zone | Source name | Nodes | Intersections | Physical road signatures |
|---:|---|---:|---:|---:|
| 8 | Gullberg, cantt | 870 | 781 | 1,258 |
| 2 | modelTown,FaisalTown, GardenTown, KotLakhpat, PindiRajputan | 167 | 152 | 242 |
| 6 | ferozepur spine | 775 | 629 | 1,043 |
| 23 | canal road | 97 | 94 | 192 |
| 9 | central gulberg | 700 | 634 | 1,043 |
| 19 | Ichra-kalma | 72 | 70 | 139 |

## Location snapping and directed paths

Snap distances are straight-line distance from the supplied place coordinate to its nearest graph node. Road distances use the shortest directed path by `road_length_m`.

| Location | Type | Nearest OSM node | Snap distance (m) |
|---|---|---:|---:|
| Liberty Market | ambulance | 300852189 | 82.9 |
| Zone 2 incident (proposed) | incident | 632556282 | 0.0 |
| Amanat Eye Hospital (OSM label) | hospital | 6819507283 | 18.0 |
| United Christian Hospital (OSM label) | hospital | 5843541873 | 72.7 |

| Directed trip | Reachable | Road distance (km) | Path nodes |
|---|:---:|---:|---:|
| Liberty Market → Zone 2 incident (proposed) | yes | 3.553 | 36 |
| Zone 2 incident (proposed) → Amanat Eye Hospital (OSM label) | yes | 2.000 | 21 |
| Zone 2 incident (proposed) → United Christian Hospital (OSM label) | yes | 1.871 | 17 |

## Estimated speed rule

A numeric OSM `maxspeed` tag is used when parseable. Otherwise, an explicit estimate is assigned by the OSM `highway` type using the table below. These estimates are not claimed posted limits. Travel time is `length_m / 1000 / estimated_speed_kmh * 60`.

| Highway type | Fallback km/h |
|---|---:|
| motorway | 80 |
| motorway_link | 40 |
| trunk | 70 |
| trunk_link | 35 |
| primary | 50 |
| primary_link | 30 |
| secondary | 45 |
| secondary_link | 25 |
| tertiary | 40 |
| tertiary_link | 25 |
| unclassified | 30 |
| residential | 30 |
| living_street | 15 |
| service | 20 |
| road | 30 |
| track | 20 |
| Unknown or other | 30 |

## Map preview

![Candidate A road network and zone memberships](../output/phase2_candidate_a_road_network.png)

## Limitations

- OSM coverage and tags are community-maintained and may be incomplete or out of date.
- Hospital names are OSM labels; operating status, emergency capability, capacity, and availability were not verified.
- The incident coordinate is a proposed demonstration point, not a real reported emergency.
- No historical traffic multiplier, ML prediction, live traffic observation, or A* route calculation is applied in this phase.
- Parallel edges and directed edges are retained. Disconnected components are reported rather than discarded.
