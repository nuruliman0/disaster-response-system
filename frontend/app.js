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
};

const mapStyles = {
  default: {
    color: "#92400e",
    weight: 1,
    fillColor: "#d97706",
    fillOpacity: 0.55,
  },
  selected: {
    color: "#7c2d12",
    weight: 3,
    fillColor: "#f97316",
    fillOpacity: 0.82,
  },
};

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
    style: mapStyles.default,
    onEachFeature: (feature, layer) => {
      const name = (feature?.properties?.name || "").trim();
      if (name && !state.zoneLayerByName[name]) {
        state.zoneLayerByName[name] = layer;
      }

      layer.bindTooltip(name || "Unnamed industrial zone", {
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
  return [...new Set((geojson.features || [])
    .map((feature) => feature.properties?.name)
    .filter(Boolean)
    .map((name) => name.trim())
    .filter(Boolean))]
    .sort((left, right) => left.localeCompare(right));
}

function renderNamedZones() {
  const query = elements.zoneSearch.value.trim().toLowerCase();
  const names = query
    ? state.zoneNames.filter((name) => name.toLowerCase().includes(query))
    : state.zoneNames;

  elements.zoneList.innerHTML = "";
  elements.zoneCount.textContent = query
    ? `${names.length} / ${state.zoneNames.length}`
    : String(state.zoneNames.length);

  if (names.length === 0) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = state.zoneNames.length === 0
      ? "No named industrial zones were found in this dataset."
      : "No industrial zone names matched your search.";
    elements.zoneList.appendChild(item);
    return;
  }

  names.forEach((name) => {
    const item = document.createElement("li");
    item.textContent = name;
    item.addEventListener("click", () => {
      if (state.mapMode !== "interactive") {
        setMapMode("interactive");
      }
      const layer = state.zoneLayerByName[name];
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
    await loadPlot(place);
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
    
    elements.incidentSelect.innerHTML = "";
    if (incidents.length === 0) {
      elements.incidentSelect.innerHTML = '<option value="">No incidents found</option>';
      return;
    }
    
    incidents.slice(0, 10).forEach(inc => {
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
    
    // Slight delay to simulate ML processing time for demo
    await new Promise(r => setTimeout(r, 800));
    
    const res = await apiFetch(`/api/predictions/predict/${incidentId}`, { method: "POST" });
    const data = await res.json();
    
    elements.predictionResults.style.display = "block";
    elements.predictionModel.textContent = `Model: ${data.prediction.model_type} | Occupancy Risk: ${data.prediction.predicted_occupancy_level}`;
    elements.predVictims.textContent = data.prediction.predicted_victim_count;
    elements.predConfidence.textContent = (data.prediction.confidence_score * 100).toFixed(1) + "%";
    
  } catch (err) {
    alert("Prediction failed: " + err.message);
  } finally {
    elements.runPredictionBtn.disabled = false;
    elements.runPredictionBtn.textContent = "Run Prediction Model";
  }
}

elements.modeInteractive.addEventListener("click", () => setMapMode("interactive"));
elements.modeImage.addEventListener("click", () => setMapMode("image"));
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
