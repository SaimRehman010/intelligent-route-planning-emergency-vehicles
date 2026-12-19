const state = {
  map: null,
  roads: null,
  intersections: null,
  intersectionZoomHandler: null,
  routeLayer: null,
  markerLayer: null,
  hospitals: [],
  startNode: null,
  emergencyNode: null,
  startPoint: null,
  emergencyPoint: null,
  selectedHospitalId: null,
  selectionMode: null,
  trafficAvailable: false,
  trafficConfigured: false,
  toastTimer: null,
};

const byId = (id) => document.getElementById(id);
const fmt = (value, digits = 1) => Number(value).toFixed(digits);

function showToast(message, isError = false) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.className = `toast show${isError ? " error" : ""}`;
  clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => { toast.className = "toast"; }, 4000);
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
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.detail || result.message || `Request failed (${response.status})`);
  return result;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function locationIcon(kind, selected = false) {
  const options = {
    ambulance: { size: 32, className: "ambulance-marker", label: "A" },
    incident: { size: 29, className: "emergency-marker", label: "!" },
    hospital: { size: 26, className: `hospital-marker${selected ? " selected" : ""}`, label: "+" },
  }[kind];
  return L.divIcon({
    className: "",
    html: `<div class="map-marker ${options.className}">${options.label}</div>`,
    iconSize: [options.size, options.size],
    iconAnchor: [options.size / 2, options.size / 2],
  });
}

function initMap() {
  state.map = L.map("map").setView([31.5118, 74.3462], 14);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(state.map);
  state.routeLayer = L.layerGroup().addTo(state.map);
  state.markerLayer = L.layerGroup().addTo(state.map);
  state.map.on("click", pickMapLocation);
}

function roadPopup(properties) {
  const status = properties.traffic_status || "unavailable";
  const traffic = status === "unavailable"
    ? "No verified condition is available for this road."
    : `${status.toUpperCase()} · ${escapeHtml(properties.traffic_source)} · ${escapeHtml(properties.traffic_observed_at || "time unavailable")}`;
  return `<div class="road-popup-title">${escapeHtml(properties.name)}</div>`
    + `<div>${escapeHtml(properties.highway)} · ${fmt(properties.distance_m, 0)} m</div>`
    + `<div>Estimated speed: ${fmt(properties.speed_kph, 0)} km/h · ${escapeHtml(properties.speed_source)}</div>`
    + `<div>One way: ${escapeHtml(properties.oneway)}</div>`
    + `<div class="road-popup-source">${traffic}</div>`;
}

async function loadNetwork(fitMap = false) {
  const collection = await api("/api/map/network");
  if (state.roads) state.map.removeLayer(state.roads);
  const renderer = L.canvas({ padding: 0.5 });
  state.roads = L.geoJSON(collection, {
    renderer,
    filter: (feature) => feature.properties.feature_type !== "intersection",
    style: (feature) => {
      const colors = {
        normal: "#178753", congested: "#e58a20", heavy: "#d64b43",
        blocked: "#912f35", unavailable: "#85929c",
      };
      return { color: colors[feature.properties.traffic_status] || colors.unavailable, weight: 1.5, opacity: 0.72 };
    },
    onEachFeature: (feature, layer) => {
      layer.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        layer.bindPopup(roadPopup(feature.properties)).openPopup();
      });
    },
  }).addTo(state.map);

  if (state.intersections) state.map.removeLayer(state.intersections);
  if (state.intersectionZoomHandler) state.map.off("zoomend", state.intersectionZoomHandler);
  state.intersections = L.geoJSON(collection, {
    renderer,
    filter: (feature) => feature.properties.feature_type === "intersection",
    pointToLayer: (_feature, point) => L.circleMarker(point, {
      radius: 1.5, color: "#627789", weight: 0.5, fillColor: "white", fillOpacity: 0.75,
    }),
  });
  state.intersectionZoomHandler = () => {
    if (state.map.getZoom() >= 17) state.intersections.addTo(state.map);
    else state.map.removeLayer(state.intersections);
  };
  state.map.on("zoomend", state.intersectionZoomHandler);
  state.intersectionZoomHandler();
  const bounds = state.roads.getBounds();
  if (fitMap && bounds.isValid()) state.map.fitBounds(bounds.pad(0.04));
}

function updateMarkers() {
  state.markerLayer.clearLayers();
  if (state.startPoint) {
    L.marker(state.startPoint, { icon: locationIcon("ambulance"), zIndexOffset: 500 })
      .bindTooltip("Ambulance start")
      .addTo(state.markerLayer);
  }
  if (state.emergencyPoint) {
    L.marker(state.emergencyPoint, { icon: locationIcon("incident"), zIndexOffset: 600 })
      .bindTooltip("Emergency incident")
      .addTo(state.markerLayer);
  }
  state.hospitals.forEach((hospital) => {
    const selected = hospital.id === state.selectedHospitalId;
    const point = [hospital.access_latitude, hospital.access_longitude];
    L.marker(point, { icon: locationIcon("hospital", selected), zIndexOffset: selected ? 450 : 400 })
      .bindPopup(`<div class="road-popup-title">${escapeHtml(hospital.name)}</div>`
        + `<div>Route ends at road access node ${hospital.access_node}.</div>`
        + `<div class="road-popup-source">Mapped place is ${fmt(hospital.snap_distance_m, 0)} m from this node. Capacity and availability are unknown.</div>`)
      .addTo(state.markerLayer);
  });
}

function setSelectionMode(mode) {
  state.selectionMode = state.selectionMode === mode ? null : mode;
  document.querySelectorAll(".select-map-button").forEach((button) => {
    const active = button.dataset.mode === state.selectionMode;
    button.classList.toggle("selected", active);
    button.textContent = active
      ? "Click a nearby road on the map"
      : button.dataset.mode === "ambulance" ? "Choose ambulance point on map" : "Choose emergency point on map";
  });
  byId("map-instruction").textContent = state.selectionMode
    ? `Click a nearby road to set the ${state.selectionMode} location.`
    : "Choose locations, then calculate both journeys.";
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
      byId("start-node").value = `Road node ${point.node}`;
    } else {
      state.emergencyNode = point.node;
      state.emergencyPoint = [point.latitude, point.longitude];
      byId("emergency-node").value = `Road node ${point.node}`;
    }
    setSelectionMode(null);
    updateMarkers();
    if (state.startNode !== null && state.emergencyNode !== null) await dispatch();
    else showToast(`Location set at road node ${point.node}.`);
  } catch (error) {
    showToast(error.message, true);
  }
}

function clearRoutes() {
  state.routeLayer.clearLayers();
  state.selectedHospitalId = null;
  byId("mission-status").textContent = "WAITING";
  byId("mission-status").classList.remove("active");
  byId("response-nodes").textContent = "Choose locations to begin.";
  byId("response-time").innerHTML = "—<em> min</em>";
  byId("response-distance").innerHTML = "—<em> km</em>";
  byId("hospital-name").textContent = "Hospital will be selected after dispatch.";
  byId("hospital-nodes").textContent = "This route starts at the incident node.";
  byId("hospital-time").innerHTML = "—<em> min</em>";
  byId("hospital-distance").innerHTML = "—<em> km</em>";
  updateMarkers();
}

function routeLine(coordinates, color) {
  if (!coordinates || coordinates.length < 2) return;
  L.polyline(coordinates, {
    color, weight: 5, opacity: 0.95, lineCap: "round", lineJoin: "round",
  }).addTo(state.routeLayer);
}

function renderDispatch(result) {
  state.routeLayer.clearLayers();
  state.selectedHospitalId = result.selected_hospital?.id || null;
  const response = result.response_route;
  const hospital = result.hospital_route;
  if (response) {
    routeLine(response.coordinates, "#1976d2");
    byId("response-nodes").textContent = `${response.start_node} → ${response.destination_node}`;
    byId("response-time").innerHTML = `${fmt(response.travel_time_min)}<em> min</em>`;
    byId("response-distance").innerHTML = `${fmt(response.distance_km, 2)}<em> km</em>`;
  }
  if (hospital && state.selectedHospitalId) {
    routeLine(hospital.coordinates, "#198754");
    byId("hospital-name").textContent = result.selected_hospital.name;
    byId("hospital-nodes").textContent = `${hospital.start_node} → ${hospital.destination_node} · selected hospital access node`;
    byId("hospital-time").innerHTML = `${fmt(hospital.travel_time_min)}<em> min</em>`;
    byId("hospital-distance").innerHTML = `${fmt(hospital.distance_km, 2)}<em> km</em>`;
  } else {
    byId("hospital-name").textContent = "No hospital is reachable from this incident.";
    byId("hospital-nodes").textContent = "The incident route is available; hospital route is not.";
    byId("hospital-time").innerHTML = "—<em> min</em>";
    byId("hospital-distance").innerHTML = "—<em> km</em>";
  }
  byId("mission-status").textContent = "ROUTES READY";
  byId("mission-status").classList.add("active");
  byId("form-message").textContent = result.selected_hospital
    ? `A* selected ${result.selected_hospital.name} for the incident-to-hospital route.`
    : result.message;
  byId("form-message").classList.remove("error");
  updateMarkers();

  const points = [
    ...(response?.coordinates || []),
    ...(hospital?.coordinates || []),
  ];
  if (points.length) {
    const bounds = L.latLngBounds(points);
    if (bounds.isValid()) state.map.fitBounds(bounds.pad(0.12), { maxZoom: 16 });
  }
}

async function dispatch(recalculate = false) {
  if (state.startNode === null || state.emergencyNode === null) {
    showToast("Choose both locations on the map first.", true);
    return;
  }
  const button = byId("dispatch-button");
  const oldText = button.textContent;
  button.disabled = true;
  button.textContent = "Calculating A* routes…";
  clearRoutes();
  byId("form-message").textContent = "Finding the incident route and a reachable hospital…";
  byId("form-message").classList.remove("error");
  try {
    const result = await api(recalculate ? "/api/route/recalculate" : "/api/dispatch", {
      method: "POST",
      body: JSON.stringify({
        start_node: state.startNode,
        emergency_node: state.emergencyNode,
        hospital_id: byId("hospital-select").value,
      }),
    });
    if (result.map_updated) await loadNetwork();
    if (!result.success) {
      clearRoutes();
      byId("form-message").textContent = result.message || "No route is available.";
      byId("form-message").classList.add("error");
      showToast(result.message || "No route is available.", true);
      return;
    }
    renderDispatch(result);
  } catch (error) {
    clearRoutes();
    byId("form-message").textContent = error.message;
    byId("form-message").classList.add("error");
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = oldText;
  }
}

async function loadHealth() {
  const data = await api("/api/health");
  byId("map-coverage").textContent = `${Number(data.graph_nodes).toLocaleString()} road nodes · ${Number(data.road_segments).toLocaleString()} road links`;
  state.startNode = data.default_start_node;
  state.startPoint = [data.default_start_latitude, data.default_start_longitude];
  state.emergencyNode = data.default_emergency_node;
  state.emergencyPoint = [data.default_emergency_latitude, data.default_emergency_longitude];
  byId("start-node").value = `Road node ${state.startNode} · default start`;
  byId("emergency-node").value = `Road node ${state.emergencyNode} · default incident`;
  updateMarkers();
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
    ? state.hospitals.map((hospital) => `<div class="hospital-item"><span class="hospital-symbol">+</span><span>${escapeHtml(hospital.name)}<small>Road access node ${hospital.access_node}</small></span></div>`).join("")
    : '<span class="muted">No mapped hospitals are available.</span>';
  updateMarkers();
}

async function loadTraffic() {
  const data = await api("/api/traffic");
  state.trafficAvailable = data.current_source === "real_time";
  state.trafficConfigured = Boolean(data.sources?.real_time?.configured);
  byId("traffic-headline").textContent = data.current_label || "Traffic status unavailable";
  byId("traffic-detail").textContent = data.current_source === "real_time"
    ? `${data.mapped_edges} matching road links · ${data.congested_roads_known} congested · ${data.blocked_roads_known} blocked`
    : "No verified live road observations. Route times use OSM speed estimates.";
  byId("traffic-last-update").textContent = data.last_update
    ? `Last observation: ${data.last_update}` : "No live observation";
  byId("incident-list").innerHTML = data.incidents?.length
    ? data.incidents.map((incident) => `<div class="incident-item"><strong>${escapeHtml(incident.road_name)}</strong><span>${escapeHtml(incident.description)}</span><small>${escapeHtml(incident.source)} · ${escapeHtml(incident.observed_at)}</small></div>`).join("")
    : "";
  return data;
}

async function refreshTraffic() {
  try {
    const result = await api("/api/traffic/refresh", { method: "POST" });
    if (result.map_updated) await loadNetwork();
    await loadTraffic();
    if (result.route) renderDispatch(result.route);
    showToast(result.message || "Traffic status refreshed.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function startDashboard() {
  initMap();
  byId("dispatch-button").addEventListener("click", () => dispatch());
  byId("refresh-button").addEventListener("click", refreshTraffic);
  byId("fit-map-button").addEventListener("click", () => {
    const bounds = state.roads?.getBounds();
    if (bounds?.isValid()) state.map.fitBounds(bounds.pad(0.04));
  });
  byId("hospital-select").addEventListener("change", () => {
    if (state.startNode !== null && state.emergencyNode !== null) dispatch();
  });
  document.querySelectorAll(".select-map-button").forEach((button) => {
    button.addEventListener("click", () => setSelectionMode(button.dataset.mode));
  });
  try {
    await loadNetwork(true);
    await loadHealth();
    await Promise.all([loadHospitals(), loadTraffic()]);
    state.map.invalidateSize();
    window.setInterval(() => {
      if ((state.trafficAvailable || state.trafficConfigured) && !document.hidden) refreshTraffic();
    }, 60000);
  } catch (error) {
    showToast(error.message, true);
    byId("map-instruction").textContent = "The map could not load. Check the server and try refreshing.";
  }
}

window.addEventListener("DOMContentLoaded", startDashboard);
