// Relative address on purpose: it works on any domain. The incident in the brief came from
// a hard-coded http://localhost:8000/api here.
const API = "/api";
let token = null; // memory only: refreshing the page logs you out
const $ = (id) => document.getElementById(id);

async function call(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API + path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${response.status})`);
  }
  return body;
}

async function refresh() {
  const [me, jobs] = await Promise.all([call("/me"), call("/jobs")]);
  $("credits").textContent = `${me.email}: ${me.available} credits available, ${me.reserved} on hold`;
  $("jobs").replaceChildren(...jobs.map((job) => {
    const row = document.createElement("tr");
    for (const value of [job.id.slice(0, 8), job.prompt, job.status, job.attempts]) {
      row.insertCell().textContent = value; // textContent, so a prompt can't inject HTML
    }
    return row;
  }));
}

function onSubmit(id, action) {
  $(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.target.querySelector("button");
    button.disabled = true;
    $("message").textContent = "";
    try { await action(); } catch (error) { $("message").textContent = error.message; }
    button.disabled = false;
  });
}

onSubmit("login", async () => {
  const body = JSON.stringify({ email: $("email").value, password: $("password").value });
  token = (await call("/login", { method: "POST", body })).token;
  $("login").hidden = true;
  $("studio").hidden = false;
  await refresh();
  setInterval(() => refresh().catch((e) => { $("message").textContent = e.message; }), 3000);
});

onSubmit("generate", async () => {
  await call("/generate", {
    method: "POST",
    headers: { "Idempotency-Key": crypto.randomUUID() },
    body: JSON.stringify({ prompt: $("prompt").value }),
  });
  $("prompt").value = "";
  await refresh();
});
