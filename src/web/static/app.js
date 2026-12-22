const state = { map: null, roads: null, zones: null, intersections: null, routes: null, markers: null,
  hospitals: [], selectedHospitalId: null, startPoint: null, incidentPoint: null, startNode: null, incidentNode: null,
  selectionMode: null, toastTimer: null };
const byId = (id) => document.getElementById(id);
const fmt = (value, digits = 1) => Number(value).toFixed(digits);

async function api(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options, signal: controller.signal });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(body.detail)
        ? body.detail.map((issue) => `${(issue.loc || []).slice(-1)[0] || "Input"}: ${issue.msg}`).join("; ")
        : body.detail;
      throw new Error(detail || body.message || `Request failed (${response.status})`);
    }
    return body;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The server did not respond in time. Please try again.");
    throw error;
  } finally { clearTimeout(timer); }
}
function showToast(message, isError = false) {
  const toast = byId("toast"); toast.textContent = message;
  toast.className = `toast show${isError ? " error" : ""}`;
  clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => { toast.className = "toast"; }, 4000);
}
function escapeHtml(value) { return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]); }
function locationIcon(kind, selected = false) {
  const m = { ambulance: [32, "ambulance-marker", "A"], incident: [29, "emergency-marker", "!"], hospital: [27, `hospital-marker${selected ? " selected" : ""}`, "+"] }[kind];
  return L.divIcon({ className: "", html: `<div class="map-marker ${m[1]}">${m[2]}</div>`, iconSize: [m[0], m[0]], iconAnchor: [m[0] / 2, m[0] / 2] });
}
function initMap() {
  state.map = L.map("map", { preferCanvas: true }).setView([31.520, 74.337], 13);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>' }).addTo(state.map);
  state.routes = L.layerGroup().addTo(state.map); state.markers = L.layerGroup().addTo(state.map);
  state.map.on("click", pickMapLocation);
}
function loadLayers(collection, fit = false) {
  [state.roads, state.zones, state.intersections].forEach((layer) => { if (layer) state.map.removeLayer(layer); });
  const renderer = L.canvas({ padding: 0.4 });
  state.zones = L.geoJSON(collection, { renderer, filter: (f) => f.properties.feature_type === "zone",
    style: (f) => ({ color: ["#a3b4c4", "#8299aa", "#b5a58e", "#8797b0", "#a38eaa", "#9aa88d"][Number(f.properties.zone_id) % 6], weight: 1.3, opacity: 0.72, fillOpacity: 0.025, dashArray: "5 4" }),
    onEachFeature: (f, layer) => layer.bindTooltip(`Zone ${f.properties.zone_id}: ${escapeHtml(f.properties.name)}`) }).addTo(state.map);
  state.roads = L.geoJSON(collection, { renderer, filter: (f) => f.properties.feature_type === "road",
    style: (f) => ({ color: f.properties.is_context_road ? "#9ca9b4" : "#445b6e", weight: f.properties.is_context_road ? 1.15 : 1.7, opacity: f.properties.is_context_road ? 0.62 : 0.78, dashArray: f.properties.is_context_road ? "4 4" : null }),
    onEachFeature: (f, layer) => layer.bindPopup(`<strong>${escapeHtml(f.properties.name)}</strong><br>${escapeHtml(f.properties.highway)} · ${fmt(f.properties.distance_m, 0)} m<br>${f.properties.is_context_road ? "Context road outside selected zones" : `Zone membership: ${escapeHtml(f.properties.zone_ids || "not assigned")}`}`) }).addTo(state.map);
  state.intersections = L.geoJSON(collection, { renderer, filter: (f) => f.properties.feature_type === "intersection",
    pointToLayer: (_f, point) => L.circleMarker(point, { radius: 1.4, color: "#496176", weight: 0.5, fillColor: "#fff", fillOpacity: 0.8 }) });
  const study = L.geoJSON(collection, { renderer, filter: (f) => f.properties.feature_type === "study_area",
    style: { color: "#203e57", weight: 2, fillOpacity: 0, dashArray: "7 4" } }).addTo(state.map);
  if (state.map.getZoom() >= 17) state.intersections.addTo(state.map);
  state.map.off("zoomend", state.zoomHandler);
  state.zoomHandler = () => state.map.getZoom() >= 17 ? state.intersections.addTo(state.map) : state.map.removeLayer(state.intersections);
  state.map.on("zoomend", state.zoomHandler);
  if (fit && study.getBounds().isValid()) state.map.fitBounds(study.getBounds(), { padding: [25, 25] });
}
function updateMarkers() {
  state.markers.clearLayers();
  if (state.startPoint) L.marker(state.startPoint, { icon: locationIcon("ambulance"), zIndexOffset: 700 }).bindTooltip("Ambulance starting point").addTo(state.markers);
  if (state.incidentPoint) L.marker(state.incidentPoint, { icon: locationIcon("incident"), zIndexOffset: 800 }).bindTooltip("Incident location").addTo(state.markers);
  state.hospitals.forEach((h) => L.marker([h.latitude, h.longitude], { icon: locationIcon("hospital", h.id === state.selectedHospitalId), zIndexOffset: h.id === state.selectedHospitalId ? 650 : 500 }).bindTooltip(escapeHtml(h.name)).addTo(state.markers));
}
function selectMode(mode) {
  state.selectionMode = state.selectionMode === mode ? null : mode;
  document.querySelectorAll(".select-map-button").forEach((button) => { const active = button.dataset.mode === state.selectionMode; button.classList.toggle("selected", active); button.textContent = active ? "Click a road on the map" : "Choose on map"; });
  byId("map-instruction").textContent = state.selectionMode ? `Click near a road to set the ${state.selectionMode} location.` : "Set locations or use the suggested defaults, then calculate.";
}
async function pickMapLocation(event) {
  if (!state.selectionMode) return;
  try {
    const point = await api("/api/map/snap", { method: "POST", body: JSON.stringify({ latitude: event.latlng.lat, longitude: event.latlng.lng }) });
    const value = [point.latitude, point.longitude];
    if (state.selectionMode === "ambulance") { state.startPoint = value; state.startNode = point.node; byId("start-node").value = `Road intersection ${point.node}`; }
    else { state.incidentPoint = value; state.incidentNode = point.node; byId("emergency-node").value = `Road intersection ${point.node}`; }
    selectMode(null); updateMarkers(); showToast("Location set to the nearest road intersection.");
  } catch (error) { showToast(error.message, true); }
}
function routeLine(route, color) { if (route?.coordinates?.length > 1) L.polyline(route.coordinates, { color, weight: 5, opacity: 0.95, lineCap: "round", lineJoin: "round" }).addTo(state.routes); }
function renderDispatch(result) {
  state.selectedHospitalId = result.selected_hospital.id;
  state.routes.clearLayers(); routeLine(result.response_route, "#1976d2"); routeLine(result.hospital_route, "#198754");
  const a = result.response_route; const b = result.hospital_route;
  byId("response-nodes").textContent = `Road intersection ${a.start_node} → ${a.destination_node}`;
  byId("response-time").innerHTML = `${fmt(a.travel_time_min)}<em> min</em>`; byId("response-distance").innerHTML = `${fmt(a.distance_km, 2)}<em> km</em>`;
  byId("hospital-name").textContent = result.selected_hospital.name;
  byId("hospital-nodes").textContent = `Incident intersection ${b.start_node} → selected hospital access ${b.destination_node}`;
  byId("hospital-time").innerHTML = `${fmt(b.travel_time_min)}<em> min</em>`; byId("hospital-distance").innerHTML = `${fmt(b.distance_km, 2)}<em> km</em>`;
  byId("total-time").textContent = `${fmt(result.total_estimated_travel_time_min)} min`;
  byId("total-distance").textContent = `${fmt(result.total_distance_km, 2)} km total route distance`;
  byId("traffic-headline").textContent = `${result.time_slot.replaceAll("_", " ")} · ${result.weather_condition}`;
  byId("traffic-detail").textContent = `${result.historical_adjusted_route_edges || 0} route road(s) had a non-neutral historical multiplier. Other roads retain base OSM estimates; zone-pair records are used only where mapping is defensible.`;
  byId("traffic-last-update").textContent = "Historical data-based estimate · not a live observation or prediction.";
  byId("mission-status").textContent = "ROUTES READY"; byId("mission-status").classList.add("active");
  byId("form-message").textContent = `Recommended ${result.selected_hospital.name}, the fastest reachable candidate by estimated travel time.`;
  byId("form-message").classList.remove("error"); updateMarkers();
  const points = [...(a.coordinates || []), ...(b.coordinates || [])];
  if (points.length) state.map.fitBounds(L.latLngBounds(points).pad(0.12), { maxZoom: 16 });
}
async function dispatch() {
  if (!state.startPoint || !state.incidentPoint) { showToast("Choose an ambulance point and incident point first.", true); return; }
  const button = byId("dispatch-button"); button.disabled = true; button.textContent = "Calculating routes…";
  byId("form-message").textContent = "Finding the fastest incident route and reachable hospital…"; byId("form-message").classList.remove("error");
  try {
    const result = await api("/api/candidate/dispatch", { method: "POST", body: JSON.stringify({
      ambulance_location: { latitude: state.startPoint[0], longitude: state.startPoint[1] },
      incident_location: { latitude: state.incidentPoint[0], longitude: state.incidentPoint[1] },
      time_slot: byId("time-slot").value, weather_condition: byId("weather").value }) });
    if (!result.success) throw new Error(result.message || "No route is available."); renderDispatch(result);
  } catch (error) { byId("mission-status").textContent = "ROUTE ISSUE"; byId("mission-status").classList.remove("active"); byId("form-message").textContent = error.message; byId("form-message").classList.add("error"); showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Find fastest routes"; }
}
async function startDashboard() {
  initMap(); byId("dispatch-button").addEventListener("click", dispatch);
  document.querySelectorAll(".select-map-button").forEach((b) => b.addEventListener("click", () => selectMode(b.dataset.mode)));
  byId("fit-map-button").addEventListener("click", () => { const bounds = state.zones?.getBounds(); if (bounds?.isValid()) state.map.fitBounds(bounds.pad(0.04)); });
  try {
    const collection = await api("/api/map/network"); loadLayers(collection, true);
    const health = await api("/api/health");
    byId("map-coverage").textContent = `${Number(health.graph_nodes).toLocaleString()} road nodes · ${Number(health.road_segments).toLocaleString()} directed links`;
    state.startNode = health.default_start_node; state.startPoint = [health.default_start_latitude, health.default_start_longitude];
    state.incidentNode = health.default_emergency_node; state.incidentPoint = [health.default_emergency_latitude, health.default_emergency_longitude];
    byId("start-node").value = `Suggested road intersection ${state.startNode}`; byId("emergency-node").value = `Suggested road intersection ${state.incidentNode}`;
    const hospitals = await api("/api/hospitals"); state.hospitals = hospitals.hospitals || []; updateMarkers(); state.map.invalidateSize();
  } catch (error) { byId("map-instruction").textContent = "Map or routing service could not load. Check the backend and retry."; showToast(error.message, true); }
}
window.addEventListener("DOMContentLoaded", startDashboard);
