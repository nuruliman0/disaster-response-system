const TOKEN_KEY = "industrialZonesToken";
const USER_KEY = "industrialZonesUser";

const form = document.getElementById("login-form");
const username = document.getElementById("username");
const password = document.getElementById("password");
const statusText = document.getElementById("login-status");

function setStatus(message) {
  statusText.textContent = message;
}

async function redirectIfAlreadyLoggedIn() {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    return;
  }

  let response;
  try {
    response = await fetch("/api/me", {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch (error) {
    return;
  }

  if (response.ok) {
    window.location.href = "/dashboard";
    return;
  }

  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setStatus("Signing in...");

  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: username.value.trim(),
        password: password.value,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Login failed");
    }

    localStorage.setItem(TOKEN_KEY, data.token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));
    window.location.href = "/dashboard";
  } catch (error) {
    setStatus(error.message);
  }
});

redirectIfAlreadyLoggedIn();
