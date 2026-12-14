/* Leaflet dashboard connected to the FastAPI route planner. */

const state = {
  map: null,
  roads: null,
  intersections: null,
  intersectionsVisible: false,
  intersectionZoomHandler: null,
  routeLayer: null,
  alternativeLayers: [],
  markerLayer: null,
  hospitals: [],
  startNode: null,
  emergencyNode: null,
  selectionMode: null,
  dispatch: null,
  toastTimer: null,
  trafficAvailable: false,
  trafficConfigured: false,
};

const byId = (id) => document.getElementById(id);
const fmt = (value, digits = 1) => Number(value).toFixed(digits);

function showToast(message, isError = false) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.className = `toast show${isError ? " error" : ""}`;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { toast.className = "toast"; }, 4200);
}

async function api(path, options = {}) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
      signal: options.signal || controller.signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The server took too long to respond. Please try again.");
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  }
  return data;
}

function createMarkerIcon(kind, label) {
  const size = kind === "ambulance" ? 34 : 30;
  const className = kind === "ambulance" ? "ambulance-marker" : "emergency-marker";
  return L.divIcon({
    className: "",
    html: `<div class="map-marker ${className}">${label}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function hospitalIcon() {
  return L.divIcon({
    className: "",
    html: '<div class="map-marker hospital-marker">✚</div>',
    iconSize: [27, 27],
    iconAnchor: [13.5, 13.5],
  });
}

function initMap() {
  state.map = L.map("map", { zoomControl: true }).setView([31.5118, 74.3462], 14);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(state.map);
  state.routeLayer = L.layerGroup().addTo(state.map);
  state.markerLayer = L.layerGroup().addTo(state.map);
  state.map.on("click", pickMapLocation);
}

function roadPopup(properties) {
  const distance = fmt(properties.distance_m, 0);
  const condition = properties.traffic_status || "unavailable";
  const traffic = condition === "unavailable"
    ? "Traffic condition unavailable; route time uses a free-flow estimate."
    : `${condition.toUpperCase()} · ${escapeHtml(properties.traffic_source)} · ${escapeHtml(properties.traffic_observed_at || "timestamp unavailable")}`;
  return `<div class="road-popup-title">${escapeHtml(properties.name)}</div>`
    + `<div>${escapeHtml(properties.highway)} · ${distance} m</div>`
    + `<div>Speed: ${fmt(properties.speed_kph, 0)} km/h (${escapeHtml(properties.speed_source)})</div>`
    + `<div>One-way tag: ${escapeHtml(properties.oneway)}</div>`
    + `<div class="road-popup-source">${traffic}</div>`
    + (properties.traffic_incident ? `<div>${escapeHtml(properties.traffic_incident)}</div>` : "");
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

async function loadNetwork(fitMap = false) {
  const collection = await api("/api/map/network");
  if (state.roads) state.map.removeLayer(state.roads);
  const renderer = L.canvas({ padding: 0.5 });
  state.roads = L.geoJSON(collection, {
    renderer,
    filter: (feature) => feature.properties.feature_type !== "intersection",
    style: (feature) => {
      if (feature.properties.feature_type === "intersection") return {};
      const colors = { normal: "#15956a", congested: "#e59025", heavy: "#dc453f", blocked: "#791f32", unavailable: "#748493" };
      return { color: colors[feature.properties.traffic_status] || colors.unavailable, weight: 1.35, opacity: 0.68 };
    },
    onEachFeature: (feature, layer) => {
      if (feature.properties.feature_type === "intersection") return;
      layer.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        layer.bindPopup(roadPopup(feature.properties)).openPopup();
      });
    },
  }).addTo(state.map);
  if (state.intersections) state.map.removeLayer(state.intersections);
  if (state.intersectionZoomHandler) state.map.off("zoomend", state.intersectionZoomHandler);
  state.intersectionsVisible = false;
  state.intersections = L.geoJSON(collection, {
    renderer,
    filter: (feature) => feature.properties.feature_type === "intersection",
    pointToLayer: (_feature, latlng) => L.circleMarker(latlng, {
      radius: 1.6, color: "#607689", weight: 0.5, fillColor: "#f8fbfc", fillOpacity: 0.75,
    }),
  });
  state.intersectionZoomHandler = () => {
    const shouldShow = state.map.getZoom() >= 17;
    if (shouldShow && !state.intersectionsVisible) state.intersections.addTo(state.map);
    if (!shouldShow && state.intersectionsVisible) state.map.removeLayer(state.intersections);
    state.intersectionsVisible = shouldShow;
  };
  state.map.on("zoomend", state.intersectionZoomHandler);
  state.intersectionZoomHandler();
  const bounds = state.roads.getBounds();
  if (fitMap && bounds.isValid()) state.map.fitBounds(bounds.pad(0.04));
}

function updateMarkers() {
  state.markerLayer.clearLayers();
  if (state.startPoint) {
    L.marker(state.startPoint, { icon: createMarkerIcon("ambulance", "A"), zIndexOffset: 500 })
      .bindTooltip("Ambulance starting point", { direction: "top" })
      .addTo(state.markerLayer);
  }
  if (state.emergencyPoint) {
    L.marker(state.emergencyPoint, { icon: createMarkerIcon("emergency", "!"), zIndexOffset: 600 })
      .bindTooltip("Emergency destination", { direction: "top" })
      .addTo(state.markerLayer);
  }
  state.hospitals.forEach((hospital) => {
    const marker = L.marker([hospital.latitude, hospital.longitude], { icon: hospitalIcon(), zIndexOffset: 400 });
    marker.bindPopup(`<div class="road-popup-title">${escapeHtml(hospital.name)}</div>`
      + `<div>OpenStreetMap place · road access snap ${fmt(hospital.snap_distance_m, 0)} m</div>`
      + "<div class='road-popup-source'>Capacity and current availability unknown.</div>");
    marker.addTo(state.markerLayer);
  });
}

function setSelectionMode(mode) {
  state.selectionMode = state.selectionMode === mode ? null : mode;
  document.querySelectorAll(".select-map-button").forEach((button) => {
    const selected = button.dataset.mode === state.selectionMode;
    button.classList.toggle("selected", selected);
    if (selected) button.textContent = "Click a road on the map to set this location";
    else button.textContent = button.dataset.mode === "ambulance"
      ? "⌖ Pick ambulance location on map" : "⌖ Pick emergency on map";
  });
  byId("map-instruction").textContent = state.selectionMode
    ? `Click a nearby road to set the ${state.selectionMode === "ambulance" ? "ambulance" : "emergency"} location`
    : "Select a location or review the default route";
}

async function pickMapLocation(event) {
  if (!state.selectionMode) return;
  const mode = state.selectionMode;
  try {
    const point = await api("/api/map/snap", {
      method: "POST",
      body: JSON.stringify({ latitude: event.latlng.lat, longitude: event.latlng.lng }),
    });
    if (mode === "ambulance") {
      state.startNode = point.node;
      state.startPoint = [point.latitude, point.longitude];
      byId("start-node").value = `Intersection ${point.node}`;
    } else {
      state.emergencyNode = point.node;
      state.emergencyPoint = [point.latitude, point.longitude];
      byId("emergency-node").value = `Intersection ${point.node}`;
    }
    setSelectionMode(null);
    clearCurrentRoute();
    updateMarkers();
    updateSummaryLabels();
    showToast(`Location snapped to intersection ${point.node} (${point.snap_distance_m} m).`);
  } catch (error) {
    showToast(error.message, true);
  }
}

function clearCurrentRoute() {
  state.routeLayer.clearLayers();
  state.dispatch = null;
  byId("mission-status").textContent = "STANDBY";
  byId("mission-status").classList.remove("active");
  byId("response-time").innerHTML = "—<em> min</em>";
  byId("response-distance").innerHTML = "—<em> km</em>";
  byId("arrival-time").textContent = "—";
  byId("alternative-list").innerHTML = '<span class="muted">Dispatch to calculate alternatives.</span>';
  byId("alternative-count").textContent = "0";
  byId("recommended-hospital").innerHTML = '<span class="muted">Dispatch a route to calculate hospital options.</span>';
  byId("stat-dispatches").textContent = "0";
  byId("dispatch-stat-label").textContent = "No active route";
  updateSummaryLabels();
}

function updateSummaryLabels() {
  byId("summary-start").textContent = state.startNode ? `Intersection ${state.startNode}` : "Choose a map location";
  byId("summary-emergency").textContent = state.emergencyNode ? `Intersection ${state.emergencyNode}` : "Choose a map location";
}

function routeLine(coordinates, recommended = true) {
  if (!coordinates || coordinates.length < 2) return null;
  const style = recommended
    ? { color: "#079b91", weight: 5, opacity: 0.95, lineCap: "round", lineJoin: "round" }
    : { color: "#d1943e", weight: 3, opacity: 0.88, dashArray: "7 8", lineCap: "round" };
  return L.polyline(coordinates, style).addTo(state.routeLayer);
}

function renderHospital(result) {
  const hospital = result.recommended_hospital;
  if (!hospital) {
    byId("recommended-hospital").innerHTML = '<span class="muted">No reachable mapped hospital was found.</span>';
    return;
  }
  const route = result.hospital_options.find((option) => option.hospital.id === hospital.id);
  if (!route) {
    byId("recommended-hospital").innerHTML = '<span class="muted">No reachable mapped hospital was found.</span>';
    return;
  }
  byId("recommended-hospital").innerHTML = `<div class="hospital-recommend-card">`
    + `<strong>${escapeHtml(hospital.name)}</strong>`
    + `<small>Fastest reachable from the emergency · OpenStreetMap mapped</small>`
    + `<small class="hospital-metrics">${fmt(route.travel_time_min, 1)} min · ${fmt(route.distance_km, 2)} km to nearest road access</small>`
    + `<small>Facility availability and capacity unknown · road snap ${hospital.snap_distance_m} m</small></div>`;
}

function renderAlternatives(alternatives) {
  byId("alternative-count").textContent = String(alternatives.length);
  if (!alternatives.length) {
    byId("alternative-list").innerHTML = '<span class="muted">No separate open alternative was found.</span>';
    return;
  }
  byId("alternative-list").innerHTML = alternatives.map((item, index) => {
    routeLine(item.coordinates, false);
    return `<div class="alternative-item"><div><strong>Alternative ${index + 1}</strong>`
      + `<small>${fmt(item.distance_km, 2)} km</small></div>`
      + `<b>${fmt(item.travel_time_min, 1)} min</b></div>`;
  }).join("");
}

function renderDispatch(result) {
  state.dispatch = result;
  state.routeLayer.clearLayers();
  routeLine(result.response_route.coordinates, true);
  renderAlternatives(result.alternatives || []);
  renderHospital(result);
  byId("response-time").innerHTML = `${fmt(result.response_route.travel_time_min, 1)}<em> min</em>`;
  byId("response-distance").innerHTML = `${fmt(result.response_route.distance_km, 2)}<em> km</em>`;
  const arrival = result.estimated_arrival_at ? new Date(result.estimated_arrival_at) : null;
  byId("arrival-time").textContent = arrival && !Number.isNaN(arrival.valueOf())
    ? arrival.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—";
  byId("mission-status").textContent = "ROUTE ACTIVE";
  byId("mission-status").classList.add("active");
  byId("stat-dispatches").textContent = "1";
  byId("dispatch-stat-label").textContent = "Route calculated";
  byId("form-message").textContent = "A* selected the route; UCS verified its cost.";
  byId("form-message").classList.remove("error");
  updateSummaryLabels();
  updateMarkers();
  const bounds = result.response_route.coordinates.map((point) => point);
  if (bounds.length) state.map.fitBounds(L.latLngBounds(bounds).pad(0.12), { maxZoom: 16 });
  if (result.route_changed === true) showToast("Traffic data changed and the recommended route was recalculated.");
  else if (result.route_changed === false) showToast("Route recalculated; the recommended path is unchanged.");
}

async function dispatch(recalculate = false) {
  if (!state.startNode || !state.emergencyNode) {
    showToast("Choose both the ambulance and emergency locations first.", true);
    return;
  }
  const button = byId("dispatch-button");
  const oldText = button.innerHTML;
  button.disabled = true;
  button.innerHTML = "<span>Calculating route…</span><span>⋯</span>";
  byId("form-message").textContent = "Checking A* route against UCS…";
  byId("form-message").classList.remove("error");
  try {
    const endpoint = recalculate ? "/api/route/recalculate" : "/api/dispatch";
    const result = await api(endpoint, {
      method: "POST",
      body: JSON.stringify({
        start_node: state.startNode,
        emergency_node: state.emergencyNode,
        hospital_id: byId("hospital-select").value,
      }),
    });
    if (result.map_updated) {
      await loadNetwork();
      await loadTraffic();
    }
    if (!result.success) {
      clearCurrentRoute();
      byId("form-message").textContent = result.message || "No route is available.";
      byId("form-message").classList.add("error");
      showToast(result.message || "No open route is available.", true);
      return;
    }
    renderDispatch(result);
  } catch (error) {
    byId("form-message").textContent = error.message;
    byId("form-message").classList.add("error");
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.innerHTML = oldText;
  }
}

async function loadHealth() {
  const data = await api("/api/health");
  byId("stat-intersections").textContent = Number(data.intersections).toLocaleString();
  byId("stat-roads").textContent = Number(data.road_segments).toLocaleString();
  byId("map-coverage").textContent = `${Number(data.graph_nodes).toLocaleString()} road nodes · 2.5 km query`;
  if (state.startNode === null) {
    state.startNode = data.default_start_node;
    state.startPoint = [data.default_start_latitude, data.default_start_longitude];
    byId("start-node").value = `Intersection ${state.startNode} · Liberty Market`;
  }
  if (state.emergencyNode === null) {
    state.emergencyNode = data.default_emergency_node;
    state.emergencyPoint = [data.default_emergency_latitude, data.default_emergency_longitude];
    byId("emergency-node").value = `Intersection ${state.emergencyNode} · default map point`;
  }
  updateMarkers();
  updateSummaryLabels();
}

async function loadHospitals() {
  const data = await api("/api/hospitals");
  state.hospitals = data.hospitals || [];
  const selector = byId("hospital-select");
  state.hospitals.forEach((hospital) => {
    const option = document.createElement("option");
    option.value = hospital.id;
    option.textContent = hospital.name;
    selector.appendChild(option);
  });
  byId("hospital-list").innerHTML = state.hospitals.length
    ? state.hospitals.map((hospital) => `<div class="hospital-item"><span class="hospital-symbol">✚</span><div><strong>${escapeHtml(hospital.name)}</strong><small>OSM place · availability unknown</small></div></div>`).join("")
    : '<span class="muted">No mapped hospitals fall within the cached road coverage.</span>';
  updateMarkers();
}

async function loadTraffic() {
  const data = await api("/api/traffic");
  state.trafficAvailable = data.current_source === "real_time";
  state.trafficConfigured = Boolean(data.sources?.real_time?.configured);
  byId("stat-observations").textContent = String(data.road_level_observations);
  byId("stat-congested").textContent = `${data.congested_roads_known} known`;
  byId("stat-blocked").textContent = `${data.blocked_roads_known} known`;
  byId("last-update").textContent = data.last_update || "No live observation";
  byId("traffic-headline").textContent = data.current_label;
  byId("traffic-detail-label").textContent = data.current_source === "real_time"
    ? `${data.mapped_edges} exact OSM edge matches` : "Road conditions are unknown";
  byId("traffic-source-chip").textContent = data.current_source === "real_time"
    ? `Live · ${data.sources.real_time.provider}` : "OSM free-flow estimates";
  byId("traffic-note").textContent = data.reason || "Historical zone data and model estimates remain separate from road observations.";
  byId("stat-observation-detail").textContent = data.current_source === "real_time"
    ? `${data.mapped_edges} matched OSM edges` : "No mapped road observations";
  byId("stat-congested-detail").textContent = data.current_source === "real_time"
    ? "Congested and heavy observations" : "No feed; other roads unknown";
  byId("stat-blocked-detail").textContent = data.current_source === "real_time"
    ? "Verified closure reports only" : "Closure data unavailable";
  byId("traffic-observation-summary").textContent = `${data.road_level_observations} · ${data.mapped_edges} edges`;
  byId("traffic-last-observation").textContent = data.last_update || "Unavailable";
  const incidentList = byId("incident-list");
  incidentList.innerHTML = data.incidents?.length
    ? data.incidents.map((item) => `<div class="incident-item"><strong>${escapeHtml(item.road_name)}</strong><span>${escapeHtml(item.description)}</span><small>${escapeHtml(item.source)} · ${escapeHtml(item.observed_at)}</small></div>`).join("")
    : '<span class="muted">No verified incidents available.</span>';
  const conditionCard = byId("traffic-condition-card");
  conditionCard.innerHTML = data.current_source === "real_time"
    ? `<span class="warning-icon">●</span><div><strong>Live observations · ${escapeHtml(data.sources.real_time.provider)}</strong><small>${data.mapped_edges} exact OSM edge matches · observed ${escapeHtml(data.last_update || "time unavailable")}</small></div>`
    : `<span class="warning-icon">!</span><div><strong>Live data unavailable</strong><small>${escapeHtml(data.reason || "Displayed route times use OSM free-flow estimates.")}</small></div>`;
  byId("traffic-status-dot").className = `status-dot ${data.current_source === "real_time" ? "status-good" : "status-muted"}`;
  return data;
}

function renderBars(container, rows, valueKey, labelKey, colorClass = "") {
  if (!rows || !rows.length) {
    container.innerHTML = '<span class="muted">No historical data available.</span>';
    return;
  }
  const maximum = Math.max(...rows.map((row) => Number(row[valueKey]) || 0), 0.01);
  container.innerHTML = rows.map((row) => {
    const value = Number(row[valueKey]) || 0;
    const height = Math.max(4, value / maximum * 66);
    return `<div class="bar-column ${colorClass}"><span class="bar-value">${fmt(value, 1)}</span>`
      + `<div class="bar" style="height:${height}px"></div><span class="bar-label" title="${escapeHtml(row[labelKey])}">${escapeHtml(row[labelKey])}</span></div>`;
  }).join("");
}

function renderModelMetrics(report) {
  const container = byId("model-chart");
  if (!report || !Array.isArray(report.results)) {
    container.innerHTML = `<span class="muted">${escapeHtml(report?.note || "Run the historical model experiment to show its metrics.")}</span>`;
    return;
  }
  container.innerHTML = report.results.map((row) => `<div class="model-result"><strong>${escapeHtml(row.model)}</strong>`
    + `<span>MAE ${fmt(row.mae, 3)}<br>RMSE ${fmt(row.rmse, 3)}<br>R² ${fmt(row.r2, 3)}</span></div>`).join("");
}

function renderAlgorithms(rows) {
  const container = byId("algorithm-chart");
  if (!rows || !rows.length) {
    container.innerHTML = '<span class="muted">No algorithm measurements available.</span>';
    return;
  }
  const maxExpanded = Math.max(...rows.map((row) => row.expanded_nodes), 1);
  container.innerHTML = rows.map((row) => {
    const shortName = row.algorithm.startsWith("UCS") ? "UCS" : row.algorithm.startsWith("A*") ? "A*" : "BFS";
    const className = shortName === "A*" ? "astar" : shortName.toLowerCase();
    const width = Math.max(2, row.expanded_nodes / maxExpanded * 100);
    return `<div class="algorithm-row ${className}" title="${fmt(row.travel_time_min, 2)} min · ${fmt(row.distance_km, 2)} km">`
      + `<span class="algorithm-name">${shortName} · ${Number(row.expanded_nodes).toLocaleString()} expanded</span>`
      + `<div class="algorithm-bar-bg"><div class="algorithm-bar" style="width:${width}%"></div></div>`
      + `<span class="algorithm-value">${fmt(row.median_ms, 2)} ms</span></div>`;
  }).join("");
}

async function loadAnalytics() {
  try {
    const data = await api("/api/analytics");
    if (data.historical?.time_slots) {
      renderBars(byId("time-chart"), data.historical.time_slots, "median_multiplier", "name");
      renderBars(byId("day-chart"), data.historical.weekday_weekend, "median_estimated_minutes", "name", "teal");
    } else {
      byId("time-chart").innerHTML = '<span class="muted">Historical dataset unavailable.</span>';
      byId("day-chart").innerHTML = '<span class="muted">Historical dataset unavailable.</span>';
    }
    renderModelMetrics(data.model_metrics);
    renderAlgorithms(data.algorithms);
  } catch (error) {
    byId("time-chart").innerHTML = `<span class="muted">${escapeHtml(error.message)}</span>`;
  }
}

async function refreshDashboard(silent = false) {
  try {
    const result = await api("/api/traffic/refresh", { method: "POST" });
    if (result.map_updated) await loadNetwork();
    await loadTraffic();
    if (result.route) renderDispatch(result.route);
    if (!silent) showToast(result.message);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function startDashboard() {
  initMap();
  byId("dispatch-button").addEventListener("click", () => dispatch(false));
  byId("refresh-button").addEventListener("click", () => refreshDashboard(false));
  byId("fit-map-button").addEventListener("click", () => {
    const bounds = state.roads?.getBounds();
    if (bounds?.isValid()) state.map.fitBounds(bounds.pad(0.04));
  });
  document.querySelectorAll(".select-map-button").forEach((button) => {
    button.addEventListener("click", () => setSelectionMode(button.dataset.mode));
  });
  try {
    await loadNetwork(true);
    await loadHealth();
    await Promise.all([loadHospitals(), loadTraffic(), loadAnalytics()]);
    state.map.invalidateSize();
    window.setInterval(() => {
      if ((state.trafficAvailable || state.trafficConfigured) && !document.hidden) refreshDashboard(true);
    }, 60000);
  } catch (error) {
    showToast(error.message, true);
    byId("map-instruction").textContent = "Unable to load map data from the local server.";
  }
}

window.addEventListener("DOMContentLoaded", startDashboard);
