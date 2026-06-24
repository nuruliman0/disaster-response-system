const TOKEN_KEY = "industrialZonesToken";
const USER_KEY  = "industrialZonesUser";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user:  JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  shelters: [],
  schoolsByDistrict: {},
  stateToDistricts: {},
  pickedLat: null,
  pickedLng: null,
  map:    null,
  marker: null,
  geoLayer: null,
  // Pagination / filter state
  currentPage: 1,
  totalPages: 1,
  totalShelters: 0,
  perPage: 50,
  filterCategory: "",
  filterState:    "",
  filterDistrict: "",
  filterSearch:   "",
  categories:     [],
};

function buildHeaders() {
  return { "Content-Type": "application/json", "Authorization": `Bearer ${state.token}` };
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function formatLabel(value) {
  const label = String(value || "")
    .replace(/_/g, " ")
    .replace(/\bcenter\b/gi, "centre")
    .trim();
  if (!label) return "-";
  return label.split(/\s+/).map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

function shelterCategoryToType(category) {
  return {
    "public-hall": "public_hall",
    "school": "school",
    "university": "university",
    "stadium": "stadium",
  }[category] || "public_hall";
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, { ...options, headers: { ...buildHeaders(), ...(options.headers || {}) } });
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try { const d = await res.json(); msg = d.error || d.message || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res;
}

// --- Session ---
function initSession() {
  if (!state.token) { window.location.href = "/login"; return; }
  document.getElementById("session-name").textContent = state.user?.full_name || state.user?.username || "Unknown";
  document.getElementById("session-role").textContent = (state.user?.role || "user").toUpperCase();
  document.getElementById("logout-button").addEventListener("click", logout);
  document.getElementById("nav-logout")?.addEventListener("click", (e) => { e.preventDefault(); logout(); });
}
function logout() {
  localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY);
  window.location.href = "/login";
}

function setStatus(msg) { document.getElementById("shelter-status-text").textContent = msg; }

// --- Leaflet Map ---
function initPickerMap() {
  if (!window.L) {
    setStatus("Shelter table is available. Map tools are offline because Leaflet did not load.");
    return;
  }

  const map = window.L.map("shelter-pick-map", { zoomControl: true }).setView([4.2105, 101.9758], 6);
  window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: "© OpenStreetMap contributors"
  }).addTo(map);
  state.map = map;

  loadIndustrialZoneOverlay("Melaka, Malaysia");

  map.on("click", (e) => {
    const { lat, lng } = e.latlng;
    state.pickedLat = lat.toFixed(6);
    state.pickedLng = lng.toFixed(6);
    document.getElementById("sh-lat").value = state.pickedLat;
    document.getElementById("sh-lng").value = state.pickedLng;
    document.getElementById("coords-display").textContent =
      `Lat: ${state.pickedLat}, Lng: ${state.pickedLng}`;

    if (state.marker) { state.marker.setLatLng(e.latlng); }
    else {
      state.marker = window.L.marker(e.latlng, { draggable: true }).addTo(map);
      state.marker.on("dragend", (ev) => {
        const pos = ev.target.getLatLng();
        state.pickedLat = pos.lat.toFixed(6);
        state.pickedLng = pos.lng.toFixed(6);
        document.getElementById("sh-lat").value = state.pickedLat;
        document.getElementById("sh-lng").value = state.pickedLng;
        document.getElementById("coords-display").textContent =
          `Lat: ${state.pickedLat}, Lng: ${state.pickedLng}`;
      });
    }
  });
}

async function loadIndustrialZoneOverlay(location) {
  try {
    const res = await apiFetch("/api/industrial-zones/geojson");
    const geojson = await res.json();
    if (state.geoLayer) state.map.removeLayer(state.geoLayer);
    state.geoLayer = window.L.geoJSON(geojson, {
      style: { color: "#ea580c", weight: 1.5, fillOpacity: 0.15 }
    }).addTo(state.map);
  } catch (e) { /* no industrial zones – ignore */ }
}

// --- Stats Summary ---
async function loadSummary() {
  try {
    const res  = await apiFetch("/api/shelters/summary");
    const data = await res.json();
    document.getElementById("stat-total").textContent  = data.total_shelters?.toLocaleString() ?? "-";
    document.getElementById("stat-cap").textContent    = data.total_capacity?.toLocaleString() ?? "-";
    document.getElementById("stat-avail").textContent  = data.availability_percentage != null
      ? `${data.availability_percentage}%` : "-";
  } catch (e) { /* ignore */ }

  // States count
  try {
    const r2   = await apiFetch("/api/shelters/states");
    const list = await r2.json();
    document.getElementById("stat-states").textContent = list.length;
  } catch (e) {}
}

// --- Filter dropdowns population ---
async function loadFilterOptions() {
  // Categories (no auth required)
  try {
    const r = await fetch("/api/shelters/categories");
    const list = await r.json();
    state.categories = list;
    const sel = document.getElementById("filter-category");
    list.forEach(({ id, name, icon }) => {
      const opt = document.createElement("option");
      opt.value = id;
      opt.textContent = [icon, name].filter(Boolean).join(" ");
      sel.appendChild(opt);
    });
  } catch (e) {}

  await loadStateOptions({ includeAddShelter: true });
}

function buildCountParams({ includeState = false } = {}) {
  const params = new URLSearchParams();
  const category = document.getElementById("filter-category").value;
  const search = document.getElementById("filter-search").value.trim();
  const selectedState = document.getElementById("filter-state").value;

  if (category) params.set("category", category);
  if (search) params.set("search", search);
  if (includeState && selectedState) params.set("state", selectedState);
  return params;
}

async function loadStateOptions({ includeAddShelter = false, preserveSelection = false } = {}) {
  const sel = document.getElementById("filter-state");
  const previousState = preserveSelection ? sel.value : "";
  sel.innerHTML = '<option value="">All States</option>';

  try {
    const params = buildCountParams();
    const r    = await apiFetch(`/api/shelters/states?${params}`);
    const list = await r.json();
    list.forEach(({ state: s, count }) => {
      const opt = document.createElement("option");
      opt.value       = s;
      opt.textContent = `${s} (${count.toLocaleString()})`;
      sel.appendChild(opt);

      if (includeAddShelter) {
        const shSel = document.getElementById("sh-state");
        const opt2  = document.createElement("option");
        opt2.value       = s;
        opt2.textContent = s;
        shSel.appendChild(opt2);
      }
    });

    if (previousState && [...sel.options].some((option) => option.value === previousState)) {
      sel.value = previousState;
    }
  } catch (e) {}
}

async function loadDistrictOptions({ preserveSelection = false } = {}) {
  const selectedState = document.getElementById("filter-state").value;
  const distSel = document.getElementById("filter-district");
  const previousDistrict = preserveSelection ? distSel.value : "";
  distSel.innerHTML = '<option value="">All Districts</option>';
  distSel.disabled  = !selectedState;

  if (!selectedState) return;
  try {
    const params = buildCountParams({ includeState: true });
    const r    = await apiFetch(`/api/shelters/districts?${params}`);
    const list = await r.json();
    list.forEach(({ district, count }) => {
      const opt = document.createElement("option");
      opt.value       = district;
      opt.textContent = `${district} (${count.toLocaleString()})`;
      distSel.appendChild(opt);
    });

    if (previousDistrict && [...distSel.options].some((option) => option.value === previousDistrict)) {
      distSel.value = previousDistrict;
    }
  } catch (e) {}
}

// When state filter changes → reload districts
document.addEventListener("DOMContentLoaded", () => {
  // Category filter change
  document.getElementById("filter-category").addEventListener("change", async (e) => {
    state.filterCategory = e.target.value;
    state.filterState = "";
    state.filterDistrict = "";
    state.currentPage = 1;
    document.getElementById("filter-state").value = "";
    document.getElementById("filter-district").innerHTML = '<option value="">All Districts</option>';
    document.getElementById("filter-district").disabled = true;
    await loadStateOptions();
    await loadShelters(1);
  });

  document.getElementById("filter-state").addEventListener("change", async (e) => {
    state.filterState = e.target.value;
    state.filterDistrict = "";
    await loadDistrictOptions();
  });

  // Add shelter state → load districts
  document.getElementById("sh-state").addEventListener("change", async (e) => {
    const selectedState = e.target.value;
    const distSel = document.getElementById("sh-district");
    distSel.innerHTML = '<option value="">Select district...</option>';

    if (!selectedState) return;
    try {
      const r    = await apiFetch(`/api/shelters/districts?state=${encodeURIComponent(selectedState)}`);
      const list = await r.json();
      list.forEach(({ district }) => {
        const opt = document.createElement("option");
        opt.value       = district;
        opt.textContent = district;
        distSel.appendChild(opt);
      });
    } catch (e) {}
    updateSchoolInfo();
  });

  document.getElementById("sh-district").addEventListener("change", updateSchoolInfo);
});

function updateSchoolInfo() {
  const s = document.getElementById("sh-state").value;
  const d = document.getElementById("sh-district").value;
  const key = `${s.toLowerCase()}|${d.toLowerCase()}`;
  const info = state.schoolsByDistrict[key];
  const box  = document.getElementById("school-info");
  if (info) {
    document.getElementById("info-primary").textContent   = info.primary_schools ?? "-";
    document.getElementById("info-secondary").textContent = info.secondary_schools ?? "-";
    box.style.display = "flex";
  } else {
    box.style.display = "none";
  }
}

// --- Load shelters table ---
async function loadShelters(page = 1) {
  const params = new URLSearchParams({
    page,
    per_page: state.perPage,
    ...(state.filterCategory ? { category: state.filterCategory } : {}),
    ...(state.filterState    ? { state:    state.filterState }    : {}),
    ...(state.filterDistrict ? { district: state.filterDistrict } : {}),
    ...(state.filterSearch   ? { search:   state.filterSearch }   : {}),
  });

  setStatus("Loading shelters...");
  try {
    const res  = await apiFetch(`/api/shelters?${params}`);
    const data = await res.json();

    state.shelters    = data.shelters;
    state.currentPage = data.page;
    state.totalPages  = data.pages;
    state.totalShelters = data.total;

    renderTable(data.shelters);
    renderPagination(data.page, data.pages, data.total);

    const info = document.getElementById("filter-result-info");
    info.textContent = `Showing ${data.shelters.length} of ${data.total.toLocaleString()} shelters` +
      (state.filterState ? ` in ${state.filterState}` : "") +
      (state.filterDistrict ? `, ${state.filterDistrict}` : "");

    setStatus(`${data.total.toLocaleString()} shelters loaded.`);

  } catch (e) {
    setStatus(`Error: ${e.message}`);
  }
}

function renderTable(shelters) {
  const tbody = document.getElementById("shelters-tbody");
  if (!shelters.length) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; color:var(--muted);">No shelters match your filters.</td></tr>`;
    return;
  }
  tbody.innerHTML = shelters.map((s) => {
    const pct     = s.capacity > 0 ? Math.min(100, Math.round((s.current_occupancy / s.capacity) * 100)) : 0;
    const rowCls  = pct >= 90 ? "near-capacity" : "";
    const srcBadge = s.record_scope === "candidate" ? `<span class="badge badge-primary">OSM Candidate</span>`
                   : s.source === "HOTOSM_HDX" ? `<span class="badge badge-primary">HOTOSM</span>`
                   : s.source === "OSM_OVERPASS" ? `<span class="badge badge-secondary">OSM</span>`
                   : `<span class="badge">Manual</span>`;
    const action = s.record_scope === "registered" && s.id
      ? `<button class="action-btn delete-btn" onclick="deleteShelter(${s.id})">Delete</button>`
      : `<span style="color:var(--muted); font-size:0.8rem;">Candidate</span>`;
    const occupancy = s.record_scope === "registered" ? `
        <div style="display:flex; align-items:center; gap:8px;">
          <div style="background:#e5e7eb; border-radius:99px; height:6px; flex:1; min-width:60px;">
            <div style="background:${pct>=90?"#ef4444":pct>=60?"#f59e0b":"#22c55e"};
              width:${pct}%; height:100%; border-radius:99px; transition:width .3s;"></div>
          </div>
          <span style="font-size:0.78rem; color:var(--muted);">${pct}%</span>
        </div>` : `<span style="color:var(--muted); font-size:0.8rem;">To verify</span>`;
    return `<tr class="${rowCls}">
      <td><strong>${escapeHtml(s.name)}</strong></td>
      <td><span style="font-size:0.85rem; background:rgba(0,109,119,0.1); padding:2px 8px; border-radius:4px;">${escapeHtml(s.category || "-")}</span></td>
      <td>${s.state ? escapeHtml(s.state) : "<span style='color:var(--muted)'>-</span>"}</td>
      <td>${s.district ? escapeHtml(s.district) : "<span style='color:var(--muted)'>-</span>"}</td>
      <td>${escapeHtml(formatLabel(s.shelter_type || ""))}</td>
      <td>
        <strong>${(s.capacity || 0).toLocaleString()}</strong>
        <div style="font-size:0.74rem; color:var(--muted);">${escapeHtml(s.capacity_basis || "Not specified")}</div>
      </td>
      <td>${occupancy}</td>
      <td>${srcBadge}</td>
      <td>${action}</td>
    </tr>`;
  }).join("");
}

function renderPagination(page, pages, total) {
  document.getElementById("page-info").textContent = `Page ${page} of ${pages} (${total.toLocaleString()} total)`;
  document.getElementById("page-prev").disabled = page <= 1;
  document.getElementById("page-next").disabled = page >= pages;
}

// --- Filter wiring ---
function initFilters() {
  document.getElementById("btn-apply-filter").addEventListener("click", applyFilters);
  document.getElementById("btn-clear-filter").addEventListener("click", clearFilters);
  document.getElementById("filter-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") applyFilters();
  });
  document.getElementById("page-prev").addEventListener("click", () => {
    if (state.currentPage > 1) loadShelters(state.currentPage - 1);
  });
  document.getElementById("page-next").addEventListener("click", () => {
    if (state.currentPage < state.totalPages) loadShelters(state.currentPage + 1);
  });
}

async function applyFilters() {
  state.filterCategory = document.getElementById("filter-category").value;
  state.filterState    = document.getElementById("filter-state").value;
  state.filterDistrict = document.getElementById("filter-district").value;
  state.filterSearch   = document.getElementById("filter-search").value.trim();
  await loadStateOptions({ preserveSelection: true });
  await loadDistrictOptions({ preserveSelection: true });
  await loadShelters(1);
}

async function clearFilters() {
  document.getElementById("filter-category").value = "";
  document.getElementById("filter-state").value    = "";
  document.getElementById("filter-district").value = "";
  document.getElementById("filter-search").value   = "";
  document.getElementById("filter-district").disabled = true;
  state.filterCategory = state.filterState = state.filterDistrict = state.filterSearch = "";
  await loadStateOptions();
  await loadShelters(1);
}

// --- Add Shelter ---
async function initAddForm() {
  document.getElementById("add-shelter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.pickedLat || !state.pickedLng) { alert("Please drop a pin on the map first."); return; }

    const btn  = document.getElementById("submit-shelter-btn");
    btn.disabled = true; btn.textContent = "Saving...";

    try {
      const selectedCategory = document.getElementById("sh-category").value;
      await apiFetch("/api/shelters", {
        method: "POST",
        body: JSON.stringify({
          name:      document.getElementById("sh-name").value,
          address:   document.getElementById("sh-address").value,
          latitude:  parseFloat(state.pickedLat),
          longitude: parseFloat(state.pickedLng),
          capacity:  parseInt(document.getElementById("sh-cap").value, 10),
          contact_phone: document.getElementById("sh-phone").value,
          state:    document.getElementById("sh-state").value,
          district: document.getElementById("sh-district").value,
          category: selectedCategory,
          shelter_type: shelterCategoryToType(selectedCategory),
          facilities:   [],
        }),
      });
      e.target.reset();
      state.pickedLat = null; state.pickedLng = null;
      if (state.marker) { state.map.removeLayer(state.marker); state.marker = null; }
      document.getElementById("coords-display").textContent = "No pin dropped yet. Click the map above.";
      setStatus("Shelter registered successfully.");
      loadShelters(1);
      loadSummary();
      await refreshResourceShelterFilters({ preserveState: true, preserveDistrict: true });
    } catch (err) {
      setStatus(`Error: ${err.message}`);
    } finally {
      btn.disabled = false; btn.textContent = "Register Shelter";
    }
  });
}

// --- Delete ---
async function deleteShelter(id) {
  if (!confirm("Delete this shelter?")) return;
  try {
    await apiFetch(`/api/shelters/${id}`, { method: "DELETE" });
    setStatus("Shelter deleted.");
    loadShelters(state.currentPage);
    loadSummary();
    await refreshResourceShelterFilters({ preserveState: true, preserveDistrict: true });
  } catch (e) {
    setStatus(`Error: ${e.message}`);
  }
}

// --- Resource Deploy ---
function buildResourceShelterParams({ includeDistrict = true } = {}) {
  const params = new URLSearchParams();
  const stateValue = document.getElementById("rs-state")?.value || "";
  const districtValue = document.getElementById("rs-district")?.value || "";
  const searchValue = document.getElementById("rs-search")?.value.trim() || "";
  if (stateValue) params.set("state", stateValue);
  if (includeDistrict && districtValue) params.set("district", districtValue);
  if (searchValue) params.set("search", searchValue);
  return params;
}

async function loadResourceStateOptions(preserveSelection = false) {
  const select = document.getElementById("rs-state");
  const previous = preserveSelection ? select.value : "";
  select.innerHTML = '<option value="">All States</option>';

  const search = document.getElementById("rs-search")?.value.trim() || "";
  const params = new URLSearchParams();
  if (search) params.set("search", search);

  try {
    const response = await apiFetch(`/api/resources/shelters/states?${params}`);
    const states = await response.json();
    states.forEach(({ state: stateName, count }) => {
      const option = document.createElement("option");
      option.value = stateName;
      option.textContent = `${stateName} (${count.toLocaleString()})`;
      select.appendChild(option);
    });
    if (previous && [...select.options].some((option) => option.value === previous)) {
      select.value = previous;
    }
  } catch (error) {
    document.getElementById("resource-status").textContent = `Could not load resource states: ${error.message}`;
  }
}

async function loadResourceDistrictOptions(preserveSelection = false) {
  const select = document.getElementById("rs-district");
  const previous = preserveSelection ? select.value : "";
  const stateValue = document.getElementById("rs-state").value;
  select.innerHTML = '<option value="">All Districts</option>';
  select.disabled = !stateValue;
  if (!stateValue) return;

  try {
    const params = buildResourceShelterParams({ includeDistrict: false });
    const response = await apiFetch(`/api/resources/shelters/districts?${params}`);
    const districts = await response.json();
    districts.forEach(({ district, count }) => {
      const option = document.createElement("option");
      option.value = district;
      option.textContent = `${district} (${count.toLocaleString()})`;
      select.appendChild(option);
    });
    if (previous && [...select.options].some((option) => option.value === previous)) {
      select.value = previous;
    }
  } catch (error) {
    document.getElementById("resource-status").textContent = `Could not load resource districts: ${error.message}`;
  }
}

async function loadResourceShelterOptions() {
  const select = document.getElementById("rs-shelter");
  const status = document.getElementById("resource-status");
  select.innerHTML = '<option value="">Loading shelters...</option>';

  try {
    const params = buildResourceShelterParams();
    params.set("limit", "500");
    const response = await apiFetch(`/api/resources/shelters?${params}`);
    const shelters = await response.json();
    select.innerHTML = '<option value="">Select shelter...</option>';

    if (!shelters.length) {
      select.innerHTML = '<option value="">No deployable shelters match these filters</option>';
      status.textContent = "No deployable shelters match the selected filters.";
      return;
    }

    shelters.forEach((shelter) => {
      const option = document.createElement("option");
      option.value = shelter.reference || shelter.id;
      const scope = shelter.record_scope === "candidate" ? "Dataset candidate" : "Registered";
      option.textContent = `${shelter.name} - ${shelter.district || "Not specified"}, ${shelter.state || "Not specified"} (${formatLabel(shelter.shelter_type)}; ${scope})`;
      select.appendChild(option);
    });
    status.textContent = `${shelters.length.toLocaleString()} deployable shelter option(s) loaded for resource deployment. Dataset candidates will be registered automatically when resources are deployed.`;
  } catch (error) {
    select.innerHTML = '<option value="">Could not load shelters</option>';
    status.textContent = `Could not load deployable shelters: ${error.message}`;
  }
}

async function refreshResourceShelterFilters({ preserveState = true, preserveDistrict = true } = {}) {
  await loadResourceStateOptions(preserveState);
  await loadResourceDistrictOptions(preserveDistrict);
  await loadResourceShelterOptions();
}

async function initResourceForm() {
  document.getElementById("rs-state").addEventListener("change", async () => {
    document.getElementById("rs-district").value = "";
    await loadResourceDistrictOptions(false);
    await loadResourceShelterOptions();
  });

  document.getElementById("rs-district").addEventListener("change", loadResourceShelterOptions);

  document.getElementById("rs-search").addEventListener("input", async () => {
    await refreshResourceShelterFilters({ preserveState: true, preserveDistrict: true });
  });

  document.getElementById("add-resource-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const shelterRef = document.getElementById("rs-shelter").value;
    const type = document.getElementById("rs-type").value;
    const qty  = parseInt(document.getElementById("rs-qty").value, 10);
    const el   = document.getElementById("resource-status");

    if (!shelterRef) { el.textContent = "Please select a shelter."; return; }
    try {
      await apiFetch("/api/resources", {
        method: "POST",
        body: JSON.stringify({ shelter_ref: shelterRef, resource_type: type, quantity: qty }),
      });
      el.textContent = `${qty} x ${type.replace(/_/g, " ")} deployed.`;
      document.getElementById("rs-qty").value = "";
    } catch (err) {
      el.textContent = `Error: ${err.message}`;
    }
  });
}

// --- Boot ---
window.addEventListener("DOMContentLoaded", async () => {
  initSession();
  initPickerMap();
  initFilters();
  initAddForm();
  initResourceForm();
  await loadFilterOptions();
  await loadSummary();
  await refreshResourceShelterFilters({ preserveState: false, preserveDistrict: false });
  await loadShelters(1);
});
