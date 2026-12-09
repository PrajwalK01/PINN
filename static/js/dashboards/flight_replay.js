"use strict";
// =============================================================
// flight_replay.js — Flight-log replay dashboard logic
// Depends on: shared.js
// =============================================================

let replay           = null;
let replayFrame      = 0;
let replayPlaying    = false;
let replayAnimation  = 0;
let replayStartClock = 0;
let replayStartTime  = 0;

function csvVector(series, field, index) {
  return series[field] ? series[field].map((r) => r[index]) : [];
}

function renderReplayFrame() {
  if (!replay) return;
  replayFrame = Math.max(0, Math.min(replay.series.time.length - 1, replayFrame));
  const series   = replay.series;
  const position = series.pos[replayFrame];
  const velocity = series.vel[replayFrame];

  $("replay-time").textContent =
    `${fixed(series.time[replayFrame], 2)} / ${fixed(series.time[series.time.length - 1], 2)} s`;
  $("replay-seek").value = String(replayFrame);
  $("replay-altitude").innerHTML = `${fixed(position[2])}<span class="metric-unit">m</span>`;
  $("replay-speed").innerHTML    = `${fixed(Math.hypot(...velocity))}<span class="metric-unit">m/s</span>`;
  $("replay-wind").textContent   = series.true_wind
    ? vectorText(series.true_wind[replayFrame]) : "Not recorded";

  const replayStart = `${fixed(series.time[0], 1)}s`;
  const replayEnd   = `${fixed(series.time[series.time.length - 1], 1)}s`;
  const chartRange  = {
    cursor: replayFrame, cursorX: series.time[replayFrame],
    xValues: series.time, timeAxis: true,
    startLabel: replayStart, endLabel: replayEnd,
  };

  drawChart($("replay-altitude-chart"), [{
    data: csvVector(series, "pos", 2), x: series.time,
    color: COLORS.teal, width: 2, area: "rgba(81,221,189,.12)", glow: 4,
  }], chartRange);

  drawScene({ p: series.pos, waypoints: [], wp: 0 }, "replay-scene", series.pos, replayFrame);

  drawChart($("replay-velocity-chart"), axisSeries(series.vel, COLORS.blue, 1.8, series.time), chartRange);

  const windSeries = [];
  if (series.true_wind) windSeries.push(...axisSeries(series.true_wind, COLORS.teal,   1.8, series.time));
  if (series.ekf_wind)  windSeries.push(...axisSeries(series.ekf_wind,  COLORS.purple, 1.8, series.time)
    .map((s) => ({ ...s, dash: [4, 3], width: 1.3 })));
  drawChart($("replay-wind-chart"), windSeries, { ...chartRange, emptyMessage: "No wind channels recorded" });

  const accelSeries = series.accel ? axisSeries(series.accel, COLORS.amber, 1.8, series.time) : [];
  drawChart($("replay-accel-chart"), accelSeries, { ...chartRange, emptyMessage: "No acceleration channels recorded" });
}

function pauseReplay() {
  replayPlaying = false;
  if (replayAnimation) window.cancelAnimationFrame(replayAnimation);
  replayAnimation = 0;
  $("replay-play").textContent = "▶ Play";
}

function animateReplay(timestamp) {
  if (!replay || !replayPlaying) return;
  const logTime = replayStartTime + (timestamp - replayStartClock) / 1000;
  const times   = replay.series.time;
  let left = 0, right = times.length - 1;
  while (left < right) {
    const mid = Math.ceil((left + right) / 2);
    if (times[mid] <= logTime) left = mid; else right = mid - 1;
  }
  replayFrame = left;
  renderReplayFrame();
  if (replayFrame >= times.length - 1) { pauseReplay(); return; }
  replayAnimation = window.requestAnimationFrame(animateReplay);
}

function setReplay(data) {
  pauseReplay();
  replay = data; replayFrame = 0;
  $("episode-selector-wrap").classList.add("hidden");
  $("episode-select").disabled = true;
  $("episode-prompt").classList.add("hidden");
  $("replay-empty").classList.add("hidden");
  $("replay-content").classList.remove("hidden");
  $("replay-seek").max   = String(data.series.time.length - 1);
  $("replay-seek").value = "0";
  $("replay-summary").replaceChildren();
  const details = [
    `${data.format}`,
    ...(data.episode ? [`Episode ${data.episode}`] : []),
    ...Object.entries(data.metadata || {}).map(([label, value]) => `${label}: ${value}`),
    `${data.sample_count.toLocaleString()} samples`,
    `${fixed(data.duration_s, 2)} s duration`,
    `${data.displayed_samples.toLocaleString()} points plotted`,
  ];
  details.forEach((text) => {
    const badge = document.createElement("span");
    badge.className = "badge"; badge.textContent = text;
    $("replay-summary").append(badge);
  });
  renderReplayFrame();
}

async function uploadFlight(event) {
  event.preventDefault();
  const fileInput = $("replay-file");
  const errorBox  = $("upload-error");
  const button    = $("upload-button");
  errorBox.classList.add("hidden");
  if (!fileInput.files.length) {
    errorBox.textContent = "Choose a ULog, NPZ, CSV, or TLOG file first.";
    errorBox.classList.remove("hidden"); return;
  }
  button.disabled = true; button.textContent = "Loading…";
  try {
    const response = await fetch("/api/replay/upload", {
      method: "POST", body: new FormData($("upload-form")),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
    if (result.episode_options) {
      const selector = $("episode-select");
      selector.replaceChildren(...result.episode_options.map((ep) => {
        const opt = document.createElement("option");
        opt.value = ep; opt.textContent = ep; return opt;
      }));
      selector.disabled = false;
      $("episode-selector-wrap").classList.remove("hidden");
      $("episode-prompt").textContent =
        `${result.episode_options.length} episodes found (${result.total_samples.toLocaleString()} total samples). Choose one, then load it for replay.`;
      $("episode-prompt").classList.remove("hidden");
      return;
    }
    setReplay(result);
  } catch (error) {
    errorBox.textContent = error.message; errorBox.classList.remove("hidden");
  } finally {
    button.disabled = false;
    button.textContent = $("episode-selector-wrap").classList.contains("hidden")
      ? "Load flight" : "Load selected episode";
  }
}

// ── Event listeners ──────────────────────────────────────────
$("replay-file").addEventListener("change", (e) => {
  $("file-name").textContent = e.target.files.length ? e.target.files[0].name : "No file selected";
  $("episode-selector-wrap").classList.add("hidden");
  $("episode-select").disabled = true;
  $("episode-prompt").classList.add("hidden");
  $("upload-button").textContent = "Load flight";
});
$("upload-form").addEventListener("submit", uploadFlight);
$("replay-seek").addEventListener("input", (e) => {
  pauseReplay(); replayFrame = Number(e.target.value); renderReplayFrame();
});
$("replay-play").addEventListener("click", () => {
  if (!replay) return;
  if (replayPlaying) { pauseReplay(); return; }
  if (replayFrame >= replay.series.time.length - 1) replayFrame = 0;
  replayPlaying    = true;
  replayStartClock = performance.now();
  replayStartTime  = replay.series.time[replayFrame];
  $("replay-play").textContent = "Ⅱ Pause";
  replayAnimation  = window.requestAnimationFrame(animateReplay);
});

window.addEventListener("resize", () => { if (replay) renderReplayFrame(); });

// Export for nav switching
window._getReplay = () => replay;
