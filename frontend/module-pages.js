const TOKEN_KEY = "industrialZonesToken";
const USER_KEY = "industrialZonesUser";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  page: document.body.dataset.page,
  incidentMap: null,
  incidentZoneLayer: null,
  incidentMarker: null,
  incidentZones: [],
};

function $(id) {
  return document.getElementById(id);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString();
}

function formatDateTime(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function formatLabel(value) {
  const words = String(value || "")
    .replace(/_/g, " ")
    .replace(/\bcenter\b/gi, "centre")
    .trim()
    .split(/\s+/)
    .filter(Boolean);

  if (!words.length) return "-";
  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

function formatPercent(value) {
  if (value === null || value === undefined || value === "") return "-";
  const number = Number(value);
  if (Number.isNaN(number)) return "-";
  return `${Math.min(100, number).toLocaleString()}%`;
}

function formatIncidentTitle(type) {
  return `${formatLabel(type || "incident")} Incident`;
}

function formatDeliveryFailure(delivery) {
  const failed = (delivery.results || []).find((result) => result.status === "failed" || result.error);
  if (!failed) return "";
  const error = failed.error || failed.provider_response || "Unknown provider error";
  return ` First error: ${error}`;
}

function formatAlertDelivery(delivery) {
  if (!delivery) return "Alert delivery was not checked.";
  const channel = formatLabel(delivery.mode || "alert");
  if (delivery.sent_count > 0) {
    return `${channel} alert sent to ${delivery.sent_count} recipient(s).`;
  }
  if (delivery.failed_count > 0) {
    return `${channel} alert failed for ${delivery.failed_count} recipient(s).${formatDeliveryFailure(delivery)}`;
  }
  if (delivery.note) return delivery.note;
  if (delivery.recipient_count > 0) {
    return `${channel} alert prepared for ${delivery.recipient_count} recipient(s). Configure delivery credentials to send automatically.`;
  }
  return "No registered recipients are available for alert delivery.";
}

function setIncidentLocationStatus(message) {
  const element = $("incident-location-status");
  if (element) element.textContent = message;
}

function incidentRiskStyle(feature) {
  const level = String(feature?.properties?.risk_level || "Low").toLowerCase();
  if (level === "high") {
    return { color: "#b42318", fillColor: "#b42318", fillOpacity: 0.35, weight: 2 };
  }
  if (level === "medium") {
    return { color: "#b76e00", fillColor: "#f5b301", fillOpacity: 0.32, weight: 2 };
  }
  return { color: "#157347", fillColor: "#157347", fillOpacity: 0.28, weight: 2 };
}

function initIncidentMap() {
  if (state.incidentMap || !$("incident-map") || !window.L) return;

  state.incidentMap = window.L.map("incident-map", { zoomControl: true }).setView([4.2105, 101.9758], 6);
  window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(state.incidentMap);

  state.incidentMap.on("click", (event) => {
    setIncidentPoint(event.latlng.lat, event.latlng.lng, "Map pin");
  });
}

function setIncidentPoint(latitude, longitude, label = "Selected point") {
  const lat = Number(latitude);
  const lng = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

  $("incident-latitude").value = lat.toFixed(6);
  $("incident-longitude").value = lng.toFixed(6);
  if (!$("incident-location").value.trim() || label === "Map pin" || label === "Map centre") {
    $("incident-location").value = `${label}: ${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  }

  if (state.incidentMap && window.L) {
    const latLng = [lat, lng];
    if (state.incidentMarker) {
      state.incidentMarker.setLatLng(latLng);
    } else {
      state.incidentMarker = window.L.marker(latLng, { draggable: true }).addTo(state.incidentMap);
      state.incidentMarker.on("dragend", (event) => {
        const point = event.target.getLatLng();
        setIncidentPoint(point.lat, point.lng, "Map pin");
      });
    }
  }

  setIncidentLocationStatus(`${label} selected at ${lat.toFixed(5)}, ${lng.toFixed(5)}.`);
}

function zoneCentroid(feature) {
  const props = feature?.properties || {};
  const lat = Number(props.centroid_latitude);
  const lng = Number(props.centroid_longitude);
  if (Number.isFinite(lat) && Number.isFinite(lng)) return { lat, lng };
  return null;
}

function selectIncidentZone(index) {
  const zone = state.incidentZones[Number(index)];
  if (!zone) return;

  const props = zone.feature.properties || {};
  const name = zone.name || "Unnamed industrial zone";
  $("incident-location").value = name;
  $("incident-zone-risk").textContent = `${props.risk_level || "Low"} ${props.risk_score ?? 0}%`;

  const centroid = zoneCentroid(zone.feature);
  if (centroid) {
    setIncidentPoint(centroid.lat, centroid.lng, name);
    if (state.incidentMap) {
      state.incidentMap.setView([centroid.lat, centroid.lng], 14);
    }
  } else {
    setIncidentLocationStatus(`${name} selected. Click the map to set exact incident coordinates.`);
  }
}

function renderIncidentZoneOptions(features) {
  const select = $("incident-zone-select");
  if (!select) return;

  state.incidentZones = (features || [])
    .map((feature, index) => {
      const rawName = feature?.properties?.name;
      const name = typeof rawName === "string" && rawName.trim()
        ? rawName.trim()
        : `Unnamed industrial zone ${index + 1}`;
      return { feature, name };
    })
    .sort((left, right) => left.name.localeCompare(right.name));

  select.innerHTML = '<option value="">Select an industrial zone</option>';
  state.incidentZones.forEach((zone, index) => {
    const props = zone.feature.properties || {};
    const option = document.createElement("option");
    option.value = String(index);
    option.textContent = `${zone.name} (${props.risk_level || "Low"} risk)`;
    select.appendChild(option);
  });

  $("incident-zone-count").textContent = formatNumber(state.incidentZones.length);
}

async function populateIncidentPlaces() {
  const select = $("incident-place-select");
  if (!select) return;

  const response = await apiFetch("/api/industrial-zones/places");
  const data = await response.json();
  select.innerHTML = "";

  (data.groups || []).forEach((group) => {
    const optgroup = document.createElement("optgroup");
    optgroup.label = group.label;
    group.places.forEach((place) => {
      const option = document.createElement("option");
      option.value = place;
      option.textContent = place;
      optgroup.appendChild(option);
    });
    select.appendChild(optgroup);
  });

  select.value = data.default_place || "Melaka, Malaysia";
  $("incident-selected-place").textContent = select.value;
}

async function loadIncidentIndustrialZones() {
  const place = $("incident-place-select")?.value || "Melaka, Malaysia";
  $("incident-selected-place").textContent = place;
  $("incident-zone-risk").textContent = "-";
  $("incident-zone-count").textContent = "-";
  setIncidentLocationStatus(`Loading industrial zones for ${place}...`);

  if (window.L) {
    initIncidentMap();
  }

  const response = await apiFetch(`/api/industrial-zones?place=${encodeURIComponent(place)}`);
  const data = await response.json();
  const geojson = data.geojson || { type: "FeatureCollection", features: [] };
  renderIncidentZoneOptions(geojson.features || []);

  if (state.incidentMap && window.L) {
    if (state.incidentZoneLayer) {
      state.incidentMap.removeLayer(state.incidentZoneLayer);
    }

    state.incidentZoneLayer = window.L.geoJSON(geojson, {
      style: incidentRiskStyle,
      onEachFeature: (feature, layer) => {
        const props = feature.properties || {};
        const name = props.name || "Unnamed industrial zone";
        layer.bindTooltip(`${name} | ${props.risk_level || "Low"} risk (${props.risk_score ?? 0}%)`, {
          sticky: true,
          direction: "top",
        });
        layer.on("click", () => {
          const index = state.incidentZones.findIndex((zone) => zone.feature === feature);
          if (index >= 0) {
            $("incident-zone-select").value = String(index);
            selectIncidentZone(index);
          }
        });
      },
    }).addTo(state.incidentMap);

    const bounds = state.incidentZoneLayer.getBounds();
    if (bounds && bounds.isValid()) {
      state.incidentMap.fitBounds(bounds, { padding: [20, 20], maxZoom: 12 });
    }
    window.setTimeout(() => state.incidentMap.invalidateSize(), 80);
  }

  setIncidentLocationStatus(`${formatNumber(data.feature_count)} industrial zone features loaded. Select a zone or click the map to set the incident point.`);
}

async function bootIncidentLocationTools() {
  if (!$("incident-place-select")) return;

  if (!window.L) {
    setIncidentLocationStatus("Industrial zone selector is available. Map tools are offline because Leaflet did not load.");
  } else {
    initIncidentMap();
  }

  $("incident-load-zones")?.addEventListener("click", () => {
    loadIncidentIndustrialZones().catch((error) => {
      setIncidentLocationStatus(`Could not load industrial zones: ${error.message}`);
    });
  });
  $("incident-place-select")?.addEventListener("change", () => {
    loadIncidentIndustrialZones().catch((error) => {
      setIncidentLocationStatus(`Could not load industrial zones: ${error.message}`);
    });
  });
  $("incident-zone-select")?.addEventListener("change", (event) => selectIncidentZone(event.target.value));
  $("incident-use-map-centre")?.addEventListener("click", () => {
    if (!state.incidentMap) {
      setIncidentLocationStatus("Map is not available yet. Load the dataset or click a zone instead.");
      return;
    }
    const centre = state.incidentMap.getCenter();
    setIncidentPoint(centre.lat, centre.lng, "Map centre");
  });

  try {
    await populateIncidentPlaces();
    await loadIncidentIndustrialZones();
  } catch (error) {
    setIncidentLocationStatus(`Could not initialise industrial zone selector: ${error.message}`);
  }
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
      // Keep fallback message.
    }
    throw new Error(errorMessage);
  }

  return response;
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  window.location.href = "/login";
}

function setSession(user) {
  const name = $("session-name");
  const role = $("session-role");
  if (!name || !role) return;

  name.textContent = user?.full_name || user?.username || "No active session";
  role.textContent = (user?.role || "-").toUpperCase();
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

function statusClass(status) {
  const key = String(status || "").toLowerCase();
  if (["completed", "low", "acknowledged", "resolved"].includes(key)) return "status-low";
  if (["needs_data", "high", "critical", "active"].includes(key)) return "status-high";
  if (["planned"].includes(key)) return "status-neutral";
  return "status-medium";
}

function renderEmpty(element, message) {
  if (element) {
    element.innerHTML = `<div class="empty">${escapeHtml(message)}</div>`;
  }
}

async function submitIncident(event) {
  event.preventDefault();
  const status = $("incident-form-status");
  const submitButton = $("submit-incident");

  const payload = {
    incident_type: $("incident-type").value,
    severity: $("incident-severity").value,
    location_name: $("incident-location").value.trim(),
    victim_count: Number($("incident-victims").value || 0),
    description: $("incident-description").value.trim(),
  };

  if ($("incident-latitude").value) {
    payload.latitude = Number($("incident-latitude").value);
  }
  if ($("incident-longitude").value) {
    payload.longitude = Number($("incident-longitude").value);
  }

  try {
    submitButton.disabled = true;
    submitButton.textContent = "Submitting...";
    status.textContent = "";
    const response = await apiFetch("/api/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    $("incident-form").reset();
    $("incident-victims").value = "0";
    $("incident-severity").value = "medium";
    status.textContent = `Incident logged and alert workflow updated. ${formatAlertDelivery(data.alert_delivery)}`;
    await loadIncidents();
  } catch (error) {
    status.textContent = `Could not submit incident: ${error.message}`;
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Submit Incident";
  }
}

async function loadIncidents() {
  const list = $("incident-list");
  if (!list) return;

  try {
    const response = await apiFetch("/api/incidents");
    const incidents = await response.json();
    $("incident-count").textContent = formatNumber(incidents.length);

    if (!incidents.length) {
      renderEmpty(list, "No incidents have been logged yet.");
      return;
    }

    list.innerHTML = incidents.map((incident) => {
      const nearbyCount = Number(incident.nearby_shelter_count || 0);
      const nearbyOccupancy = Number(incident.nearby_shelter_occupancy || 0);
      const nearbyCapacity = Number(incident.nearby_shelter_capacity || 0);
      const occupancyRate = nearbyCapacity > 0 ? (nearbyOccupancy / nearbyCapacity) * 100 : 0;
      const occupancyClass = nearbyCapacity === 0
        ? "status-neutral"
        : occupancyRate >= 90
          ? "status-high"
          : occupancyRate >= 60
            ? "status-medium"
            : "status-low";
      const shelterLabel = nearbyCount === 1 ? "shelter" : "shelters";
      const nearbyShelters = Array.isArray(incident.nearby_shelters) ? incident.nearby_shelters : [];
      const visibleShelters = nearbyShelters.slice(0, 6);
      const shelterRows = visibleShelters.length
        ? visibleShelters.map((shelter) => {
            const capacity = Number(shelter.capacity || 0);
            const occupancy = Number(shelter.current_occupancy || 0);
            const rate = capacity > 0 ? (occupancy / capacity) * 100 : 0;
            const itemClass = capacity === 0
              ? "status-neutral"
              : rate >= 90
                ? "status-high"
                : rate >= 60
                  ? "status-medium"
                  : "status-low";
            const location = [shelter.district, shelter.state].filter(Boolean).join(", ");
            return `
              <div class="incident-shelter-row">
                <div>
                  <strong>${escapeHtml(shelter.name || "Unnamed shelter")}</strong>
                  <small>${escapeHtml(location || "Verified location")} &middot; ${formatNumber(shelter.distance_km)} km away</small>
                </div>
                <span class="status-pill ${itemClass}">${formatNumber(occupancy)} / ${formatNumber(capacity)}</span>
              </div>
            `;
          }).join("")
        : '<div class="incident-shelter-empty">No registered shelters found within this radius.</div>';
      const remainingShelters = Math.max(0, nearbyShelters.length - visibleShelters.length);

      return `
      <article class="record-item">
        <div>
          <strong>${escapeHtml(formatIncidentTitle(incident.incident_type))}</strong>
          <small>${escapeHtml(incident.location_name || "Unknown location")}. Reported ${escapeHtml(formatDateTime(incident.reported_at))}.</small>
          <small>${escapeHtml(incident.description || "No description")}</small>
          <small>Nearby shelter occupancy within ${formatNumber(incident.nearby_shelter_radius_km || 30)} km: ${formatNumber(nearbyOccupancy)} / ${formatNumber(nearbyCapacity)} across ${formatNumber(nearbyCount)} ${shelterLabel}.</small>
          <div class="incident-shelter-list" aria-label="Nearby shelter occupancy">
            ${shelterRows}
            ${remainingShelters ? `<small class="incident-shelter-more">+ ${formatNumber(remainingShelters)} more nearby shelters</small>` : ""}
          </div>
        </div>
        <div class="record-actions">
          <span class="status-pill ${statusClass(incident.severity)}">${escapeHtml(formatLabel(incident.severity || "medium"))}</span>
          <span class="status-pill status-neutral">${formatNumber(incident.victim_count)} victims</span>
          <span class="status-pill ${occupancyClass}">${formatNumber(nearbyOccupancy)} / ${formatNumber(nearbyCapacity)} occupied</span>
          <button type="button" class="ghost-button compact-button" data-delete-incident-id="${incident.id}">Delete</button>
        </div>
      </article>
    `;
    }).join("");

    list.querySelectorAll("[data-delete-incident-id]").forEach((button) => {
      button.addEventListener("click", () => deleteIncident(button.dataset.deleteIncidentId));
    });
  } catch (error) {
    renderEmpty(list, `Could not load incidents: ${error.message}`);
  }
}

async function deleteIncident(incidentId) {
  if (!confirm("Delete this incident? Matching auto-alert and prediction records will also be removed.")) {
    return;
  }

  try {
    await apiFetch(`/api/incidents/${incidentId}`, { method: "DELETE" });
    await loadIncidents();
    if (state.page === "alerts") {
      await loadAlerts();
    }
  } catch (error) {
    alert(`Could not delete incident: ${error.message}`);
  }
}

async function acknowledgeAlert(alertId) {
  try {
    await apiFetch(`/api/alerts/${alertId}/acknowledge`, { method: "PUT" });
    await loadAlerts();
  } catch (error) {
    alert(`Could not acknowledge alert: ${error.message}`);
  }
}

async function sendTelegramAlert(alertId) {
  try {
    const response = await apiFetch(`/api/alerts/${alertId}/telegram`, { method: "POST" });
    const data = await response.json();
    alert(formatAlertDelivery(data));
  } catch (error) {
    alert(`Could not send Telegram alert: ${error.message}`);
  }
}

async function loadAlerts() {
  const list = $("alert-list");
  if (!list) return;

  try {
    const response = await apiFetch("/api/alerts");
    const alerts = await response.json();
    $("alert-count").textContent = formatNumber(alerts.length);
    $("active-alert-count").textContent = formatNumber(alerts.filter((alert) => alert.status === "active").length);

    if (!alerts.length) {
      renderEmpty(list, "No alerts have been created yet. Submit an incident to generate an alert.");
      return;
    }

    list.innerHTML = alerts.map((alert) => `
      <article class="record-item">
        <div>
          <strong>${escapeHtml(alert.location_name || "Unknown location")}</strong>
          <small>${escapeHtml(alert.message || "No message")}. Victim density: ${escapeHtml(alert.victim_density ?? "-")}.</small>
          <small>Created ${escapeHtml(formatDateTime(alert.created_at))}.${alert.acknowledged_by ? ` Acknowledged by ${escapeHtml(alert.acknowledged_by)}.` : ""}</small>
        </div>
        <div class="record-actions alert-actions">
          <div class="status-stack">
            <span class="status-pill ${statusClass(alert.alert_type)}">${escapeHtml(formatLabel(alert.alert_type || "alert"))}</span>
            <span class="status-pill ${statusClass(alert.status)}">${escapeHtml(formatLabel(alert.status || "active"))}</span>
          </div>
          <div class="button-row compact-actions">
            <button type="button" class="ghost-button compact-button" data-telegram-id="${alert.id}">Telegram</button>
            ${alert.status === "active" ? `<button type="button" class="ghost-button compact-button" data-alert-id="${alert.id}">Acknowledge</button>` : ""}
          </div>
        </div>
      </article>
    `).join("");

    list.querySelectorAll("[data-alert-id]").forEach((button) => {
      button.addEventListener("click", () => acknowledgeAlert(button.dataset.alertId));
    });
    list.querySelectorAll("[data-telegram-id]").forEach((button) => {
      button.addEventListener("click", () => sendTelegramAlert(button.dataset.telegramId));
    });
  } catch (error) {
    renderEmpty(list, `Could not load alerts: ${error.message}`);
  }
}

function renderTelegramSubscribers(data) {
  const list = $("telegram-subscriber-list");
  const status = $("telegram-subscriber-status");
  const count = $("telegram-recipient-count");
  if (count) count.textContent = formatNumber(data.recipient_count || 0);

  if (status) {
    const tokenText = data.token_configured ? "Telegram bot token configured." : "Telegram bot token is not configured on Railway.";
    const syncText = data.last_synced_at ? ` Last synced ${formatDateTime(data.last_synced_at)}.` : "";
    const errorText = data.last_sync_error ? ` Sync issue: ${data.last_sync_error}` : "";
    status.textContent = `${tokenText} ${formatNumber(data.recipient_count || 0)} recipient(s) available.${syncText}${errorText}`;
  }

  if (!list) return;
  const recipients = data.recipients || [];
  if (!recipients.length) {
    renderEmpty(list, "No Telegram recipients yet. Ask responders to open the bot and press Start, then sync subscribers.");
    return;
  }

  list.innerHTML = recipients.map((recipient) => `
    <article class="record-item compact-record">
      <div>
        <strong>${escapeHtml(recipient.name || "Telegram recipient")}</strong>
        <small>${escapeHtml(recipient.chat_id || "-")}</small>
      </div>
    </article>
  `).join("");
}

async function loadTelegramSubscribers(sync = false) {
  const button = $("sync-telegram-subscribers");
  const status = $("telegram-subscriber-status");
  try {
    if (button) {
      button.disabled = true;
      button.textContent = sync ? "Syncing..." : "Checking...";
    }
    const response = await apiFetch("/api/alerts/telegram/subscribers", {
      method: sync ? "POST" : "GET",
    });
    const data = await response.json();
    renderTelegramSubscribers(data);
  } catch (error) {
    if (status) status.textContent = `Could not load Telegram recipients: ${error.message}`;
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = "Sync Subscribers";
    }
  }
}

function renderMethodology(data) {
  const models = data.models || {};
  const victim = data.victim_density || {};
  const risk = data.risk_level || {};
  const logistic = models.logistic_regression || {};
  const forest = models.random_forest || {};
  const kmeans = models.kmeans || {};
  const limitations = models.training_limitations || [];

  $("methodology-content").innerHTML = `
    <article class="method-card">
      <span class="summary-label">Victim Density Formula</span>
      <strong>${escapeHtml(victim.formula)}</strong>
      <p>${escapeHtml(victim.exposed_area)}. Confidence is higher when verified district population density is used.</p>
    </article>
    <article class="method-card">
      <span class="summary-label">Risk Level</span>
      <strong>Low &lt; 40, Medium 40-70, High &gt; 70</strong>
      <p>${escapeHtml(risk.map_formula)}. ${escapeHtml(risk.heatmap)}</p>
    </article>
    <article class="method-card">
      <span class="summary-label">Model Accuracy</span>
      <strong>${formatNumber(models.dataset_records)} training records</strong>
      <p>Random Forest R2 ${forest.r2 ?? "-"} and MAE ${forest.mae ?? "-"}; Logistic Regression accuracy ${logistic.accuracy ?? "-"} and F1 ${logistic.f1_macro ?? "-"}; K-Means silhouette ${kmeans.silhouette_score ?? "-"}.</p>
    </article>
    <article class="method-card">
      <span class="summary-label">Validation Plan</span>
      <strong>Prediction vs verified incident outcome</strong>
      <p>${escapeHtml(models.validation_note)} ${escapeHtml(risk.accuracy_check)}</p>
    </article>
    <article class="method-card method-card-wide">
      <span class="summary-label">Important Limitation</span>
      <strong>Training accuracy is not the same as real-world disaster accuracy yet</strong>
      <p>${limitations.map(escapeHtml).join(" ")}</p>
    </article>
  `;

  $("source-list").innerHTML = (data.data_sources || []).map((source) => `
    <article class="record-item source-record">
      <div>
        <strong>${escapeHtml(source.name)}</strong>
        <small>${escapeHtml(source.use)}</small>
        <small>Status: ${escapeHtml(source.status)}</small>
      </div>
      <a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">Open</a>
    </article>
  `).join("");
}

async function loadMethodology() {
  try {
    const response = await apiFetch("/api/project/methodology");
    renderMethodology(await response.json());
  } catch (error) {
    renderEmpty($("methodology-content"), `Could not load methodology: ${error.message}`);
  }
}

function renderPredictionEvaluation(data) {
  const summary = data.summary || {};
  $("report-prediction-count").textContent = formatNumber(summary.prediction_count);
  $("report-mae").textContent = summary.mae_records_with_actual_victims ?? summary.mae_all_records ?? "-";

  const list = $("prediction-evaluation-list");
  const rows = (data.rows || []).slice(0, 12);
  if (!rows.length) {
    renderEmpty(list, "No prediction records yet.");
    return;
  }

  list.innerHTML = rows.map((row) => `
    <article class="record-item">
      <div>
        <strong>${escapeHtml(formatIncidentTitle(row.incident_type))}</strong>
        <small>${escapeHtml(row.location_name || "Unknown location")}. Model: ${escapeHtml(row.model_type || "-")}. ${escapeHtml(formatDateTime(row.created_at))}.</small>
        <small>Predicted ${formatNumber(row.predicted_victim_count)} vs actual ${formatNumber(row.actual_victim_count)}. Absolute error: ${formatNumber(row.absolute_error)}.</small>
      </div>
      <span class="status-pill ${row.absolute_error <= 10 ? "status-low" : row.absolute_error <= 50 ? "status-medium" : "status-high"}">${formatPercent(row.percent_error)}</span>
    </article>
  `).join("");
}

function renderIncidentSummary(data) {
  const rows = (data.rows || []).slice(0, 12);
  $("report-incident-count").textContent = formatNumber(data.summary?.incident_count);

  const list = $("incident-summary-list");
  if (!rows.length) {
    renderEmpty(list, "No incident records yet.");
    return;
  }

  list.innerHTML = rows.map((row) => `
    <article class="record-item">
      <div>
        <strong>${escapeHtml(formatIncidentTitle(row.incident_type))}</strong>
        <small>${escapeHtml(row.location_name || "Unknown location")}. Reported ${escapeHtml(formatDateTime(row.reported_at))}.</small>
        <small>${formatNumber(row.prediction_count)} predictions. ${formatNumber(row.alert_count)} alerts.</small>
      </div>
      <span class="status-pill ${statusClass(row.severity)}">${escapeHtml(formatLabel(row.severity || "medium"))}</span>
    </article>
  `).join("");
}

function renderResourceUtilization(data) {
  const rows = (data.rows || []).slice(0, 18);
  $("report-resource-count").textContent = formatNumber(data.summary?.total_resources);

  const list = $("resource-utilization-list");
  if (!rows.length) {
    renderEmpty(list, "No shelter/resource records yet.");
    return;
  }

  list.innerHTML = rows.map((row) => `
    <article class="record-item">
      <div>
        <strong>${escapeHtml(row.shelter_name)}</strong>
        <small>${escapeHtml(row.state || "-")}. ${escapeHtml(formatLabel(row.shelter_type || ""))}. Source: ${escapeHtml(row.source || "-")}.</small>
        <small>${formatNumber(row.current_occupancy)} / ${formatNumber(row.capacity)} occupied. ${formatNumber(row.resource_total)} resources tracked.</small>
        <small>Medical kits: ${formatNumber(row.medical_kit)}. Vehicles: ${formatNumber(row.vehicle)}. Personnel: ${formatNumber(row.personnel)}. Food and water: ${formatNumber(row.food_water)}.</small>
      </div>
      <span class="status-pill ${row.occupancy_rate_percent >= 90 ? "status-high" : row.occupancy_rate_percent >= 60 ? "status-medium" : "status-low"}">${formatPercent(row.occupancy_rate_percent)}</span>
    </article>
  `).join("");
}

function renderShelterCoverage(data) {
  const list = $("shelter-coverage-list");
  const rows = data.coverage || [];
  if (!rows.length) {
    renderEmpty(list, "No emergency responder coverage records available.");
    return;
  }

  list.innerHTML = rows.map((row) => {
    const hasGap = row.police_station === 0 || row.fire_station === 0 || row.hospital === 0 || row.clinic === 0;
    return `
      <article class="record-item">
        <div>
          <strong>${escapeHtml(row.state)}</strong>
          <small>Hospitals: ${formatNumber(row.hospital)}. Clinics: ${formatNumber(row.clinic)}.</small>
          <small>Police stations: ${formatNumber(row.police_station)}. Fire stations: ${formatNumber(row.fire_station)}.</small>
          <small>${escapeHtml(data.method || "")}</small>
        </div>
        <span class="status-pill ${hasGap ? "status-high" : "status-low"}">${hasGap ? "Gap" : "Covered"}</span>
      </article>
    `;
  }).join("");
}

function renderDataQuality(data) {
  const list = $("data-quality-list");
  const checks = data.checks || [];
  if (!checks.length) {
    renderEmpty(list, "No data quality checks available.");
    return;
  }

  const summary = data.summary || {};
  list.innerHTML = `
    <article class="record-item">
      <div>
        <strong>Dataset cleaning summary</strong>
        <small>${formatNumber(summary.shelter_count)} shelters. ${formatNumber(summary.emergency_responder_count)} responders. ${formatNumber(summary.incident_count)} incidents. ${formatNumber(summary.alert_count)} alerts.</small>
        <small>${escapeHtml(data.cleaning_note || "")}</small>
      </div>
      <span class="status-pill status-neutral">Checklist</span>
    </article>
    ${checks.map((check) => `
      <article class="record-item">
        <div>
          <strong>${escapeHtml(check.label)}</strong>
          <small>${Number(check.value || 0) === 0 ? "Clean for demo." : "Needs clean-up before final submission."}</small>
        </div>
        <span class="status-pill ${Number(check.value || 0) === 0 ? "status-low" : "status-high"}">${formatNumber(check.value)}</span>
      </article>
    `).join("")}
  `;
}

async function loadReports() {
  const query = getReportFilterQuery();
  const status = $("report-filter-status");
  if (status) {
    status.textContent = query ? `Filters applied.` : "Showing all records.";
  }

  await Promise.all([
    loadReportPanel(`/api/reports/prediction-evaluation${query ? `?${query}` : ""}`, renderPredictionEvaluation, $("prediction-evaluation-list")),
    loadReportPanel(`/api/reports/incident-summary${query ? `?${query}` : ""}`, renderIncidentSummary, $("incident-summary-list")),
    loadReportPanel(`/api/reports/resource-utilization${query ? `?${query}` : ""}`, renderResourceUtilization, $("resource-utilization-list")),
    loadReportPanel("/api/responders/coverage", renderShelterCoverage, $("shelter-coverage-list")),
    loadReportPanel("/api/reports/data-quality", renderDataQuality, $("data-quality-list")),
  ]);
}

async function loadReportStateOptions() {
  const select = $("report-state");
  if (!select) return;

  const selectedState = select.value;
  select.disabled = true;
  select.innerHTML = '<option value="">Loading states...</option>';

  try {
    const response = await apiFetch("/api/shelters/states");
    const states = await response.json();
    select.innerHTML = '<option value="">All facility states</option>';

    states.forEach(({ state: stateName, count }) => {
      if (!stateName || stateName === "Not specified") return;
      const option = document.createElement("option");
      option.value = stateName;
      option.textContent = `${stateName} (${formatNumber(count)})`;
      select.appendChild(option);
    });

    if (selectedState && [...select.options].some((option) => option.value === selectedState)) {
      select.value = selectedState;
    }
  } catch (error) {
    select.innerHTML = '<option value="">All facility states</option>';
    console.warn("Could not load report states:", error);
  } finally {
    select.disabled = false;
  }
}

async function loadReportPanel(url, renderer, fallbackElement) {
  try {
    const response = await apiFetch(url);
    renderer(await response.json());
  } catch (error) {
    renderEmpty(fallbackElement, `Could not load this report: ${error.message}`);
  }
}

async function exportReport(reportName, format = "csv") {
  try {
    const query = getReportFilterQuery();
    const response = await apiFetch(`/api/reports/export/${reportName}.${format}${query ? `?${query}` : ""}`);
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const downloadName = reportName === "resource-utilization" ? "resource-utilisation" : reportName;
    link.href = url;
    link.download = `${downloadName}.${format}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    alert(`Could not export report: ${error.message}`);
  }
}

function getReportFilterQuery() {
  const params = new URLSearchParams();
  [
    ["start_date", $("report-start-date")?.value],
    ["end_date", $("report-end-date")?.value],
    ["severity", $("report-severity")?.value],
    ["incident_type", $("report-incident-type")?.value],
    ["state", $("report-state")?.value.trim()],
    ["search", $("report-search")?.value.trim()],
  ].forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  return params.toString();
}

function clearReportFilters() {
  ["report-start-date", "report-end-date", "report-severity", "report-incident-type", "report-state", "report-search"].forEach((id) => {
    const element = $(id);
    if (element) element.value = "";
  });
  loadReports();
}

function bootPage() {
  $("logout-button")?.addEventListener("click", logout);

  if (state.page === "incidents") {
    $("incident-form")?.addEventListener("submit", submitIncident);
    bootIncidentLocationTools();
    loadIncidents();
  }
  if (state.page === "alerts") {
    $("sync-telegram-subscribers")?.addEventListener("click", () => loadTelegramSubscribers(true));
    loadTelegramSubscribers(false);
    loadAlerts();
  }
  if (state.page === "methodology") {
    loadMethodology();
  }
  if (state.page === "reports") {
    $("report-filter-form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      loadReports();
    });
    $("clear-report-filters")?.addEventListener("click", clearReportFilters);
    document.querySelectorAll("[data-export]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.export, "csv"));
    });
    document.querySelectorAll("[data-export-pdf]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.exportPdf, "pdf"));
    });
    loadReportStateOptions().then(loadReports);
  }
}

requireSession().then((authenticated) => {
  if (authenticated) {
    bootPage();
  }
});
