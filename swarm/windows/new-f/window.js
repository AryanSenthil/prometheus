'use strict';
/* Prometheus window, look "new-f".
   One sheet, one sentence, one timeline. An outside agent drives it through window.prometheus.
   Plain WebGL2, no libraries. Sections of this file:
     1 small maths   2 meshes from STL   3 GPU drawing   4 state and loading
     5 camera        6 opening timeline  7 picking and marks
     8 section cut   9 the page (key, parts, axes, line)   10 the outside API            */
(() => {
const $ = (s) => document.querySelector(s);
const canvas = $('#gl');
const gl = canvas.getContext('webgl2', { antialias: true, stencil: true, alpha: true, premultipliedAlpha: true });
if (!gl) { $('#line').textContent = 'This browser has no WebGL2, so there is nothing to show.'; return; }

/* ───────────────────────── 1. small maths ───────────────────────── */
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const mix = (a, b, t) => a + (b - a) * t;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const ease = (t) => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const round = (v, n = 4) => v.map((x) => +x.toFixed(n));
const RAD = Math.PI / 180;

function perspective(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
  return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
}
function lookAt(eye, x, y, z) {
  return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
}
function mat4mul(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  }
  return o;
}

/* ───────────────────────── 2. meshes from STL ───────────────────────── */
const COS_EDGE = Math.cos(30 * RAD);   // faces meeting sharper than this make a real edge

function parseSTL(buf) {
  const dv = new DataView(buf);
  if (buf.byteLength < 84) throw new Error('not a binary STL');
  const n = dv.getUint32(80, true);
  if (84 + n * 50 > buf.byteLength) throw new Error('not a binary STL');
  const P = new Float32Array(n * 9);
  let o = 84;
  for (let i = 0; i < n; i++) {
    o += 12;
    for (let k = 0; k < 9; k++) { P[i * 9 + k] = dv.getFloat32(o, true); o += 4; }
    o += 2;
  }
  return P;
}

/* Turns loose triangles into: smooth-shaded faces, real edges (sharp ones always, the others
   only when they are on the outline), and "faces" in the CAD sense: patches of triangles that
   join smoothly. A click reports which patch it landed on. */
function buildMesh(P) {
  const nt = P.length / 9;
  const vid = new Uint32Array(nt * 3);
  const seen = new Map();
  let nv = 0;
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < nt * 3; i++) {
    const x = P[i * 3], y = P[i * 3 + 1], z = P[i * 3 + 2];
    if (x < lo[0]) lo[0] = x; if (y < lo[1]) lo[1] = y; if (z < lo[2]) lo[2] = z;
    if (x > hi[0]) hi[0] = x; if (y > hi[1]) hi[1] = y; if (z > hi[2]) hi[2] = z;
    const k = Math.round(x * 2000) + '_' + Math.round(y * 2000) + '_' + Math.round(z * 2000);
    let id = seen.get(k);
    if (id === undefined) { id = nv++; seen.set(k, id); }
    vid[i] = id;
  }
  const TN = new Float32Array(nt * 3), TA = new Float32Array(nt);
  let volume = 0;
  for (let t = 0; t < nt; t++) {
    const o = t * 9;
    const ax = P[o], ay = P[o + 1], az = P[o + 2], bx = P[o + 3], by = P[o + 4], bz = P[o + 5], cx = P[o + 6], cy = P[o + 7], cz = P[o + 8];
    const ux = bx - ax, uy = by - ay, uz = bz - az, vx = cx - ax, vy = cy - ay, vz = cz - az;
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const l = Math.hypot(nx, ny, nz);
    TA[t] = l / 2;
    if (l > 1e-10) { TN[t * 3] = nx / l; TN[t * 3 + 1] = ny / l; TN[t * 3 + 2] = nz / l; }
    volume += (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6;
  }
  // edges
  const emap = new Map();
  const eI = [], eJ = [], eT1 = [], eT2 = [], eBad = [];
  for (let t = 0; t < nt; t++) for (let k = 0; k < 3; k++) {
    const i = t * 3 + k, j = t * 3 + (k + 1) % 3, a = vid[i], b = vid[j];
    if (a === b) continue;
    const key = a < b ? a * nv + b : b * nv + a;
    const e = emap.get(key);
    if (e === undefined) { emap.set(key, eI.length); eI.push(i); eJ.push(j); eT1.push(t); eT2.push(-1); eBad.push(0); }
    else if (eT2[e] < 0) eT2[e] = t; else eBad[e] = 1;
  }
  // faces: join triangles across every edge that is not sharp
  const parent = new Int32Array(nt);
  for (let t = 0; t < nt; t++) parent[t] = t;
  const find = (x) => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
  const ne = eI.length;
  const sharp = new Uint8Array(ne), flat = new Uint8Array(ne);
  for (let e = 0; e < ne; e++) {
    const t1 = eT1[e], t2 = eT2[e];
    if (t2 < 0 || eBad[e]) { sharp[e] = 1; continue; }
    if (TA[t1] < 1e-9 || TA[t2] < 1e-9) { flat[e] = 1; parent[find(t1)] = find(t2); continue; }
    const d = TN[t1 * 3] * TN[t2 * 3] + TN[t1 * 3 + 1] * TN[t2 * 3 + 1] + TN[t1 * 3 + 2] * TN[t2 * 3 + 2];
    if (d < COS_EDGE) sharp[e] = 1; else { parent[find(t1)] = find(t2); if (d > 0.99995) flat[e] = 1; }
  }
  const face = new Int32Array(nt);
  const ids = new Map();
  for (let t = 0; t < nt; t++) { const r = find(t); let g = ids.get(r); if (g === undefined) { g = ids.size; ids.set(r, g); } face[t] = g; }
  const nf = ids.size;
  // smooth normals inside a face
  const acc = new Map();
  const sums = [];
  const slot = new Int32Array(nt * 3);
  for (let t = 0; t < nt; t++) for (let k = 0; k < 3; k++) {
    const key = vid[t * 3 + k] * nf + face[t];
    let s = acc.get(key);
    if (s === undefined) { s = sums.length; acc.set(key, s); sums.push(0, 0, 0); }
    slot[t * 3 + k] = s;
    const w = TA[t];
    sums[s] += TN[t * 3] * w; sums[s + 1] += TN[t * 3 + 1] * w; sums[s + 2] += TN[t * 3 + 2] * w;
  }
  const N = new Float32Array(nt * 9);
  for (let i = 0; i < nt * 3; i++) {
    const s = slot[i]; const l = Math.hypot(sums[s], sums[s + 1], sums[s + 2]) || 1;
    N[i * 3] = sums[s] / l; N[i * 3 + 1] = sums[s + 1] / l; N[i * 3 + 2] = sums[s + 2] / l;
  }
  // edge strips: 4 corners per edge, widened on screen by the shader
  let count = 0;
  for (let e = 0; e < ne; e++) if (!flat[e] || sharp[e]) count++;
  const E = new Float32Array(count * 4 * 15);
  let w = 0;
  for (let e = 0; e < ne; e++) {
    if (flat[e] && !sharp[e]) continue;
    const i = eI[e] * 3, j = eJ[e] * 3, t1 = eT1[e] * 3, t2 = (eT2[e] < 0 ? eT1[e] : eT2[e]) * 3;
    for (let c = 0; c < 4; c++) {
      E[w++] = P[i]; E[w++] = P[i + 1]; E[w++] = P[i + 2];
      E[w++] = P[j]; E[w++] = P[j + 1]; E[w++] = P[j + 2];
      E[w++] = TN[t1]; E[w++] = TN[t1 + 1]; E[w++] = TN[t1 + 2];
      E[w++] = TN[t2]; E[w++] = TN[t2 + 1]; E[w++] = TN[t2 + 2];
      E[w++] = c & 1 ? 1 : -1; E[w++] = c >> 1; E[w++] = sharp[e];
    }
  }
  const m = { P, N, TN, TA, face, nt, nf, lo, hi, volume: Math.abs(volume), centre: mul(add(lo, hi), .5), edgeCount: count };
  m.faces = makeFaceBuffer(P, N);
  m.edges = makeStripBuffer(E, count);
  return m;
}

/* ───────────────────────── 3. GPU drawing ───────────────────────── */
function program(vs, fs, uniforms) {
  const mk = (type, src) => {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const p = gl.createProgram();
  gl.attachShader(p, mk(gl.VERTEX_SHADER, vs)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const o = { p };
  for (const u of uniforms) o[u] = gl.getUniformLocation(p, u);
  return o;
}
const faceProg = program(`#version 300 es
precision highp float;
layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNrm;
uniform mat4 uVP; uniform mat4 uV; uniform vec3 uOff;
out vec3 vN; out vec3 vW;
void main(){ vW = aPos + uOff; vN = mat3(uV) * aNrm; gl_Position = uVP * vec4(vW, 1.); }`,
`#version 300 es
precision highp float;
in vec3 vN; in vec3 vW; out vec4 o;
uniform vec4 uColor; uniform vec4 uClip; uniform float uFlat; uniform float uHatch;
void main(){
  if (dot(vW, uClip.xyz) > uClip.w) discard;
  vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n;
  float k = .66 + .21 * max(dot(n, vec3(.38, .66, .65)), 0.) + .07 * max(dot(n, vec3(-.62, -.35, .70)), 0.) + .06 * max(n.z, 0.) + .05 * (n.y * .5 + .5);
  k = mix(k, 1., uFlat);
  if (uHatch > 0.) { float h = mod(gl_FragCoord.x + gl_FragCoord.y, uHatch); if (h < 1.3) k *= .62; }
  o = vec4(uColor.rgb * k, uColor.a);
}`, ['uVP', 'uV', 'uOff', 'uColor', 'uClip', 'uFlat', 'uHatch']);

const edgeProg = program(`#version 300 es
precision highp float;
layout(location=0) in vec3 aA; layout(location=1) in vec3 aB; layout(location=2) in vec3 aN1; layout(location=3) in vec3 aN2; layout(location=4) in vec3 aK;
uniform mat4 uVP; uniform vec3 uOff; uniform vec3 uEye; uniform vec2 uPx; uniform float uW; uniform float uBias;
out vec3 vW;
void main(){
  vec3 A = aA + uOff, B = aB + uOff;
  vec3 v = uEye - (A + B) * .5;
  bool show = aK.z > .5 || dot(aN1, v) * dot(aN2, v) < 0.;
  vec4 a = uVP * vec4(A, 1.), b = uVP * vec4(B, 1.);
  if (!show || a.w < 1e-4 || b.w < 1e-4) { gl_Position = vec4(2., 2., 2., 1.); vW = A; return; }
  vec2 d = (b.xy / b.w - a.xy / a.w) / uPx;
  float l = length(d); d = l > 1e-6 ? d / l : vec2(1., 0.);
  vec4 p = mix(a, b, aK.y);
  vec2 off = (vec2(-d.y, d.x) * aK.x * uW * .5 + d * (aK.y * 2. - 1.) * uW * .3) * uPx;
  p.xy += off * p.w;
  p.z -= uBias * p.w;
  gl_Position = p; vW = mix(A, B, aK.y);
}`,
`#version 300 es
precision highp float;
in vec3 vW; out vec4 o; uniform vec4 uColor; uniform vec4 uClip;
void main(){ if (dot(vW, uClip.xyz) > uClip.w) discard; o = uColor; }`,
['uVP', 'uOff', 'uEye', 'uPx', 'uW', 'uBias', 'uColor', 'uClip']);

function makeFaceBuffer(P, N) {
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  const b1 = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b1); gl.bufferData(gl.ARRAY_BUFFER, P, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  const b2 = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b2); gl.bufferData(gl.ARRAY_BUFFER, N, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);
  return { vao, bufs: [b1, b2], count: P.length / 3 };
}
function makeStripBuffer(E, count, dynamic) {
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  const vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferData(gl.ARRAY_BUFFER, E, dynamic ? gl.DYNAMIC_DRAW : gl.STATIC_DRAW);
  for (let i = 0; i < 5; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 60, i * 12); }
  const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, stripIndex(Math.max(count, E.length / 60)), gl.STATIC_DRAW);
  gl.bindVertexArray(null);
  return { vao, bufs: [vb, ib], count, cap: E.length / 60 };
}
function stripIndex(n) {
  const I = new Uint32Array(n * 6);
  for (let e = 0; e < n; e++) { const b = e * 4; I.set([b, b + 1, b + 2, b + 2, b + 1, b + 3], e * 6); }
  return I;
}
function freeBuffer(b) { if (!b) return; gl.deleteVertexArray(b.vao); b.bufs.forEach((x) => gl.deleteBuffer(x)); }
function freeMesh(m) { if (!m) return; freeBuffer(m.faces); freeBuffer(m.edges); }

/* Loose line segments (cut outlines, pins) reuse the edge shader. */
function makeLines() { return { buf: null, data: new Float32Array(0), n: 0 }; }
function setLines(L, segs, n) {      // segs: 6 numbers per segment
  if (L.data.length < n * 60) { L.data = new Float32Array(Math.max(n * 60, 60 * 64) * 2); freeBuffer(L.buf); L.buf = null; }
  const E = L.data; let w = 0;
  for (let s = 0; s < n; s++) for (let c = 0; c < 4; c++) {
    const o = s * 6;
    E[w++] = segs[o]; E[w++] = segs[o + 1]; E[w++] = segs[o + 2]; E[w++] = segs[o + 3]; E[w++] = segs[o + 4]; E[w++] = segs[o + 5];
    E[w++] = 0; E[w++] = 0; E[w++] = 1; E[w++] = 0; E[w++] = 0; E[w++] = 1;
    E[w++] = c & 1 ? 1 : -1; E[w++] = c >> 1; E[w++] = 1;
  }
  if (!L.buf) L.buf = makeStripBuffer(E, n, true);
  else { gl.bindBuffer(gl.ARRAY_BUFFER, L.buf.bufs[0]); gl.bufferSubData(gl.ARRAY_BUFFER, 0, E, 0, n * 60); }
  L.buf.count = n; L.n = n;
}

const COL = {
  sheet: [0.925, 0.933, 0.945], ink: [0.078, 0.090, 0.110], point: [0.122, 0.220, 0.949],
  part: [0.985, 0.98, 0.965], caught: [0.859, 0.200, 0.129], ghost: [0.87, 0.88, 0.895],
  cavity: [0.42, 0.62, 0.76], core: [0.90, 0.68, 0.26], slider: [0.33, 0.66, 0.50], lifter: [0.62, 0.50, 0.80], pin: [0.58, 0.60, 0.63],
};
const css = (c) => `rgb(${c.map((x) => Math.round(clamp(x, 0, 1) * 255)).join(' ')})`;
const NOCLIP = [0, 0, 0, 1];
let cam = null;          // filled by computeCamera()

function drawFaces(buf, off, color, alpha, clip, opt = {}) {
  gl.useProgram(faceProg.p);
  gl.uniformMatrix4fv(faceProg.uVP, false, cam.vp); gl.uniformMatrix4fv(faceProg.uV, false, cam.view);
  gl.uniform3fv(faceProg.uOff, off); gl.uniform4f(faceProg.uColor, color[0], color[1], color[2], alpha);
  gl.uniform4fv(faceProg.uClip, clip || NOCLIP); gl.uniform1f(faceProg.uFlat, opt.flat || 0); gl.uniform1f(faceProg.uHatch, opt.hatch || 0);
  gl.bindVertexArray(buf.vao);
  gl.drawArrays(gl.TRIANGLES, opt.first || 0, opt.count === undefined ? buf.count : opt.count);
}
function drawEdges(buf, off, color, alpha, clip, width = 1.35, bias = 0.00012) {
  if (!buf || !buf.count) return;
  gl.useProgram(edgeProg.p);
  gl.uniformMatrix4fv(edgeProg.uVP, false, cam.vp);
  gl.uniform3fv(edgeProg.uOff, off); gl.uniform3fv(edgeProg.uEye, cam.eye);
  gl.uniform2f(edgeProg.uPx, 2 / canvas.width, 2 / canvas.height);
  gl.uniform1f(edgeProg.uW, width * cam.dpr); gl.uniform1f(edgeProg.uBias, bias);
  gl.uniform4f(edgeProg.uColor, color[0], color[1], color[2], alpha); gl.uniform4fv(edgeProg.uClip, clip || NOCLIP);
  gl.bindVertexArray(buf.vao);
  gl.drawElements(gl.TRIANGLES, buf.count * 6, gl.UNSIGNED_INT, 0);
}

/* ───────────────────────── 4. state and loading ───────────────────────── */
const S = {
  url: null, parts: [], cur: 0,
  t: 0,                    // the opening, 0 closed to 1 open. Only the timeline and the API write it.
  playing: false, tGlide: null,
  cut: { on: false, n: [1, 0, 0], offset: 0 },
  marks: [], points: [], lastClick: null,
  selected: null, hover: null, hoverFace: null, hoverRow: null,
  glass: 'auto', dirty: true, loads: 0, watch: null, watchText: null,
};
const view = { target: [0, 0, 0], dist: 400, az: -52 * RAD, el: 24 * RAD, up: [0, 0, 1], fov: 24 * RAD };
let glide = null;
const HOME = { az: -52 * RAD, el: 24 * RAD };
/* Home keeps Z up and turns round it until the pull sits on the sheet the way a vertical pull does:
   leaning a little toward you, so the opening reads as pieces parting and the cavity side shows. */
function homeFor(p) {
  if (!p) return { ...HOME, up: [0, 0, 1] };
  const want = Math.sin(HOME.el);
  let best = null, cost = Infinity;
  for (const el of [HOME.el, -HOME.el]) for (let q = 0; q < 24; q++) {
    const turn = q <= 12 ? q : q - 24;
    const c = { az: HOME.az + turn * Math.PI / 12, el, up: [0, 0, 1] };
    const k = Math.abs(dot(eyeDir(c), p.pull) - want) + Math.abs(turn) * .004 + (el < 0 ? .3 : 0);
    if (k < cost - 1e-9) { cost = k; best = c; }
  }
  return best;
}
const listeners = {};
const emit = (name, detail) => {
  (listeners[name] || []).forEach((f) => { try { f(detail); } catch (e) { console.error(e); } });
  window.dispatchEvent(new CustomEvent('prometheus:' + name, { detail }));
  if (window.parent !== window) { try { window.parent.postMessage({ prometheusEvent: name, detail }, '*'); } catch (e) { /* not cloneable */ } }
};
const redraw = () => { S.dirty = true; };
const part = () => S.parts[S.cur] || null;

async function load(url, opts = {}) {
  const my = ++S.loads;
  const file = /\.json($|\?)/.test(url) ? url : url.replace(/\/+$/, '') + '/mold.json';
  const base = file.replace(/[^/]*$/, '');
  const fresh = { cache: 'no-store' };
  let text, mold;
  try {
    const r = await fetch(file, fresh);
    if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
    text = await r.text(); mold = JSON.parse(text);
    if (!mold || !Array.isArray(mold.parts)) throw new Error('no parts in mold.json');
  } catch (e) {
    if (my === S.loads && !opts.quiet) say(`Could not read ${file}: ${e.message}.`, true);
    throw e;
  }
  const grab = async (rel) => {
    const r = await fetch(base + rel, fresh);
    if (!r.ok) throw new Error(`${rel}: ${r.status}`);
    return parseSTL(await r.arrayBuffer());
  };
  let raw;
  try {
    raw = await Promise.all(mold.parts.map(async (p) => {
      const [pm, bm, pieces, caught] = await Promise.all([
        grab(p.part), p.block ? grab(p.block).catch(() => null) : null,
        Promise.all((p.pieces || []).map((q) => grab(q.mesh))),
        Promise.all((p.caught || []).map((q) => grab(q.mesh))),
      ]);
      return { pm, bm, pieces, caught };
    }));
  } catch (e) {
    if (my === S.loads && !opts.quiet) say(`Could not read a mesh: ${e.message}.`, true);
    throw e;
  }
  if (my !== S.loads) return null;
  const old = S.parts, oldName = part() && part().name, firstLoad = !old.length;
  const sameResult = S.url === url;
  const parts = mold.parts.map((p, i) => {
    const r = raw[i];
    const used = {};
    const out = {
      name: p.name || `part ${i + 1}`, pull: unit(p.pull || [0, 0, 1]), seconds: p.seconds,
      mesh: buildMesh(r.pm), block: r.bm ? buildMesh(r.bm) : null,
      pieces: (p.pieces || []).map((q, k) => {
        const role = COL[q.role] && q.role !== 'part' && q.role !== 'caught' ? q.role : 'pin';
        const nth = used[role] = (used[role] || 0) + 1;
        const shade = [1, .84, 1.1, .7, .93, .77][(nth - 1) % 6];
        return {
          name: q.name || `${q.role}-${k + 1}`, role: q.role || 'piece', color: COL[role].map((c) => clamp(c * shade, 0, 1)),
          mesh: buildMesh(r.pieces[k]),
          moves: (q.moves || []).filter((m) => m && m.dir && m.mm > 0).map((m) => ({ dir: unit(m.dir), mm: +m.mm })),
        };
      }),
      caught: (p.caught || []).map((q, k) => ({ name: q.name || `caught-${k + 1}`, note: q.note || '', mesh: buildMesh(r.caught[k]) })),
    };
    out.caughtVolume = out.caught.reduce((s, c) => s + c.mesh.volume, 0);
    for (const q of out.pieces) {     // how the piece's own stretch of the timeline is shared between its moves
      const total = q.moves.reduce((s, m) => s + m.mm, 0) || 1;
      const ws = q.moves.map((m) => Math.max(m.mm, total * .15));
      const wsum = ws.reduce((s, x) => s + x, 0) || 1;
      let at = 0;
      q.spans = ws.map((x) => { const a = at; at += x / wsum; return [a, x / wsum]; });
      q.travel = total;
    }
    out.centre = out.mesh.centre;
    out.reach = envelope(out);
    return out;
  });
  S.parts = parts; S.url = url; S.watchText = text; S.engine = mold.engine || '';
  old.forEach((p) => { freeMesh(p.mesh); freeMesh(p.block); p.pieces.forEach((q) => freeMesh(q.mesh)); p.caught.forEach((q) => freeMesh(q.mesh)); if (p.markBufs) p.markBufs.forEach(freeBuffer); });
  let keep = -1;
  if (oldName != null) keep = parts.findIndex((p) => p.name === oldName);
  if (opts.part != null) { const i = indexOfPart(opts.part); if (i >= 0) keep = i; }
  S.cur = keep >= 0 ? keep : 0;
  S.selected = null; S.hover = null; S.hoverFace = null;
  if (sameResult) remark(); else { S.marks = []; S.points = []; }
  if (firstLoad || keep < 0 || opts.fit) { if (firstLoad) { const h = homeFor(parts[S.cur]); view.az = h.az; view.el = h.el; view.up = [0, 0, 1]; } fitNow(); }
  // S.t is not touched: a rebuild lands on the same moment of the opening.
  buildParts(); buildKey(); buildTimeline(); syncCut(); redraw();
  document.title = `${part().name} \u00b7 Prometheus`;
  if (!opts.quiet) say(describePart(true));
  emit('load', { url, parts: parts.map((p) => p.name) });
  return api.state();
}

/* Every corner the part's tooling ever reaches, so a fit keeps the whole opening in view. */
function envelope(p) {
  const pts = [];
  const box = (m, off) => { for (let i = 0; i < 8; i++) pts.push([(i & 1 ? m.hi : m.lo)[0] + off[0], (i & 2 ? m.hi : m.lo)[1] + off[1], (i & 4 ? m.hi : m.lo)[2] + off[2]]); };
  box(p.block || p.mesh, [0, 0, 0]); box(p.mesh, [0, 0, 0]);
  for (const q of p.pieces) { let off = [0, 0, 0]; box(q.mesh, off); for (const m of q.moves) { off = add(off, mul(m.dir, m.mm)); box(q.mesh, off); } }
  return pts;
}
function indexOfPart(x) {
  if (typeof x === 'number') return x >= 0 && x < S.parts.length ? Math.trunc(x) : -1;
  return S.parts.findIndex((p) => p.name === x);
}

/* ───────────────────────── 5. camera ───────────────────────── */
function basis(up) {
  const ref = Math.abs(up[0]) < .9 ? [1, 0, 0] : [0, 1, 0];
  const e1 = unit(sub(ref, mul(up, dot(ref, up))));
  return [e1, cross(up, e1)];
}
function eyeDir(v) {
  const [e1, e2] = basis(v.up), c = Math.cos(v.el);
  return add(add(mul(e1, c * Math.cos(v.az)), mul(e2, c * Math.sin(v.az))), mul(v.up, Math.sin(v.el)));
}
function anglesFor(dirToEye, up) {
  const [e1, e2] = basis(up), d = unit(dirToEye);
  return { az: Math.atan2(dot(d, e2), dot(d, e1)), el: clamp(Math.asin(clamp(dot(d, up), -1, 1)), -89.5 * RAD, 89.5 * RAD) };
}
function computeCamera() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const W = Math.max(1, Math.round(canvas.clientWidth * dpr)), H = Math.max(1, Math.round(canvas.clientHeight * dpr));
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
  const d = eyeDir(view), eye = add(view.target, mul(d, view.dist));
  const z = d, x = unit(cross(view.up, z)), y = cross(z, x);
  const aspect = W / H, tanH = Math.tan(view.fov / 2);
  let far = view.dist * 6;
  for (const p of S.parts) for (const c of p.reach) far = Math.max(far, len(sub(c, eye)) * 1.2);
  const near = Math.max(view.dist * .02, far / 20000);
  const viewM = lookAt(eye, x, y, z), proj = perspective(view.fov, aspect, near, far);
  cam = { eye, x, y, z, view: viewM, proj, vp: mat4mul(proj, viewM), aspect, tanH, W: canvas.clientWidth, H: canvas.clientHeight, dpr };
}
function project(p) {      // world to CSS pixels
  const m = cam.vp, w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
  const x = (m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w, y = (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w;
  return [(x * .5 + .5) * cam.W, (1 - (y * .5 + .5)) * cam.H, w];
}
function rayAt(px, py) {
  const nx = (px / cam.W) * 2 - 1, ny = 1 - (py / cam.H) * 2;
  const d = unit(add(add(mul(cam.x, nx * cam.tanH * cam.aspect), mul(cam.y, ny * cam.tanH)), mul(cam.z, -1)));
  return { o: cam.eye, d };
}
/* Where the camera should sit so the part and every place its tooling travels to are on the sheet. */
function fitFor(p, v = view) {
  const d = eyeDir(v), x = unit(cross(v.up, d)), y = cross(d, x);
  const W = canvas.clientWidth || 1, H = canvas.clientHeight || 1;
  const tanH = Math.tan(v.fov / 2), aspect = W / H;
  const fy = Math.max(.3, 1 - 2 * 128 / H), fx = Math.max(.3, 1 - 2 * 40 / W);   // keep clear of the text and the timeline
  let dist = 1;
  for (const c of p.reach) {
    const r = sub(c, p.centre);
    dist = Math.max(dist, Math.abs(dot(r, x)) / (tanH * aspect * fx) + dot(r, d), Math.abs(dot(r, y)) / (tanH * fy) + dot(r, d));
  }
  return { target: p.centre.slice(), dist };
}
function fitNow() { const p = part(); if (!p) return; const f = fitFor(p); view.target = f.target; view.dist = f.dist; glide = null; redraw(); }
function glideTo(to, ms = 520) {
  const from = { target: view.target.slice(), dist: view.dist, az: view.az, el: view.el };
  const goal = { target: to.target || from.target, dist: to.dist || from.dist, az: to.az === undefined ? from.az : to.az, el: to.el === undefined ? from.el : to.el };
  let da = goal.az - from.az; while (da > Math.PI) da -= 2 * Math.PI; while (da < -Math.PI) da += 2 * Math.PI;
  goal.az = from.az + da;
  if (ms <= 0 || matchMedia('(prefers-reduced-motion: reduce)').matches) { Object.assign(view, goal); glide = null; redraw(); return; }
  glide = { from, goal, t0: performance.now(), ms }; redraw();
}
function setUp(up) {
  const d = eyeDir(view); view.up = unit(up);
  const a = anglesFor(d, view.up); view.az = a.az; view.el = a.el;
}
const NAMED = { top: [0, 0, -1], bottom: [0, 0, 1], front: [0, 1, 0], back: [0, -1, 0], right: [-1, 0, 0], left: [1, 0, 0] };
function setView(dir, up, opts = {}) {
  const p = part();
  if (dir === 'home' || dir == null) return home(opts);
  if (dir === 'pull') { if (!p) return; dir = mul(p.pull, -1); }
  else if (dir === 'side') { if (!p) return; setUp(p.pull); return glideTo({ az: view.az, el: 12 * RAD, ...fitFor(p, { ...view, el: 12 * RAD }) }, opts.instant ? 0 : 520); }
  else if (typeof dir === 'string') { dir = NAMED[dir]; if (!dir) return; }
  if (up) setUp(up);
  const a = anglesFor(mul(unit(dir), -1), view.up);
  const next = { ...view, az: a.az, el: a.el };
  const to = { az: a.az, el: a.el };
  if (opts.fit !== false && p) Object.assign(to, fitFor(p, next));
  glideTo(to, opts.instant ? 0 : 520);
}
function home(opts = {}) {
  const p = part();
  setUp([0, 0, 1]);
  const h = homeFor(p), next = { ...view, az: h.az, el: h.el };
  glideTo({ az: h.az, el: h.el, ...(p ? fitFor(p, next) : {}) }, opts.instant ? 0 : 520);
}

/* ───────────────────────── 6. the opening timeline ───────────────────────── */
/* Each piece owns an equal stretch of the timeline, in leaving order. S.t is one number for the
   whole window, so stepping to another part keeps the handle where it was put. */
function progressOf(p, i, t = S.t) { const n = p.pieces.length; return n ? clamp(t * n - i, 0, 1) : 0; }
function offsetOf(p, i, t = S.t) {
  const q = p.pieces[i], g = progressOf(p, i, t);
  let off = [0, 0, 0];
  q.moves.forEach((m, k) => { const f = clamp((g - q.spans[k][0]) / q.spans[k][1], 0, 1); if (f > 0) off = add(off, mul(m.dir, m.mm * f)); });
  return off;
}
function stops(p = part()) {
  if (!p) return [];
  const n = p.pieces.length;
  const out = [{ at: 0, label: 'closed', piece: null }];
  p.pieces.forEach((q, i) => out.push({ at: (i + 1) / n, label: `${q.name} out`, piece: q.name }));
  return out;
}
function setOpening(t, why) {
  t = clamp(+t || 0, 0, 1);
  if (t === S.t) return;
  S.t = t; syncTimeline(); redraw();
  emit('opening', { opening: t, by: why || 'api' });
}
function nearestStop(dir) {
  const st = stops(), eps = 1e-6;
  if (dir > 0) return st.find((s) => s.at > S.t + eps) || st[st.length - 1];
  return [...st].reverse().find((s) => s.at < S.t - eps) || st[0];
}
function runTo(t, ms = 420, then) {
  S.playing = false; syncPlay();
  if (ms <= 0) { setOpening(t, 'step'); if (then) then(); return; }
  S.tGlide = { from: S.t, to: clamp(t, 0, 1), t0: performance.now(), ms, then }; redraw();
}
function step(dir) { const s = nearestStop(dir); if (s) runTo(s.at, 420, () => say(describeStop())); }
function play() {
  const p = part(); if (!p || !p.pieces.length) return;
  S.tGlide = null;
  if (S.t >= 1 - 1e-6) setOpening(0, 'play');
  S.playing = true; S.playLast = performance.now(); syncPlay(); redraw();
}
function pause() { if (!S.playing) return; S.playing = false; syncPlay(); }
function syncPlay() { $('#play').classList.toggle('playing', S.playing); $('#play').title = S.playing ? 'Pause (Space)' : 'Play the opening (Space)'; }

const track = $('#track'), rail = $('#rail'), stopsEl = $('#stops'), head = $('#head'), read = $('#read');
function buildTimeline() {
  const p = part();
  rail.textContent = ''; stopsEl.textContent = '';
  $('#time').classList.toggle('none', !p || !p.pieces.length);
  if (!p) return;
  const n = p.pieces.length || 1;
  p.pieces.forEach((q, i) => {
    const seg = document.createElement('div'); seg.className = 'seg';
    seg.style.left = `${i / n * 100}%`; seg.style.width = `calc(${100 / n}% + 1px)`; seg.style.setProperty('--c', css(q.color));
    seg.appendChild(document.createElement('i'));
    rail.appendChild(seg);
  });
  stops(p).forEach((s) => {
    const el = document.createElement('div'); el.className = 'stop'; el.style.left = `${s.at * 100}%`;
    el.style.setProperty('--w', `${s.at === 0 ? 64 : Math.max(24, track.clientWidth / n - 4)}px`);
    const lab = document.createElement('span'); lab.textContent = s.label; lab.title = `Go to "${s.label}"`;
    lab.addEventListener('pointerdown', (e) => e.stopPropagation());
    lab.addEventListener('click', () => runTo(s.at, 420, () => say(describeStop())));
    el.appendChild(lab); stopsEl.appendChild(el);
  });
  syncTimeline();
}
function syncTimeline() {
  const p = part(); if (!p) return;
  const n = p.pieces.length;
  head.style.left = `${S.t * 100}%`;
  track.setAttribute('aria-valuenow', Math.round(S.t * 100));
  [...rail.children].forEach((seg, i) => { seg.firstChild.style.width = `${progressOf(p, i) * 100}%`; });
  const st = stops(p);
  [...stopsEl.children].forEach((el, i) => el.classList.toggle('at', Math.abs(st[i].at - S.t) < 1e-6));
  let text = '';
  if (n) {
    const i = Math.min(n - 1, Math.floor(S.t * n - 1e-9)), g = i < 0 ? 0 : progressOf(p, i);
    if (S.t <= 1e-6) text = 'closed';
    else if (S.t >= 1 - 1e-6) text = 'open';
    else if (g >= 1 - 1e-6) text = `${p.pieces[i].name} out`;
    else text = `${p.pieces[i].name} ${len(offsetOf(p, i)).toFixed(0)} mm`;
  }
  read.textContent = text;
  read.className = S.t < .08 ? 'l' : S.t > .92 ? 'r' : '';
  [...$('#key').children].forEach((li) => { if (li.dataset.piece) li.classList.toggle('gone', progressOf(p, +li.dataset.piece) >= 1 - 1e-6); });
}
function trackAt(e) {
  const r = track.getBoundingClientRect();
  let t = clamp((e.clientX - r.left) / r.width, 0, 1);
  for (const s of stops()) if (Math.abs(s.at - t) * r.width < 6) t = s.at;   // a light magnet on the marks
  return t;
}
track.addEventListener('pointerdown', (e) => {
  if (e.button !== 0 || !part() || !part().pieces.length) return;
  track.setPointerCapture(e.pointerId); S.tGlide = null; pause();
  setOpening(trackAt(e), 'drag'); S.dragT = true; e.preventDefault();
});
track.addEventListener('pointermove', (e) => { if (S.dragT) setOpening(trackAt(e), 'drag'); });
const endDrag = () => { if (S.dragT) { S.dragT = false; say(describeStop()); } };
track.addEventListener('pointerup', endDrag); track.addEventListener('pointercancel', endDrag);
$('#play').addEventListener('click', () => (S.playing ? pause() : play()));
$('#prev').addEventListener('click', () => step(-1));
$('#next').addEventListener('click', () => step(1));

/* ───────────────────────── 7. picking and marks ───────────────────────── */
function castMesh(m, o, d, s0, sr, clip) {
  // slab test against the box first
  let t0 = 0, t1 = Infinity;
  for (let k = 0; k < 3; k++) {
    if (Math.abs(d[k]) < 1e-12) { if (o[k] < m.lo[k] || o[k] > m.hi[k]) return null; continue; }
    let a = (m.lo[k] - o[k]) / d[k], b = (m.hi[k] - o[k]) / d[k]; if (a > b) { const x = a; a = b; b = x; }
    if (a > t0) t0 = a; if (b < t1) t1 = b; if (t0 > t1) return null;
  }
  const P = m.P, tPlane = clip && Math.abs(sr) > 1e-12 ? -s0 / sr : -1;
  let best = Infinity, tri = -1, beyond = 0;
  for (let t = 0; t < m.nt; t++) {
    const i = t * 9;
    const ax = P[i], ay = P[i + 1], az = P[i + 2];
    const e1x = P[i + 3] - ax, e1y = P[i + 4] - ay, e1z = P[i + 5] - az, e2x = P[i + 6] - ax, e2y = P[i + 7] - ay, e2z = P[i + 8] - az;
    const px = d[1] * e2z - d[2] * e2y, py = d[2] * e2x - d[0] * e2z, pz = d[0] * e2y - d[1] * e2x;
    const det = e1x * px + e1y * py + e1z * pz;
    if (det > -1e-12 && det < 1e-12) continue;
    const inv = 1 / det, sx = o[0] - ax, sy = o[1] - ay, sz = o[2] - az;
    const u = (sx * px + sy * py + sz * pz) * inv; if (u < 0 || u > 1) continue;
    const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
    const v = (d[0] * qx + d[1] * qy + d[2] * qz) * inv; if (v < 0 || u + v > 1) continue;
    const tt = (e2x * qx + e2y * qy + e2z * qz) * inv; if (tt <= 1e-6) continue;
    if (clip) { if (tt > tPlane) beyond++; if (s0 + sr * tt > 0) continue; }
    if (tt < best) { best = tt; tri = t; }
  }
  let cap = false;
  if (clip && tPlane > 1e-6 && (beyond & 1) && tPlane < best) { best = tPlane; cap = true; }
  return best < Infinity ? { t: best, tri, cap } : null;
}
function pick(px, py) {
  const p = part(); if (!p || !cam) return null;
  const { o, d } = rayAt(px, py);
  const clip = S.cut.on ? cutPlane() : null;
  const s0 = clip ? dot(o, clip) - clip[3] : 0, sr = clip ? dot(d, clip) : 0;
  let best = null;
  const tryMesh = (m, off, what) => {
    const h = castMesh(m, sub(o, off), d, s0, sr, !!clip);
    if (h && (!best || h.t < best.t)) best = { ...h, ...what, mesh: m, off };
  };
  tryMesh(p.mesh, [0, 0, 0], { kind: 'part' });
  p.caught.forEach((c, i) => tryMesh(c.mesh, [0, 0, 0], { kind: 'caught', index: i }));
  p.pieces.forEach((q, i) => tryMesh(q.mesh, offsetOf(p, i), { kind: 'piece', index: i }));
  S.parts.forEach((g, i) => { if (i !== S.cur && ghostShown(g)) tryMesh(g.mesh, [0, 0, 0], { kind: 'other', index: i }); });
  if (!best) return null;
  best.point = add(o, mul(d, best.t));
  if (best.cap) best.normal = clip.slice(0, 3);
  else {
    const n = [best.mesh.TN[best.tri * 3], best.mesh.TN[best.tri * 3 + 1], best.mesh.TN[best.tri * 3 + 2]];
    best.normal = n; best.face = best.mesh.face[best.tri];
  }
  return best;
}
const LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ';
function faceBuffer(m, f) {
  const tris = []; for (let t = 0; t < m.nt; t++) if (m.face[t] === f) tris.push(t);
  const P = new Float32Array(tris.length * 9), N = new Float32Array(tris.length * 9);
  tris.forEach((t, i) => { P.set(m.P.subarray(t * 9, t * 9 + 9), i * 9); N.set(m.N.subarray(t * 9, t * 9 + 9), i * 9); });
  let area = 0; tris.forEach((t) => { area += m.TA[t]; });
  const b = makeFaceBuffer(P, N); b.area = area; return b;
}
function click(h) {
  const p = part(); if (!p) return;
  if (!h) { if (S.selected != null) { S.selected = null; syncKey(); redraw(); } return; }
  if (h.kind === 'other') { setPart(h.index); return; }
  const rec = {
    kind: h.kind, part: p.name, partIndex: S.cur, piece: null, point: round(h.point), normal: round(h.normal, 5),
    face: h.cap ? null : h.face, onCut: !!h.cap, opening: +S.t.toFixed(4), time: Date.now(),
  };
  if (h.kind === 'part') {
    rec.angleToPull = +(Math.acos(clamp(dot(h.normal, p.pull), -1, 1)) / RAD).toFixed(1);
    if (!h.cap) {
      const had = S.marks.findIndex((m) => m.partName === p.name && m.face === h.face);
      if (had >= 0) {
        const gone = S.marks.splice(had, 1)[0]; freeBuffer(gone.buf);
        rec.mark = null; rec.unmarked = gone.label;
        say(`Face ${gone.label} unmarked.`);
      } else {
        const used = new Set(S.marks.map((m) => m.label));
        const label = [...LETTERS].find((c) => !used.has(c)) || String(S.marks.length + 1);
        const buf = faceBuffer(p.mesh, h.face);
        S.marks.push({ label, partName: p.name, face: h.face, point: h.point, normal: h.normal, buf });
        rec.mark = label; rec.faceArea = +buf.area.toFixed(2);
        say(`Face ${label} marked on ${p.name}. It faces ${describeAngle(rec.angleToPull)}.`);
      }
    } else say(`A point inside ${p.name}, on the cut.`);
    S.selected = null;
  } else {
    const q = h.kind === 'piece' ? p.pieces[h.index] : p.caught[h.index];
    rec.piece = q.name;
    if (h.kind === 'piece') { rec.role = q.role; rec.pointClosed = round(sub(h.point, h.off)); }
    S.selected = { kind: h.kind, index: h.index };
    say(describePiece(p, h.kind, h.index));
  }
  S.lastClick = rec; syncKey(); redraw();
  emit('click', rec);
}
/* After a rebuild of the same result, keep each mark that still lands on the part. */
function remark() {
  const kept = [];
  for (const m of S.marks) {
    freeBuffer(m.buf);
    const p = S.parts.find((x) => x.name === m.partName); if (!p) continue;
    const h = castMesh(p.mesh, add(m.point, mul(m.normal, .5)), mul(m.normal, -1), 0, 0, false);
    if (!h || h.t > 1.5) continue;
    const face = p.mesh.face[h.tri];
    if (kept.some((k) => k.partName === m.partName && k.face === face)) continue;
    kept.push({ ...m, face, buf: faceBuffer(p.mesh, face) });
  }
  S.marks = kept;
}

/* pointer: left drag turns, right or shift drag slides, wheel zooms toward the cursor, click points */
const ptr = new Map(); let gesture = null;
canvas.addEventListener('contextmenu', (e) => e.preventDefault());
canvas.addEventListener('pointerdown', (e) => {
  canvas.setPointerCapture(e.pointerId); canvas.focus({ preventScroll: true });
  ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (ptr.size === 1) gesture = { x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, moved: false, pan: e.button !== 0 || e.shiftKey || e.ctrlKey, button: e.button };
  else if (ptr.size === 2) { const [a, b] = [...ptr.values()]; gesture = { pinch: Math.hypot(a.x - b.x, a.y - b.y), cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2, moved: true }; }
});
canvas.addEventListener('pointermove', (e) => {
  if (!ptr.has(e.pointerId)) { hoverAt(e.clientX, e.clientY); return; }
  ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (!gesture || !cam) return;
  if (gesture.pinch !== undefined && ptr.size === 2) {
    const [a, b] = [...ptr.values()], d = Math.hypot(a.x - b.x, a.y - b.y), cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2;
    glide = null; zoomAt(cx, cy, gesture.pinch / Math.max(d, 1)); slide(cx - gesture.cx, cy - gesture.cy);
    gesture.pinch = d; gesture.cx = cx; gesture.cy = cy; redraw(); return;
  }
  const dx = e.clientX - gesture.x, dy = e.clientY - gesture.y;
  if (!gesture.moved && Math.hypot(e.clientX - gesture.x0, e.clientY - gesture.y0) < 4) return;
  if (!gesture.moved) { gesture.moved = true; canvas.classList.add('grab'); setHover(null); }
  gesture.x = e.clientX; gesture.y = e.clientY; glide = null;
  if (gesture.pan) slide(dx, dy);
  else { view.az -= dx * .0075; view.el = clamp(view.el + dy * .0075, -89.5 * RAD, 89.5 * RAD); }
  redraw();
});
const release = (e) => {
  if (!ptr.has(e.pointerId)) return;
  ptr.delete(e.pointerId); canvas.classList.remove('grab');
  const g = gesture; if (ptr.size === 0) gesture = null;
  if (g && !g.moved && g.button === 0 && e.type === 'pointerup') { computeCamera(); click(pick(e.clientX, e.clientY)); }
};
canvas.addEventListener('pointerup', release); canvas.addEventListener('pointercancel', release);
canvas.addEventListener('pointerleave', () => setHover(null));
canvas.addEventListener('wheel', (e) => {
  e.preventDefault(); if (!cam) return; glide = null;
  zoomAt(e.clientX, e.clientY, Math.exp(clamp(e.deltaY, -240, 240) * .0016)); redraw();
}, { passive: false });
function slide(dx, dy) {
  const k = 2 * view.dist * cam.tanH / cam.H;
  view.target = add(view.target, add(mul(cam.x, -dx * k), mul(cam.y, dy * k)));
}
function zoomAt(px, py, f) {
  const nd = clamp(view.dist * f, 2, 1e6), real = nd / view.dist;
  const k = 2 * view.dist * cam.tanH / cam.H, ox = (px - cam.W / 2) * k, oy = -(py - cam.H / 2) * k;
  view.target = add(view.target, add(mul(cam.x, ox * (1 - real)), mul(cam.y, oy * (1 - real))));
  view.dist = nd;
}
let hoverWant = null;
function hoverAt(x, y) { hoverWant = [x, y]; redraw(); }
function setHover(h) {
  const tag = $('#tag');
  const key = h ? `${h.kind}:${h.index}:${h.kind === 'part' && !h.cap ? h.face : ''}` : '';
  if (key === (S.hoverKey || '')) { if (h && S.hover) { tag.style.transform = `translate(${hoverWant[0] + 14}px, ${hoverWant[1] + 16}px)`; } return; }
  S.hoverKey = key; S.hover = h && h.kind !== 'part' ? { kind: h.kind, index: h.index } : null;
  freeBuffer(S.hoverFace); S.hoverFace = null;
  const p = part();
  if (h && h.kind === 'part' && !h.cap) S.hoverFace = faceBuffer(p.mesh, h.face);
  canvas.classList.toggle('hit', !!h);
  let text = '';
  if (h && h.kind === 'piece') text = p.pieces[h.index].name;
  else if (h && h.kind === 'caught') text = `${p.caught[h.index].name}, caught`;
  else if (h && h.kind === 'other') text = `go to ${S.parts[h.index].name}`;
  tag.textContent = text; tag.classList.toggle('on', !!text);
  if (text) tag.style.transform = `translate(${hoverWant[0] + 14}px, ${hoverWant[1] + 16}px)`;
  syncKey(); redraw();
}

/* ───────────────────────── 8. section cut ───────────────────────── */
/* The cut is a plane fixed in the model. Switched on by hand it faces the viewer and holds the
   pull axis, so the first thing seen is the section a toolmaker would draw. */
function cutPlane() {
  const p = part(), n = S.cut.n;
  return [n[0], n[1], n[2], dot(n, p.centre) + S.cut.offset + .0137];   // the nudge keeps a plane from landing exactly on a flat face
}
function cutSpan() { const p = part(); if (!p) return 1; const m = p.mesh, n = S.cut.n; return (Math.abs(n[0]) * (m.hi[0] - m.lo[0]) + Math.abs(n[1]) * (m.hi[1] - m.lo[1]) + Math.abs(n[2]) * (m.hi[2] - m.lo[2])) / 2; }
function cutFacing() {
  const p = part(), v = eyeDir(view);
  let n = sub(v, mul(p.pull, dot(v, p.pull)));
  if (len(n) < .3) n = v;
  n = unit(n);
  let best = null, bd = Math.cos(25 * RAD);
  for (const a of [[1, 0, 0], [0, 1, 0], [0, 0, 1], [-1, 0, 0], [0, -1, 0], [0, 0, -1]]) {
    let c = sub(a, mul(p.pull, dot(a, p.pull))); if (len(c) < .5) continue; c = unit(c);
    const d = dot(c, n); if (d > bd) { bd = d; best = c; }
  }
  return best || n;
}
function section(arg) {
  const p = part();
  if (arg === undefined) return { on: S.cut.on, normal: round(S.cut.n, 5), offset: +S.cut.offset.toFixed(3) };
  if (arg === false || arg === null || (arg && arg.on === false)) { S.cut.on = false; }
  else if (p) {
    const a = arg === true ? {} : arg;
    if (a.normal) S.cut.n = unit(a.normal); else if (!S.cut.on) { S.cut.n = cutFacing(); S.cut.offset = 0; }
    if (a.offset !== undefined) S.cut.offset = +a.offset || 0;
    if (a.point) S.cut.offset = dot(S.cut.n, sub(a.point, p.centre));
    S.cut.on = true;
  }
  syncCut(); redraw(); emit('section', section());
  return section();
}
function syncCut() {
  $('#cut').classList.toggle('on', S.cut.on);
  $('#cutbtn').setAttribute('aria-pressed', S.cut.on);
  const span = cutSpan();
  $('#depth i').style.left = `${clamp(.5 - S.cut.offset / span / 2, 0, 1) * 100}%`;
}
$('#cutbtn').addEventListener('click', () => { section(!S.cut.on); say(S.cut.on ? 'Cut open, facing you. Steel is filled in its own colour.' : 'Cut closed.'); });
const depth = $('#depth');
const depthAt = (e) => { const r = depth.getBoundingClientRect(); S.cut.offset = (.5 - clamp((e.clientX - r.left) / r.width, 0, 1)) * 2 * cutSpan(); syncCut(); redraw(); };
depth.addEventListener('pointerdown', (e) => { depth.setPointerCapture(e.pointerId); S.dragD = true; depthAt(e); });
depth.addEventListener('pointermove', (e) => { if (S.dragD) depthAt(e); });
depth.addEventListener('pointerup', () => { S.dragD = false; emit('section', section()); });
depth.addEventListener('dblclick', () => { S.cut.offset = 0; syncCut(); redraw(); });

const capBuf = (() => {
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  const b1 = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b1); gl.bufferData(gl.ARRAY_BUFFER, 72, gl.DYNAMIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  gl.disableVertexAttribArray(1); gl.bindVertexArray(null);
  return { vao, b1, count: 6 };
})();
function setCapQuad(clip, p) {
  const n = clip.slice(0, 3), c = add(p.centre, mul(n, clip[3] - dot(n, p.centre)));
  const u = unit(cross(n, Math.abs(n[2]) < .9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u);
  let r = 1; for (const q of p.reach) r = Math.max(r, len(sub(q, p.centre)));
  r *= 1.5;
  const k = (a, b) => add(c, add(mul(u, a * r), mul(v, b * r)));
  const q = [k(-1, -1), k(1, -1), k(1, 1), k(-1, -1), k(1, 1), k(-1, 1)];
  gl.bindBuffer(gl.ARRAY_BUFFER, capBuf.b1); gl.bufferSubData(gl.ARRAY_BUFFER, 0, new Float32Array(q.flat()));
}
/* Fill the cut face of one closed solid: count its surfaces behind the plane into the stencil,
   then paint the plane wherever the count says "inside". */
function drawCap(m, off, color, clip, hatch) {
  gl.clear(gl.STENCIL_BUFFER_BIT);
  gl.enable(gl.STENCIL_TEST); gl.colorMask(false, false, false, false); gl.depthMask(false); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE);
  gl.stencilFunc(gl.ALWAYS, 0, 0xff);
  gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.INCR_WRAP); gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.DECR_WRAP);
  drawFaces(m.faces, off, color, 1, clip);
  gl.colorMask(true, true, true, true); gl.depthMask(true); gl.enable(gl.DEPTH_TEST);
  gl.stencilFunc(gl.NOTEQUAL, 0, 0xff); gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);
  gl.vertexAttrib3f(1, 0, 0, 1);
  drawFaces(capBuf, [0, 0, 0], color.map((c) => c * .9), 1, null, { flat: 1, hatch });
  gl.disable(gl.STENCIL_TEST);
}
const cutLines = makeLines(); let cutSegs = new Float32Array(6 * 4096);
function outlineOf(m, off, clip, n0) {      // where the plane meets the mesh, as segments
  const P = m.P, nx = clip[0], ny = clip[1], nz = clip[2], d = clip[3] - (nx * off[0] + ny * off[1] + nz * off[2]);
  let n = n0;
  for (let t = 0; t < m.nt; t++) {
    const i = t * 9;
    const s0 = nx * P[i] + ny * P[i + 1] + nz * P[i + 2] - d, s1 = nx * P[i + 3] + ny * P[i + 4] + nz * P[i + 5] - d, s2 = nx * P[i + 6] + ny * P[i + 7] + nz * P[i + 8] - d;
    const a = s0 > 0, b = s1 > 0, c = s2 > 0;
    if (a === b && b === c) continue;
    if (n * 6 + 6 > cutSegs.length) { const g = new Float32Array(cutSegs.length * 2); g.set(cutSegs); cutSegs = g; }
    let w = n * 6;
    const put = (j, k, sj, sk) => { const f = sj / (sj - sk); for (let x = 0; x < 3; x++) cutSegs[w++] = P[i + j * 3 + x] + (P[i + k * 3 + x] - P[i + j * 3 + x]) * f + off[x]; };
    if (a !== b) put(0, 1, s0, s1);
    if (b !== c) put(1, 2, s1, s2);
    if (c !== a) put(2, 0, s2, s0);
    n++;
  }
  return n;
}

/* ───────────────────────── drawing one frame ───────────────────────── */
const pinLines = makeLines();
function ghostShown(g) {       // another part is drawn faintly unless it would sit inside this part's steel
  const p = part(), b = p.block || p.mesh;
  for (let k = 0; k < 3; k++) if (g.mesh.hi[k] < b.lo[k] || g.mesh.lo[k] > b.hi[k]) return true;
  return false;
}
function solidity(p, i) {
  if (S.glass === 'none') return 1; if (S.glass === 'all') return 0;
  return smooth(0, .1, progressOf(p, i));
}
function draw() {
  computeCamera();
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(COL.sheet[0], COL.sheet[1], COL.sheet[2], 1); gl.clearStencil(0);
  gl.colorMask(true, true, true, true); gl.depthMask(true); gl.stencilMask(0xff);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
  const p = part(); if (!p) return;
  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
  gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const Z = [0, 0, 0], clip = S.cut.on ? cutPlane() : null;
  const offs = p.pieces.map((q, i) => offsetOf(p, i)), sol = p.pieces.map((q, i) => solidity(p, i));

  S.parts.forEach((g, i) => { if (i !== S.cur && ghostShown(g)) { drawFaces(g.mesh.faces, Z, COL.ghost, 1, null); gl.enable(gl.BLEND); drawEdges(g.mesh.edges, Z, COL.ink, .28, null, 1.1); gl.disable(gl.BLEND); } });

  // the part, and what is pointed at on it
  drawFaces(p.mesh.faces, Z, COL.part, 1, clip);
  gl.enable(gl.BLEND); gl.depthMask(false);
  for (const m of S.marks) if (m.partName === p.name) drawFaces(m.buf, Z, COL.point, .62, clip, { flat: .55 });
  if (S.hoverFace) drawFaces(S.hoverFace, Z, COL.point, .16, clip, { flat: 1 });
  gl.depthMask(true); gl.disable(gl.BLEND);
  drawEdges(p.mesh.edges, Z, COL.ink, 1, clip, 1.4);

  for (const c of p.caught) { drawFaces(c.mesh.faces, Z, COL.caught, 1, clip); drawEdges(c.mesh.edges, Z, [.33, .04, .02], 1, clip, 1.3); }
  p.pieces.forEach((q, i) => { if (sol[i] >= .999) { drawFaces(q.mesh.faces, offs[i], q.color, 1, clip); drawEdges(q.mesh.edges, offs[i], COL.ink, 1, clip, 1.3); } });

  if (clip) {
    setCapQuad(clip, p);
    drawCap(p.mesh, Z, COL.part, clip, 6 * cam.dpr);
    for (const c of p.caught) drawCap(c.mesh, Z, COL.caught, clip, 0);
    p.pieces.forEach((q, i) => drawCap(q.mesh, offs[i], q.color, clip, 0));
    let n = outlineOf(p.mesh, Z, clip, 0);
    for (const c of p.caught) n = outlineOf(c.mesh, Z, clip, n);
    p.pieces.forEach((q, i) => { n = outlineOf(q.mesh, offs[i], clip, n); });
    setLines(cutLines, cutSegs, n);
    drawEdges(cutLines.buf, Z, COL.ink, 1, null, 1.7, 0.0002);
  }

  // glass: pieces still closed on the part, far ones first
  const glass = p.pieces.map((q, i) => i).filter((i) => sol[i] < .999)
    .sort((a, b) => len(sub(add(p.pieces[b].mesh.centre, offs[b]), cam.eye)) - len(sub(add(p.pieces[a].mesh.centre, offs[a]), cam.eye)));
  if (glass.length) {
    gl.enable(gl.BLEND);
    for (const i of glass) {
      const q = p.pieces[i], a = mix(.13, 1, sol[i]);
      gl.depthMask(a > .7);
      if (!clip) { gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); }
      drawFaces(q.mesh.faces, offs[i], q.color, a, clip);
      gl.disable(gl.CULL_FACE); gl.depthMask(false);
      drawEdges(q.mesh.edges, offs[i], COL.ink, mix(.26, 1, sol[i]), clip, 1.2);
    }
    gl.depthMask(true); gl.disable(gl.BLEND);
  }

  // what is being pointed at: a heavy outline that shows through
  const hi = S.hoverRow || S.hover || S.selected;
  if (hi) {
    const m = hi.kind === 'piece' ? p.pieces[hi.index] : p.caught[hi.index];
    if (m) {
      const off = hi.kind === 'piece' ? offs[hi.index] : Z;
      gl.enable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
      drawEdges(m.mesh.edges, off, COL.point, .22, clip, 2.6);
      gl.enable(gl.DEPTH_TEST);
      drawEdges(m.mesh.edges, off, COL.point, 1, clip, 2.6, 0.0003);
      gl.disable(gl.BLEND);
    }
  }
  // the part and what is caught on it always show, even through steel
  gl.enable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
  drawEdges(p.mesh.edges, Z, COL.ink, .2, clip, 1.1);
  for (const c of p.caught) drawEdges(c.mesh.edges, Z, COL.caught, .5, clip, 1.2);
  gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
  drawPins(p);
  gl.disable(gl.POLYGON_OFFSET_FILL);
}
function drawPins(p) {
  const pins = $('#pins');
  const all = [...S.marks.filter((m) => m.partName === p.name).map((m) => ({ ...m, human: true })), ...S.points];
  while (pins.children.length > all.length) pins.lastChild.remove();
  while (pins.children.length < all.length) pins.appendChild(document.createElement('b'));
  if (!all.length) return;
  const segs = [];
  all.forEach((m, i) => {
    const px = 2 * len(sub(m.point, cam.eye)) * cam.tanH / cam.H;     // one screen pixel, in mm, at the pin
    const n = m.normal || cam.z, tip = add(m.point, mul(n, 34 * px));
    const u = unit(cross(n, Math.abs(n[2]) < .9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u), r = 7 * px;
    for (let k = 0; k < 20; k++) {
      const a = k / 20 * 2 * Math.PI, b = (k + 1) / 20 * 2 * Math.PI;
      segs.push(...add(m.point, add(mul(u, Math.cos(a) * r), mul(v, Math.sin(a) * r))), ...add(m.point, add(mul(u, Math.cos(b) * r), mul(v, Math.sin(b) * r))));
    }
    segs.push(...m.point, ...tip);
    const s = project(tip), el = pins.children[i];
    el.textContent = m.label; el.className = m.human ? '' : 'agent';
    el.style.transform = `translate(${s[0].toFixed(1)}px, ${s[1].toFixed(1)}px)`;
    el.style.display = s[2] > 0 ? '' : 'none';
  });
  setLines(pinLines, segs, segs.length / 6);
  gl.enable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
  drawEdges(pinLines.buf, [0, 0, 0], COL.sheet, .9, null, 4.2);
  drawEdges(pinLines.buf, [0, 0, 0], COL.point, 1, null, 1.8);
  gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
}

/* ?raf=timer drives frames from a timer, for test browsers that never fire animation frames */
const raf = new URLSearchParams(location.search).get('raf') === 'timer' ? (f) => setTimeout(() => f(performance.now()), 16) : (f) => requestAnimationFrame(f);
function frame(now) {
  raf(frame);
  if (glide) {
    const k = clamp((now - glide.t0) / glide.ms, 0, 1), e = ease(k), f = glide.from, g = glide.goal;
    view.target = [mix(f.target[0], g.target[0], e), mix(f.target[1], g.target[1], e), mix(f.target[2], g.target[2], e)];
    view.dist = mix(f.dist, g.dist, e); view.az = mix(f.az, g.az, e); view.el = mix(f.el, g.el, e);
    if (k >= 1) glide = null; S.dirty = true;
  }
  if (S.tGlide) {
    const g = S.tGlide, k = clamp((now - g.t0) / g.ms, 0, 1);
    setOpening(mix(g.from, g.to, ease(k)), 'step');
    if (k >= 1) { S.tGlide = null; setOpening(g.to, 'step'); if (g.then) g.then(); }
    S.dirty = true;
  }
  if (S.playing) {
    const p = part(), n = p ? p.pieces.length : 0, dt = Math.min(.1, (now - S.playLast) / 1000); S.playLast = now;
    if (!n) pause();
    else {
      const t = S.t + dt / (n * 1.6);
      if (t >= 1) { setOpening(1, 'play'); pause(); say(describeStop()); } else setOpening(t, 'play');
    }
    S.dirty = true;
  }
  if (canvas.clientWidth !== (cam && cam.W) || canvas.clientHeight !== (cam && cam.H)) S.dirty = true;
  if (!S.dirty) return;
  S.dirty = false;
  if (hoverWant && !gesture) { computeCamera(); setHover(pick(hoverWant[0], hoverWant[1])); }
  draw();
  if (part()) { syncAxes(); syncArrows(); }
}

/* ───────────────────────── 9. the page ───────────────────────── */
const lineEl = $('#line');
function say(text, bad) {
  if (lineEl.textContent === text) return;
  lineEl.classList.toggle('bad', !!bad);
  lineEl.classList.add('swap');
  setTimeout(() => { lineEl.textContent = text; lineEl.classList.remove('swap'); }, 90);
  S.line = text; emit('line', { text });
}
const WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve'];
const count = (n, one, many) => `${n <= 12 ? WORDS[n] : n} ${n === 1 ? one : many || one + 's'}`;
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const vol = (v) => v >= 1000 ? `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)} cm³` : `${v >= 10 ? v.toFixed(0) : v.toFixed(1)} mm³`;
function describeDir(d) {
  const names = ['X', 'Y', 'Z'], order = [0, 1, 2].sort((a, b) => Math.abs(d[b]) - Math.abs(d[a]));
  const ax = (i) => (d[i] < 0 ? '−' : '+') + names[i];
  const ang = Math.acos(clamp(Math.abs(d[order[0]]), 0, 1)) / RAD;
  if (ang < .6) return ax(order[0]);
  if (Math.abs(d[order[2]]) < .02) return Math.abs(ang - 45) < .6 ? ax(order[0]) + ax(order[1]) : `${ax(order[0])} tipped ${ang.toFixed(0)}° to ${ax(order[1])}`;
  return `(${d.map((x) => x.toFixed(2).replace('-', '−')).join(', ')})`;
}
function toPull(d, pull) {      // a piece's direction, said the way a toolmaker would: against the pull
  const a = Math.acos(clamp(dot(d, pull), -1, 1)) / RAD;
  if (a < .6) return 'with the pull';
  if (a > 179.4) return 'against the pull';
  if (Math.abs(a - 90) < .6) return 'square to the pull';
  return a < 90 ? `${a.toFixed(0)}\u00b0 off the pull` : `${(180 - a).toFixed(0)}\u00b0 off against the pull`;
}
function describeAngle(a) {
  if (a < 1) return 'straight along the pull';
  if (a > 179) return 'straight against the pull';
  if (Math.abs(a - 90) < .05) return 'square to the pull';
  return a < 90 ? `${a.toFixed(a < 10 ? 1 : 0)}° off the pull` : `${(180 - a).toFixed(180 - a < 10 ? 1 : 0)}° off the far side of the pull`;
}
function describeCaught(p) {
  const n = p.caught.length;
  return n ? `${count(n, 'lump')} caught, ${vol(p.caughtVolume)}` : 'nothing caught';
}
function describePart(full) {
  const p = part(); if (!p) return 'Nothing to show yet.';
  const where = S.parts.length > 1 ? `${p.name}, ${S.cur + 1} of ${S.parts.length}` : p.name;
  return `${cap(where)}. Pulled along ${describeDir(p.pull)}. ${cap(count(p.pieces.length, 'piece'))}, ${describeCaught(p)}.`;
}
function describeStop() {
  const p = part(); if (!p) return '';
  const n = p.pieces.length;
  if (S.t <= 1e-6) return `Mold closed. ${cap(describeCaught(p))}.`;
  if (S.t >= 1 - 1e-6) return p.caught.length ? `Mold open. ${cap(count(p.caught.length, 'lump'))} stay${p.caught.length === 1 ? 's' : ''} on the part.` : 'Mold open. Every piece came away.';
  const i = Math.min(n - 1, Math.floor(S.t * n - 1e-9)), q = p.pieces[i], g = progressOf(p, i);
  if (g >= 1 - 1e-6) return `${cap(q.name)} out: ${q.travel.toFixed(0)} mm along ${describeDir(q.moves[q.moves.length - 1].dir)}.`;
  return `${cap(q.name)} is ${len(offsetOf(p, i)).toFixed(0)} mm out of ${q.travel.toFixed(0)}.`;
}
const ORD = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth'];
function describePiece(p, kind, i) {
  if (kind === 'caught') { const c = p.caught[i]; return `${cap(c.name)} is caught, ${vol(c.mesh.volume)}${c.note ? ': ' + c.note : ''}.`; }
  const q = p.pieces[i];
  if (!q.moves.length) return `${cap(q.name)}: no move given.`;
  const way = q.moves.map((m) => `${m.mm.toFixed(0)} mm along ${describeDir(m.dir)}`).join(', then ');
  return `${cap(q.name)} leaves ${ORD[i] || `number ${i + 1}`}: ${way}.`;
}

/* parts strip */
const partsEl = $('#parts');
const CHEV = (d) => `<svg viewBox="0 0 20 20"><path d="${d}"/></svg>`;
function thumbnail(p, cnv) {      // a small line drawing of the part, made with the same renderer
  const s = 2, w = 64 * s, h = 46 * s;
  cnv.width = w; cnv.height = h;
  if (canvas.width < w || canvas.height < h) return;
  const keepCam = cam, m = p.mesh;
  const v = homeFor(p);
  const d = eyeDir(v), x = unit(cross(v.up, d)), y = cross(d, x), tanH = Math.tan(view.fov / 2), aspect = w / h;
  let dist = 1;
  for (let i = 0; i < 8; i++) {
    const r = sub([(i & 1 ? m.hi : m.lo)[0], (i & 2 ? m.hi : m.lo)[1], (i & 4 ? m.hi : m.lo)[2]], m.centre);
    dist = Math.max(dist, Math.abs(dot(r, x)) / (tanH * aspect * .86) + dot(r, d), Math.abs(dot(r, y)) / (tanH * .86) + dot(r, d));
  }
  const eye = add(m.centre, mul(d, dist));
  const viewM = lookAt(eye, x, y, d), proj = perspective(view.fov, aspect, dist * .05, dist * 4);
  cam = { eye, x, y, z: d, view: viewM, proj, vp: mat4mul(proj, viewM), dpr: s };
  gl.viewport(0, 0, w, h); gl.enable(gl.SCISSOR_TEST); gl.scissor(0, 0, w, h);
  gl.colorMask(true, true, true, true); gl.depthMask(true);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.disable(gl.STENCIL_TEST);
  gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
  drawFaces(m.faces, [0, 0, 0], COL.part, 1, null);
  drawEdgesSized(m.edges, w, h, 1.1 * s);      // the edge shader sizes lines from the target size
  gl.disable(gl.SCISSOR_TEST); gl.disable(gl.POLYGON_OFFSET_FILL);
  const c2 = cnv.getContext('2d'); c2.clearRect(0, 0, w, h);
  c2.drawImage(canvas, 0, canvas.height - h, w, h, 0, 0, w, h);
  cam = keepCam;
}
function drawEdgesSized(buf, w, h, width) {
  gl.useProgram(edgeProg.p);
  gl.uniformMatrix4fv(edgeProg.uVP, false, cam.vp); gl.uniform3fv(edgeProg.uOff, [0, 0, 0]); gl.uniform3fv(edgeProg.uEye, cam.eye);
  gl.uniform2f(edgeProg.uPx, 2 / w, 2 / h); gl.uniform1f(edgeProg.uW, width); gl.uniform1f(edgeProg.uBias, 0.00012);
  gl.uniform4f(edgeProg.uColor, COL.ink[0], COL.ink[1], COL.ink[2], 1); gl.uniform4fv(edgeProg.uClip, NOCLIP);
  gl.bindVertexArray(buf.vao); gl.drawElements(gl.TRIANGLES, buf.count * 6, gl.UNSIGNED_INT, 0);
}
function buildParts() {
  partsEl.textContent = '';
  partsEl.classList.toggle('one', S.parts.length < 2);
  const prev = document.createElement('button'); prev.className = 'arrow'; prev.type = 'button'; prev.title = 'Previous part ([)'; prev.setAttribute('aria-label', 'Previous part');
  prev.innerHTML = CHEV('M12.5 4.5 7 10l5.5 5.5'); prev.addEventListener('click', () => setPart(S.cur - 1));
  const next = document.createElement('button'); next.className = 'arrow'; next.type = 'button'; next.title = 'Next part (])'; next.setAttribute('aria-label', 'Next part');
  next.innerHTML = CHEV('M7.5 4.5 13 10l-5.5 5.5'); next.addEventListener('click', () => setPart(S.cur + 1));
  const strip = document.createElement('div'); strip.className = 'strip';
  computeCamera();
  S.parts.forEach((p, i) => {
    const b = document.createElement('button'); b.className = 'p'; b.type = 'button';
    b.title = `${p.name}: ${describeCaught(p)}` + (S.parts.length > 1 && i < 9 ? ` (key ${i + 1})` : '');
    const c = document.createElement('canvas'); thumbnail(p, c); b.appendChild(c);
    const n = document.createElement('span'); n.className = 'n';
    if (S.parts.length > 1) { const k = document.createElement('i'); k.textContent = i + 1; n.appendChild(k); }
    n.appendChild(document.createTextNode(p.name)); b.appendChild(n);
    if (p.caught.length) { const badge = document.createElement('span'); badge.className = 'c'; badge.textContent = p.caught.length; b.appendChild(badge); }
    b.addEventListener('click', () => setPart(i));
    strip.appendChild(b);
  });
  partsEl.append(prev, strip, next);
  syncParts();
}
function syncParts() {
  [...partsEl.querySelectorAll('.p')].forEach((b, i) => { b.setAttribute('aria-current', i === S.cur); if (i === S.cur) b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
}
/* Stepping to a part carries the view across: same direction, same opening, new centre. */
function setPart(x, opts = {}) {
  let i = typeof x === 'number' ? x : indexOfPart(x);
  const n = S.parts.length; if (!n || i == null || Number.isNaN(i)) return null;
  if (typeof x === 'number') i = ((Math.trunc(x) % n) + n) % n;
  if (i < 0) return null;
  if (i !== S.cur) {
    S.cur = i; S.selected = null; S.hover = null; S.hoverKey = ''; freeBuffer(S.hoverFace); S.hoverFace = null;
    if (S.cut.on) { S.cut.n = cutFacing(); S.cut.offset = 0; }
    buildKey(); buildTimeline(); syncParts(); syncCut();
    glideTo(fitFor(part()), opts.instant ? 0 : 560);
    say(describePart()); document.title = `${part().name} \u00b7 Prometheus`;
    emit('part', { part: part().name, partIndex: i });
  }
  redraw();
  return part().name;
}

/* the key */
const keyEl = $('#key');
const ARROW = '<svg viewBox="-10 -10 20 20"><g class="arr"><path d="M-7 0H6"/><path d="M2.5-3.5 6.5 0 2.5 3.5"/></g><g class="dot"><circle r="5.5"/><circle class="in" r="1.3" fill="currentColor" stroke="none"/><path class="x" d="M-3.6-3.6 3.6 3.6M-3.6 3.6 3.6-3.6"/></g></svg>';
function buildKey() {
  keyEl.textContent = '';
  const p = part(); if (!p) return;
  const row = (cls, swatch, name, dirs, text, hi) => {
    const li = document.createElement('li'); li.className = cls;
    const s = document.createElement('span'); s.className = 's'; if (swatch) s.style.background = swatch;
    const n = document.createElement('span'); n.className = 'n'; n.textContent = name;
    const a = document.createElement('span'); a.className = 'a'; if (dirs) { a.innerHTML = ARROW; a._dir = dirs; }
    const d = document.createElement('span'); d.className = 'd'; d.textContent = text;
    li.append(s, n, a, d);
    if (hi) {
      li._hi = hi;
      li.addEventListener('pointerenter', () => { S.hoverRow = hi; syncKey(); redraw(); });
      li.addEventListener('pointerleave', () => { S.hoverRow = null; syncKey(); redraw(); });
      li.addEventListener('click', () => {
        const same = S.selected && S.selected.kind === hi.kind && S.selected.index === hi.index;
        S.selected = same ? null : hi; syncKey(); redraw();
        if (!same) say(describePiece(p, hi.kind, hi.index));
      });
    }
    keyEl.appendChild(li); return li;
  };
  p.pieces.forEach((q, i) => {
    const last = q.moves[q.moves.length - 1];
    const text = q.moves.length ? `${toPull(last.dir, p.pull)}  ${q.travel.toFixed(0)} mm${q.moves.length > 1 ? `, ${q.moves.length} moves` : ''}` : 'no move';
    const li = row('piece', css(q.color), q.name, last ? last.dir : null, text, { kind: 'piece', index: i });
    li.dataset.piece = i; li.title = describePiece(p, 'piece', i);
  });
  const order = p.caught.map((c, i) => i).sort((a, b) => p.caught[b].mesh.volume - p.caught[a].mesh.volume);
  const shown = order.length > 7 ? order.slice(0, 6) : order;
  shown.forEach((i) => row('caught', '', p.caught[i].name, null, `caught  ${vol(p.caught[i].mesh.volume)}`, { kind: 'caught', index: i }));
  if (shown.length < order.length) {
    const rest = order.slice(shown.length), v = rest.reduce((s, i) => s + p.caught[i].mesh.volume, 0);
    const li = document.createElement('li'); li.className = 'more'; li.textContent = `and ${count(rest.length, 'smaller caught lump')}, ${vol(v)}`; keyEl.appendChild(li);
  }
  syncKey();
}
function syncKey() {
  const hi = S.hoverRow || S.hover || S.selected;
  [...keyEl.children].forEach((li) => li.classList.toggle('on', !!(hi && li._hi && li._hi.kind === hi.kind && li._hi.index === hi.index)));
}
function syncArrows() {      // each arrow is the piece's direction as it looks from where you stand
  for (const a of keyEl.querySelectorAll('.a')) {
    if (!a._dir) continue;
    const sx = dot(a._dir, cam.x), sy = -dot(a._dir, cam.y), sz = dot(a._dir, cam.z), l = Math.hypot(sx, sy);
    const arr = a.querySelector('.arr'), dotg = a.querySelector('.dot');
    const flatOn = l < .3;
    arr.style.display = flatOn ? 'none' : ''; dotg.style.display = flatOn ? '' : 'none';
    if (flatOn) { dotg.querySelector('.in').style.display = sz > 0 ? '' : 'none'; dotg.querySelector('.x').style.display = sz > 0 ? 'none' : ''; }
    else arr.setAttribute('transform', `rotate(${(Math.atan2(sy, sx) / RAD).toFixed(1)})`);
  }
}

/* axes marker */
const axesEl = $('#axes');
const SVGNS = 'http://www.w3.org/2000/svg';
const axisNodes = [];
(function buildAxes() {
  const mk = (tag, attrs, parent) => { const e = document.createElementNS(SVGNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.appendChild(e); return e; };
  [['X', [1, 0, 0]], ['Y', [0, 1, 0]], ['Z', [0, 0, 1]]].forEach(([name, dir]) => {
    const g = mk('g', {}, axesEl);
    const o = { name, dir, g, line: mk('line', { x1: 0, y1: 0 }, g), tip: mk('circle', { class: 'tip', r: 7.5 }, g), text: mk('text', {}, g) };
    o.text.textContent = name;
    const t = mk('title', {}, g); t.textContent = `Look along ${name}`;
    o.tip.addEventListener('click', () => {
      const from = eyeDir(view), same = dot(from, dir) > .995;
      setView(mul(dir, same ? 1 : -1), null, {});
    });
    axisNodes.push(o);
  });
  const g = mk('g', { class: 'pull' }, axesEl);
  const o = { pull: true, g, line: mk('line', { x1: 0, y1: 0 }, g), head: mk('path', { d: 'M0 0' }, g), text: mk('text', {}, g) };
  o.text.textContent = 'pull';
  const t = mk('title', {}, g); t.textContent = 'Stand the pull upright';
  const go = () => { setView('side'); say('The pull now points up the sheet. Home puts Z back up.'); };
  o.head.addEventListener('click', go); o.text.addEventListener('click', go);
  axisNodes.push(o);
})();
function syncAxes() {
  const p = part(), R = 34;
  const items = axisNodes.map((o) => {
    const d = o.pull ? p.pull : o.dir;
    return { o, x: dot(d, cam.x) * R, y: -dot(d, cam.y) * R, z: dot(d, cam.z), d };
  }).sort((a, b) => a.z - b.z);
  for (const it of items) {
    const { o, x, y, z } = it;
    axesEl.appendChild(o.g);
    if (o.pull) {
      const k = 1.22, l = Math.hypot(x, y) || 1, ux = x / l, uy = y / l, tx = x * k, ty = y * k;
      o.line.setAttribute('x2', tx - ux * 5); o.line.setAttribute('y2', ty - uy * 5);
      o.head.setAttribute('d', l < 4 ? `M${tx - 4} ${ty}a4 4 0 1 0 8 0a4 4 0 1 0-8 0` : `M${tx + ux * 3} ${ty + uy * 3}L${tx - ux * 6 - uy * 4} ${ty - uy * 6 + ux * 4}L${tx - ux * 6 + uy * 4} ${ty - uy * 6 - ux * 4}Z`);
      o.text.setAttribute('x', tx + ux * 13); o.text.setAttribute('y', ty + uy * 10);
    } else {
      const l = Math.hypot(x, y) || 1, s = Math.max(0, l - 7.5) / l;
      o.line.setAttribute('x2', x * s); o.line.setAttribute('y2', y * s);
      o.tip.setAttribute('cx', x); o.tip.setAttribute('cy', y); o.text.setAttribute('x', x); o.text.setAttribute('y', y + .5);
      o.g.setAttribute('class', (z < -.15 ? 'back ' : '') + (Math.abs(dot(o.dir, view.up)) > .999 ? 'up' : ''));
    }
  }
}
$('#home').addEventListener('click', () => { home(); say('Home view. Z is up.'); });

/* keys */
window.addEventListener('keydown', (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key;
  if ((k === ' ' || k === 'Enter') && e.target instanceof HTMLButtonElement) return;     // the focused button acts by itself
  if (k === ' ') { S.playing ? pause() : play(); }
  else if (k === 'ArrowRight') { e.shiftKey ? (S.tGlide = null, pause(), setOpening(S.t + .01, 'key')) : step(1); }
  else if (k === 'ArrowLeft') { e.shiftKey ? (S.tGlide = null, pause(), setOpening(S.t - .01, 'key')) : step(-1); }
  else if (k === ']' || k === 'PageDown') setPart(S.cur + 1);
  else if (k === '[' || k === 'PageUp') setPart(S.cur - 1);
  else if (k >= '1' && k <= '9' && S.parts.length > 1) { if (+k <= S.parts.length) setPart(+k - 1); }
  else if (k === 'h' || k === 'H') { home(); say('Home view. Z is up.'); }
  else if (k === 'c' || k === 'C') $('#cutbtn').click();
  else if (k === 'Escape') { S.selected = null; syncKey(); redraw(); }
  else return;
  e.preventDefault();
});
window.addEventListener('resize', () => { buildTimeline(); redraw(); });
/* A mouse click on a control must not leave the keyboard there: Space stays "play", arrows stay "step". */
document.addEventListener('pointerdown', (e) => { if (e.target.closest && e.target.closest('button')) e.preventDefault(); }, true);

/* ───────────────────────── 10. the outside API ───────────────────────── */
const api = {
  version: 'new-f 1',
  /* load(folderOrMoldJson, {part, fit, quiet}) -> Promise<state>. Reloading keeps the opening and the view. */
  load,
  reload: (opts) => (S.url ? load(S.url, opts) : Promise.resolve(null)),
  /* watch(true) re-reads mold.json about once a second and reloads when the engine rewrites it. */
  watch(on = true, ms = 1000) {
    clearInterval(S.watch); S.watch = null;
    if (on) S.watch = setInterval(async () => {
      if (!S.url || S.loading) return;
      try {
        const file = /\.json($|\?)/.test(S.url) ? S.url : S.url.replace(/\/+$/, '') + '/mold.json';
        const r = await fetch(file, { cache: 'no-store' }); if (!r.ok) return;
        const text = await r.text();
        if (text !== S.watchText) { S.loading = true; try { await load(S.url); } finally { S.loading = false; } }
      } catch (e) { /* the engine is mid-write; try again next tick */ }
    }, ms);
    return !!on;
  },
  parts: () => S.parts.map((p, i) => ({
    index: i, name: p.name, pull: round(p.pull, 6), current: i === S.cur, caughtVolume: +p.caughtVolume.toFixed(2), seconds: p.seconds,
    pieces: p.pieces.map((q) => ({ name: q.name, role: q.role, color: css(q.color), moves: q.moves.map((m) => ({ dir: round(m.dir, 6), mm: m.mm })) })),
    caught: p.caught.map((c) => ({ name: c.name, note: c.note, volume: +c.mesh.volume.toFixed(2) })),
  })),
  setPart, nextPart: () => setPart(S.cur + 1), prevPart: () => setPart(S.cur - 1),
  /* the opening: 0 closed, 1 open */
  opening: () => S.t,
  setOpening(t, opts = {}) { S.tGlide = null; pause(); if (opts.glide) runTo(t, 420, () => say(describeStop())); else { setOpening(t, 'api'); say(describeStop()); } return S.t; },
  steps: () => stops().map((s, i) => ({ index: i, opening: s.at, label: s.label, piece: s.piece })),
  goToStep(x, opts = {}) {
    const st = stops(); const s = typeof x === 'number' ? st[x] : st.find((k) => k.piece === x || k.label === x);
    if (!s) return null; runTo(s.at, opts.instant ? 0 : 420, () => say(describeStop())); return s.at;
  },
  play, pause, playing: () => S.playing,
  /* setView(direction you look along | 'home' | 'pull' | 'side' | 'top' | 'front' | ..., up?, {instant, fit}) */
  setView, home,
  view: () => ({ direction: round(mul(eyeDir(view), -1), 5), up: round(view.up, 5), target: round(view.target, 3), distance: +view.dist.toFixed(2) }),
  /* highlight('slider-1') outlines a piece or caught lump of the current part; highlight(null) clears it */
  highlight(name) {
    const p = part(); if (!p) return null;
    if (name == null) { S.selected = null; }
    else {
      let i = p.pieces.findIndex((q) => q.name === name);
      if (i >= 0) S.selected = { kind: 'piece', index: i };
      else { i = p.caught.findIndex((q) => q.name === name); if (i < 0) return null; S.selected = { kind: 'caught', index: i }; }
    }
    syncKey(); redraw(); return name;
  },
  /* section(true | false | {normal, offset, point}); section() reads it */
  section,
  /* the last thing the person clicked: {kind, part, partIndex, piece, point, normal, face, mark, angleToPull, ...} */
  lastClick: () => (S.lastClick ? JSON.parse(JSON.stringify(S.lastClick)) : null),
  marks: () => S.marks.map((m) => ({ label: m.label, part: m.partName, face: m.face, point: round(m.point), normal: round(m.normal, 5), area: +m.buf.area.toFixed(2) })),
  clearMarks() { S.marks.forEach((m) => freeBuffer(m.buf)); S.marks = []; redraw(); },
  /* the agent's own pointer: point([x,y,z], 'here', normal?) drops a labelled pin; point(null) removes them */
  point(at, label = '', normal = null) {
    if (at == null) { S.points = []; redraw(); return 0; }
    S.points.push({ point: at.slice(0, 3), normal: normal ? unit(normal) : null, label: String(label) }); redraw(); return S.points.length;
  },
  say(text) { say(String(text)); return text; },
  glass(mode) { if (['auto', 'all', 'none'].includes(mode)) { S.glass = mode; redraw(); } return S.glass; },
  state: () => ({
    url: S.url, engine: S.engine, part: part() ? part().name : null, partIndex: S.cur, parts: S.parts.map((p) => p.name),
    opening: S.t, playing: S.playing, section: section(), view: api.view(), line: S.line || '',
    selected: S.selected ? (S.selected.kind === 'piece' ? part().pieces : part().caught)[S.selected.index].name : null,
    lastClick: api.lastClick(), marks: api.marks(),
  }),
  on(name, fn) { (listeners[name] = listeners[name] || []).push(fn); return () => api.off(name, fn); },
  off(name, fn) { listeners[name] = (listeners[name] || []).filter((f) => f !== fn); },
  /* for tests: what is under a pixel, and a click there */
  pickAt(x, y) { computeCamera(); const h = pick(x, y); return h ? { kind: h.kind, index: h.index, point: round(h.point), normal: round(h.normal, 5), face: h.face, onCut: !!h.cap } : null; },
  clickAt(x, y) { computeCamera(); click(pick(x, y)); return api.lastClick(); },
  /* draws now. A hidden or background tab gets no animation frames, so call this before a screenshot. */
  refresh() { if (hoverWant && !gesture) { computeCamera(); setHover(pick(hoverWant[0], hoverWant[1])); } S.dirty = false; draw(); if (part()) { syncAxes(); syncArrows(); } return true; },
  whereIs(point) { computeCamera(); return project(point).slice(0, 2).map((v) => +v.toFixed(1)); },
};
window.prometheus = api;
/* The same calls for a bridge in another frame: postMessage({prometheus:'setOpening', args:[0.5], id:1}) */
window.addEventListener('message', (e) => {
  const m = e.data;
  if (!m || typeof m.prometheus !== 'string' || typeof api[m.prometheus] !== 'function') return;
  Promise.resolve().then(() => api[m.prometheus](...(m.args || []))).then(
    (result) => e.source && e.source.postMessage({ prometheusReply: m.id, result }, '*'),
    (err) => e.source && e.source.postMessage({ prometheusReply: m.id, error: String(err && err.message || err) }, '*'));
});

/* start */
const q = new URLSearchParams(location.search);
if (q.has('open')) S.t = clamp(parseFloat(q.get('open')) || 0, 0, 1);
if (q.has('result')) {
  say('Reading the result…');
  load(q.get('result'), { part: q.has('part') ? (isNaN(+q.get('part')) ? q.get('part') : +q.get('part')) : null })
    .then(() => { if (q.has('cut')) section(true); if (q.get('watch') === '1') api.watch(true); })
    .catch((e) => console.error(e));
} else {
  say('Nothing to show yet. Add ?result=<folder with mold.json> to the address.');
  buildTimeline();
}
raf(frame);
})();
