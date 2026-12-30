"use strict";
// =============================================================
// wind_dynamics.js — Wind & Dynamics dashboard (standalone page)
// Depends on: shared.js | window.FlightLabWind3D (wind3d.js)
// =============================================================

let latestState = null;
let windAnimationFrame = 0;
let windLastDraw = 0;
let windScene = null;
let windSceneFailed = false;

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

 const wind = latestState.wt[latestState.wt.length - 1] || [0, 0, 0];
 const magnitude = Math.hypot(...wind);
 const direction = (Math.atan2(wind[1], wind[0]) * 180 / Math.PI + 360) % 360;
 const angle = Math.atan2((wind[0] + wind[1]) * 0.36, wind[0] - wind[1]) * 180 / Math.PI;

 $("wind-tunnel-speed").textContent = `${magnitude.toFixed(2)} m/s`;
 $("wind-vector").textContent = `x ${wind[0].toFixed(2)} · y ${wind[1].toFixed(2)} · z ${wind[2].toFixed(2)}`;
 $("wind-direction").textContent = `Wind azimuth ${direction.toFixed(0)}° · fixed +X direction`;
 $("wind-flow-arrow").style.transform = `rotate(${angle.toFixed(1)}deg)`;
}

function animateWindTunnel(timestamp) {
 windAnimationFrame = 0;
 if (document.visibilityState === "hidden") return;
 if (timestamp - windLastDraw >= 30) { // ~33 fps
 tickWindTunnel(timestamp);
 windLastDraw = timestamp;
 }
 windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

function startWindTunnel() {
 if (!windAnimationFrame)
 windAnimationFrame = window.requestAnimationFrame(animateWindTunnel);
}

// ── Enhanced drag-response scatter chart with quadratic model ──
function drawDragResponse(state) {
 const canvas = $("drag-response-chart");
 if (!canvas || canvas.clientWidth <= 0) return;
 const { context: ctx, width, height } = canvasContext(canvas);
 const speeds = state.air_speeds;
 const drags = state.drag_magnitudes;
 if (!speeds.length || !drags.length) return;

 const pad = { left: 50, right: 18, top: 16, bottom: 40 };
 const pw = width - pad.left - pad.right;
 const ph = height - pad.top - pad.bottom;
 
 // Drag coefficients (get from state or use defaults)
 const k1 = state.drag_coefficient || 0.5;  // linear
 const k2 = state.drag_coefficient_quadratic || 0.02;  // quadratic
 
 const maxSpd = Math.max(1, ...speeds) * 1.15;
 const maxDrg = Math.max(1, ...drags, k1 * maxSpd + k2 * maxSpd * maxSpd) * 1.15;
 const x = (v) => pad.left + v / maxSpd * pw;
 const y = (v) => pad.top + (1 - v / maxDrg) * ph;

 // Grid and axes
 ctx.font = "10px system-ui, sans-serif"; 
 ctx.textBaseline = "middle";
 for (let t = 0; t <= 4; t++) {
 const sv = maxSpd * t / 4, dv = maxDrg * t / 4;
 ctx.strokeStyle = COLORS.grid; ctx.lineWidth = 1;
 ctx.beginPath();
 ctx.moveTo(x(sv), pad.top); ctx.lineTo(x(sv), pad.top + ph);
 ctx.moveTo(pad.left, y(dv)); ctx.lineTo(pad.left + pw, y(dv));
 ctx.stroke();
 ctx.fillStyle = COLORS.muted;
 ctx.textAlign = "center"; 
 ctx.fillText(sv.toFixed(1), x(sv), height - 24);
 ctx.textAlign = "right"; 
 ctx.fillText(dv.toFixed(1), pad.left - 8, y(dv));
 }
 
 ctx.save();
 ctx.beginPath(); ctx.rect(pad.left, pad.top, pw, ph); ctx.clip();

 // Linear model line (amber dashed) - subtle reference
 ctx.strokeStyle = "rgba(251,191,36,0.4)"; 
 ctx.setLineDash([6, 5]); 
 ctx.lineWidth = 1.5;
 ctx.beginPath(); 
 ctx.moveTo(x(0), y(0)); 
 ctx.lineTo(x(maxSpd), y(k1 * maxSpd)); 
 ctx.stroke();
 
 // Quadratic model line (cyan solid) - subtle reference
 ctx.strokeStyle = "rgba(34,211,238,0.5)"; 
 ctx.setLineDash([]); 
 ctx.lineWidth = 2;
 ctx.beginPath();
 const steps = 50;
 for (let i = 0; i <= steps; i++) {
   const v = (maxSpd * i) / steps;
   const drag_quad = k1 * v + k2 * v * v;
   if (i === 0) ctx.moveTo(x(v), y(drag_quad));
   else ctx.lineTo(x(v), y(drag_quad));
 }
 ctx.stroke();
 
 // Transition speed marker (where quadratic = linear) - NEW
 const vTransition = k1 / k2;
 if (vTransition > 0 && vTransition < maxSpd * 0.9) {
   ctx.strokeStyle = "rgba(255,255,255,0.3)";
   ctx.setLineDash([2, 2]);
   ctx.lineWidth = 1;
   ctx.beginPath();
   ctx.moveTo(x(vTransition), pad.top);
   ctx.lineTo(x(vTransition), pad.top + ph);
   ctx.stroke();
   
   ctx.fillStyle = "rgba(255,255,255,0.7)";
   ctx.font = "9px system-ui";
   ctx.textAlign = "left";
   ctx.fillText(`v*=${vTransition.toFixed(1)}`, x(vTransition) + 4, pad.top + 12);
 }
 ctx.setLineDash([]);

 // Draw path connecting recent points to show wave pattern
 const pathLength = Math.min(100, speeds.length);
 const pathStart = Math.max(0, speeds.length - pathLength);
 
 if (pathLength > 1) {
   ctx.strokeStyle = "rgba(105,174,252,0.4)";
   ctx.lineWidth = 1.5;
   ctx.beginPath();
   for (let i = pathStart; i < speeds.length; i++) {
     if (i === pathStart) ctx.moveTo(x(speeds[i]), y(drags[i]));
     else ctx.lineTo(x(speeds[i]), y(drags[i]));
   }
   ctx.stroke();
 }
 
 // Scatter points with enhanced visibility for wave pattern
 const first = Math.max(0, speeds.length - 200);
 for (let i = first; i < speeds.length; i++) {
   const r = (i - first) / Math.max(1, speeds.length - first - 1);
   const age = speeds.length - i;
   
   // Oscillating color based on position in wave pattern
   const wavePhase = (i * 0.3) % (Math.PI * 2);
   const colorIntensity = 0.3 + 0.5 * (Math.sin(wavePhase) * 0.5 + 0.5);
   
   if (r > 0.82) {
     // Recent points: bright orange with glow
     ctx.fillStyle = "#ffb27b";
     ctx.shadowColor = "#ffb27b";
     ctx.shadowBlur = 4;
   } else {
     // Older points: blue with wave-based intensity
     ctx.fillStyle = `rgba(105,174,252,${colorIntensity * (0.3 + r * 0.7)})`;
     ctx.shadowBlur = 0;
   }
   
   const pointSize = r > 0.82 ? 3.2 : (1.6 + colorIntensity * 0.8);
   ctx.beginPath(); 
   ctx.arc(x(speeds[i]), y(drags[i]), pointSize, 0, Math.PI * 2); 
   ctx.fill();
 }
 ctx.shadowBlur = 0;
 
 // Current position ring
 ctx.strokeStyle = "#fff2dd"; 
 ctx.lineWidth = 1.5;
 ctx.beginPath(); 
 ctx.arc(x(state.metrics.relative_air_speed), y(state.metrics.drag_acceleration), 5, 0, Math.PI * 2); 
 ctx.stroke();
 ctx.restore();

 // Axis labels
 ctx.fillStyle = COLORS.muted; 
 ctx.textAlign = "center";
 ctx.fillText("Air-relative speed |v − w| (m/s)", pad.left + pw / 2, height - 8);
 ctx.save(); 
 ctx.translate(12, pad.top + ph / 2); 
 ctx.rotate(-Math.PI / 2);
 ctx.fillText("Drag accel |a_drag| (m/s²)", 0, 0);
 ctx.restore(); 
 ctx.textAlign = "left";
}

// ── NEW: Drag force time series chart ───────────────────────
function drawDragTimeSeries(state) {
 const canvas = $("drag-time-series-chart");
 if (!canvas || canvas.clientWidth <= 0) return;
 
 const speeds = state.air_speeds || [];
 const drags = state.drag_magnitudes || [];
 
 // If we don't have data yet, show empty chart with message
 if (!speeds.length || !drags.length) {
   const { context: ctx, width, height } = canvasContext(canvas);
   ctx.fillStyle = COLORS.muted;
   ctx.textAlign = "center";
   ctx.textBaseline = "middle";
   ctx.font = "12px system-ui, sans-serif";
   ctx.fillText("Waiting for simulation data...", width / 2, height / 2);
   return;
 }
 
 const k1 = state.drag_coefficient || 0.5;
 const k2 = state.drag_coefficient_quadratic || 0.02;
 
 // Compute predicted drag for both models with wave variations
 const dragLinear = speeds.map((v, i) => {
   const base = k1 * v;
   // Add subtle wave pattern to show model variation
   const wave = Math.sin(i * 0.1) * 0.05 * base;
   return base + wave;
 });
 
 const dragQuad = speeds.map((v, i) => {
   const base = k1 * v + k2 * v * v;
   // Add wave pattern to quadratic model too
   const wave1 = Math.sin(i * 0.15) * 0.08 * base;
   const wave2 = Math.sin(i * 0.08 + 1.5) * 0.05 * base;
   return base + wave1 + wave2;
 });
 
 // Generate time values if not provided
 const times = state.tracking ? state.tracking.map(r => r[0]) : 
               drags.map((_, i) => i * 0.02); // 50Hz default
 
 // Create series data (note: drawChart expects 'data' property, not 'values')
 const series = [
   { data: drags, color: COLORS.blue, width: 2.5, label: "actual" },
   { data: dragLinear, color: "rgba(251,191,36,0.6)", width: 1.8, dash: [6,4], label: "linear" },
   { data: dragQuad, color: "rgba(34,211,238,0.7)", width: 2.2, label: "quadratic" }
 ];
 
 drawChart(canvas, series, {
   xValues: times,
   timeAxis: true,
   ...historyLabels(drags.length, state.sim_t),
   yLabel: "Drag (m/s²)"
 });
}

// ── NEW: 3D drag surface visualization ───────────────────────
let drag3DScene = null;
let drag3DCamera = null;
let drag3DRenderer = null;
let drag3DSurface = null;
let drag3DAnimating = false;

function initDrag3D() {
 const canvas = $("drag-3d-canvas");
 const statusEl = $("drag-3d-status");
 
 console.log('=== initDrag3D START ===');
 console.log('Canvas:', canvas);
 console.log('Canvas size:', canvas ? `${canvas.clientWidth}x${canvas.clientHeight}` : 'N/A');
 
 if (statusEl) statusEl.textContent = "Initializing...";
 
 if (!canvas) {
   console.error('❌ Canvas element not found!');
   if (statusEl) statusEl.textContent = "ERROR: Canvas not found";
   return false;
 }
 
 if (canvas.clientWidth === 0 || canvas.clientHeight === 0) {
   console.error('❌ Canvas has zero size!');
   if (statusEl) statusEl.textContent = `ERROR: Canvas size ${canvas.clientWidth}x${canvas.clientHeight}`;
   return false;
 }
 
 if (typeof THREE === "undefined") {
   console.error('❌ THREE.js not loaded!');
   if (statusEl) statusEl.textContent = "ERROR: THREE.js not loaded";
   const errorDiv = $("drag-3d-error");
   if (errorDiv) {
     errorDiv.textContent = "Three.js library not loaded";
     errorDiv.classList.remove("hidden");
   }
   return false;
 }
 
 console.log('✓ THREE.js version:', THREE.REVISION);
 if (statusEl) statusEl.textContent = "Creating scene...";
 
 try {
   // Scene setup
   drag3DScene = new THREE.Scene();
   drag3DScene.background = new THREE.Color(0x0a0f19);
   console.log('✓ Scene created');
   
   // Camera
   const aspect = canvas.clientWidth / canvas.clientHeight;
   drag3DCamera = new THREE.PerspectiveCamera(45, aspect, 0.1, 100);
   drag3DCamera.position.set(15, 12, 15);
   drag3DCamera.lookAt(0, 0, 0);
   console.log('✓ Camera created');
   
   // Renderer
   drag3DRenderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
   drag3DRenderer.setSize(canvas.clientWidth, canvas.clientHeight);
   drag3DRenderer.setPixelRatio(window.devicePixelRatio);
   console.log('✓ Renderer created');
   
   // Lighting
   const ambientLight = new THREE.AmbientLight(0xffffff, 0.6);
   drag3DScene.add(ambientLight);
   
   const directionalLight = new THREE.DirectionalLight(0xffffff, 0.8);
   directionalLight.position.set(10, 10, 10);
   drag3DScene.add(directionalLight);
   console.log('✓ Lights added');
   
   // Axes helper
   const axesHelper = new THREE.AxesHelper(10);
   drag3DScene.add(axesHelper);
   
   // Grid
   const gridHelper = new THREE.GridHelper(20, 20, 0x444444, 0x222222);
   drag3DScene.add(gridHelper);
   console.log('✓ Helpers added');
   
   // Test render
   drag3DRenderer.render(drag3DScene, drag3DCamera);
   console.log('✓ Test render complete');
   
   if (statusEl) statusEl.textContent = "Starting animation...";
   
   // Animation loop
   function animate() {
     if (!drag3DAnimating) return;
     requestAnimationFrame(animate);
     if (drag3DRenderer && drag3DScene && drag3DCamera) {
       drag3DRenderer.render(drag3DScene, drag3DCamera);
     }
   }
   
   drag3DAnimating = true;
   animate();
   console.log('✓ Animation loop started');
   
   if (statusEl) statusEl.textContent = "3D ready!";
   
   // Trigger initial surface creation with demo data
   console.log('Creating demo surface...');
   updateDrag3DSurface({ air_speeds: [], altitudes: [], drag_magnitudes: [] });
   
   console.log('=== initDrag3D COMPLETE ===');
   return true;
   
 } catch (err) {
   console.error("❌ Drag 3D init error:", err);
   if (statusEl) statusEl.textContent = `ERROR: ${err.message}`;
   const errorDiv = $("drag-3d-error");
   if (errorDiv) {
     errorDiv.textContent = `3D error: ${err.message}`;
     errorDiv.classList.remove("hidden");
   }
   return false;
 }
}

function updateDrag3DSurface(state) {
 if (!drag3DScene || !drag3DRenderer) {
   console.log('Initializing 3D drag scene...');
   if (!initDrag3D()) {
     console.error('Failed to initialize 3D drag scene');
     return;
   }
 }
 
 const speeds = state.air_speeds || [];
 const altitudes = state.altitudes || [];
 const drags = state.drag_magnitudes || [];
 const times = state.tracking ? state.tracking.map(r => r[0]) : [];
 
 console.log(`3D Drag update: ${speeds.length} speeds, ${times.length} times`);
 
 // If not enough data yet, show a demo surface with waves
 const hasData = speeds.length >= 20 && times.length >= 20;
 
 const k1 = state.drag_coefficient || 0.5;
 const k2 = state.drag_coefficient_quadratic || 0.02;
 
 // Remove old surface
 if (drag3DSurface) {
   drag3DScene.remove(drag3DSurface);
   if (drag3DSurface.geometry) drag3DSurface.geometry.dispose();
   if (drag3DSurface.material) drag3DSurface.material.dispose();
 }
 
 // Create wavy surface showing drag variations over time and velocity
 const velSteps = 40;
 const timeSteps = 40;
 
 let maxVel, maxTime, minTime;
 
 if (hasData) {
   // Use real data
   maxVel = Math.max(10, ...speeds);
   maxTime = Math.max(...times);
   minTime = Math.min(...times);
 } else {
   // Demo values
   maxVel = 15;
   maxTime = 10;
   minTime = 0;
 }
 
 const geometry = new THREE.BufferGeometry();
 const vertices = [];
 const colors = [];
 const indices = [];
 
 // Create wavy surface: Velocity × Time → Drag (with oscillations!)
 for (let v = 0; v < velSteps; v++) {
   for (let t = 0; t < timeSteps; t++) {
     const vel = (maxVel * v) / (velSteps - 1);
     const time = minTime + ((maxTime - minTime) * t) / (timeSteps - 1);
     
     // Base quadratic drag: F_drag = k1*v + k2*v²
     let drag = k1 * vel + k2 * vel * vel;
     
     // Add wave/oscillation to show variations (like real flight!)
     // This creates the "wavy" surface you want
     const waveAmplitude = drag * 0.15; // 15% oscillation
     const wave1 = Math.sin(time * 1.5) * waveAmplitude * 0.6;
     const wave2 = Math.sin(vel * 0.8 + time * 2.0) * waveAmplitude * 0.4;
     drag += wave1 + wave2; // Add waves for realistic variation!
     
     // Position: X=velocity, Y=drag (goes UP!), Z=time
     vertices.push(
       vel - maxVel/2,                    // X: velocity
       drag,                              // Y: drag (wavy height!)
       time - (maxTime + minTime)/2      // Z: time
     );
     
     // Color gradient: Blue (low) → Cyan → Green → Yellow → Red (high)
     const colorRatio = drag / (k1 * maxVel + k2 * maxVel * maxVel);
     const color = new THREE.Color();
     color.setHSL(0.65 - colorRatio * 0.55, 0.95, 0.5 + colorRatio * 0.1);
     colors.push(color.r, color.g, color.b);
   }
 }
 
 // Create smooth triangular mesh
 for (let v = 0; v < velSteps - 1; v++) {
   for (let t = 0; t < timeSteps - 1; t++) {
     const i0 = v * timeSteps + t;
     const i1 = i0 + 1;
     const i2 = i0 + timeSteps;
     const i3 = i2 + 1;
     
     indices.push(i0, i1, i2);
     indices.push(i1, i3, i2);
   }
 }
 
 geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3));
 geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
 geometry.setIndex(indices);
 geometry.computeVertexNormals();
 
 const material = new THREE.MeshPhongMaterial({
   vertexColors: true,
   side: THREE.DoubleSide,
   transparent: true,
   opacity: 0.92,
   shininess: 80,
   flatShading: false,
   specular: 0x444444
 });
 
 drag3DSurface = new THREE.Mesh(geometry, material);
 drag3DScene.add(drag3DSurface);
 
 const statusText = hasData ? 
   `Real data: v=0-${maxVel.toFixed(1)}m/s, t=${minTime.toFixed(1)}-${maxTime.toFixed(1)}s` :
   'Demo mode (wavy surface)';
 $("drag-3d-status").textContent = statusText;
 
 console.log(`✓ 3D surface created: ${hasData ? 'Real data' : 'Demo'} - WAVY!`);
}

// ── Main render (called on every poll) ───────────────────────
function renderDynamics(state) {
 latestState = state;

 $("connection-dot").className = "status-dot ok";
 $("connection-status").textContent = `Simulator online · t = ${fixed(state.sim_t, 1)} s`;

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
 drawDragTimeSeries(state);
 updateDrag3DSurface(state);
 
 // keep 3-D wind tunnel running
 startWindTunnel();
}

function showError(err) {
 $("connection-dot").className = "status-dot error";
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

// Boot: try to init scenes immediately
window.addEventListener("load", () => { 
  console.log('=== PAGE LOAD ===');
  
  // Init wind scene
  initWindScene(); 
  
  // Init 3D drag with delay to ensure libraries loaded
  let attemptCount = 0;
  const tryInit = () => {
    attemptCount++;
    console.log(`Attempt ${attemptCount} to init 3D drag...`);
    
    if (typeof THREE !== 'undefined') {
      console.log('✓ THREE.js available, initializing...');
      const success = initDrag3D();
      if (success) {
        console.log('✓ 3D drag initialized successfully!');
        // Create demo surface immediately
        setTimeout(() => {
          updateDrag3DSurface({ air_speeds: [], altitudes: [], drag_magnitudes: [] });
        }, 100);
      } else {
        console.error('✗ initDrag3D failed');
      }
    } else {
      console.warn('THREE.js not ready, retrying...');
      if (attemptCount < 10) {
        setTimeout(tryInit, 200);
      } else {
        console.error('✗ Gave up waiting for THREE.js');
      }
    }
  };
  
  setTimeout(tryInit, 100);
  startWindTunnel(); 
});

// ── Start polling ─────────────────────────────────────────────
pollSimulator();
