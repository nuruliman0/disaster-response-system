const TOKEN_KEY = "industrialZonesToken";
const USER_KEY = "industrialZonesUser";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  currentPage: 1,
  totalPages: 1,
  perPage: 50,
};

function $(id) {
  return document.getElementById(id);
}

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
  const label = String(value || "").replace(/_/g, " ").replace(/\bcenter\b/gi, "centre").trim();
  if (!label) return "-";
  return label.split(/\s+/).map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, { ...options, headers: { ...buildHeaders(), ...(options.headers || {}) } });
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try {
      const data = await res.json();
      msg = data.error || data.message || msg;
    } catch (error) {}
    throw new Error(msg);
  }
  return res;
}

function initSession() {
  if (!state.token) {
    window.location.href = "/login";
    return;
  }
  $("session-name").textContent = state.user?.full_name || state.user?.username || "Unknown";
  $("session-role").textContent = (state.user?.role || "user").toUpperCase();
  $("logout-button").addEventListener("click", logout);
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  window.location.href = "/login";
}

function setStatus(message) {
  $("responder-status-text").textContent = message;
}

async function loadSummary() {
  try {
    const res = await apiFetch("/api/responders/summary");
    const data = await res.json();
    $("stat-total").textContent = Number(data.total_responders || 0).toLocaleString();
    $("stat-medical").textContent = Number(data.medical_facilities || 0).toLocaleString();
    $("stat-fire").textContent = Number(data.fire_stations || 0).toLocaleString();
    $("stat-police").textContent = Number(data.police_stations || 0).toLocaleString();
  } catch (error) {
    setStatus(`Could not load summary: ${error.message}`);
  }
}

async function loadFilterOptions() {
  try {
    const res = await fetch("/api/responders/categories");
    const list = await res.json();
    const select = $("filter-category");
    list.forEach(({ id, name }) => {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = name;
      select.appendChild(option);
    });
  } catch (error) {}

  await loadStateOptions();
}

function buildCountParams({ includeState = false } = {}) {
  const params = new URLSearchParams();
  const category = $("filter-category").value;
  const search = $("filter-search").value.trim();
  const selectedState = $("filter-state").value;

  if (category) params.set("category", category);
  if (search) params.set("search", search);
  if (includeState && selectedState) params.set("state", selectedState);
  return params;
}

async function loadStateOptions({ preserveSelection = false } = {}) {
  const select = $("filter-state");
  const previousState = preserveSelection ? select.value : "";
  select.innerHTML = '<option value="">All States</option>';

  try {
    const params = buildCountParams();
    const res = await apiFetch(`/api/responders/states?${params}`);
    const list = await res.json();
    list.forEach(({ state: stateName, count }) => {
      const option = document.createElement("option");
      option.value = stateName;
      option.textContent = `${stateName} (${Number(count || 0).toLocaleString()})`;
      select.appendChild(option);
    });

    if (previousState && [...select.options].some((option) => option.value === previousState)) {
      select.value = previousState;
    }
  } catch (error) {}
}

async function loadDistricts({ preserveSelection = false } = {}) {
  const selectedState = $("filter-state").value;
  const districtSelect = $("filter-district");
  const previousDistrict = preserveSelection ? districtSelect.value : "";
  districtSelect.innerHTML = '<option value="">All Districts</option>';
  districtSelect.disabled = !selectedState;
  if (!selectedState) return;

  try {
    const params = buildCountParams({ includeState: true });
    const res = await apiFetch(`/api/responders/districts?${params}`);
    const list = await res.json();
    list.forEach(({ district, count }) => {
      const option = document.createElement("option");
      option.value = district;
      option.textContent = `${district} (${Number(count || 0).toLocaleString()})`;
      districtSelect.appendChild(option);
    });
    if (previousDistrict && [...districtSelect.options].some((option) => option.value === previousDistrict)) {
      districtSelect.value = previousDistrict;
    }
  } catch (error) {}
}

function getFilterParams(page = 1) {
  return new URLSearchParams({
    page,
    per_page: state.perPage,
    ...($("filter-category").value ? { category: $("filter-category").value } : {}),
    ...($("filter-state").value ? { state: $("filter-state").value } : {}),
    ...($("filter-district").value ? { district: $("filter-district").value } : {}),
    ...($("filter-search").value.trim() ? { search: $("filter-search").value.trim() } : {}),
  });
}

async function loadResponders(page = 1) {
  setStatus("Loading emergency responder records...");
  try {
    const res = await apiFetch(`/api/responders?${getFilterParams(page)}`);
    const data = await res.json();
    state.currentPage = data.page;
    state.totalPages = data.pages;
    renderTable(data.responders || []);
    renderPagination(data.page, data.pages, data.total);
    $("filter-result-info").textContent = `Showing ${(data.responders || []).length} of ${Number(data.total || 0).toLocaleString()} responder records.`;
    setStatus(`${Number(data.total || 0).toLocaleString()} emergency responder records loaded.`);
  } catch (error) {
    setStatus(`Error: ${error.message}`);
  }
}

function responderBadge(type) {
  const label = formatLabel(type);
  if (type === "fire_station") return `<span class="badge badge-fire">${label}</span>`;
  if (type === "police_station") return `<span class="badge badge-police">${label}</span>`;
  return `<span class="badge badge-medical">${label}</span>`;
}

function renderTable(rows) {
  const tbody = $("responders-tbody");
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:var(--muted);">No emergency responder records match your filters.</td></tr>';
    return;
  }

  tbody.innerHTML = rows.map((row) => `
    <tr>
      <td><strong>${escapeHtml(row.name)}</strong></td>
      <td>${responderBadge(row.shelter_type)}</td>
      <td>${escapeHtml(row.state || "-")}</td>
      <td>${escapeHtml(row.district || "-")}</td>
      <td>${escapeHtml(row.source || "-")}</td>
      <td><a class="compact-link" href="${escapeHtml(row.navigation_link)}" target="_blank" rel="noreferrer">Open Map</a></td>
    </tr>
  `).join("");
}

function renderPagination(page, pages, total) {
  $("page-info").textContent = `Page ${page} of ${pages || 1} (${Number(total || 0).toLocaleString()} total)`;
  $("page-prev").disabled = page <= 1;
  $("page-next").disabled = page >= pages;
}

function initFilters() {
  $("filter-category").addEventListener("change", async () => {
    $("filter-state").value = "";
    $("filter-district").innerHTML = '<option value="">All Districts</option>';
    $("filter-district").disabled = true;
    await loadStateOptions();
    await loadResponders(1);
  });
  $("filter-state").addEventListener("change", () => loadDistricts());
  $("btn-apply-filter").addEventListener("click", async () => {
    await loadStateOptions({ preserveSelection: true });
    await loadDistricts({ preserveSelection: true });
    await loadResponders(1);
  });
  $("btn-clear-filter").addEventListener("click", () => {
    ["filter-category", "filter-state", "filter-district", "filter-search"].forEach((id) => {
      $(id).value = "";
    });
    $("filter-district").disabled = true;
    loadStateOptions();
    loadResponders(1);
  });
  $("filter-search").addEventListener("keydown", (event) => {
    if (event.key === "Enter") loadResponders(1);
  });
  $("page-prev").addEventListener("click", () => {
    if (state.currentPage > 1) loadResponders(state.currentPage - 1);
  });
  $("page-next").addEventListener("click", () => {
    if (state.currentPage < state.totalPages) loadResponders(state.currentPage + 1);
  });
}

window.addEventListener("DOMContentLoaded", async () => {
  initSession();
  initFilters();
  await loadFilterOptions();
  await loadSummary();
  await loadResponders(1);
});
