const TOKEN_KEY = "industrialZonesToken";
const USER_KEY = "industrialZonesUser";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  imageUrl: null,
  zoneNames: [],
  catalog: null,
  leafletReady: typeof window.L !== "undefined",
  mapMode: typeof window.L !== "undefined" ? "interactive" : "image",
  map: null,
  geoJsonLayer: null,
  heatLayer: null,
  incidentRiskLayer: null,
  activePredictionCircle: null,
  incidents: [],
  heatmapEnabled: true,
  selectedFeatureLayer: null,
  fullBounds: null,
  currentGeojson: null,
  zoneLayerByName: {},
};

const DEFAULT_MAP_CENTER = [4.2105, 101.9758];
const DEFAULT_MAP_ZOOM = 6;

const elements = {
  sessionName: document.getElementById("session-name"),
  sessionRole: document.getElementById("session-role"),
  logoutButton: document.getElementById("logout-button"),
  placeSelect: document.getElementById("place-select"),
  loadButton: document.getElementById("load-data"),
  refreshButton: document.getElementById("refresh-data"),
  activityStatus: document.getElementById("activity-status"),
  summaryPlace: document.getElementById("summary-place"),
  summaryCount: document.getElementById("summary-count"),
  summaryStatus: document.getElementById("summary-status"),
  summaryReady: document.getElementById("summary-ready"),
  mapImage: document.getElementById("map-image"),
  mapCanvas: document.getElementById("map-canvas"),
  imagePlaceholder: document.getElementById("image-placeholder"),
  modeInteractive: document.getElementById("mode-interactive"),
  modeImage: document.getElementById("mode-image"),
  zoomIn: document.getElementById("zoom-in"),
  zoomOut: document.getElementById("zoom-out"),
  resetView: document.getElementById("reset-view"),
  toggleHeatmap: document.getElementById("toggle-heatmap"),
  zoneSearch: document.getElementById("zone-search"),
  zoneCount: document.getElementById("zone-count"),
  zoneList: document.getElementById("zone-list"),
  
  // New UI Elements
  shelterTotal: document.getElementById("shelter-total"),
  shelterAvailability: document.getElementById("shelter-availability"),
  shelterOccupancy: document.getElementById("shelter-occupancy"),
  shelterResources: document.getElementById("shelter-resources"),
  refreshSheltersBtn: document.getElementById("refresh-shelters"),
  
  incidentSelect: document.getElementById("incident-select"),
  runPredictionBtn: document.getElementById("run-prediction"),
  predictionResults: document.getElementById("prediction-results"),
  predictionModel: document.getElementById("prediction-model"),
  predVictims: document.getElementById("pred-victims"),
  predConfidence: document.getElementById("pred-confidence"),
  predRadius: document.getElementById("pred-radius"),
  predPopulation: document.getElementById("pred-population"),
  predictionCalculation: document.getElementById("prediction-calculation"),
  predictionRecommendations: document.getElementById("prediction-recommendations"),
};

const mapStyles = {
  default: {
    color: "#0f766e",
    weight: 1,
    fillColor: "#14b8a6",
    fillOpacity: 0.42,
  },
  selected: {
    color: "#115e59",
    weight: 3,
    fillColor: "#0f766e",
    fillOpacity: 0.72,
  },
};

const riskStyles = {
  Low: {
    color: "#15803d",
    fillColor: "#22c55e",
  },
  Medium: {
    color: "#a16207",
    fillColor: "#facc15",
  },
  High: {
    color: "#b91c1c",
    fillColor: "#ef4444",
  },
};

function getRiskStyle(feature) {
  const level = feature?.properties?.risk_level || "Low";
  const colors = riskStyles[level] || riskStyles.Low;

  return {
    color: colors.color,
    weight: 1,
    fillColor: colors.fillColor,
    fillOpacity: 0.62,
  };
}

function setSession(user) {
  if (!user) {
    elements.sessionName.textContent = "No active session";
    elements.sessionRole.textContent = "-";
    elements.refreshButton.style.display = "none";
    return;
  }

  elements.sessionName.textContent = user.full_name || user.username;
  elements.sessionRole.textContent = (user.role || "user").toUpperCase();
  
  if (user.role !== "admin") {
    elements.refreshButton.style.display = "none";
    setActivity("Responder view. GIS maps are read-only.");
  } else {
    elements.refreshButton.style.display = "inline-block";
    setActivity("Admin view. You can load saved GIS data or refresh from OpenStreetMap.");
  }
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  state.token = "";
  state.user = null;
  window.location.href = "/login";
}

async function requireSession() {
  if (!state.token) {
    window.location.href = "/login";
    return false;
  }

  setSession(state.user);

  try {
    const response = await apiFetch("/api/me");
    const user = await response.json();
    state.user = user;
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    setSession(user);
    return true;
  } catch (error) {
    logout();
    return false;
  }
}

function setActivity(message) {
  elements.activityStatus.textContent = message;
}

function setLoading(isLoading) {
  elements.loadButton.disabled = isLoading;
  elements.refreshButton.disabled = isLoading;
}

function getPlace() {
  return elements.placeSelect.value || "Melaka, Malaysia";
}

function buildHeaders(includeJson = false) {
  const headers = {};
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  if (includeJson) {
    headers["Content-Type"] = "application/json";
  }
  return headers;
}

async function apiFetch(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      ...buildHeaders(options.body !== undefined),
      ...(options.headers || {}),
    },
  });

  if (!response.ok) {
    let errorMessage = `Request failed with status ${response.status}`;
    try {
      const errorData = await response.json();
      errorMessage = errorData.details || errorData.error || errorData.message || errorMessage;
    } catch (error) {
      // Keep fallback message for non-JSON response.
    }
    throw new Error(errorMessage);
  }

  return response;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function initLeafletMap() {
  if (!state.leafletReady || state.map) {
    return;
  }

  state.map = window.L.map(elements.mapCanvas, {
    zoomControl: true,
    minZoom: 4,
  }).setView(DEFAULT_MAP_CENTER, DEFAULT_MAP_ZOOM);

  window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(state.map);
}

function clearSelectedFeature() {
  if (!state.selectedFeatureLayer || !state.geoJsonLayer) {
    state.selectedFeatureLayer = null;
    return;
  }
  state.geoJsonLayer.resetStyle(state.selectedFeatureLayer);
  state.selectedFeatureLayer = null;
}

function resetInteractiveView() {
  clearSelectedFeature();

  if (!state.map) {
    return;
  }

  if (state.fullBounds && state.fullBounds.isValid()) {
    state.map.fitBounds(state.fullBounds, { padding: [24, 24], maxZoom: 12 });
  } else {
    state.map.setView(DEFAULT_MAP_CENTER, DEFAULT_MAP_ZOOM);
  }
}

function focusFeatureLayer(layer) {
  if (!state.map || !layer) {
    return;
  }

  if (state.selectedFeatureLayer === layer) {
    resetInteractiveView();
    return;
  }

  clearSelectedFeature();
  state.selectedFeatureLayer = layer;
  layer.setStyle(mapStyles.selected);
  layer.bringToFront();

  const bounds = layer.getBounds();
  if (bounds && bounds.isValid()) {
    state.map.fitBounds(bounds, { padding: [24, 24], maxZoom: 15 });
  }
}

function renderInteractiveMap(geojson, place) {
  if (!state.leafletReady) {
    setMapMode("image");
    setActivity("Interactive map library was not loaded. Falling back to image preview.");
    return;
  }

  initLeafletMap();
  state.currentGeojson = geojson;
  state.zoneLayerByName = {};

  if (state.geoJsonLayer) {
    state.map.removeLayer(state.geoJsonLayer);
  }

  state.geoJsonLayer = window.L.geoJSON(geojson, {
    style: getRiskStyle,
    onEachFeature: (feature, layer) => {
      const rawName = feature?.properties?.name;
      const name = typeof rawName === "string" ? rawName.trim() : "";
      const riskLevel = feature?.properties?.risk_level || "Low";
      const riskScore = feature?.properties?.risk_score ?? "-";
      const areaKm2 = feature?.properties?.area_km2 ?? "-";
      if (name && !state.zoneLayerByName[name]) {
        state.zoneLayerByName[name] = layer;
      }

      layer.bindTooltip(`${name || "Unnamed industrial zone"} | ${riskLevel} risk (${riskScore}%) | ${areaKm2} km2`, {
        sticky: true,
        direction: "top",
        opacity: 0.95,
      });
      layer.on("click", () => focusFeatureLayer(layer));
    },
  }).addTo(state.map);

  const layerCount = state.geoJsonLayer.getLayers().length;
  state.fullBounds = layerCount > 0 ? state.geoJsonLayer.getBounds() : null;

  clearSelectedFeature();
  if (state.fullBounds && state.fullBounds.isValid()) {
    state.map.fitBounds(state.fullBounds, { padding: [24, 24], maxZoom: 12 });
  } else {
    state.map.setView(DEFAULT_MAP_CENTER, DEFAULT_MAP_ZOOM);
  }

  if (state.mapMode === "interactive") {
    elements.imagePlaceholder.textContent = `Interactive map loaded for ${place}. Click an area to zoom in. Click again to zoom out.`;
    elements.imagePlaceholder.style.display = "grid";
    elements.imagePlaceholder.style.pointerEvents = "none";
    window.setTimeout(() => {
      elements.imagePlaceholder.style.display = "none";
      elements.imagePlaceholder.style.pointerEvents = "auto";
    }, 2400);
  }

  renderRiskOverlays();
}

function getSeverityWeight(severity) {
  const key = String(severity || "").toLowerCase();
  if (key === "critical") return 1;
  if (key === "high") return 0.85;
  if (key === "medium") return 0.55;
  return 0.3;
}

function getSeverityColor(severity) {
  const key = String(severity || "").toLowerCase();
  if (key === "critical" || key === "high") return "#dc2626";
  if (key === "medium") return "#f59e0b";
  return "#16a34a";
}

function getHeatPointsFromZones() {
  const features = state.currentGeojson?.features || [];
  return features
    .map((feature) => {
      const props = feature.properties || {};
      const lat = Number(props.centroid_latitude);
      const lng = Number(props.centroid_longitude);
      const riskScore = Number(props.risk_score || 0);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
      return [lat, lng, Math.max(0.25, Math.min(1, riskScore / 100))];
    })
    .filter(Boolean);
}

function getHeatPointsFromIncidents() {
  return state.incidents
    .map((incident) => {
      const lat = Number(incident.latitude);
      const lng = Number(incident.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
      const victimBoost = Math.min(0.25, Number(incident.victim_count || 0) / 400);
      return [lat, lng, Math.min(1, getSeverityWeight(incident.severity) + victimBoost)];
    })
    .filter(Boolean);
}

function getHeatColor(intensity) {
  if (intensity >= 0.78) return "#dc2626";
  if (intensity >= 0.55) return "#f97316";
  if (intensity >= 0.35) return "#facc15";
  return "#22c55e";
}

function createFallbackHeatLayer(points) {
  const layer = window.L.layerGroup();
  points.forEach(([lat, lng, intensity]) => {
    const color = getHeatColor(intensity);
    window.L.circleMarker([lat, lng], {
      radius: 10 + intensity * 18,
      stroke: false,
      fillColor: color,
      fillOpacity: 0.22 + intensity * 0.18,
    }).addTo(layer);
  });
  return layer;
}

function renderRiskOverlays() {
  if (!state.map || !state.leafletReady) {
    return;
  }

  if (state.heatLayer) {
    state.map.removeLayer(state.heatLayer);
    state.heatLayer = null;
  }
  if (state.incidentRiskLayer) {
    state.map.removeLayer(state.incidentRiskLayer);
    state.incidentRiskLayer = null;
  }

  const heatPoints = [
    ...getHeatPointsFromZones(),
    ...getHeatPointsFromIncidents(),
  ];

  if (state.heatmapEnabled && heatPoints.length) {
    if (window.L.heatLayer) {
      state.heatLayer = window.L.heatLayer(heatPoints, {
        radius: 34,
        blur: 26,
        maxZoom: 13,
        gradient: {
          0.25: "#22c55e",
          0.55: "#facc15",
          0.78: "#f97316",
          1.0: "#dc2626",
        },
      }).addTo(state.map);
    } else {
      state.heatLayer = createFallbackHeatLayer(heatPoints).addTo(state.map);
    }
  }

  state.incidentRiskLayer = window.L.layerGroup();
  state.incidents.forEach((incident) => {
    const lat = Number(incident.latitude);
    const lng = Number(incident.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

    const color = getSeverityColor(incident.severity);
    const radius = 600 + getSeverityWeight(incident.severity) * 1800;
    window.L.circle([lat, lng], {
      radius,
      color,
      fillColor: color,
      fillOpacity: 0.18,
      weight: 2,
    })
      .bindTooltip(`${incident.incident_type?.replace(/_/g, " ") || "Incident"} | ${incident.severity || "medium"} severity`, {
        sticky: true,
      })
      .addTo(state.incidentRiskLayer);
  });
  state.incidentRiskLayer.addTo(state.map);
}

function toggleHeatmap() {
  state.heatmapEnabled = !state.heatmapEnabled;
  elements.toggleHeatmap.textContent = state.heatmapEnabled ? "Heatmap On" : "Heatmap Off";
  elements.toggleHeatmap.classList.toggle("ghost-button", !state.heatmapEnabled);
  elements.toggleHeatmap.classList.toggle("accent-button", state.heatmapEnabled);
  renderRiskOverlays();
}

function setMapMode(mode) {
  if (mode === "interactive" && !state.leafletReady) {
    state.mapMode = "image";
  } else {
    state.mapMode = mode;
  }

  const interactive = state.mapMode === "interactive";

  elements.modeInteractive.classList.toggle("mode-button-active", interactive);
  elements.modeImage.classList.toggle("mode-button-active", !interactive);
  elements.zoomIn.disabled = !interactive;
  elements.zoomOut.disabled = !interactive;
  elements.resetView.disabled = !interactive;

  elements.mapCanvas.style.display = interactive ? "block" : "none";

  if (interactive) {
    elements.mapImage.style.display = "none";
    elements.imagePlaceholder.style.display = state.currentGeojson ? "none" : "grid";
    initLeafletMap();
    window.setTimeout(() => {
      if (state.map) {
        state.map.invalidateSize();
      }
    }, 30);
    return;
  }

  elements.mapImage.style.display = state.imageUrl ? "block" : "none";
  elements.imagePlaceholder.style.display = state.imageUrl ? "none" : "grid";
}

async function populatePlaces() {
  if (!state.token) {
    return;
  }

  try {
    const response = await apiFetch("/api/industrial-zones/places");
    const data = await response.json();
    const currentValue = elements.placeSelect.value;
    elements.placeSelect.innerHTML = "";

    data.groups.forEach((group) => {
      const optgroup = document.createElement("optgroup");
      optgroup.label = group.label;

      group.places.forEach((place) => {
        const option = document.createElement("option");
        option.value = place;
        option.textContent = place;
        optgroup.appendChild(option);
      });

      elements.placeSelect.appendChild(optgroup);
    });

    if (currentValue && data.places.includes(currentValue)) {
      elements.placeSelect.value = currentValue;
    } else {
      elements.placeSelect.value = data.default_place;
    }
  } catch (error) {
    setActivity(`Could not load place suggestions: ${error.message}`);
  }
}

async function loadCatalog() {
  if (!state.token) {
    return;
  }

  try {
    const response = await apiFetch("/api/industrial-zones/catalog");
    state.catalog = await response.json();
    elements.summaryReady.textContent = `${state.catalog.ready_count} / ${state.catalog.total_count}`;
  } catch (error) {
    elements.summaryReady.textContent = "-";
    setActivity(`Could not load GIS coverage summary: ${error.message}`);
  }
}

function extractZoneNames(geojson) {
  const byName = new Map();
  (geojson.features || []).forEach((feature) => {
    const rawName = feature.properties?.name;
    const name = typeof rawName === "string" ? rawName.trim() : "";
    if (!name || byName.has(name)) {
      return;
    }
    byName.set(name, {
      name,
      riskLevel: feature.properties?.risk_level || "Low",
      riskScore: feature.properties?.risk_score ?? 0,
    });
  });

  return [...byName.values()].sort((left, right) => left.name.localeCompare(right.name));
}

function renderNamedZones() {
  const query = elements.zoneSearch.value.trim().toLowerCase();
  const zones = query
    ? state.zoneNames.filter((zone) => zone.name.toLowerCase().includes(query))
    : state.zoneNames;

  elements.zoneList.innerHTML = "";
  elements.zoneCount.textContent = query
    ? `${zones.length} / ${state.zoneNames.length}`
    : String(state.zoneNames.length);

  if (zones.length === 0) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = state.zoneNames.length === 0
      ? "No named industrial zones were found in this dataset."
      : "No industrial zone names matched your search.";
    elements.zoneList.appendChild(item);
    return;
  }

  zones.forEach((zone) => {
    const item = document.createElement("li");
    item.className = "zone-item";
    const nameText = document.createElement("span");
    nameText.textContent = zone.name;
    const badge = document.createElement("strong");
    badge.className = `risk-badge risk-${zone.riskLevel.toLowerCase()}`;
    badge.textContent = `${zone.riskLevel} ${zone.riskScore}%`;
    item.append(nameText, badge);
    item.addEventListener("click", () => {
      if (state.mapMode !== "interactive") {
        setMapMode("interactive");
      }
      const layer = state.zoneLayerByName[zone.name];
      if (layer) {
        focusFeatureLayer(layer);
      }
    });
    elements.zoneList.appendChild(item);
  });
}

async function loadPlot(place) {
  const response = await apiFetch(`/api/industrial-zones/plot?place=${encodeURIComponent(place)}`);
  const blob = await response.blob();

  if (state.imageUrl) {
    URL.revokeObjectURL(state.imageUrl);
  }

  state.imageUrl = URL.createObjectURL(blob);
  elements.mapImage.src = state.imageUrl;
  if (state.mapMode === "image") {
    elements.mapImage.style.display = "block";
    elements.imagePlaceholder.style.display = "none";
  }
}

async function loadDataset({ refresh }) {
  if (!state.token) {
    setActivity("Please log in first.");
    return;
  }

  const place = getPlace();
  elements.summaryPlace.textContent = place;
  setLoading(true);
  setActivity(
    refresh
      ? `Refreshing industrial zones for ${place} from OpenStreetMap...`
      : `Loading saved industrial zones for ${place}...`
  );
  elements.summaryStatus.textContent = refresh ? "Refreshing" : "Loading";

  try {
    elements.zoneSearch.value = "";

    if (refresh) {
      const refreshResponse = await apiFetch(`/api/industrial-zones/refresh?place=${encodeURIComponent(place)}`, {
        method: "POST",
        body: JSON.stringify({ place }),
      });
      const refreshData = await refreshResponse.json();
      if (typeof refreshData.catalog_ready_count === "number") {
        elements.summaryReady.textContent = `${refreshData.catalog_ready_count} / ${refreshData.catalog_total_count}`;
      }
      if (refreshData.plot_warning) {
        setActivity(
          `Industrial zones loaded for ${place}, but the plot had an issue: ${refreshData.plot_warning}`
        );
      }
    }

    const dataResponse = await apiFetch(`/api/industrial-zones?place=${encodeURIComponent(place)}`);
    const data = await dataResponse.json();

    elements.summaryCount.textContent = String(data.feature_count);
    elements.summaryStatus.textContent = "Ready";
    state.zoneNames = extractZoneNames(data.geojson);
    renderNamedZones();
    renderInteractiveMap(data.geojson, place);
    window.setTimeout(renderRiskOverlays, 100);
    await loadPlot(place);
    renderRiskOverlays();
    setActivity(
      `Loaded ${data.feature_count} industrial features and ${state.zoneNames.length} named zones for ${place}. Click any area to zoom in/out.`
    );
  } catch (error) {
    elements.summaryStatus.textContent = "Error";
    elements.summaryCount.textContent = "-";
    state.zoneNames = [];
    state.currentGeojson = null;
    elements.zoneCount.textContent = "0";
    elements.zoneList.innerHTML = '<li class="empty">No data loaded yet.</li>';
    elements.mapImage.style.display = "none";
    elements.imagePlaceholder.style.display = "grid";
    elements.imagePlaceholder.textContent = error.message;
    setActivity(error.message);
  } finally {
    setLoading(false);
  }
}

elements.logoutButton.addEventListener("click", logout);
elements.loadButton.addEventListener("click", () => loadDataset({ refresh: false }));
elements.refreshButton.addEventListener("click", () => loadDataset({ refresh: true }));
elements.zoneSearch.addEventListener("input", renderNamedZones);

// New Feature Listeners
elements.refreshSheltersBtn.addEventListener("click", loadShelterSummary);
elements.runPredictionBtn.addEventListener("click", runPrediction);

async function loadShelterSummary() {
  if (!state.token) return;
  try {
    elements.refreshSheltersBtn.disabled = true;
    elements.refreshSheltersBtn.textContent = "Refreshing...";
    const res = await apiFetch("/api/shelters/summary");
    const data = await res.json();
    
    elements.shelterTotal.textContent = data.total_shelters;
    elements.shelterAvailability.textContent = data.availability_percentage + "%";
    elements.shelterOccupancy.textContent = data.total_occupancy + " / " + data.total_capacity;
    elements.shelterResources.textContent = data.total_resources_tracked;
  } catch (err) {
    console.error("Failed to load shelter summary:", err);
  } finally {
    elements.refreshSheltersBtn.disabled = false;
    elements.refreshSheltersBtn.textContent = "Refresh Shelter Status";
  }
}

async function loadIncidentsForPrediction() {
  if (!state.token) return;
  try {
    const res = await apiFetch("/api/incidents");
    const incidents = await res.json();
    state.incidents = Array.isArray(incidents) ? incidents : [];
    renderRiskOverlays();
    
    elements.incidentSelect.innerHTML = "";
    if (state.incidents.length === 0) {
      elements.incidentSelect.innerHTML = '<option value="">No incidents found</option>';
      return;
    }
    
    state.incidents.slice(0, 10).forEach(inc => {
      const opt = document.createElement("option");
      opt.value = inc.id;
      opt.textContent = `[ID: ${inc.id}] ${inc.incident_type.replace('_', ' ').toUpperCase()} at ${inc.location_name || 'Unknown'}`;
      elements.incidentSelect.appendChild(opt);
    });
  } catch (err) {
    console.error("Failed to load incidents:", err);
  }
}

async function runPrediction() {
  const incidentId = elements.incidentSelect.value;
  if (!incidentId || !state.token) return;
  
  try {
    elements.runPredictionBtn.disabled = true;
    elements.runPredictionBtn.textContent = "Running ML Model...";
    elements.predictionResults.style.display = "none";

    const res = await apiFetch(`/api/predictions/predict/${incidentId}`, { method: "POST" });
    const data = await res.json();
    
    elements.predictionResults.style.display = "block";
    elements.predictionModel.textContent = `Model: ${data.prediction.model_type} | Occupancy Risk: ${data.prediction.predicted_occupancy_level}`;
    elements.predVictims.textContent = data.prediction.predicted_victim_count;
    elements.predConfidence.textContent = (data.prediction.confidence_score * 100).toFixed(1) + "%";
    const calc = data.prediction.calculation || {};
    elements.predRadius.textContent = calc.radius_km ? `${calc.radius_km} km` : "-";
    elements.predPopulation.textContent = calc.estimated_population_in_radius?.toLocaleString() || "-";
    elements.predictionCalculation.textContent = calc.radius_km
      ? `Formula: population in radius (${calc.estimated_population_in_radius?.toLocaleString()}) x incident impact rate (${calc.incident_impact_rate}) x severity factor (${calc.severity_factor}) = predicted victims. Risk: ${calc.risk_level} (${calc.risk_score}%). Density source: ${calc.population_density_source}.`
      : "";
    drawPredictionRadius(incidentId, calc);
    await loadShelterRecommendations(incidentId);
    
  } catch (err) {
    alert("Prediction failed: " + err.message);
  } finally {
    elements.runPredictionBtn.disabled = false;
    elements.runPredictionBtn.textContent = "Run Prediction Model";
  }
}

function drawPredictionRadius(incidentId, calc) {
  if (!state.map || !calc.radius_km) return;
  const incident = state.incidents.find((item) => String(item.id) === String(incidentId));
  if (!incident) return;

  const lat = Number(incident.latitude);
  const lng = Number(incident.longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

  if (state.activePredictionCircle) {
    state.map.removeLayer(state.activePredictionCircle);
  }

  const color = calc.risk_level === "High" ? "#dc2626" : calc.risk_level === "Medium" ? "#f59e0b" : "#16a34a";
  state.activePredictionCircle = window.L.circle([lat, lng], {
    radius: Number(calc.radius_km) * 1000,
    color,
    fillColor: color,
    fillOpacity: 0.12,
    weight: 3,
  }).addTo(state.map);

  state.activePredictionCircle.bindTooltip(`Predicted exposure radius: ${calc.radius_km} km`, {
    sticky: true,
  });
  if (state.mapMode !== "interactive") setMapMode("interactive");
  state.map.fitBounds(state.activePredictionCircle.getBounds(), { padding: [28, 28], maxZoom: 12 });
}

async function loadShelterRecommendations(incidentId) {
  elements.predictionRecommendations.innerHTML = "";
  try {
    const res = await apiFetch(`/api/shelters/recommendations/${incidentId}`);
    const data = await res.json();
    const top = (data.recommendations || []).slice(0, 3);
    if (!top.length) return;

    const title = document.createElement("strong");
    title.textContent = "Recommended shelters";
    elements.predictionRecommendations.appendChild(title);

    top.forEach((item) => {
      const row = document.createElement("div");
      row.className = "recommendation-item";
      const shelterRef = item.shelter_ref || (item.shelter_id ? `registered:${item.shelter_id}` : "");
      row.innerHTML = `
        <span>${escapeHtml(item.shelter_name)}</span>
        <small>${item.distance_km} km | score ${item.priority_score} | ${Number(item.available_space || 0).toLocaleString()} spaces | current occupancy ${Number(item.current_occupancy || 0).toLocaleString()} / ${Number(item.capacity || 0).toLocaleString()}</small>
      `;
      if (shelterRef) {
        const form = document.createElement("div");
        form.className = "occupancy-update";
        form.innerHTML = `
          <label>
            Evacuees Sent
            <input type="number" min="1" step="1" placeholder="e.g. 25">
          </label>
          <button type="button" class="ghost-button">Update Occupancy</button>
          <small class="occupancy-update-status"></small>
        `;
        const input = form.querySelector("input");
        const button = form.querySelector("button");
        const status = form.querySelector(".occupancy-update-status");
        button.addEventListener("click", () => updateShelterOccupancy(incidentId, shelterRef, input, status, button));
        row.appendChild(form);
      }
      elements.predictionRecommendations.appendChild(row);
    });
  } catch (error) {
    elements.predictionRecommendations.textContent = `Shelter recommendations unavailable: ${error.message}`;
  }

  await loadResourceAllocationPrediction(incidentId);
  await loadNearestResponders(incidentId);
}

async function updateShelterOccupancy(incidentId, shelterRef, input, status, button) {
  const evacueesSent = parseInt(input.value, 10);
  if (!Number.isFinite(evacueesSent) || evacueesSent < 1) {
    status.textContent = "Enter at least 1 evacuee.";
    return;
  }

  try {
    button.disabled = true;
    button.textContent = "Updating...";
    const response = await apiFetch(`/api/predictions/incidents/${incidentId}/shelter-occupancy`, {
      method: "POST",
      body: JSON.stringify({
        shelter_ref: shelterRef,
        evacuees_sent: evacueesSent,
      }),
    });
    const data = await response.json();
    status.textContent = `Updated: ${Number(data.current_occupancy || 0).toLocaleString()} / ${Number(data.capacity || 0).toLocaleString()} occupied.`;
    input.value = "";
    await loadShelterSummary();
  } catch (error) {
    status.textContent = `Update failed: ${error.message}`;
  } finally {
    button.disabled = false;
    button.textContent = "Update Occupancy";
  }
}

async function loadResourceAllocationPrediction(incidentId) {
  const incident = state.incidents.find((item) => String(item.id) === String(incidentId));
  if (!incident || incident.latitude === null || incident.longitude === null) return;

  const section = document.createElement("div");
  section.className = "recommendation-subsection";
  section.innerHTML = "<strong>Resource allocation prediction</strong>";
  elements.predictionRecommendations.appendChild(section);

  try {
    const response = await apiFetch("/api/predictions/shelter-suitability", {
      method: "POST",
      body: JSON.stringify({
        lat: Number(incident.latitude),
        lon: Number(incident.longitude),
        incident_type: incident.incident_type || "general",
        severity: incident.severity || "medium",
        max_distance_km: 50,
        top_n: 5,
      }),
    });
    const data = await response.json();
    const summary = document.createElement("small");
    summary.textContent = `ML models used: ${(data.ml_models_used || []).join(", ")}. ${Number(data.total_shelters_evaluated || 0).toLocaleString()} shelters evaluated.`;
    section.appendChild(summary);

    const recommendations = (data.recommendations || []).slice(0, 3);
    if (!recommendations.length) {
      const empty = document.createElement("small");
      empty.textContent = "No suitable shelters were found within the selected distance. Try a wider incident area or verify the shelter dataset.";
      section.appendChild(empty);
      return;
    }

    recommendations.forEach((item) => {
      const cluster = item.ml_predictions?.resource_cluster || {};
      const occupancy = item.ml_predictions?.occupancy || {};
      const row = document.createElement("div");
      row.className = "recommendation-item";
      row.innerHTML = `
        <span>${escapeHtml(item.shelter_name || "Unnamed shelter")}</span>
        <small>${Number(item.distance_km || 0).toFixed(2)} km | score ${item.suitability_score} | K-Means cluster ${cluster.cluster_id ?? "-"} of ${cluster.n_clusters ?? "-"} | ${escapeHtml(occupancy.occupancy_level || "-")}</small>
      `;
      section.appendChild(row);
    });
  } catch (error) {
    const note = document.createElement("small");
    note.textContent = `Resource allocation prediction unavailable: ${error.message}`;
    section.appendChild(note);
  }
}

async function loadNearestResponders(incidentId) {
  const incident = state.incidents.find((item) => String(item.id) === String(incidentId));
  if (!incident || incident.latitude === null || incident.longitude === null) return;

  const section = document.createElement("div");
  section.className = "recommendation-subsection";
  section.innerHTML = "<strong>Nearest emergency responders</strong>";
  elements.predictionRecommendations.appendChild(section);

  try {
    const params = new URLSearchParams({
      lat: String(incident.latitude),
      lon: String(incident.longitude),
      limit: "6",
      max_distance_km: "50",
    });
    const response = await apiFetch(`/api/responders/nearest?${params}`);
    const data = await response.json();
    const responders = data.responders || [];

    if (!responders.length) {
      const empty = document.createElement("small");
      empty.textContent = "No emergency responders found within 50 km of this incident.";
      section.appendChild(empty);
      return;
    }

    responders.forEach((item) => {
      const row = document.createElement("div");
      row.className = "recommendation-item";
      const type = (item.shelter_type || "responder").replace(/_/g, " ");
      row.innerHTML = `
        <span>${escapeHtml(item.name || "Unnamed responder")}</span>
        <small>${escapeHtml(type)} | ${Number(item.distance_km || 0).toFixed(2)} km | ${escapeHtml(item.district || "-")}, ${escapeHtml(item.state || "-")}</small>
        <a class="responder-link" href="${escapeHtml(item.navigation_link || "#")}" target="_blank" rel="noopener">Open location</a>
      `;
      section.appendChild(row);
    });
  } catch (error) {
    const note = document.createElement("small");
    note.textContent = `Nearest responders unavailable: ${error.message}`;
    section.appendChild(note);
  }
}

elements.modeInteractive.addEventListener("click", () => setMapMode("interactive"));
elements.modeImage.addEventListener("click", () => setMapMode("image"));
elements.toggleHeatmap.addEventListener("click", toggleHeatmap);
elements.zoomIn.addEventListener("click", () => {
  if (state.map) {
    state.map.zoomIn();
  }
});
elements.zoomOut.addEventListener("click", () => {
  if (state.map) {
    state.map.zoomOut();
  }
});
elements.resetView.addEventListener("click", resetInteractiveView);

elements.summaryReady.textContent = "-";
elements.zoneCount.textContent = "0";
elements.zoneList.innerHTML = '<li class="empty">No data loaded yet.</li>';
setMapMode(state.mapMode);

requireSession().then((authenticated) => {
  if (!authenticated) {
    return;
  }
  populatePlaces();
  loadCatalog();
  loadShelterSummary();
  loadIncidentsForPrediction();
});
