# Phase 4: Live Traffic Integration Investigation

**Checked:** 14 December 2026
**Project coverage:** Liberty Market, Gulberg, Lahore; 2.5 km OSMnx drive graph.

## Findings

No public, authorized provider feed was found that supplies current Gulberg road speeds, incidents, or closures with a road-level identifier that can be joined to this project's OSM edges. The application therefore starts with live traffic unavailable and continues routing on OSMnx free-flow estimates. No live traffic observations have been applied to the cached roads.

| Source | What its public material provides | Access/cost/coverage finding | Project use |
| --- | --- | --- | --- |
| Punjab Safe Cities Authority (PSCA) ITMS | PSCA describes an operating intelligent traffic management system with camera/networked analytics. | Public ITMS material reviewed did not document a developer endpoint, access credentials, response schema, usage terms, or public road-level feed. A data-sharing agreement or approved API is needed. | Not connected. Do not scrape or reverse engineer a private service. |
| City Traffic Police Lahore / Rasta | Punjab Police describes Rasta traffic advisories and route guidance for app users. | An official user-facing app is documented, but a public developer feed/API and machine-readable road identifiers were not found. Advisories may be text/location descriptions and cannot safely be assigned to OSM edges without a verified crosswalk. | Not connected; ask the authority for an authorized feed and OSM-way crosswalk. |
| Punjab government traffic counts | The 2024 Traffic Summary Book reports annual average daily traffic counts by survey station/road section where counts were conducted. | Historical traffic volume is not current speed, congestion, incident, or closure data. Survey section identifiers are not an OSM edge crosswalk. | Historical context only; no OSM edge updates. |
| Google Maps Routes API | `TRAFFIC_AWARE`/`TRAFFIC_AWARE_OPTIMAL` can return route duration; `TRAFFIC_ON_POLYLINE` can return NORMAL/SLOW/TRAFFIC_JAM intervals. | Requires API key or OAuth and billing. Traffic-aware requests use the Routes Pro SKU; the current global published schedule lists 5,000 monthly no-cost events, then $10 per 1,000 in the first paid tier. Google Maps Platform terms restrict using Routes content with a non-Google map, which conflicts with this dashboard's Leaflet/OpenStreetMap map. Actual authorized Lahore traffic quality has not been tested. | Not connected; no credential or billing-enabled request made. Do not map Google intervals onto OSM edges. |
| TomTom Traffic API | Traffic Incidents and Flow APIs expose incident/flow information in supported markets. | TomTom's current official Traffic API market table does not list Pakistan. No Gulberg coverage can be claimed. | Not connected. |
| HERE Traffic API v7 | Official docs describe live speed/flow and incident data. | The current HERE traffic coverage list does not list Pakistan. General map or routing coverage is not proof of traffic-flow coverage. | Not connected. |
| OpenStreetMap / OSMnx | Road topology, direction tags, road geometry, and occasional `maxspeed` tags. | OSM data is not a live traffic observation feed. Missing speeds are OSMnx estimates. | Continues to provide graph geometry and baseline estimated costs only. |

The Rasta app and PSCA systems may provide valuable traffic information to their authorized users/operators. Their public-facing descriptions are not permission or a technical specification for an automated integration. No private endpoints were probed.

## Implemented feed adapter

`src/services/traffic_providers.py` provides a disabled-by-default JSON feed adapter. Enable it only after the publisher authorizes API access and can provide OSM way IDs (or an official, validated OSM-ID crosswalk). Configure `GULBERG_TRAFFIC_FEED_URL`, optional `GULBERG_TRAFFIC_FEED_TOKEN`, and `GULBERG_TRAFFIC_PROVIDER` in the process environment. Feed requests use HTTPS, an 8 second timeout, a 60 second cache, and a 15 second minimum request cooldown. Failed, malformed, stale, or unmappable responses do not create observations.

Expected JSON contract:

```json
{
  "source": "Authorized traffic authority",
  "observed_at": "2026-12-14T12:00:00+05:00",
  "observations": [
    {
      "osm_way_id": 123456789,
      "condition": "congested",
      "speed_kph": 14.2,
      "incident": "Verified temporary queue"
    },
    {
      "osm_way_id": 987654321,
      "condition": "blocked",
      "closure_verified": true
    }
  ]
}
```

An observation can optionally include both `from_node` and `to_node` to identify a direction. Timestamps must be timezone-aware and no more than 10 minutes old. A numeric speed or provider-measured `travel_time_seconds` updates the matched edge's route cost. A category-only observation updates the map condition but does not invent a numeric travel-time penalty. A blocked edge is accepted only with `closure_verified: true`. Distances and baseline values (`normal_travel_time`, original `travel_time_seconds`) are preserved; dynamic cost and source/timestamp metadata are separate edge attributes. Matching requires exact `osmid` membership and, when supplied, exact directed endpoints. Unmatched IDs are reported and ignored.

When a validated feed changes road conditions/weights, `/api/traffic/refresh` refreshes the map and recalculates an active route. Dispatch also checks the provider cache before planning. A* uses updated edge travel costs when an admissible heuristic remains valid; UCS independently verifies the result, with UCS fallback if required. The dashboard offers manual refresh and checks every 60 seconds only while live traffic is active.

## Road-level update result

**Actual provider:** none configured.
**Observed roads receiving real traffic updates:** none.
**Congested/blocked roads known from live data:** none.
**Reason:** no accessible authorized feed with defensible OSM-way mapping is available to this project. Tests use synthetic in-memory feed payloads only and never write them to the real cached graph.

## Tests

`tests/test_live_traffic.py` verifies timestamp and schema validation, speed limits, explicit closure verification, exact OSM-way matching, directed matching, preserved baseline distance/time, HTTP/schema failure behavior, unavailable-provider fallback, map status updates, and active-route recalculation when test observations change costs.

## Official sources

- [Punjab Police Rasta app description](https://punjabpolice.gov.pk/Rasta)
- [Punjab Safe Cities Authority ITMS](https://psca.gop.pk/intelligent-traffic-management-system-itms/)
- [Punjab Communication & Works Department Traffic Summary Book 2024](https://cnw.punjab.gov.pk/system/files/traffic-summary-book-2024.pdf)
- [Google Routes traffic-aware polylines](https://developers.google.com/maps/documentation/routes/traffic_on_polylines)
- [Google Routes pricing and billing](https://developers.google.com/maps/documentation/routes/usage-and-billing)
- [Google Maps Platform service terms](https://cloud.google.com/maps-platform/terms/maps-service-terms)
- [TomTom Traffic API market coverage](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/product-information/market-coverage)
- [HERE Traffic API coverage](https://docs.here.com/traffic-api/docs/traffic-here-traffic-api-v7-coverage-information)
