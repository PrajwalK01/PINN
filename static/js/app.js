"use strict";

const $ = (id) => document.getElementById(id);
const COLORS = {
  blue: "#69aefc",
  teal: "#51ddbd",
  amber: "#ffbf69",
  red: "#ff7185",
  purple: "#b69aff",
  white: "#edf3fa",
  grid: "#26364a",
  muted: "#91a1b5"
};
const AXES = ["x", "y", "z"];
let latestState = null;
let replay = null;
let replayFrame = 0;
let replayPlaying = false;
let replayAnimation = 0;
let replayStartClock = 0;
let replayStartTime = 0;
let windAnimationFrame = 0;
let windLastDraw = 0;
let windScene = null;
let windSceneFailed = false;
let latestPx4State = null;
let px4Scene = null;
let px4SceneFailed = false;
let px4AnimationFrame = 0;

function canvasContext(canvas) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(1, canvas.clientWidth);
  const height = Math.max(1, canvas.clientHeight);
  const pixelWidth = Math.round(width * ratio);
  const pixelHeight = Math.round(height * ratio);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  return { context, width, height };
}

function drawChart(canvas, series, options = {}) {
  const { context: ctx, width, height } = canvasContext(canvas);
  const pad = { left: 44, right: 9, top: 10, bottom: options.timeAxis ? 26 : 20 };
  const plotWidth = width - pad.left - pad.right;
  const plotHeight = height - pad.top - pad.bottom;
  const values = series.flatMap((item) => item.data.filter(Number.isFinite));
  if (plotWidth <= 0 || plotHeight <= 0) return;
  if (!values.length) {
    ctx.fillStyle = COLORS.muted;
    ctx.font = "12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(options.emptyMessage || "No recorded data for this channel", width / 2, height / 2);
    ctx.textAlign = "left";
    return;
  }

  const sampleX = (item, index) => {
    const source = item.x || options.xValues;
    return source ? source[index] : index;
  };
  const xValues = series.flatMap((item) =>
    item.data.flatMap((value, index) => {
      const xValue = sampleX(item, index);
      return Number.isFinite(value) && Number.isFinite(xValue) ? [xValue] : [];
    })
  );
  if (!xValues.length) return;
  let xLow = options.xMin ?? Math.min(...xValues);
  let xHigh = options.xMax ?? Math.max(...xValues);
  if (xHigh - xLow < 1e-8) {
    xLow -= 0.5;
    xHigh += 0.5;
  }
  const x = (value) => pad.left + (value - xLow) / (xHigh - xLow) * plotWidth;

  let low = options.low ?? Math.min(...values);
  let high = options.high ?? Math.max(...values);
  if (high - low < 1e-8) {
    if (options.high == null) high += 0.5;
    if (options.low == null) low -= 0.5;
    if (high - low < 1e-8) {
      high += 0.5;
      low -= 0.5;
    }
  } else {
    const margin = (high - low) * 0.08;
    if (options.low == null) low -= margin;
    if (options.high == null) high += margin;
  }
  const y = (value) => pad.top + (high - value) / (high - low) * plotHeight;
  const maxLength = Math.max(...series.map((item) => item.data.length));

  ctx.font = "10px system-ui, sans-serif";
  ctx.textBaseline = "middle";
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = high - (high - low) * tick / 4;
    const py = pad.top + plotHeight * tick / 4;
    ctx.strokeStyle = COLORS.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, py);
    ctx.lineTo(width - pad.right, py);
    ctx.stroke();
    ctx.fillStyle = COLORS.muted;
    ctx.fillText(value.toFixed(1), 2, py);
  }

  if (options.timeAxis) {
    for (let tick = 0; tick <= 4; tick += 1) {
      const time = xLow + (xHigh - xLow) * tick / 4;
      const px = x(time);
      ctx.strokeStyle = COLORS.grid;
      ctx.beginPath();
      ctx.moveTo(px, pad.top);
      ctx.lineTo(px, pad.top + plotHeight);
      ctx.stroke();
      ctx.fillStyle = COLORS.muted;
      ctx.textAlign = tick === 0 ? "left" : tick === 4 ? "right" : "center";
      ctx.fillText(`${time.toFixed(1)} s`, px, height - 7);
    }
    ctx.textAlign = "left";
  }

  for (const item of series) {
    const points = item.data.reduce((result, value, index) => {
      const xValue = sampleX(item, index);
      if (Number.isFinite(value) && Number.isFinite(xValue)) {
        result.push({
          x: x(xValue),
          y: y(value)
        });
      }
      return result;
    }, []);
    if (!points.length) continue;

    const trace = (closeAtBaseline = false) => {
      ctx.beginPath();
      ctx.moveTo(points[0].x, points[0].y);
      for (let index = 1; index < points.length; index += 1) {
        ctx.lineTo(points[index].x, points[index].y);
      }
      if (closeAtBaseline) {
        const baseline = Math.max(pad.top, Math.min(pad.top + plotHeight, y(0)));
        ctx.lineTo(points[points.length - 1].x, baseline);
        ctx.lineTo(points[0].x, baseline);
        ctx.closePath();
      }
    };

      ctx.save();
      ctx.beginPath();
      ctx.rect(pad.left, pad.top, plotWidth, plotHeight);
      ctx.clip();
    if (item.area) {
      trace(true);
      const fill = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotHeight);
      fill.addColorStop(0, item.area);
      fill.addColorStop(1, "rgba(9, 15, 24, 0)");
      ctx.fillStyle = fill;
      ctx.fill();
    }

    trace();
    const stroke = ctx.createLinearGradient(pad.left, 0, width - pad.right, 0);
    stroke.addColorStop(0, item.color);
    stroke.addColorStop(1, item.endColor || item.color);
    ctx.strokeStyle = stroke;
    ctx.lineWidth = item.width || 1.7;
    ctx.setLineDash(item.dash || []);
    ctx.shadowColor = item.glow ? item.color : "transparent";
    ctx.shadowBlur = item.glow || 0;
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.setLineDash([]);

    if (item.markEnd && points.length > 1) {
      const endpoint = points[points.length - 1];
      ctx.fillStyle = item.endColor || item.color;
      ctx.beginPath();
      ctx.arc(endpoint.x, endpoint.y, 3.2, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  if (options.cursor != null && maxLength > 1) {
    const px = options.cursorX != null
      ? x(options.cursorX)
      : pad.left + plotWidth * options.cursor / (maxLength - 1);
    ctx.strokeStyle = COLORS.white;
    ctx.globalAlpha = 0.7;
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(px, pad.top);
    ctx.lineTo(px, pad.top + plotHeight);
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);
  }
  ctx.fillStyle = COLORS.muted;
  ctx.font = "9px system-ui, sans-serif";
  if (!options.timeAxis) {
    ctx.textAlign = "left";
    ctx.fillText(options.startLabel || "HISTORY", pad.left, height - 6);
    ctx.textAlign = "right";
    ctx.fillText(options.endLabel || "NOW", width - pad.right, height - 6);
  }
  ctx.textAlign = "left";
}

function drawScene(state, canvasId = "flight-scene", fullPath = state.p, pathIndex = fullPath.length - 1) {
  const { context: ctx, width, height } = canvasContext($(canvasId));
  const waypoints = state.waypoints || [];
  const boundsPoints = [...fullPath, ...waypoints];
  if (!boundsPoints.length) return;
  const bounds = [0, 1, 2].map((axis) => ({
    min: Math.min(...boundsPoints.map((point) => point[axis])),
    max: Math.max(...boundsPoints.map((point) => point[axis]))
  }));
  const margin = Math.max(1, (bounds[0].max - bounds[0].min) * 0.12,
    (bounds[1].max - bounds[1].min) * 0.12);
  bounds[0].min -= margin;
  bounds[0].max += margin;
  bounds[1].min -= margin;
  bounds[1].max += margin;
  const xCenter = (bounds[0].min + bounds[0].max) / 2;
  const yCenter = (bounds[1].min + bounds[1].max) / 2;
  const zCenter = (bounds[2].min + bounds[2].max) / 2;
  const corners = [
    [bounds[0].min, bounds[1].min],
    [bounds[0].min, bounds[1].max],
    [bounds[0].max, bounds[1].min],
    [bounds[0].max, bounds[1].max]
  ];
  const projectedY = corners.flatMap(([x, y]) => [
    (x - xCenter + y - yCenter) * 0.34 - (bounds[2].min - zCenter) * 0.7,
    (x - xCenter + y - yCenter) * 0.34 - (bounds[2].max - zCenter) * 0.7
  ]);
  const projectedHeight = Math.max(...projectedY) - Math.min(...projectedY);
  const projectedWidth = (bounds[0].max - bounds[0].min + bounds[1].max - bounds[1].min) * 0.72;
  const scale = Math.min(width * 0.74 / Math.max(projectedWidth, 1),
    height * 0.68 / Math.max(projectedHeight, 1));
  const projectedCenterY = (Math.min(...projectedY) + Math.max(...projectedY)) / 2;
  const project = (point) => [
    width / 2 + ((point[0] - xCenter) - (point[1] - yCenter)) * scale * 0.72,
    height / 2 + ((point[0] - xCenter + point[1] - yCenter) * 0.34
      - (point[2] - zCenter) * 0.7 - projectedCenterY) * scale
  ];

  ctx.lineWidth = 1;
  for (let step = 0; step <= 5; step += 1) {
    const xValue = bounds[0].min + (bounds[0].max - bounds[0].min) * step / 5;
    const yValue = bounds[1].min + (bounds[1].max - bounds[1].min) * step / 5;
    const zValue = bounds[2].min;
    ctx.strokeStyle = COLORS.grid;
    const xLine = [project([xValue, bounds[1].min, zValue]), project([xValue, bounds[1].max, zValue])];
    const yLine = [project([bounds[0].min, yValue, zValue]), project([bounds[0].max, yValue, zValue])];
    for (const line of [xLine, yLine]) {
      ctx.beginPath();
      ctx.moveTo(...line[0]);
      ctx.lineTo(...line[1]);
      ctx.stroke();
    }
  }

  if (waypoints.length) {
    const waypointPath = [...waypoints, waypoints[0]].map(project);
    ctx.strokeStyle = COLORS.amber;
    ctx.setLineDash([5, 5]);
    ctx.beginPath();
    waypointPath.forEach((point, index) => {
      if (index === 0) ctx.moveTo(...point);
      else ctx.lineTo(...point);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    waypoints.forEach((point, index) => {
      const [x, y] = project(point);
      ctx.fillStyle = index === state.wp ? COLORS.amber : "#72849a";
      ctx.beginPath();
      ctx.arc(x, y, index === state.wp ? 5 : 3.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = COLORS.muted;
      ctx.font = "10px system-ui, sans-serif";
      ctx.fillText(`WP ${index + 1}`, x + 7, y - 7);
    });
  }

  if (!fullPath.length) return;
  if (fullPath.length > 1 && pathIndex < fullPath.length - 1) {
    ctx.strokeStyle = "#52677e";
    ctx.lineWidth = 1.3;
    ctx.setLineDash([4, 5]);
    ctx.beginPath();
    fullPath.forEach((point, index) => {
      const projected = project(point);
      if (index === 0) ctx.moveTo(...projected);
      else ctx.lineTo(...projected);
    });
    ctx.stroke();
    ctx.setLineDash([]);
  }

  const visiblePath = fullPath.slice(0, Math.max(1, pathIndex + 1));
  ctx.strokeStyle = COLORS.teal;
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  visiblePath.forEach((point, index) => {
    const projected = project(point);
    if (index === 0) ctx.moveTo(...projected);
    else ctx.lineTo(...projected);
  });
  ctx.stroke();

  const drone = fullPath[Math.max(0, Math.min(fullPath.length - 1, pathIndex))];
  const current = project(drone);
  ctx.strokeStyle = COLORS.white;
  ctx.fillStyle = "#182a3d";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(current[0], current[1], 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(current[0] - 13, current[1] - 5);
  ctx.lineTo(current[0] + 13, current[1] + 5);
  ctx.moveTo(current[0] - 13, current[1] + 5);
  ctx.lineTo(current[0] + 13, current[1] - 5);
  ctx.stroke();
  ctx.fillStyle = COLORS.muted;
  ctx.font = "10px system-ui, sans-serif";
  ctx.fillText(`z ${drone[2].toFixed(1)} m`, current[0] + 13, current[1] + 17);
}

function drawWindTunnel(timestamp) {
  if (!latestState) return;
  const wind = latestState.wt[latestState.wt.length - 1] || [0, 0, 0];
  const magnitude = Math.hypot(...wind);
  if (!windScene && !windSceneFailed) {
    try {
      if (!window.FlightLabWind3D) throw new Error("3D renderer did not load");
      windScene = window.FlightLabWind3D.create($("wind-tunnel-scene"));
    } catch (error) {
      console.error("Could not initialize the wind-field renderer", error);
      windSceneFailed = true;
      $("wind-renderer-error").textContent = `3D view unavailable: ${error.message}`;
      $("wind-renderer-error").classList.remove("hidden");
    }
  }
  if (windScene) windScene.render(latestState, timestamp);

  const direction = (Math.atan2(wind[1], wind[0]) * 180 / Math.PI + 360) % 360;
  const screenX = wind[0] - wind[1];
  const screenY = (wind[0] + wind[1]) * 0.36;
  const screenAngle = Math.atan2(screenY, screenX) * 180 / Math.PI;
  $("wind-tunnel-speed").textContent = `${magnitude.toFixed(2)} m/s`;
  $("wind-vector").textContent = `x ${wind[0].toFixed(2)} · y ${wind[1].toFixed(2)} · z ${wind[2].toFixed(2)}`;
  $("wind-direction").textContent = `Wind azimuth ${direction.toFixed(0)}° · fixed +X direction`;
  $("wind-flow-arrow").style.transform = `rotate(${screenAngle.toFixed(1)}deg)`;
}

function animateWindTunnel(timestamp) {
  windAnimationFrame = 0;
  if (!latestState || $("dynamics-view").classList.contains("active") === false ||
      document.visibilityState === "hidden") return;
  if (timestamp - windLastDraw >= 32) {
    drawWindTunnel(timestamp);
    windLastDraw = timestamp;
  }
  windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

function startWindTunnel() {
  if (!windAnimationFrame) windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

function stopWindTunnel() {
  if (windAnimationFrame) window.cancelAnimationFrame(windAnimationFrame);
  windAnimationFrame = 0;
}

function drawDragResponse(state) {
  const canvas = $("drag-response-chart");
  if (canvas.clientWidth <= 0) return;
  const { context: ctx, width, height } = canvasContext(canvas);
  const speeds = state.air_speeds;
  const drags = state.drag_magnitudes;
  if (!speeds.length || !drags.length) return;

  const pad = { left: 48, right: 16, top: 14, bottom: 38 };
  const plotWidth = width - pad.left - pad.right;
  const plotHeight = height - pad.top - pad.bottom;
  const dragCoefficient = state.drag_coefficient;
  const maxSpeed = Math.max(1, ...speeds) * 1.12;
  const maxDrag = Math.max(1, ...drags, dragCoefficient * maxSpeed) * 1.12;
  const x = (value) => pad.left + value / maxSpeed * plotWidth;
  const y = (value) => pad.top + (1 - value / maxDrag) * plotHeight;
  ctx.font = "10px system-ui, sans-serif";
  ctx.textBaseline = "middle";

  for (let tick = 0; tick <= 4; tick += 1) {
    const speedValue = maxSpeed * tick / 4;
    const dragValue = maxDrag * tick / 4;
    const px = x(speedValue);
    const py = y(dragValue);
    ctx.strokeStyle = COLORS.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(px, pad.top);
    ctx.lineTo(px, pad.top + plotHeight);
    ctx.moveTo(pad.left, py);
    ctx.lineTo(pad.left + plotWidth, py);
    ctx.stroke();
    ctx.fillStyle = COLORS.muted;
    ctx.textAlign = "center";
    ctx.fillText(speedValue.toFixed(1), px, height - 23);
    ctx.textAlign = "right";
    ctx.fillText(dragValue.toFixed(1), pad.left - 7, py);
  }

  ctx.save();
  ctx.beginPath();
  ctx.rect(pad.left, pad.top, plotWidth, plotHeight);
  ctx.clip();
  ctx.strokeStyle = COLORS.amber;
  ctx.setLineDash([6, 5]);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(x(0), y(0));
  ctx.lineTo(x(maxSpeed), y(dragCoefficient * maxSpeed));
  ctx.stroke();
  ctx.setLineDash([]);

  const first = Math.max(0, speeds.length - 180);
  for (let index = first; index < speeds.length; index += 1) {
    const ratio = (index - first) / Math.max(1, speeds.length - first - 1);
    ctx.fillStyle = ratio > 0.82 ? "#ffb27b" : `rgba(105, 174, 252, ${0.2 + ratio * 0.7})`;
    ctx.beginPath();
    ctx.arc(x(speeds[index]), y(drags[index]), ratio > 0.82 ? 2.6 : 1.8, 0, Math.PI * 2);
    ctx.fill();
  }
  const currentX = x(state.metrics.relative_air_speed);
  const currentY = y(state.metrics.drag_acceleration);
  ctx.strokeStyle = "#fff2dd";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(currentX, currentY, 5, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  ctx.fillStyle = COLORS.muted;
  ctx.textAlign = "center";
  ctx.fillText("Air-relative speed |v − w|  (m/s)", pad.left + plotWidth / 2, height - 7);
  ctx.save();
  ctx.translate(11, pad.top + plotHeight / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.fillText("Drag acceleration |a_drag|  (m/s²)", 0, 0);
  ctx.restore();
  ctx.textAlign = "left";
}

function fixed(value, places = 2) {
  return Number.isFinite(value) ? value.toFixed(places) : "—";
}

function vectorText(vector) {
  return vector ? vector.map((value) => fixed(value, 2)).join(" / ") : "—";
}

function drawAttitude(state) {
  const canvas = $("attitude-indicator");
  const { context: ctx, width, height } = canvasContext(canvas);
  const [roll, pitch, yaw] = state.attitude_deg;
  const radius = Math.max(12, Math.min(width * 0.25, height * 0.39));
  const centerX = width / 2;
  const centerY = height / 2;

  ctx.save();
  ctx.beginPath();
  ctx.arc(centerX, centerY, radius, 0, Math.PI * 2);
  ctx.clip();
  ctx.translate(centerX, centerY + Math.max(-radius * 0.65, Math.min(radius * 0.65, pitch * radius / 45)));
  ctx.rotate(-roll * Math.PI / 180);
  ctx.fillStyle = "#245271";
  ctx.fillRect(-width, -height * 2, width * 2, height * 2);
  ctx.fillStyle = "#704c36";
  ctx.fillRect(-width, 0, width * 2, height * 2);
  ctx.strokeStyle = COLORS.white;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(-width, 0);
  ctx.lineTo(width, 0);
  ctx.stroke();
  ctx.restore();

  ctx.strokeStyle = "#d6e5f2";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(centerX, centerY, radius, 0, Math.PI * 2);
  ctx.stroke();
  ctx.strokeStyle = "rgba(237, 243, 250, .55)";
  ctx.beginPath();
  ctx.moveTo(centerX - radius * 0.55, centerY);
  ctx.lineTo(centerX - radius * 0.22, centerY);
  ctx.moveTo(centerX + radius * 0.22, centerY);
  ctx.lineTo(centerX + radius * 0.55, centerY);
  ctx.moveTo(centerX, centerY - radius * 0.25);
  ctx.lineTo(centerX, centerY + radius * 0.25);
  ctx.stroke();
  ctx.fillStyle = COLORS.amber;
  ctx.beginPath();
  ctx.arc(centerX, centerY, 3, 0, Math.PI * 2);
  ctx.fill();

  $("attitude-values").textContent =
    `Roll ${fixed(roll, 1)}° · Pitch ${fixed(pitch, 1)}° · Heading ${fixed(yaw, 1)}°`;
}

function axisSeries(history, color, width = 1.8, xValues = null) {
  return AXES.map((axis, index) => ({
    name: axis,
    data: history.map((row) => row[index]),
    ...(xValues ? { x: xValues } : {}),
    color: [COLORS.blue, COLORS.teal, COLORS.amber][index],
    width
  }));
}

function historyLabels(sampleCount, simTime) {
  const start = Math.max(0, simTime - Math.max(0, sampleCount - 1) * 0.1);
  return { startLabel: `${start.toFixed(0)}s`, endLabel: `${simTime.toFixed(0)}s` };
}

function renderLive(state) {
  latestState = state;
  const dot = $("connection-dot");
  dot.className = "status-dot ok";
  $("connection-status").textContent = `Simulator online · t = ${fixed(state.sim_t, 1)} s`;
  $("metric-time").innerHTML = `${fixed(state.sim_t, 1)}<span class="metric-unit">s</span>`;
  $("metric-wind").innerHTML = `${fixed(state.metrics.wind_mag)}<span class="metric-unit">m/s</span>`;
  $("metric-rmse").innerHTML = `${fixed(state.metrics.filtered_rmse)}<span class="metric-unit">m/s</span>`;
  $("metric-observer-rmse").textContent = `${fixed(state.metrics.obs_rmse)} m/s`;
  $("metric-distance").innerHTML = `${fixed(state.metrics.dist)}<span class="metric-unit">m</span>`;
  $("metric-altitude").innerHTML = `${fixed(state.position[2])}<span class="metric-unit">m</span>`;
  $("metric-speed").textContent = `${fixed(state.metrics.speed)} m/s`;
  $("metric-position").textContent = `${fixed(state.position[0])} / ${fixed(state.position[1])} m`;
  $("metric-controller").textContent = state.compensation_enabled ? "Wind compensated" : "Nominal";
  $("wind-compensation").checked = state.compensation_enabled;
  if (document.activeElement !== $("drone-mass")) {
    $("drone-mass").value = String(state.mass_kg);
    $("drone-mass-value").textContent = `${fixed(state.mass_kg, 1)} kg`;
  }
  drawAttitude(state);

  const historyCount = state.wt.length;
  const windStart = Math.max(0, historyCount - 150);
  const simTimes = state.tracking.map((row) => row[0]);
  const windRows = state.wt.slice(windStart);
  const observerRows = state.wo.slice(windStart);
  const filteredRows = state.wn.slice(windStart);
  drawChart($("live-wind-chart"), [
    { data: windRows.map((row) => row[0]), color: COLORS.white, width: 1.7 },
    { data: observerRows.map((row) => row[0]), color: COLORS.blue, width: 1.3 },
    {
      data: filteredRows.map((row) => row[0]),
      color: COLORS.teal,
      width: 2,
      area: "rgba(81, 221, 189, .13)",
      glow: 5,
      markEnd: true
    }
  ], {
    xValues: simTimes.slice(windStart),
    timeAxis: true,
    ...historyLabels(windRows.length, state.sim_t)
  });
  drawScene(state);
  drawChart($("live-altitude-chart"), [
    { data: state.altitudes, color: COLORS.teal, width: 2, area: "rgba(81, 221, 189, .12)", glow: 4 },
    { data: state.altitudes.map(() => 5), color: COLORS.amber, dash: [4, 4], width: 1.2 }
  ], {
    low: 0,
    high: 7,
    xValues: simTimes,
    timeAxis: true,
    ...historyLabels(state.altitudes.length, state.sim_t)
  });
  drawChart($("live-tracking-chart"), [
    { data: state.tracking.map((row) => row[1]), color: COLORS.amber, width: 1.8, glow: 3, markEnd: true },
    { data: state.tracking.map((row) => row[2]), color: COLORS.teal, width: 1.5 }
  ], {
    low: 0,
    xValues: simTimes,
    timeAxis: true,
    ...historyLabels(state.tracking.length, state.sim_t)
  });

  $("dyn-position").textContent = vectorText(state.position);
  $("dyn-velocity").textContent = vectorText(state.velocity);
  $("dyn-acceleration").textContent = vectorText(state.acceleration);
  $("dyn-command").textContent = vectorText(state.commanded_acceleration);
  $("dyn-air-velocity").textContent = vectorText(state.relative_air_velocity);
  $("dyn-drag-acceleration").textContent = vectorText(state.drag_acceleration);
  $("dyn-compensation").textContent = state.compensation_enabled ? "Enabled" : "Off";
  $("dyn-drag-coefficient").textContent = fixed(state.drag_coefficient, 2);
  $("dyn-mass-limit").textContent =
    `${fixed(state.mass_kg, 1)} kg · ${fixed(state.max_thrust_acceleration, 1)} m/s²`;
  drawChart($("attitude-chart"), [
    { data: state.attitudes.map((row) => row[0]), color: COLORS.blue, width: 1.8 },
    { data: state.attitudes.map((row) => row[1]), color: COLORS.teal, width: 1.8 }
  ], {
    xValues: simTimes,
    timeAxis: true,
    ...historyLabels(state.attitudes.length, state.sim_t)
  });
  drawChart($("dynamics-wind-chart"), [
    ...axisSeries(state.wt, COLORS.white),
    ...axisSeries(state.wn, COLORS.teal).map((item) => ({ ...item, dash: [4, 3], width: 1.4 }))
  ], {
    xValues: simTimes,
    timeAxis: true,
    ...historyLabels(state.wt.length, state.sim_t)
  });
  if (state.accels) {
    drawChart($("dynamics-accel-chart"), axisSeries(state.accels),
      {
        xValues: simTimes,
        timeAxis: true,
        ...historyLabels(state.accels.length, state.sim_t)
      });
  }
  if ($("dynamics-view").classList.contains("active")) {
    drawDragResponse(state);
    startWindTunnel();
  }
}

function showConnectionError(error) {
  $("connection-dot").className = "status-dot error";
  $("connection-status").textContent = `Simulator connection error: ${error.message}`;
}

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

async function sendControl(payload) {
  const errorBox = $("control-error");
  errorBox.classList.add("hidden");
  try {
    const response = await fetch("/api/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.classList.remove("hidden");
  }
}

function renderPx4(state) {
  latestPx4State = state;
  const dot = $("px4-status-dot");
  dot.className = `status-dot${state.connected ? " ok" : state.error ? " error" : ""}`;
  $("px4-status").textContent = state.status;
  $("px4-connect").disabled = state.listening;
  $("px4-disconnect").disabled = !state.listening;
  $("px4-udp-host").disabled = state.listening;
  $("px4-udp-port").disabled = state.listening;
  if (state.host) $("px4-udp-host").value = state.host;
  if (state.port) $("px4-udp-port").value = String(state.port);
  $("px4-autopilot").textContent = state.autopilot || "—";
  $("px4-mode").textContent = state.mode || "—";
  $("px4-armed").textContent = state.armed === null ? "—" : state.armed ? "Armed" : "Disarmed";
  $("px4-system-id").textContent = state.system_id ?? "—";
  $("px4-position").textContent = state.position ? vectorText(state.position) : "Not received";
  $("px4-velocity").textContent = state.velocity ? vectorText(state.velocity) : "Not received";
  $("px4-attitude").textContent = state.attitude_deg ? vectorText(state.attitude_deg) : "Not received";
  $("px4-wind").textContent = state.wind ? vectorText(state.wind) : "Not reported";
  renderPx4History(state.history || {}, state);
  if ($("px4-view").classList.contains("active")) startPx4Scene();
  const errorBox = $("px4-error");
  if (state.error) {
    errorBox.textContent = state.error;
    errorBox.classList.remove("hidden");
  } else {
    errorBox.classList.add("hidden");
  }
}

function renderPx4History(history, state) {
  const position = history.position || { time: [], values: [] };
  const velocity = history.velocity || { time: [], values: [] };
  const attitude = history.attitude_deg || { time: [], values: [] };
  const wind = history.wind || { time: [], values: [] };

  if (position.values.length) {
    const first = position.values[0];
    const latest = position.values[position.values.length - 1];
    const displacement = Math.hypot(
      latest[0] - first[0],
      latest[1] - first[1],
      latest[2] - first[2]
    );
    $("px4-track-position").textContent = `${vectorText(latest)} m`;
    $("px4-track-displacement").textContent = `${fixed(displacement)} m`;
    $("px4-track-samples").textContent = String(position.values.length);
    $("px4-track-motion").className =
      `px4-track-motion${state.armed === true ? " armed" : ""}${state.connected ? "" : " stale"}`;
    $("px4-track-motion").textContent = state.connected
      ? state.armed === true
        ? "ARMED · LIVE TELEMETRY"
        : state.armed === false ? "DISARMED · LIVE TELEMETRY" : "LIVE TELEMETRY"
      : state.listening ? "STALE · LAST TELEMETRY" : "LAST TELEMETRY";
    $("px4-scene-status").textContent = state.connected
      ? `LIVE · ${position.values.length} position samples · model follows PX4 attitude`
      : state.listening
        ? `STALE · ${position.values.length} saved samples · waiting for PX4 heartbeat`
        : `LAST RECEIVED · ${position.values.length} saved samples`;
  } else {
    $("px4-track-position").textContent = "Waiting for PX4";
    $("px4-track-displacement").textContent = "—";
    $("px4-track-samples").textContent = "0";
    $("px4-track-motion").textContent = "Waiting for position";
    $("px4-scene-status").textContent = state.connected
      ? "Heartbeat received · waiting for local position"
      : "Waiting for PX4 telemetry";
  }

  const warning = $("px4-telemetry-warning");
  const latestAttitude = attitude.values[attitude.values.length - 1];
  if (state.armed === false && latestAttitude &&
      (Math.abs(latestAttitude[0]) > 30 || Math.abs(latestAttitude[1]) > 30)) {
    const source = state.connected ? "PX4 reports" : "Last received PX4 telemetry reported";
    warning.textContent =
      `${source} a large tilt while disarmed (roll ${fixed(latestAttitude[0], 1)}°, pitch ${fixed(latestAttitude[1], 1)}°). Check the Gazebo pose and estimator before interpreting the track.`;
    warning.classList.remove("hidden");
  } else {
    warning.textContent = "";
    warning.classList.add("hidden");
  }

  drawChart($("px4-altitude-chart"), [{
    data: position.values.map((sample) => sample[2]),
    x: position.time,
    color: COLORS.teal,
    width: 2
  }], { timeAxis: true, emptyMessage: "Waiting for PX4 position telemetry" });
  drawChart($("px4-velocity-chart"), axisSeries(velocity.values, COLORS.blue, 1.8, velocity.time), {
    timeAxis: true,
    emptyMessage: "Waiting for PX4 velocity telemetry"
  });
  drawChart($("px4-attitude-chart"), axisSeries(attitude.values, COLORS.blue, 1.8, attitude.time), {
    timeAxis: true,
    emptyMessage: "Waiting for PX4 attitude telemetry"
  });
  drawChart($("px4-wind-chart"), axisSeries(wind.values, COLORS.blue, 1.8, wind.time), {
    timeAxis: true,
    emptyMessage: "PX4 has not reported WIND_COV"
  });
}

function animatePx4Scene(timestamp) {
  px4AnimationFrame = 0;
  if (!latestPx4State || !$("px4-view").classList.contains("active") ||
      document.visibilityState === "hidden" || px4SceneFailed) return;
  if (!px4Scene) {
    try {
      if (!window.FlightLabWind3D) throw new Error("3D renderer did not load");
      px4Scene = window.FlightLabWind3D.createTelemetry($("px4-flight-scene"));
    } catch (error) {
      console.error("Could not initialize the PX4 3D renderer", error);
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
    console.error("Could not render the PX4 3D view", error);
    px4SceneFailed = true;
    $("px4-scene-error").textContent = `3D view error: ${error.message}`;
    $("px4-scene-error").classList.remove("hidden");
    $("px4-scene-status").textContent = "3D renderer error";
    return;
  }
  px4AnimationFrame = window.requestAnimationFrame(animatePx4Scene);
}

function startPx4Scene() {
  if (!px4AnimationFrame && !px4SceneFailed) {
    px4AnimationFrame = window.requestAnimationFrame(animatePx4Scene);
  }
}

function stopPx4Scene() {
  if (px4AnimationFrame) window.cancelAnimationFrame(px4AnimationFrame);
  px4AnimationFrame = 0;
}

async function pollPx4() {
  try {
    const response = await fetch("/api/px4/state");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    renderPx4(await response.json());
  } catch (error) {
    $("px4-status-dot").className = "status-dot error";
    $("px4-status").textContent = `Telemetry status error: ${error.message}`;
  } finally {
    window.setTimeout(pollPx4, 1000);
  }
}

async function connectPx4() {
  const errorBox = $("px4-error");
  errorBox.classList.add("hidden");
  try {
    const response = await fetch("/api/px4/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        host: $("px4-udp-host").value.trim(),
        port: Number($("px4-udp-port").value)
      })
    });
    const state = await response.json();
    if (!response.ok) throw new Error(state.error || `HTTP ${response.status}`);
    renderPx4(state);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.classList.remove("hidden");
  }
}

async function disconnectPx4() {
  try {
    const response = await fetch("/api/px4/disconnect", { method: "POST" });
    const state = await response.json();
    if (!response.ok) throw new Error(state.error || `HTTP ${response.status}`);
    renderPx4(state);
  } catch (error) {
    $("px4-error").textContent = error.message;
    $("px4-error").classList.remove("hidden");
  }
}

function csvVector(series, field, index) {
  return series[field] ? series[field].map((row) => row[index]) : [];
}

function renderReplayFrame() {
  if (!replay) return;
  replayFrame = Math.max(0, Math.min(replay.series.time.length - 1, replayFrame));
  const series = replay.series;
  const position = series.pos[replayFrame];
  const velocity = series.vel[replayFrame];
  $("replay-time").textContent = `${fixed(series.time[replayFrame], 2)} / ${fixed(series.time[series.time.length - 1], 2)} s`;
  $("replay-seek").value = String(replayFrame);
  $("replay-altitude").innerHTML = `${fixed(position[2])}<span class="metric-unit">m</span>`;
  $("replay-speed").innerHTML = `${fixed(Math.hypot(...velocity))}<span class="metric-unit">m/s</span>`;
  $("replay-wind").textContent = series.true_wind ? vectorText(series.true_wind[replayFrame]) : "Not recorded";

  const replayStart = `${fixed(series.time[0], 1)}s`;
  const replayEnd = `${fixed(series.time[series.time.length - 1], 1)}s`;
  const chartRange = {
    cursor: replayFrame,
    cursorX: series.time[replayFrame],
    xValues: series.time,
    timeAxis: true,
    startLabel: replayStart,
    endLabel: replayEnd
  };
  drawChart($("replay-altitude-chart"), [{
    data: csvVector(series, "pos", 2),
    x: series.time,
    color: COLORS.teal,
    width: 2,
    area: "rgba(81, 221, 189, .12)",
    glow: 4
  }], chartRange);
  drawScene(
    { p: series.pos, waypoints: [], wp: 0 },
    "replay-scene",
    series.pos,
    replayFrame
  );
  drawChart($("replay-velocity-chart"), axisSeries(series.vel, COLORS.blue, 1.8, series.time), chartRange);
  const windSeries = [];
  if (series.true_wind) windSeries.push(...axisSeries(series.true_wind, COLORS.teal, 1.8, series.time));
  if (series.ekf_wind) windSeries.push(...axisSeries(series.ekf_wind, COLORS.purple, 1.8, series.time).map((item) => ({ ...item, dash: [4, 3], width: 1.3 })));
  drawChart($("replay-wind-chart"), windSeries, {
    ...chartRange,
    emptyMessage: "No wind channels recorded"
  });
  const accelSeries = series.accel ? axisSeries(series.accel, COLORS.amber, 1.8, series.time) : [];
  drawChart($("replay-accel-chart"), accelSeries, {
    ...chartRange,
    emptyMessage: "No acceleration channels recorded"
  });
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
  const times = replay.series.time;
  let left = 0;
  let right = times.length - 1;
  while (left < right) {
    const middle = Math.ceil((left + right) / 2);
    if (times[middle] <= logTime) left = middle;
    else right = middle - 1;
  }
  replayFrame = left;
  renderReplayFrame();
  if (replayFrame >= times.length - 1) {
    pauseReplay();
    return;
  }
  replayAnimation = window.requestAnimationFrame(animateReplay);
}

function setReplay(data) {
  pauseReplay();
  replay = data;
  replayFrame = 0;
  $("episode-selector-wrap").classList.add("hidden");
  $("episode-select").disabled = true;
  $("episode-prompt").classList.add("hidden");
  $("replay-empty").classList.add("hidden");
  $("replay-content").classList.remove("hidden");
  $("replay-seek").max = String(data.series.time.length - 1);
  $("replay-seek").value = "0";
  $("replay-summary").replaceChildren();
  const details = [
    `${data.format}`,
    ...(data.episode ? [`Episode ${data.episode}`] : []),
    ...Object.entries(data.metadata || {}).map(([label, value]) => `${label}: ${value}`),
    `${data.sample_count.toLocaleString()} samples`,
    `${fixed(data.duration_s, 2)} s duration`,
    `${data.displayed_samples.toLocaleString()} points plotted`
  ];
  details.forEach((text) => {
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = text;
    $("replay-summary").append(badge);
  });
  renderReplayFrame();
}

async function uploadFlight(event) {
  event.preventDefault();
  const fileInput = $("replay-file");
  const errorBox = $("upload-error");
  const button = $("upload-button");
  errorBox.classList.add("hidden");
  if (!fileInput.files.length) {
    errorBox.textContent = "Choose a ULog, NPZ, CSV, or TLOG file first.";
    errorBox.classList.remove("hidden");
    return;
  }
  button.disabled = true;
  button.textContent = "Loading…";
  try {
    const response = await fetch("/api/replay/upload", {
      method: "POST",
      body: new FormData($("upload-form"))
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
    if (result.episode_options) {
      const selector = $("episode-select");
      selector.replaceChildren(...result.episode_options.map((episode) => {
        const option = document.createElement("option");
        option.value = episode;
        option.textContent = episode;
        return option;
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
    errorBox.textContent = error.message;
    errorBox.classList.remove("hidden");
  } finally {
    button.disabled = false;
    button.textContent = $("episode-selector-wrap").classList.contains("hidden")
      ? "Load flight"
      : "Load selected episode";
  }
}

document.querySelectorAll("[data-view-target]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-view-target]").forEach((item) => {
      item.classList.remove("active");
      item.removeAttribute("aria-current");
    });
    document.querySelectorAll(".view").forEach((view) => view.classList.remove("active"));
    button.classList.add("active");
    button.setAttribute("aria-current", "page");
    $(button.dataset.viewTarget).classList.add("active");
    if (latestState) renderLive(latestState);
    if (replay) renderReplayFrame();
    if (button.dataset.viewTarget === "dynamics-view") startWindTunnel();
    else stopWindTunnel();
    if (button.dataset.viewTarget === "px4-view") startPx4Scene();
    else stopPx4Scene();
  });
});

$("wind-strength").addEventListener("input", (event) => {
  $("wind-strength-value").textContent = `${event.target.value} m/s`;
});
$("wind-strength").addEventListener("change", (event) => {
  sendControl({ wind_speed: Number(event.target.value) });
});
$("drone-mass").addEventListener("input", (event) => {
  $("drone-mass-value").textContent = `${Number(event.target.value).toFixed(1)} kg`;
});
$("drone-mass").addEventListener("change", (event) => {
  sendControl({ mass_kg: Number(event.target.value) });
});
$("wind-camera-reset").addEventListener("click", () => {
  if (windScene) windScene.resetView();
});
$("px4-camera-reset").addEventListener("click", () => {
  if (px4Scene) px4Scene.resetView();
});
$("px4-connect").addEventListener("click", connectPx4);
$("px4-disconnect").addEventListener("click", disconnectPx4);
$("wind-compensation").addEventListener("change", (event) => sendControl({ comp: event.target.checked }));
$("gust-button").addEventListener("click", () => sendControl({ gust: true }));
$("reset-button").addEventListener("click", () => sendControl({ reset: true }));
$("replay-file").addEventListener("change", (event) => {
  $("file-name").textContent = event.target.files.length ? event.target.files[0].name : "No file selected";
  $("episode-selector-wrap").classList.add("hidden");
  $("episode-select").disabled = true;
  $("episode-prompt").classList.add("hidden");
  $("upload-button").textContent = "Load flight";
});
$("upload-form").addEventListener("submit", uploadFlight);
$("replay-seek").addEventListener("input", (event) => {
  pauseReplay();
  replayFrame = Number(event.target.value);
  renderReplayFrame();
});
$("replay-play").addEventListener("click", () => {
  if (!replay) return;
  if (replayPlaying) {
    pauseReplay();
    return;
  }
  if (replayFrame >= replay.series.time.length - 1) replayFrame = 0;
  replayPlaying = true;
  replayStartClock = performance.now();
  replayStartTime = replay.series.time[replayFrame];
  $("replay-play").textContent = "Ⅱ Pause";
  replayAnimation = window.requestAnimationFrame(animateReplay);
});
window.addEventListener("resize", () => {
  if (latestState) renderLive(latestState);
  if (replay) renderReplayFrame();
  if ($("dynamics-view").classList.contains("active")) drawWindTunnel(performance.now());
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    stopWindTunnel();
    stopPx4Scene();
  } else {
    if ($("dynamics-view").classList.contains("active")) startWindTunnel();
    if ($("px4-view").classList.contains("active")) startPx4Scene();
  }
});

pollSimulator();
pollPx4();
