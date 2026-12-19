"use strict";
// =============================================================
// shared.js — utilities used by all four dashboard JS modules
// =============================================================

const $ = (id) => document.getElementById(id);

const COLORS = {
  blue:   "#69aefc",
  teal:   "#51ddbd",
  amber:  "#ffbf69",
  red:    "#ff7185",
  purple: "#b69aff",
  white:  "#edf3fa",
  grid:   "#26364a",
  muted:  "#91a1b5",
};

const AXES = ["x", "y", "z"];

// ── Canvas helpers ──────────────────────────────────────────
function canvasContext(canvas) {
  const ratio       = window.devicePixelRatio || 1;
  const width       = Math.max(1, canvas.clientWidth);
  const height      = Math.max(1, canvas.clientHeight);
  const pixelWidth  = Math.round(width  * ratio);
  const pixelHeight = Math.round(height * ratio);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width  = pixelWidth;
    canvas.height = pixelHeight;
  }
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  return { context, width, height };
}

// ── Generic line/area chart ─────────────────────────────────
function drawChart(canvas, series, options = {}) {
  const { context: ctx, width, height } = canvasContext(canvas);
  const pad = { left: 44, right: 9, top: 10, bottom: options.timeAxis ? 26 : 20 };
  const plotWidth  = width  - pad.left - pad.right;
  const plotHeight = height - pad.top  - pad.bottom;
  const values = series.flatMap((item) => item.data.filter(Number.isFinite));
  if (plotWidth <= 0 || plotHeight <= 0) return;
  if (!values.length) {
    ctx.fillStyle  = COLORS.muted;
    ctx.font       = "12px system-ui, sans-serif";
    ctx.textAlign  = "center";
    ctx.fillText(options.emptyMessage || "No recorded data for this channel", width / 2, height / 2);
    ctx.textAlign  = "left";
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
  let xLow  = options.xMin ?? Math.min(...xValues);
  let xHigh = options.xMax ?? Math.max(...xValues);
  if (xHigh - xLow < 1e-8) { xLow -= 0.5; xHigh += 0.5; }
  const x = (v) => pad.left + (v - xLow) / (xHigh - xLow) * plotWidth;

  let low  = options.low  ?? Math.min(...values);
  let high = options.high ?? Math.max(...values);
  if (high - low < 1e-8) {
    if (options.high == null) high += 0.5;
    if (options.low  == null) low  -= 0.5;
    if (high - low < 1e-8) { high += 0.5; low -= 0.5; }
  } else {
    const margin = (high - low) * 0.08;
    if (options.low  == null) low  -= margin;
    if (options.high == null) high += margin;
  }
  const y = (v) => pad.top + (high - v) / (high - low) * plotHeight;

  ctx.font          = "10px system-ui, sans-serif";
  ctx.textBaseline  = "middle";
  for (let tick = 0; tick <= 4; tick++) {
    const val = high - (high - low) * tick / 4;
    const py  = pad.top + plotHeight * tick / 4;
    ctx.strokeStyle = COLORS.grid; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(pad.left, py); ctx.lineTo(width - pad.right, py); ctx.stroke();
    ctx.fillStyle = COLORS.muted;
    ctx.fillText(val.toFixed(1), 2, py);
  }

  if (options.timeAxis) {
    for (let tick = 0; tick <= 4; tick++) {
      const time = xLow + (xHigh - xLow) * tick / 4;
      const px   = x(time);
      ctx.strokeStyle = COLORS.grid;
      ctx.beginPath(); ctx.moveTo(px, pad.top); ctx.lineTo(px, pad.top + plotHeight); ctx.stroke();
      ctx.fillStyle  = COLORS.muted;
      ctx.textAlign  = tick === 0 ? "left" : tick === 4 ? "right" : "center";
      ctx.fillText(`${time.toFixed(1)} s`, px, height - 7);
    }
    ctx.textAlign = "left";
  }

  for (const item of series) {
    const points = item.data.reduce((result, value, index) => {
      const xValue = sampleX(item, index);
      if (Number.isFinite(value) && Number.isFinite(xValue))
        result.push({ x: x(xValue), y: y(value) });
      return result;
    }, []);
    if (!points.length) continue;

    const trace = (closeAtBaseline = false) => {
      ctx.beginPath();
      ctx.moveTo(points[0].x, points[0].y);
      for (let i = 1; i < points.length; i++) ctx.lineTo(points[i].x, points[i].y);
      if (closeAtBaseline) {
        const baseline = Math.max(pad.top, Math.min(pad.top + plotHeight, y(0)));
        ctx.lineTo(points[points.length - 1].x, baseline);
        ctx.lineTo(points[0].x, baseline);
        ctx.closePath();
      }
    };

    ctx.save();
    ctx.beginPath(); ctx.rect(pad.left, pad.top, plotWidth, plotHeight); ctx.clip();

    if (item.area) {
      trace(true);
      const fill = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotHeight);
      fill.addColorStop(0, item.area);
      fill.addColorStop(1, "rgba(9,15,24,0)");
      ctx.fillStyle = fill; ctx.fill();
    }
    trace();
    const stroke = ctx.createLinearGradient(pad.left, 0, width - pad.right, 0);
    stroke.addColorStop(0, item.color);
    stroke.addColorStop(1, item.endColor || item.color);
    ctx.strokeStyle  = stroke;
    ctx.lineWidth    = item.width || 1.7;
    ctx.setLineDash(item.dash || []);
    ctx.shadowColor  = item.glow ? item.color : "transparent";
    ctx.shadowBlur   = item.glow || 0;
    ctx.stroke();
    ctx.shadowBlur   = 0;
    ctx.setLineDash([]);

    if (item.markEnd && points.length > 1) {
      const ep = points[points.length - 1];
      ctx.fillStyle = item.endColor || item.color;
      ctx.beginPath(); ctx.arc(ep.x, ep.y, 3.2, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  if (options.cursor != null) {
    const maxLength = Math.max(...series.map((s) => s.data.length));
    const px = options.cursorX != null
      ? x(options.cursorX)
      : pad.left + plotWidth * options.cursor / Math.max(1, maxLength - 1);
    ctx.strokeStyle  = COLORS.white; ctx.globalAlpha = 0.7;
    ctx.setLineDash([3, 4]);
    ctx.beginPath(); ctx.moveTo(px, pad.top); ctx.lineTo(px, pad.top + plotHeight); ctx.stroke();
    ctx.globalAlpha  = 1; ctx.setLineDash([]);
  }

  ctx.fillStyle = COLORS.muted; ctx.font = "9px system-ui, sans-serif";
  if (!options.timeAxis) {
    ctx.textAlign = "left";  ctx.fillText(options.startLabel || "HISTORY", pad.left, height - 6);
    ctx.textAlign = "right"; ctx.fillText(options.endLabel   || "NOW",     width - pad.right, height - 6);
  }
  ctx.textAlign = "left";
}

// ── Isometric 3-D scene ─────────────────────────────────────
function drawScene(state, canvasId = "flight-scene", fullPath = state.p, pathIndex = fullPath.length - 1) {
  const { context: ctx, width, height } = canvasContext($(canvasId));
  const waypoints   = state.waypoints || [];
  const boundsPoints = [...fullPath, ...waypoints];
  if (!boundsPoints.length) return;
  const bounds = [0, 1, 2].map((axis) => ({
    min: Math.min(...boundsPoints.map((p) => p[axis])),
    max: Math.max(...boundsPoints.map((p) => p[axis])),
  }));
  const margin = Math.max(1, (bounds[0].max - bounds[0].min) * 0.12,
                              (bounds[1].max - bounds[1].min) * 0.12);
  bounds[0].min -= margin; bounds[0].max += margin;
  bounds[1].min -= margin; bounds[1].max += margin;
  const xC = (bounds[0].min + bounds[0].max) / 2;
  const yC = (bounds[1].min + bounds[1].max) / 2;
  const zC = (bounds[2].min + bounds[2].max) / 2;
  const corners = [
    [bounds[0].min, bounds[1].min], [bounds[0].min, bounds[1].max],
    [bounds[0].max, bounds[1].min], [bounds[0].max, bounds[1].max],
  ];
  const projectedY = corners.flatMap(([cx, cy]) => [
    (cx - xC + cy - yC) * 0.34 - (bounds[2].min - zC) * 0.7,
    (cx - xC + cy - yC) * 0.34 - (bounds[2].max - zC) * 0.7,
  ]);
  const projH = Math.max(...projectedY) - Math.min(...projectedY);
  const projW = (bounds[0].max - bounds[0].min + bounds[1].max - bounds[1].min) * 0.72;
  const scale = Math.min(width * 0.74 / Math.max(projW, 1), height * 0.68 / Math.max(projH, 1));
  const projCY = (Math.min(...projectedY) + Math.max(...projectedY)) / 2;
  const project = ([px, py, pz]) => [
    width  / 2 + ((px - xC) - (py - yC)) * scale * 0.72,
    height / 2 + ((px - xC + py - yC) * 0.34 - (pz - zC) * 0.7 - projCY) * scale,
  ];

  // Grid (unchanged)
  ctx.lineWidth = 1;
  for (let step = 0; step <= 5; step++) {
    const xv = bounds[0].min + (bounds[0].max - bounds[0].min) * step / 5;
    const yv = bounds[1].min + (bounds[1].max - bounds[1].min) * step / 5;
    const zv = bounds[2].min;
    ctx.strokeStyle = COLORS.grid;
    for (const line of [
      [project([xv, bounds[1].min, zv]), project([xv, bounds[1].max, zv])],
      [project([bounds[0].min, yv, zv]), project([bounds[0].max, yv, zv])],
    ]) {
      ctx.beginPath(); ctx.moveTo(...line[0]); ctx.lineTo(...line[1]); ctx.stroke();
    }
  }
  
  // Waypoints - simplified, no shadows
  if (waypoints.length) {
    const wpPath = [...waypoints, waypoints[0]].map(project);
    ctx.strokeStyle = "#FFB300";
    ctx.lineWidth = 2.5;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    wpPath.forEach((p, i) => i === 0 ? ctx.moveTo(...p) : ctx.lineTo(...p));
    ctx.stroke();
    ctx.setLineDash([]);
    
    waypoints.forEach((p, i) => {
      const [cx, cy] = project(p);
      const isActive = i === state.wp;
      
      ctx.fillStyle = isActive ? "#FFC107" : "#52677e";
      ctx.beginPath();
      ctx.arc(cx, cy, isActive ? 6 : 4, 0, Math.PI * 2);
      ctx.fill();
      
      ctx.fillStyle = isActive ? "#FFC107" : COLORS.muted;
      ctx.font = "bold 10px system-ui";
      ctx.fillText(`WP ${i + 1}`, cx + 10, cy - 8);
    });
  }
  
  if (!fullPath.length) return;
  
  // Future path
  if (fullPath.length > 1 && pathIndex < fullPath.length - 1) {
    ctx.strokeStyle = "#52677e";
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 5]);
    ctx.beginPath();
    fullPath.forEach((p, i) => { const pp = project(p); i === 0 ? ctx.moveTo(...pp) : ctx.lineTo(...pp); });
    ctx.stroke();
    ctx.setLineDash([]);
  }
  
  // Flight path - single gradient stroke instead of per-segment
  const visiblePath = fullPath.slice(0, Math.max(1, pathIndex + 1));
  if (visiblePath.length > 1) {
    // Use simple green-to-cyan gradient along the path
    ctx.strokeStyle = "#51ddbd"; // Teal
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    visiblePath.forEach((p, i) => { 
      const pp = project(p); 
      i === 0 ? ctx.moveTo(...pp) : ctx.lineTo(...pp); 
    });
    ctx.stroke();
  }
  
  // Drone position and velocity
  const droneIndex = Math.max(0, Math.min(fullPath.length - 1, pathIndex));
  const drone = fullPath[droneIndex];
  const current = project(drone);
  
  let velocity = [1, 0, 0];
  if (droneIndex > 0 && state.velocity) {
    velocity = state.velocity;
  } else if (droneIndex > 0) {
    const prev = fullPath[droneIndex - 1];
    velocity = [drone[0] - prev[0], drone[1] - prev[1], drone[2] - prev[2]];
  }
  const speed = Math.sqrt(velocity[0]**2 + velocity[1]**2 + velocity[2]**2);
  if (speed > 0.1) {
    velocity = velocity.map(v => v / speed);
  }
  
  // Headlight - simplified, single fill
  if (speed > 0.3) {
    ctx.save();
    ctx.translate(current[0], current[1]);
    const angle = Math.atan2(velocity[1], velocity[0]);
    ctx.rotate(angle);
    
    ctx.fillStyle = 'rgba(255, 255, 150, 0.2)';
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(50, -15);
    ctx.lineTo(50, 15);
    ctx.closePath();
    ctx.fill();
    
    ctx.restore();
  }
  
  // 3D Drone - optimized with minimal gradients
  ctx.save();
  ctx.translate(current[0], current[1]);
  const droneAngle = Math.atan2(velocity[1], velocity[0]);
  ctx.rotate(droneAngle);
  
  // Shadow - larger
  ctx.fillStyle = "rgba(0, 0, 0, 0.25)";
  ctx.beginPath();
  ctx.ellipse(3, 4, 22, 16, 0, 0, Math.PI * 2);
  ctx.fill();
  
  // Drone body - bigger and more detailed
  const bodySize = 12; // Increased from 8
  ctx.fillStyle = '#1f2f45';
  ctx.strokeStyle = "#4a5f7f";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.roundRect(-bodySize, -bodySize, bodySize * 2, bodySize * 2, 4);
  ctx.fill();
  ctx.stroke();
  
  // Body top highlight
  ctx.fillStyle = "rgba(255, 255, 255, 0.1)";
  ctx.beginPath();
  ctx.roundRect(-bodySize + 2, -bodySize + 2, bodySize, bodySize, 2);
  ctx.fill();
  
  // Central cross pattern on body
  ctx.strokeStyle = "#2a3f5f";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(-bodySize + 3, 0);
  ctx.lineTo(bodySize - 3, 0);
  ctx.moveTo(0, -bodySize + 3);
  ctx.lineTo(0, bodySize - 3);
  ctx.stroke();
  
  // Arms - longer and thicker
  const armLength = 20; // Increased from 13
  const armWidth = 4;   // Increased from 3
  ctx.strokeStyle = '#52677e';
  ctx.lineWidth = armWidth;
  const motorAngles = [45, 135, 225, 315];
  
  ctx.beginPath();
  motorAngles.forEach((angleD) => {
    const angleR = angleD * Math.PI / 180;
    const ex = Math.cos(angleR) * armLength;
    const ey = Math.sin(angleR) * armLength;
    ctx.moveTo(bodySize * 0.5 * Math.cos(angleR), bodySize * 0.5 * Math.sin(angleR));
    ctx.lineTo(ex, ey);
  });
  ctx.stroke();
  
  // Arm joints (small circles where arms meet body)
  ctx.fillStyle = '#3a4f6f';
  motorAngles.forEach((angleD) => {
    const angleR = angleD * Math.PI / 180;
    const jx = bodySize * 0.5 * Math.cos(angleR);
    const jy = bodySize * 0.5 * Math.sin(angleR);
    ctx.beginPath();
    ctx.arc(jx, jy, 3, 0, Math.PI * 2);
    ctx.fill();
  });
  
  // Motors and propellers - bigger
  motorAngles.forEach((angleD) => {
    const angleR = angleD * Math.PI / 180;
    const ex = Math.cos(angleR) * armLength;
    const ey = Math.sin(angleR) * armLength;
    
    // Motor housing - larger
    ctx.fillStyle = '#1a2332';
    ctx.strokeStyle = '#52677e';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(ex, ey, 6, 0, Math.PI * 2); // Increased from 4.5
    ctx.fill();
    ctx.stroke();
    
    // Motor top detail
    ctx.fillStyle = '#2a3f5f';
    ctx.beginPath();
    ctx.arc(ex, ey, 3.5, 0, Math.PI * 2);
    ctx.fill();
    
    // Propeller blur - larger spinning effect
    ctx.fillStyle = 'rgba(0, 212, 255, 0.35)';
    ctx.beginPath();
    ctx.ellipse(ex, ey, 8, 3, angleR + Math.PI/4, 0, Math.PI * 2); // Elongated
    ctx.fill();
    
    ctx.fillStyle = 'rgba(0, 212, 255, 0.35)';
    ctx.beginPath();
    ctx.ellipse(ex, ey, 8, 3, angleR - Math.PI/4, 0, Math.PI * 2);
    ctx.fill();
  });
  
  // Landing gear (small legs)
  ctx.strokeStyle = '#52677e';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(-6, bodySize - 2);
  ctx.lineTo(-6, bodySize + 3);
  ctx.moveTo(6, bodySize - 2);
  ctx.lineTo(6, bodySize + 3);
  ctx.stroke();
  
  // Center LED - larger and more visible
  ctx.fillStyle = speed > 0.3 ? "#00FFB3" : "#FF6B6B";
  ctx.beginPath();
  ctx.arc(0, 0, 3.5, 0, Math.PI * 2); // Increased from 2.5
  ctx.fill();
  
  // LED outer glow
  ctx.fillStyle = speed > 0.3 ? "rgba(0, 255, 179, 0.3)" : "rgba(255, 107, 107, 0.3)";
  ctx.beginPath();
  ctx.arc(0, 0, 6, 0, Math.PI * 2);
  ctx.fill();
  
  ctx.restore();
  
  // Altitude label
  ctx.fillStyle = "#00D4FF";
  ctx.font = "bold 11px system-ui";
  ctx.fillText(`${drone[2].toFixed(1)}m`, current[0] + 18, current[1] + 20);
}

// ── Helpers ─────────────────────────────────────────────────
function fixed(value, places = 2) {
  return Number.isFinite(value) ? value.toFixed(places) : "—";
}

function vectorText(vector) {
  return vector ? vector.map((v) => fixed(v, 2)).join(" / ") : "—";
}

function axisSeries(history, color, width = 1.8, xValues = null) {
  return AXES.map((axis, index) => ({
    name:  axis,
    data:  history.map((row) => row[index]),
    ...(xValues ? { x: xValues } : {}),
    color: [COLORS.blue, COLORS.teal, COLORS.amber][index],
    width,
  }));
}

function historyLabels(sampleCount, simTime) {
  const start = Math.max(0, simTime - Math.max(0, sampleCount - 1) * 0.1);
  return { startLabel: `${start.toFixed(0)}s`, endLabel: `${simTime.toFixed(0)}s` };
}

// ── Nav tab switching ────────────────────────────────────────
function initNavTabs(onSwitch) {
  document.querySelectorAll("[data-view-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-view-target]").forEach((b) => {
        b.classList.remove("active"); b.removeAttribute("aria-current");
      });
      document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
      btn.classList.add("active");
      btn.setAttribute("aria-current", "page");
      $(btn.dataset.viewTarget).classList.add("active");
      if (typeof onSwitch === "function") onSwitch(btn.dataset.viewTarget);
    });
  });
}
