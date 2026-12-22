# Phase 3 — Historical traffic lookup validation

This report uses the existing Hugging Face dataset through `src/dataset_loader.py`. Values are historical zone-to-zone records, not live measurements, and are not road-level observations.

## Dataset coverage

- Source: `HaajraMumtaz/LahoreTrafficData`.
- Valid rows returned by the existing loader: 8,500.
- Loader cleaning summary: `{'input_rows': 8500, 'output_rows': 8500, 'rows_missing_required_values': 0, 'duplicate_rows_removed': 0, 'rows_with_invalid_positive_values': 0}`.
- Original zone IDs represented: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23.
- Time slots: evening_peak, midday, morning_peak, night.
- Weather categories: clear, cloudy, fog, heavy_rain, rain.
- Observed directed zone pairs: 506 of 529; missing pairs: 23.
- Observed zone-pair/time groups: 1,986.
- Pair-only lookup groups: 506; pair/time lookup groups: 1,986.
- Observed exact zone-pair/time/weather groups: 4,724 of 10,580 possible; missing exact groups: 5,856.
- Same-zone records: 0 across 0 same-zone pairs.
- Overall historical median multiplier: 2.2329; range: 0.5500–3.5000.

The possible combination count is based on the 23 zone IDs, four observed time slots, and five observed weather categories. Missing exact groups mean no row exists for that combination; they are not fabricated.

## Lookup and fallback rules

For a requested directed pair `(origin_zone, dest_zone)`, time slot, and weather condition, the module returns the **median `congestion_multiplier`** and the number of records used in this order:

1. Exact zone pair, time slot, and weather.
2. Zone pair and time slot, across weather conditions.
3. Zone pair, across time and weather.
4. Overall historical median.

The multiplier is stored separately from `base_travel_time_min`. A separate `historical_context_time_min` is calculated for eligible edges; the base value is unchanged.
For the selected edge scenario, 16 directed edges matched at least one dataset record; the observations used per matched edge ranged from 1 to 5. The per-edge `historical_observations` attribute records the count for the selected fallback group.

## Candidate A edge mapping

The validation scenario is `evening_peak` with `clear`. This is a historical lookup query only; it does not represent current Lahore time or weather.

A cross-zone proxy is applied only where the actual Phase 2 geometry membership is exactly the two endpoint zones, and each directed endpoint lies in exactly one of those zones. The directed edge determines origin and destination. Ambiguous or context edges receive multiplier 1.0. Single-zone edges can use a same-zone lookup only if a same-zone pair exists in the dataset; none exists here, so they also remain at 1.0.

| Mapping class | Directed edges |
|---|---:|
| unambiguous cross zone | 16 |
| single zone | 2,677 |
| ambiguous or context | 2,267 |

### Lookup fallback usage for the validation scenario

| Lookup result | Directed edges |
|---|---:|
| ambiguous mapping neutral multiplier | 2,267 |
| exact zone pair time weather | 12 |
| no same zone data neutral multiplier | 2,677 |
| zone pair time | 4 |

### Fallback coverage across all possible source-domain combinations

The table below checks all combinations of the 23 source zone IDs, four time slots, and five weather categories. It validates that missing exact combinations fall back in the specified order; it is not a count of real road observations.

| Lookup level | Combinations |
|---|---:|
| exact zone pair time weather | 4,724 |
| overall historical median | 460 |
| zone pair | 190 |
| zone pair time | 5,206 |

## Interpretation and limitations

- The dataset has directed zone-pair trip records, but no OSM way IDs or road geometry. A zone-pair median remains a coarse historical proxy even on an unambiguously mapped boundary-crossing edge; it is not measured congestion on that edge.
- There are no within-zone (`Z → Z`) observations. The lookup therefore does not invent a zone-level within-zone multiplier; those edges use 1.0.
- Roads with ambiguous memberships, roads in multiple overlapping polygons, and context roads use 1.0 rather than receiving a guessed zone pair.
- The overall median fallback is used only for a cross-zone edge whose direction and two-zone geometry membership are unambiguous but whose zone pair lacks data.
- No ML model, live feed, frontend change, or A* integration is included in this phase.
