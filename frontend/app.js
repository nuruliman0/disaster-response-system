const state = {
  token: localStorage.getItem("industrialZonesToken") || "",
  imageUrl: null,
  zoneNames: [],
  catalog: null,
};

const elements = {
  authStatus: document.getElementById("auth-status"),
  loginForm: document.getElementById("login-form"),
  username: document.getElementById("username"),
  password: document.getElementById("password"),
  clearToken: document.getElementById("clear-token"),
  placeSelect: document.getElementById("place-select"),
  loadButton: document.getElementById("load-data"),
  refreshButton: document.getElementById("refresh-data"),
  activityStatus: document.getElementById("activity-status"),
  summaryPlace: document.getElementById("summary-place"),
  summaryCount: document.getElementById("summary-count"),
  summaryStatus: document.getElementById("summary-status"),
  summaryReady: document.getElementById("summary-ready"),
  mapImage: document.getElementById("map-image"),
  imagePlaceholder: document.getElementById("image-placeholder"),
  zoneSearch: document.getElementById("zone-search"),
  zoneCount: document.getElementById("zone-count"),
  zoneList: document.getElementById("zone-list"),
};

function setAuthStatus() {
  elements.authStatus.textContent = state.token
    ? "Token saved. You can load or refresh map data now."
    : "Not logged in";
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
      // Keep the fallback message when the response is not JSON.
    }
    throw new Error(errorMessage);
  }

  return response;
}

async function login(event) {
  event.preventDefault();
  setActivity("Signing in...");

  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: elements.username.value.trim(),
        password: elements.password.value,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Login failed");
    }

    state.token = data.token;
    localStorage.setItem("industrialZonesToken", state.token);
    setAuthStatus();
    setActivity(`Logged in as ${data.user.username}.`);
    await populatePlaces();
    await loadCatalog();
  } catch (error) {
    setActivity(error.message);
  }
}

function clearToken() {
  state.token = "";
  localStorage.removeItem("industrialZonesToken");
  setAuthStatus();
  setActivity("Saved token removed.");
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
  elements.mapImage.style.display = "block";
  elements.imagePlaceholder.style.display = "none";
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
    await loadPlot(place);
    setActivity(
      `Loaded ${data.feature_count} industrial features and ${state.zoneNames.length} named zones for ${place}.`
    );
  } catch (error) {
    elements.summaryStatus.textContent = "Error";
    elements.summaryCount.textContent = "-";
    state.zoneNames = [];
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

elements.loginForm.addEventListener("submit", login);
elements.clearToken.addEventListener("click", clearToken);
elements.loadButton.addEventListener("click", () => loadDataset({ refresh: false }));
elements.refreshButton.addEventListener("click", () => loadDataset({ refresh: true }));
elements.zoneSearch.addEventListener("input", renderNamedZones);

setAuthStatus();
elements.summaryReady.textContent = "-";
elements.zoneCount.textContent = "0";
elements.zoneList.innerHTML = '<li class="empty">No data loaded yet.</li>';

if (state.token) {
  populatePlaces();
  loadCatalog();
}
