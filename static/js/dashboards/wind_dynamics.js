"use strict";
// =============================================================
// wind_dynamics.js — Wind & Dynamics dashboard (standalone page)
// Depends on: shared.js  |  window.FlightLabWind3D (wind3d.js)
// =============================================================

let latestState        = null;
let windAnimationFrame = 0;
let windLastDraw       = 0;
let windScene          = null;
let windSceneFailed    = false;

// ── Boot the 3-D scene as soon as the canvas is ready ────────
function initWindScene() {
  if (windScene || windSceneFailed) return;
  const canvas = $("wind-tunnel-scene");
  if (!canvas) return;
  try {
    if (!window.FlightLabWind3D) throw new Error("3D renderer not loaded");
    windScene = window.FlightLabWind3D.create(canvas);
  } catch (err) {
    console.error("Wind scene init failed:", err);
    windSceneFailed = true;
    const el = $("wind-renderer-error");
    if (el) { el.textContent = `3D view unavailable: ${err.message}`; el.classList.remove("hidden"); }
  }
}

// ── Particle / HUD update ─────────────────────────────────────
function tickWindTunnel(timestamp) {
  if (!latestState) return;
  if (!windScene) initWindScene();
  if (windScene) windScene.render(latestState, timestamp);

  const wind      = latestState.wt[latestState.wt.length - 1] || [0, 0, 0];
  const magnitude = Math.hypot(...wind);
  const direction = (Math.atan2(wind[1], wind[0]) * 180 / Math.PI + 360) % 360;
  const angle     = Math.atan2((wind[0] + wind[1]) * 0.36, wind[0] - wind[1]) * 180 / Math.PI;

  $("wind-tunnel-speed").textContent   = `${magnitude.toFixed(2)} m/s`;
  $("wind-vector").textContent         = `x ${wind[0].toFixed(2)} · y ${wind[1].toFixed(2)} · z ${wind[2].toFixed(2)}`;
  $("wind-direction").textContent      = `Wind azimuth ${direction.toFixed(0)}° · fixed +X direction`;
  $("wind-flow-arrow").style.transform = `rotate(${angle.toFixed(1)}deg)`;
}

function animateWindTunnel(timestamp) {
  windAnimationFrame = 0;
  if (document.visibilityState === "hidden") return;
  if (timestamp - windLastDraw >= 30) {       // ~33 fps
    tickWindTunnel(timestamp);
    windLastDraw = timestamp;
  }
  windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

function startWindTunnel() {
  if (!windAnimationFrame)
    windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

// ── Drag-response scatter chart ───────────────────────────────
function drawDragResponse(state) {
  const canvas = $("drag-response-chart");
  if (!canvas || canvas.clientWidth <= 0) return;
  const { context: ctx, width, height } = canvasContext(canvas);
  const speeds = state.air_speeds;
  const drags  = state.drag_magnitudes;
  if (!speeds.length || !drags.length) return;

  const pad = { left: 50, right: 18, top: 16, bottom: 40 };
  const pw = width  - pad.left - pad.right;
  const ph = height - pad.top  - pad.bottom;
  const kd      = state.drag_coefficient;
  const maxSpd  = Math.max(1, ...speeds) * 1.15;
  const maxDrg  = Math.max(1, ...drags, kd * maxSpd) * 1.15;
  const x = (v) => pad.left + v / maxSpd * pw;
  const y = (v) => pad.top  + (1 - v / maxDrg) * ph;

  ctx.font = "10px system-ui, sans-serif"; ctx.textBaseline = "middle";
  for (let t = 0; t <= 4; t++) {
    const sv = maxSpd * t / 4, dv = maxDrg * t / 4;
    ctx.strokeStyle = COLORS.grid; ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x(sv), pad.top); ctx.lineTo(x(sv), pad.top + ph);
    ctx.moveTo(pad.left, y(dv)); ctx.lineTo(pad.left + pw, y(dv));
    ctx.stroke();
    ctx.fillStyle = COLORS.muted;
    ctx.textAlign = "center"; ctx.fillText(sv.toFixed(1), x(sv), height - 24);
    ctx.textAlign = "right";  ctx.fillText(dv.toFixed(1), pad.left - 8, y(dv));
  }
  ctx.save();
  ctx.beginPath(); ctx.rect(pad.left, pad.top, pw, ph); ctx.clip();

  // model line
  ctx.strokeStyle = COLORS.amber; ctx.setLineDash([6, 5]); ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(x(0), y(0)); ctx.lineTo(x(maxSpd), y(kd * maxSpd)); ctx.stroke();
  ctx.setLineDash([]);

  // scatter
  const first = Math.max(0, speeds.length - 200);
  for (let i = first; i < speeds.length; i++) {
    const r = (i - first) / Math.max(1, speeds.length - first - 1);
    ctx.fillStyle = r > 0.82 ? "#ffb27b" : `rgba(105,174,252,${0.18 + r * 0.72})`;
    ctx.beginPath(); ctx.arc(x(speeds[i]), y(drags[i]), r > 0.82 ? 2.8 : 1.9, 0, Math.PI * 2); ctx.fill();
  }
  // current ring
  ctx.strokeStyle = "#fff2dd"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.arc(x(state.metrics.relative_air_speed), y(state.metrics.drag_acceleration), 5, 0, Math.PI * 2); ctx.stroke();
  ctx.restore();

  ctx.fillStyle = COLORS.muted; ctx.textAlign = "center";
  ctx.fillText("Air-relative speed |v − w|  (m/s)", pad.left + pw / 2, height - 8);
  ctx.save(); ctx.translate(12, pad.top + ph / 2); ctx.rotate(-Math.PI / 2);
  ctx.fillText("Drag accel  |a_drag|  (m/s²)", 0, 0);
  ctx.restore(); ctx.textAlign = "left";
}

// ── Main render (called on every poll) ───────────────────────
function renderDynamics(state) {
  latestState = state;

  $("connection-dot").className      = "status-dot ok";
  $("connection-status").textContent = `Simulator online · t = ${fixed(state.sim_t, 1)} s`;

  $("dyn-position").textContent          = vectorText(state.position);
  $("dyn-velocity").textContent          = vectorText(state.velocity);
  $("dyn-acceleration").textContent      = vectorText(state.acceleration);
  $("dyn-command").textContent           = vectorText(state.commanded_acceleration);
  $("dyn-air-velocity").textContent      = vectorText(state.relative_air_velocity);
  $("dyn-drag-acceleration").textContent = vectorText(state.drag_acceleration);
  $("dyn-compensation").textContent      = state.compensation_enabled ? "Enabled" : "Off";
  $("dyn-drag-coefficient").textContent  = fixed(state.drag_coefficient, 2);
  $("dyn-mass-limit").textContent        =
    `${fixed(state.mass_kg, 1)} kg · ${fixed(state.max_thrust_acceleration, 1)} m/s²`;

  const simTimes = state.tracking.map((r) => r[0]);

  drawChart($("dynamics-wind-chart"), [
    ...axisSeries(state.wt, COLORS.white),
    ...axisSeries(state.wn, COLORS.teal).map((s) => ({ ...s, dash: [4, 3], width: 1.4 })),
  ], { xValues: simTimes, timeAxis: true, ...historyLabels(state.wt.length, state.sim_t) });

  if (state.accels) {
    drawChart($("dynamics-accel-chart"), axisSeries(state.accels),
      { xValues: simTimes, timeAxis: true, ...historyLabels(state.accels.length, state.sim_t) });
  }

  drawDragResponse(state);
  // keep 3-D running — startWindTunnel is idempotent
  startWindTunnel();
}

function showError(err) {
  $("connection-dot").className      = "status-dot error";
  $("connection-status").textContent = `Simulator error: ${err.message}`;
}

// ── Poll loop ─────────────────────────────────────────────────
async function pollSimulator() {
  try {
    const r = await fetch("/api/state");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    renderDynamics(await r.json());
  } catch (e) { showError(e); }
  finally { window.setTimeout(pollSimulator, 100); }
}

// ── Event listeners ───────────────────────────────────────────
$("wind-camera-reset").addEventListener("click", () => { if (windScene) windScene.resetView(); });

window.addEventListener("resize", () => { if (latestState) renderDynamics(latestState); });
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "hidden") startWindTunnel();
});

// Boot: try to init scene immediately (wind3d.js loaded with defer so may be ready)
window.addEventListener("load", () => { initWindScene(); startWindTunnel(); });

// ── Start polling ─────────────────────────────────────────────
pollSimulator();
