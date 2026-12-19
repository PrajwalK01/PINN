"use strict";

(() => {
  const STRIDE = 11;
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0]
  ];
  const length = (a) => Math.hypot(a[0], a[1], a[2]);
  const normalize = (a) => {
    const magnitude = length(a) || 1;
    return [a[0] / magnitude, a[1] / magnitude, a[2] / magnitude];
  };
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const scale = (a, factor) => [a[0] * factor, a[1] * factor, a[2] * factor];

  function pushVertex(output, position, normal, color, size = 1) {
    output.push(
      position[0], position[1], position[2],
      normal[0], normal[1], normal[2],
      color[0], color[1], color[2], color[3],
      size
    );
  }

  function addTriangle(output, a, b, c, color) {
    const normal = normalize(cross(
      [b[0] - a[0], b[1] - a[1], b[2] - a[2]],
      [c[0] - a[0], c[1] - a[1], c[2] - a[2]]
    ));
    pushVertex(output, a, normal, color);
    pushVertex(output, b, normal, color);
    pushVertex(output, c, normal, color);
  }

  function addQuad(output, a, b, c, d, color) {
    addTriangle(output, a, b, c, color);
    addTriangle(output, a, c, d, color);
  }

  function addLine(output, a, b, color, size = 1) {
    const normal = [0, 0, 0];
    pushVertex(output, a, normal, color, size);
    pushVertex(output, b, normal, color, size);
  }

  function addBox(output, min, max, color) {
    const [x0, y0, z0] = min;
    const [x1, y1, z1] = max;
    const points = [
      [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
      [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]
    ];
    for (const [a, b, c, d] of [
      [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
      [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]
    ]) {
      addQuad(output, points[a], points[b], points[c], points[d], color);
    }
  }

  function addEllipsoid(output, center, radii, color, segments = 18, rings = 10) {
    for (let ring = 0; ring < rings; ring += 1) {
      const phi0 = Math.PI * ring / rings;
      const phi1 = Math.PI * (ring + 1) / rings;
      for (let segment = 0; segment < segments; segment += 1) {
        const theta0 = Math.PI * 2 * segment / segments;
        const theta1 = Math.PI * 2 * (segment + 1) / segments;
        const point = (phi, theta) => [
          center[0] + radii[0] * Math.sin(phi) * Math.cos(theta),
          center[1] + radii[1] * Math.sin(phi) * Math.sin(theta),
          center[2] + radii[2] * Math.cos(phi)
        ];
        const a = point(phi0, theta0);
        const b = point(phi1, theta0);
        const c = point(phi1, theta1);
        const d = point(phi0, theta1);
        addTriangle(output, a, b, d, color);
        addTriangle(output, b, c, d, color);
      }
    }
  }

  function addCylinder(output, start, end, radius, color, segments = 8) {
    const axis = normalize([
      end[0] - start[0],
      end[1] - start[1],
      end[2] - start[2]
    ]);
    const helper = Math.abs(axis[2]) < 0.9 ? [0, 0, 1] : [0, 1, 0];
    const u = normalize(cross(axis, helper));
    const v = normalize(cross(axis, u));
    const ringPoint = (center, angle) => add(center, add(
      scale(u, Math.cos(angle) * radius),
      scale(v, Math.sin(angle) * radius)
    ));
    for (let index = 0; index < segments; index += 1) {
      const angle0 = Math.PI * 2 * index / segments;
      const angle1 = Math.PI * 2 * (index + 1) / segments;
      const a = ringPoint(start, angle0);
      const b = ringPoint(start, angle1);
      const c = ringPoint(end, angle1);
      const d = ringPoint(end, angle0);
      addQuad(output, a, b, c, d, color);
      addTriangle(output, start, b, a, color);
      addTriangle(output, end, d, c, color);
    }
  }

  function addWing(output, side, span, color, xOffset = 0, chordScale = 1) {
    const rootLeading = [xOffset + 0.45 * chordScale, side * 0.28, 0.18];
    const rootTrailing = [xOffset - 1.0 * chordScale, side * 0.28, 0.12];
    const tipLeading = [xOffset + 0.12 * chordScale, side * span, 0.08];
    const tipTrailing = [xOffset - 0.52 * chordScale, side * span, 0.08];
    const topOffset = 0.055;
    const bottomOffset = -0.055;
    const lift = (point, offset) => [point[0], point[1], point[2] + offset];
    const top = [rootLeading, tipLeading, tipTrailing, rootTrailing].map((p) => lift(p, topOffset));
    const bottom = [rootLeading, rootTrailing, tipTrailing, tipLeading].map((p) => lift(p, bottomOffset));
    addQuad(output, top[0], top[1], top[2], top[3], color);
    addQuad(output, bottom[0], bottom[1], bottom[2], bottom[3], [0.055, 0.16, 0.23, 1]);
    for (let index = 0; index < 4; index += 1) {
      const next = (index + 1) % 4;
      addQuad(output, top[index], bottom[index], bottom[next], top[next], [0.12, 0.42, 0.53, 1]);
    }
  }

  function buildAirframe() {
    const mesh = [];
    // Larger motor positions for bigger drone
    const motors = [
      [0.95, -3.4, 0.32], [0.95, 3.4, 0.32],
      [-1.35, -3.3, 0.32], [-1.35, 3.3, 0.32]
    ];
    
    // Main wings - larger and more pronounced
    addWing(mesh, -1, 5.2, [0.055, 0.32, 0.42, 1]);
    addWing(mesh, 1, 5.2, [0.065, 0.37, 0.47, 1]);
    
    // Tail wings - larger
    addWing(mesh, -1, 1.5, [0.08, 0.28, 0.38, 1], -2.4, 0.6);
    addWing(mesh, 1, 1.5, [0.08, 0.28, 0.38, 1], -2.4, 0.6);
    
    // Main fuselage - larger and more robust
    addEllipsoid(mesh, [-0.1, 0, 0.38], [2.6, 0.45, 0.36], [0.68, 0.82, 0.88, 1], 24, 12);
    
    // Cockpit/sensor dome - larger
    addEllipsoid(mesh, [0.7, 0, 0.68], [0.9, 0.35, 0.3], [0.22, 0.75, 0.88, 1], 20, 10);
    
    // Nose cone - larger
    addEllipsoid(mesh, [2.1, 0, 0.4], [0.65, 0.26, 0.2], [1.0, 0.7, 0.28, 1], 18, 10);
    
    // Vertical stabilizer - taller and stronger
    addBox(mesh, [-2.6, -0.1, 0.42], [-2.3, 0.1, 1.5], [0.1, 0.28, 0.4, 1]);
    
    // Tail section - more robust
    addBox(mesh, [-2.2, -0.28, 0.32], [-2.0, 0.28, 0.56], [0.4, 0.82, 0.9, 1]);
    
    // Central structural beam - stronger carbon fiber look
    addBox(mesh, [-0.8, -0.15, 0.3], [0.8, 0.15, 0.46], [0.15, 0.18, 0.22, 1]);
    
    // Motor arms - thicker and more structural
    for (const motor of motors) {
      // Structural arm from center to motor
      addCylinder(mesh, [motor[0] * 0.3, motor[1] * 0.22, 0.26], motor, 0.11, [0.38, 0.52, 0.62, 1], 8);
      
      // Motor housing - larger
      addCylinder(mesh, [motor[0], motor[1], 0.16], [motor[0], motor[1], 0.62], 0.26, [0.18, 0.26, 0.34, 1], 12);
      
      // Motor cap - larger
      addEllipsoid(mesh, [motor[0], motor[1], 0.68], [0.18, 0.18, 0.14], [0.32, 0.88, 0.98, 1], 12, 8);
      
      // Motor joint/hub at center
      addEllipsoid(mesh, [motor[0] * 0.3, motor[1] * 0.22, 0.26], [0.14, 0.14, 0.12], [0.42, 0.56, 0.65, 1], 10, 6);
    }
    
    // Landing gear struts - stronger
    addCylinder(mesh, [-0.4, -0.65, -0.08], [-0.4, -0.65, 0.3], 0.038, [0.42, 0.6, 0.7, 1], 8);
    addCylinder(mesh, [-0.4, 0.65, -0.08], [-0.4, 0.65, 0.3], 0.038, [0.42, 0.6, 0.7, 1], 8);
    addCylinder(mesh, [0.3, -0.65, -0.08], [0.3, -0.65, 0.3], 0.038, [0.42, 0.6, 0.7, 1], 8);
    addCylinder(mesh, [0.3, 0.65, -0.08], [0.3, 0.65, 0.3], 0.038, [0.42, 0.6, 0.7, 1], 8);
    
    // Landing skids - wider and more robust
    addCylinder(mesh, [-0.4, -0.75, -0.08], [0.3, -0.75, -0.08], 0.045, [0.45, 0.62, 0.72, 1], 6);
    addCylinder(mesh, [-0.4, 0.75, -0.08], [0.3, 0.75, -0.08], 0.045, [0.45, 0.62, 0.72, 1], 6);
    
    return { mesh, motors };
  }

  function buildTunnel() {
    const lines = [];
    const extent = 13;
    const frame = [0.15, 0.34, 0.46, 0.58];
    for (const y of [-extent, extent]) {
      for (const z of [-extent, extent]) addLine(lines, [-extent, y, z], [extent, y, z], frame);
    }
    for (const x of [-extent, extent]) {
      for (const z of [-extent, extent]) addLine(lines, [x, -extent, z], [x, extent, z], frame);
      for (const y of [-extent, extent]) addLine(lines, [x, y, -extent], [x, y, extent], frame);
    }
    for (const x of [-9, 0, 9]) {
      for (const y of [-extent, extent]) addLine(lines, [x, y, -extent], [x, y, extent], [0.14, 0.29, 0.4, 0.28]);
      for (const z of [-extent, extent]) addLine(lines, [x, -extent, z], [x, extent, z], [0.14, 0.29, 0.4, 0.28]);
    }
    for (let coordinate = -12; coordinate <= 12; coordinate += 3) {
      const color = coordinate === 0 ? [0.25, 0.53, 0.64, 0.36] : [0.12, 0.26, 0.36, 0.25];
      addLine(lines, [-extent, coordinate, -4.5], [extent, coordinate, -4.5], color);
      addLine(lines, [coordinate, -extent, -4.5], [coordinate, extent, -4.5], color);
    }
    addLine(lines, [0, 0, -4.5], [5, 0, -4.5], [1, 0.65, 0.25, 0.9], 1.5);
    addLine(lines, [0, 0, -4.5], [0, 5, -4.5], [0.35, 0.91, 0.77, 0.9], 1.5);
    addLine(lines, [0, 0, -4.5], [0, 0, 1.5], [0.66, 0.56, 1, 0.9], 1.5);
    return lines;
  }

  function buildTelemetryWorld() {
    const lines = [];
    const extent = 16;
    for (let coordinate = -extent; coordinate <= extent; coordinate += 2) {
      const major = coordinate % 4 === 0;
      const color = major ? [0.14, 0.35, 0.45, 0.42] : [0.08, 0.2, 0.28, 0.3];
      addLine(lines, [-extent, coordinate, -0.85], [extent, coordinate, -0.85], color);
      addLine(lines, [coordinate, -extent, -0.85], [coordinate, extent, -0.85], color);
    }
    addLine(lines, [0, 0, -0.85], [7, 0, -0.85], [1, 0.42, 0.22, 0.9], 1.5);
    addLine(lines, [0, 0, -0.85], [0, -7, -0.85], [0.3, 0.65, 1, 0.9], 1.5);
    addLine(lines, [0, 0, -0.85], [0, 0, 2.5], [0.3, 0.92, 0.74, 0.95], 1.5);
    return new Float32Array(lines);
  }

  function buildTelemetryQuadrotor() {
    const mesh = [];
    const motors = [
      [0.72, 0.72, 0.12], [0.72, -0.72, 0.12],
      [-0.72, 0.72, 0.12], [-0.72, -0.72, 0.12]
    ];
    addEllipsoid(mesh, [0, 0, 0.08], [0.42, 0.3, 0.18], [0.62, 0.78, 0.84, 1]);
    addEllipsoid(mesh, [0.24, 0, 0.16], [0.2, 0.22, 0.13], [0.11, 0.76, 0.9, 1]);
    addBox(mesh, [0.34, -0.1, 0.1], [0.47, 0.1, 0.24], [1, 0.55, 0.2, 1]);
    addBox(mesh, [-0.31, -0.33, 0.08], [-0.2, 0.33, 0.17], [0.24, 0.39, 0.51, 1]);
    for (let index = 0; index < motors.length; index += 1) {
      const motor = motors[index];
      addCylinder(mesh, [0, 0, 0.08], [motor[0], motor[1], motor[2]], 0.045, [0.31, 0.48, 0.59, 1]);
      addCylinder(mesh, [motor[0], motor[1], 0.06], [motor[0], motor[1], 0.2], 0.11, [0.12, 0.23, 0.31, 1]);
      addEllipsoid(mesh, [motor[0], motor[1], 0.23], [0.1, 0.1, 0.08], [0.3, 0.88, 0.94, 1], 12, 7);
    }
    addCylinder(mesh, [-0.2, -0.48, -0.06], [-0.2, 0.48, -0.06], 0.025, [0.39, 0.57, 0.66, 1]);
    addCylinder(mesh, [-0.2, -0.48, -0.06], [-0.2, -0.48, 0.06], 0.025, [0.39, 0.57, 0.66, 1]);
    addCylinder(mesh, [-0.2, 0.48, -0.06], [-0.2, 0.48, 0.06], 0.025, [0.39, 0.57, 0.66, 1]);

    const propellers = [];
    for (const [x, y, z] of motors) {
      for (let segment = 0; segment < 28; segment += 1) {
        const angle0 = Math.PI * 2 * segment / 28;
        const angle1 = Math.PI * 2 * (segment + 1) / 28;
        addLine(propellers,
          [x + Math.cos(angle0) * 0.42, y + Math.sin(angle0) * 0.42, z + 0.13],
          [x + Math.cos(angle1) * 0.42, y + Math.sin(angle1) * 0.42, z + 0.13],
          [0.25, 0.82, 0.95, 0.62]
        );
      }
    }
    return { mesh: new Float32Array(mesh), propellers: new Float32Array(propellers) };
  }

  function buildTelemetryTrail(samples, scaleFactor) {
    if (samples.length < 2) return new Float32Array(0);
    const current = samples[samples.length - 1];
    const lines = [];
    const points = samples.map((sample) => [
      (sample[0] - current[0]) * scaleFactor,
      -(sample[1] - current[1]) * scaleFactor,
      (sample[2] - current[2]) * scaleFactor
    ]);
    for (let index = 1; index < points.length; index += 1) {
      const age = index / (points.length - 1);
      addLine(lines, points[index - 1], points[index], [
        0.12 + age * 0.18,
        0.42 + age * 0.48,
        0.58 + age * 0.38,
        0.16 + age * 0.76
      ]);
    }
    return new Float32Array(lines);
  }

  function buildTelemetryPulse(timestamp) {
    const lines = [];
    const phase = (timestamp % 1900) / 1900;
    const radius = 0.72 + phase * 1.25;
    const alpha = 0.58 * (1 - phase);
    for (let segment = 0; segment < 64; segment += 1) {
      const angle0 = Math.PI * 2 * segment / 64;
      const angle1 = Math.PI * 2 * (segment + 1) / 64;
      addLine(lines,
        [Math.cos(angle0) * radius, Math.sin(angle0) * radius, -0.72],
        [Math.cos(angle1) * radius, Math.sin(angle1) * radius, -0.72],
        [0.18, 0.82, 1, alpha]
      );
    }
    return new Float32Array(lines);
  }

  function rotatePoint(point, pose) {
    const cy = Math.cos(pose.yaw);
    const sy = Math.sin(pose.yaw);
    const cp = Math.cos(pose.pitch);
    const sp = Math.sin(pose.pitch);
    const cr = Math.cos(pose.roll);
    const sr = Math.sin(pose.roll);
    const x = point[0] * cy - point[1] * sy;
    const y = point[0] * sy + point[1] * cy;
    const pitchedX = x * cp + point[2] * sp;
    const pitchedZ = -x * sp + point[2] * cp;
    return [
      pitchedX,
      y * cr - pitchedZ * sr,
      y * sr + pitchedZ * cr + pose.altitude
    ];
  }

  function transformVertices(source, pose) {
    const transformed = new Float32Array(source.length);
    for (let index = 0; index < source.length; index += STRIDE) {
      const point = rotatePoint(source.slice(index, index + 3), pose);
      const normal = rotatePoint(source.slice(index + 3, index + 6), { ...pose, altitude: 0 });
      transformed.set(point, index);
      transformed.set(normal, index + 3);
      transformed.set(source.slice(index + 6, index + STRIDE), index + 6);
    }
    return transformed;
  }

  function multiplyMatrix(a, b) {
    const result = new Float32Array(16);
    for (let column = 0; column < 4; column += 1) {
      for (let row = 0; row < 4; row += 1) {
        let value = 0;
        for (let inner = 0; inner < 4; inner += 1) {
          value += a[inner * 4 + row] * b[column * 4 + inner];
        }
        result[column * 4 + row] = value;
      }
    }
    return result;
  }

  function perspective(fov, aspect, near, far) {
    const f = 1 / Math.tan(fov / 2);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) / (near - far), -1,
      0, 0, (2 * far * near) / (near - far), 0
    ]);
  }

  function lookAt(eye, target, up) {
    const z = normalize([eye[0] - target[0], eye[1] - target[1], eye[2] - target[2]]);
    const x = normalize(cross(up, z));
    const y = cross(z, x);
    return new Float32Array([
      x[0], y[0], z[0], 0,
      x[1], y[1], z[1], 0,
      x[2], y[2], z[2], 0,
      -dot(x, eye), -dot(y, eye), -dot(z, eye), 1
    ]);
  }

  function compileShader(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const message = gl.getShaderInfoLog(shader);
      gl.deleteShader(shader);
      throw new Error(`WebGL shader compilation failed: ${message}`);
    }
    return shader;
  }

  function createProgram(gl) {
    const vertexSource = `
      attribute vec3 aPosition;
      attribute vec3 aNormal;
      attribute vec4 aColor;
      attribute float aSize;
      uniform mat4 uViewProjection;
      uniform float uPixelRatio;
      varying vec3 vNormal;
      varying vec4 vColor;
      void main() {
        gl_Position = uViewProjection * vec4(aPosition, 1.0);
        gl_PointSize = aSize * uPixelRatio;
        vNormal = aNormal;
        vColor = aColor;
      }
    `;
    const fragmentSource = `
      precision mediump float;
      uniform float uRoundPoints;
      varying vec3 vNormal;
      varying vec4 vColor;
      void main() {
        if (uRoundPoints > 0.5) {
          vec2 centered = gl_PointCoord * 2.0 - 1.0;
          float radius = dot(centered, centered);
          if (radius > 1.0) discard;
          float alpha = 1.0 - smoothstep(0.65, 1.0, radius);
          gl_FragColor = vec4(vColor.rgb, vColor.a * alpha);
        } else {
          float normalLength = length(vNormal);
          float diffuse = normalLength > 0.1
            ? max(dot(normalize(vNormal), normalize(vec3(-0.4, -0.55, 0.8))), 0.0)
            : 1.0;
          float lighting = normalLength > 0.1 ? 0.42 + 0.58 * diffuse : 1.0;
          gl_FragColor = vec4(vColor.rgb * lighting, vColor.a);
        }
      }
    `;
    const program = gl.createProgram();
    gl.attachShader(program, compileShader(gl, gl.VERTEX_SHADER, vertexSource));
    gl.attachShader(program, compileShader(gl, gl.FRAGMENT_SHADER, fragmentSource));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(`WebGL program linking failed: ${gl.getProgramInfoLog(program)}`);
    }
    return program;
  }

  function mixColor(a, b, amount) {
    return [
      a[0] + (b[0] - a[0]) * amount,
      a[1] + (b[1] - a[1]) * amount,
      a[2] + (b[2] - a[2]) * amount,
      a[3] + (b[3] - a[3]) * amount
    ];
  }

  class WindFieldScene {
    constructor(canvas) {
      this.canvas = canvas;
      this.gl = canvas.getContext("webgl", {
        alpha: false,
        antialias: true,
        powerPreference: "high-performance"
      });
      if (!this.gl) throw new Error("This browser does not provide WebGL.");
      this.gl.getExtension("OES_standard_derivatives");
      this.program = createProgram(this.gl);
      this.attributes = {
        position: this.gl.getAttribLocation(this.program, "aPosition"),
        normal: this.gl.getAttribLocation(this.program, "aNormal"),
        color: this.gl.getAttribLocation(this.program, "aColor"),
        size: this.gl.getAttribLocation(this.program, "aSize")
      };
      this.uniforms = {
        viewProjection: this.gl.getUniformLocation(this.program, "uViewProjection"),
        pixelRatio: this.gl.getUniformLocation(this.program, "uPixelRatio"),
        roundPoints: this.gl.getUniformLocation(this.program, "uRoundPoints")
      };
      this.buffer = this.gl.createBuffer();
      this.tunnel = new Float32Array(buildTunnel());
      const airframe = buildAirframe();
      this.airframe = new Float32Array(airframe.mesh);
      this.motors = airframe.motors;
      this.particles = [];
      this.randomState = 70231;
      this.flowDirection = [1, 0, 0];
      this.lastTimestamp = 0;
      this.lastPoseYaw = 0;
      this.lastPosePitch = 0;
      this.lastPoseRoll = 0;
      this.minViewDistance = 13;
      this.view = { yaw: -0.72, pitch: 0.32, distance: 25 };
      this.pointer = null;
      for (let index = 0; index < 420; index += 1) {
        const particle = { position: [0, 0, 0], seed: index * 0.754877666 };
        this.particles.push(particle);
        this.spawnParticle(particle, this.flowDirection);
      }
      this.installControls();
      this.gl.enable(this.gl.DEPTH_TEST);
      this.gl.enable(this.gl.BLEND);
      this.gl.blendFunc(this.gl.SRC_ALPHA, this.gl.ONE_MINUS_SRC_ALPHA);
      this.gl.clearColor(0.025, 0.06, 0.09, 1);
    }

    random() {
      this.randomState = (this.randomState * 1664525 + 1013904223) >>> 0;
      return this.randomState / 4294967296;
    }

    basis(direction) {
      const reference = Math.abs(direction[2]) < 0.9 ? [0, 0, 1] : [0, 1, 0];
      const side = normalize(cross(direction, reference));
      return { side, up: normalize(cross(side, direction)) };
    }

    spawnParticle(particle, direction) {
      const { side, up } = this.basis(direction);
      particle.position = add(
        scale(direction, -10.5),
        add(scale(side, (this.random() - 0.5) * 8.6), scale(up, (this.random() - 0.5) * 8.6))
      );
    }

    installControls() {
      this.canvas.style.touchAction = "none";
      this.canvas.addEventListener("pointerdown", (event) => {
        this.pointer = { x: event.clientX, y: event.clientY };
        this.canvas.setPointerCapture(event.pointerId);
        this.canvas.classList.add("is-dragging");
      });
      this.canvas.addEventListener("pointermove", (event) => {
        if (!this.pointer) return;
        const dx = event.clientX - this.pointer.x;
        const dy = event.clientY - this.pointer.y;
        this.pointer = { x: event.clientX, y: event.clientY };
        this.view.yaw -= dx * 0.008;
        this.view.pitch = clamp(this.view.pitch + dy * 0.006, -0.18, 1.18);
      });
      const releasePointer = () => {
        this.pointer = null;
        this.canvas.classList.remove("is-dragging");
      };
      this.canvas.addEventListener("pointerup", releasePointer);
      this.canvas.addEventListener("pointercancel", releasePointer);
      this.canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        this.view.distance = clamp(this.view.distance * Math.exp(event.deltaY * 0.001), this.minViewDistance, 42);
      }, { passive: false });
      this.canvas.addEventListener("keydown", (event) => {
        const step = event.shiftKey ? 0.18 : 0.08;
        if (event.key === "ArrowLeft") this.view.yaw -= step;
        else if (event.key === "ArrowRight") this.view.yaw += step;
        else if (event.key === "ArrowUp") this.view.pitch = clamp(this.view.pitch + step, -0.18, 1.18);
        else if (event.key === "ArrowDown") this.view.pitch = clamp(this.view.pitch - step, -0.18, 1.18);
        else if (event.key === "+" || event.key === "=") this.view.distance = clamp(this.view.distance - 1, this.minViewDistance, 42);
        else if (event.key === "-") this.view.distance = clamp(this.view.distance + 1, this.minViewDistance, 42);
        else if (event.key === "Home") this.resetView();
        else return;
        event.preventDefault();
      });
    }

    resetView() {
      this.view = { yaw: -0.72, pitch: 0.32, distance: 25 };
    }

    resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(1, Math.round(this.canvas.clientWidth * ratio));
      const height = Math.max(1, Math.round(this.canvas.clientHeight * ratio));
      if (this.canvas.width !== width || this.canvas.height !== height) {
        this.canvas.width = width;
        this.canvas.height = height;
      }
      this.gl.viewport(0, 0, width, height);
      return ratio;
    }

    cameraMatrix() {
      const { yaw, pitch, distance } = this.view;
      const horizontal = distance * Math.cos(pitch);
      const eye = [
        horizontal * Math.cos(yaw),
        horizontal * Math.sin(yaw),
        distance * Math.sin(pitch)
      ];
      const view = lookAt(eye, [0, 0, 0], [0, 0, 1]);
      const projection = perspective(Math.PI / 4.2, this.canvas.width / this.canvas.height, 0.1, 100);
      return multiplyMatrix(projection, view);
    }

    draw(vertices, mode, pointMode, pixelRatio, usage = this.gl.DYNAMIC_DRAW) {
      if (!vertices.length) return;
      const gl = this.gl;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
      gl.bufferData(gl.ARRAY_BUFFER, vertices, usage);
      gl.vertexAttribPointer(this.attributes.position, 3, gl.FLOAT, false, STRIDE * 4, 0);
      gl.vertexAttribPointer(this.attributes.normal, 3, gl.FLOAT, false, STRIDE * 4, 3 * 4);
      gl.vertexAttribPointer(this.attributes.color, 4, gl.FLOAT, false, STRIDE * 4, 6 * 4);
      gl.vertexAttribPointer(this.attributes.size, 1, gl.FLOAT, false, STRIDE * 4, 10 * 4);
      gl.uniform1f(this.uniforms.roundPoints, pointMode ? 1 : 0);
      gl.uniform1f(this.uniforms.pixelRatio, pixelRatio);
      gl.drawArrays(mode, 0, vertices.length / STRIDE);
    }

    rotorVertices(timestamp, pose) {
      const lines = [];
      for (let index = 0; index < this.motors.length; index += 1) {
        const [x, y, z] = this.motors[index];
        const color = [0.32, 0.82, 0.94, 0.38];
        const segments = 32;
        const propRadius = 1.1; // Larger propellers
        
        // Propeller blur disc
        for (let segment = 0; segment < segments; segment += 1) {
          const a0 = Math.PI * 2 * segment / segments;
          const a1 = Math.PI * 2 * (segment + 1) / segments;
          addLine(lines,
            [x + Math.cos(a0) * propRadius, y + Math.sin(a0) * propRadius, z + 0.16],
            [x + Math.cos(a1) * propRadius, y + Math.sin(a1) * propRadius, z + 0.16],
            color
          );
        }
        
        // Spinning blades
        const spin = timestamp * (index % 2 ? -0.018 : 0.018);
        for (let blade = 0; blade < 2; blade += 1) {
          const angle = spin + blade * Math.PI;
          addLine(lines,
            [x - Math.cos(angle) * 0.95, y - Math.sin(angle) * 0.95, z + 0.18],
            [x + Math.cos(angle) * 0.95, y + Math.sin(angle) * 0.95, z + 0.18],
            [0.8, 0.95, 1, 0.94],
            2.0
          );
        }
      }
      return transformVertices(lines, pose);
    }

    advanceParticles(direction, speed, yaw, timestamp, delta) {
      const smooth = 1 - Math.exp(-delta * 1.8);
      this.flowDirection = normalize(add(
        scale(this.flowDirection, 1 - smooth),
        scale(direction, smooth)
      ));
      const { side, up } = this.basis(this.flowDirection);
      const tailData = [];
      const pointData = [];
      const flowSpeed = Math.min(7, speed * 0.9);
      const warm = clamp((speed - 2.1) / 3.2, 0, 1);
      const baseColor = mixColor([0.11, 0.76, 1, 0.8], [1, 0.56, 0.26, 0.9], warm);
      for (let index = 0; index < this.particles.length; index += 1) {
        const particle = this.particles[index];
        const position = particle.position;
        const axial = dot(position, this.flowDirection);
        const local = [
          position[0] * Math.cos(yaw) + position[1] * Math.sin(yaw),
          -position[0] * Math.sin(yaw) + position[1] * Math.cos(yaw),
          position[2]
        ];
        const q = Math.sqrt((local[0] / 2.4) ** 2 + (local[1] / 4.2) ** 2 + (local[2] / 0.9) ** 2);
        const shell = Math.exp(-(((q - 1) / 0.34) ** 2));
        const localNormal = normalize([
          local[0] / (2.4 ** 2),
          local[1] / (4.2 ** 2),
          local[2] / (0.9 ** 2)
        ]);
        const normal = [
          localNormal[0] * Math.cos(yaw) - localNormal[1] * Math.sin(yaw),
          localNormal[0] * Math.sin(yaw) + localNormal[1] * Math.cos(yaw),
          localNormal[2]
        ];
        let velocity = scale(this.flowDirection, flowSpeed);
        velocity = add(velocity, scale(normal, flowSpeed * shell * 1.8));
        if (axial > 0) {
          const radial = [
            position[0] - this.flowDirection[0] * axial,
            position[1] - this.flowDirection[1] * axial,
            position[2] - this.flowDirection[2] * axial
          ];
          const wake = Math.exp(-axial / 7 - length(radial) / 4);
          const swirl = normalize(cross(this.flowDirection, radial));
          const pulse = Math.sin(timestamp * 0.002 + particle.seed * 13);
          velocity = add(velocity, scale(swirl, pulse * flowSpeed * wake * 0.2));
          velocity = add(velocity, scale(up, Math.sin(timestamp * 0.0017 + particle.seed * 7) * flowSpeed * wake * 0.035));
        }
        const previous = [...position];
        particle.position = add(position, scale(velocity, delta));
        const along = dot(particle.position, this.flowDirection);
        const across = dot(particle.position, side);
        const vertical = dot(particle.position, up);
        if (along > 12 || Math.abs(across) > 6.8 || Math.abs(vertical) > 6.8) {
          this.spawnParticle(particle, this.flowDirection);
          continue;
        }
        const localSpeed = length(velocity);
        const color = mixColor(baseColor, [1, 0.91, 0.63, 0.95], clamp(localSpeed / Math.max(1, flowSpeed * 2.2), 0, 0.42));
        const tailLength = 0.45 + Math.min(0.9, localSpeed * 0.18);
        const tailStart = add(particle.position, scale(this.flowDirection, -tailLength));
        addLine(tailData, tailStart, particle.position, [color[0], color[1], color[2], 0.52], 1.4);
        pushVertex(pointData, particle.position, [0, 0, 0], color, 2.4 + Math.min(2.4, speed * 0.28));
      }
      return { tailData: new Float32Array(tailData), pointData: new Float32Array(pointData) };
    }

    render(state, timestamp) {
      const pixelRatio = this.resize();
      const gl = this.gl;
      const wind = state.wt[state.wt.length - 1] || [0, 0, 0];
      const windSpeed = length(wind);
      const flowDirection = normalize(windSpeed > 0.04 ? wind : [1, 0, 0]);
      const velocity = state.velocity || [0, 0, 0];
      const speed = length(velocity);
      const heading = speed > 0.12 ? Math.atan2(velocity[1], velocity[0]) : this.lastPoseYaw;
      this.lastPoseYaw += Math.atan2(Math.sin(heading - this.lastPoseYaw), Math.cos(heading - this.lastPoseYaw)) * 0.08;
      const delta = this.lastTimestamp ? clamp((timestamp - this.lastTimestamp) / 1000, 0, 0.05) : 0;
      this.lastTimestamp = timestamp;
      const attitude = state.attitude_deg || [0, 0, 0];
      const targetRoll = clamp(attitude[0] * Math.PI / 180, -0.55, 0.55);
      const targetPitch = clamp(attitude[1] * Math.PI / 180, -0.55, 0.55);
      const attitudeBlend = 1 - Math.exp(-delta * 6);
      this.lastPosePitch += (targetPitch - this.lastPosePitch) * attitudeBlend;
      this.lastPoseRoll += (targetRoll - this.lastPoseRoll) * attitudeBlend;
      const pose = {
        yaw: this.lastPoseYaw,
        pitch: this.lastPosePitch,
        roll: this.lastPoseRoll,
        altitude: clamp((state.position[2] || 0) * 0.06, -0.5, 0.75)
      };
      const particles = this.advanceParticles(flowDirection, windSpeed, this.lastPoseYaw, timestamp, delta);
      const viewProjection = this.cameraMatrix();

      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.program);
      gl.uniformMatrix4fv(this.uniforms.viewProjection, false, viewProjection);
      gl.enableVertexAttribArray(this.attributes.position);
      gl.enableVertexAttribArray(this.attributes.normal);
      gl.enableVertexAttribArray(this.attributes.color);
      gl.enableVertexAttribArray(this.attributes.size);
      gl.depthMask(false);
      this.draw(this.tunnel, gl.LINES, false, pixelRatio, gl.STATIC_DRAW);
      gl.depthMask(true);
      this.draw(transformVertices(this.airframe, pose), gl.TRIANGLES, false, pixelRatio);
      gl.depthMask(false);
      this.draw(this.rotorVertices(timestamp, pose), gl.LINES, false, pixelRatio);
      this.draw(particles.tailData, gl.LINES, false, pixelRatio);
      this.draw(particles.pointData, gl.POINTS, true, pixelRatio);
      gl.depthMask(true);
    }
  }

  class Px4TelemetryScene extends WindFieldScene {
    constructor(canvas) {
      super(canvas);
      this.minViewDistance = 7;
      const quadrotor = buildTelemetryQuadrotor();
      this.airframe = quadrotor.mesh;
      this.propellers = quadrotor.propellers;
      this.world = buildTelemetryWorld();
      this.view = { yaw: -0.72, pitch: 0.42, distance: 10 };
      this.gl.clearColor(0.018, 0.035, 0.055, 1);
    }

    resetView() {
      this.view = { yaw: -0.72, pitch: 0.42, distance: 10 };
    }

    render(state, timestamp) {
      const pixelRatio = this.resize();
      const gl = this.gl;
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.program);
      gl.uniformMatrix4fv(this.uniforms.viewProjection, false, this.cameraMatrix());
      gl.enableVertexAttribArray(this.attributes.position);
      gl.enableVertexAttribArray(this.attributes.normal);
      gl.enableVertexAttribArray(this.attributes.color);
      gl.enableVertexAttribArray(this.attributes.size);
      gl.depthMask(false);
      this.draw(this.world, gl.LINES, false, pixelRatio, gl.STATIC_DRAW);
      gl.depthMask(true);

      const samples = state.history && state.history.position
        ? state.history.position.values
        : [];
      if (!samples || !samples.length) return;

      const latest = samples[samples.length - 1];
      const extent = samples.reduce((maximum, sample) => Math.max(
        maximum,
        Math.abs(sample[0] - latest[0]),
        Math.abs(sample[1] - latest[1]),
        Math.abs(sample[2] - latest[2])
      ), 0);
      const displayScale = Math.min(1, 10 / Math.max(10, extent));
      const trail = buildTelemetryTrail(samples, displayScale);
      const attitude = state.attitude_deg || [0, 0, 0];
      const radians = Math.PI / 180;
      const pose = {
        yaw: -attitude[2] * radians,
        pitch: -attitude[1] * radians,
        roll: attitude[0] * radians,
        altitude: 0
      };

      gl.depthMask(false);
      this.draw(trail, gl.LINES, false, pixelRatio);
      if (state.connected) {
        this.draw(buildTelemetryPulse(timestamp), gl.LINES, false, pixelRatio);
      }
      this.draw(transformVertices(this.propellers, pose), gl.LINES, false, pixelRatio);
      gl.depthMask(true);
      this.draw(transformVertices(this.airframe, pose), gl.TRIANGLES, false, pixelRatio);
    }
  }

  window.FlightLabWind3D = {
    create(canvas) {
      return new WindFieldScene(canvas);
    },
    createTelemetry(canvas) {
      return new Px4TelemetryScene(canvas);
    }
  };
})();
