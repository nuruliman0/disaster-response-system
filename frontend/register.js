const form = document.getElementById("register-form");
const usernameInput = document.getElementById("reg-username");
const fullnameInput = document.getElementById("reg-fullname");
const staffidInput = document.getElementById("reg-staffid");
const phoneInput = document.getElementById("reg-phone");
const roleInput = document.getElementById("reg-role");
const passwordInput = document.getElementById("reg-password");
const statusText = document.getElementById("register-status");

function setStatus(message) {
  statusText.textContent = message;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setStatus("Creating account...");

  try {
    const response = await fetch("/api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: usernameInput.value.trim(),
        full_name: fullnameInput.value.trim(),
        staff_id: staffidInput.value.trim(),
        phone_number: phoneInput.value.trim(),
        role: roleInput.value,
        password: passwordInput.value,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Registration failed");
    }

    setStatus("Account created! Redirecting to login...");
    setTimeout(() => {
      window.location.href = "/login";
    }, 1500);
  } catch (error) {
    setStatus(error.message);
  }
});
