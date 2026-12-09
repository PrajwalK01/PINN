"use strict";
// =============================================================
// px4_telemetry.js — PX4 MAVLink telemetry dashboard logic
// Depends on: shared.js  |  window.FlightLabWind3D (wind3d.js)
// =============================================================

let latestPx4State  = null;
let px4Scene        = null;
let px4SceneFailed  = false;
let px4AnimationFrame = 0;

// ── 3-D scene ────────────────────────────────────────────────
function animatePx4Scene(timestamp) {
  px4AnimationFrame = 0;
  if (!latestPx4State || document.visibilityState === "hidden" || px4SceneFailed) return;
  if (!px4Scene) {
    try {
      if (!window.FlightLabWind3D) throw new Error("3D renderer did not load");
      px4Scene = window.FlightLabWind3D.createTelemetry($("px4-flight-scene"));
    } catch (error) {
      console.error("PX4 3D renderer failed", error);
      px4SceneFailed = true;
      $("px4-scene-error").textContent = `3D view unavailable: ${error.message}`;
      $("px4-scene-error").classList.remove("hidden");
      $("px4-scene-status").textContent = "3D renderer unavailable";
      return;
    }
  }
  try {
    px4Scene.render(latestPx4State, timestamp);
  } catch (error) {
    console.error("PX4 3D render error", error);
    px4SceneFailed = true;
    $("px4-scene-error").textContent = `3D view error: ${error.message}`;
    $("px4-scene-error").classList.remove("hidden");
    $("px4-scene-status").textContent = "3D renderer error";
    return;
  }
  px4AnimationFrame = window.requestAnimationFrame(animatePx4Scene);
}

function startPx4Scene() {
  if (!px4AnimationFrame && !px4SceneFailed)
    px4AnimationFrame = window.requestAnimationFrame(animatePx4Scene);
}

function stopPx4Scene() {
  if (px4AnimationFrame) window.cancelAnimationFrame(px4AnimationFrame);
  px4AnimationFrame = 0;
}

// ── History charts ────────────────────────────────────────────
function renderPx4History(history, state) {
  const position = history.position  || { time: [], values: [] };
  const velocity = history.velocity  || { time: [], values: [] };
  const attitude = history.attitude_deg || { time: [], values: [] };
  const wind     = history.wind      || { time: [], values: [] };

  if (position.values.length) {
    const first   = position.values[0];
    const latest  = position.values[position.values.length - 1];
    const disp    = Math.hypot(latest[0] - first[0], latest[1] - first[1], latest[2] - first[2]);
    $("px4-track-position").textContent    = `${vectorText(latest)} m`;
    $("px4-track-displacement").textContent= `${fixed(disp)} m`;
    $("px4-track-samples").textContent     = String(position.values.length);
    $("px4-track-motion").className =
      `px4-track-motion${state.armed === true ? " armed" : ""}${state.connected ? "" : " stale"}`;
    $("px4-track-motion").textContent = state.connected
      ? (state.armed === true ? "ARMED · LIVE TELEMETRY"
        : state.armed === false ? "DISARMED · LIVE TELEMETRY" : "LIVE TELEMETRY")
      : state.listening ? "STALE · LAST TELEMETRY" : "LAST TELEMETRY";
    $("px4-scene-status").textContent = state.connected
      ? `LIVE · ${position.values.length} position samples · model follows PX4 attitude`
      : state.listening
        ? `STALE · ${position.values.length} saved samples · waiting for PX4 heartbeat`
        : `LAST RECEIVED · ${position.values.length} saved samples`;
  } else {
    $("px4-track-position").textContent     = "Waiting for PX4";
    $("px4-track-displacement").textContent = "—";
    $("px4-track-samples").textContent      = "0";
    $("px4-track-motion").textContent       = "Waiting for position";
    $("px4-scene-status").textContent       = state.connected
      ? "Heartbeat received · waiting for local position"
      : "Waiting for PX4 telemetry";
  }

  const warning = $("px4-telemetry-warning");
  const latestAtt = attitude.values[attitude.values.length - 1];
  if (state.armed === false && latestAtt &&
      (Math.abs(latestAtt[0]) > 30 || Math.abs(latestAtt[1]) > 30)) {
    const src = state.connected ? "PX4 reports" : "Last received PX4 telemetry reported";
    warning.textContent =
      `${src} a large tilt while disarmed (roll ${fixed(latestAtt[0],1)}°, pitch ${fixed(latestAtt[1],1)}°). Check the Gazebo pose and estimator before interpreting the track.`;
    warning.classList.remove("hidden");
  } else {
    warning.textContent = ""; warning.classList.add("hidden");
  }

  drawChart($("px4-altitude-chart"), [{
    data: position.values.map((s) => s[2]), x: position.time,
    color: COLORS.teal, width: 2,
  }], { timeAxis: true, emptyMessage: "Waiting for PX4 position telemetry" });

  drawChart($("px4-velocity-chart"), axisSeries(velocity.values, COLORS.blue, 1.8, velocity.time),
    { timeAxis: true, emptyMessage: "Waiting for PX4 velocity telemetry" });
  drawChart($("px4-attitude-chart"), axisSeries(attitude.values, COLORS.blue, 1.8, attitude.time),
    { timeAxis: true, emptyMessage: "Waiting for PX4 attitude telemetry" });
  drawChart($("px4-wind-chart"),     axisSeries(wind.values,     COLORS.blue, 1.8, wind.time),
    { timeAxis: true, emptyMessage: "PX4 has not reported WIND_COV" });
}

function renderPx4(state) {
  latestPx4State = state;
  const dot = $("px4-status-dot");
  dot.className = `status-dot${state.connected ? " ok" : state.error ? " error" : ""}`;
  $("px4-status").textContent   = state.status;
  $("px4-connect").disabled     = state.listening;
  $("px4-disconnect").disabled  = !state.listening;
  $("px4-udp-host").disabled    = state.listening;
  $("px4-udp-port").disabled    = state.listening;
  if (state.host) $("px4-udp-host").value = state.host;
  if (state.port) $("px4-udp-port").value = String(state.port);
  $("px4-autopilot").textContent  = state.autopilot  || "—";
  $("px4-mode").textContent       = state.mode       || "—";
  $("px4-armed").textContent      = state.armed === null ? "—" : state.armed ? "Armed" : "Disarmed";
  $("px4-system-id").textContent  = state.system_id  ?? "—";
  $("px4-position").textContent   = state.position   ? vectorText(state.position)   : "Not received";
  $("px4-velocity").textContent   = state.velocity   ? vectorText(state.velocity)   : "Not received";
  $("px4-attitude").textContent   = state.attitude_deg ? vectorText(state.attitude_deg) : "Not received";
  $("px4-wind").textContent       = state.wind       ? vectorText(state.wind)       : "Not reported";
  renderPx4History(state.history || {}, state);
  startPx4Scene();   // always start on standalone page
  const errorBox = $("px4-error");
  if (state.error) {
    errorBox.textContent = state.error; errorBox.classList.remove("hidden");
  } else {
    errorBox.classList.add("hidden");
  }
}

async function pollPx4() {
  try {
    const response = await fetch("/api/px4/state");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    renderPx4(await response.json());
  } catch (error) {
    $("px4-status-dot").className = "status-dot error";
    $("px4-status").textContent   = `Telemetry status error: ${error.message}`;
  } finally {
    window.setTimeout(pollPx4, 1000);
  }
}

async function connectPx4() {
  $("px4-error").classList.add("hidden");
  try {
    const response = await fetch("/api/px4/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        host: $("px4-udp-host").value.trim(),
        port: Number($("px4-udp-port").value),
      }),
    });
    const state = await response.json();
    if (!response.ok) throw new Error(state.error || `HTTP ${response.status}`);
    renderPx4(state);
  } catch (error) {
    $("px4-error").textContent = error.message;
    $("px4-error").classList.remove("hidden");
  }
}

async function disconnectPx4() {
  try {
    const response = await fetch("/api/px4/disconnect", { method: "POST" });
    const state    = await response.json();
    if (!response.ok) throw new Error(state.error || `HTTP ${response.status}`);
    renderPx4(state);
  } catch (error) {
    $("px4-error").textContent = error.message;
    $("px4-error").classList.remove("hidden");
  }
}

$("px4-connect").addEventListener("click",    connectPx4);
$("px4-disconnect").addEventListener("click", disconnectPx4);
$("px4-camera-reset").addEventListener("click", () => { if (px4Scene) px4Scene.resetView(); });

window.addEventListener("resize", () => {
  if (latestPx4State) renderPx4History(latestPx4State.history || {}, latestPx4State);
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") stopPx4Scene();
  else startPx4Scene();
});

// Export for nav switching
window.startPx4Scene = startPx4Scene;
window.stopPx4Scene  = stopPx4Scene;

pollPx4();
