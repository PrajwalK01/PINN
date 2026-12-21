"use strict";
// =============================================================
// live_simulator.js — Live simulation dashboard (standalone page)
// Depends on: shared.js
// =============================================================

let latestState = null;

// ── Attitude indicator ───────────────────────────────────────
function drawAttitude(state) {
  const canvas = $("attitude-indicator");
  if (!canvas) return;
  const { context: ctx, width, height } = canvasContext(canvas);
  const [roll, pitch, yaw] = state.attitude_deg;
  const radius  = Math.max(12, Math.min(width * 0.25, height * 0.39));
  const centerX = width  / 2;
  const centerY = height / 2;

  ctx.save();
  ctx.beginPath(); ctx.arc(centerX, centerY, radius, 0, Math.PI * 2); ctx.clip();
  ctx.translate(
    centerX,
    centerY + Math.max(-radius * 0.65, Math.min(radius * 0.65, pitch * radius / 45))
  );
  ctx.rotate(-roll * Math.PI / 180);
  ctx.fillStyle = "#245271"; ctx.fillRect(-width, -height * 2, width * 2, height * 2);
  ctx.fillStyle = "#704c36"; ctx.fillRect(-width, 0, width * 2, height * 2);
  ctx.strokeStyle = COLORS.white; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(-width, 0); ctx.lineTo(width, 0); ctx.stroke();
  ctx.restore();

  ctx.strokeStyle = "#d6e5f2"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(centerX, centerY, radius, 0, Math.PI * 2); ctx.stroke();
  ctx.strokeStyle = "rgba(237,243,250,.55)";
  ctx.beginPath();
  ctx.moveTo(centerX - radius * 0.55, centerY); ctx.lineTo(centerX - radius * 0.22, centerY);
  ctx.moveTo(centerX + radius * 0.22, centerY); ctx.lineTo(centerX + radius * 0.55, centerY);
  ctx.moveTo(centerX, centerY - radius * 0.25); ctx.lineTo(centerX, centerY + radius * 0.25);
  ctx.stroke();
  ctx.fillStyle = COLORS.amber;
  ctx.beginPath(); ctx.arc(centerX, centerY, 3, 0, Math.PI * 2); ctx.fill();

  const attVal = $("attitude-values");
  if (attVal) attVal.textContent =
    `Roll ${fixed(roll, 1)}° · Pitch ${fixed(pitch, 1)}° · Heading ${fixed(yaw, 1)}°`;
}

// ── Main render ──────────────────────────────────────────────
function renderLive(state) {
  latestState = state;

  $("connection-dot").className      = "status-dot ok";
  $("connection-status").textContent = `Simulator online · t = ${fixed(state.sim_t, 1)} s`;

  $("metric-time").innerHTML     = `${fixed(state.sim_t, 1)}<span class="metric-unit">s</span>`;
  $("metric-wind").innerHTML     = `${fixed(state.metrics.wind_mag)}<span class="metric-unit">m/s</span>`;
  $("metric-rmse").innerHTML     = `${fixed(state.metrics.filtered_rmse)}<span class="metric-unit">m/s</span>`;
  $("metric-observer-rmse").textContent = `${fixed(state.metrics.obs_rmse)} m/s`;
  $("metric-distance").innerHTML = `${fixed(state.metrics.dist)}<span class="metric-unit">m</span>`;
  $("metric-altitude").innerHTML = `${fixed(state.position[2])}<span class="metric-unit">m</span>`;
  
  // Update Estimator Mode metric
  const modeEl = $("metric-mode");
  if (modeEl) {
    modeEl.textContent = state.use_pinn ? "PINN" : "Classical";
    modeEl.style.color = state.use_pinn ? "#8BC34A" : "var(--text-muted)";
  }
  
  $("metric-speed").textContent  = `${fixed(state.metrics.speed)} m/s`;
  $("metric-position").textContent = `${fixed(state.position[0])} / ${fixed(state.position[1])} m`;
  $("metric-controller").textContent = state.compensation_enabled ? "Wind compensated" : "Nominal";
  
  // Update latency metric
  const latencyEl = $("metric-latency");
  if (latencyEl && state.metrics.pinn_latency_ms !== undefined) {
    const latency = state.metrics.pinn_latency_ms;
    const latencyColor = latency < 10 ? "#8BC34A" : "#FFC107";  // Green or Yellow
    latencyEl.innerHTML = `<span style="color: ${latencyColor}">${fixed(latency, 2)} ms</span>`;
  } else if (latencyEl) {
    latencyEl.textContent = "—";
  }
  
  $("wind-compensation").checked = state.compensation_enabled;
  
  // Update turbulence controls
  $("use-turbulence").checked = state.turbulence_enabled || false;
  $("turbulence-type").value = state.turbulence_type || "dryden";
  
  // Update PINN toggle if available
  const pinnToggle = $("use-pinn");
  if (pinnToggle) {
    pinnToggle.checked = state.use_pinn || false;
    pinnToggle.disabled = !state.pinn_available;
  }

  if (document.activeElement !== $("drone-mass")) {
    $("drone-mass").value = String(state.mass_kg);
    $("drone-mass-value").textContent = `${fixed(state.mass_kg, 1)} kg`;
  }

  drawAttitude(state);

  const simTimes    = state.tracking.map((r) => r[0]);
  const histCount   = state.wt.length;
  const windStart   = Math.max(0, histCount - 150);

  // Update wind chart with correct colors
  drawChart($("live-wind-chart"), [
    { data: state.wt.slice(windStart).map((r) => r[0]),  color: "white", width: 1.7 },  // true wind
    { data: state.wo.slice(windStart).map((r) => r[0]),  color: "#69aefc",  width: 1.3 },  // PINN estimate (blue)
    { data: state.wn.slice(windStart).map((r) => r[0]),  color: "#8BC34A",  width: 2,      // filtered (green)
      area: "rgba(139,195,74,.13)", glow: 5, markEnd: true },
  ], { xValues: simTimes.slice(windStart), timeAxis: true,
       ...historyLabels(state.wt.slice(windStart).length, state.sim_t) });

  drawScene(state);

  // Update altitude chart with purple
  drawChart($("live-altitude-chart"), [
    { data: state.altitudes, color: "#b69aff", width: 2, area: "rgba(182,154,255,.12)", glow: 4 },  // altitude (purple)
    { data: state.altitudes.map(() => 5), color: "#ffbf69", dash: [4, 4], width: 1.2 },  // target (amber)
  ], { low: 0, high: 7, xValues: simTimes, timeAxis: true,
       ...historyLabels(state.altitudes.length, state.sim_t) });

  // Update tracking chart with amber and green
  drawChart($("live-tracking-chart"), [
    { data: state.tracking.map((r) => r[1]), color: "#ffbf69", width: 1.8, glow: 3, markEnd: true },  // distance (amber)
    { data: state.tracking.map((r) => r[2]), color: "#8BC34A",  width: 1.5 },  // vertical error (green)
  ], { low: 0, xValues: simTimes, timeAxis: true,
       ...historyLabels(state.tracking.length, state.sim_t) });

  // Update attitude chart with blue and green
  drawChart($("attitude-chart"), [
    { data: state.attitudes.map((r) => r[0]), color: "#69aefc", width: 1.8 },  // roll (blue)
    { data: state.attitudes.map((r) => r[1]), color: "#8BC34A", width: 1.8 },  // pitch (green)
  ], { xValues: simTimes, timeAxis: true,
       ...historyLabels(state.attitudes.length, state.sim_t) });
}

function showConnectionError(error) {
  $("connection-dot").className      = "status-dot error";
  $("connection-status").textContent = `Simulator connection error: ${error.message}`;
}

// ── Poll loop ────────────────────────────────────────────────
async function pollSimulator() {
  try {
    const response = await fetch("/api/state");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    renderLive(await response.json());
  } catch (error) {
    showConnectionError(error);
  } finally {
    window.setTimeout(pollSimulator, 100);
  }
}

// ── Control sender ───────────────────────────────────────────
async function sendControl(payload) {
  const errorBox = $("control-error");
  errorBox.classList.add("hidden");
  try {
    const response = await fetch("/api/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.classList.remove("hidden");
  }
}

// ── Event listeners ──────────────────────────────────────────
$("wind-strength").addEventListener("input",  (e) => {
  $("wind-strength-value").textContent = `${e.target.value} m/s`;
});
$("wind-strength").addEventListener("change", (e) => sendControl({ wind_speed: Number(e.target.value) }));

$("drone-mass").addEventListener("input",  (e) => {
  $("drone-mass-value").textContent = `${Number(e.target.value).toFixed(1)} kg`;
});
$("drone-mass").addEventListener("change", (e) => sendControl({ mass_kg: Number(e.target.value) }));

$("wind-compensation").addEventListener("change", (e) => sendControl({ comp: e.target.checked }));

// Turbulence controls
$("use-turbulence").addEventListener("change", (e) => sendControl({ use_turbulence: e.target.checked }));
$("turbulence-type").addEventListener("change", (e) => sendControl({ turbulence_type: e.target.value }));

// PINN toggle handler
const pinnToggle = $("use-pinn");
if (pinnToggle) {
  pinnToggle.addEventListener("change", (e) => sendControl({ use_pinn: e.target.checked }));
}

$("gust-button").addEventListener("click",  () => sendControl({ gust: true }));
$("reset-button").addEventListener("click", () => sendControl({ reset: true }));

// CSV export handler
const exportBtn = $("export-errors-btn");
if (exportBtn) {
  exportBtn.addEventListener("click", async () => {
    try {
      const response = await fetch("/api/errors/export");
      if (!response.ok) throw new Error("No error data available");
      
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `wind_errors_${new Date().toISOString().slice(0,19).replace(/:/g,"-")}.csv`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      alert(`Export failed: ${error.message}`);
    }
  });
}

window.addEventListener("resize", () => { if (latestState) renderLive(latestState); });

// ── Start ────────────────────────────────────────────────────
pollSimulator();
