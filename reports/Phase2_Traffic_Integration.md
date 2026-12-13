# Phase 2: Historical Traffic Integration and Live Traffic Investigation

## Data and zone relevance

The project loads the `train` split of [`HaajraMumtaz/LahoreTrafficData`](https://huggingface.co/datasets/HaajraMumtaz/LahoreTrafficData) through Hugging Face Datasets. The cached split has 8,500 records and the documented 17 input columns. The existing loader validates the columns, converts numeric values, handles optional missing categories, and computes:

```text
historical estimated trip minutes
= (distance_km / speed_limit_kmh) * 60 * congestion_multiplier
```

The result is a dataset-derived estimate, not a measured live ETA. The loaded records include day of week and time slot, but no per-row date/time stamp or OSM road ID.

The companion `lahore-zones.geojson` names zone 9 “central gulberg”. **722 of 8,500 records (8.49%) touch zone 9** as either origin or destination. They represent **44 directed origin/destination pairs**.

## Companion geography and mapping decision

The geography diagnostic downloads and inspects the repository's GeoJSON, GraphML, and GeoPackage into the project-local Hugging Face cache. It compares them with the cached OSMnx graph:

| Geography | Nodes | Directed edges | Notes |
| --- | ---: | ---: | --- |
| Project OSMnx drive graph | 4,320 | 10,785 | Liberty Market query, 2,500 m request radius |
| Companion zoned GraphML | 147,781 | 384,477 | Full-city-scale graph |
| Companion edges GeoPackage | — | 384,477 | EPSG:32643; `zoneId` is 0 or missing on all rows |

The GraphML and project graph share 3,472 node IDs (80.37% of the project's nodes), 1,929 unique OSM way IDs, and 8,021 directed edge signatures. The GeoJSON polygon lets us spatially identify **864 current graph nodes and 2,178 directed edge midpoints** inside zone 9. The larger companion graph has 855 nodes and 2,165 edge midpoints inside that same polygon.

The companion graph's own `zone_id=9` tag appears on only 40 nodes and 85 edges, despite the much larger counts spatially inside the zone 9 polygon. Its GeoPackage `zoneId` is 0 on 314,795 edges and missing on 69,682 edges. These companion edge zone labels are therefore incomplete and are not used as a segment crosswalk.

**Mapping decision:** zone 9 is geographically identifiable, and the two OSM networks have substantial topological overlap. However, the historical records identify only zone pairs and do not identify which OSM ways or route geometry their multiplier describes. No historical value is assigned to any individual road edge. No road can receive a verified historical traffic update from this dataset alone; all OSM edges retain their original free-flow estimated weights.

## Historical patterns in rows touching Central Gulberg

These are descriptive dataset associations, not causal effects:

| Breakdown | Records | Median multiplier | Median estimated trip time |
| --- | ---: | ---: | ---: |
| All rows touching zone 9 | 722 | 2.193 | 21.63 min |
| Evening peak | 151 | 3.220 | 36.42 min |
| Morning peak | 173 | 2.910 | 28.29 min |
| Midday | 182 | 2.158 | 23.91 min |
| Night | 216 | 1.077 | 14.23 min |
| Weekday | 539 | 2.312 | 23.13 min |
| Weekend | 183 | 1.959 | 20.48 min |
| Heavy rain | 30 | 3.500 | 32.37 min |
| Construction marked | 75 | 2.784 | 27.30 min |

The figures use the formula above and can differ with the dataset revision. Rain and construction rows have different sample sizes and are not controlled experiments. Three charts are written to `output/historical_traffic/` when the analysis runs.

## Congestion regression experiment

The target is `congestion_multiplier`. The experiment compares Ridge regression and Random Forest regression using the requested road, time, weather, signal, construction, and lane features. One-hot encoding, imputation, and numeric scaling are fitted inside each pipeline. A group split holds out complete directed `origin_zone -> dest_zone` pairs, so no pair appears in both partitions. There are 6,777 train records / 404 train pairs and 1,723 test records / 102 test pairs, with zero pair overlap.

| Model | Test MAE | Test RMSE | Test R² |
| --- | ---: | ---: | ---: |
| Ridge regression | 0.3042 | 0.3839 | 0.8316 |
| Random Forest | 0.2933 | 0.3882 | 0.8279 |

The saved artifact is a Random Forest pipeline at `models/historical_traffic_congestion.joblib`; metrics are saved in `output/historical_traffic/model_metrics.json`. Random Forest has a lower MAE here, while Ridge has lower RMSE and higher R². Neither result establishes live accuracy, current traffic performance, or accuracy on individual roads. The model is not used to adjust the OSM graph.

## Live traffic source investigation

| Source | Access and coverage findings | Project decision |
| --- | --- | --- |
| Punjab Safe Cities Authority ITMS | PSCA's public ITMS page describes camera integration and real-time congestion analytics, but the public materials reviewed do not give a developer API endpoint, authentication, refresh contract, or public access method. | No programmatic source verified, so no connector or camera access is attempted. |
| Google Maps Platform Routes API | Official docs describe `TRAFFIC_AWARE` and `TRAFFIC_AWARE_OPTIMAL` requests with current-traffic route durations. Production use requires an API key or OAuth and billing; traffic-aware requests use a higher priced SKU. The API returns route results, not a complete feed of this project's OSM edge costs. Lahore coverage was not verified with an authenticated request. | Possible later provider; not called and no key is configured. `.env.example` has only an empty placeholder. |
| TomTom Intermediate Traffic | Official market table includes traffic flow/incidents and describes refreshes as frequent as 30 seconds in supported areas. Pakistan does not appear in its current Intermediate Traffic market list. | Not suitable for verified Gulberg updates based on published country coverage. |
| HERE Traffic API | Flow updates every minute and incidents every two minutes. Its current published coverage table does not list Pakistan. | Not suitable for verified Gulberg updates based on published regional coverage. |

No publicly accessible API that can currently supply verified Gulberg road-edge observations was confirmed. The project reports live traffic as unavailable. Historical, ML-predicted, and simulated values have separate `source` labels; live observations require an observation timestamp.

Official source pages (checked 14 December 2026): [PSCA ITMS](https://psca.gop.pk/intelligent-traffic-management-system-itms/), [Google Routes traffic options](https://developers.google.com/maps/documentation/routes/config_trade_offs-rm), [Google Routes billing](https://developers.google.com/maps/documentation/routes/usage-and-billing), [TomTom traffic API coverage](https://docs.tomtom.com/intermediate-traffic-service/documentation/market-coverage), [HERE live traffic refresh information](https://docs.here.com/traffic-api/docs/real-time-traffic-here-traffic-api-v7-concepts), and [HERE traffic coverage](https://docs.here.com/traffic-api/docs/traffic-here-traffic-api-v7-coverage-information).

## Run commands (Windows PowerShell)

From the project root after installing `requirements.txt`:

```powershell
python .\src\data\historical_traffic.py
python .\src\data\historical_traffic.py --inspect-geography
python .\src\data\traffic_prediction.py
python -m unittest discover -s tests -v
```

The first data run downloads/caches the Hugging Face dataset. The geography diagnostic also caches the larger GraphML and GeoPackage companions. Generated charts, metrics, and the saved model are local outputs and are excluded from Git.
