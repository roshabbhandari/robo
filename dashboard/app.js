const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" })[char]);
const safeHttpUrl = (value) => {
  try { const url = new URL(value, location.origin); return ["http:", "https:"].includes(url.protocol) ? url.href : ""; }
  catch { return ""; }
};

const nativeFetch = window.fetch.bind(window);
let tokenPrompt = null;
window.fetch = async (input, init = {}) => {
  const url = new URL(typeof input === "string" ? input : input.url, location.href);
  if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return nativeFetch(input, init);
  let token = "";
  try { token = sessionStorage.getItem("gorkhe-api-token") || ""; } catch {}
  const send = (value) => {
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    if (value) headers.set("Authorization", `Bearer ${value}`);
    return nativeFetch(input, { ...init, headers });
  };
  let response = await send(token);
  if (response.status === 401) {
    try { token = sessionStorage.getItem("gorkhe-api-token") || token; } catch {}
    if (!token) {
      tokenPrompt ||= Promise.resolve(prompt("Enter the GORKHE LAN access token configured by the server administrator:") || "")
        .then((value) => value.trim()).finally(() => { tokenPrompt = null; });
      token = await tokenPrompt;
      if (token) {
        try { sessionStorage.setItem("gorkhe-api-token", token); } catch {}
        $("#api-token-input").value = token;
      }
    }
    if (token) response = await send(token);
  }
  return response;
};

const appearanceDefaults = { theme: "cyber", motion: "full", speed: "1" };
function applyAppearance(settings) {
  const s = { ...appearanceDefaults, ...settings };
  document.documentElement.dataset.theme = s.theme;
  document.documentElement.dataset.motion = s.motion;
  document.documentElement.style.setProperty("--motion-speed", s.speed);
  if ($("#animation-theme")) $("#animation-theme").value = s.theme;
  if ($("#motion-mode")) $("#motion-mode").value = s.motion;
  if ($("#motion-speed")) $("#motion-speed").value = s.speed;
}
try { applyAppearance(JSON.parse(localStorage.getItem("gorkhe-appearance") || "{}")); }
catch { applyAppearance(appearanceDefaults); }

$("#save-animation-settings")?.addEventListener("click", () => {
  const settings = { theme: $("#animation-theme").value, motion: $("#motion-mode").value, speed: $("#motion-speed").value };
  localStorage.setItem("gorkhe-appearance", JSON.stringify(settings));
  applyAppearance(settings);
  showToast("Appearance settings saved on this device");
});

function showToast(message, kind = "ok") {
  let toast = $("#toast");
  if (!toast) { toast = document.createElement("div"); toast.id = "toast"; toast.className = "toast"; document.body.append(toast); }
  toast.textContent = message;
  toast.dataset.kind = kind;
  toast.classList.add("visible");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("visible"), 2600);
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, options);
  let data;
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.detail?.message || data.detail || data.error || `Request failed (${response.status})`);
  return data;
}

$$(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".nav-item").forEach((b) => b.classList.remove("active"));
    $$(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(`#sec-${btn.dataset.section}`)?.classList.add("active");
    $("#sidebar").classList.remove("open");
  });
});

$("#menu-toggle").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
$("#api-token-connect").addEventListener("click", () => {
  try { sessionStorage.setItem("gorkhe-api-token", $("#api-token-input").value.trim()); } catch {}
  location.reload();
});
try { $("#api-token-input").value = sessionStorage.getItem("gorkhe-api-token") || ""; } catch {}
$("#theme-toggle").addEventListener("click", () => {
  const themes = ["cyber", "purple", "emerald", "arctic", "minimal"];
  const current = document.documentElement.dataset.theme || "cyber";
  const theme = themes[(themes.indexOf(current) + 1) % themes.length];
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("gorkhe-appearance") || "{}"); } catch {}
  applyAppearance({ ...saved, theme });
  localStorage.setItem("gorkhe-appearance", JSON.stringify({ ...saved, theme }));
});

$("#estop-btn").addEventListener("click", async () => {
  try { await apiRequest("/api/command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "EMERGENCY_STOP", speed: 0 }),
  }); showToast("Emergency stop command queued", "danger"); }
  catch (error) { showToast(error.message, "danger"); }
});

window.previewExpr = async (expression) => {
  try {
    await apiRequest("/api/device/display", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: "expression", value: expression }),
    });
    $("#face-msg").textContent = "Queued " + expression + " to the ESP32-S3 display.";
  } catch (error) { $("#face-msg").textContent = error.message; }
};

window.setDisplayScreen = async (screen) => {
  try {
    await apiRequest("/api/device/display", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: "screen", value: screen }),
    });
    $("#display-command-status").textContent = "Queued display page: " + screen;
  } catch (error) {
    $("#display-command-status").textContent = error.message;
  }
};

async function loadPeople() {
  const res = await fetch("/api/cc/people");
  const data = await res.json();
  const list = data.people || [];
  $("#people-list").innerHTML = list.length
    ? `<table><tr><th>Name</th><th>Lang</th><th>Samples</th><th>Consent</th><th>Action</th></tr>${list
        .map(
          (p) =>
            `<tr><td>${escapeHtml(p.display_name)}</td><td>${escapeHtml(p.preferred_language)}</td><td>${escapeHtml(p.voice_samples)}</td><td>${
              p.consent_status ? "Yes" : "No"
            }</td><td><button onclick="delPerson(${p.id})">Delete</button></td></tr>`
        )
        .join("")}</table>`
    : "<p>No profiles yet.</p>";
  $("#voice-person-select").innerHTML = list
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.display_name)} (${escapeHtml(p.preferred_language)})</option>`)
    .join("");
}

async function loadVoiceStatus() {
  const statusBox = $("#voice-pipeline-status");
  if (!statusBox) return;
  try {
    const data = await apiRequest("/api/voice/status");
    statusBox.textContent = [
      `Pipeline: ${data.state}`,
      `Microphone: ${data.microphone_status}`,
      `Speaker: ${data.speaker_status}`,
      `STT: ${data.stt_provider} (${data.stt_configured ? "configured" : "not configured"})`,
      `Reasoning: ${data.ai_provider} / ${data.ai_model} (credentials configured: ${data.ai_credentials_configured}; API access not verified here)`,
      `TTS: ${data.tts_provider} (${data.tts_configured ? "configured" : "not configured"})`,
      `Input audio: ${data.audio_retention}`,
      data.stt_error || data.tts_error || "",
    ].filter(Boolean).join("\n");
  } catch (error) {
    statusBox.textContent = `Voice status unavailable: ${error.message}`;
  }
}

$("#voice-status-refresh")?.addEventListener("click", loadVoiceStatus);

window.delPerson = async (id) => {
  if (!confirm("Delete this person and all their voice embeddings?")) return;
  await fetch(`/api/cc/people/${id}`, { method: "DELETE" });
  loadPeople();
};

$("#person-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const body = Object.fromEntries(fd.entries());
  body.consent_status = fd.get("consent_status") === "on";
  await fetch("/api/cc/people", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  e.target.reset();
  loadPeople();
});

async function loadComponents() {
  try {
    const data = await apiRequest("/api/hardware/status");
    const components = data.components || [];
    const componentRows = components.map((component) =>
      `<tr><td>${escapeHtml(component.name)}</td><td>${escapeHtml(component.status)}</td><td>${escapeHtml(component.last_reading || "—")}</td><td>${escapeHtml(component.detail)}</td></tr>`
    ).join("");
    const componentTable = `<table><thead><tr><th>Component</th><th>Status</th><th>Latest reading</th><th>Evidence / limitation</th></tr></thead><tbody>${componentRows}</tbody></table>`;
    $("#components-table").innerHTML = componentTable;
    $("#hardware-status-table").innerHTML = componentTable;

    const board = data.board || {};
    $("#hardware-summary").innerHTML = `<p>Controller: <strong>${escapeHtml(board.controller_status || "Unavailable")}</strong> · Firmware: ${escapeHtml(board.firmware_version_reported || "not reported")} · Reported variant: ${escapeHtml(board.firmware_variant_reported || "not reported")}</p><p>PlatformIO target: ${escapeHtml(board.platformio_board_id || "unknown")} · Partitions: ${escapeHtml(board.partition_file || "unknown")}</p><p>${escapeHtml(board.memory_configuration_note || "")}</p>`;

    const validation = data.validation || {};
    const errors = validation.errors || [];
    const warnings = validation.warnings || [];
    $("#hardware-validation").innerHTML = `<p>GPIO map validation: <strong>${validation.valid ? "No pin conflicts detected" : "Configuration errors detected"}</strong></p>${errors.length ? `<ul>${errors.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>` : ""}${warnings.length ? `<ul>${warnings.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>` : ""}`;

    const pinRows = (data.gpio_assignments || []).map((assignment) =>
      `<tr><td>${escapeHtml(assignment.component)}</td><td>${escapeHtml(assignment.signal)}</td><td>${assignment.gpio === null ? "—" : `GPIO${escapeHtml(assignment.gpio)}`}</td><td>${escapeHtml(assignment.direction)}</td><td>${escapeHtml(assignment.logic_voltage)}</td><td>${assignment.shared ? "Shared I2S clocks" : escapeHtml(assignment.assignment)}</td><td>${escapeHtml(assignment.physical_status)}</td></tr>`
    ).join("");
    $("#hardware-pin-map").innerHTML = `<table><thead><tr><th>Component</th><th>Signal</th><th>GPIO</th><th>Direction</th><th>Logic / voltage</th><th>Configuration</th><th>Physical status</th></tr></thead><tbody>${pinRows}</tbody></table>`;
    $("#hardware-unassigned").textContent = `Unassigned firmware GPIO macros: ${(data.unassigned_gpio_macros || []).join(", ") || "none"}. GPIO22–25 do not exist on ESP32-S3; GPIO19–20 and 26–37 are reserved for this target profile, and GPIO48 is used by the board RGB LED.`;

    const busRows = (data.buses || []).map((bus) =>
      `<tr><td>${escapeHtml(bus.name)}</td><td>${escapeHtml(JSON.stringify(bus.pins))}</td><td>${escapeHtml((bus.consumers || []).join(", "))}</td><td>${escapeHtml(bus.detail)}</td></tr>`
    ).join("");
    const powerNotes = (data.power_notes || []).map((note) => `<li>${escapeHtml(note)}</li>`).join("");
    $("#hardware-bus-status").innerHTML = `<table><thead><tr><th>Bus</th><th>Configured pins</th><th>Consumers</th><th>Status</th></tr></thead><tbody>${busRows}</tbody></table><ul>${powerNotes}</ul>`;
  } catch (error) {
    const message = `Live hardware status unavailable: ${error.message}`;
    $("#components-table").textContent = message;
    $("#hardware-status-table").textContent = message;
    $("#hardware-summary").textContent = message;
  }
}

async function loadAIConfig() {
  try {
    const cfg = await apiRequest("/api/cc/ai-config");
    const form = $("#ai-form");
    ["provider", "api_endpoint", "model_id", "vision_model", "assistant_name", "language_preference"].forEach((k) => {
      if (form.elements[k] && cfg[k]) form.elements[k].value = cfg[k];
    });
    $("#ai-status").innerText = `API Key Configured: ${cfg.api_key_configured ? cfg.api_key_masked : "No"}`;
  } catch (error) {
    $("#ai-status").textContent = `Unable to load AI settings: ${error.message}`;
  }
}

$("#ai-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  if (!body.api_key) delete body.api_key;
  try {
    await apiRequest("/api/cc/ai-config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    $("#ai-test-result").textContent = "Configuration saved and applied to the active AgentRouter client.";
    await loadAIConfig();
  } catch (error) {
    $("#ai-test-result").textContent = `Configuration save failed: ${error.message}`;
  }
});

$("#ai-models-button").addEventListener("click", async () => {
  try {
    const catalog = await apiRequest("/api/ai/models");
    const ids = (catalog.models || []).map((model) => model.id).filter(Boolean);
    $("#ai-test-result").textContent = [
      `Fetched authenticated model catalog (${ids.length} models).`,
      `Configured text model ${catalog.configured_text_model}: ${catalog.text_model_available ? "available" : "not listed"}.`,
      `Configured vision model ${catalog.configured_vision_model}: ${catalog.vision_model_available ? "listed, image support unverified" : "not listed"}.`,
      `Models: ${ids.join(", ")}`,
    ].join("\n");
  } catch (error) {
    $("#ai-test-result").textContent = `Model catalog check failed: ${error.message}`;
  }
});

$("#ai-test-button").addEventListener("click", async () => {
  try {
    const result = await apiRequest("/api/ai/test", { method: "POST" });
    $("#ai-test-result").textContent = `Connection successful: ${result.model}\n${result.response}`;
  } catch (error) {
    $("#ai-test-result").textContent = `Connection test failed: ${error.message}`;
  }
});

$("#fw-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const res = await fetch("/api/cc/firmware/validate", { method: "POST", body: fd });
  const data = await res.json();
  $("#fw-status").innerText = JSON.stringify(data, null, 2);
});

$("#create-backup-btn").addEventListener("click", async () => {
  try {
    const data = await apiRequest("/api/cc/backup", { method: "POST" });
    await loadBackups(data.backup_file);
    $("#backup-status").innerText = `Backup created: ${data.backup_file}`;
  } catch (error) {
    $("#backup-status").innerText = `Backup failed: ${error.message}`;
  }
});

async function loadBackups(selected = "") {
  const { backups } = await apiRequest("/api/cc/backups");
  const select = $("#backup-select");
  select.replaceChildren(...backups.map((name) => {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    return option;
  }));
  if (selected && backups.includes(selected)) select.value = selected;
}

$("#download-backup-btn").addEventListener("click", async () => {
  const backup = $("#backup-select").value;
  if (!backup) return showToast("Select a backup first", "error");
  try {
    const response = await fetch(`/api/cc/backups/${encodeURIComponent(backup)}`);
    if (!response.ok) throw new Error(`Download failed (${response.status})`);
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = backup;
    link.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    $("#backup-status").innerText = error.message;
  }
});

$("#restore-backup-btn").addEventListener("click", async () => {
  const backup = $("#backup-select").value;
  const categories = [...$$(".restore-category:checked")].map((input) => input.value);
  if (!backup || !categories.length || !$("#restore-confirm").checked) {
    $("#backup-status").innerText = "Choose a backup, at least one category, and confirm the overwrite.";
    return;
  }
  if (!window.confirm(`Restore ${categories.join(", ")} from ${backup}? Selected data will be overwritten.`)) return;
  try {
    const result = await apiRequest(`/api/cc/restore/${encodeURIComponent(backup)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ categories, confirm: true }),
    });
    $("#backup-status").innerText = `Restored: ${result.restored.join(", ") || "no matching categories"}`;
  } catch (error) {
    $("#backup-status").innerText = `Restore failed: ${error.message}`;
  }
});

async function loadLogs() {
  try {
    const { logs } = await apiRequest("/api/logs");
    $("#logs-box").textContent = logs.slice().reverse().map((entry) =>
      `[${entry.timestamp}] [${entry.kind}] ${entry.message}`
    ).join("\n");
  } catch (error) {
    $("#logs-box").textContent = `Unable to load event history: ${error.message}`;
  }
}

async function loadNotificationSettings() {
  const settings = await apiRequest("/api/cc/notification-settings");
  $("#notifications-enabled").checked = settings.enabled;
  $("#quiet-hours-enabled").checked = settings.quiet_hours_enabled;
  $("#quiet-start").value = settings.quiet_start;
  $("#quiet-end").value = settings.quiet_end;
  $("#notification-timezone").value = settings.timezone;
  $$(".notification-topic").forEach((input) => {
    input.checked = Boolean(settings.topics?.[input.value]);
  });
}

async function loadPersonalitySettings() {
  const settings = await apiRequest("/api/cc/personality-settings");
  $("#personality-mode").value = settings.mode;
  $("#roast-enabled").checked = settings.roast_enabled;
}

$("#personality-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await apiRequest("/api/cc/personality-settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: $("#personality-mode").value,
        roast_enabled: $("#roast-enabled").checked,
      }),
    });
    $("#personality-status").textContent = "Personality settings saved.";
  } catch (error) {
    $("#personality-status").textContent = `Save failed: ${error.message}`;
  }
});

$("#notification-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const topics = Object.fromEntries(
    [...$$(".notification-topic")].map((input) => [input.value, input.checked])
  );
  const settings = {
    enabled: $("#notifications-enabled").checked,
    quiet_hours_enabled: $("#quiet-hours-enabled").checked,
    quiet_start: $("#quiet-start").value,
    quiet_end: $("#quiet-end").value,
    timezone: $("#notification-timezone").value.trim(),
    topics,
  };
  try {
    await apiRequest("/api/cc/notification-settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    });
    $("#notification-status").textContent = "Notification preferences saved.";
  } catch (error) {
    $("#notification-status").textContent = `Save failed: ${error.message}`;
  }
});

$("#rollback-hw-btn").addEventListener("click", async () => {
  try {
    await apiRequest("/api/cc/components/rollback", { method: "POST" });
    $("#hw-msg").innerText = "Saved inventory metadata restored. Firmware GPIO configuration was not changed.";
  } catch (error) {
    $("#hw-msg").innerText = error.message;
  }
});

$("#hardware-refresh-btn").addEventListener("click", () => {
  loadComponents();
});

async function loadSoftwareInfo() {
  const res = await fetch("/api/cc/software-info");
  const info = await res.json();
  $("#sw-info").innerText = JSON.stringify(info, null, 2);
}

function connectWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => {
    let token = "";
    try { token = sessionStorage.getItem("gorkhe-api-token") || ""; } catch {}
    ws.send(JSON.stringify({ type: "auth", token }));
    $("#ws-pill").innerText = "WS: Connected";
  };
  ws.onclose = () => {
    $("#ws-pill").innerText = "WS: Disconnected";
    setTimeout(connectWS, 2000);
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "automation") {
      showToast(msg.data?.message || "Automation notification");
      return;
    }
    if (msg.type === "automation_run") {
      if (msg.data?.status === "partial") showToast("Automation ran with unsupported actions", "error");
      loadHistory();
      return;
    }
    if (msg.type === "status" && msg.data) {
      const d = msg.data;
      $("#estop-pill").innerText = d.emergency_stopped ? "E-STOP: ACTIVE" : "E-STOP: Clear";
      const live = Boolean(d.controller_connected);
      const cards = [["Controller", live ? "Connected" : "Disconnected"], ["Movement", d.movement || "STOP"], ["Distance (cm)", live ? (d.telemetry?.distance_cm ?? "Unavailable") : "Unavailable (controller disconnected)"], ["Temp / Humidity", live ? `${d.telemetry?.temperature_c ?? "--"}°C / ${d.telemetry?.humidity_percent ?? "--"}%` : "Unavailable (controller disconnected)"]];
      $("#overview-cards").replaceChildren(...cards.map(([label, value]) => {
        const article = document.createElement("article"); article.className = "card";
        const heading = document.createElement("h4"); heading.textContent = label;
        const content = document.createElement("p"); content.textContent = value;
        article.append(heading, content); return article;
      }));
      $("#diag-box").innerText = JSON.stringify(d, null, 2);
      renderVisualState(d.animation, d);
    }
  };
}

function renderVisualState(animation, status) {
  const card = $("#visual-state");
  if (!card) return;
  let state = animation?.state || "IDLE";
  let message = animation?.message || "Ready";
  // Prefer verified telemetry; do not imply an operation from a queued command.
  if (status?.emergency_stopped) { state = "EMERGENCY_STOP"; message = "Emergency stop active"; }
  else if (!status?.controller_connected) { state = "WARNING"; message = "Controller disconnected"; }
  card.dataset.state = state;
  $("#visual-state-title").textContent = state.replaceAll("_", " ");
  $("#visual-state-message").textContent = message;
}

function appendAiChatMessage(role, message, details = "") {
  const log = $("#ai-chat-log");
  const item = document.createElement("div");
  item.className = role === "user" ? "chat-message chat-user" : "chat-message chat-assistant";
  const title = document.createElement("strong");
  title.textContent = role === "user" ? "You" : "GORKHE";
  const body = document.createElement("p");
  body.textContent = message;
  item.append(title, body);
  if (details) {
    const meta = document.createElement("small");
    meta.textContent = details;
    item.append(meta);
  }
  log.append(item);
  log.scrollTop = log.scrollHeight;
}

$("#ai-chat-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("#ai-chat-input");
  const message = input.value.trim();
  if (!message) return;
  appendAiChatMessage("user", message);
  input.value = "";
  $("#ai-chat-send").disabled = true;
  $("#ai-chat-status").textContent = "GORKHE is thinking...";
  try {
    const data = await apiRequest("/api/ai/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const details = (data.tool_calls || []).map((tool) => {
      return tool.name + ": " + (tool.ok ? "completed" : "not completed");
    }).join(" · ");
    appendAiChatMessage("assistant", data.answer || "No answer returned.", details);
    $("#ai-chat-status").textContent = details || "Answered.";
  } catch (error) {
    appendAiChatMessage("assistant", "I could not complete that request: " + error.message);
    $("#ai-chat-status").textContent = error.message;
  } finally {
    $("#ai-chat-send").disabled = false;
  }
});

async function runBrowserSearch() {
  const query = $("#web-search-query").value.trim();
  const category = $("#web-search-category").value;
  if (!query) return;
  $("#web-search-status").textContent = "Searching...";
  $("#web-search-results").textContent = "Searching the web...";
  try {
    const data = await apiRequest(
      "/api/search/web?q=" + encodeURIComponent(query) +
      "&category=" + encodeURIComponent(category) + "&limit=8"
    );
    const results = data.results || [];
    if (!results.length) {
      $("#web-search-results").textContent = "No results were returned.";
      $("#web-search-status").textContent = "No results.";
      return;
    }
    $("#web-search-results").innerHTML = results.map((item) => {
      const target = safeHttpUrl(item.url);
      const imageUrl = safeHttpUrl(item.thumbnail_url || item.image_url);
      const image = imageUrl
        ? '<img src="' + escapeHtml(imageUrl) + '" alt="" loading="lazy">'
        : "";
      const title = escapeHtml(item.title);
      const snippet = escapeHtml(item.snippet);
      const source = escapeHtml(item.source || "");
      const date = escapeHtml(item.published_at || "");
      return '<article class="search-result">' + image +
        '<div><a href="' + escapeHtml(target) +
        '" target="_blank" rel="noopener noreferrer">' + title + '</a>' +
        '<p>' + snippet + '</p><small>' + source +
        (date ? ' · ' + date : '') + '</small></div></article>';
    }).join("");
    $("#web-search-status").textContent = results.length + " results · " + category;
  } catch (error) {
    $("#web-search-results").textContent = error.message;
    $("#web-search-status").textContent = "Search failed.";
  }
}

$("#web-search-btn")?.addEventListener("click", runBrowserSearch);
$("#web-search-query")?.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    runBrowserSearch();
  }
});

async function pollMusicState() {
  try {
    const data = await apiRequest("/api/music/state");
    const track = data.current_track;
    if (track) {
      const art = safeHttpUrl(track.artwork_url);
      const link = safeHttpUrl(track.permalink_url);
      $("#track-details").innerHTML =
        '<div style="display:flex;gap:12px;align-items:center;">' +
        (art ? '<img src="' + escapeHtml(art) + '" alt="" style="width:60px;height:60px;border-radius:8px;">' : "") +
        '<div><strong>' + escapeHtml(track.title) + '</strong> - ' + escapeHtml(track.artist) + '<br>' +
        '<small>Provider: ' + escapeHtml(track.provider) + ' | Progress: ' +
        escapeHtml(data.progress_seconds) + 's | Status: ' +
        (data.is_playing ? (data.is_paused ? 'Paused' : 'Playing') : 'Stopped') +
        '</small><br><small>' +
        (link ? '<a href="' + escapeHtml(link) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(track.attribution) + '</a>' : escapeHtml(track.attribution)) +
        '</small></div></div>';
    } else {
      $("#track-details").textContent = data.last_error ? "Error: " + data.last_error : "No track playing.";
    }
    $("#music-volume").value = data.volume;
    $("#music-repeat").checked = data.repeat;
    $("#music-shuffle").checked = Boolean(data.shuffle);
    const queue = data.queue || [];
    $("#music-queue-count").textContent = "Queue: " + queue.length + " tracks";
    $("#music-queue-list").innerHTML = queue.length
      ? '<ol>' + queue.map((item, index) =>
          '<li>' + escapeHtml(item.title) + ' — ' + escapeHtml(item.artist) +
          ' (' + escapeHtml(item.provider) + ') <button onclick="removeQueuedTrack(' +
          index + ')">Remove</button></li>'
        ).join("") + '</ol>'
      : "No tracks queued.";
  } catch (error) {
    $("#track-details").textContent = error.message;
  }
}

$("#music-search-btn").addEventListener("click", async () => {
  const query = $("#music-search-input").value.trim();
  const provider = $("#music-provider-select").value;
  if (!query) return;
  $("#music-results").textContent = "Searching...";
  try {
    const data = await apiRequest(
      "/api/music/search?q=" + encodeURIComponent(query) +
      "&provider=" + encodeURIComponent(provider) + "&limit=12"
    );
    const tracks = data.tracks || [];
    window._lastTracks = tracks;
    if (!tracks.length) {
      $("#music-results").textContent = data.error || "No results. Check that a provider is configured.";
      return;
    }
    const rows = tracks.map((track, index) => {
      const art = safeHttpUrl(track.artwork_url);
      const link = safeHttpUrl(track.permalink_url);
      const artwork = art ? '<img src="' + escapeHtml(art) + '" alt="" style="width:40px;height:40px;border-radius:4px;">' : "";
      const title = link
        ? '<a href="' + escapeHtml(link) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(track.title) + '</a>'
        : escapeHtml(track.title);
      const playable = track.playable
        ? "Yes"
        : '<span style="color:var(--danger)">No (' + escapeHtml(track.reason_unplayable) + ')</span>';
      const actions = track.playable
        ? '<button onclick="playTrackIdx(' + index + ')">Play</button> <button onclick="queueTrackIdx(' + index + ')">Add to queue</button>'
        : "-";
      return '<tr><td>' + artwork + '</td><td>' + title + '</td><td>' +
        escapeHtml(track.artist) + '</td><td>' + escapeHtml(track.provider) +
        '</td><td>' + playable + '</td><td>' + actions + '</td></tr>';
    }).join("");
    $("#music-results").innerHTML =
      '<p>' + data.playable_count + ' playable of ' + data.count + ' results</p>' +
      '<table><tr><th>Artwork</th><th>Title</th><th>Artist</th><th>Source</th><th>Playable</th><th>Action</th></tr>' +
      rows + '</table>';
  } catch (error) {
    $("#music-results").textContent = error.message;
  }
});

window.playTrackIdx = async (index) => {
  const track = window._lastTracks && window._lastTracks[index];
  if (!track) return;
  try {
    await apiRequest("/api/music/play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ track_id: track.id, provider: track.provider }),
    });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
};

window.queueTrackIdx = async (index) => {
  const track = window._lastTracks && window._lastTracks[index];
  if (!track) return;
  try {
    await apiRequest("/api/music/queue/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ track_id: track.id, provider: track.provider }),
    });
    pollMusicState();
    showToast("Added to playback queue");
  } catch (error) { showToast(error.message, "error"); }
};

window.removeQueuedTrack = async (index) => {
  try {
    await apiRequest("/api/music/queue/remove", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ index }),
    });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
};

$("#music-queue-clear")?.addEventListener("click", async () => {
  try {
    await apiRequest("/api/music/queue/clear", { method: "POST" });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-playpause-btn").addEventListener("click", async () => {
  try {
    const data = await apiRequest("/api/music/state");
    await apiRequest(data.is_paused ? "/api/music/resume" : "/api/music/pause", { method: "POST" });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-stop-btn").addEventListener("click", async () => {
  try {
    await apiRequest("/api/music/stop", { method: "POST" });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-next-btn").addEventListener("click", async () => {
  try {
    await apiRequest("/api/music/next", { method: "POST" });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-prev-btn").addEventListener("click", async () => {
  try {
    await apiRequest("/api/music/previous", { method: "POST" });
    pollMusicState();
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-volume").addEventListener("change", async (event) => {
  try {
    await apiRequest("/api/music/volume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ volume: parseInt(event.target.value, 10) }),
    });
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-repeat").addEventListener("change", async (event) => {
  try {
    await apiRequest("/api/music/repeat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repeat: event.target.checked }),
    });
  } catch (error) { showToast(error.message, "error"); }
});

$("#music-shuffle").addEventListener("change", async (event) => {
  try {
    await apiRequest("/api/music/shuffle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ shuffle: event.target.checked }),
    });
  } catch (error) { showToast(error.message, "error"); }
});

async function loadFaceConfig() {
  try {
    const d = await apiRequest("/api/face/config");
    $("#face-disp-type").value = d.display_type;
    $("#face-eye-shape").value = d.eye_shape;
    $("#face-eye-color").value = d.eye_color;
    $("#face-anim-speed").value = d.animation_speed_ms;
  } catch (e) { $("#face-msg").textContent = e.message; }
}

$("#save-face-btn").addEventListener("click", async () => {
  try {
    const old = await apiRequest("/api/face/config");
    const body = { ...old, display_type: $("#face-disp-type").value, eye_shape: $("#face-eye-shape").value, eye_color: $("#face-eye-color").value, animation_speed_ms: parseInt($("#face-anim-speed").value, 10) };
    await apiRequest("/api/face/config", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body) });
    $("#face-msg").innerText = "Preferences saved on the backend. Firmware display sync is not implemented yet.";
  } catch (error) { $("#face-msg").innerText = error.message; }
});

function formatWeather(data) {
  const current = data.data?.current || {};
  const daily = data.data?.daily || {};
  const lines = [
    `Location: ${data.location}`,
    `Current temperature: ${current.temperature_2m ?? "unavailable"} °C`,
    `Humidity: ${current.relative_humidity_2m ?? "unavailable"}%`,
    `Wind: ${current.wind_speed_10m ?? "unavailable"} km/h`,
    `Conditions: ${current.condition ?? "unavailable"} (WMO code: ${current.weather_code ?? "unavailable"})`,
    `Provider retrieval time: ${data.fetched_at}`,
  ];
  if (daily.time?.length) {
    lines.push(
      `Today's forecast (${daily.time[0]}): high ${daily.temperature_2m_max?.[0] ?? "unavailable"} °C, ` +
      `low ${daily.temperature_2m_min?.[0] ?? "unavailable"} °C, ` +
      `${daily.condition?.[0] ?? "condition unavailable"}, ` +
      `precipitation probability ${daily.precipitation_probability_max?.[0] ?? "unavailable"}%`
    );
    for (let index = 1; index < daily.time.length; index += 1) {
      lines.push(
        `Forecast (${daily.time[index]}): high ${daily.temperature_2m_max?.[index] ?? "unavailable"} °C, ` +
        `low ${daily.temperature_2m_min?.[index] ?? "unavailable"} °C, ` +
        `${daily.condition?.[index] ?? "condition unavailable"}, ` +
        `precipitation probability ${daily.precipitation_probability_max?.[index] ?? "unavailable"}%`
      );
    }
  }
  lines.push(data.stale ? `STALE CACHED DATA: ${data.refresh_error || "provider refresh failed"}` : "Fresh cache/provider result");
  return lines.join("\n");
}

async function loadClock() {
  const elements = ["#clock-summary", "#clock-details"].map((selector) => $(selector)).filter(Boolean);
  if (!elements.length) return;
  try {
    const clock = await apiRequest("/api/time");
    for (const element of elements) {
      element.textContent =
        `${clock.time} · ${clock.day_of_week}, ${clock.date} · ${clock.timezone} ` +
        `(${clock.synchronization}: ${clock.synchronization_note})`;
    }
  } catch (error) {
    for (const element of elements) {
      element.textContent = `Clock unavailable: ${error.message}`;
    }
  }
}

async function loadMotorSpeed() {
  const status = $("#motor-speed-status");
  if (!status) return;
  try {
    const data = await apiRequest("/api/motors/speed");
    const slider = $("#motor-speed");
    slider.max = String(data.max_speed_percent);
    slider.value = String(data.default_speed_percent);
    $("#motor-speed-value").value = String(data.default_speed_percent);
    status.textContent = data.motor_control_available
      ? "Motor configuration is reported available; physical motion is still not verified."
      : "Motor control unavailable: controller/driver configuration is not verified.";
  } catch (error) {
    status.textContent = `Motor settings unavailable: ${error.message}`;
  }
}

$("#motor-speed")?.addEventListener("input", (event) => {
  $("#motor-speed-value").value = event.target.value;
});

$("#motor-speed-save")?.addEventListener("click", async () => {
  try {
    const data = await apiRequest("/api/motors/speed", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speed: Number($("#motor-speed").value) }),
    });
    $("#motor-speed-status").textContent =
      `Requested PWM default saved at ${data.default_speed_percent}%. ` +
      "No motors were moved; wheel speed is not measured.";
  } catch (error) {
    $("#motor-speed-status").textContent = error.message;
  }
});

$("#weather-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const location = $("#weather-location").value.trim();
  const output = $("#weather-result");
  if (!location) return;
  output.textContent = "Requesting live weather…";
  try {
    await apiRequest("/api/weather/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ location }),
    });
    const data = await apiRequest("/api/weather");
    output.textContent = formatWeather(data);
  } catch (error) {
    output.textContent = `Weather unavailable: ${error.message}`;
  }
});

async function loadWeatherSettings() {
  try {
    const data = await apiRequest("/api/weather/settings");
    $("#weather-location").value = data.location;
  } catch (error) {
    $("#weather-result").textContent = `Weather settings unavailable: ${error.message}`;
  }
}

async function loadMemory() {
  const statusBox = $("#memory-box");
  const list = $("#memory-list");
  if (!statusBox || !list) return;
  try {
    const [status, response] = await Promise.all([
      apiRequest("/api/memory/status"),
      apiRequest("/api/memory?limit=100"),
    ]);
    $("#memory-enabled").checked = status.enabled;
    statusBox.textContent =
      `Memory ${status.enabled ? "enabled" : "disabled"} · ${status.total_memories} saved entries · ` +
      `${status.vector_indexed_memories} semantic indexes`;
    const memories = response.memories || [];
    list.innerHTML = memories.map((memory) =>
      `<article class="card"><strong>${escapeHtml(memory.memory_type)}</strong> · ` +
      `${escapeHtml(memory.created_at)}${memory.verified ? " · verified" : " · unverified"}` +
      `<p>${escapeHtml(memory.content)}</p>` +
      `<button type="button" data-memory-edit="${escapeHtml(memory.id)}">Edit</button> ` +
      `<button type="button" data-memory-delete="${escapeHtml(memory.id)}">Delete</button></article>`
    ).join("") || "<p>No saved memories.</p>";
    list.querySelectorAll("[data-memory-edit]").forEach((button) => {
      button.addEventListener("click", async () => {
        const memory = memories.find((item) => item.id === button.dataset.memoryEdit);
        if (!memory) return;
        const content = prompt("Edit this saved memory", memory.content);
        if (content === null) return;
        try {
          await apiRequest(`/api/memory/${encodeURIComponent(memory.id)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ content, consent: true }),
          });
          await loadMemory();
        } catch (error) { showToast(error.message, "danger"); }
      });
    });
    list.querySelectorAll("[data-memory-delete]").forEach((button) => {
      button.addEventListener("click", async () => {
        if (!confirm("Delete this saved memory permanently?")) return;
        try {
          await apiRequest(`/api/memory/${encodeURIComponent(button.dataset.memoryDelete)}`, { method: "DELETE" });
          await loadMemory();
        } catch (error) { showToast(error.message, "danger"); }
      });
    });
  } catch (error) {
    statusBox.textContent = `Memory status unavailable: ${error.message}`;
    list.textContent = "";
  }
}

$("#memory-settings-save")?.addEventListener("click", async () => {
  try {
    await apiRequest("/api/memory/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: $("#memory-enabled").checked }),
    });
    await loadMemory();
  } catch (error) { showToast(error.message, "danger"); }
});

$("#memory-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!$("#memory-consent").checked) return;
  try {
    await apiRequest("/api/memory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content: $("#memory-content").value,
        memory_type: $("#memory-type").value,
        source: "dashboard",
        consent: true,
      }),
    });
    $("#memory-content").value = "";
    $("#memory-consent").checked = false;
    await loadMemory();
  } catch (error) { showToast(error.message, "danger"); }
});

$("#memory-export")?.addEventListener("click", async () => {
  try {
    const data = await apiRequest("/api/memory/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "gorkhe-memories.json";
    link.click();
    URL.revokeObjectURL(url);
  } catch (error) { showToast(error.message, "danger"); }
});

$("#memory-import-file")?.addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  if (!confirm(`Import memories from ${file.name}? Only import data you trust.`)) {
    event.target.value = "";
    return;
  }
  try {
    const archive = JSON.parse(await file.text());
    if (!Array.isArray(archive.memories) || !archive.memories.length) {
      throw new Error("The selected JSON has no memories array.");
    }
    await apiRequest("/api/memory/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ consent: true, memories: archive.memories }),
    });
    await loadMemory();
  } catch (error) { showToast(error.message, "danger"); }
  finally { event.target.value = ""; }
});

loadFaceConfig();
loadClock();
setInterval(loadClock, 5000);
loadWeatherSettings();
loadMotorSpeed();
loadMemory();

setInterval(pollMusicState, 2000);
loadPeople();
loadVoiceStatus();
loadComponents();
setInterval(loadComponents, 5000);
loadAIConfig();
loadSoftwareInfo();
connectWS();

let currentAutomationDraft = null;
const AUTO_TEMPLATES = [
  { name: "Manual notification", trigger: { type: "manual" }, actions: [{ type: "notify", params: { message: "Manual automation completed." } }] },
  { name: "Daily notification (12:00 Kathmandu)", trigger: { type: "daily_time", at: "12:00", timezone: "Asia/Kathmandu" }, actions: [{ type: "notify", params: { message: "Your scheduled GORKHE reminder." } }] },
];

$("#auto-draft-button").addEventListener("click", async () => {
  const description = $("#auto-draft-description").value.trim();
  $("#auto-draft-preview").textContent = "Generating a notification-only draft…";
  $("#auto-draft-use").disabled = true;
  try {
    const result = await apiRequest("/api/automations/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ description }),
    });
    currentAutomationDraft = result.draft;
    $("#auto-draft-preview").textContent = JSON.stringify(result.draft, null, 2);
    $("#auto-draft-use").disabled = false;
  } catch (error) {
    currentAutomationDraft = null;
    $("#auto-draft-preview").textContent = `Draft failed: ${error.message}`;
  }
});

$("#auto-draft-use").addEventListener("click", () => {
  if (!currentAutomationDraft) return;
  $("#auto-name").value = currentAutomationDraft.name;
  $("#auto-trigger").value = JSON.stringify(currentAutomationDraft.trigger, null, 2);
  $("#auto-actions").value = JSON.stringify(currentAutomationDraft.actions, null, 2);
  showToast("Draft copied to the editor. Review it and save explicitly.");
});

let allAutomations = [];

async function loadAutomations() {
  const res = await fetch("/api/automations");
  const data = await res.json();
  allAutomations = data.automations || [];
  renderAutomations();
}

function renderAutomations() {
  const q = (document.getElementById("auto-search")?.value || "").toLowerCase();
  const f = document.getElementById("auto-filter")?.value || "all";
  const list = document.getElementById("auto-list");
  if (!list) return;
  let items = allAutomations.filter(a => a.name.toLowerCase().includes(q));
  if (f === "enabled") items = items.filter(a => a.enabled);
  if (f === "disabled") items = items.filter(a => !a.enabled);
  list.innerHTML = items.map(a => `<div class="card"><strong>${escapeHtml(a.name)}</strong> (${a.enabled ? "enabled" : "disabled"}) 
    <button data-edit="${a.id}">Edit</button>
    <button data-toggle="${a.id}">${a.enabled ? "Disable" : "Enable"}</button>
    <button data-dup="${a.id}">Duplicate</button>
    <button data-del="${a.id}">Delete</button>
    <button data-run="${a.id}">Run</button></div>`).join("") || "<p>No automations</p>";
  list.querySelectorAll("[data-del]").forEach(b => b.addEventListener("click", async () => { if (!confirm("Delete?")) return; await fetch("/api/automations/" + b.dataset.del, { method: "DELETE" }); loadAutomations(); loadHistory(); }));
  list.querySelectorAll("[data-toggle]").forEach(b => b.addEventListener("click", async () => { const a = allAutomations.find(x => x.id === b.dataset.toggle); await fetch("/api/automations/" + b.dataset.toggle + (a.enabled ? "/disable" : "/enable"), { method: "POST" }); loadAutomations(); }));
  list.querySelectorAll("[data-dup]").forEach(b => b.addEventListener("click", async () => { const a = allAutomations.find(x => x.id === b.dataset.dup); if (!a) return; await fetch("/api/automations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: a.name + " copy", trigger: a.trigger, conditions: a.conditions, actions: a.actions, cooldown_seconds: a.cooldown_seconds }) }); loadAutomations(); }));
  list.querySelectorAll("[data-edit]").forEach(b => b.addEventListener("click", async () => { const a = allAutomations.find(x => x.id === b.dataset.edit); if (!a) return; const name = prompt("Name", a.name); if (name === null) return; await fetch("/api/automations/" + a.id, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) }); loadAutomations(); }));
  list.querySelectorAll("[data-run]").forEach(b => b.addEventListener("click", async () => { await fetch("/api/automations/" + b.dataset.run + "/execute", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); loadAutomations(); loadHistory(); }));
}

async function loadHistory() {
  const res = await fetch("/api/automations/history");
  const data = await res.json();
  const el = document.getElementById("auto-history");
  if (!el) return;
  el.innerHTML = (data.history || []).map(h => `<div class="card">${escapeHtml(h.name || h.automation_id)} - ${escapeHtml(h.status)} - ${new Date(h.time * 1000).toLocaleString()} - ${escapeHtml(h.trigger || "")}</div>`).join("") || "<p>No history</p>";
}

function renderTemplates() {
  const el = document.getElementById("auto-templates");
  if (!el) return;
  el.innerHTML = AUTO_TEMPLATES.map((t, i) => `<div class="card"><strong>${escapeHtml(t.name)}</strong> <button data-tpl="${i}">Use</button></div>`).join("");
  el.querySelectorAll("[data-tpl]").forEach(b => b.addEventListener("click", async () => {
    const t = AUTO_TEMPLATES[Number(b.dataset.tpl)];
    await fetch("/api/automations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(t) });
    loadAutomations();
  }));
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("auto-form");
  if (form) form.addEventListener("submit", async (e) => {
    e.preventDefault();
    let actions = [];
    let trigger = {};
    try {
      actions = JSON.parse(document.getElementById("auto-actions").value || "[]");
      trigger = JSON.parse(document.getElementById("auto-trigger").value || '{"type":"manual"}');
    } catch { alert("Invalid trigger or actions JSON"); return; }
    if (!document.getElementById("auto-name").value.trim()) { alert("Name required"); return; }
    try {
      await apiRequest("/api/automations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: document.getElementById("auto-name").value, trigger, actions }),
      });
      loadAutomations();
    } catch (error) {
      showToast(error.message, "error");
    }
  });
  const search = document.getElementById("auto-search");
  const filter = document.getElementById("auto-filter");
  if (search) search.addEventListener("input", renderAutomations);
  if (filter) filter.addEventListener("change", renderAutomations);
  const rh = document.getElementById("auto-refresh-history");
  if (rh) rh.addEventListener("click", loadHistory);
  renderTemplates();
  loadAutomations();
  loadHistory();
  loadBackups().catch((error) => { $("#backup-status").innerText = error.message; });
  loadLogs();
  loadNotificationSettings().catch((error) => {
    $("#notification-status").textContent = `Unable to load settings: ${error.message}`;
  });
  loadPersonalitySettings().catch((error) => {
    $("#personality-status").textContent = `Unable to load settings: ${error.message}`;
  });
  setInterval(loadLogs, 10000);
});
