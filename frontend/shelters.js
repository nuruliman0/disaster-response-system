const TOKEN_KEY = "industrialZonesToken";
const USER_KEY = "industrialZonesUser";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: JSON.parse(localStorage.getItem(USER_KEY) || "null"),
  shelters: []
};

const elements = {
  sessionName: document.getElementById("session-name"),
  sessionRole: document.getElementById("session-role"),
  logoutButton: document.getElementById("logout-button"),
  navLogin: document.getElementById("nav-login"),
  
  shelterStatus: document.getElementById("shelter-status"),
  sheltersTbody: document.getElementById("shelters-tbody"),
  
  addShelterForm: document.getElementById("add-shelter-form"),
  addResourceForm: document.getElementById("add-resource-form"),
  rsShelterSelect: document.getElementById("rs-shelter"),
  resourceStatus: document.getElementById("resource-status")
};

function buildHeaders() {
  return {
    "Content-Type": "application/json",
    "Authorization": `Bearer ${state.token}`
  };
}

async function apiFetch(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { ...buildHeaders(), ...(options.headers || {}) }
  });
  if (!response.ok) {
    let msg = `Error ${response.status}`;
    try {
      const data = await response.json();
      msg = data.error || data.message || msg;
    } catch (e) {}
    throw new Error(msg);
  }
  return response;
}

function initSession() {
  if (!state.token) {
    window.location.href = "/login";
    return;
  }
  elements.sessionName.textContent = state.user?.full_name || state.user?.username || "Unknown";
  elements.sessionRole.textContent = (state.user?.role || "user").toUpperCase();
  elements.navLogin.textContent = "Logout";
  elements.navLogin.href = "#";
  elements.navLogin.addEventListener("click", (e) => {
    e.preventDefault();
    logout();
  });
  elements.logoutButton.addEventListener("click", logout);
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  window.location.href = "/login";
}

function setStatus(msg) {
  elements.shelterStatus.querySelector("p").textContent = msg;
}

async function loadShelters() {
  try {
    setStatus("Fetching shelters...");
    const res = await apiFetch("/api/shelters");
    state.shelters = await res.json();
    renderShelters();
    renderShelterOptions();
    setStatus(`Loaded ${state.shelters.length} shelters successfully.`);
  } catch (err) {
    setStatus("Failed to load shelters: " + err.message);
  }
}

function renderShelters() {
  elements.sheltersTbody.innerHTML = "";
  state.shelters.forEach(s => {
    const tr = document.createElement("tr");
    
    // Quick row styling if near capacity
    if (s.capacity > 0 && s.current_occupancy / s.capacity >= 0.9) {
      tr.style.background = "rgba(254, 226, 226, 0.5)"; // light red
    }
    
    tr.innerHTML = `
      <td>${s.id}</td>
      <td><strong>${s.name}</strong></td>
      <td>${s.address}</td>
      <td>
        <input type="number" id="cap-${s.id}" value="${s.capacity}" style="width: 70px; padding: 4px;">
      </td>
      <td>
        <input type="number" id="occ-${s.id}" value="${s.current_occupancy}" style="width: 70px; padding: 4px;">
      </td>
      <td style="display: flex; gap: 6px;">
        <button class="action-btn" onclick="updateShelter(${s.id})">Save</button>
        <button class="action-btn delete-btn" onclick="deleteShelter(${s.id})">Delete</button>
      </td>
    `;
    elements.sheltersTbody.appendChild(tr);
  });
}

function renderShelterOptions() {
  elements.rsShelterSelect.innerHTML = "";
  state.shelters.forEach(s => {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.name} (Cap: ${s.capacity})`;
    elements.rsShelterSelect.appendChild(opt);
  });
}

window.updateShelter = async function(id) {
  const cap = document.getElementById(`cap-${id}`).value;
  const occ = document.getElementById(`occ-${id}`).value;
  try {
    await apiFetch(`/api/shelters/${id}`, {
      method: "PUT",
      body: JSON.stringify({ capacity: parseInt(cap), current_occupancy: parseInt(occ) })
    });
    setStatus(`Shelter ${id} updated.`);
    loadShelters();
  } catch (err) {
    alert("Update failed: " + err.message);
  }
};

window.deleteShelter = async function(id) {
  if (!confirm(`Are you sure you want to delete shelter ${id}?`)) return;
  try {
    await apiFetch(`/api/shelters/${id}`, { method: "DELETE" });
    setStatus(`Shelter ${id} deleted.`);
    loadShelters();
  } catch (err) {
    alert("Delete failed: " + err.message);
  }
};

elements.addShelterForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    name: document.getElementById("sh-name").value,
    address: document.getElementById("sh-address").value,
    latitude: parseFloat(document.getElementById("sh-lat").value),
    longitude: parseFloat(document.getElementById("sh-lng").value),
    capacity: parseInt(document.getElementById("sh-cap").value),
    contact_phone: document.getElementById("sh-phone").value,
    current_occupancy: 0
  };
  
  try {
    await apiFetch("/api/shelters", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    elements.addShelterForm.reset();
    setStatus("New shelter registered!");
    loadShelters();
  } catch (err) {
    alert("Failed to register shelter: " + err.message);
  }
});

elements.addResourceForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    shelter_id: parseInt(elements.rsShelterSelect.value),
    resource_type: document.getElementById("rs-type").value,
    quantity: parseInt(document.getElementById("rs-qty").value)
  };
  
  try {
    await apiFetch("/api/resources", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    elements.addResourceForm.reset();
    elements.resourceStatus.textContent = "Resource successfully deployed!";
    setTimeout(() => elements.resourceStatus.textContent = "", 3000);
  } catch (err) {
    elements.resourceStatus.textContent = "Error: " + err.message;
  }
});

// Init
initSession();
loadShelters();
