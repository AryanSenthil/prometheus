/* Prometheus window (engineering look) - drawing with WebGL2. No libraries.
   Solids are lit and smooth, real edges and outlines are drawn as crisp lines,
   steel that has not moved yet is glass, and a section cut is capped in each body's colour. */
'use strict';
(function (root) {
  const SOLID_VS = `#version 300 es
  layout(location=0) in vec3 aPos;
  layout(location=1) in vec3 aNorm;
  layout(location=2) in float aFlag;
  uniform mat4 uVP; uniform mat3 uView; uniform vec3 uOffset;
  out vec3 vN; out vec3 vW; out float vFlag;
  void main() {
    vec3 w = aPos + uOffset;
    vW = w; vN = uView * aNorm; vFlag = aFlag;
    gl_Position = uVP * vec4(w, 1.0);
  }`;
  const SOLID_FS = `#version 300 es
  precision highp float;
  in vec3 vN; in vec3 vW; in float vFlag;
  uniform vec3 uColor; uniform float uAlpha; uniform float uGlass; uniform vec4 uClip;
  uniform vec3 uMark; uniform float uLift; uniform float uShine; uniform float uFlat;
  out vec4 o;
  void main() {
    if (dot(vW, uClip.xyz) - uClip.w > 0.0) discard;
    vec3 n = normalize(vN);
    if (!gl_FrontFacing) n = -n;
    vec3 base = uColor;
    if (vFlag > 1.5) base = mix(base, uMark, vFlag > 2.5 ? 0.92 : 0.30);
    else if (vFlag > 0.5) base = mix(base, uMark, 0.82);
    vec3 key = normalize(vec3(-0.42, 0.62, 0.66));
    vec3 fill = normalize(vec3(0.72, -0.18, 0.5));
    float d1 = max(dot(n, key), 0.0), d2 = max(dot(n, fill), 0.0);
    float sky = 0.5 + 0.5 * n.y;
    vec3 c = base * (0.36 + 0.14 * sky + 0.46 * d1 + 0.16 * d2);
    vec3 h = normalize(key + vec3(0.0, 0.0, 1.0));
    c += uShine * pow(max(dot(n, h), 0.0), 38.0);
    c = mix(c, base, uFlat);
    c = mix(c, vec3(1.0), uLift);
    float rim = 1.0 - abs(n.z);
    float a = mix(1.0, uAlpha * (0.30 + 0.70 * rim * rim), uGlass);
    o = vec4(c, a);
  }`;

  const LINE_VS = `#version 300 es
  layout(location=0) in vec2 aCorner;
  layout(location=1) in vec3 aP0;
  layout(location=2) in vec3 aP1;
  layout(location=3) in vec3 aNA;
  layout(location=4) in vec3 aNB;
  layout(location=5) in float aKind;
  uniform mat4 uVP; uniform vec3 uOffset; uniform vec3 uLook; uniform vec2 uPort; uniform float uWidth; uniform float uSoft;
  out float vSide; out vec3 vW; out float vShow; out float vAlong;
  void main() {
    float a = dot(aNA, uLook), b = dot(aNB, uLook);
    float show = 0.0;
    if (aKind > 1.5) show = 1.0;
    else if (a * b < 0.0) show = 1.0;
    else if (aKind > 0.5) show = uSoft;
    vec4 c0 = uVP * vec4(aP0 + uOffset, 1.0), c1 = uVP * vec4(aP1 + uOffset, 1.0);
    vec2 s0 = c0.xy * uPort * 0.5, s1 = c1.xy * uPort * 0.5;
    vec2 dir = s1 - s0; float len = length(dir);
    dir = len > 1e-5 ? dir / len : vec2(1.0, 0.0);
    vec2 across = vec2(-dir.y, dir.x);
    float half_ = uWidth * 0.5 + 1.0;
    vec4 c = mix(c0, c1, aCorner.x);
    vec2 push = across * aCorner.y * half_ + dir * (aCorner.x * 2.0 - 1.0) * uWidth * 0.35;
    c.xy += push * 2.0 / uPort;
    if (show <= 0.0) c = vec4(2.0, 2.0, 2.0, 1.0);
    gl_Position = c;
    vSide = aCorner.y * half_; vShow = show; vAlong = aCorner.x * len;
    vW = mix(aP0, aP1, aCorner.x) + uOffset;
  }`;
  const LINE_FS = `#version 300 es
  precision highp float;
  in float vSide; in vec3 vW; in float vShow; in float vAlong;
  uniform vec4 uColor; uniform float uWidth; uniform vec4 uClip; uniform vec2 uDash;
  out vec4 o;
  void main() {
    if (dot(vW, uClip.xyz) - uClip.w > 0.0) discard;
    if (uDash.x > 0.0 && mod(vAlong, uDash.x + uDash.y) > uDash.x) discard;
    float a = clamp(uWidth * 0.5 + 0.5 - abs(vSide), 0.0, 1.0) * uColor.a * vShow;
    if (a <= 0.003) discard;
    o = vec4(uColor.rgb, a);
  }`;

  const CAP_VS = `#version 300 es
  layout(location=0) in vec3 aPos;
  uniform mat4 uVP;
  out vec3 vW;
  void main() { vW = aPos; gl_Position = uVP * vec4(aPos, 1.0); }`;
  const CAP_FS = `#version 300 es
  precision highp float;
  in vec3 vW;
  uniform vec3 uColor; uniform vec3 uInk; uniform vec3 uAcross; uniform float uGap; uniform float uPixel;
  out vec4 o;
  void main() {
    float h = dot(vW, uAcross) / uGap;
    float d = abs(fract(h) - 0.5) * uGap / uPixel;      // distance to the nearest hatch line, in pixels
    float line = clamp(1.1 - d, 0.0, 1.0);
    o = vec4(mix(uColor, uInk, line * 0.85), 1.0);
  }`;

  const BACK_VS = `#version 300 es
  out vec2 vUV;
  void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    vUV = p; gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
  }`;
  const BACK_FS = `#version 300 es
  precision highp float;
  in vec2 vUV; uniform vec3 uTop; uniform vec3 uBottom;
  out vec4 o;
  void main() {
    float t = smoothstep(0.0, 1.0, vUV.y);
    vec3 c = mix(uBottom, uTop, t);
    c += (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;   // stops banding
    o = vec4(c, 1.0);
  }`;

  function program(gl, vs, fs) {
    const make = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
      return shader;
    };
    const p = gl.createProgram();
    gl.attachShader(p, make(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, make(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {};
    const count = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < count; i++) {
      const name = gl.getActiveUniform(p, i).name;
      u[name] = gl.getUniformLocation(p, name);
    }
    return { p, u };
  }

  const NO_CLIP = [0, 0, 0, 1e30];

  function Renderer(canvas) {
    const gl = canvas.getContext('webgl2', { alpha: false, antialias: true, stencil: true, depth: true, preserveDrawingBuffer: false });
    if (!gl) throw new Error('WebGL2 is not available');
    this.gl = gl;
    this.canvas = canvas;
    this.solid = program(gl, SOLID_VS, SOLID_FS);
    this.line = program(gl, LINE_VS, LINE_FS);
    this.cap = program(gl, CAP_VS, CAP_FS);
    this.back = program(gl, BACK_VS, BACK_FS);
    this.corner = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corner);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    this.capVAO = gl.createVertexArray();
    this.capBuffer = gl.createBuffer();
    gl.bindVertexArray(this.capVAO);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.capBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, 12 * 4, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    this.emptyVAO = gl.createVertexArray();
    gl.bindVertexArray(null);
    this.loose = this.lines(new Float32Array(13), true);     // a scratch line set, refilled every frame
    this.cut = this.lines(new Float32Array(13), true);       // outlines of the section cut
    this.dpr = 1;
  }

  /* A body: its triangles and its edges, on the graphics card. */
  Renderer.prototype.body = function (mesh) {
    const gl = this.gl;
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const pos = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, pos);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.pos, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    const norm = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, norm);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.norm, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);
    const flag = gl.createBuffer();
    const flags = new Uint8Array(mesh.count * 3);
    gl.bindBuffer(gl.ARRAY_BUFFER, flag);
    gl.bufferData(gl.ARRAY_BUFFER, flags, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 1, gl.UNSIGNED_BYTE, false, 0, 0);
    gl.bindVertexArray(null);
    return { vao, count: mesh.count * 3, buffers: [pos, norm, flag], flag, flags, edges: this.lines(mesh.edges, false) };
  };

  Renderer.prototype.setFlags = function (body, flags) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, body.flag);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, flags);
  };

  Renderer.prototype.lines = function (rows, dynamic) {
    const gl = this.gl;
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corner);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, rows, dynamic ? gl.DYNAMIC_DRAW : gl.STATIC_DRAW);
    const stride = 13 * 4;
    [[1, 3, 0], [2, 3, 12], [3, 3, 24], [4, 3, 36], [5, 1, 48]].forEach(([slot, size, offset]) => {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, stride, offset);
      gl.vertexAttribDivisor(slot, 1);
    });
    gl.bindVertexArray(null);
    return { vao, buffer, count: rows.length / 13, room: rows.length };
  };

  Renderer.prototype.refill = function (set, rows) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, set.buffer);
    if (rows.length > set.room) { gl.bufferData(gl.ARRAY_BUFFER, rows, gl.DYNAMIC_DRAW); set.room = rows.length; }
    else gl.bufferSubData(gl.ARRAY_BUFFER, 0, rows);
    set.count = rows.length / 13;
  };

  Renderer.prototype.free = function (body) {
    const gl = this.gl;
    body.buffers.forEach((b) => gl.deleteBuffer(b));
    gl.deleteVertexArray(body.vao);
    gl.deleteBuffer(body.edges.buffer);
    gl.deleteVertexArray(body.edges.vao);
  };

  Renderer.prototype.resize = function () {
    const canvas = this.canvas;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(canvas.clientWidth * this.dpr)), h = Math.max(1, Math.round(canvas.clientHeight * this.dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  };

  /* frame = { vp, view (mat3), look, clip or null, capQuad, pixel (mm per device pixel), hatchGap,
               background: [top, bottom], solids: [...], glass: [...], caps: [...], traces, arrows, ink }
     Each item: { body, offset, color, alpha, shine, lift, edge: [r,g,b,a], edgeWidth, clip (bool), soft } */
  Renderer.prototype.draw = function (frame) {
    const gl = this.gl, dpr = this.dpr;
    const W = this.canvas.width, H = this.canvas.height;
    gl.viewport(0, 0, W, H);
    gl.colorMask(true, true, true, true);
    gl.depthMask(true);
    gl.stencilMask(0xff);
    gl.clearColor(1, 1, 1, 1);
    gl.clearStencil(0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.disable(gl.CULL_FACE);
    gl.disable(gl.STENCIL_TEST);
    gl.disable(gl.BLEND);

    // background
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(this.back.p);
    gl.uniform3fv(this.back.u.uTop, frame.background[0]);
    gl.uniform3fv(this.back.u.uBottom, frame.background[1]);
    gl.bindVertexArray(this.emptyVAO);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);

    const clipOf = (item) => (item.clip && frame.clip) ? frame.clip : NO_CLIP;
    const S = this.solid, L = this.line;

    const useSolid = () => {
      gl.useProgram(S.p);
      gl.uniformMatrix4fv(S.u.uVP, false, frame.vp);
      gl.uniformMatrix3fv(S.u.uView, false, frame.view);
      gl.uniform3fv(S.u.uMark, frame.mark);
    };
    const fillOne = (item, glass) => {
      gl.uniform3fv(S.u.uOffset, item.offset);
      gl.uniform3fv(S.u.uColor, item.color);
      gl.uniform1f(S.u.uAlpha, item.alpha);
      gl.uniform1f(S.u.uGlass, glass ? (item.glass === undefined ? 1 : item.glass) : 0);
      gl.uniform1f(S.u.uShine, item.shine || 0);
      gl.uniform1f(S.u.uLift, item.lift || 0);
      gl.uniform1f(S.u.uFlat, item.flat || 0);
      gl.uniform4fv(S.u.uClip, clipOf(item));
      gl.bindVertexArray(item.body.vao);
      gl.drawArrays(gl.TRIANGLES, 0, item.body.count);
    };
    const useLine = () => {
      gl.useProgram(L.p);
      gl.uniformMatrix4fv(L.u.uVP, false, frame.vp);
      gl.uniform3fv(L.u.uLook, frame.look);
      gl.uniform2f(L.u.uPort, W, H);
      gl.uniform2f(L.u.uDash, 0, 0);
    };
    const edgeOne = (item) => {
      if (!item.edge || !item.body.edges.count) return;
      gl.uniform3fv(L.u.uOffset, item.offset);
      gl.uniform4fv(L.u.uColor, item.edge);
      gl.uniform1f(L.u.uWidth, (item.edgeWidth || 1.2) * dpr);
      gl.uniform1f(L.u.uSoft, item.soft === undefined ? 0.28 : item.soft);
      gl.uniform4fv(L.u.uClip, clipOf(item));
      gl.bindVertexArray(item.body.edges.vao);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, item.body.edges.count);
    };
    const lineSet = (set, color, width, dash, clip) => {
      if (!set.count) return;
      gl.uniform3f(L.u.uOffset, 0, 0, 0);
      gl.uniform4fv(L.u.uColor, color);
      gl.uniform1f(L.u.uWidth, width * dpr);
      gl.uniform1f(L.u.uSoft, 1);
      gl.uniform2f(L.u.uDash, (dash ? dash[0] : 0) * dpr, (dash ? dash[1] : 0) * dpr);
      gl.uniform4fv(L.u.uClip, clip || NO_CLIP);
      gl.bindVertexArray(set.vao);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, set.count);
      gl.uniform2f(L.u.uDash, 0, 0);
    };
    const blendOn = () => {
      gl.enable(gl.BLEND);
      gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    };

    // 1. solid bodies, pushed back a hair so their edges sit cleanly on top
    gl.enable(gl.POLYGON_OFFSET_FILL);
    gl.polygonOffset(1.0, 1.0);
    useSolid();
    for (const item of frame.solids) fillOne(item, false);
    gl.disable(gl.POLYGON_OFFSET_FILL);

    // 2. section caps: count what the plane is inside of, then paint the plane there
    if (frame.clip && frame.caps.length) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.capBuffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, frame.capQuad);
      gl.enable(gl.STENCIL_TEST);
      for (const item of frame.caps) {
        gl.colorMask(false, false, false, false);
        gl.depthMask(false);
        gl.disable(gl.DEPTH_TEST);
        gl.stencilFunc(gl.ALWAYS, 0, 0xff);
        gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.INCR_WRAP);
        gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.DECR_WRAP);
        useSolid();
        fillOne(item, false);
        gl.colorMask(true, true, true, true);
        gl.depthMask(true);
        gl.enable(gl.DEPTH_TEST);
        gl.stencilFunc(gl.NOTEQUAL, 0, 0xff);
        gl.stencilOp(gl.KEEP, gl.ZERO, gl.ZERO);          // paint, and wipe the count for the next body
        gl.useProgram(this.cap.p);
        gl.uniformMatrix4fv(this.cap.u.uVP, false, frame.vp);
        gl.uniform3fv(this.cap.u.uColor, item.capColor);
        gl.uniform3fv(this.cap.u.uInk, item.capInk);
        gl.uniform3fv(this.cap.u.uAcross, item.hatch);
        gl.uniform1f(this.cap.u.uGap, item.hatchGap);
        gl.uniform1f(this.cap.u.uPixel, frame.pixel);
        gl.bindVertexArray(this.capVAO);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
      gl.disable(gl.STENCIL_TEST);
    }

    // 3. edges of the solid bodies, and the outline of the cut
    blendOn();
    gl.depthMask(false);
    useLine();
    for (const item of frame.solids) edgeOne(item);
    if (frame.clip && this.cut.count) lineSet(this.cut, frame.ink, 1.5, null, null);

    // 4. glass: only the nearest skin of each glass body, so the part stays readable through it
    if (frame.glass.length) {
      gl.disable(gl.BLEND);
      gl.depthMask(true);
      gl.colorMask(false, false, false, false);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      useSolid();
      for (const item of frame.glass) fillOne(item, true);
      gl.colorMask(true, true, true, true);
      gl.depthMask(false);
      blendOn();
      for (const item of frame.glass) fillOne(item, true);
      gl.disable(gl.POLYGON_OFFSET_FILL);
      useLine();
      for (const item of frame.glass) edgeOne(item);
    }

    // 5. travel traces and arrows
    useLine();
    if (frame.traces && frame.traces.length) {
      this.refill(this.loose, frame.traces);
      lineSet(this.loose, frame.traceColor, 1.1, [9, 5], null);
      gl.disable(gl.DEPTH_TEST);
      lineSet(this.loose, [frame.traceColor[0], frame.traceColor[1], frame.traceColor[2], frame.traceColor[3] * 0.22], 1.1, [9, 5], null);
      gl.enable(gl.DEPTH_TEST);
    }
    if (frame.arrows && frame.arrows.length) {
      gl.disable(gl.DEPTH_TEST);
      this.refill(this.loose, frame.arrows);
      lineSet(this.loose, [1, 1, 1, 0.9], 4.6, null, null);
      lineSet(this.loose, frame.arrowColor, 2.2, null, null);
      gl.enable(gl.DEPTH_TEST);
    }
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.bindVertexArray(null);
  };

  root.PRenderer = Renderer;
})(window);
