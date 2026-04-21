const state = {
  token: localStorage.getItem("industrialZonesToken") || "",
  imageUrl: null,
};

const elements = {
  authStatus: document.getElementById("auth-status"),
  loginForm: document.getElementById("login-form"),
  username: document.getElementById("username"),
  password: document.getElementById("password"),
  clearToken: document.getElementById("clear-token"),
  placeInput: document.getElementById("place-input"),
  placeOptions: document.getElementById("place-options"),
  loadButton: document.getElementById("load-data"),
  refreshButton: document.getElementById("refresh-data"),
  activityStatus: document.getElementById("activity-status"),
  summaryPlace: document.getElementById("summary-place"),
  summaryCount: document.getElementById("summary-count"),
  summaryStatus: document.getElementById("summary-status"),
  mapImage: document.getElementById("map-image"),
  imagePlaceholder: document.getElementById("image-placeholder"),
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
  return elements.placeInput.value.trim() || "Melaka, Malaysia";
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
      errorMessage = errorData.error || errorData.message || errorMessage;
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
    elements.placeOptions.innerHTML = "";

    data.places.forEach((place) => {
      const option = document.createElement("option");
      option.value = place;
      elements.placeOptions.appendChild(option);
    });

    if (!elements.placeInput.value.trim()) {
      elements.placeInput.value = data.default_place;
    }
  } catch (error) {
    setActivity(`Could not load place suggestions: ${error.message}`);
  }
}

function renderNamedZones(geojson) {
  const names = (geojson.features || [])
    .map((feature) => feature.properties?.name)
    .filter(Boolean)
    .slice(0, 10);

  elements.zoneList.innerHTML = "";

  if (names.length === 0) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = "No named industrial zones were found in this dataset.";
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
    if (refresh) {
      await apiFetch(`/api/industrial-zones/refresh?place=${encodeURIComponent(place)}`, {
        method: "POST",
        body: JSON.stringify({ place }),
      });
    }

    const dataResponse = await apiFetch(`/api/industrial-zones?place=${encodeURIComponent(place)}`);
    const data = await dataResponse.json();

    elements.summaryCount.textContent = String(data.feature_count);
    elements.summaryStatus.textContent = "Ready";
    renderNamedZones(data.geojson);
    await loadPlot(place);
    setActivity(`Loaded ${data.feature_count} industrial features for ${place}.`);
  } catch (error) {
    elements.summaryStatus.textContent = "Error";
    elements.summaryCount.textContent = "-";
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

setAuthStatus();
populatePlaces();
elements.zoneList.innerHTML = '<li class="empty">No data loaded yet.</li>';
