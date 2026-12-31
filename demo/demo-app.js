const state = {
  fixture: null,
  mock: null,
  sendMode: "message",
  rules: [
    { trigger: "!status", reply: "Home Assistant is healthy (all sensors online).", enabled: true },
    { trigger: "!wifi", reply: "Guest Wi-Fi expires in 2 hours.", enabled: true },
    { trigger: "!help", reply: "Available commands: !status, !wifi, !energy", enabled: true },
    { trigger: "!energy", reply: "Solar output: 4.2 kW · Grid draw: 0.0 kW", enabled: false },
  ],
  logs: [
    { event: "webhook.message_received", detail: "Smart Home Alerts → /status", time: "00:18:22" },
    { event: "service.send_message", detail: "Family Home Group ← Front door lock confirmed", time: "00:15:00" },
    { event: "moderation.spam_blocked", detail: "Neighborhood Watch (link filter triggered)", time: "00:09:44" },
  ],
  panelMounted: false,
};

const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nowTime = () => new Date().toTimeString().slice(0, 8);
const pingApi = (path, body) => fetch(`/api/demo/whatsapp/${path}`, { method: "POST", body: JSON.stringify(body || {}) }).catch(() => {});
const notify = (msg) => {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 2200);
};

function resolveTheme() {
  try {
    const stored = localStorage.getItem("faserf-theme") || localStorage.getItem("faserf-demo-theme");
    if (stored === "dark" || stored === "light") return stored;
  } catch {}
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function setTheme(next, persist = true) {
  const theme = next === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-faserf-theme", theme);
  document.documentElement.setAttribute("data-faserf-theme", theme);
  $("#theme-toggle").textContent = `Theme: ${theme === "dark" ? "Dark" : "Light"}`;
  if (persist) {
    try {
      localStorage.setItem("faserf-theme", theme);
      localStorage.setItem("faserf-demo-theme", theme);
    } catch {}
  }
}

function addLog(event, detail) {
  state.logs.unshift({ event, detail, time: nowTime() });
  if (state.logs.length > 20) state.logs.pop();
}

function renderControl() {
  const st = state.mock.hass.states;
  const conn = st["binary_sensor.whatsapp_connection"]?.state === "on";
  const sent = st["sensor.whatsapp_sent"]?.state || "0";
  const recv = st["sensor.whatsapp_received"]?.state || "0";
  const warns = st["sensor.whatsapp_moderation_warnings"]?.state || "0";
  const captchas = st["sensor.whatsapp_pending_captchas"]?.state || "0";
  const modSwitches = [
    { id: "switch.whatsapp_moderation_master", label: "Global Moderation Engine" },
    { id: "switch.whatsapp_auto_responder", label: "Auto-Responder Rules" },
    { id: "switch.whatsapp_telegram_bridge", label: "Telegram Bridge Sync" },
  ];

  $("#tab-control").innerHTML = `
    <div class="kpis">
      <div class="kpi"><div class="kpi-lbl">Gateway Status</div><div class="kpi-val">${conn ? "Connected" : "Reconnecting"}</div><div class="kpi-sub">+49 151 0000 0001 · Baileys</div></div>
      <div class="kpi"><div class="kpi-lbl">Messages Sent</div><div class="kpi-val">${esc(sent)}</div><div class="kpi-sub">Received: ${esc(recv)}</div></div>
      <div class="kpi"><div class="kpi-lbl">Moderation Warnings</div><div class="kpi-val">${esc(warns)}</div><div class="kpi-sub">Pending captchas: ${esc(captchas)}</div></div>
      <div class="kpi"><div class="kpi-lbl">Active Chats</div><div class="kpi-val">${esc(st["sensor.whatsapp_chats"]?.state || "0")}</div><div class="kpi-sub">3 managed groups</div></div>
    </div>
    <div class="grid">
      <article class="card">
        <div class="card-hdr"><div><h2>Interactive Test Sender</h2><p class="muted">Simulates <code>send_message</code>, <code>send_buttons</code>, and <code>send_poll</code>.</p></div><span class="pill ${conn ? "ok" : "warn"}">${conn ? "Ready" : "Queued"}</span></div>
        <div class="row" style="margin-bottom:10px">
          ${["message", "buttons", "poll"].map((m) => `<button class="btn sm mode-btn ${state.sendMode === m ? "primary" : ""}" data-mode="${esc(m)}" type="button">${esc(m[0].toUpperCase() + m.slice(1))}</button>`).join("")}
        </div>
        <form id="send-form">
          <label class="fld">Target Chat<select name="target"><option>Family Home Group</option><option>Home Lab Ops</option><option>+49 151 0000 0042</option></select></label>
          <label class="fld">${state.sendMode === "poll" ? "Poll Question" : "Message Text"}<textarea name="body" rows="2" required>${state.sendMode === "poll" ? "Dinner tonight?" : "Home Assistant alert: front gate opened."}</textarea></label>
          ${state.sendMode === "buttons" ? `<label class="fld">Buttons (comma-separated)<input name="extra" type="text" value="Acknowledge, Snooze 30m, View Camera" /></label>` : ""}
          ${state.sendMode === "poll" ? `<label class="fld">Options (comma-separated)<input name="extra" type="text" value="Pizza, Pasta, Salad" /></label>` : ""}
          <button class="btn primary" type="submit">Dispatch Test ${esc(state.sendMode)}</button>
        </form>
      </article>
      <article class="card">
        <div class="card-hdr"><div><h2>Moderation &amp; Switches</h2><p class="muted">Toggle real HA switch entities via mock service calls.</p></div></div>
        <div class="list">
          ${modSwitches.map((sw) => {
            const on = st[sw.id]?.state === "on";
            return `<div class="list-item"><div><strong>${esc(sw.label)}</strong><div class="muted"><code>${esc(sw.id)}</code></div></div><button class="btn sm sw-btn ${on ? "danger" : "primary"}" data-id="${esc(sw.id)}" type="button">${on ? "Disable" : "Enable"}</button></div>`;
          }).join("")}
        </div>
      </article>
    </div>
    <div class="grid">
      <article class="card">
        <div class="card-hdr"><div><h3>Auto-Responder Rules</h3><p class="muted">Toggle keyword triggers in the sandbox.</p></div></div>
        <div class="list">${state.rules.map((r, i) => `<div class="list-item"><div><code>${esc(r.trigger)}</code> <span class="muted">${esc(r.reply)}</span></div><button class="btn sm rule-btn ${r.enabled ? "primary" : ""}" data-i="${i}" type="button">${r.enabled ? "ON" : "OFF"}</button></div>`).join("")}</div>
      </article>
      <article class="card">
        <div class="card-hdr"><div><h3>Live Event &amp; Webhook Stream</h3><p class="muted">Recent simulated HA bus events &amp; service calls.</p></div></div>
        <div class="log-list">${state.logs.map((l) => `<div class="log-item"><span><strong>${esc(l.event)}</strong> — ${esc(l.detail)}</span><span class="muted">${esc(l.time)}</span></div>`).join("")}</div>
      </article>
    </div>`;

  document.querySelectorAll(".mode-btn").forEach((b) => { b.onclick = () => { state.sendMode = b.dataset.mode; renderControl(); }; });
  $("#send-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const svc = state.sendMode === "message" ? "send_message" : state.sendMode === "buttons" ? "send_buttons" : "send_poll";
    const payload = { target: fd.get("target"), body: fd.get("body"), extra: fd.get("extra") || "" };
    await state.mock.hass.callService("whatsapp", svc, payload);
    const sentObj = state.mock.hass.states["sensor.whatsapp_sent"];
    if (sentObj) sentObj.state = String((Number(sentObj.state) || 0) + 1);
    addLog(`service.${svc}`, `${payload.target} ← ${String(payload.body).slice(0, 48)}`);
    pingApi(svc, payload);
    notify(`Dispatched whatsapp.${svc}`);
    renderControl();
  };
  document.querySelectorAll(".sw-btn").forEach((b) => {
    b.onclick = async () => {
      await state.mock.hass.callService("switch", "toggle", { entity_id: b.dataset.id });
      const next = state.mock.hass.states[b.dataset.id].state;
      addLog("switch.toggle", `${b.dataset.id} → ${next}`);
      pingApi("switch_toggle", { entity_id: b.dataset.id, state: next });
      renderControl();
    };
  });
  document.querySelectorAll(".rule-btn").forEach((b) => {
    b.onclick = () => {
      const r = state.rules[Number(b.dataset.i)];
      r.enabled = !r.enabled;
      addLog("autoresponder.rule", `${r.trigger} → ${r.enabled ? "enabled" : "disabled"}`);
      pingApi("rule_toggle", r);
      renderControl();
    };
  });
}

async function mountPanel() {
  if (state.panelMounted) return;
  state.panelMounted = true;
  await import("./bundle/whatsapp-panel.js");
  const el = document.createElement("whatsapp-panel");
  el.hass = state.mock.hass;
  el.narrow = window.innerWidth < 768;
  el.route = { path: "/", prefix: "/" };
  $("#ha-panel-mount").appendChild(el);
}

function showTab(id) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === id)));
  $("#tab-control").classList.toggle("hidden", id !== "control");
  $("#tab-panel").classList.toggle("hidden", id !== "panel");
  if (id === "control") renderControl();
  if (id === "panel") void mountPanel();
}

async function boot() {
  state.fixture = await (await fetch("./demo-data.json")).json();
  state.mock = window.FaserfHaMockRuntime.createBrowserMockHass(state.fixture);
  setTheme(resolveTheme(), false);
  window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", (ev) => {
    let saved = null;
    try { saved = localStorage.getItem("faserf-theme") || localStorage.getItem("faserf-demo-theme"); } catch {}
    if (!saved) setTheme(ev.matches ? "dark" : "light", false);
  });
  $("#theme-toggle").onclick = () => setTheme(document.documentElement.getAttribute("data-faserf-theme") === "dark" ? "light" : "dark");
  $("#scenario-select").onchange = (e) => { state.mock.applyScenario(e.target.value); addLog("scenario.applied", e.target.value); pingApi("scenario", { id: e.target.value }); showTab("control"); };
  document.querySelectorAll(".tab-btn").forEach((b) => { b.onclick = () => showTab(b.dataset.tab); });
  window.__FASERF_DEMO_RESET__ = () => { state.mock.reset(); addLog("demo.reset", "Restored initial fixture"); showTab("control"); };
  showTab("control");
}
boot();
