/* Prometheus window: drawing. WebGL2, no libraries.
   Solid pieces with real edges, glass pieces, a section cut with filled cut
   faces, and the part and caught lumps showing faintly through solid steel. */
(function () {
  'use strict';
  var PM = window.PM = window.PM || {};

  var SURF_VS = '#version 300 es\n' +
    'layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNor; layout(location=2) in float aMark;\n' +
    'uniform mat4 uVP; uniform vec3 uOff; out vec3 vW; out vec3 vN; out float vMark;\n' +
    'void main(){ vec3 w = aPos + uOff; vW = w; vN = aNor; vMark = aMark; gl_Position = uVP * vec4(w, 1.0); }';
  var SURF_FS = '#version 300 es\nprecision highp float;\n' +
    'in vec3 vW; in vec3 vN; in float vMark;\n' +
    'uniform vec4 uClip; uniform vec3 uColor; uniform float uAlpha; uniform float uFresnel; uniform float uFlat;\n' +
    'uniform vec3 uEye; uniform vec3 uL1; uniform vec3 uL2; uniform vec3 uMarkColor; uniform vec3 uTintColor; uniform float uTint;\n' +
    'uniform vec4 uLight; uniform vec2 uSpec; uniform vec3 uFormColor; uniform float uStripe; uniform vec3 uHeld; uniform vec3 uHeldNone;\n' +
    'out vec4 o;\n' +
    'void main(){\n' +
    '  if (dot(uClip.xyz, vW) - uClip.w > 0.0) discard;\n' +
    '  vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n;\n' +
    '  float mk = step(128.0, vMark), fm = step(0.5, vMark) * step(vMark, 1.5);\n' +
    /* faces that hold caught steel: 40 way out, 50 none; +1 that issue lit, +2 another issue lit. Diagonal stripes. */
    '  float ca = step(39.5, vMark) * step(vMark, 59.5), none = step(49.5, vMark) * ca, r = vMark - mix(40.0, 50.0, none);\n' +
    '  float lit = step(0.5, r) * step(r, 1.5), dim = step(1.5, r);\n' +
    '  vec3 base = uColor;\n' +
    '  if (ca > 0.5) {\n' +
    '    float s = (gl_FragCoord.x + gl_FragCoord.y) / uStripe; float w = abs(fract(s) - 0.5) * 2.0; float fw = fwidth(s) * 2.0;\n' +
    '    float on = 1.0 - smoothstep(0.50 - fw, 0.50 + fw, w - mix(0.0, 0.14, lit) - 0.04 * none);\n' +
    '    vec3 hc = mix(uHeld, uHeldNone, none);\n' +
    '    vec3 gap = mix(uColor, hc, 0.16 + 0.10 * lit);\n' +
    '    base = mix(gap, hc, on * mix(1.0, 0.45, dim));\n' +
    '  }\n' +
    '  base = mix(base, uMarkColor, mk * 0.9);\n' +
    '  base = mix(base, uFormColor, fm * 0.8);\n' +
    '  base = mix(base, uTintColor, uTint);\n' +
    '  float d1 = max(dot(n, uL1), 0.0), d2 = max(dot(n, uL2), 0.0);\n' +
    '  float light = uLight.x + uLight.y * (0.5 + 0.5 * n.z) + uLight.z * d1 + uLight.w * d2;\n' +
    '  vec3 c = base * mix(light, 1.0, uFlat);\n' +
    '  c += vec3(uSpec.x) * pow(max(dot(n, normalize(uL1 + uEye)), 0.0), uSpec.y) * (1.0 - uFlat);\n' +
    '  float a = uAlpha + uFresnel * pow(1.0 - abs(dot(n, uEye)), 2.2);\n' +
    '  o = vec4(c, clamp(a, 0.0, 1.0));\n' +
    '}';

  var EDGE_VS = '#version 300 es\n' +
    'layout(location=0) in vec2 aC; layout(location=1) in vec3 aP0; layout(location=2) in vec3 aP1;\n' +
    'layout(location=3) in vec3 aNA; layout(location=4) in vec3 aNB; layout(location=5) in float aKind;\n' +
    'uniform mat4 uVP; uniform vec3 uOff; uniform vec2 uView; uniform float uWidth; uniform vec3 uEye; uniform float uBias; uniform float uTangent;\n' +
    'out vec3 vW; out float vA; out float vSide;\n' +
    'void main(){\n' +
    '  float vis = aKind;\n' +
    '  if (aKind < 0.25) { vis = (dot(aNA, uEye) * dot(aNB, uEye) < 0.0) ? 1.0 : 0.0; }\n' +
    '  else if (aKind < 0.75) { vis = uTangent; }\n' +
    '  if (vis <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vW = vec3(0.0); vA = 0.0; vSide = 0.0; return; }\n' +
    '  vec4 c0 = uVP * vec4(aP0 + uOff, 1.0), c1 = uVP * vec4(aP1 + uOff, 1.0);\n' +
    '  vec2 d = (c1.xy - c0.xy) * uView; float L = length(d); d = L > 1e-6 ? d / L : vec2(1.0, 0.0);\n' +
    '  vec2 nrm = vec2(-d.y, d.x);\n' +
    '  vec4 c = mix(c0, c1, aC.x);\n' +
    '  float w = uWidth + 1.0;\n' +
    '  c.xy += (nrm * aC.y * w + d * (aC.x * 2.0 - 1.0) * uWidth * 0.5) / uView;\n' +
    '  c.z -= uBias;\n' +
    '  vW = mix(aP0, aP1, aC.x) + uOff; vA = vis; vSide = aC.y * w;\n' +
    '  gl_Position = c;\n' +
    '}';
  var EDGE_FS = '#version 300 es\nprecision highp float;\n' +
    'in vec3 vW; in float vA; in float vSide; uniform vec4 uClip; uniform vec4 uColor; uniform float uWidth; out vec4 o;\n' +
    'void main(){ if (dot(uClip.xyz, vW) - uClip.w > 0.0) discard;\n' +
    '  float a = 1.0 - smoothstep(uWidth - 1.0, uWidth + 1.0, abs(vSide));\n' +
    '  o = vec4(uColor.rgb, uColor.a * vA * a); }';

  var CAP_VS = '#version 300 es\nlayout(location=0) in vec3 aPos; uniform mat4 uVP; out vec3 vW;\n' +
    'void main(){ vW = aPos; gl_Position = uVP * vec4(aPos, 1.0); }';
  /* A cut face. Mode 0: the piece's own colour, filled. Mode 1: the part, hatched like a drawing (thin dark lines at
     45 degrees in the plane, fixed to the part). Mode 2: caught steel, the same diagonal red stripes as its held faces. */
  var CAP_FS = '#version 300 es\nprecision highp float;\n' +
    'in vec3 vW; uniform vec3 uColor; uniform float uShade; uniform vec3 uU; uniform vec3 uOff; uniform float uStep; uniform float uHatch;\n' +
    'uniform float uMode; uniform vec3 uLine; uniform float uStripe; uniform vec3 uHeld; out vec4 o;\n' +
    'void main(){ vec3 c = uColor * uShade;\n' +
    '  if (uMode > 1.5) {\n' +
    '    float s2 = (gl_FragCoord.x + gl_FragCoord.y) / uStripe; float w = abs(fract(s2) - 0.5) * 2.0; float fw2 = fwidth(s2) * 2.0;\n' +
    '    float on = 1.0 - smoothstep(0.5 - fw2, 0.5 + fw2, w);\n' +
    '    c = mix(mix(vec3(1.0), uHeld, 0.28) * uShade, uHeld * uShade, on);\n' +
    '  } else {\n' +
    '    float s = dot(vW - uOff, uU) / uStep; float fw = fwidth(s);\n' +
    '    float l = 1.0 - smoothstep(0.0, 1.5, (abs(fract(s) - 0.5)) / max(fw, 1e-6));\n' +
    '    l *= 1.0 - smoothstep(0.2, 0.5, fw);\n' +
    '    c = mix(c, uLine, uHatch * l);\n' +
    '  }\n' +
    '  o = vec4(c, 1.0); }';

  var GRID_FS = '#version 300 es\nprecision highp float;\n' +
    'in vec3 vW; uniform vec3 uCenter; uniform float uSize; uniform float uStep; uniform vec3 uColor; uniform float uAlpha; out vec4 o;\n' +
    'float lines(vec2 p){ vec2 fw = fwidth(p); vec2 g = abs(fract(p - 0.5) - 0.5) / max(fw, vec2(1e-6));\n' +
    '  float l = 1.0 - min(min(g.x, g.y), 1.0); return l * (1.0 - smoothstep(0.15, 0.5, max(fw.x, fw.y))); }\n' +
    'void main(){ vec2 p = vW.xy / uStep;\n' +
    '  float a = (lines(p) * 0.055 + lines(p / 5.0) * 0.075) * uAlpha;\n' +
    '  float fade = 1.0 - smoothstep(0.35, 1.0, length(vW.xy - uCenter.xy) / uSize);\n' +
    '  o = vec4(uColor, a * fade); }';

  /* A soft shadow on the floor under the closed mold: a rounded box, blurred. No light maths, so it costs nothing. */
  var SHADOW_FS = '#version 300 es\nprecision highp float;\n' +
    'in vec3 vW; uniform vec2 uLo; uniform vec2 uHi; uniform float uBlur; uniform float uStrength; uniform vec3 uColor; out vec4 o;\n' +
    'void main(){ vec2 c = (uLo + uHi) * 0.5, h = (uHi - uLo) * 0.5; float r = min(h.x, h.y) * 0.35;\n' +
    '  vec2 q = abs(vW.xy - c) - h + r; float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;\n' +
    '  float a = 1.0 - smoothstep(-uBlur * 0.6, uBlur, d);\n' +
    '  o = vec4(uColor, a * a * uStrength); }';

  var BG_VS = '#version 300 es\nlayout(location=0) in vec2 aPos; out vec2 vP;\n' +
    'void main(){ vP = aPos; gl_Position = vec4(aPos, 0.0, 1.0); }';
  var BG_FS = '#version 300 es\nprecision highp float;\nin vec2 vP; uniform vec3 uTop; uniform vec3 uBot; out vec4 o;\n' +
    'float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }\n' +
    'void main(){ float t = clamp(vP.y * 0.5 + 0.5 + 0.12 * (1.0 - dot(vP, vP) * 0.5), 0.0, 1.0);\n' +
    '  vec3 c = mix(uBot, uTop, t) + (h(gl_FragCoord.xy) - 0.5) / 255.0; o = vec4(c, 1.0); }';

  function Renderer(canvas) {
    var gl = canvas.getContext('webgl2', { antialias: true, stencil: true, alpha: false, depth: true, preserveDrawingBuffer: false });
    if (!gl) throw new Error('WebGL2 is not available');
    this.gl = gl; this.canvas = canvas;

    function sh(type, src) {
      var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) + '\n' + src);
      return s;
    }
    function prog(vs, fs) {
      var p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      var u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
      for (var i = 0; i < n; i++) { var info = gl.getActiveUniform(p, i); u[info.name] = gl.getUniformLocation(p, info.name); }
      return { p: p, u: u };
    }
    this.pSurf = prog(SURF_VS, SURF_FS);
    this.pEdge = prog(EDGE_VS, EDGE_FS);
    this.pCap = prog(CAP_VS, CAP_FS);
    this.pGrid = prog(CAP_VS, GRID_FS);
    this.pBg = prog(BG_VS, BG_FS);
    this.pShadow = prog(CAP_VS, SHADOW_FS);

    // one quad for every edge, drawn many times
    this.cornerBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.cornerBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);

    this.quadVao = gl.createVertexArray(); this.quadBuf = gl.createBuffer();
    gl.bindVertexArray(this.quadVao); gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuf);
    gl.bufferData(gl.ARRAY_BUFFER, 12 * 4, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

    // the outline of the cut: segments made fresh while the plane moves, drawn with the edge program
    this.lineVao = gl.createVertexArray(); this.lineBuf = gl.createBuffer(); this.lineCap = 0;
    gl.bindVertexArray(this.lineVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.cornerBuf);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.lineBuf);
    for (var li = 0, lo2 = 0, ls = [3, 3, 3, 3, 1]; li < 5; li++) {
      gl.enableVertexAttribArray(li + 1); gl.vertexAttribPointer(li + 1, ls[li], gl.FLOAT, false, 52, lo2);
      gl.vertexAttribDivisor(li + 1, 1); lo2 += ls[li] * 4;
    }

    this.bgVao = gl.createVertexArray(); var bg = gl.createBuffer();
    gl.bindVertexArray(this.bgVao); gl.bindBuffer(gl.ARRAY_BUFFER, bg);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
  }

  /* Put a mesh on the graphics card. */
  Renderer.prototype.upload = function (mesh) {
    var gl = this.gl, g = {};
    g.vao = gl.createVertexArray(); gl.bindVertexArray(g.vao);
    g.buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.buf); gl.bufferData(gl.ARRAY_BUFFER, mesh.surf, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
    g.markBuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.markBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(mesh.nT * 3), gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 1, gl.UNSIGNED_BYTE, false, 1, 0);
    g.count = mesh.nT * 3;

    g.evao = gl.createVertexArray(); gl.bindVertexArray(g.evao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.cornerBuf);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    g.ebuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.ebuf); gl.bufferData(gl.ARRAY_BUFFER, mesh.edges, gl.STATIC_DRAW);
    var sizes = [3, 3, 3, 3, 1], off = 0;
    for (var i = 0; i < 5; i++) {
      gl.enableVertexAttribArray(i + 1); gl.vertexAttribPointer(i + 1, sizes[i], gl.FLOAT, false, 52, off);
      gl.vertexAttribDivisor(i + 1, 1); off += sizes[i] * 4;
    }
    g.ecount = mesh.nE;
    gl.bindVertexArray(null);
    mesh.gpu = g;
  };

  Renderer.prototype.free = function (mesh) {
    var gl = this.gl, g = mesh.gpu; if (!g) return;
    gl.deleteBuffer(g.buf); gl.deleteBuffer(g.markBuf); gl.deleteBuffer(g.ebuf);
    gl.deleteVertexArray(g.vao); gl.deleteVertexArray(g.evao); mesh.gpu = null;
  };

  /* Which triangles are marked: one byte for every corner. */
  Renderer.prototype.setMarks = function (mesh, bytes) {
    var gl = this.gl; gl.bindBuffer(gl.ARRAY_BUFFER, mesh.gpu.markBuf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, bytes);
  };

  Renderer.prototype.resize = function (dpr) {
    var c = this.canvas, w = Math.max(1, Math.round(c.clientWidth * dpr)), h = Math.max(1, Math.round(c.clientHeight * dpr));
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  };

  /* scene = { cam, items, clip, grid, theme, xray }
     cam   = { vp, eye, right, up, pxW, pxH, biasNdc }
     item  = { mesh, off, color, alpha, role: 'part'|'caught'|'piece'|'ghost', lit, tint }
     clip  = { n, d, u, hatchStep } or null */
  Renderer.prototype.draw = function (scene) {
    var gl = this.gl, cam = scene.cam, T = scene.theme, self = this;
    var W = cam.pxW, H = cam.pxH, clip = scene.clip;
    var clipV = clip ? [clip.n[0], clip.n[1], clip.n[2], clip.d] : [0, 0, 0, 1];
    var e = cam.eye, r = cam.right, u = cam.up;
    function mixv(a, b, c) { var v = [r[0] * a + u[0] * b + e[0] * c, r[1] * a + u[1] * b + e[1] * c, r[2] * a + u[2] * b + e[2] * c], l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; }
    var L1 = mixv(-0.45, 0.62, 0.64), L2 = mixv(0.7, 0.1, 0.5);

    gl.bindFramebuffer(gl.FRAMEBUFFER, scene.target || null);
    gl.viewport(0, 0, W, H);
    gl.colorMask(true, true, true, true); gl.depthMask(true); gl.stencilMask(0xff);
    gl.clearColor(T.bgBot[0], T.bgBot[1], T.bgBot[2], 1); gl.clearStencil(0); gl.clearDepth(1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.disable(gl.STENCIL_TEST);

    // background
    gl.disable(gl.DEPTH_TEST); gl.depthMask(false);
    gl.useProgram(this.pBg.p); gl.uniform3fv(this.pBg.u.uTop, T.bgTop); gl.uniform3fv(this.pBg.u.uBot, T.bgBot);
    gl.bindVertexArray(this.bgVao); gl.drawArrays(gl.TRIANGLES, 0, 3);

    // the shadow on the floor, under everything
    var shadows = scene.shadows || [], i0;
    if (shadows.length && T.shadow) {
      var SH = this.pShadow, qs = new Float32Array(12);
      gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(SH.p); gl.uniformMatrix4fv(SH.u.uVP, false, cam.vp); gl.uniform3fv(SH.u.uColor, T.shadowColor);
      gl.bindVertexArray(this.quadVao); gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuf);
      for (i0 = 0; i0 < shadows.length; i0++) {
        var sd = shadows[i0], bl = sd.blur, k0;
        for (k0 = 0; k0 < 4; k0++) { qs[k0 * 3] = (k0 % 2 ? sd.hi[0] + bl * 1.5 : sd.lo[0] - bl * 1.5); qs[k0 * 3 + 1] = (k0 > 1 ? sd.hi[1] + bl * 1.5 : sd.lo[1] - bl * 1.5); qs[k0 * 3 + 2] = sd.z; }
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, qs);
        gl.uniform2f(SH.u.uLo, sd.lo[0], sd.lo[1]); gl.uniform2f(SH.u.uHi, sd.hi[0], sd.hi[1]);
        gl.uniform1f(SH.u.uBlur, bl); gl.uniform1f(SH.u.uStrength, T.shadow * (sd.k == null ? 1 : sd.k));
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
      gl.disable(gl.BLEND);
    }
    // the floor grid, under everything too: a piece that travels below the floor covers it rather than sinking into it
    if (scene.grid) {
      var G = this.pGrid, g = scene.grid, q2 = new Float32Array(12);
      for (i0 = 0; i0 < 4; i0++) { q2[i0 * 3] = g.center[0] + (i0 % 2 ? 1 : -1) * g.size; q2[i0 * 3 + 1] = g.center[1] + (i0 > 1 ? 1 : -1) * g.size; q2[i0 * 3 + 2] = g.z; }
      gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.bindVertexArray(this.quadVao); gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, q2);
      gl.useProgram(G.p); gl.uniformMatrix4fv(G.u.uVP, false, cam.vp); gl.uniform3fv(G.u.uCenter, g.center);
      gl.uniform1f(G.u.uSize, g.size); gl.uniform1f(G.u.uStep, g.step); gl.uniform3fv(G.u.uColor, T.grid);
      gl.uniform1f(G.u.uAlpha, T.gridA == null ? 1 : T.gridA);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disable(gl.BLEND);
    }
    gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.depthFunc(gl.LEQUAL);

    var S = this.pSurf, E = this.pEdge, LT = T.light || [0.34, 0.10, 0.50, 0.14], SP = T.spec || [0.07, 36];
    function surfSetup() {
      gl.useProgram(S.p); gl.uniformMatrix4fv(S.u.uVP, false, cam.vp); gl.uniform4fv(S.u.uClip, clipV);
      gl.uniform3fv(S.u.uEye, e); gl.uniform3fv(S.u.uL1, L1); gl.uniform3fv(S.u.uL2, L2);
      gl.uniform3fv(S.u.uMarkColor, T.mark); gl.uniform3fv(S.u.uTintColor, T.accent);
      gl.uniform4fv(S.u.uLight, LT); gl.uniform2fv(S.u.uSpec, SP); gl.uniform3fv(S.u.uFormColor, scene.formColor || T.accent);
      gl.uniform1f(S.u.uStripe, 8 * (cam.dpr || 1)); gl.uniform3fv(S.u.uHeld, T.held || [0.9, 0.28, 0.25]); gl.uniform3fv(S.u.uHeldNone, T.heldNone || [0.49, 0.11, 0.09]);
    }
    function surf(it, alpha, fresnel, flat, color) {
      gl.uniform3fv(S.u.uOff, it.off); gl.uniform3fv(S.u.uColor, color || it.color);
      gl.uniform1f(S.u.uAlpha, alpha); gl.uniform1f(S.u.uFresnel, fresnel); gl.uniform1f(S.u.uFlat, flat || 0);
      gl.uniform1f(S.u.uTint, it.lit ? 0.22 : 0);
      gl.bindVertexArray(it.mesh.gpu.vao); gl.drawArrays(gl.TRIANGLES, 0, it.mesh.gpu.count);
    }
    function edgeSetup() {
      gl.useProgram(E.p); gl.uniformMatrix4fv(E.u.uVP, false, cam.vp); gl.uniform4fv(E.u.uClip, clipV);
      gl.uniform3fv(E.u.uEye, e); gl.uniform2f(E.u.uView, W, H); gl.uniform1f(E.u.uBias, cam.biasNdc);
    }
    function edges(it, color, width, tangent) {
      gl.uniform3fv(E.u.uOff, it.off); gl.uniform4fv(E.u.uColor, color); gl.uniform1f(E.u.uWidth, width * cam.dpr);
      gl.uniform1f(E.u.uTangent, tangent);
      gl.bindVertexArray(it.mesh.gpu.evao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, it.mesh.gpu.ecount);
    }
    function blendOn() { gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); }

    var solid = [], glass = [], i, it;
    for (i = 0; i < scene.items.length; i++) { it = scene.items[i]; (it.alpha >= 0.999 ? solid : glass).push(it); }

    // 1. solid bodies. Bit 0x80 of the stencil ends up set where the part or a
    //    caught lump is the nearest solid thing, so they can show through steel later.
    gl.enable(gl.STENCIL_TEST); gl.stencilMask(0x80); gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
    surfSetup();
    for (i = 0; i < solid.length; i++) {
      it = solid[i]; gl.stencilFunc(gl.ALWAYS, it.role === 'piece' ? 0 : 0x80, 0xff);
      surf(it, 1, 0);
    }

    // 2. the cut faces, one body at a time, filled in that body's colour
    if (clip) {
      var c = scene.capCenter, R = scene.capSize, cu = clip.u, cw = clip.v;
      var quad = new Float32Array(12), sg = [[-1, -1], [1, -1], [-1, 1], [1, 1]];
      for (i = 0; i < 4; i++) for (var k = 0; k < 3; k++) quad[i * 3 + k] = c[k] + (cu[k] * sg[i][0] + cw[k] * sg[i][1]) * R;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quadBuf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, quad);
      var capLight = LT[0] + LT[1] * (0.5 + 0.5 * clip.n[2]) + LT[2] * Math.max(0, clip.n[0] * L1[0] + clip.n[1] * L1[1] + clip.n[2] * L1[2]) + LT[3] * Math.max(0, clip.n[0] * L2[0] + clip.n[1] * L2[1] + clip.n[2] * L2[2]);
      for (i = 0; i < solid.length; i++) {
        it = solid[i]; if (it.role === 'ghost') continue;
        gl.stencilMask(0x7f); gl.clear(gl.STENCIL_BUFFER_BIT);
        gl.colorMask(false, false, false, false); gl.depthMask(false); gl.disable(gl.DEPTH_TEST);
        gl.stencilFunc(gl.ALWAYS, 0, 0xff);
        gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.INCR_WRAP);
        gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.DECR_WRAP);
        surfSetup(); surf(it, 1, 0);
        gl.colorMask(true, true, true, true); gl.depthMask(true); gl.enable(gl.DEPTH_TEST);
        gl.stencilMask(0x80); gl.stencilFunc(gl.NOTEQUAL, it.role === 'piece' ? 0 : 0x80, 0x7f);
        gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
        var C = this.pCap; gl.useProgram(C.p); gl.uniformMatrix4fv(C.u.uVP, false, cam.vp);
        var col = it.lit ? [it.color[0] * 0.78 + T.accent[0] * 0.22, it.color[1] * 0.78 + T.accent[1] * 0.22, it.color[2] * 0.78 + T.accent[2] * 0.22] : it.color;
        var mode = it.role === 'part' ? 1 : it.role === 'caught' ? 2 : 0;
        if (mode === 0) col = [col[0] * 0.8 + 0.2, col[1] * 0.8 + 0.2, col[2] * 0.8 + 0.2];      // fresh-cut steel: its own colour, a shade lighter than its skin
        gl.uniform3fv(C.u.uColor, col); gl.uniform1f(C.u.uShade, Math.min(1.08, capLight * (mode === 1 ? 1.02 : 0.97)));
        gl.uniform3fv(C.u.uU, clip.h); gl.uniform3fv(C.u.uOff, it.off); gl.uniform1f(C.u.uStep, clip.hatchStep);
        gl.uniform1f(C.u.uHatch, mode === 1 ? 0.62 : 0.0); gl.uniform1f(C.u.uMode, mode);
        gl.uniform3fv(C.u.uLine, [0.20, 0.22, 0.26]); gl.uniform1f(C.u.uStripe, 8 * (cam.dpr || 1));
        gl.uniform3fv(C.u.uHeld, it.ways === false ? (T.heldNone || [0.49, 0.11, 0.09]) : (T.held || [0.9, 0.28, 0.25]));
        gl.bindVertexArray(this.quadVao); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
      gl.stencilMask(0xff);
    }
    gl.disable(gl.STENCIL_TEST);

    // 3. real edges of the solid bodies
    blendOn(); gl.depthMask(false);
    edgeSetup();
    var EW = T.edgeW || 1.15;
    for (i = 0; i < solid.length; i++) {
      it = solid[i];
      edges(it, it.role === 'ghost' ? T.edgeGhost || T.edge : it.role === 'part' ? T.edgePart : T.edge, it.role === 'ghost' ? EW * 0.8 : EW, 0.45);
    }

    // 4. the outline of every cut face: a crisp dark line where the plane meets each body's skin
    if (clip && scene.cutLines && scene.cutLines.length) {
      var CL = scene.cutLines, nL = CL.length / 13;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.lineBuf);
      if (CL.length > this.lineCap) { this.lineCap = CL.length * 2; gl.bufferData(gl.ARRAY_BUFFER, this.lineCap * 4, gl.DYNAMIC_DRAW); }
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, CL);
      gl.uniform4fv(E.u.uClip, [clip.n[0], clip.n[1], clip.n[2], clip.d + (scene.capSize || 1) * 1e-4 + 1e-3]);
      gl.uniform3fv(E.u.uOff, [0, 0, 0]); gl.uniform4fv(E.u.uColor, [0.10, 0.12, 0.16, 0.95]); gl.uniform1f(E.u.uWidth, EW * 1.1 * cam.dpr);
      gl.uniform1f(E.u.uTangent, 1);
      gl.bindVertexArray(this.lineVao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, nL);
      gl.uniform4fv(E.u.uClip, clipV);
    }

    // 5. glass bodies: far side first, then near side, then their edges
    if (glass.length) {
      surfSetup(); gl.enable(gl.CULL_FACE);
      for (var passN = 0; passN < 2; passN++) {
        gl.cullFace(passN ? gl.BACK : gl.FRONT);
        for (i = 0; i < glass.length; i++) {
          it = glass[i];
          var k2 = (it.role === 'ghost' ? 0.5 : 1) * (T.glass || 1), s = it.alpha;
          surf(it, (passN ? 0.07 : 0.05) * k2 * (1 - s) + s, (T.fresnel || 0.30) * k2 * (1 - s));
        }
      }
      gl.disable(gl.CULL_FACE);
      edgeSetup();
      var gk = T.glassEdge || 0.55;
      for (i = 0; i < glass.length; i++) {
        it = glass[i];
        var ea = it.role === 'ghost' ? 0.22 : 0.42 + 0.5 * it.alpha;
        edges(it, [it.color[0] * gk, it.color[1] * gk, it.color[2] * gk, ea * (1 - it.alpha) + T.edge[3] * it.alpha], (T.edgeW || 1.15) * 0.9, 0.3);
      }
    }

    // 6. the part and caught lumps, faintly, wherever solid steel hides them
    if (scene.xray && !clip) {
      gl.enable(gl.STENCIL_TEST); gl.disable(gl.DEPTH_TEST);
      surfSetup();
      gl.stencilMask(0x40); gl.stencilFunc(gl.EQUAL, 0, 0xc0); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INVERT);
      for (var pass2 = 0; pass2 < 2; pass2++) for (i = 0; i < solid.length; i++) {
        it = solid[i]; if (it.role !== (pass2 ? 'part' : 'caught')) continue;
        surf(it, pass2 ? 0.16 : 0.34, 0.10, 0.6);
      }
      gl.stencilMask(0); gl.stencilFunc(gl.EQUAL, 0x40, 0xc0);
      edgeSetup();
      for (i = 0; i < solid.length; i++) {
        it = solid[i]; if (it.role !== 'part' && it.role !== 'caught') continue;
        edges(it, [it.color[0], it.color[1], it.color[2], 0.34], 1.0, 0);
      }
      gl.stencilMask(0xff); gl.disable(gl.STENCIL_TEST); gl.enable(gl.DEPTH_TEST);
    }

    // 6b. caught steel is faint glass: where the part hides it (a pocket sealed inside), it shows faintly through
    if (scene.xray && !clip) {
      var hid = glass.filter(function (g) { return g.role === 'caught'; });
      if (hid.length) {
        blendOn(); gl.depthMask(false); gl.depthFunc(gl.GREATER); gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK);
        surfSetup();
        for (i = 0; i < hid.length; i++) surf(hid[i], hid[i].issueLit ? 0.30 : 0.16, 0.10, 0.55);
        gl.disable(gl.CULL_FACE); edgeSetup();
        for (i = 0; i < hid.length; i++) edges(hid[i], [hid[i].color[0], hid[i].color[1], hid[i].color[2], hid[i].issueLit ? 0.7 : 0.4], 1.0, 0.3);
        gl.depthFunc(gl.LEQUAL);
      }
    }

    // 7. the highlighted body: an outline that is also faintly visible through things
    edgeSetup();
    for (i = 0; i < scene.items.length; i++) {
      it = scene.items[i]; if (!it.lit) continue;
      gl.disable(gl.DEPTH_TEST); edges(it, [T.accent[0], T.accent[1], T.accent[2], 0.20], 1.4, 0);
      gl.enable(gl.DEPTH_TEST); edges(it, [T.accent[0], T.accent[1], T.accent[2], 0.95], 1.9, 0);
    }

    gl.depthMask(true); gl.disable(gl.BLEND); gl.bindVertexArray(null);
  };

  /* A small picture of some bodies, for the part switcher. Returns a canvas. */
  Renderer.prototype.thumbnail = function (scene, w, h) {
    var gl = this.gl;
    if (!this.fbo) {
      this.fbo = gl.createFramebuffer(); this.fboTex = gl.createTexture(); this.fboDepth = gl.createRenderbuffer();
    }
    gl.bindTexture(gl.TEXTURE_2D, this.fboTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.bindRenderbuffer(gl.RENDERBUFFER, this.fboDepth);
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH24_STENCIL8, w, h);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.fboTex, 0);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.RENDERBUFFER, this.fboDepth);
    scene.target = this.fbo; scene.cam.pxW = w; scene.cam.pxH = h;
    this.draw(scene);
    var px = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    var cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    var ctx = cv.getContext('2d'), img = ctx.createImageData(w, h);
    for (var y = 0; y < h; y++) img.data.set(px.subarray((h - 1 - y) * w * 4, (h - y) * w * 4), y * w * 4);
    ctx.putImageData(img, 0, 0);
    return cv;
  };

  PM.Renderer = Renderer;
})();
