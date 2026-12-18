/* Prometheus window: state, camera, the opening timeline, the parts bar, clicking, the section cut, the bridge to
   the app, and window.prometheus, the one object the app drives.
   Drawing never waits for animation frames: every change draws through a timer as well, and anything the app
   asks for is drawn before the answer goes back. */
(function () {
  'use strict';
  var PM = window.PM;
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function icon(id) { var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS('http://www.w3.org/2000/svg', 'use'); u.setAttribute('href', '#' + id); s.appendChild(u); return s; }
  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  function smooth(a, b, x) { x = clamp((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }
  function ease(x) { return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function add(a, b, s) { s = s == null ? 1 : s; return [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s]; }
  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function neg(a) { return [-a[0], -a[1], -a[2]]; }
  function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function unit(a) { var l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
  function hex(h) { return [parseInt(h.substr(1, 2), 16) / 255, parseInt(h.substr(3, 2), 16) / 255, parseInt(h.substr(5, 2), 16) / 255]; }
  function css(c) { return 'rgb(' + Math.round(c[0] * 255) + ',' + Math.round(c[1] * 255) + ',' + Math.round(c[2] * 255) + ')'; }
  function mixc(a, b, k) { return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function center(m) { return [(m.lo[0] + m.hi[0]) / 2, (m.lo[1] + m.hi[1]) / 2, (m.lo[2] + m.hi[2]) / 2]; }

  // ---------------------------------------------------------------- the look
  /* One colour per role, used everywhere it appears: model, timeline markers, tags, parts bar. */
  var ROLE_HEX = { part: '#e2d9c8', caught: '#e5483f', cavity: '#3d7be0', core: '#119aa6', slider: '#f2961b', lifter: '#8a5cf0', ejector: '#5f7489' };
  /* The look the owner chose (the middle of the three he was shown): a handful of numbers, nothing else. */
  var LOOKS = {
    2: { bgTop: '#f7f9fb', bgBot: '#dfe4e9', grid: '#475769', gridA: 1.0, edge: [0.08, 0.11, 0.16, 0.85], edgePart: [0.14, 0.15, 0.18, 0.85],
         edgeGhost: [0.30, 0.35, 0.42, 0.38], edgeW: 1.25, light: [0.50, 0.08, 0.42, 0.12], spec: [0.08, 40], shadow: 0.20, blur: 0.38,
         glass: 1.12, fresnel: 0.28, glassEdge: 0.55, sat: 1.0, lift: 0.0, ghost: 0.5 }
  };
  var THEME, THUMB_THEME, COLORS = {}, LOOK = 2;
  function tone(c, sat, lift) {
    var g = (c[0] + c[1] + c[2]) / 3, o = [g + (c[0] - g) * sat, g + (c[1] - g) * sat, g + (c[2] - g) * sat];
    return lift >= 0 ? mixc(o, [1, 1, 1], lift) : mixc(o, [0, 0, 0], -lift);
  }
  function makeTheme(k) {
    var L = LOOKS[k];
    Object.keys(ROLE_HEX).forEach(function (r) { COLORS[r] = r === 'part' ? hex(ROLE_HEX[r]) : tone(hex(ROLE_HEX[r]), L.sat, L.lift); });
    THEME = { bgTop: hex(L.bgTop), bgBot: hex(L.bgBot), grid: hex(L.grid), gridA: L.gridA, edge: L.edge, edgePart: L.edgePart, edgeGhost: L.edgeGhost,
      edgeW: L.edgeW, light: L.light, spec: L.spec, shadow: L.shadow, shadowColor: [0.10, 0.13, 0.18], glass: L.glass, fresnel: L.fresnel,
      glassEdge: L.glassEdge, accent: hex('#2f6bff'), mark: hex('#2f6bff'), blur: L.blur, ghost: L.ghost };
    THUMB_THEME = THEME;
  }
  makeTheme(LOOK);
  /* The window's own words for the engine's score bands. The engine's codes stay as they are; change the words and
     their meanings here. Shown on the row; the meaning on hover and at the top of an opened row. */
  var BAND_TEXT = {
    plain: { word: 'Plain', means: 'One ordinary slider or lifter frees all of it.' },
    moderate: { word: 'Moderate', means: 'There is a way, with a catch: it frees only part, or the steel is thin, or the travel is long.' },
    hard: { word: 'Hard', means: 'No single piece frees it. It would take several pieces working together.' },
    revise: { word: 'Revise', means: 'Nothing gets it out. Revise the part: split it or change the feature.' }
  };
  var BAND_ALIAS = { clever: 'moderate', 'break': 'revise' };        // the engine's older codes
  function bandKey(b) { return BAND_ALIAS[b] || b; }
  function bandWord(b) { return (BAND_TEXT[bandKey(b)] || {}).word || b || ''; }
  function bandMeans(b) { return (BAND_TEXT[bandKey(b)] || {}).means || ''; }
  var VERB = { cavity: 'opens', core: 'opens', slider: 'out', lifter: 'out', ejector: 'out' };
  var MOVING = { cavity: 'opening', core: 'opening', slider: 'moving out', lifter: 'moving out', ejector: 'moving out' };
  var DONE = { cavity: 'open', core: 'open', slider: 'out', lifter: 'out', ejector: 'out' };
  var PROPOSED = 0.45;          // guessed pieces never go more solid than this: they are proposals, not decisions

  // ---------------------------------------------------------------- piece colours that never clash
  /* Rules: red is caught steel only, and the green of the way-out lines is theirs only, so no piece is red, pink,
     red-orange or green in any palette. Cavity and core are the same on every part. Side pieces whose steel touches
     never share a colour, the way a map is coloured. A piece keeps its colour from one build to the next unless a
     touching neighbour forces a change. The owner chose colours by kind (17 Dec): each kind has its own family of
     clearly different shades. The two other sets he was shown (a map set and a quiet set) are gone. */
  var WAY_HEX = '#1a9e4b', NONE_HEX = '#7c1d18';
  var PALETTES = {
    1: { name: 'By kind', fam: function (r) { return r; }, sets: {
      /* The owner asked for the sliders on a purple-to-pink gradient instead of amber and brown. The pink end stops
         at hue 306, well short of caught red. Neighbouring slots are far apart on the gradient, so touching sliders
         read as different. Lifters moved to the indigo side so the two kinds still tell apart. */
      slider: ['#8b46e6', '#e07ad6', '#5b2fb8', '#efb0ea', '#b45ae0'],
      lifter: ['#4f5bd5', '#aab4f5', '#2f3a9e', '#6c7cf0', '#7f86c9'],
      ejector: ['#5f7489', '#a9b8c8', '#33404f', '#8496ad', '#6d6a8f'] } }
  };
  var PALETTE = 1;
  function hsl(c) {
    var mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]), l = (mx + mn) / 2, d = mx - mn, h = 0, s = 0;
    if (d > 1e-6) { s = d / (1 - Math.abs(2 * l - 1)); h = mx === c[0] ? ((c[1] - c[2]) / d + 6) % 6 : mx === c[1] ? (c[2] - c[0]) / d + 2 : (c[0] - c[1]) / d + 4; }
    return [h * 60, s, l];
  }
  /* Rule 1, checked on every colour a piece can take: not red, pink or red-orange, and not the way-out green. */
  function forbidden(c) {
    var x = hsl(c), h = x[0], s = x[1];
    if (s < 0.18) return null;
    if (h >= 318 || h <= 24) return 'red or pink';
    if (h >= 90 && h <= 165) return 'green, the way-out colour';
    return null;
  }
  function sideColor(role, slot) {
    var P = PALETTES[PALETTE], set = P.sets[P.fam(role)] || P.sets.side || P.sets.slider;
    return hex(set[slot % set.length]);
  }
  function setSize(role) { var P = PALETTES[PALETTE]; return (P.sets[P.fam(role)] || P.sets.side || P.sets.slider).length; }
  function half(q) { return q.role === 'cavity' || q.role === 'core'; }

  /* Which side pieces touch: steel faces of two pieces lying on each other, facing each other. Every side-piece
     triangle is put in a grid once; four points on each triangle look for a facing triangle of another piece in their
     cell. Kept by the meshes' content, so a rebuild that leaves the pieces alone costs nothing. */
  var touchCache = new Map(), pairCache = new Map();
  function touching(p) {
    var side = [], idx = [];
    p.pieces.forEach(function (q, i) { if (!half(q) && q.mesh) { side.push(q); idx.push(i); } });
    var key = side.map(function (q) { return q.mesh.key; }).join(','), t0 = performance.now();
    var known = touchCache.get(key);
    if (known) { p.touchMs = 0; return known.map(function (e) { return { a: idx[e.a], b: idx[e.b], mm2: e.mm2, edge: e.edge }; }); }
    var pairs = [];
    if (side.length > 1) {
      var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity], total = 0, diag = 0;
      side.forEach(function (q) { total += q.mesh.nT; diag = Math.max(diag, q.mesh.diag); for (var k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], q.mesh.lo[k]); hi[k] = Math.max(hi[k], q.mesh.hi[k]); } });
      var tol = 0.02 + diag * 2e-5, pad = tol * 4, N = clamp(Math.round(Math.cbrt(total) * 1.2), 4, 40);
      var o = [lo[0] - pad, lo[1] - pad, lo[2] - pad], cs = [(hi[0] - lo[0] + 2 * pad) / N || 1, (hi[1] - lo[1] + 2 * pad) / N || 1, (hi[2] - lo[2] + 2 * pad) / N || 1];
      var NN = N * N * N, count = new Int32Array(NN + 1), fill, eb, et, pass, b, t;
      function cellOf(v, k) { return clamp(Math.floor((v - o[k]) / cs[k]), 0, N - 1); }
      // overlap of bounding boxes first: pieces far apart are never tested
      // and a pair worked out before (same two meshes) is not worked out again
      var near = side.map(function () { return []; }), fromCache = [];
      for (var a = 0; a < side.length; a++) for (b = a + 1; b < side.length; b++) {
        var A = side[a].mesh, B = side[b].mesh, ok = true;
        for (var k = 0; k < 3; k++) if (A.lo[k] > B.hi[k] + tol || B.lo[k] > A.hi[k] + tol) ok = false;
        if (!ok) continue;
        var pc = pairCache.get(A.key < B.key ? A.key + '|' + B.key : B.key + '|' + A.key);
        if (pc !== undefined) { if (pc) fromCache.push({ a: a, b: b, mm2: pc.mm2, edge: pc.edge }); continue; }
        near[a].push(b); near[b].push(a);
      }
      for (pass = 0; pass < 2; pass++) {
        if (pass) { for (var c = 0; c < NN; c++) count[c + 1] += count[c]; fill = count.slice(0, NN); eb = new Int32Array(count[NN]); et = new Int32Array(count[NN]); }
        for (b = 0; b < side.length; b++) {
          if (!near[b].length) continue;
          var T = side[b].mesh.tri;
          for (t = 0; t < side[b].mesh.nT; t++) {
            var q9 = t * 9, r = [];
            for (k = 0; k < 3; k++) { var mn = Math.min(T[q9 + k], T[q9 + 3 + k], T[q9 + 6 + k]) - pad, mx = Math.max(T[q9 + k], T[q9 + 3 + k], T[q9 + 6 + k]) + pad; r.push(cellOf(mn, k), cellOf(mx, k)); }
            for (var x = r[0]; x <= r[1]; x++) for (var y = r[2]; y <= r[3]; y++) for (var z = r[4]; z <= r[5]; z++) {
              var cell = (x * N + y) * N + z;
              if (!pass) count[cell + 1]++; else { var f = fill[cell]++; eb[f] = b; et[f] = t; }
            }
          }
        }
      }
      /* points on a triangle: the middles of a k-by-k split, k from the triangle's size, so a narrow contact strip on a
         big face is still found */
      var area = {}, line = {}, h = Math.max(diag / 160, 0.2), lattice = [];
      for (var kk = 1; kk <= 8; kk++) {
        var L = [];
        for (var ii = 0; ii < kk; ii++) for (var jj = 0; jj < kk - ii; jj++) {
          L.push([(ii + 1 / 3) / kk, (jj + 1 / 3) / kk]);
          if (ii + jj < kk - 1) L.push([(ii + 2 / 3) / kk, (jj + 2 / 3) / kk]);
        }
        lattice[kk] = L;
      }
      for (a = 0; a < side.length; a++) {
        if (!near[a].length) continue;
        var M = side[a].mesh, TA = M.tri, NA = rawNormals(M), AA = M.triArea, nearSet = {};
        near[a].forEach(function (j) { nearSet[j] = 1; });
        for (t = 0; t < M.nT; t++) {
          var nx = NA[t * 3], ny = NA[t * 3 + 1], nz = NA[t * 3 + 2], o9 = t * 9;
          var W = lattice[clamp(Math.ceil(Math.sqrt(AA[t]) / h), 1, 8)], share = AA[t] / W.length;
          for (var s = 0; s < W.length; s++) {
            var w1 = W[s][0], w2 = W[s][1], w0 = 1 - w1 - w2;
            var px = TA[o9] * w0 + TA[o9 + 3] * w1 + TA[o9 + 6] * w2, py = TA[o9 + 1] * w0 + TA[o9 + 4] * w1 + TA[o9 + 7] * w2, pz = TA[o9 + 2] * w0 + TA[o9 + 5] * w1 + TA[o9 + 8] * w2;
            var cl = (cellOf(px, 0) * N + cellOf(py, 1)) * N + cellOf(pz, 2), hit = -1;
            for (var e = count[cl]; e < count[cl + 1] && hit < 0; e++) {
              var bb = eb[e]; if (bb === a || !nearSet[bb]) continue;
              var MB = side[bb].mesh, TB = MB.tri, NB = rawNormals(MB), kk = et[e], p9 = kk * 9;
              var mx2 = NB[kk * 3], my2 = NB[kk * 3 + 1], mz2 = NB[kk * 3 + 2];
              if (mx2 * nx + my2 * ny + mz2 * nz > -0.95) continue;               // facing each other
              if (Math.abs((px - TB[p9]) * mx2 + (py - TB[p9 + 1]) * my2 + (pz - TB[p9 + 2]) * mz2) > tol) continue;
              var inside = true;
              for (var sd = 0; sd < 3 && inside; sd++) {
                var a0 = p9 + sd * 3, a1 = p9 + ((sd + 1) % 3) * 3, ex = TB[a1] - TB[a0], ey = TB[a1 + 1] - TB[a0 + 1], ez = TB[a1 + 2] - TB[a0 + 2];
                var wx = px - TB[a0], wy = py - TB[a0 + 1], wz = pz - TB[a0 + 2], el2 = Math.hypot(ex, ey, ez) || 1;
                if (((ey * wz - ez * wy) * mx2 + (ez * wx - ex * wz) * my2 + (ex * wy - ey * wx) * mz2) / el2 < -tol) inside = false;
              }
              if (inside) hit = bb;
            }
            if (hit >= 0) { var pk = a < hit ? a + ':' + hit : hit + ':' + a; area[pk] = (area[pk] || 0) + share; }
          }
          /* steel that meets along an edge only (no face on a face) still looks like neighbours: corners that lie on
             another piece's surface, spread along more than a speck */
          for (var vc = 0; vc < 3; vc++) {
            var vx = TA[o9 + vc * 3], vy = TA[o9 + vc * 3 + 1], vz = TA[o9 + vc * 3 + 2], cv = (cellOf(vx, 0) * N + cellOf(vy, 1)) * N + cellOf(vz, 2);
            for (var e2 = count[cv]; e2 < count[cv + 1]; e2++) {
              var b2 = eb[e2]; if (b2 === a || !nearSet[b2]) continue;
              var pk2 = a < b2 ? a + ':' + b2 : b2 + ':' + a, ln = line[pk2];
              if (ln && ln.d > h) continue;
              var M2 = side[b2].mesh, T2 = M2.tri, N2 = rawNormals(M2), k2 = et[e2], q2 = k2 * 9, gx = N2[k2 * 3], gy = N2[k2 * 3 + 1], gz = N2[k2 * 3 + 2];
              if (Math.abs((vx - T2[q2]) * gx + (vy - T2[q2 + 1]) * gy + (vz - T2[q2 + 2]) * gz) > tol) continue;
              var in2 = true;
              for (var s2 = 0; s2 < 3 && in2; s2++) {
                var c0 = q2 + s2 * 3, c1 = q2 + ((s2 + 1) % 3) * 3, fx = T2[c1] - T2[c0], fy = T2[c1 + 1] - T2[c0 + 1], fz = T2[c1 + 2] - T2[c0 + 2];
                var hx = vx - T2[c0], hy = vy - T2[c0 + 1], hz = vz - T2[c0 + 2], fl = Math.hypot(fx, fy, fz) || 1;
                if (((fy * hz - fz * hy) * gx + (fz * hx - fx * hz) * gy + (fx * hy - fy * hx) * gz) / fl < -tol) in2 = false;
              }
              if (!in2) continue;
              if (!ln) line[pk2] = { p: [vx, vy, vz], d: 0 };
              else ln.d = Math.max(ln.d, Math.hypot(vx - ln.p[0], vy - ln.p[1], vz - ln.p[2]));
            }
          }
        }
      }
      Object.keys(area).forEach(function (pk) {
        var ab = pk.split(':'), mm2 = area[pk] / 2;           // both sides counted it
        if (mm2 > 0.05) pairs.push({ a: +ab[0], b: +ab[1], mm2: Math.round(mm2 * 10) / 10 });
      });
      Object.keys(line).forEach(function (pk) {
        if (area[pk] / 2 > 0.05 || line[pk].d <= h) return;
        var ab = pk.split(':'); pairs.push({ a: +ab[0], b: +ab[1], mm2: 0, edge: Math.round(line[pk].d * 10) / 10 });
      });
      // remember every pair just worked out, touching or not
      var found = {}; pairs.forEach(function (e) { found[e.a + ':' + e.b] = e; });
      for (a = 0; a < side.length; a++) near[a].forEach(function (b2) {
        if (b2 < a) return;
        var A2 = side[a].mesh.key, B2 = side[b2].mesh.key, e = found[a + ':' + b2];
        pairCache.set(A2 < B2 ? A2 + '|' + B2 : B2 + '|' + A2, e ? { mm2: e.mm2, edge: e.edge } : null);
      });
      if (pairCache.size > 4000) pairCache.clear();
      pairs = pairs.concat(fromCache);
    }
    touchCache.set(key, pairs); if (touchCache.size > 40) touchCache.delete(touchCache.keys().next().value);
    p.touchMs = Math.round((performance.now() - t0) * 10) / 10;
    return pairs.map(function (e) { return { a: idx[e.a], b: idx[e.b], mm2: e.mm2, edge: e.edge }; });
  }
  /* Slots remembered per palette, per part, per piece (by its decision, or its name for the halves and guesses). */
  var colorMem = {};
  try { colorMem = JSON.parse(localStorage.getItem('pm-colours') || '{}') || {}; } catch (e) { colorMem = {}; }
  var saveTimer = 0;
  function saveColours() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () { try { localStorage.setItem('pm-colours', JSON.stringify(colorMem)); } catch (e) { /* full or private */ } }, 300);
  }
  function assignColors(p) {
    var mem = (colorMem[PALETTE] = colorMem[PALETTE] || {}), mk = (S.session || '') + '/' + p.name, P = PALETTES[PALETTE];
    if (!mem[mk]) { var ks = Object.keys(mem); if (ks.length > 60) delete mem[ks[0]]; mem[mk] = {}; }
    var pm = mem[mk];
    var pairs = p.touch || [], adj = p.pieces.map(function () { return []; });
    pairs.forEach(function (e) { adj[e.a].push(e.b); adj[e.b].push(e.a); });
    var order = p.pieces.map(function (q, i) { return i; }).filter(function (i) { return !half(p.pieces[i]); });
    order.sort(function (i, j) { return (pm[pieceKey(p.pieces[i])] == null) - (pm[pieceKey(p.pieces[j])] == null) || i - j; });
    var slot = {}, uses = {}, kept = 0, moved = [], clash = [];
    order.forEach(function (i) {
      var q = p.pieces[i], fam = P.fam(q.role), n = setSize(q.role), taken = {};
      adj[i].forEach(function (j) { if (slot[j] != null && P.fam(p.pieces[j].role) === fam) taken[slot[j]] = 1; });
      var prev = pm[pieceKey(q)], s = -1;
      if (prev != null && prev < n && !taken[prev]) { s = prev; kept++; }
      else {
        var best = Infinity;
        for (var k = 0; k < n; k++) { if (taken[k]) continue; var u = uses[fam + k] || 0; if (u < best) { best = u; s = k; } }
        if (s < 0) { s = 0; clash.push(q.name); }               // more touching neighbours than colours: said in state
        if (prev != null) moved.push(q.name);
      }
      slot[i] = s; uses[fam + s] = (uses[fam + s] || 0) + 1; pm[pieceKey(q)] = s;
    });
    p.pieces.forEach(function (q, i) {
      q.slot = half(q) ? null : slot[i];
      q.color = half(q) ? COLORS[q.role] : sideColor(q.role, slot[i]);
    });
    p.colorNote = { kept: kept, moved: moved, clash: clash };
    saveColours();
  }
  function colorParts(parts) {
    parts.forEach(function (p) {
      p.color = COLORS.part; p.ghostColor = mixc(COLORS.part, THEME.bgTop, THEME.ghost);
      if (p.touch == null || p.touchFor !== p.pieces.map(function (q) { return q.mesh && q.mesh.key; }).join(',')) {
        p.touch = touching(p); p.touchFor = p.pieces.map(function (q) { return q.mesh && q.mesh.key; }).join(',');
      }
      assignColors(p);
      p.caught.forEach(function (c) { c.color = c.ways.length ? COLORS.caught : hex(NONE_HEX); });
    });
  }
  /* Each triangle's own plane (the mesh's smoothed normals tilt long thin triangles). Kept on the mesh. */
  function rawNormals(M) {
    if (M.rawN) return M.rawN;
    var T = M.tri, n = new Float32Array(M.nT * 3);
    for (var t = 0, o = 0; t < M.nT; t++, o += 9) {
      var ux = T[o + 3] - T[o], uy = T[o + 4] - T[o + 1], uz = T[o + 5] - T[o + 2], vx = T[o + 6] - T[o], vy = T[o + 7] - T[o + 1], vz = T[o + 8] - T[o + 2];
      var x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.hypot(x, y, z);
      if (l > 1e-12) { n[t * 3] = x / l; n[t * 3 + 1] = y / l; n[t * 3 + 2] = z / l; }
      else { n[t * 3] = M.triNormal[t * 3]; n[t * 3 + 1] = M.triNormal[t * 3 + 1]; n[t * 3 + 2] = M.triNormal[t * 3 + 2]; }
    }
    return (M.rawN = n);
  }

  // ---------------------------------------------------------------- state
  var canvas = $('view'), overlay = $('overlay'), tag = $('tag');
  var R = new PM.Renderer(canvas);
  var S = {
    url: null, parts: [], cur: 0, version: null, loads: 0,
    opening: 0,               // the timeline. Only the engineer's drag, the keys and buttons, play and a view call change it.
    playing: false, glide: null, playT: 0,
    cut: { on: false, axis: null, n: [1, 0, 0], offset: 0, picked: false, picking: false, at: null, face: null, basePt: null, baseN: null },
    selected: null, hover: null, mouse: null,
    lastClick: null, clickSeq: 0, said: '', stepText: '', sceneC: [0, 0, 0], sceneR: 1, timing: [],
    hidden: new Set(),        // 'p:<part>' hides a part and its tooling; 'b:<part>/<body>' one piece or lump
    nav: 'orbit', labels: true, barOpen: (window.innerWidth || 800) >= 640, fromApp: false,
    prev: null,               // the ghost of a lump going out one proved way, while the cursor rests on a chip
    turnedAt: 0,              // when the view last turned: the globe shows a little more for a moment
    issues: true,             // the Issues switch: caught steel on the model and the issue list
    ways: false,              // the Ways switch: the engine's proved ways out. Off, the way out is a conversation
    allParts: false           // the All parts switch: every part of the file together, each with its tooling
  };
  var HOME = { yaw: -0.82, pitch: 0.52 };
  var cam = { target: [0, 0, 0], yaw: HOME.yaw, pitch: HOME.pitch, halfH: 100, tween: null };
  var listeners = {};
  function emit(name, detail) { (listeners[name] || []).forEach(function (f) { try { f(detail); } catch (e) { console.error(e); } }); }
  function part() { return S.parts[S.cur]; }
  function partHidden() { return false; }      // one component at a time: other parts are never drawn, so a part is never hidden
  function bodyHidden(p, b) { return S.hidden.has('b:' + p.name + '/' + b.name); }

  // ---------------------------------------------------------------- words
  function fmt2(x) { return x >= 10 ? x.toFixed(1) : x.toFixed(2); }
  function fmt(x) { var s = (Math.abs(x) < 0.005 ? 0 : x).toFixed(1).replace(/\.0$/, ''); return s === '-0' ? '0' : s; }
  /* A direction as the nearest axis and the angle off it: +Z, +Y 15°. */
  function dirText(d) {
    var k = 0; for (var i = 1; i < 3; i++) if (Math.abs(d[i]) > Math.abs(d[k])) k = i;
    var name = (d[k] > 0 ? '+' : '−') + 'XYZ'[k], off = Math.acos(Math.min(1, Math.abs(d[k]))) * 180 / Math.PI;
    return off < 0.5 ? name : name + ' ' + Math.round(off) + '°';
  }
  /* Text that names an axis ("+X", "−Y 20°") or a way out in axis words: with Ways off it is not shown. */
  function axisy(t) { return /(^|[^\w])[+\-\u2212]\s?[XYZ](\b|\s|$)/.test(String(t || '')); }
  function movesText(q, sep) { return q.moves.map(function (m) { return dirText(m.dir); }).join(sep || ' then '); }
  function mm3(v) { if (v < 1) return (v >= 0.1 ? v.toFixed(2) : v.toPrecision(2)) + ' mm³'; return (v >= 100 ? Math.round(v).toLocaleString('en-US') : v.toFixed(1)) + ' mm³'; }
  function cap1(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function lumps(n) { return n + (n === 1 ? ' lump' : ' lumps'); }

  // ---------------------------------------------------------------- caught steel: numbered issues (option C)
  /* A lump is issue N (its name caught-N). The engine's note in a few words, a way out as a chip's words, and the
     path a ghost of the lump takes when the cursor rests on a chip. Nothing here decides anything. */
  function issueNo(c) { var m = /(\d+)\s*$/.exec(c.name); return m ? +m[1] : (part() ? part().caught.indexOf(c) + 1 : 0); }
  function shortReason(c) {
    var n = c.note || '';
    if (!S.ways && axisy(n)) return 'held by the part';
    if (/closed in/i.test(n)) return 'closed in on every side';
    if (/above and below/i.test(n)) return 'held above and below along the pull';
    n = n.split(/[.:]/)[0].replace(/^(part|the part)\s+/i, '').trim();
    return n ? n.charAt(0).toLowerCase() + n.slice(1, 44) : 'held by the part';
  }
  function outDir(p, w) { return w.leaves_with === 'core' ? neg(p.pull) : p.pull; }
  function wayText(p, w) {
    var t = w.kind + ' ' + (w.goes || dirText(unit(w.dir)));
    if (w.kind === 'lifter') t += ', then ' + dirText(outDir(p, w));
    return t;
  }
  function tiny(p, c) { var tot = 0; p.caught.forEach(function (x) { tot += x.mm3; }); return c.mm3 < 1 || c.mm3 < tot * 0.0005; }
  function extentAlong(m, d) {
    var lo = Infinity, hi = -Infinity;
    for (var i = 0; i < 8; i++) { var v = dot([i & 1 ? m.hi[0] : m.lo[0], i & 2 ? m.hi[1] : m.lo[1], i & 4 ? m.hi[2] : m.lo[2]], d); lo = Math.min(lo, v); hi = Math.max(hi, v); }
    return hi - lo;
  }
  /* The ghost's offset at phase k (0..1 of one trip out): sliders go straight; a lifter first leans out along its own
     direction, then rides out with the half it belongs to. */
  var PREV_CYCLE = 1500, PREV_CYCLES = 2;
  function previewOffset(p, c, w, k) {
    var d = unit(w.dir), ext = extentAlong(c.mesh, d), run = Math.max(ext * 1.25, p.envR * 0.22);
    if (w.kind !== 'lifter') return [d[0] * run * k, d[1] * run * k, d[2] * run * k];
    var o = outDir(p, w), run2 = Math.max(extentAlong(c.mesh, o) * 1.25, p.envR * 0.3), lean = Math.min(run * 0.6, p.envR * 0.12), a = smooth(0, 0.4, k), b = smooth(0.35, 1, k);
    return add(add([0, 0, 0], d, lean * a), o, run2 * b);
  }

  /* The stripes (option A), only where the steel is held: the part's own faces that the caught steel lies against.
     A part triangle is held by a lump when a face of the lump lies on the triangle's middle, facing it. Lump triangles
     go in a grid over the part's box once. Kept by content, so an unchanged build costs nothing. */
  var heldCache = new Map();
  function heldBy(p) {
    var pm = p.mesh, nT = pm.nT, bodies = p.caught, nB = bodies.length, t0 = performance.now();
    var key = pm.key + '|' + bodies.map(function (b) { return b.mesh.key; }).join(',');
    var hit = heldCache.get(key);
    if (hit) { p.held = hit.own; p.heldArea = hit.area; p.heldMs = 0; return; }
    var own = new Int16Array(nT).fill(-1), area = new Float64Array(nB);
    if (nB) {
      var tri = pm.tri, tn = rawNormals(pm), ta = pm.triArea, lo = pm.lo, hi = pm.hi, tol = 0.02 + pm.diag * 2e-5, pad = tol * 12;
      var N = clamp(Math.round(Math.cbrt(nT) * 1.3), 4, 48), o = [lo[0] - pad, lo[1] - pad, lo[2] - pad];
      var cs = [(hi[0] - lo[0] + 2 * pad) / N || 1, (hi[1] - lo[1] + 2 * pad) / N || 1, (hi[2] - lo[2] + 2 * pad) / N || 1];
      var surfA = bodies.map(function (b) { var a = 0, A = b.mesh.triArea; for (var k = 0; k < A.length; k++) a += A[k]; return a; });
      function rng(b, t, k) {
        var T = bodies[b].mesh.tri, q = t * 9 + k, mn = Math.min(T[q], T[q + 3], T[q + 6]) - pad, mx = Math.max(T[q], T[q + 3], T[q + 6]) + pad;
        if (mx < o[k] || mn > o[k] + cs[k] * N) return null;
        return [clamp(Math.floor((mn - o[k]) / cs[k]), 0, N - 1), clamp(Math.floor((mx - o[k]) / cs[k]), 0, N - 1)];
      }
      var count = new Int32Array(N * N * N + 1), pass, b, t, fill, eb, et;
      for (pass = 0; pass < 2; pass++) {
        if (pass) { for (var c = 0; c < N * N * N; c++) count[c + 1] += count[c]; fill = count.slice(0, N * N * N); eb = new Int32Array(count[N * N * N]); et = new Int32Array(count[N * N * N]); }
        for (b = 0; b < nB; b++) for (t = 0; t < bodies[b].mesh.nT; t++) {
          var rx = rng(b, t, 0), ry = rx && rng(b, t, 1), rz = ry && rng(b, t, 2); if (!rz) continue;
          for (var x = rx[0]; x <= rx[1]; x++) for (var y = ry[0]; y <= ry[1]; y++) for (var z = rz[0]; z <= rz[1]; z++) {
            var cell = (x * N + y) * N + z;
            if (!pass) count[cell + 1]++; else { var f = fill[cell]++; eb[f] = b; et[f] = t; }
          }
        }
      }
      function query(t, tl, cosMax) {
        var q = t * 9, cx = (tri[q] + tri[q + 3] + tri[q + 6]) / 3, cy = (tri[q + 1] + tri[q + 4] + tri[q + 7]) / 3, cz = (tri[q + 2] + tri[q + 5] + tri[q + 8]) / 3;
        var nx = tn[t * 3], ny = tn[t * 3 + 1], nz = tn[t * 3 + 2];
        var cell = (clamp(Math.floor((cx - o[0]) / cs[0]), 0, N - 1) * N + clamp(Math.floor((cy - o[1]) / cs[1]), 0, N - 1)) * N + clamp(Math.floor((cz - o[2]) / cs[2]), 0, N - 1);
        var best = -1, bd = Infinity;
        for (var e = count[cell]; e < count[cell + 1]; e++) {
          var bb = eb[e], k = et[e], M = bodies[bb].mesh, BN = rawNormals(M), T = M.tri, p9 = k * 9;
          var mx = BN[k * 3], my = BN[k * 3 + 1], mz = BN[k * 3 + 2];
          if (mx * nx + my * ny + mz * nz > cosMax) continue;
          var d = Math.abs((cx - T[p9]) * mx + (cy - T[p9 + 1]) * my + (cz - T[p9 + 2]) * mz);
          if (d > tl || d >= bd) continue;
          if (ta[t] > surfA[bb] * 1.2 + 1e-6) continue;                     // a speck cannot hold a whole big face
          var inside = true;
          for (var s = 0; s < 3 && inside; s++) {
            var a = p9 + s * 3, c2 = p9 + ((s + 1) % 3) * 3, ex = T[c2] - T[a], ey = T[c2 + 1] - T[a + 1], ez = T[c2 + 2] - T[a + 2];
            var wx = cx - T[a], wy = cy - T[a + 1], wz = cz - T[a + 2], el = Math.hypot(ex, ey, ez) || 1;
            if (((ey * wz - ez * wy) * mx + (ez * wx - ex * wz) * my + (ex * wy - ey * wx) * mz) / el < -tl) inside = false;
          }
          if (inside) { bd = d; best = bb; }
        }
        return best;
      }
      for (t = 0; t < nT; t++) { var w = query(t, tol, -0.5); own[t] = w; if (w >= 0) area[w] += ta[t]; }
    }
    p.held = own; p.heldArea = area; p.heldMs = Math.round((performance.now() - t0) * 10) / 10;
    heldCache.set(key, { own: own, area: area });
    if (heldCache.size > 24) heldCache.delete(heldCache.keys().next().value);
  }

  /* The lines (option B): from points just inside a lump, rays along +pull and -pull against the part: where the part
     is in the way, and how far. About thirty points, cached on the lump. */
  function holds(p, c) {
    if (c.hold) return c.hold;
    var m = c.mesh, tri = m.tri, nT = m.nT, N = Math.min(nT, 30), e = Math.max(m.diag * 0.004, 0.01), pts = [], k, t, o;
    for (k = 0; k < N; k++) {
      t = Math.floor(k * nT / N); o = t * 9;
      pts.push([(tri[o] + tri[o + 3] + tri[o + 6]) / 3 - m.triNormal[t * 3] * e, (tri[o + 1] + tri[o + 4] + tri[o + 7]) / 3 - m.triNormal[t * 3 + 1] * e,
        (tri[o + 2] + tri[o + 5] + tri[o + 8]) / 3 - m.triNormal[t * 3 + 2] * e]);
    }
    var lo = p.closedLo, hi = p.closedHi, h = { dirs: [], pts: pts };
    [1, -1].forEach(function (sg) {
      var d = [p.pull[0] * sg, p.pull[1] * sg, p.pull[2] * sg], rays = [], mn = Infinity, mx = 0;
      var at = c.at || center(m), rest = null;
      [at].concat(pts).forEach(function (q, j) {
        var hits = p.mesh.hits(q, d), hh = null, i;
        for (i = 0; i < hits.length; i++) if (hits[i].t > 1e-6) { hh = hits[i]; break; }
        var tb = Infinity;
        for (var a = 0; a < 3; a++) if (Math.abs(d[a]) > 1e-9) tb = Math.min(tb, ((d[a] > 0 ? hi[a] : lo[a]) - q[a]) / d[a]);
        var r = hh ? { from: q, t: hh.t, hit: true } : { from: q, t: Math.max(0, tb), hit: false };
        if (!j) { rest = r; return; }
        rays.push(r); if (hh) { mn = Math.min(mn, hh.t); mx = Math.max(mx, hh.t); }
      });
      h.dirs.push({ d: d, sg: sg, rays: rays, rest: rest, min: mn, max: mx });
    });
    c.hold = h; return h;
  }
  function holdLines(p, b) {
    if (!b.mesh || !p.pull) return '';
    var out = '';
    holds(p, b).dirs.forEach(function (x) {
      var nm = x.sg > 0 ? 'above, along the pull,' : 'below, against the pull,';
      out += '<br><span class="k">' + (x.min === Infinity ? 'nothing ' + nm + ', open to the block edge' : 'part ' + nm + ' in the way after ' + fmt(x.min) + (x.max - x.min > 0.5 ? '–' + fmt(x.max) : '') + ' mm') + '</span>';
    });
    return out;
  }
  function summary(p) {
    if (!p.built) return cap1(p.name) + (p.pull ? ', pull ' + dirText(p.pull) + '. It did not build.' : '. No pull set yet, so nothing is built.');
    var c = p.caught.length, vol = 0, g = p.pieces.filter(function (q) { return q.by === 'guess'; }).length;
    p.caught.forEach(function (x) { vol += x.mm3; });
    return cap1(p.name) + ', pull ' + dirText(p.pull) + '. ' + (c ? lumps(c) + ' caught, ' + mm3(vol) + '.' : 'Nothing caught.') +
      (g ? ' ' + g + (g === 1 ? ' piece' : ' pieces') + ' proposed.' : '');
  }
  function say(text, fresh) {
    S.said = text || '';          // kept for the app (view answers); the window shows no caption: the hover card says it
  }

  // ---------------------------------------------------------------- camera
  function basis(yaw, pitch) {
    var cp = Math.cos(pitch), sp = Math.sin(pitch), cy = Math.cos(yaw), sy = Math.sin(yaw);
    var e = [cp * cy, cp * sy, sp], r = [-sy, cy, 0];
    return { e: e, r: r, u: cross(e, r) };
  }
  var inset = { l: 0, r: 0, t: 0, b: 0 };
  function measure() {
    var H = canvas.clientHeight, b = $('bar').getBoundingClientRect(), y = $('nav').getBoundingClientRect(), br = $('browser');
    var brR = br.hidden ? 0 : br.getBoundingClientRect().right;
    $('pills').style.left = (brR + 8) + 'px'; $('shown').style.left = (brR + 8) + 'px';
    inset.l = brR ? brR + 4 : 0; inset.r = 0; inset.t = 44;
    inset.b = H - Math.min(b.top, y.height ? y.top : b.top) + 4;
    if (inset.t + inset.b > H * 0.6) { inset.t = 0; inset.b = H - b.top; }
    if (inset.l > canvas.clientWidth * 0.45) inset.l = 0;
  }
  function camera(W, H, ins, c) {
    c = c || cam; ins = ins || inset;
    var B = basis(c.yaw, c.pitch), hh = c.halfH, hw = hh * W / H;
    var sx = (ins.l - ins.r) / W, sy = (ins.b - ins.t) / H, T = c.target, r = B.r, u = B.u, e = B.e;
    var D = S.sceneR * 8 + Math.hypot(T[0] - S.sceneC[0], T[1] - S.sceneC[1], T[2] - S.sceneC[2]) + 1;
    var vp = new Float32Array([r[0] / hw, u[0] / hh, -e[0] / D, 0, r[1] / hw, u[1] / hh, -e[1] / D, 0, r[2] / hw, u[2] / hh, -e[2] / D, 0,
      -dot(r, T) / hw + sx, -dot(u, T) / hh + sy, dot(e, T) / D, 1]);
    return { vp: vp, eye: e, right: r, up: u, hw: hw, hh: hh, sx: sx, sy: sy, D: D, W: W, H: H, target: T };
  }
  function toScreen(C, p) {
    var x = dot(C.right, sub(p, C.target)) / C.hw + C.sx, y = dot(C.up, sub(p, C.target)) / C.hh + C.sy;
    return [(x * 0.5 + 0.5) * C.W, (1 - (y * 0.5 + 0.5)) * C.H];
  }
  function rayAt(C, px, py) {
    var x = ((px / C.W) * 2 - 1 - C.sx) * C.hw, y = ((1 - py / C.H) * 2 - 1 - C.sy) * C.hh;
    return { o: add(add(add(C.target, C.right, x), C.up, y), C.eye, C.D * 0.9), d: neg(C.eye) };
  }
  function fitHalfH(radius) {
    var W = canvas.clientWidth || 800, H = canvas.clientHeight || 600;
    var free = Math.min(W - inset.l - inset.r, H - inset.t - inset.b);
    return (H / 2) * radius / Math.max(40, free * 0.5 * 0.94);
  }
  function tweenTo(to, ms) {
    if (!ms || document.hidden) {             // a hidden pane gets few timers: go straight there
      cam.tween = null;
      if (to.target) cam.target = to.target.slice(); if (to.yaw != null) cam.yaw = to.yaw;
      if (to.pitch != null) cam.pitch = to.pitch; if (to.halfH) cam.halfH = to.halfH;
      redraw(); return;
    }
    var dy = to.yaw != null ? ((to.yaw - cam.yaw + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI : 0;
    cam.tween = { t0: performance.now(), ms: ms, a: { target: cam.target.slice(), yaw: cam.yaw, pitch: cam.pitch, halfH: cam.halfH },
      b: { target: (to.target || cam.target).slice(), yaw: cam.yaw + dy, pitch: to.pitch != null ? to.pitch : cam.pitch, halfH: to.halfH || cam.halfH } };
    redraw();
  }
  function stepTween(now, finish) {
    var tw = cam.tween; if (!tw) return false;
    var k = finish ? 1 : clamp((now - tw.t0) / tw.ms, 0, 1), s = ease(k);
    cam.target = add(tw.a.target, sub(tw.b.target, tw.a.target), s);
    cam.yaw = tw.a.yaw + (tw.b.yaw - tw.a.yaw) * s; cam.pitch = tw.a.pitch + (tw.b.pitch - tw.a.pitch) * s;
    cam.halfH = Math.exp(Math.log(tw.a.halfH) + (Math.log(tw.b.halfH) - Math.log(tw.a.halfH)) * s);
    if (k >= 1) cam.tween = null;
    return true;
  }
  var VIEWS = { top: [0, 0, 1], bottom: [0, 0, -1], front: [0, -1, 0], back: [0, 1, 0], right: [1, 0, 0], left: [-1, 0, 0], iso: [1, -1, 0.8] };
  function lookFrom(from, ms, extra) {
    var f = unit(from), h = Math.hypot(f[0], f[1]), to = extra || {};
    to.pitch = Math.asin(clamp(f[2], -1, 1)); to.yaw = h > 1e-4 ? Math.atan2(f[1], f[0]) : cam.yaw;
    tweenTo(to, ms);
  }
  /* Fit frames the closed mold and the two halves at full travel. Side pieces may leave the frame. */
  function fit(ms) { var p = part(); if (p) tweenTo({ target: p.envC, halfH: fitHalfH(p.envR) }, ms); }
  function goHome(ms) { var p = part(); if (p) tweenTo({ target: p.envC, yaw: HOME.yaw, pitch: HOME.pitch, halfH: fitHalfH(p.envR) }, ms); }

  // ---------------------------------------------------------------- the opening
  /* The timeline is cut into segments: one per piece, except that pieces given the same step by the engineer share
     one segment and move together. */
  function segment(p) {
    p.segs = []; p.segOf = [];
    p.pieces.forEach(function (q, i) {
      var last = p.segs[p.segs.length - 1];
      if (last && q.step != null && p.pieces[last[0]].step === q.step) last.push(i); else p.segs.push([i]);
      p.segOf[i] = p.segs.length - 1;
    });
  }
  function roleIcon(q) { return /^pin-/.test(q.name) ? 'r-pin' : 'r-' + q.role; }
  function nSeg(p) { return p ? p.segs.length : 0; }
  function pieceU(p, i, t) { return clamp(t * p.segs.length - p.segOf[i], 0, 1); }
  function segName(p, k) { var g = p.segs[k]; return g.length > 1 ? 'Step ' + p.pieces[g[0]].step + ' (' + g.length + ' pieces)' : cap1(p.pieces[g[0]].name); }
  function segVerb(p, k, words) { var g = p.segs[k]; return g.length > 1 ? (words === DONE ? 'out' : 'moving out') : words[p.pieces[g[0]].role]; }
  function offsetAt(piece, u) {
    var walked = u * piece.total, off = [0, 0, 0];
    for (var i = 0; i < piece.moves.length && walked > 0; i++) {
      var m = piece.moves[i], s = Math.min(walked, m.mm);
      off = add(off, m.dir, s); walked -= s;
    }
    return off;
  }
  /* See-through while closed so the part shows; solid once a piece is on its way. Proposals stay see-through. */
  function solidness(q, u) {
    var s = S.cut.on ? 1 : smooth(0.10, 0.45, u);
    return q.by === 'guess' ? Math.min(s, PROPOSED) : s;
  }
  function describeOpening() {
    var p = part(); if (!p) return '';
    var n = nSeg(p), t = S.opening;
    if (!n) return p.built ? 'No moving pieces.' : summary(p);
    if (t <= 1e-6) return 'Mold closed.';
    if (t >= 1 - 1e-6) return 'Mold open.' + (p.caught.length ? ' ' + lumps(p.caught.length) + (p.caught.length === 1 ? ' stays caught.' : ' stay caught.') : '');
    var x = t * n, i = Math.min(n - 1, Math.floor(x + 1e-6)), u = x - i;
    if (u < 1e-4 && i > 0) return segName(p, i - 1) + ' ' + segVerb(p, i - 1, DONE) + '.';
    return segName(p, i) + ' ' + segVerb(p, i, MOVING) + '.';
  }
  /* The one place the timeline value changes. */
  function setOpening(t, quiet) {
    t = clamp(+t || 0, 0, 1);
    if (t === S.opening) return;
    S.opening = t;
    var d = describeOpening();
    if (d !== S.stepText) { S.stepText = d; if (!quiet) say(d); }
    emit('opening', t); redraw();
  }
  function boundaries() { var p = part(), n = nSeg(p), out = [0]; for (var i = 1; i <= n; i++) out.push(i / n); return out; }
  function glideTo(t, ms) {
    S.playing = false;
    if (document.hidden) { S.glide = null; setOpening(t); return; }
    S.glide = { a: S.opening, b: clamp(t, 0, 1), t0: performance.now(), ms: ms || 320 }; redraw();
  }
  function stepBy(dir) {
    var b = boundaries(), t = S.glide ? S.glide.b : S.opening, i;
    if (dir > 0) { for (i = 0; i < b.length; i++) if (b[i] > t + 1e-6) return glideTo(b[i]); }
    else { for (i = b.length - 1; i >= 0; i--) if (b[i] < t - 1e-6) return glideTo(b[i]); }
  }
  function play() { var p = part(); if (!p || !nSeg(p)) return; S.glide = null; if (S.opening >= 1 - 1e-6) setOpening(0, true); S.playing = true; S.playT = performance.now(); redraw(); }
  function pause() { S.playing = false; S.glide = null; redraw(); }

  // ---------------------------------------------------------------- loading
  /* Meshes are kept by their content, so a rebuild that leaves a body unchanged costs nothing to show. */
  var meshes = new Map();
  function contentKey(buf) {
    var w = new Uint32Array(buf, 0, buf.byteLength >> 2), h1 = 2166136261, h2 = 0x9e3779b9;
    for (var i = 0; i < w.length; i++) { h1 = Math.imul(h1 ^ w[i], 16777619); h2 = Math.imul(h2 + w[i], 2246822519) ^ (h2 >>> 13); }
    return buf.byteLength + ':' + (h1 >>> 0).toString(36) + ':' + (h2 >>> 0).toString(36);
  }
  var urlMesh = new Map();     // result files never change once written, so a url seen before needs no fetch
  function fetchMesh(url, used) {
    var known = urlMesh.get(url);
    if (known && meshes.get(known.key) === known) { used.add(known.key); return Promise.resolve(known); }
    return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ' (' + r.status + ')'); return r.arrayBuffer(); })
      .then(function (b) {
        var key = contentKey(b), m = meshes.get(key);
        if (!m) { m = PM.buildMesh(PM.parseSTL(b)); m.key = key; meshes.set(key, m); }
        urlMesh.set(url, m); used.add(key); return m;
      });
  }
  function load(url, opts) {
    opts = opts || {};
    var seq = ++S.loads, first = !S.parts.length, t0 = performance.now();
    var base = String(url || '').replace(/mold\.json$/i, '').replace(/\/*$/, '/');
    var used = new Set();
    if (first) say('Loading…');
    return fetch(base + 'mold.json', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(r.status === 404 ? 'no file is open yet' : 'mold.json (' + r.status + ')');
      return r.json();
    }).then(function (mold) {
      var built = {}, files = {};
      (mold.file_parts || []).forEach(function (fp) { files[fp.name] = fp; });
      var jobs = (mold.parts || []).map(function (mp, pi) {
        var p = { name: mp.name || 'part ' + (pi + 1), built: true, pull: unit(mp.pull || [0, 0, 1]), seconds: mp.seconds, pieces: [], caught: [], marks: new Map(), score: mp.score || null };
        built[p.name] = p;
        var fp = files[p.name], rows = {};
        if (fp) p.faceRuns = fp.faces || null;
        (mp.decisions || []).forEach(function (d) { if (d.piece) rows[d.piece] = d; });
        var jobs = [fetchMesh(base + (fp ? fp.mesh : mp.part), used).then(function (m) { p.mesh = m; })], seen = {};
        (mp.pieces || []).forEach(function (q, i) {
          var role = VERB[q.role] ? q.role : 'slider', j = seen[role] = (seen[role] || 0) + 1;
          var piece = { name: q.name || role + '-' + j, role: role, by: q.by || 'pull', as: q.as_decision || null, total: 0, j: j - 1,
            step: q.step != null ? q.step : null, forms: q.forms || null,
            moves: (q.moves || []).map(function (m) { return { dir: unit(m.dir), mm: Math.max(0, +m.mm || 0) }; }) };
          var row = rows[piece.name];
          if (row && row.formed_mm2 != null) { piece.formed = row.formed_mm2; piece.asked = row.asked_mm2; }
          piece.moves.forEach(function (m) { piece.total += m.mm; });
          p.pieces[i] = piece;
          jobs.push(fetchMesh(base + q.mesh, used).then(function (m) { piece.mesh = m; }));
        });
        (mp.caught || []).forEach(function (q, i) {
          var c = { name: q.name || 'caught-' + (i + 1), note: q.note || '', at: q.at || null, ways: q.ways || [], mm3: +q.mm3 || 0,
            score: 'score' in q ? q.score : undefined };          // undefined: an older result with no score at all
          p.caught[i] = c;
          jobs.push(fetchMesh(base + q.mesh, used).then(function (m) { c.mesh = m; if (!c.mm3) c.mm3 = m.volume; }));
        });
        return Promise.all(jobs).then(function () { return p; });
      });
      return Promise.all(jobs).then(function () {
        // every part in the file, built or not, in file order (older result folders list only the built ones)
        if (!mold.file_parts) return Object.keys(built).map(function (k) { return built[k]; });
        return Promise.all(mold.file_parts.map(function (fp) {
          if (built[fp.name]) return built[fp.name];
          var p = { name: fp.name, built: false, pull: fp.pull ? unit(fp.pull) : null, pieces: [], caught: [], marks: new Map(), faceRuns: fp.faces || null };
          return fetchMesh(base + fp.mesh, used).then(function (m) { p.mesh = m; return p; });
        }));
      }).then(function (parts) { return { mold: mold, parts: parts }; });
    }).then(function (res) {
      if (seq !== S.loads) return state();
      var t1 = performance.now();
      install(res.parts, res.mold, base, first, used);
      S.version = opts.version != null ? opts.version : S.version;
      S.timing.push({ version: S.version, ms: Math.round(performance.now() - t0), fetch: Math.round(t1 - t0), install: Math.round(performance.now() - t1), colour: S.colourMs, draw: S.drawMs });
      if (S.timing.length > 20) S.timing.shift();
      return state();
    }).catch(function (err) {
      if (seq === S.loads) say(first ? 'Nothing to show: ' + err.message + '.' : 'Could not load the new result: ' + err.message);
      throw err;
    });
  }
  function eachBody(p, f) { f(p, 'part'); p.pieces.forEach(function (x) { f(x, 'piece'); }); p.caught.forEach(function (x) { f(x, 'caught'); }); }
  /* Which piece is which from one build to the next: a decided piece by its decision, the others by name. */
  function pieceKey(q) { return q.by && q.by !== 'pull' && q.by !== 'guess' ? 'by:' + q.by : q.by + ':' + q.name; }
  /* After a rebuild every piece that was there before stays where it was, as nearly as one timeline allows:
     the piece that was moving keeps its fraction in its new place in the order; on a boundary, the last piece
     that was out stays just out. Pieces new to the order before it are then already out. */
  function anchorOpening(oldP, newP, t) {
    if (!oldP || !newP || oldP.name !== newP.name) return t;
    // worked in segments: pieces that share a step share one
    var n = nSeg(oldP), m = nSeg(newP), k, j;
    if (!n || !m || t <= 1e-9 || t >= 1 - 1e-9) return t;
    function at(g) {
      for (var a = 0; a < g.length; a++) {
        var key = pieceKey(oldP.pieces[g[a]]);
        for (var i = 0; i < newP.pieces.length; i++) if (pieceKey(newP.pieces[i]) === key) return newP.segOf[i];
      }
      return -1;
    }
    var x = t * n, i = Math.min(n - 1, Math.floor(x + 1e-9)), u = x - i;
    if (u > 1e-6) { j = at(oldP.segs[i]); if (j >= 0) return (j + u) / m; }
    for (k = i - 1; k >= 0; k--) { j = at(oldP.segs[k]); if (j >= 0) return (j + 1) / m; }
    for (k = i; k < n; k++) { j = at(oldP.segs[k]); if (j >= 0) return j / m; }
    return t;
  }
  function envelope(p) {
    var full = [], halves = [];
    function box(list, m, off) { for (var i = 0; i < 8; i++) list.push([(i & 1 ? m.hi : m.lo)[0] + off[0], (i & 2 ? m.hi : m.lo)[1] + off[1], (i & 4 ? m.hi : m.lo)[2] + off[2]]); }
    function both(m, off) { box(full, m, off); box(halves, m, off); }
    both(p.mesh, [0, 0, 0]);
    p.caught.forEach(function (c) { both(c.mesh, [0, 0, 0]); });
    p.pieces.forEach(function (q) {
      var off = [0, 0, 0], half = q.role === 'cavity' || q.role === 'core';
      both(q.mesh, off);
      q.moves.forEach(function (m) { off = add(off, m.dir, m.mm); box(full, q.mesh, off); if (half) box(halves, q.mesh, off); });
    });
    function sphere(pts) {
      var a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
      pts.forEach(function (q) { for (var k = 0; k < 3; k++) { a[k] = Math.min(a[k], q[k]); b[k] = Math.max(b[k], q[k]); } });
      var c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2], r = 1e-3;
      pts.forEach(function (q) { r = Math.max(r, Math.hypot(q[0] - c[0], q[1] - c[1], q[2] - c[2])); });
      return { c: c, r: r, lo: a, hi: b };
    }
    var F = sphere(full), Hv = sphere(halves);
    p.envC = Hv.c; p.envR = Hv.r; p.fullC = F.c; p.fullR = F.r; p.floor = F.lo[2]; p.fullLo = F.lo; p.fullHi = F.hi;
    p.center = center(p.mesh);
    var ca = p.mesh.lo.slice(), cb = p.mesh.hi.slice();
    p.pieces.concat(p.caught).forEach(function (q) { for (var k = 0; k < 3; k++) { ca[k] = Math.min(ca[k], q.mesh.lo[k]); cb[k] = Math.max(cb[k], q.mesh.hi[k]); } });
    p.closedLo = ca; p.closedHi = cb;
    p.floor = ca[2];              // the floor and its shadow sit under the closed mold, not under the lowest point of travel
  }
  function install(parts, mold, base, first, used) {
    var selName = S.selected ? S.selected.name : null, oldPart = part(), oldName = oldPart ? oldPart.name : null;
    meshes.forEach(function (m, k) { if (!used.has(k)) { R.free(m); meshes.delete(k); } });
    var sameFile = mold.session === S.session, before = {};
    if (!sameFile) { S.hidden.clear(); S.session = mold.session; }     // a new file: everything shows again
    S.parts.forEach(function (q) { before[q.name] = q; });
    S.parts = parts; S.url = base; S.prev = null;
    var tc = performance.now(); colorParts(parts); S.colourMs = Math.round((performance.now() - tc) * 10) / 10;
    var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    parts.forEach(function (p) {
      eachBody(p, function (b) { if (!b.mesh.gpu) R.upload(b.mesh); });
      envelope(p); segment(p);
      if (p.faceRuns) {                      // triangle -> the engine's face number
        p.faceTri = new Int32Array(p.mesh.nT).fill(-1);
        p.faceRuns.forEach(function (run, f) { for (var t = run[0]; t < run[0] + run[1] && t < p.mesh.nT; t++) p.faceTri[t] = f; });
      }
      var old = before[p.name];                // marked faces outlive a rebuild: the part's own mesh does not change
      if (sameFile && old && old.mesh === p.mesh && old.marks.size) p.marks = old.marks;
      p.litKey = null; refreshMarks(p);
      for (var k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p.fullLo[k]); hi[k] = Math.max(hi[k], p.fullHi[k]); }
    });
    if (parts.length) { S.sceneC = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]; S.sceneR = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 || 1; }
    S.cur = 0;
    var want = mold.current || oldName;
    parts.forEach(function (p, i) { if (p.name === want) S.cur = i; });
    S.hover = null; S.thick = null; S.selected = selName ? findBody(selName) : null;
    if (!first) S.opening = anchorOpening(oldPart, part(), S.opening);
    buildBrowser(); buildPart(); measure();
    var p = part();
    if (first && p) { cam.target = p.envC.slice(); cam.yaw = HOME.yaw; cam.pitch = HOME.pitch; cam.halfH = fitHalfH(p.envR); cam.tween = null; cam.touched = false; }
    var glide = p && !first && ((oldName && p.name !== oldName) ||      // the agent switched part: the eye goes with it
      (oldPart && !oldPart.built && p.built && !cam.touched));          // its first build, and the eye was never moved: frame the tooling
    S.stepText = describeOpening();
    if (!p) say(mold.said || 'No part is built yet.', true);
    else say(mold.said || summary(p), !!mold.said);
    var td = performance.now(); drawNow(); S.drawMs = Math.round((performance.now() - td) * 10) / 10;
    if (glide) glideToPart(p);
    emit('load', state());
  }

  // ---------------------------------------------------------------- the parts bar and the part switcher
  function glideToPart(p) { tweenTo({ target: p.envC, halfH: fitHalfH(p.envR) }, 450); }
  /* Make another part current. The timeline does not move. When the engineer does it (bar, switcher, keys, a click
     on the part), the eye glides to the part and the app is told, so the agent's tools mean the same part. */
  function setPart(i, byHand) {
    if (typeof i === 'string') { var name = i; i = -1; S.parts.forEach(function (p, k) { if (p.name === name) i = k; }); }
    if (!(i >= 0 && i < S.parts.length)) return false;
    var changed = i !== S.cur;
    S.cur = i; S.selected = null; S.hover = null; S.thick = null;
    buildBrowser(); buildPart(); measure();
    S.stepText = describeOpening();
    if (changed) {
      say(summary(part())); emit('part', { index: i, name: part().name });
      if (byHand !== false) glideToPart(part());
      if (byHand !== false && !S.noApp) post('/bridge/part', { part: part().name });
    }
    redraw(); return true;
  }
  function toggleHidden(key) {
    if (S.hidden.has(key)) S.hidden.delete(key); else S.hidden.add(key);
    if (S.selected && S.selected.mesh && !visibleBody(S.selected)) S.selected = null;
    buildBrowser(); syncMarkers(); redraw();
  }
  function visibleBody(b) {
    var p = part(); if (!p || partHidden(p)) return false;
    return b === p || !bodyHidden(p, b);
  }
  function eyeBtn(off, title, onClick) {
    var b = el('button', 'eye'); b.title = title; b.appendChild(icon(off ? 'i-eye-off' : 'i-eye'));
    b.addEventListener('click', function (ev) { ev.stopPropagation(); onClick(); });
    return b;
  }
  function buildBrowser() {
    var list = $('br-list'), dots = $('br-dots'), br = $('browser');
    list.textContent = ''; dots.textContent = '';
    br.hidden = !S.parts.length; br.classList.toggle('closed', !S.barOpen);
    $('br-count').textContent = S.parts.length > 1 ? S.parts.length : '';
    S.parts.forEach(function (p, i) {
      var cur = i === S.cur, off = partHidden(p);
      var row = el('div', 'row' + (cur ? ' cur' : '') + (off ? ' off' : '') + (p.built ? '' : ' unbuilt'));
      row.setAttribute('role', 'treeitem'); row.title = p.name + (p.built ? '' : p.pull ? ' (did not build)' : ' (no pull yet)');
      var ch = icon('i-down'); ch.setAttribute('class', 'chev'); row.appendChild(ch);
      row.appendChild(el('span', 'nm', p.name));
      if (p.caught.length) { var red = el('span', 'red' + (p.caught.some(function (c) { return !c.ways.length; }) ? ' none' : ''), String(p.caught.length)); red.title = lumps(p.caught.length) + ' caught' + (lowest(p) ? ', lowest demolding score ' + lowest(p).value + ', ' + bandWord(lowest(p).band) : ''); row.appendChild(red); }
      row.addEventListener('click', function () { setPart(i); });
      list.appendChild(row);
      if (cur && (p.pieces.length || p.caught.length)) {
        var kids = el('div', 'kids');
        p.pieces.concat(p.caught).forEach(function (b) {
          var caught = p.caught.indexOf(b) >= 0, hid = bodyHidden(p, b), k = el('div', 'row' + (hid ? ' off' : '') + (S.selected === b ? ' lit' : ''));
          var chip = el('span', 'chip' + (b.by === 'guess' ? ' guess' : '')); chip.style.background = css(b.color);
          if (caught) { chip.classList.add('num'); chip.style.background = ''; if (!b.ways.length) chip.classList.add('none'); chip.appendChild(el('b', null, String(issueNo(b)))); }
          else chip.appendChild(icon(roleIcon(b)));
          k.appendChild(chip);
          k.appendChild(el('span', 'nm', caught ? 'Issue ' + issueNo(b) + ' · ' + mm3(b.mm3) : b.name));
          k.title = caught ? b.name + ', caught, ' + mm3(b.mm3) : b.name + ', ' + b.role + ', goes ' + movesText(b) + (b.by === 'guess' ? ' (proposed)' : '');
          k.appendChild(eyeBtn(hid, hid ? 'Show ' + b.name : 'Hide ' + b.name, function () { toggleHidden('b:' + p.name + '/' + b.name); }));
          k.addEventListener('click', function () { if (!hid) { select(S.selected === b ? null : b); buildBrowser(); syncMarkers(); } });
          kids.appendChild(k);
        });
        list.appendChild(kids);
      }
      var d = el('button', (cur ? 'cur' : '') + (p.caught.length ? ' red' : '') + (off ? ' off' : '')); d.title = p.name;
      d.addEventListener('click', function () { setPart(i); });
      dots.appendChild(d);
    });
    // the switcher in the bottom bar: the same thing, one step at a time
    var sw = $('switch'), p = part();
    sw.hidden = S.parts.length < 2;
    if (p) { $('sw-name').querySelector('b').textContent = p.name; $('sw-name').querySelector('span').textContent = (S.cur + 1) + ' of ' + S.parts.length; $('sw-name').title = p.name; }
    $('sw-prev').disabled = S.cur <= 0; $('sw-next').disabled = S.cur >= S.parts.length - 1;
    buildIssues();
  }
  // ---- the issues panel: one compact list, there only when something is caught
  var issues = el('aside', null); issues.id = 'issues'; issues.hidden = true; issues.setAttribute('aria-label', 'Caught steel'); document.body.appendChild(issues);
  var issuesShut = (window.innerWidth || 1000) < 900, issueRows = [];        // folded at first in a narrow pane; the pins and markers carry the numbers
  function stopPreview() { if (S.prev) { S.prev = null; redraw(); } }
  /* The agent shows one way out on the model while they talk, whatever the Ways switch says: issue (number or name),
     way (1-based), hold true = keep playing until showWay(null). Returns what it shows, or an error in words. */
  function showWay(issue, way, hold) {
    var p = part();
    if (issue == null || issue === 'off' || issue === false) { if (S.prev) { S.prev = null; redraw(); } return { showing: null }; }
    var c = typeof issue === 'number' ? issueByName(p, 'issue ' + issue) : (issueByName(p, issue) || (p && p.caught.filter(function (x) { return x.name === issue; })[0]));
    if (!c) return { error: 'There is no issue "' + issue + '" on ' + (p ? p.name : 'screen') + '.', do: 'Issues: ' + (p && p.caught.length ? p.caught.map(function (x) { return 'issue ' + issueNo(x); }).join(', ') : 'none') + '.' };
    var n = way == null ? 1 : +way, w = c.ways[n - 1];
    if (!w) return { error: 'Issue ' + issueNo(c) + ' has ' + (c.ways.length ? c.ways.length + (c.ways.length === 1 ? ' proved way' : ' proved ways') : 'no proved way out') + '; there is no way ' + way + '.' };
    S.prev = { c: c, w: w, t0: performance.now(), k: 0, agent: true, cycles: hold ? Infinity : 1 };
    redraw();
    return { showing: { issue: issueNo(c), lump: c.name, way: n, kind: w.kind, hold: !!hold } };
  }
  function startPreview(c, w) { S.prev = { c: c, w: w, t0: performance.now(), k: 0 }; S.hover = c; redraw(); }
  function buildIssues() {
    var p = part(); issues.textContent = ''; issueRows = []; if (S.prev && !S.prev.agent) S.prev = null;
    if (!p || !p.caught.length || partHidden(p) || !S.issues) { issues.hidden = true; return; }
    issues.hidden = false; issues.classList.toggle('shut', issuesShut);
    var n = p.caught.length, vol = 0, stuck = 0, rs = {};
    p.caught.forEach(function (c) { vol += c.mm3; if (!c.ways.length) stuck++; rs[shortReason(c)] = 1; });
    var same = Object.keys(rs).length === 1 && n > 1 ? Object.keys(rs)[0] : null;
    var hd = el('div', 'ih' + (stuck ? ' has-none' : ''));
    var tt = el('span', 'it'); tt.appendChild(el('b', null, n === 1 ? '1 caught' : n + ' caught')); tt.appendChild(el('span', 'k', ' · ' + mm3(vol)));
    hd.appendChild(tt);
    var lo = lowest(p), scored = p.caught.some(hasScore);
    if (scored) {           // the number first: the lowest demolding score on this part
      var ik = el('span', 'ik sc');
      if (lo) { ik.appendChild(el('span', null, n === 1 ? 'score ' : 'lowest ')); ik.appendChild(el('b', null, String(lo.value))); if (lo.pending) ik.appendChild(el('span', 'scoring', ' · ' + p.caught.filter(function (c) { return hasScore(c) && (!c.score || c.score.value == null); }).length + ' scoring')); }
      else ik.appendChild(el('span', 'scoring', 'scoring…'));
      hd.appendChild(ik);
    } else if (S.ways) hd.appendChild(el('span', 'ik', stuck === 0 ? (n === 1 ? 'a way out to decide' : 'each has a way out') : stuck === n ? 'no way out' : (n - stuck) + ' with a way out, ' + stuck + ' without'));
    var tg = el('button', 'ib'); tg.title = issuesShut ? 'Show the list' : 'Fold the list'; tg.appendChild(icon('i-down'));
    tg.addEventListener('click', function () { issuesShut = !issuesShut; issues.classList.toggle('shut', issuesShut); });
    hd.appendChild(tg); issues.appendChild(hd);
    if (same && !scored) issues.appendChild(el('div', 'isame', 'All ' + same + '.'));
    var list = el('div', 'il'); issues.appendChild(list);
    p.caught.forEach(function (c) {
      if (hasScore(c)) { list.appendChild(scoreRow(p, c)); return; }
      var no = !c.ways.length, row = el('div', 'is' + (no ? ' none' : '') + (tiny(p, c) ? ' small' : ''));
      row.appendChild(el('span', 'pn', String(issueNo(c))));
      row.appendChild(el('span', 'sz', mm3(c.mm3)));
      if (no && S.ways) row.appendChild(el('span', 'no', 'no way out'));
      var chips = el('span', 'chips');
      if (S.ways) c.ways.forEach(function (w) {
        var ch = el('button', 'wy', wayText(p, w) + (w.whole === false ? ' · frees ' + Math.round(w.frees_mm3 / c.mm3 * 100) + '%' : ''));
        ch.title = 'Rest here to see issue ' + issueNo(c) + ' go out this way. Nothing is decided.';
        ch.addEventListener('pointerenter', function () { startPreview(c, w); });
        ch.addEventListener('pointerleave', stopPreview);
        ch.addEventListener('focus', function () { startPreview(c, w); }); ch.addEventListener('blur', stopPreview);
        chips.appendChild(ch);
      });
      row.appendChild(chips);
      if (!same) row.appendChild(el('span', 'rs', shortReason(c)));
      row.addEventListener('pointerenter', function () { if (!S.prev) { S.hover = c; redraw(); } });
      row.addEventListener('pointerleave', function () { if (S.hover === c && !S.prev) { S.hover = null; redraw(); } });
      row.addEventListener('click', function (ev) { if (ev.target.closest('.wy')) return; if (!bodyHidden(p, c)) { select(S.selected === c ? null : c); buildBrowser(); } });
      list.appendChild(row); issueRows.push({ row: row, c: c });
    });
    litSeen = undefined; syncIssueLit();
  }

  // ---- the demolding score (brief `score`): the row leads with the number; a click opens the facts and the ways in
  //      place. Several rows can be open at once; opening one closes nothing. Open rows outlive a rebuild (by name).
  var BAND_STEPS = { revise: 1, hard: 2, moderate: 3, plain: 4 };
  function hasScore(c) { return c.score !== undefined; }
  function bandOf(v) { return v >= 80 ? 'plain' : v >= 50 ? 'moderate' : v >= 20 ? 'hard' : 'revise'; }
  /* The part's lowest score: the app's own when it sends one, else the lowest of the scored lumps. */
  function lowest(p) {
    if (!p || !p.caught.length || !p.caught.some(hasScore)) return null;
    var vals = p.caught.filter(function (c) { return c.score && c.score.value != null; }), pending = p.caught.some(function (c) { return hasScore(c) && (!c.score || c.score.value == null); });
    if (p.score && p.score.value != null) return { value: p.score.value, band: p.score.band || bandOf(p.score.value), pending: pending };
    if (!vals.length) return null;
    var m = vals.reduce(function (a, c) { return c.score.value < a.score.value ? c : a; });
    return { value: m.score.value, band: m.score.band || bandOf(m.score.value), pending: pending };
  }
  function openKey(p, c) { return p.name + '/' + c.name; }
  S.open = new Set();
  function setOpen(p, c, on) {
    var k = openKey(p, c); if (on == null) on = !S.open.has(k);
    if (on) S.open.add(k); else S.open.delete(k);
    var r = issueRows.filter(function (x) { return x.c === c; })[0];
    if (r && r.row.classList.contains('scored')) r.row.classList.toggle('open', on);
    if (on && issuesShut) { issuesShut = false; issues.classList.remove('shut'); }
    if (on && r) r.row.scrollIntoView({ block: 'nearest' });
    return on;
  }
  /* A small four-step meter in ink, and the number: never the red of caught steel, the way-out green or a piece colour. */
  function meter(band) {
    var m = el('span', 'meter'), k = BAND_STEPS[bandKey(band)] || 0;
    for (var i = 1; i <= 4; i++) m.appendChild(el('i', i <= k ? 'on' : null));
    return m;
  }
  /* One fact under an opened row, in words about the part. With Ways off a fact that names the answer is said without
     it, and a fact that still carries axis words from the engine is left out (listed in the report for rewording). */
  function factText(f) {
    var t = f.text || (f.fact + ': ' + f.value);
    if (S.ways) return t;
    if (f.fact === 'frees' && typeof f.value === 'number') return f.value >= 0.9995 ? 'One piece can free all of it.' : 'One piece can free at most ' + Math.round(f.value * 100) + '% of it.';
    if (f.fact === 'blocked_by' && f.value === 'tooling') return 'Along one way only other tooling is in the way (caught steel or a piece that leaves later), not the part.';
    return axisy(t) ? null : t;
  }
  function scoreRow(p, c) {
    var sc = c.score, pending = !sc || sc.value == null, band = pending ? null : (sc.band || bandOf(sc.value));
    var row = el('div', 'is scored' + (S.open.has(openKey(p, c)) ? ' open' : '') + (c.ways.length ? '' : ' none') + (tiny(p, c) ? ' small' : ''));
    var head = el('div', 'ish');
    head.appendChild(el('span', 'pn', String(issueNo(c))));
    head.appendChild(el('span', 'sz', mm3(c.mm3)));
    var box = el('span', 'scv' + (pending ? ' pending' : ''));
    if (pending) { box.appendChild(el('span', 'dots')); box.appendChild(el('span', 'bw', 'scoring')); box.title = 'The score comes with the ways out; it is still being worked out.'; }
    else { box.appendChild(meter(band)); box.appendChild(el('b', null, String(sc.value))); box.appendChild(el('span', 'bw', bandWord(band))); box.title = 'Demolding score ' + sc.value + ' of 100. ' + bandWord(band) + ': ' + bandMeans(band); }
    head.appendChild(box);
    var ch = icon('i-down'); ch.setAttribute('class', 'chev'); head.appendChild(ch);
    row.appendChild(head);
    // one click down: the facts the number was made from, then the proved ways
    var det = el('div', 'isd');
    if (band) { var mn = el('div', 'means'); mn.appendChild(el('b', null, bandWord(band) + ': ')); mn.appendChild(document.createTextNode(bandMeans(band))); det.appendChild(mn); }
    if (sc && sc.because && sc.because.length) {
      var ul = el('ul', 'facts');
      sc.because.forEach(function (f) { var t = factText(f); if (t) ul.appendChild(el('li', null, t)); });
      if (ul.childNodes.length) det.appendChild(ul);
    } else if (pending) det.appendChild(el('div', 'rs0', 'Being scored with the ways out.'));
    det.appendChild(el('div', 'rs0', cap1(shortReason(c)) + '.'));
    if (!S.ways) { /* the way out is talked over with the agent: nothing here names one */ }
    else if (c.ways.length) {
      var chips = el('div', 'chips');
      c.ways.forEach(function (w) {
        var b = el('button', 'wy', wayText(p, w) + (w.whole === false ? ' · frees ' + Math.round(w.frees_mm3 / c.mm3 * 100) + '%' : ''));
        b.title = 'Rest here to see issue ' + issueNo(c) + ' go out this way. Nothing is decided.';
        b.addEventListener('pointerenter', function () { startPreview(c, w); });
        b.addEventListener('pointerleave', stopPreview);
        b.addEventListener('focus', function () { startPreview(c, w); }); b.addEventListener('blur', stopPreview);
        chips.appendChild(b);
      });
      det.appendChild(el('div', 'wl', c.ways.length === 1 ? 'Proved way out' : 'Proved ways out')); det.appendChild(chips);
    } else det.appendChild(el('div', 'no', 'No proved way out.'));
    row.appendChild(det);
    row.addEventListener('pointerenter', function () { if (!S.prev) { S.hover = c; redraw(); } });
    row.addEventListener('pointerleave', function () { if (S.hover === c && !S.prev) { S.hover = null; redraw(); } });
    head.addEventListener('click', function () { setOpen(p, c); if (!bodyHidden(p, c)) { select(c); syncMarkers(); } });
    issueRows.push({ row: row, c: c });
    return row;
  }
  var litSeen;
  function syncIssueLit() {
    var b = S.prev ? S.prev.c : S.hover || S.selected; if (b === litSeen) return; litSeen = b;
    issueRows.forEach(function (r) { r.row.classList.toggle('lit', r.c === b); });
    var p = part(); if (p) p.caught.forEach(function (c) { if (c.mk) c.mk.classList.toggle('lit', c === b); });
  }
  function setBar(open) { S.barOpen = !!open; buildBrowser(); measure(); redraw(); }
  $('br-toggle').addEventListener('click', function () { setBar(!S.barOpen); });
  $('sw-prev').addEventListener('click', function () { setPart(S.cur - 1); });
  $('sw-next').addEventListener('click', function () { setPart(S.cur + 1); });

  // ---------------------------------------------------------------- the timeline, the way Fusion's works
  /* One small marker of fixed size per piece, packed from the left. Crossing one marker's width is that piece's
     whole travel, so the playhead stops anywhere. Adding a piece adds a marker and moves no other. */
  var MK = 24, PAD = 8, GAP = 14;
  /* Segment k of the timeline spans its markers: one marker's width for a lone piece, the whole group for a step. */
  function segX(p, k) { var x = PAD - 2; for (var i = 0; i < k; i++) x += p.segs[i].length * MK; return x; }
  function headX(t, p) {
    var n = nSeg(p); if (!n) return PAD - 2;
    var x = t * n, k = Math.min(n - 1, Math.floor(x)), a = segX(p, k);
    return a + (x - k) * p.segs[k].length * MK;
  }
  function tAtX(p, x) {
    var n = nSeg(p), a = PAD - 2;
    for (var k = 0; k < n; k++) { var w = p.segs[k].length * MK; if (x < a + w || k === n - 1) return clamp((k + clamp((x - a) / w, 0, 1)) / n, 0, 1); a += w; }
    return 0;
  }
  function buildPart() {
    var p = part(), marks = $('tl-marks');
    marks.textContent = '';
    var n = p ? p.pieces.length : 0, nc = p ? p.caught.length : 0;
    if (p) p.pieces.forEach(function (q, i) {
      var m = el('div', 'mk' + (q.by === 'guess' ? ' guess' : ''));
      m.style.left = (PAD + i * MK) + 'px';
      m.style.setProperty('--c', css(q.color)); m.style.setProperty('--cg', css(mixc(q.color, [1, 1, 1], 0.7)));
      m.appendChild(icon(roleIcon(q))); m.dataset.i = i; q.mk = m;
      marks.appendChild(m);
    });
    // pieces that share a step: one bracket round their markers, named by the step
    if (p) p.segs.forEach(function (g) {
      if (g.length < 2) return;
      var b = el('div', 'grp'); b.style.left = (PAD + g[0] * MK - 4) + 'px'; b.style.width = (g.length * MK + 4) + 'px';
      b.appendChild(el('span', null, String(p.pieces[g[0]].step))); b.title = 'Step ' + p.pieces[g[0]].step + ': ' + g.map(function (i) { return p.pieces[i].name; }).join(', ') + ' move together';
      marks.insertBefore(b, marks.firstChild);
    });
    /* Every caught lump too, after the moving pieces and a short gap: red, square, it does not move.
       The playhead's range stays the moving pieces. */
    var c0 = PAD + n * MK + (n ? GAP : 0);
    if (nc && n) { var sep = el('i'); sep.id = 'tl-sep'; sep.style.left = (c0 - GAP / 2 - 2) + 'px'; marks.appendChild(sep); }
    if (p) p.caught.forEach(function (c, k) {
      var m = el('div', 'mk caught' + (c.ways.length ? '' : ' none') + (tiny(p, c) ? ' small' : '')); m.style.left = (c0 + k * MK) + 'px';
      m.appendChild(el('b', null, String(issueNo(c)))); m.dataset.c = k; c.mk = m;
      m.title = 'Issue ' + issueNo(c) + ', ' + mm3(c.mm3) + (c.ways.length || !S.ways ? '' : ', no way out');
      marks.appendChild(m);
    });
    $('tl-rail').style.left = (PAD - 2) + 'px'; $('tl-rail').style.width = (n * MK) + 'px';
    $('tl-in').style.width = (c0 + nc * MK + 24) + 'px';
    ['tp-start', 'tp-back', 'tp-play', 'tp-fwd', 'tp-end'].forEach(function (id) { $(id).disabled = !n; });
    $('tl-head').hidden = !n;
    syncMarkers(); syncCut(); litSeen = undefined;
  }
  function syncMarkers() {
    var p = part(); if (!p) return;
    p.pieces.concat(p.caught).forEach(function (q) { if (q.mk) { q.mk.classList.toggle('sel', S.selected === q); q.mk.classList.toggle('off', bodyHidden(p, q)); } });
  }
  var lastHead = -1, lastPlay = null;
  function syncTimeline() {
    var p = part(), t = S.opening, x = headX(t, p);
    $('tl-head').style.left = x + 'px'; $('tl-fill').style.width = (x - (PAD - 2)) + 'px';
    if (p) p.pieces.forEach(function (q, i) {
      var u = pieceU(p, i, t);
      q.mk.classList.toggle('out', u >= 1 - 1e-9); q.mk.classList.toggle('live', u > 1e-9 && u < 1 - 1e-9);
    });
    if (lastPlay !== S.playing) {
      lastPlay = S.playing; var b = $('tp-play');
      b.firstChild.firstChild.setAttribute('href', S.playing ? '#t-pause' : '#t-play');
      b.classList.toggle('on', S.playing); b.title = S.playing ? 'Pause  ( Space )' : 'Play  ( Space )';
    }
    var tl = $('tl');
    if (Math.abs(x - lastHead) > 0.5 && !tl.classList.contains('drag')) {          // keep the playhead in sight
      if (x < tl.scrollLeft + 8) tl.scrollLeft = Math.max(0, x - 40);
      else if (x > tl.scrollLeft + tl.clientWidth - 8) tl.scrollLeft = x - tl.clientWidth + 40;
    }
    lastHead = x;
  }
  /* "issue 2" names caught-2 as well, wherever a name is taken */
  function issueByName(p, name) {
    var m = /^\s*issue\s*#?\s*(\d+)\s*$/i.exec(String(name)), hit = null; if (!m || !p) return null;
    p.caught.forEach(function (c) { if (issueNo(c) === +m[1]) hit = c; });
    return hit;
  }
  function findBody(name) {
    var p = part(), hit = issueByName(p, name); if (hit) return hit; if (!p || name == null) return null;
    eachBody(p, function (b, kind) { if (!hit && (b.name === name || (kind === 'part' && name === 'part'))) hit = b; });
    return hit;
  }
  function kindOf(b) { var p = part(); return b === p ? 'part' : p.caught.indexOf(b) >= 0 ? 'caught' : p.pieces.indexOf(b) >= 0 ? 'piece' : 'ghost'; }
  function select(b) { S.selected = b || null; syncMarkers(); redraw(); }

  (function () {
    var tl = $('tl'), tin = $('tl-in'), down = null, hovered = null;
    function bodyOf(mk) { var p = part(); if (!p || !mk) return null; return mk.dataset.c != null ? p.caught[+mk.dataset.c] : p.pieces[+mk.dataset.i]; }
    /* Hovering a marker is hovering that body in the model: its card, and for a lump the ways out. */
    function hoverMarker(b) { if (b === hovered) return; hovered = b; S.hover = b && !bodyHidden(part(), b) ? b : null; redraw(); }
    function tAt(ev) {
      var p = part(), n = nSeg(p); if (!n) return S.opening;
      var x = ev.clientX - tin.getBoundingClientRect().left, t = tAtX(p, x);
      if (!ev.altKey) { var b = boundaries(); for (var i = 0; i < b.length; i++) if (Math.abs(headX(b[i], p) - x) < 2) t = b[i]; }
      return t;
    }
    tl.addEventListener('pointerdown', function (ev) {
      if (ev.button !== 0) return;
      var mk = ev.target.closest && ev.target.closest('.mk'), onHead = ev.target.closest && (ev.target.closest('#tl-head') || ev.target.closest('#tl-rail'));
      if (!mk && !onHead) return;                       // the empty bar does nothing: only the engineer's drag moves the mold
      down = { x: ev.clientX, mk: mk, scrub: !mk };
      try { tl.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic */ }
      ev.preventDefault();
      if (down.scrub) { pause(); tl.classList.add('drag'); setOpening(tAt(ev)); }
    });
    tl.addEventListener('pointermove', function (ev) {
      if (down) {
        if (!down.scrub && Math.abs(ev.clientX - down.x) > 3) { down.scrub = true; pause(); tl.classList.add('drag'); hoverMarker(null); }
        if (down.scrub) setOpening(tAt(ev));
        return;
      }
      hoverMarker(bodyOf(ev.target.closest && ev.target.closest('.mk')));
    });
    tl.addEventListener('pointerleave', function () { if (!down) hoverMarker(null); });
    function up(ev) {
      var d = down; down = null; if (!d) return;
      tl.classList.remove('drag');
      if (!d.scrub && d.mk && ev.type === 'pointerup') {           // a click on a marker picks the piece or lump out; the playhead stays
        var p = part(), q = bodyOf(d.mk);
        if (q && !bodyHidden(p, q)) { select(S.selected === q ? null : q); buildBrowser(); if (p.caught.indexOf(q) >= 0 && hasScore(q)) setOpen(p, q, true); }
      }
    }
    tl.addEventListener('pointerup', up); tl.addEventListener('pointercancel', up);
    tl.addEventListener('wheel', function (ev) { if (Math.abs(ev.deltaY) > Math.abs(ev.deltaX)) { tl.scrollLeft += ev.deltaY; ev.preventDefault(); } }, { passive: false });
    $('tp-start').addEventListener('click', function () { glideTo(0); });
    $('tp-back').addEventListener('click', function () { stepBy(-1); });
    $('tp-play').addEventListener('click', function () { if (S.playing) pause(); else play(); });
    $('tp-fwd').addEventListener('click', function () { stepBy(1); });
    $('tp-end').addEventListener('click', function () { glideTo(1); });
    $('home').addEventListener('click', function () { goHome(420); });
  })();

  // ---------------------------------------------------------------- navigation: orbit, pan, zoom, fit
  /* No Orbit or Pan buttons: a plain drag turns the view, Shift+drag slides it, the wheel zooms. Zoom stays as a
     button: lit, a plain drag zooms instead. nav('pan') still works for the agent. */
  function setNav(mode) {
    if (mode === 'fit') { fit(380); return S.nav; }
    if (['orbit', 'pan', 'zoom'].indexOf(mode) < 0) return S.nav;
    S.nav = mode;
    $('nav-zoom').classList.toggle('on', mode === 'zoom');
    canvas.style.cursor = mode === 'pan' ? 'move' : mode === 'zoom' ? 'ns-resize' : '';
    return mode;
  }
  $('nav-zoom').addEventListener('click', function () { setNav(S.nav === 'zoom' ? 'orbit' : 'zoom'); });
  $('nav-fit').addEventListener('click', function () { cam.touched = true; fit(380); });

  // ---------------------------------------------------------------- the colour set (one, chosen by the owner)
  function setPalette(k) {
    k = +k; if (!PALETTES[k]) return PALETTE;
    PALETTE = k;
    if (S.parts.length) { S.parts.forEach(function (p) { assignColors(p); }); buildBrowser(); buildPart(); }
    redraw(); return k;
  }

  // ---------------------------------------------------------------- the Labels switch
  /* ---- the switches beside Labels, one layer of information each, remembered across a reload. Flipping one never
     moves the timeline or the camera. */
  var SWITCHES = { labels: 'pill-labels', issues: 'pill-issues', ways: 'pill-ways', allParts: 'pill-all' };
  function saveSwitches() {
    try { localStorage.setItem('pm-switches', JSON.stringify({ labels: S.labels, issues: S.issues, ways: S.ways, allParts: S.allParts })); } catch (e) { /* private mode */ }
  }
  function setSwitch(name, on) {
    if (!SWITCHES[name]) return null;
    on = !!on; var was = S[name]; S[name] = on;
    $(SWITCHES[name]).classList.toggle('on', on);
    if (was !== on) {
      if (name === 'ways' && !on && S.prev && !S.prev.agent) S.prev = null;       // a chip's preview goes with the chips
      if (name === 'issues' && !on) { S.prev = null; if (S.selected && part() && part().caught.indexOf(S.selected) >= 0) S.selected = null; }
      var p = part(); if (p) p.litKey = null;
      if (name !== 'labels') { buildBrowser(); buildPart(); }
      saveSwitches(); syncShown();
    }
    redraw(); return on;
  }
  function setLabels(on) { return setSwitch('labels', on); }
  Object.keys(SWITCHES).forEach(function (k) { $(SWITCHES[k]).addEventListener('click', function () { setSwitch(k, !S[k]); }); });

  /* ---- never lose the body without a way back: whenever something is hidden, picked out or cut away, one chip says
     so in plain words, with one click (or Esc) back to everything. */
  function shownWords() {
    var p = part(), bits = []; if (!p) return '';
    var hid = []; eachBody(p, function (b, kind) { if (kind !== 'part' && bodyHidden(p, b)) hid.push(kind === 'caught' || p.caught.indexOf(b) >= 0 ? 'issue ' + issueNo(b) : b.name); });
    var all = p.pieces.length + p.caught.length;
    if (hid.length && hid.length === all) bits.push('Showing only the part');
    else if (hid.length && all - hid.length === 1) { var only = null; eachBody(p, function (b, kind) { if (kind !== 'part' && !bodyHidden(p, b)) only = b; }); bits.push('Showing only ' + (p.caught.indexOf(only) >= 0 ? 'issue ' + issueNo(only) : only.name) + ' and the part'); }
    else if (hid.length) bits.push(hid.length <= 3 ? 'Hidden: ' + hid.join(', ') : hid.length + ' hidden');
    if (S.selected && S.selected !== p) bits.push((p.caught.indexOf(S.selected) >= 0 ? 'Issue ' + issueNo(S.selected) : cap1(S.selected.name)) + ' picked out');
    if (S.cut.on) bits.push('Cut through the mold');
    else if (S.cut.picking) bits.push('Choosing a face to cut on');
    if (S.prev && S.prev.agent) bits.push('Playing a way out for issue ' + issueNo(S.prev.c));
    return bits.join(' · ');
  }
  var shownSeen = null;
  function syncShown() {
    var t = shownWords(); if (t === shownSeen) return; shownSeen = t;
    $('shown').hidden = !t; $('shown').firstChild.textContent = t;
  }
  function showAll() {
    S.hidden.clear(); S.selected = null; S.hover = null; S.prev = null; S.thick = null;
    if (S.cut.on || S.cut.picking) section(false);
    var p = part(); if (p) p.litKey = null;
    buildBrowser(); syncMarkers(); syncShown(); redraw();
    say('Showing everything.');
  }
  $('shown-all').addEventListener('click', showAll);

  // ---------------------------------------------------------------- section cut, from any angle
  /* The plane faces any way: an axis, along the pull (the cut contains the pull), across the pull, as the eye looks,
     or parallel to the face clicked last. From there it turns freely and pushes along its own normal. The normal
     points at the side taken away. Offset is mm along the normal from the middle of the part. */
  function axisVec(a) {
    var p = part(), e = basis(cam.yaw, cam.pitch).e;
    if (a === 'x') return [1, 0, 0]; if (a === 'y') return [0, 1, 0]; if (a === 'z') return [0, 0, 1];
    if (a === 'pull' && p && p.pull) {
      var k = dot(e, p.pull), n = sub(e, [p.pull[0] * k, p.pull[1] * k, p.pull[2] * k]);
      if (Math.hypot(n[0], n[1], n[2]) < 0.05) n = cross(p.pull, Math.abs(p.pull[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
      return unit(n);
    }
    if (a === 'across' && p && p.pull) return p.pull.slice();
    if (a === 'view') return e.slice();
    if (a === 'face' && S.lastClick && S.lastClick.normal && Math.hypot.apply(null, S.lastClick.normal) > 0.5) return unit(S.lastClick.normal);
    return null;
  }
  function rotateV(v, ax, ang) {            // Rodrigues: v turned by ang about the unit axis ax
    var c = Math.cos(ang), s = Math.sin(ang), k = dot(ax, v), x = cross(ax, v);
    return unit([v[0] * c + x[0] * s + ax[0] * k * (1 - c), v[1] * c + x[1] * s + ax[1] * k * (1 - c), v[2] * c + x[2] * s + ax[2] * k * (1 - c)]);
  }
  /* How far the plane may go along its normal. Never so far that it takes the whole part away: at the near end some
     of the part (at least 3% of its depth that way) always stays. Pushed the other way it may clear all the tooling. */
  function cutExtent(n) {
    var p = part(), hi = -Infinity, A = p.fullLo || p.closedLo, B = p.fullHi || p.closedHi, plo = Infinity, phi = -Infinity, m = p.mesh;
    for (var i = 0; i < 8; i++) {
      var c = [(i & 1 ? B : A)[0], (i & 2 ? B : A)[1], (i & 4 ? B : A)[2]], s = dot(n, sub(c, p.center));
      hi = Math.max(hi, s);
    }
    var T = m.tri;                       // the part's own reach along n, from its corners
    for (var t = 0; t < T.length; t += 3) { var v = n[0] * (T[t] - p.center[0]) + n[1] * (T[t + 1] - p.center[1]) + n[2] * (T[t + 2] - p.center[2]); if (v < plo) plo = v; if (v > phi) phi = v; }
    return [plo + Math.max(0.03 * (phi - plo), 0.05), Math.max(hi, phi)];
  }
  /* The cut's own point on the plane: where it was laid (the clicked point, or the middle of the part), slid onto the
     plane as it is now. The handle sits here unless that is off screen, and a turn keeps it fixed. */
  function cutAnchor() {
    var p = part(), c = S.cut, P = c.at || p.center, k = dot(c.n, sub(P, p.center)) - c.offset;
    return sub(P, [c.n[0] * k, c.n[1] * k, c.n[2] * k]);
  }
  function turnCut(axis, ang) {
    var c = S.cut, p = part(); if (!p) return;
    var A = cutAnchor(); c.n = rotateV(c.n, unit(axis), ang); c.axis = null; c.at = A; c.offset = dot(c.n, sub(A, p.center));
  }
  /* Every move of the cut goes through here: it is put where asked, or as near as the Part C rule lets it, and how far
     short it stopped is kept (c.stop, mm), so the window and the agent can both say so. An action clears c.stop first. */
  function fitOffset(to) {
    var c = S.cut, ex = cutExtent(c.n); c.offset = clamp(to, ex[0], ex[1]);
    var s = Math.abs(to - c.offset); if (s > 1e-6) c.stop = Math.max(c.stop || 0, s);
    return s;
  }
  function stopWords(mm) { return 'Stopped ' + fmt(mm) + ' mm short, so some of the part still shows.'; }
  /* The sign that turns mm "in" into mm along the normal. A face cut counts into the material (the laid normal looks out
     of it, so in is against it, and against the flipped normal after a flip); the others count along their normal. */
  function inSign() { var c = S.cut; return c.face && c.baseN ? (dot(c.n, c.baseN) >= 0 ? -1 : 1) : 1; }
  function pushCut(mm) { var c = S.cut, p = part(); if (!p) return; fitOffset(c.offset + mm); }

  /* ---- faces of any body: which triangles make the face a triangle belongs to, whether it is flat, and the plane
     that lies on it at a point (a flat face's own plane; on a curved face the plane touching it there). */
  function faceList(it) {
    var m = it.mesh; if (m._faces) return m._faces;
    var ids = m.faceOf, p = part();
    if (it.role === 'part' && p && it.body === p) { ids = new Int32Array(m.nT); for (var t = 0; t < m.nT; t++) ids[t] = faceId(p, t); }
    var map = new Map();
    for (var k = 0; k < m.nT; k++) { var l = map.get(ids[k]); if (!l) { l = []; map.set(ids[k], l); } l.push(k); }
    m._faces = { ids: ids, map: map };
    return m._faces;
  }
  function triN(m, t) { var tn = m.triNormal; return [tn[t * 3], tn[t * 3 + 1], tn[t * 3 + 2]]; }
  /* The shaded normal at a point of a triangle: its three corner normals, mixed by where the point lies. */
  function smoothNormalAt(m, t, q) {
    var T = m.tri, o = t * 9, A = [T[o], T[o + 1], T[o + 2]], e1 = [T[o + 3] - A[0], T[o + 4] - A[1], T[o + 5] - A[2]], e2 = [T[o + 6] - A[0], T[o + 7] - A[1], T[o + 8] - A[2]];
    var w = sub(q, A), d11 = dot(e1, e1), d12 = dot(e1, e2), d22 = dot(e2, e2), dw1 = dot(w, e1), dw2 = dot(w, e2), den = d11 * d22 - d12 * d12;
    if (Math.abs(den) < 1e-20) return triN(m, t);
    var b = clamp((d22 * dw1 - d12 * dw2) / den, 0, 1), cc = clamp((d11 * dw2 - d12 * dw1) / den, 0, 1), a = Math.max(0, 1 - b - cc), s = m.surf, n = [0, 0, 0];
    [a, b, cc].forEach(function (k, j) { var i = (t * 3 + j) * 6 + 3; n[0] += s[i] * k; n[1] += s[i + 1] * k; n[2] += s[i + 2] * k; });
    var own = triN(m, t); n = unit(n);
    return dot(n, own) > 0.2 ? n : own;
  }
  /* The window's faces are smooth patches of the mesh, so one patch can hold a flat face and the slightly slanted or
     rounded faces that run on from it. Flat here means: the triangles lying in the clicked triangle's own plane (every
     corner within 5 microns of it, more on a big body) make up at least a third of the patch's area. Then the face is
     those triangles and the cut lies in that plane. Otherwise the face is curved: the whole patch is lit, and the cut
     touches it at the clicked point, square to the smooth normal there. */
  function triRaw(T, t) { var o = t * 9; return cross([T[o + 3] - T[o], T[o + 4] - T[o + 1], T[o + 5] - T[o + 2]], [T[o + 6] - T[o], T[o + 7] - T[o + 1], T[o + 8] - T[o + 2]]); }
  function faceAt(it, tri, local) {
    var F = faceList(it), m = it.mesh, T = m.tri, all = F.map.get(F.ids[tri]) || [tri], r0 = triRaw(T, tri), own = Math.hypot(r0[0], r0[1], r0[2]) > 1e-12 ? unit(r0) : triN(m, tri);
    var tol = Math.max(0.005, m.diag * 2e-5), d0 = dot(own, [T[tri * 9], T[tri * 9 + 1], T[tri * 9 + 2]]);
    var inPlane = [], aIn = 0, aAll = 0, sum = [0, 0, 0];
    all.forEach(function (t) {
      var r = triRaw(T, t), a = Math.hypot(r[0], r[1], r[2]); aAll += a;
      var ok = true;
      for (var k = 0; k < 3 && ok; k++) { var o = t * 9 + k * 3; if (Math.abs(own[0] * T[o] + own[1] * T[o + 1] + own[2] * T[o + 2] - d0) > tol) ok = false; }
      if (ok) { inPlane.push(t); aIn += a; sum = add(sum, r, dot(r, own) < 0 ? -1 : 1); }
    });
    var flat = aIn >= aAll / 3, n = flat && Math.hypot(sum[0], sum[1], sum[2]) > 1e-12 ? unit(sum) : own;
    return { tris: flat ? inPlane : all, flat: flat, n: flat ? n : smoothNormalAt(m, tri, local), share: aAll ? aIn / aAll : 1 };
  }
  /* The point of a mesh nearest q, and its triangle (for the agent naming a body and a point near one of its faces). */
  function nearestOnMesh(m, q) {
    var T = m.tri, best = Infinity, bt = -1, bp = null;
    for (var t = 0, o = 0; t < m.nT; t++, o += 9) {
      var a = [T[o], T[o + 1], T[o + 2]], b = [T[o + 3], T[o + 4], T[o + 5]], c = [T[o + 6], T[o + 7], T[o + 8]], r = closestOnTri(q, a, b, c), d = sub(r, q), d2 = dot(d, d);
      if (d2 < best) { best = d2; bt = t; bp = r; }
    }
    return { tri: bt, point: bp, mm: Math.sqrt(best) };
  }
  function closestOnTri(p, a, b, c) {                 // the usual region test, point to triangle
    var ab = sub(b, a), ac = sub(c, a), ap = sub(p, a), d1 = dot(ab, ap), d2 = dot(ac, ap);
    if (d1 <= 0 && d2 <= 0) return a;
    var bp = sub(p, b), d3 = dot(ab, bp), d4 = dot(ac, bp); if (d3 >= 0 && d4 <= d3) return b;
    var vc = d1 * d4 - d3 * d2; if (vc <= 0 && d1 >= 0 && d3 <= 0) return add(a, ab, d1 / (d1 - d3));
    var cp = sub(p, c), d5 = dot(ab, cp), d6 = dot(ac, cp); if (d6 >= 0 && d5 <= d6) return c;
    var vb = d5 * d2 - d1 * d6; if (vb <= 0 && d2 >= 0 && d6 <= 0) return add(a, ac, d2 / (d2 - d6));
    var va = d3 * d6 - d5 * d4; if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) return add(b, sub(c, b), (d4 - d3) / ((d4 - d3) + (d5 - d6)));
    var den = 1 / (va + vb + vc); return add(add(a, ab, vb * den), ac, vc * den);
  }
  /* Lay the cut on the face of a body at a point (in the body's own place): through that point, on the face's plane,
     the side towards the eye taken away, so the eye looks into the material. Never moves the camera or the timeline. */
  function cutOnFace(it, tri, local) {
    var p = part(); if (!p) return null;
    var f = faceAt(it, tri, local), e = basis(cam.yaw, cam.pitch).e, n = f.n, P = add(local, it.off), c = S.cut;
    if (dot(n, e) < 0) n = neg(n);
    c.n = n.slice(); c.axis = null; c.at = P; c.on = true; c.picking = false; c.picked = true;
    c.basePt = P; c.baseN = n.slice(); c.stop = 0;
    fitOffset(dot(n, sub(P, p.center)));
    c.face = { name: it.body.name, role: it.role, flat: f.flat, point: round(P, 4), normal: round(n, 5), moved: 0 };
    c.face.moved = c.stop ? Math.round(cutDepth() * 100) / 100 : 0;      // mm from the face, + in, − out, when the Part C rule moved it
    setFaceLit(null); S.thick = null; cutLeft = null;
    syncCut(); syncShown(); redraw();
    return cutState();
  }
  function itemOf(body) { var r = null; sceneItems().forEach(function (x) { if (x.body === body && x.role !== 'ghost' && !x.preview) r = x; }); return r; }
  /* What the agent can name for a face cut: "clicked" (the last click), or {name, near: [x, y, z]}. */
  function cutOnNamed(spec) {
    var p = part(); if (!p) return { error: 'Nothing is on screen.' };
    if (spec === 'clicked') {
      var lc = S.lastClick;
      if (!lc) return { error: 'Nothing has been clicked in the window yet.', do: 'Click a face in the window first, or name a body and a point near its face.' };
      if (!lc || lc.tri == null || lc.tri < 0 || lc.onCut) return { error: 'The last click was not on a face of a body.', do: 'Click a face in the window first, or name a body and a point near its face.' };
      var b0 = lc.kind === 'part' ? p : findBody(lc.name), it0 = b0 && itemOf(b0);
      if (!it0) return { error: 'The body clicked last (' + lc.name + ') is not on screen now.', do: 'Show it again, or name another body.' };
      return cutOnFace(it0, lc.tri, lc.point);
    }
    var name = spec && spec.name, near = spec && spec.near;
    if (typeof name !== 'string' || !Array.isArray(near) || near.length !== 3) return { error: 'A face cut needs a body name and a point near its face.', do: 'Give {name: "slider-1", near: [x, y, z]}, or "clicked".' };
    var b = name === p.name ? p : findBody(name), it = b && itemOf(b);
    if (!it) return { error: 'There is nothing called "' + name + '" on screen.', do: 'On ' + p.name + ': ' + [p.name].concat(p.pieces.concat(p.caught).map(function (q) { return q.name; })).join(', ') + '.' };
    var hit = nearestOnMesh(it.mesh, sub(near.map(Number), it.off));
    var st = cutOnFace(it, hit.tri, hit.point); st.face_from_point_mm = Math.round(hit.mm * 1000) / 1000; return st;
  }

  /* ---- the face under the cursor while choosing one: filled faintly in the accent blue with its outline, drawn over
     the model so it shows on see-through steel too. Its outline is worked out once, when the cursor reaches a new face. */
  var faceLit = { mesh: null, tris: null, key: '', off: null, rim: null };
  function setFaceLit(m, tris, off) {
    var key = m ? m.key + ':' + tris[0] + ':' + tris.length + ':' + (off || []).join(',') : '';
    if (key === faceLit.key) return;
    var rim = null;
    if (m) {                                  // the face's outline: triangle sides that only one of its triangles has
      var T = m.tri, seen = new Map(), q = function (o) { return Math.round(T[o] * 1e3) + ',' + Math.round(T[o + 1] * 1e3) + ',' + Math.round(T[o + 2] * 1e3); };
      tris.forEach(function (t) {
        for (var k = 0; k < 3; k++) {
          var a = t * 9 + k * 3, b = t * 9 + ((k + 1) % 3) * 3, ka = q(a), kb = q(b), key2 = ka < kb ? ka + '|' + kb : kb + '|' + ka;
          if (seen.has(key2)) seen.delete(key2); else seen.set(key2, [a, b]);
        }
      });
      rim = []; seen.forEach(function (ab) { rim.push(ab); });
    }
    faceLit = { mesh: m, tris: tris, key: key, off: off || [0, 0, 0], rim: rim };
    redraw();
  }
  function drawFaceLit(C) {
    var f = faceLit; if (!f.mesh || !S.cut.picking) return;
    var T = f.mesh.tri, o = f.off, P = function (i) { var s = toScreen(C, [T[i] + o[0], T[i + 1] + o[1], T[i + 2] + o[2]]); return s[0].toFixed(1) + ' ' + s[1].toFixed(1); };
    var d = '', e = '';
    for (var i = 0; i < f.tris.length && i < 6000; i++) { var t = f.tris[i] * 9; d += 'M' + P(t) + 'L' + P(t + 3) + 'L' + P(t + 6) + 'Z'; }
    f.rim.forEach(function (ab) { e += 'M' + P(ab[0]) + 'L' + P(ab[1]); });
    var g = svgEl('g', { 'class': 'face-lit' });
    g.appendChild(svgEl('path', { d: d, fill: '#2f6bff', 'fill-opacity': 0.30, stroke: '#2f6bff', 'stroke-opacity': 0.30, 'stroke-width': 0.6 }));
    g.appendChild(svgEl('path', { d: e, fill: 'none', stroke: '#ffffff', 'stroke-width': 3.6, opacity: 0.8, 'stroke-linecap': 'round' }));
    g.appendChild(svgEl('path', { d: e, fill: 'none', stroke: '#1f4fd1', 'stroke-width': 1.8, 'stroke-linecap': 'round' }));
    overlay.appendChild(g);
  }

  /* section(false) | section(true) | section('x') | section('-pull') | section([nx,ny,nz]) |
     section({normal, offset, point, flip, turn, push, pick, face, depth})
       normal  'x' 'y' 'z' 'pull' (contains the pull) 'across' (across the pull) 'view' (faces the eye) 'face' (parallel
               to the face clicked last), with + or - to fix the side, or a vector. Without a sign the cut face looks at the eye.
       offset  mm from the middle of the part; point: a place the cut passes through
       pick    true: wait for a click on a face (the way he cuts by hand)
       face    'clicked' (the face clicked last) or {name, near: [x,y,z]}: the cut lies on that body's face nearest the point
       depth   mm from where it was laid: into the material for a face cut, along the normal for the others
       turn    [a, b] degrees: a about the screen's right axis, b about its up axis; or {axis: [x,y,z], deg}
       push    mm along the normal, from where it is now
       flip    keep the other side */
  function section(arg) {
    var c = S.cut, p = part(), e = basis(cam.yaw, cam.pitch).e, note = null;
    S.thick = null;
    if (arg === false || arg == null || (typeof arg === 'object' && !Array.isArray(arg) && arg.on === false)) {
      c.on = false; c.picking = false; c.face = null; c.stop = 0; setFaceLit(null); syncCut(); syncShown(); redraw(); return cutState();
    }
    if (arg === true) arg = {};
    if (typeof arg === 'string' || Array.isArray(arg)) arg = { normal: arg };
    if (arg.pick) { c.picking = true; syncCut(); syncShown(); redraw(); return cutState(); }
    var laid = false, stop0 = c.stop; c.stop = 0;
    if (arg.face != null) {
      var fr = cutOnNamed(arg.face); if (fr.error) { c.stop = stop0; return fr; }
      laid = true;
    } else {
      var nrm = arg.normal, through = arg.point || null, fresh = false;
      if (typeof nrm === 'string') {
        var sign = nrm.charAt(0), a = nrm.toLowerCase().replace(/^[+-]/, ''), v = axisVec(a);
        if (v) {
          c.axis = a; c.n = sign === '-' ? neg(v) : sign === '+' ? v : a === 'face' ? v : dot(v, e) < 0 ? neg(v) : v; fresh = true;
          if (a === 'face' && !through && arg.offset == null && p) {      // just inside the clicked face, so the first look shows its wall
            var lc = S.lastShown || S.lastClick.point; through = add(lc, c.n, -Math.max(0.05, p.envR * 0.012));
          }
        } else note = a === 'face' ? 'Click a face first, then choose Face.' : 'No ' + a + ' to cut along here.';
      } else if (Array.isArray(nrm)) { c.axis = null; c.n = unit(nrm); fresh = true; }
      else if (!c.picked) {
        var best = 'x', bv = 0; ['x', 'y', 'z'].forEach(function (k) { var d = Math.abs(dot(axisVec(k), e)); if (d > bv) { bv = d; best = k; } });
        var v2 = axisVec(best); c.axis = best; c.n = dot(v2, e) < 0 ? neg(v2) : v2; fresh = true;
      }
      c.picked = true;
      if (through && p) c.offset = dot(c.n, sub(through, p.center));
      else if (arg.offset != null) c.offset = +arg.offset || 0;
      else if (Array.isArray(nrm) || (typeof nrm === 'string' && !note)) c.offset = 0;
      if (fresh || !c.on) { c.face = null; c.at = through ? through.slice() : null; }
      c.on = true; c.picking = false; setFaceLit(null);
      if (p) fitOffset(c.offset);
      if ((fresh || !c.baseN) && p) { c.basePt = cutAnchor(); c.baseN = c.n.slice(); }
    }
    if (arg.turn && p) {
      var B = basis(cam.yaw, cam.pitch);
      if (Array.isArray(arg.turn)) { turnCut(B.r, (+arg.turn[0] || 0) * Math.PI / 180); turnCut(B.u, (+arg.turn[1] || 0) * Math.PI / 180); }
      else if (arg.turn.axis) turnCut(arg.turn.axis, (+arg.turn.deg || 0) * Math.PI / 180);
    }
    if (arg.flip) { c.n = neg(c.n); c.offset = -c.offset; }
    if (arg.steer != null) c.steer = !!arg.steer;
    if (p) fitOffset(c.offset);
    // laid on a face and only flipped (or nothing more): a stop is how far the cut sits from the face, as a click shows it
    if (laid && c.face && p) c.face.moved = c.stop ? Math.round(cutDepth() * 100) / 100 : 0;
    if ((arg.push || arg.depth != null) && p) c.stop = 0;          // what is reported is how short the asked move stopped
    if (arg.push && p) pushCut((+arg.push || 0) * inSign());     // push adds to the depth: into the material for a face cut
    if (arg.depth != null && p) { var dn = setDepth(+arg.depth); if (dn) note = dn; }
    if (c.stop && !note) note = laid && c.face && c.face.moved && !arg.push && arg.depth == null && !arg.turn ? movedWords(c.face.moved) : stopWords(c.stop);
    syncCut(); syncShown(); redraw();
    var st = cutState(); if (note) st.note = note; return st;
  }
  function movedWords(mm) { return 'Moved ' + fmt(Math.abs(mm)) + ' mm ' + (mm > 0 ? 'into the part' : 'out from the face') + ' so some of the part stays.'; }
  /* How far the cut is from where it was laid, as the readout shows it: into the material for a face cut (the laid
     normal looks out of it), along the laid normal for the others. And setting it by typing. */
  function cutDepth() {
    var c = S.cut, p = part(); if (!p || !c.baseN) return c.offset;
    var d = dot(sub(cutAnchor(), c.basePt), c.baseN);
    return c.face ? -d : d;
  }
  function cutTurned() { var c = S.cut; if (!c.baseN) return 0; return Math.acos(clamp(Math.abs(dot(c.n, c.baseN)), -1, 1)) * 180 / Math.PI; }
  function setDepth(mm) {
    var c = S.cut, p = part(); if (!p || !isFinite(mm)) return 'Type a number of millimetres.';
    var want = c.face ? -mm : mm, now = dot(sub(cutAnchor(), c.basePt), c.baseN), k = dot(c.n, c.baseN);
    if (Math.abs(k) < 0.2) return 'The cut is turned too far from where it was laid to set that distance.';
    var s = fitOffset(c.offset + (want - now) / k);
    return s > 1e-6 ? stopWords(s * Math.abs(k)) : null;
  }
  function cutState() {
    var c = S.cut, p = part();
    var o = { on: c.on, picking: !!c.picking, normal: c.n.map(function (x) { return Math.round(x * 1e5) / 1e5; }), offset: Math.round(c.offset * 1000) / 1000, axis: c.axis,
      words: dirText(c.n), steer: !!c.steer };
    if (p) o.point = round(cutAnchor(), 3);
    if (p && c.on) { o.depth = Math.round(cutDepth() * 1000) / 1000; o.turned_deg = Math.round(cutTurned() * 100) / 100; }
    if (c.face) o.face = Object.assign({}, c.face);
    if (c.on && c.stop > 1e-6) o.stopped_mm = Math.round(c.stop * 1000) / 1000;     // the last move stopped this short (Part C rule)
    return o;
  }
  var CUT_NAMES = { x: 'X', y: 'Y', z: 'Z', pull: 'along the pull', across: 'across the pull', view: 'as you look', face: 'parallel to the face' };
  function syncCut() {
    var c = S.cut, p = part(), show = c.on || c.picking;
    $('btn-cut').classList.toggle('on', show); $('cut').hidden = !show; document.body.classList.toggle('cutting', c.on);
    document.body.classList.toggle('picking', !!c.picking);
    Array.prototype.forEach.call($('cut-axes').querySelectorAll('button'), function (b) { b.classList.toggle('on', b.dataset.axis === 'pick' ? !!c.picking : c.on && !c.picking && b.dataset.axis === c.axis); });
    var read = $('cut-read'), dist = $('cut-dist-l'), inp = $('cut-dist');
    if (c.picking) { read.textContent = c.on ? 'Click a face to move the cut there' : 'Click a face to cut on it'; dist.hidden = true; $('cut-flip').hidden = !c.on; }
    else if (c.on && p) {
      var tw = cutTurned();
      read.textContent = (c.face ? 'On a face of ' + c.face.name : 'Faces ' + dirText(c.n)) + (c.face && tw >= 0.05 ? ' · turned ' + fmt(tw) + '°' : '');
      dist.hidden = false; $('cut-flip').hidden = false;
      if (document.activeElement !== inp) {               // a face cut reads "12 mm in" or "12 mm out", never a minus "in"
        var dd = cutDepth(), out = c.face && dd < -0.005;
        $('cut-unit').textContent = c.face ? (out ? 'mm out' : 'mm in') : 'mm';
        inp.value = fmt(c.face ? Math.abs(dd) : dd);
      }
    }
    canvas.style.cursor = c.picking ? 'crosshair' : S.nav === 'zoom' ? 'ns-resize' : '';
  }
  $('btn-cut').addEventListener('click', function () {
    if (S.cut.on || S.cut.picking) { section(false); say('Section off.'); }
    else { section({ pick: true }); say('Section: click a face to cut on it.'); }
  });
  $('cut-axes').addEventListener('click', function (ev) {
    var a = ev.target.closest && ev.target.closest('button'); a = a && a.dataset.axis; if (!a) return;
    if (a === 'pick') { if (S.cut.picking && S.cut.on) { S.cut.picking = false; setFaceLit(null); syncCut(); redraw(); } else section({ pick: true }); return; }
    var st = section({ normal: a });
    say(st.note || 'Cut ' + (CUT_NAMES[a] || a) + '.');
    if (st.note) { var n = $('cut-read'); n.textContent = st.note; }
  });
  $('cut-flip').addEventListener('click', function () { var st = section({ flip: true }); if (st.note) { say(st.note); $('cut-read').textContent = st.note; } });
  $('cut-dist').addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') {                         // the number is read with the word beside it: 5 "mm out" is 5 mm out of the face
      var v = parseFloat(String(ev.target.value).replace(',', '.').replace('−', '-'));
      if (S.cut.face && $('cut-unit').textContent === 'mm out') v = -v;
      S.cut.stop = 0; var n = setDepth(v); ev.target.blur(); syncCut(); redraw(); if (n) $('cut-read').textContent = n; ev.preventDefault(); }
    else if (ev.key === 'Escape') { ev.target.blur(); syncCut(); ev.preventDefault(); }
    ev.stopPropagation();
  });
  $('cut-dist').addEventListener('blur', function () { syncCut(); });

  /* The handle on the model while the section is on: a ring lying in the plane (drag it to turn the plane) and a knob
     with an arrow along the normal (drag it to push the plane through). It sits at the cut's own point; when that is
     off screen or under a panel, at the nearest point of the plane that shows. Its size is fixed on screen, so it is
     as easy to catch zoomed in as zoomed out. Positions are kept for hit tests. */
  var tagBoxes = [], cutWordsBox = null, cutHot = null, cutLeft = null, HANDLE = { ring: 62, arrow: 56, knob: 7, hitKnob: 15, hitArrow: 10, hitRing: 9, margin: 48 };
  function handleAnchor(C) {
    var A = cutAnchor(), s = toScreen(C, A), m = HANDLE.margin, lo = [inset.l + m, inset.t + m], hi = [C.W - inset.r - m, C.H - inset.b - m];
    var cr = canvas.getBoundingClientRect(), panels = [];
    ['issues', 'cut'].forEach(function (id) { var e = $(id); if (!e || e.hidden || !e.offsetParent) return; var r = e.getBoundingClientRect(); if (r.width) panels.push([r.left - cr.left - m, r.top - cr.top - m, r.right - cr.left + m, r.bottom - cr.top + m]); });
    function free(x, y) { return x >= lo[0] && x <= hi[0] && y >= lo[1] && y <= hi[1] && !panels.some(function (r) { return x > r[0] && x < r[2] && y > r[1] && y < r[3]; }); }
    if (free(s[0], s[1])) return A;
    var tx = clamp(s[0], lo[0], hi[0]), ty = clamp(s[1], lo[1], hi[1]);
    if (!free(tx, ty)) {                  // under a panel: the nearest spot beside it
      var best = null; panels.forEach(function (r) { [[r[0], ty], [r[2], ty], [tx, r[1]], [tx, r[3]]].forEach(function (q) { if (free(q[0], q[1])) { var d = Math.hypot(q[0] - tx, q[1] - ty); if (!best || d < best.d) best = { d: d, q: q }; } }); });
      if (best) { tx = best.q[0]; ty = best.q[1]; }
    }
    var n = S.cut.n, ray = rayAt(C, tx, ty), dn = dot(n, ray.d);
    if (Math.abs(dn) > 0.08) return add(ray.o, ray.d, dot(n, sub(A, ray.o)) / dn);
    var mmpp = 2 * C.hh / C.H, w = unit(cross(n, C.eye)), mv = add(scaleV(C.right, (tx - s[0]) * mmpp), C.up, -(ty - s[1]) * mmpp);
    return add(A, w, dot(mv, w));
  }
  function scaleV(a, k) { return [a[0] * k, a[1] * k, a[2] * k]; }
  function drawCutHandle(C, p) {
    cutHot = null;
    if (!S.cut.on || !p) return;
    var c = S.cut, A = handleAnchor(C), n = c.n, u = unit(cross(n, Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u);
    var k = C.H / (2 * C.hh), R = HANDLE.ring / k, ring = [];
    for (var i = 0; i <= 64; i++) { var t = i / 64 * 2 * Math.PI; ring.push(toScreen(C, add(add(A, u, Math.cos(t) * R), v, Math.sin(t) * R))); }
    var a = toScreen(C, A), tip = screenStep(C, a, scaleV(n, inSign()), HANDLE.arrow), g = svgEl('g', { 'class': 'cut-handle' });
    var hot = S.cutDragging || cutHover, rd = 'M' + ring.map(function (q) { return q[0].toFixed(1) + ' ' + q[1].toFixed(1); }).join('L') + 'Z';
    g.appendChild(svgEl('path', { d: rd, fill: '#2f6bff', 'fill-opacity': 0.04, stroke: '#ffffff', 'stroke-width': hot === 'cutTurn' ? 5 : 4, opacity: 0.7 }));
    g.appendChild(svgEl('path', { d: rd, fill: 'none', stroke: '#2f6bff', 'stroke-width': hot === 'cutTurn' ? 2.6 : 1.6, 'stroke-opacity': hot === 'cutTurn' ? 0.95 : 0.7 }));
    var long = Math.hypot(tip[0] - a[0], tip[1] - a[1]) > 12;
    if (long) arrow(g, [a, tip], hot === 'cutPush' ? '#1f4fd1' : '#2f6bff', null);
    g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: hot === 'cutPush' ? HANDLE.knob + 1.5 : HANDLE.knob, fill: '#ffffff', stroke: '#2f6bff', 'stroke-width': 2.2 }));
    g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: 2, fill: '#2f6bff' }));
    var words = [], dd = cutDepth(), laidHere = c.face && cutTurned() < 0.05 && Math.abs(dd - (c.face.moved || 0)) < 0.005;
    // a small tag by the knob: how far, how turned, how it was laid, and whether the Part C rule stopped it
    if (S.cutDragging === 'cutPush') words.push(c.face ? fmt(Math.abs(dd)) + (dd < -0.005 ? ' mm out' : ' mm in') : signed(dd) + ' mm');
    else if (S.cutDragging === 'cutTurn') words.push('turned ' + fmt(cutTurned()) + '°');
    if (!S.cutDragging && laidHere && !c.face.flat) words.push('Curved face: the cut touches it where you clicked');
    if (c.stop > 1e-6) words.push(laidHere && c.face.moved ? 'Moved ' + fmt(Math.abs(c.face.moved)) + ' mm so some of the part stays' : 'Stopped here so some of the part still shows');
    if (words.length) {                                  // placed clear of the name tags and the pins, beside the knob
      var tw = Math.max.apply(null, words.map(function (w) { return textW(w) * 1.06; })) + 6, th = words.length * 15 + 4;
      var tries = [[14, 12], [14, -12 - th], [-14 - tw, 12], [-14 - tw, -12 - th], [24, 30], [-24 - tw, 30], [24, -30 - th], [-24 - tw, -30 - th]], box = null;
      for (var ti = 0; ti < tries.length && !box; ti++) {
        var r = { x: a[0] + tries[ti][0], y: a[1] + tries[ti][1], w: tw, h: th };
        if (r.x < inset.l + 2 || r.x + tw > C.W - 4 || r.y < 4 || r.y + th > C.H - inset.b) continue;
        if (!tagBoxes.some(function (o) { return r.x < o.x + o.w + 3 && o.x < r.x + r.w + 3 && r.y < o.y + o.h + 3 && o.y < r.y + r.h + 3; })) box = r;
      }
      if (!box) box = { x: a[0] + 14, y: a[1] + 12, w: tw, h: th, clash: true };
      words.forEach(function (w, j) {
        g.appendChild(svgEl('text', { x: box.x + 3, y: box.y + 14 + j * 15, fill: '#1f2933', stroke: '#ffffff', 'stroke-width': 3.5, 'paint-order': 'stroke',
          'font-family': FONT, 'font-size': 11.5, 'font-weight': 600 }, w));
      });
      cutWordsBox = { x: box.x, y: box.y, w: box.w, h: box.h, words: words, clash: !!box.clash };
    } else cutWordsBox = null;
    overlay.appendChild(g);
    cutHot = { a: a, A: A, tip: long ? tip : null, ring: ring, n: n, pxPerMm: k };
  }
  function signed(x) { return (x > 0.005 ? '+' : x < -0.005 ? '−' : '') + fmt(Math.abs(x)); }
  function segDist(px, py, a, b) {
    var dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy, t = l2 ? clamp(((px - a[0]) * dx + (py - a[1]) * dy) / l2, 0, 1) : 0;
    return Math.hypot(px - a[0] - dx * t, py - a[1] - dy * t);
  }
  /* What of the handle is under the mouse: 'cutPush' (knob or arrow), 'cutTurn' (the ring), or null. */
  function cutHit(x, y) {
    var h = cutHot; if (!h) return null;
    if (Math.hypot(x - h.a[0], y - h.a[1]) < HANDLE.hitKnob || (h.tip && segDist(x, y, h.a, h.tip) < HANDLE.hitArrow)) return 'cutPush';
    for (var i = 0; i + 1 < h.ring.length; i++) if (segDist(x, y, h.ring[i], h.ring[i + 1]) < HANDLE.hitRing) return 'cutTurn';
    return null;
  }
  var cutHover = null, grab = null;
  /* A press on the handle: the cut's point moves to where the handle shows, so a turn turns about what he sees. */
  function cutGrab() { var c = S.cut; if (cutHot) c.at = cutHot.A.slice(); grab = { off: c.offset, n: c.n.slice(), sign: inSign() }; }
  /* A drag on the handle, in pixels from the press (tx, ty) and since the last move (dx, dy). Push: the cut follows the
     cursor one to one along the arrow as it shows on screen (up and down when the arrow points at the eye). Turn: like
     rolling a ball under the hand, about the screen's up and right axes, about the handle. */
  function cutDrag(mode, dx, dy, tx, ty) {
    var B = basis(cam.yaw, cam.pitch), c = S.cut;
    if (mode === 'cutPush') {
      if (!grab) cutGrab();
      var k = canvas.clientHeight / (2 * cam.halfH), sg = grab.sign, sx = dot(grab.n, B.r) * sg, sy = -dot(grab.n, B.u) * sg, L = Math.hypot(sx, sy);
      var mm = L > 0.2 ? (tx * sx + ty * sy) / L / (L * k) : -ty / k;
      c.stop = 0; fitOffset(grab.off + mm * sg);
    } else {
      turnCut(B.u, dx * 0.0065); turnCut(B.r, dy * 0.0065);
    }
    syncCut(); redraw();
  }

  /* Where the plane meets each body's skin: segments, in the model's own place (the body's travel included). Kept per
     body by plane and place, so turning the view costs nothing; moving the plane works them out again. */
  var cutCache = new Map();
  function cutSegments(it, clip) {
    var m = it.mesh, o = it.off, n = clip.n, d = clip.d - dot(n, o);
    var key = m.key + '|' + n.join(',') + '|' + d.toFixed(6);
    var hit = cutCache.get(it.body); if (hit && hit.key === key) return hit;
    var res = { key: key, segs: [], off: o.slice() };
    var dlo = dot(n, m.lo), dhi = dot(n, m.hi), mn = Infinity, mx = -Infinity;
    for (var i = 0; i < 8; i++) { var q = dot(n, [i & 1 ? m.hi[0] : m.lo[0], i & 2 ? m.hi[1] : m.lo[1], i & 4 ? m.hi[2] : m.lo[2]]); mn = Math.min(mn, q); mx = Math.max(mx, q); }
    if (d >= mn && d <= mx) {
      var T = m.tri, out = res.segs, nx = n[0], ny = n[1], nz = n[2];
      for (var t = 0, p9 = 0; t < m.nT; t++, p9 += 9) {
        var s0 = T[p9] * nx + T[p9 + 1] * ny + T[p9 + 2] * nz - d, s1 = T[p9 + 3] * nx + T[p9 + 4] * ny + T[p9 + 5] * nz - d, s2 = T[p9 + 6] * nx + T[p9 + 7] * ny + T[p9 + 8] * nz - d;
        if ((s0 > 0 && s1 > 0 && s2 > 0) || (s0 < 0 && s1 < 0 && s2 < 0)) continue;
        var pts = [], ss = [s0, s1, s2];
        for (var k = 0; k < 3; k++) {
          var a = k, b = (k + 1) % 3, sa = ss[a], sb = ss[b];
          if ((sa > 0) === (sb > 0)) continue;
          var f = sa / (sa - sb), pa = p9 + a * 3, pb = p9 + b * 3;
          pts.push(T[pa] + (T[pb] - T[pa]) * f + o[0], T[pa + 1] + (T[pb + 1] - T[pa + 1]) * f + o[1], T[pa + 2] + (T[pb + 2] - T[pa + 2]) * f + o[2]);
        }
        if (pts.length >= 6) out.push(pts[0], pts[1], pts[2], pts[3], pts[4], pts[5]);
      }
    }
    cutCache.set(it.body, res);
    if (cutCache.size > 200) cutCache.delete(cutCache.keys().next().value);
    return res;
  }
  /* Every solid body's outline on the cut, packed for the edge program (13 numbers a segment). */
  function cutLines(items, clip) {
    var t0 = performance.now(), all = [], total = 0;
    items.forEach(function (it) {
      if (it.alpha < 0.999 || it.role === 'ghost' || it.preview) return;
      var r = cutSegments(it, clip); if (r.segs.length) { all.push(r.segs); total += r.segs.length / 6; }
    });
    var buf = new Float32Array(total * 13), j = 0;
    all.forEach(function (s) {
      for (var i = 0; i < s.length; i += 6, j += 13) {
        buf[j] = s[i]; buf[j + 1] = s[i + 1]; buf[j + 2] = s[i + 2]; buf[j + 3] = s[i + 3]; buf[j + 4] = s[i + 4]; buf[j + 5] = s[i + 5];
        buf[j + 12] = 1;
      }
    });
    S.cutMs = Math.round((performance.now() - t0) * 100) / 100; S.cutSegs = total;
    return buf;
  }

  /* Wall thickness on a cut face, in the plane: the largest circle that fits inside that body's cut and still covers
     the point under the mouse (the "local thickness" of a drawing). A wall w thick reads w anywhere along it; a corner
     reads what really fits there. Worked out from the body's own outline segments, so it is as exact as the mesh. */
  function thicknessAt(it, clip, P) {
    var r = cutSegments(it, clip), s = r.segs, n = s.length / 6; if (!n) return null;
    var u = clip.u, v = clip.v, xs = new Float64Array(n * 4), lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
    for (var i = 0; i < n; i++) {
      for (var k = 0; k < 2; k++) {
        var q = [s[i * 6 + k * 3] - P[0], s[i * 6 + k * 3 + 1] - P[1], s[i * 6 + k * 3 + 2] - P[2]], x = dot(q, u), y = dot(q, v);
        xs[i * 4 + k * 2] = x; xs[i * 4 + k * 2 + 1] = y;
        lo[0] = Math.min(lo[0], x); lo[1] = Math.min(lo[1], y); hi[0] = Math.max(hi[0], x); hi[1] = Math.max(hi[1], y);
      }
    }
    function D(cx, cy) {
      var best = Infinity;
      for (var i = 0; i < n; i++) {
        var ax = xs[i * 4], ay = xs[i * 4 + 1], dx = xs[i * 4 + 2] - ax, dy = xs[i * 4 + 3] - ay, l2 = dx * dx + dy * dy;
        var t = l2 > 0 ? ((cx - ax) * dx + (cy - ay) * dy) / l2 : 0; t = t < 0 ? 0 : t > 1 ? 1 : t;
        var ex = cx - ax - dx * t, ey = cy - ay - dy * t, d2 = ex * ex + ey * ey; if (d2 < best) best = d2;
      }
      return Math.sqrt(best);
    }
    var d0 = D(0, 0), best = d0, bx = 0, by = 0, span = Math.max(hi[0] - lo[0], hi[1] - lo[1]);
    if (d0 < 1e-6) return null;
    var h = Math.max(d0 / 3, span / 400), Rmax = Math.min(span, d0 * 40);
    for (var a = 0; a < 32; a++) {
      var ca = Math.cos(a * Math.PI / 16), sa = Math.sin(a * Math.PI / 16);
      for (var rr = h; rr <= Rmax; rr += h) {
        var dd = D(ca * rr, sa * rr);
        if (dd < rr - h) break;                                  // past the far wall: the circle can no longer cover P
        if (dd >= rr && dd > best) { best = dd; bx = ca * rr; by = sa * rr; }
      }
    }
    for (var st = h / 2; st > h / 64; st /= 2) {                // settle it: small steps while a step helps
      var moved = true;
      while (moved) {
        moved = false;
        for (var k2 = 0; k2 < 8; k2++) {
          var cx = bx + Math.cos(k2 * Math.PI / 4) * st, cy = by + Math.sin(k2 * Math.PI / 4) * st, d3 = D(cx, cy);
          if (d3 > best + 1e-9 && d3 >= Math.hypot(cx, cy)) { best = d3; bx = cx; by = cy; moved = true; }
        }
      }
    }
    return { mm: best * 2, center: add(add(P, u, bx), v, by), r: best, u: u, v: v, body: it.body, at: P.slice() };
  }
  function drawThickness(C) {
    var t = S.thick; if (!t || !S.cut.on) return;
    var g = svgEl('g', { 'class': 'thick' }), pts = [];
    for (var i = 0; i <= 48; i++) { var a = i / 48 * 2 * Math.PI; pts.push(toScreen(C, add(add(t.center, t.u, Math.cos(a) * t.r), t.v, Math.sin(a) * t.r))); }
    var d = 'M' + pts.map(function (q) { return q[0].toFixed(1) + ' ' + q[1].toFixed(1); }).join('L') + 'Z';
    g.appendChild(svgEl('path', { d: d, fill: 'none', stroke: '#ffffff', 'stroke-width': 3.2, opacity: 0.85 }));
    g.appendChild(svgEl('path', { d: d, fill: 'none', stroke: '#1f2933', 'stroke-width': 1.3 }));
    overlay.appendChild(g);
  }

  // ---------------------------------------------------------------- what is on screen
  function sceneItems() {
    var p = part(), items = []; if (!p) return items;
    var lit = S.hover || S.selected;
    // one component at a time, unless All parts is on: then every other part sits where it is in the file, quieter,
    // with its tooling closed round it as faint glass. A click on one makes it current.
    if (partHidden(p)) return items;
    if (S.allParts) S.parts.forEach(function (o, oi) {
      if (oi === S.cur || !o.mesh) return;
      items.push({ mesh: o.mesh, off: [0, 0, 0], color: o.ghostColor || o.color, alpha: 1, role: 'ghost', body: o, lit: lit === o, partIndex: oi });
      o.pieces.forEach(function (q) { if (q.mesh) items.push({ mesh: q.mesh, off: [0, 0, 0], color: q.color, alpha: 0, role: 'ghost', body: o, lit: false, partIndex: oi, ghostTool: true }); });
    });
    items.push({ mesh: p.mesh, off: [0, 0, 0], color: p.color, alpha: 1, role: 'part', body: p, lit: lit === p });
    /* Caught steel is not a red body: the stripes on the part say where it is held. The lump itself is faint glass,
       a little stronger when its issue is lit, and solid only on a section cut. */
    if (S.issues || (S.prev && S.prev.agent)) p.caught.forEach(function (c) {
      if (bodyHidden(p, c)) return;
      if (!S.issues && !(S.prev && S.prev.c === c)) return;       // Issues off: only a way the agent is showing
      var on = lit === c || (S.prev && S.prev.c === c);
      items.push({ mesh: c.mesh, off: [0, 0, 0], color: c.color, alpha: S.cut.on ? 1 : on ? 0.28 : 0.08, role: 'caught', body: c, lit: false, issueLit: on, ways: c.ways.length > 0 });
    });
    if (S.prev && S.prev.k != null) {          // the ghost of the lump going out one proved way, in the way-out colour
      var pv = S.prev, ph = pv.k, fade = 1 - smooth(0.78, 1, ph), go = smooth(0, 0.62, ph);
      if (!bodyHidden(p, pv.c) && fade > 0.01) items.push({ mesh: pv.c.mesh, off: previewOffset(p, pv.c, pv.w, go), color: hex(WAY_HEX), alpha: 0.5 * fade, role: 'piece', body: { name: 'preview', moves: [] }, lit: false, preview: true, u: 1 });
    }
    p.pieces.forEach(function (q, i) {
      if (bodyHidden(p, q)) return;
      var u = pieceU(p, i, S.opening);
      items.push({ mesh: q.mesh, off: offsetAt(q, u), color: q.color, alpha: solidness(q, u), role: 'piece', body: q, lit: lit === q, u: u });
    });
    return items;
  }
  function clipPlane() {
    var c = S.cut, p = part(); if (!c.on || !p) return null;
    if (c.extFor !== p.mesh.key + c.n.join(',')) { c.ext = cutExtent(c.n); c.extFor = p.mesh.key + c.n.join(','); }
    c.offset = clamp(c.offset, c.ext[0], c.ext[1]);           // a part switch or a rebuild never leaves the whole part cut away
    var n = c.n, d = dot(n, p.center) + c.offset + 0.0137;     // never exactly on a flat face
    var u = unit(cross(n, Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u);
    return { n: n, d: d, u: u, v: v, h: unit(add(u, v)), hatchStep: Math.max(0.5, p.envR / 70) };
  }

  // ---------------------------------------------------------------- drawing
  var dirty = true, raf = 0, timer = 0, dpr = 1;
  function redraw() { dirty = true; schedule(); }
  function schedule() {
    if (raf || timer) return;
    raf = requestAnimationFrame(tick);
    timer = setTimeout(tick, 40);       // a hidden pane gets no animation frames
  }
  function tick() {
    if (raf) cancelAnimationFrame(raf); if (timer) clearTimeout(timer); raf = 0; timer = 0;
    frame(performance.now());
  }
  /* Draw now, finishing any glide or camera move: used before answering the app. */
  function drawNow() { if (raf) cancelAnimationFrame(raf); if (timer) clearTimeout(timer); raf = 0; timer = 0; dirty = true; frame(performance.now(), true); }
  function frame(now, sync) {
    var moving = false;
    if (stepTween(now, sync)) moving = true;
    if (S.glide) {
      var g = S.glide, k = sync ? 1 : clamp((now - g.t0) / g.ms, 0, 1);
      setOpening(g.a + (g.b - g.a) * ease(k)); if (k >= 1) S.glide = null; moving = true;
    } else if (S.playing && !sync) {
      var pp = part(), n = Math.max(1, nSeg(pp)), dt = Math.min(0.1, (now - S.playT) / 1000); S.playT = now;
      setOpening(S.opening + dt / (n * 1.6)); if (S.opening >= 1) S.playing = false; moving = true;
    }
    if (S.prev && S.prev.hold == null) {
      var cyc = (now - S.prev.t0) / PREV_CYCLE;
      if (cyc >= (S.prev.cycles || PREV_CYCLES)) { S.prev = null; dirty = true; } else { S.prev.k = cyc % 1; moving = true; }
    }
    if (now - S.turnedAt < 700) moving = true;        // the globe fades back after a turn
    if (!dirty && !moving) return;
    dirty = false;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    R.resize(dpr);
    var W = canvas.clientWidth, H = canvas.clientHeight, p = part();
    if (!W || !H) return;
    if (!p) { R.draw({ cam: camera(W, H), items: [], clip: null, theme: THEME, grid: null }); overlay.textContent = ''; syncTimeline(); return; }
    var C = camera(W, H), clip = clipPlane(), items = sceneItems();
    var step = Math.pow(10, Math.round(Math.log10(Math.max(p.fullR, 1) / 12)));
    var floor = p.floor, shadows = [];
    items.forEach(function (it) { if (it.role === 'ghost' && !it.ghostTool) floor = Math.min(floor, it.mesh.lo[2]); });
    floor -= p.envR * 0.004;
    items.forEach(function (it) {
      if (it.role === 'ghost' && !it.ghostTool) shadows.push({ lo: it.mesh.lo, hi: it.mesh.hi, z: floor, blur: Math.max(1, (it.mesh.hi[0] - it.mesh.lo[0] + it.mesh.hi[1] - it.mesh.lo[1]) * 0.5 * THEME.blur), k: 0.55 });
    });
    if (!partHidden(p)) shadows.push({ lo: p.closedLo, hi: p.closedHi, z: floor, blur: Math.max(1, (p.closedHi[0] - p.closedLo[0] + p.closedHi[1] - p.closedLo[1]) * 0.5 * THEME.blur) });
    var scene = {
      cam: { vp: C.vp, eye: C.eye, right: C.right, up: C.up, pxW: canvas.width, pxH: canvas.height, dpr: dpr, biasNdc: (2 * cam.halfH / H) * 2.0 / C.D },
      items: items, clip: clip, theme: THEME, xray: true, shadows: C.eye[2] > 0.02 ? shadows : [],
      grid: { z: floor, center: [p.fullC[0], p.fullC[1], 0], size: p.fullR * 3.2, step: step }
    };
    if (clip) { scene.capCenter = add(p.center, clip.n, clip.d - dot(clip.n, p.center)); scene.capSize = S.sceneR * 4 + p.envR * 4; scene.cutLines = cutLines(items, clip); }
    syncForms(p); scene.formColor = S.formColor;
    var tg0 = performance.now(); R.draw(scene); S.glMs = Math.round((performance.now() - tg0) * 100) / 100;
    drawAxes(C); drawOverlay(C, scene.items); syncTimeline(); drawTag(C, scene.items); syncIssueLit(); syncShown();
    if (moving || cam.tween || S.playing || S.glide) schedule();
  }

  // ---------------------------------------------------------------- axes marker
  var axesCv = $('axes'), axesHot = [];
  function drawAxes(C) {
    var s = Math.min(window.devicePixelRatio || 1, 2), n = 84;
    if (axesCv.width !== n * s) { axesCv.width = n * s; axesCv.height = n * s; }
    var g = axesCv.getContext('2d'); g.setTransform(s, 0, 0, s, 0, 0); g.clearRect(0, 0, n, n);
    var c = n / 2, L = 26, list = [], cols = ['#e5534b', '#3fa34d', '#2f6bff'];
    for (var k = 0; k < 3; k++) for (var sg = 1; sg >= -1; sg -= 2) { var a = [0, 0, 0]; a[k] = sg; list.push({ k: k, sg: sg, x: c + dot(a, C.right) * L, y: c - dot(a, C.up) * L, z: dot(a, C.eye), axis: a }); }
    list.sort(function (p, q) { return p.z - q.z; });
    axesHot = list;
    g.font = '700 9.5px system-ui, "Segoe UI", sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineCap = 'round';
    list.forEach(function (p) {
      if (p.sg > 0) {
        g.strokeStyle = cols[p.k]; g.globalAlpha = 0.65 + 0.35 * smooth(-1, 0.4, p.z); g.lineWidth = 2;
        g.beginPath(); g.moveTo(c, c); g.lineTo(p.x, p.y); g.stroke();
        g.fillStyle = cols[p.k]; g.beginPath(); g.arc(p.x, p.y, 7.5, 0, 7); g.fill();
        g.fillStyle = '#fff'; g.fillText('XYZ'[p.k], p.x, p.y + 0.5);
      } else {
        g.globalAlpha = 0.55 + 0.25 * smooth(-1, 0.4, p.z); g.fillStyle = '#fff'; g.strokeStyle = cols[p.k]; g.lineWidth = 1.4;
        g.beginPath(); g.arc(p.x, p.y, 4.5, 0, 7); g.fill(); g.stroke();
      }
      g.globalAlpha = 1;
    });
  }
  axesCv.addEventListener('click', function (ev) {
    var r = axesCv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    for (var i = axesHot.length - 1; i >= 0; i--) { var p = axesHot[i]; if (Math.hypot(p.x - x, p.y - y) < 9) { lookFrom(p.axis, 380); return; } }
  });

  // ---------------------------------------------------------------- drawn over the model: marks, ways out, name tags
  var FONT = 'system-ui, Segoe UI, sans-serif';
  function svgEl(tag, attrs, text) { var e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (text) e.textContent = text; return e; }
  function arrow(g, pts, col, label) {
    var d = 'M' + pts.map(function (q) { return q[0].toFixed(1) + ' ' + q[1].toFixed(1); }).join('L');
    var a = pts[pts.length - 2], b = pts[pts.length - 1], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l;
    d += 'M' + (b[0] - ux * 9 - uy * 5) + ' ' + (b[1] - uy * 9 + ux * 5) + 'L' + b[0] + ' ' + b[1] + 'L' + (b[0] - ux * 9 + uy * 5) + ' ' + (b[1] - uy * 9 - ux * 5);
    g.appendChild(svgEl('path', { d: d, fill: 'none', stroke: '#ffffff', 'stroke-width': 5, opacity: 0.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    g.appendChild(svgEl('path', { d: d, fill: 'none', stroke: col, 'stroke-width': 2.2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    if (label) g.appendChild(svgEl('text', { x: b[0] + ux * 6 + 3, y: b[1] + uy * 6 + 4, fill: col, stroke: '#ffffff', 'stroke-width': 3.5, 'paint-order': 'stroke',
      'font-family': FONT, 'font-size': 11, 'font-weight': 600 }, label));
  }
  /* A direction on screen, from a point: a fixed length, shorter when it points at or away from the eye. */
  function screenStep(C, from, dir, len) {
    var dx = dot(dir, C.right), dy = -dot(dir, C.up);
    return [from[0] + dx * len, from[1] + dy * len];
  }
  var measureCtx = document.createElement('canvas').getContext('2d');
  function textW(s) { measureCtx.font = '600 11px ' + FONT; return measureCtx.measureText(s).width; }
  /* A point of each piece the eye can see, for its tag: the middle if it shows, else one of a few points spread over
     its skin. Solid steel in front (the cavity round a lifter riding out inside it) hides a point; see-through steel,
     the part itself and steel cut away by the section do not. null: nothing of it shows. Worked out again only when the view, the
     timeline or the cut has changed, and at most every 150 ms while something moves. */
  var tagVis = { key: '', t: 0, map: new Map() };
  function tagAnchors(C, items) {
    var clip = clipPlane(), key = [cam.yaw, cam.pitch, cam.target.join(','), cam.halfH, S.opening, clip ? clip.n.join(',') + clip.d : '', S.hidden.size, items.length, S.version, S.cur].join('|');
    var now = performance.now();
    if (key === tagVis.key || (now - tagVis.t < 150 && tagVis.items === items.length && (S.cutDragging || cam.tween || S.glide || S.playing))) return tagVis.map;
    var map = new Map(), t0 = now, solid = items.filter(function (x) { return x.alpha >= 0.6 && x.role === 'piece' && !x.preview; });   // steel hides steel; the part does not hide its tags
    function firstHit(o, d) {                // nearest solid surface along the ray, and whose it is
      var best = { t: Infinity, it: null };
      solid.forEach(function (x) {
        var hs = x.mesh.hits(sub(o, x.off), d);
        for (var i = 0; i < hs.length; i++) {
          if (hs[i].t >= best.t) break;
          var w = add(o, d, hs[i].t);
          if (clip && dot(clip.n, w) - clip.d > 0) continue;        // cut away
          best = { t: hs[i].t, it: x }; break;
        }
      });
      return best;
    }
    items.forEach(function (it) {
      if (it.role !== 'piece' || it.preview) return;
      var m = it.mesh, tri = m.tri, tn = m.triNormal, cands = [add(center(m), it.off)], N = Math.min(m.nT, 8), found = null;
      for (var k = 0; k < N; k++) {
        var t = Math.floor((k + 0.5) * m.nT / N), o = t * 9;
        if (dot([tn[t * 3], tn[t * 3 + 1], tn[t * 3 + 2]], C.eye) <= 0.05) continue;       // faces away from the eye
        cands.push(add([(tri[o] + tri[o + 3] + tri[o + 6]) / 3, (tri[o + 1] + tri[o + 4] + tri[o + 7]) / 3, (tri[o + 2] + tri[o + 5] + tri[o + 8]) / 3], it.off));
      }
      for (var j = 0; j < cands.length && !found; j++) {
        var q = cands[j]; if (clip && dot(clip.n, q) - clip.d > 0) continue;          // that point is cut away
        var o2 = add(q, C.eye, C.D), h = firstHit(o2, neg(C.eye));
        if (h.it === it || (!h.it && j === 0)) found = j === 0 ? q : q;
        else if (h.it && j > 0 && h.t >= C.D - Math.max(0.02, m.diag * 1e-3)) found = q;      // the point itself is the first thing
      }
      map.set(it.body, found);
    });
    tagVis = { key: key, t: now, map: map, items: items.length, ms: Math.round((performance.now() - t0) * 10) / 10 };
    return map;
  }
  /* Name tags pinned to the pieces with a short leader. A tag that would overlap one already placed is left out. */
  function drawTags(C, items, g, spots) {
    var p = part(), W = C.W, H = C.H, placed = tagBoxes, list = [];     // the cut handle's words keep clear of these
    var lim = { l: inset.l + 2, r: W - 96, t: 6, b: H - inset.b };
    (spots || []).forEach(function (h) { placed.push({ x: h.x - h.r - 2, y: h.y - h.r - 2, w: h.r * 2 + 4, h: h.r * 2 + 4 }); });   // pins stay clear
    var vis = tagAnchors(C, items);
    items.forEach(function (it) {
      if (it.role === 'ghost' || it.role === 'caught' || it.preview) return;
      var b = it.body, k = it.role === 'part' ? 3 : it.role === 'caught' ? 1 : 2;
      if (b === S.selected || b === S.hover) k = 0;
      var text = it.role === 'part' ? p.name + (p.pull ? ' · pull ' + dirText(p.pull) : '') : it.role === 'caught' ? b.name + ' · ' + mm3(b.mm3) : b.name + ' · ' + movesText(b, ' → ') + (b.step != null ? ' · step ' + b.step : '');
      var anchor = it.role === 'part' ? p.center : vis.get(b);
      if (anchor === null && k) return;                 // hidden inside other steel: no tag (the bar and the timeline still name it)
      var at = toScreen(C, anchor || add(center(b.mesh), it.off));
      list.push({ k: k, text: text, at: at, col: it.role === 'part' ? [0.35, 0.38, 0.42] : it.color, guess: b.by === 'guess' });
    });
    list.sort(function (a, b) { return a.k - b.k; });
    list.forEach(function (t) {
      if (t.at[0] < lim.l || t.at[0] > W - 4 || t.at[1] < lim.t || t.at[1] > lim.b) return;
      var w = textW(t.text) + 24, h = 20, tries = [[16, -34], [-16 - w, -34], [16, 14], [-16 - w, 14], [22, -58], [-22 - w, -58]], spot = null;
      for (var i = 0; i < tries.length && !spot; i++) {
        var r = { x: t.at[0] + tries[i][0], y: t.at[1] + tries[i][1], w: w, h: h };
        if (r.x < lim.l || r.x + w > (r.y < 92 ? lim.r : W - 6) || r.y < lim.t || r.y + h > lim.b) continue;
        var hit = placed.some(function (o) { return r.x < o.x + o.w + 4 && o.x < r.x + r.w + 4 && r.y < o.y + o.h + 3 && o.y < r.y + r.h + 3; });
        if (!hit) spot = r;
      }
      if (!spot) return;
      placed.push(spot);
      var ex = spot.x < t.at[0] ? spot.x + spot.w - 6 : spot.x + 6, ey = spot.y < t.at[1] ? spot.y + spot.h : spot.y, col = css(t.col);
      var gg = svgEl('g', { 'class': 'tagpin' });
      gg.appendChild(svgEl('line', { x1: t.at[0], y1: t.at[1], x2: ex, y2: ey, stroke: '#1f2933', 'stroke-width': 1, opacity: 0.55 }));
      gg.appendChild(svgEl('circle', { cx: t.at[0], cy: t.at[1], r: 2.6, fill: col, stroke: '#ffffff', 'stroke-width': 1.2 }));
      gg.appendChild(svgEl('rect', { x: spot.x, y: spot.y, width: spot.w, height: h, rx: 10, fill: '#ffffff', 'fill-opacity': 0.95, stroke: col, 'stroke-width': 1.2,
        'stroke-dasharray': t.guess ? '3 2' : 'none' }));
      gg.appendChild(svgEl('circle', { cx: spot.x + 10, cy: spot.y + h / 2, r: 3.5, fill: col }));
      gg.appendChild(svgEl('text', { x: spot.x + 18, y: spot.y + 14, fill: '#1f2933', 'font-family': FONT, 'font-size': 11, 'font-weight': 600 }, t.text));
      g.appendChild(gg);
    });
  }
  /* The globe (a small hint of where the view turns): a few great circles round the part, centred on the point the
     view turns about. Very faint; a little stronger for a moment while the view turns. */
  function drawGlobe(C, p) {
    if (!p || !p.mesh) return;
    var m = p.mesh, R = Math.hypot(m.hi[0] - m.lo[0], m.hi[1] - m.lo[1], m.hi[2] - m.lo[2]) / 2 * 1.06, c = S.pivot || cam.target;
    var k = 1 - smooth(150, 700, performance.now() - S.turnedAt), front = 0.10 + 0.20 * k, back = 0.045 + 0.08 * k;
    var g = svgEl('g', { 'class': 'globe' }), s0 = toScreen(C, c), rpx = R / C.hh * C.H / 2;
    if (rpx < 12) return;
    g.appendChild(svgEl('circle', { cx: s0[0], cy: s0[1], r: rpx, fill: 'none', stroke: '#3a4a5c', 'stroke-width': 1, opacity: front }));
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach(function (n) {
      var u = unit(cross(n, Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u), fd = '', bd = '', lastF = null;
      for (var i = 0; i <= 72; i++) {
        var a = i / 72 * 2 * Math.PI, q = add(add(c, u, Math.cos(a) * R), v, Math.sin(a) * R), sc = toScreen(C, q), f = dot(sub(q, c), C.eye) >= 0;
        var pt = sc[0].toFixed(1) + ' ' + sc[1].toFixed(1);
        if (f) fd += (lastF === true ? 'L' : 'M') + pt; else bd += (lastF === false ? 'L' : 'M') + pt;
        lastF = f;
      }
      if (bd) g.appendChild(svgEl('path', { d: bd, fill: 'none', stroke: '#3a4a5c', 'stroke-width': 0.8, 'stroke-dasharray': '2 4', opacity: back }));
      if (fd) g.appendChild(svgEl('path', { d: fd, fill: 'none', stroke: '#3a4a5c', 'stroke-width': 0.9, opacity: front }));
    });
    g.appendChild(svgEl('circle', { cx: s0[0], cy: s0[1], r: 2, fill: '#3a4a5c', opacity: front + 0.05 }));
    overlay.appendChild(g);
  }
  /* A hollow arrow (option B) in the way-out colour, which belongs to no piece. */
  function wayArrow(g, pts, k, op) {
    var col = WAY_HEX, d = 'M' + pts.map(function (q) { return q[0].toFixed(1) + ' ' + q[1].toFixed(1); }).join('L'), a = pts[pts.length - 2], b = pts[pts.length - 1];
    var dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l, hl = 12 * k, hw = 7.5 * k, bx = b[0] - ux * hl, by = b[1] - uy * hl;
    var sh = d.replace(/L[^L]*$/, 'L' + bx.toFixed(1) + ' ' + by.toFixed(1));
    var gg = svgEl('g', { opacity: op });
    gg.appendChild(svgEl('path', { d: sh, fill: 'none', stroke: col, 'stroke-width': 6.5 * k, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    gg.appendChild(svgEl('path', { d: sh, fill: 'none', stroke: '#ffffff', 'stroke-width': 3.2 * k, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    gg.appendChild(svgEl('polygon', { points: b[0] + ',' + b[1] + ' ' + (bx - uy * hw) + ',' + (by + ux * hw) + ' ' + (bx + uy * hw) + ',' + (by - ux * hw), fill: '#ffffff', stroke: col, 'stroke-width': 2, 'stroke-linejoin': 'round' }));
    g.appendChild(gg);
  }
  /* For each issue: the proved way out as a hollow green arrow in the engine's own direction, and thin red lines along
     the pull to where the part holds it (option B). At rest: the best way, faint, and one line each way. The issue
     that is hovered or picked: every way with its words, and the lines from about thirty points. */
  function drawIssueLines(C, p) {
    if (!p || !p.pull || !p.caught.length || S.cut.on) return;
    var agent = S.prev && S.prev.agent ? S.prev : null;
    if (!S.issues && !agent) return;
    var lit = S.prev ? S.prev.c : S.hover || S.selected, g = svgEl('g', { 'class': 'issue-lines' });
    p.caught.forEach(function (c) {
      if (bodyHidden(p, c)) return;
      if (!S.issues && c !== agent.c) return;
      var on = lit === c, quiet = lit && !on, at = c.at || center(c.mesh), cs = toScreen(C, at), red = c.ways.length ? '#e5483f' : NONE_HEX;
      var sz = Math.max(c.mesh.hi[0] - c.mesh.lo[0], c.mesh.hi[1] - c.mesh.lo[1], c.mesh.hi[2] - c.mesh.lo[2]) / (C.hh * 2) * C.H, k = clamp(0.55 + sz / 120, 0.6, 1);
      var h = holds(p, c);
      h.dirs.forEach(function (x) {
        var rays = on ? x.rays : [x.rest];          // at rest: one line from the issue's own point
        rays.forEach(function (r) {
          var a = toScreen(C, r.from), z = toScreen(C, add(r.from, x.d, r.hit ? r.t : Math.min(r.t, p.envR * 0.8)));
          var op = on ? (r.hit ? 0.75 : 0.25) : quiet ? 0.08 : (r.hit ? 0.32 : 0.12);
          g.appendChild(svgEl('line', { x1: a[0], y1: a[1], x2: z[0], y2: z[1], stroke: red, 'stroke-width': on ? 1.2 : 1, opacity: op, 'stroke-dasharray': r.hit ? 'none' : '2 3' }));
          if (r.hit) {                   // where the part stops it: a short bar across the line
            var dx = z[0] - a[0], dy = z[1] - a[1], l = Math.hypot(dx, dy);
            if (l > 3) { var nx = -dy / l * 4, ny = dx / l * 4; g.appendChild(svgEl('line', { x1: z[0] - nx, y1: z[1] - ny, x2: z[0] + nx, y2: z[1] + ny, stroke: red, 'stroke-width': on ? 1.8 : 1.4, opacity: Math.min(1, op + 0.2), 'stroke-linecap': 'round' })); }
            else g.appendChild(svgEl('circle', { cx: z[0], cy: z[1], r: 1.8, fill: red, opacity: op }));
          }
        });
      });
      c.ways.forEach(function (w, i) {
        if (!S.ways && !(agent && agent.c === c && agent.w === w)) return;      // Ways off: no engine answer on screen, unless the agent shows one
        if (i && !on) return;
        var d = unit(w.dir), a1 = screenStep(C, cs, d, (w.kind === 'lifter' ? 26 : 58) * k), pts = [cs, a1];
        if (w.kind === 'lifter') pts.push(screenStep(C, a1, outDir(p, w), 44 * k));
        if (Math.hypot(pts[pts.length - 1][0] - cs[0], pts[pts.length - 1][1] - cs[1]) < 8) return;     // pointing at the eye
        wayArrow(g, pts, on ? 1 : 0.8, on ? (i ? 0.6 : 1) : quiet ? 0.15 : 0.55);
        if (on && S.ways) { var e2 = pts[pts.length - 1]; g.appendChild(svgEl('text', { x: e2[0] + 8, y: e2[1] + 4, fill: '#137a39', stroke: '#fff', 'stroke-width': 3.5, 'paint-order': 'stroke', 'font-family': FONT, 'font-size': 11, 'font-weight': 600 }, wayText(p, w) + (w.whole === false ? ' (part of it)' : ''))); }
      });
    });
    overlay.appendChild(g);
  }
  /* Each caught lump: a small numbered pin on the model (option C). Round and red when there is a way out to decide
     on, a dark square when there is none; a speck gets a small hollow pin so it is there but quiet. */
  /* Where each pin sits on screen: kept, so tags keep clear of the pins and a click or hover on a pin is one on its lump. */
  var pinHot = [];
  function pinSpots(C, p) {
    pinHot = [];
    if (!S.issues) return pinHot;
    p.caught.forEach(function (c) {
      if (bodyHidden(p, c)) return;
      var a = toScreen(C, c.at || center(c.mesh)), small = tiny(p, c);
      pinHot.push({ x: a[0], y: a[1], r: small ? 6.5 : 9.5, c: c, small: small });
    });
    return pinHot;
  }
  function pinAt(x, y) {
    for (var i = pinHot.length - 1; i >= 0; i--) { var h = pinHot[i]; if (Math.hypot(x - h.x, y - h.y) <= h.r + 3) return h.c; }
    return null;
  }
  function drawPins(C, p) {
    var lit = S.prev ? S.prev.c : S.hover || S.selected;
    pinHot.forEach(function (h) {
      var c = h.c, a = [h.x, h.y], no = !c.ways.length, small = h.small, on = lit === c;
      var r = h.r, col = no ? NONE_HEX : '#e5483f', g = svgEl('g', { 'class': 'ipin' });
      if (on) g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: r + 5, fill: 'none', stroke: col, 'stroke-width': 1.6, opacity: 0.45 }));
      var shape = no ? svgEl('rect', { x: a[0] - r, y: a[1] - r, width: r * 2, height: r * 2, rx: 3 }) : svgEl('circle', { cx: a[0], cy: a[1], r: r });
      shape.setAttribute('fill', small ? '#ffffff' : col); shape.setAttribute('stroke', small ? col : '#ffffff'); shape.setAttribute('stroke-width', small ? 1.6 : 1.8);
      g.appendChild(shape);
      g.appendChild(svgEl('text', { x: a[0], y: a[1] + (small ? 3.2 : 4), fill: small ? col : '#ffffff', 'text-anchor': 'middle', 'font-family': FONT,
        'font-size': small ? 9 : 11, 'font-weight': 700 }, String(issueNo(c))));
      overlay.appendChild(g);
    });
  }
  function drawOverlay(C, items) {
    overlay.textContent = '';
    var p = part();
    drawGlobe(C, p);
    drawIssueLines(C, p);
    drawThickness(C);
    var spots = pinSpots(C, p);
    tagBoxes = [];                                       // name tags and pins of this frame (drawTags fills it)
    if (!S.labels) spots.forEach(function (h) { tagBoxes.push({ x: h.x - h.r - 2, y: h.y - h.r - 2, w: h.r * 2 + 4, h: h.r * 2 + 4 }); });
    if (S.labels) { var tg = svgEl('g', { 'class': 'tags' }); drawTags(C, items, tg, spots); overlay.appendChild(tg); }
    p.marks.forEach(function (m) {
      var a = toScreen(C, m.point), nx = dot(m.normal, C.right), ny = -dot(m.normal, C.up), g = svgEl('g', { 'class': 'pin' });
      g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: 4.5, fill: 'none', stroke: '#1f2933', 'stroke-width': 1.6 })); g.appendChild(svgEl('circle', { 'class': 'dot', cx: a[0], cy: a[1], r: 1.5, fill: '#1f2933' }));
      var l = Math.hypot(nx, ny);
      if (l > 0.12) g.appendChild(svgEl('line', { stroke: '#1f2933', 'stroke-width': 1.6, 'stroke-linecap': 'round', x1: a[0] + nx / l * 4.5, y1: a[1] + ny / l * 4.5, x2: a[0] + nx * 26 + nx / l * 4.5, y2: a[1] + ny * 26 + ny / l * 4.5 }));
      overlay.appendChild(g);
    });
    drawPins(C, p);
    drawCutHandle(C, p);
    drawFaceLit(C);
    if (S.prev && S.prev.k != null) {          // the path the ghost is taking, a thin dashed line from where the lump is
      var pv = S.prev, pc0 = pv.c.at || center(pv.c.mesh), pts0 = [];
      for (var qq = 0; qq <= 12; qq++) pts0.push(toScreen(C, add(pc0, previewOffset(p, pv.c, pv.w, smooth(0, 0.62, pv.k) * qq / 12))));
      var dd = 'M' + pts0.map(function (x) { return x[0].toFixed(1) + ' ' + x[1].toFixed(1); }).join('L');
      overlay.appendChild(svgEl('path', { d: dd, fill: 'none', stroke: '#ffffff', 'stroke-width': 4, opacity: 0.8, 'stroke-linecap': 'round' }));
      overlay.appendChild(svgEl('path', { d: dd, fill: 'none', stroke: WAY_HEX, 'stroke-width': 2, 'stroke-dasharray': '4 3', 'stroke-linecap': 'round' }));
    }
    var b = S.selected || S.hover; if (!b || S.prev) return;
    var it = null; items.forEach(function (x) { if (x.body === b && x.role !== 'ghost' && !x.preview) it = x; }); if (!it) return;
    var g2 = svgEl('g', { 'class': 'way' });
    if (it.role === 'caught') {
      // the ways out and what holds it are drawn by drawIssueLines
    } else if (it.role === 'piece' && b.moves.length) {
      var c0 = toScreen(C, add(center(b.mesh), it.off)), pts2 = [c0], cur = c0, colp = css([it.color[0] * 0.75, it.color[1] * 0.75, it.color[2] * 0.75]);
      b.moves.forEach(function (m, i) { cur = screenStep(C, cur, m.dir, b.moves.length > 1 && i === 0 ? 22 : 62); pts2.push(cur); });
      arrow(g2, pts2, colp, null);
    } else if (it.role === 'part' && p.pull) {
      arrow(g2, [toScreen(C, p.center), screenStep(C, toScreen(C, p.center), p.pull, 62)], '#3a4652', 'pull');
    }
    overlay.appendChild(g2);
  }
  /* Small facts on the body under the mouse, or the selected one. */
  function drawTag(C, items) {
    var b = S.hover || S.selected, p = part();
    if (!b || !p || S.prev || S.cut.picking) { tag.hidden = true; return; }     // choosing a face: the lit face is the only card
    var k = kindOf(b), h = '';
    if (k === 'ghost') h = '<b>' + esc(b.name) + '</b> <span class="k">part</span><br><span class="k">click to make it current</span>';
    else if (k === 'part') h = '<b>' + esc(b.name) + '</b> <span class="k">part</span><br>' + (b.pull ? 'pull ' + dirText(b.pull) : 'no pull yet');
    else if (k === 'caught') {
      var scl = !hasScore(b) ? '' : !b.score || b.score.value == null ? '<br><span class="k">demolding score: scoring…</span>' :
        '<br>demolding score <b>' + b.score.value + '</b> <span class="k">' + esc(bandWord(b.score.band || bandOf(b.score.value))) + '</span>';
      h = '<b class="red">Issue ' + issueNo(b) + '</b> <span class="k">caught steel, ' + mm3(b.mm3) + '</span>' + scl +
        (!S.ways ? '' : b.ways.length ? '<br><span class="wayc">way out: ' + b.ways.map(function (w) { return esc(wayText(p, w)) + (w.whole === false ? ' (part of it)' : ''); }).join(', or ') + '</span>' : '<br><b class="none">no way out</b>') +
        holdLines(p, b) + (b.note && (S.ways || !axisy(b.note)) ? '<div class="note">' + esc(b.note) + '</div>' : '');
    } else {
      var kind = /^pin-/.test(b.name) ? 'core pin' : b.forms ? 'chosen ' + b.role : b.role;
      var formed = b.forms && b.forms.length ? '<br>forms ' + (b.forms.length === 1 ? 'face ' : 'faces ') + b.forms.join(', ') +
        (b.formed != null ? (b.asked && b.formed < b.asked - Math.max(1, b.asked * 0.002) ? ', ' + Math.round(b.formed).toLocaleString('en-US') + ' of ' + Math.round(b.asked).toLocaleString('en-US') + ' mm²'
          : ', ' + Math.round(b.formed).toLocaleString('en-US') + ' mm²' + (b.asked ? ' (all of it)' : '')) : '') : '';
      h = '<b>' + esc(b.name) + '</b> <span class="k">' + kind + '</span><br>goes ' + movesText(b) + ', ' + fmt(b.total) + ' mm' +
        (b.step != null ? ', step ' + b.step + (part().segs[part().segOf[part().pieces.indexOf(b)]].length > 1 ? ' (moves with ' + (part().segs[part().segOf[part().pieces.indexOf(b)]].length - 1) + ' more)' : '') : '') + formed +
        '<br>' + (b.by === 'guess' ? '<span class="prop">proposed by the engine</span>' : b.by === 'pull' ? '<span class="k">from the pull</span>' : '<span class="k">decision ' + esc(b.by) + '</span>');
    }
    if (S.thick && S.thick.body === b && S.cut.on) h = '<span class="cutw">on the cut: wall <b>' + fmt2(S.thick.mm) + ' mm</b> here</span><br>' + h;
    tag.innerHTML = h; tag.hidden = false;
    var at;
    if (S.hover && S.mouse) at = [S.mouse[0] + 14, S.mouse[1] + 14];
    else { var it = null; items.forEach(function (x) { if (x.body === b) it = x; }); at = toScreen(C, add(k === 'part' || k === 'ghost' ? center(b.mesh) : center(b.mesh), it ? it.off : [0, 0, 0])); at = [at[0] + 16, at[1] - 10]; }
    var W = canvas.clientWidth, H = canvas.clientHeight, w = tag.offsetWidth, hh = tag.offsetHeight;
    tag.style.left = clamp(at[0], 4, W - w - 4) + 'px'; tag.style.top = clamp(at[1], 4, H - hh - 60) + 'px';
  }

  // ---------------------------------------------------------------- picking and clicking
  function pick(px, py) {
    var W = canvas.clientWidth, H = canvas.clientHeight, C = camera(W, H), ray = rayAt(C, px, py), clip = clipPlane();
    var cands = [], items = sceneItems(), tP = null, f0 = 0, dead = false;
    if (clip) {
      f0 = dot(clip.n, ray.o) - clip.d; var dn = dot(clip.n, ray.d);
      if (f0 > 0) { if (dn < -1e-9) tP = f0 / -dn; else dead = true; } else if (dn > 1e-9) tP = -f0 / dn;
    }
    items.forEach(function (it) {
      if (it.preview || it.ghostTool) return;           // another part's glass tooling never takes a click from this one
      var cut = clip && it.role !== 'ghost';
      if (cut && dead) return;
      var hits = it.mesh.hits(sub(ray.o, it.off), ray.d), h = null, onCut = false;
      if (cut && f0 > 0) { var after = hits.filter(function (x) { return x.t > tP; }); if (after.length % 2 === 1) onCut = true; else h = after[0] || null; }
      else if (cut) h = hits.filter(function (x) { return tP == null || x.t <= tP; })[0] || null;
      else h = hits[0] || null;
      if (onCut) cands.push({ it: it, t: tP, cap: true }); else if (h) cands.push({ it: it, t: h.t, tri: h.tri });
    });
    cands.sort(function (a, b) { return a.t - b.t; });
    // a click goes through see-through steel to the part or a caught lump; solid steel and other parts stop it
    var chosen = null, i;
    for (i = 0; i < cands.length && !chosen; i++) { var c = cands[i]; if (c.it.role === 'part' || c.it.role === 'caught' || c.it.role === 'ghost' || (c.it.role === 'piece' && c.it.alpha >= 0.5)) chosen = c; }
    for (i = 0; i < cands.length && !chosen; i++) if (cands[i].it.role === 'piece') chosen = cands[i];
    if (!chosen) chosen = cands[0] || null;
    if (!chosen) return null;
    var it = chosen.it, shown = add(ray.o, ray.d, chosen.t), n;
    if (chosen.cap) n = clip.n.slice();
    else {                       // the triangle's own normal: the shaded one may be borrowed from a neighbour (needle triangles)
      var T = it.mesh.tri, o = chosen.tri * 9, e1 = [T[o + 3] - T[o], T[o + 4] - T[o + 1], T[o + 5] - T[o + 2]], e2 = [T[o + 6] - T[o], T[o + 7] - T[o + 1], T[o + 8] - T[o + 2]];
      var raw = cross(e1, e2);
      if (Math.hypot(raw[0], raw[1], raw[2]) > 1e-12) n = unit(raw); else { var tn = it.mesh.triNormal; n = [tn[chosen.tri * 3], tn[chosen.tri * 3 + 1], tn[chosen.tri * 3 + 2]]; }
    }
    return { item: it, body: it.body, role: it.role, shown: shown, point: sub(shown, it.off), normal: n, tri: chosen.cap ? -1 : chosen.tri, cap: !!chosen.cap, partIndex: it.role === 'ghost' ? it.partIndex : S.cur };
  }
  function faceId(p, tri) { return p.faceTri && p.faceTri[tri] >= 0 ? p.faceTri[tri] : p.faceTri ? -1 - p.mesh.faceOf[tri] : p.mesh.faceOf[tri]; }
  /* Marked faces (255) and, lighter, the faces the lit piece forms (1): one byte a corner. */
  /* Held faces (option A's stripes, only where steel is held): 40 + 10 if no way out, + 1 when that issue is lit,
     + 2 when another issue is lit. */
  function refreshMarks(p, forms, focus) {
    var m = p.mesh, bytes = new Uint8Array(m.nT * 3), t, f;
    if (p.built && p.caught.length && !p.held) heldBy(p);
    if (p.held && p.caught.length && S.issues) {
      var code = p.caught.map(function (c) {
        if (bodyHidden(p, c)) return 0;
        return (c.ways.length ? 40 : 50) + (focus ? (focus === c ? 1 : 2) : 0);
      });
      for (t = 0; t < m.nT; t++) { var w = p.held[t]; if (w >= 0 && code[w]) bytes[t * 3] = bytes[t * 3 + 1] = bytes[t * 3 + 2] = code[w]; }
    }
    if (p.marks.size) for (t = 0; t < m.nT; t++) if (p.marks.has(faceId(p, t))) bytes[t * 3] = bytes[t * 3 + 1] = bytes[t * 3 + 2] = 255;
    if (forms && p.faceRuns) forms.forEach(function (f) {
      var run = p.faceRuns[f]; if (!run) return;
      for (var k = run[0]; k < run[0] + run[1] && k < m.nT; k++) if (!bytes[k * 3]) bytes[k * 3] = bytes[k * 3 + 1] = bytes[k * 3 + 2] = 1;
    });
    R.setMarks(m, bytes);
  }
  function syncForms(p) {
    var b = S.hover || S.selected, forms = b && b.forms && b.forms.length && p.pieces.indexOf(b) >= 0 ? b.forms : null;
    var focus = S.prev ? S.prev.c : b && p.caught.indexOf(b) >= 0 ? b : null;
    var key = (forms ? b.name + ':' + forms.join(',') : '') + '|' + (focus ? focus.name : '') + '|' + S.hidden.size;
    if (key !== p.litKey) { p.litKey = key; refreshMarks(p, forms, focus); S.formColor = forms ? b.color : null; }
  }
  function round(v, n) { var k = Math.pow(10, n); return v.map(function (x) { return Math.round(x * k) / k; }); }
  /* A click: on the part it marks the face; on a piece or a lump it selects it; on another part it makes that part
     current. Never moves the timeline. */
  function clickAt(px, py, keep) {
    var pc = pinAt(px, py), p0 = part();
    if (pc && p0) {                     // a pin is its lump: pick it out and open its row
      select(pc === S.selected ? null : pc);
      if (S.selected && hasScore(pc)) setOpen(p0, pc, true);
      if (S.selected) say(cap1(pc.name) + ' is caught' + (pc.note ? ': ' + pc.note : '.'));
      var rp = { seq: ++S.clickSeq, part: p0.name, kind: 'caught', name: pc.name, point: round(pc.at || center(pc.mesh), 4), normal: [0, 0, 0], face: null, tri: -1, onCut: false, onPin: true, opening: S.opening };
      buildBrowser(); S.lastClick = rp; emit('click', rp); redraw(); post('/bridge/click', rp);
      return rp;
    }
    var h = pick(px, py);
    if (!h) { if (S.selected) { select(null); buildBrowser(); } return null; }
    if (h.role === 'ghost') { setPart(h.partIndex); return null; }
    var p = part(), face = h.cap ? null : h.role === 'part' ? faceId(p, h.tri) : h.item.mesh.faceOf[h.tri];
    var rec = { seq: ++S.clickSeq, part: p.name, kind: h.role, name: h.body.name, point: round(h.point, 4), normal: round(h.normal, 5),
      face: face, tri: h.cap ? -1 : h.tri, onCut: h.cap, opening: S.opening };
    S.lastShown = h.shown.slice();
    if (h.role === 'part') {
      S.selected = null;
      if (!h.cap) {
        var had = p.marks.has(face);
        if (!keep) p.marks.clear();
        if (had) p.marks.delete(face); else p.marks.set(face, { face: face, tri: h.tri, point: h.point, normal: h.normal });
        p.litKey = null;
        say(had ? 'Mark taken off ' + p.name + '.' : 'Face marked on ' + p.name + ', facing ' + dirText(h.normal) + '.');
      } else say(cap1(p.name) + ', on the cut.');
    } else {
      select(h.body === S.selected ? null : h.body);
      if (h.role === 'caught' && hasScore(h.body)) setOpen(p, h.body, true);
      if (S.selected) say(h.role === 'caught' ? cap1(h.body.name) + ' is caught' + (h.body.note ? ': ' + h.body.note : '.') : cap1(h.body.name) + ' goes ' + movesText(h.body) + '.');
    }
    buildBrowser();
    S.lastClick = rec; emit('click', rec); redraw();
    post('/bridge/click', rec);
    return rec;
  }
  function mark(arg) {
    arg = arg || {};
    var p = part(); if (!p || !arg.point) return null;
    var t = p.mesh.nearestTri(arg.point, arg.normal); if (t < 0) return null;
    var face = faceId(p, t), tn = p.mesh.triNormal;
    if (!arg.keep) p.marks.clear();
    var m = { face: face, tri: t, point: arg.point.slice(0, 3), normal: [tn[t * 3], tn[t * 3 + 1], tn[t * 3 + 2]] };
    p.marks.set(face, m); p.litKey = null; redraw();
    return { part: p.name, face: face, point: m.point, normal: round(m.normal, 5) };
  }

  // ---------------------------------------------------------------- the mouse on the model
  /* A press becomes a drag only past CLICK_PX, so a shaky click is still a click. A quick press and release that moved
     less than QUICK_PX is a click too, and the view goes back to where it was at the press. A plain drag turns the view
     about the point under the cursor (or the middle of the part when nothing is there), so what he grabbed stays put.
     A drag ends on release, on a lost capture, or as soon as a move comes with no button held. */
  var CLICK_PX = 6, QUICK_MS = 260, QUICK_PX = 12, BUTTON_BIT = { 0: 1, 1: 4, 2: 2 };
  function orbitBy(dx, dy, P) {
    var B0 = basis(cam.yaw, cam.pitch), q = P ? sub(P, cam.target) : null;
    cam.yaw -= dx * 0.0062; cam.pitch = clamp(cam.pitch + dy * 0.0062, -Math.PI / 2, Math.PI / 2);
    if (q) {                                      // keep P where it shows on screen
      var a = dot(B0.r, q), b = dot(B0.u, q), c = dot(B0.e, q), B1 = basis(cam.yaw, cam.pitch);
      cam.target = sub(sub(sub(P, scaleV(B1.r, a)), scaleV(B1.u, b)), scaleV(B1.e, c));
    }
    S.turnedAt = performance.now(); S.pivot = P ? P.slice() : null;
  }
  function layCutAt(x, y) {
    var h = pick(x, y);
    if (!h || h.cap || h.role === 'ghost') {
      if (!h && S.selected) { select(null); buildBrowser(); }        // empty space lets go of what was picked out, as it does without the cut
      say('No face there. Click a face of the part or of a piece.'); return null;
    }
    var st = cutOnFace(h.item, h.tri, h.point);
    say('Cut on a face of ' + h.body.name + (S.cut.face && !S.cut.face.flat ? ', touching the curved face where you clicked.' : '.'));
    return st;
  }
  (function () {
    var drag = null, touches = new Map(), pinch = null, hoverT = 0, lastUp = null;
    canvas.addEventListener('contextmenu', function (ev) { ev.preventDefault(); });
    canvas.addEventListener('pointerdown', function (ev) {
      canvas.focus({ preventScroll: true });
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic */ }
      touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (ev.pointerType === 'touch' && touches.size === 2) { drag = null; pinch = pinchNow(); return; }
      if (drag) return;                              // a second button during a drag changes nothing
      // a plain left drag does what the lit navigation button says; Shift+drag pans, the middle button pans (Shift: orbit), right pans
      var mode = ev.button === 0 ? (ev.shiftKey ? 'pan' : S.nav) : ev.button === 1 ? (ev.shiftKey ? 'orbit' : 'pan') : 'pan';
      var r0 = canvas.getBoundingClientRect(), x0 = ev.clientX - r0.left, y0 = ev.clientY - r0.top;
      if (S.cut.on && ev.button === 0 && !ev.shiftKey) {       // the cut's handle: the arrow pushes, the ring turns; Alt+drag turns it anywhere
        var ch = cutHit(x0, y0) || (ev.altKey ? 'cutTurn' : null);
        if (ch) { mode = ch; S.cutDragging = ch; S.thick = null; cutGrab(); }
      }
      var pivot = null;
      if (mode === 'orbit') { var h = part() ? pick(x0, y0) : null; pivot = h ? h.shown : part() ? part().center.slice() : null; }
      drag = { x: ev.clientX, y: ev.clientY, lx: ev.clientX, ly: ev.clientY, button: ev.button, mode: mode, moved: false, keep: ev.shiftKey || ev.ctrlKey || ev.metaKey,
        zx: x0, zy: y0, t0: performance.now(), id: ev.pointerId, pivot: pivot,
        cam0: { target: cam.target.slice(), yaw: cam.yaw, pitch: cam.pitch, halfH: cam.halfH } };
      ev.preventDefault();
    });
    function pinchNow() { var a = Array.from(touches.values()); return { d: Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1]) || 1, x: (a[0][0] + a[1][0]) / 2, y: (a[0][1] + a[1][1]) / 2 }; }
    function pan(dx, dy) { var B = basis(cam.yaw, cam.pitch), k = 2 * cam.halfH / canvas.clientHeight; cam.target = add(add(cam.target, B.r, -dx * k), B.u, dy * k); }
    function zoomAt(px, py, f) {
      var C = camera(canvas.clientWidth, canvas.clientHeight), x = ((px / C.W) * 2 - 1 - C.sx) * C.hw, y = ((1 - py / C.H) * 2 - 1 - C.sy) * C.hh;
      var nh = clamp(cam.halfH * f, S.sceneR * 0.004, S.sceneR * 12); f = nh / cam.halfH;
      cam.target = add(add(cam.target, C.right, x * (1 - f)), C.up, y * (1 - f)); cam.halfH = nh;
    }
    function hoverAt(x, y) {
      var ch2 = S.cut.on ? cutHit(x, y) : null;
      if (ch2 !== cutHover) { cutHover = ch2; canvas.style.cursor = ch2 ? (ch2 === 'cutPush' ? 'grab' : 'alias') : S.cut.picking ? 'crosshair' : S.nav === 'zoom' ? 'ns-resize' : ''; redraw(); }
      if (ch2) { setFaceLit(null); if (S.hover || S.thick) { S.hover = null; S.thick = null; redraw(); } return; }
      if (S.cut.picking) {                         // choosing a face: light the one under the cursor, on any body
        var hf = pick(x, y);
        if (hf && !hf.cap && hf.role !== 'ghost') setFaceLit(hf.item.mesh, faceAt(hf.item, hf.tri, hf.point).tris, hf.item.off); else setFaceLit(null);
        if (S.hover || S.thick) { S.hover = null; S.thick = null; redraw(); }
        return;
      }
      var pc = pinAt(x, y);
      var h = pc ? null : pick(x, y), b = pc || (h ? h.body : null), pp = part();
      if (h && h.role === 'part' && h.tri >= 0 && pp.held && pp.held[h.tri] >= 0) b = pp.caught[pp.held[h.tri]];
      var th = h && h.cap && S.cut.on ? thicknessAt(h.item, clipPlane(), h.shown) : null, thChanged = !!th !== !!S.thick || (th && Math.abs(th.mm - S.thick.mm) > 1e-6);
      S.thick = th;
      if (b !== S.hover || thChanged) { S.hover = b; redraw(); } else if (b) drawTag(camera(canvas.clientWidth, canvas.clientHeight), sceneItems());
    }
    var hoverWait = 0;
    canvas.addEventListener('pointermove', function (ev) {
      var r = canvas.getBoundingClientRect();
      S.mouse = [ev.clientX - r.left, ev.clientY - r.top];
      if (touches.has(ev.pointerId)) touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pinch && touches.size === 2) { var nw = pinchNow(); cam.tween = null; pan(nw.x - pinch.x, nw.y - pinch.y); zoomAt(nw.x - r.left, nw.y - r.top, pinch.d / nw.d); pinch = nw; redraw(); return; }
      if (drag && ev.pointerType === 'mouse' && ev.pointerId === drag.id && !(ev.buttons & (BUTTON_BIT[drag.button] || 1))) endDrag(ev, false);   // the release was lost
      if (!drag) {                                   // hover: what is under the mouse, at most every 30 ms, and the last move always
        if (!part()) return;
        var now = performance.now(), mx = S.mouse[0], my = S.mouse[1];
        clearTimeout(hoverWait);
        if (now - hoverT < 30) { hoverWait = setTimeout(function () { if (!drag && S.mouse) { hoverT = performance.now(); hoverAt(S.mouse[0], S.mouse[1]); } }, 32); return; }
        hoverT = now; hoverAt(mx, my);
        return;
      }
      if (ev.pointerId !== drag.id && ev.pointerType !== 'touch') return;
      var dx = ev.clientX - drag.lx, dy = ev.clientY - drag.ly;
      if (!drag.moved && Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y) < CLICK_PX) return;
      if (!drag.moved) { drag.moved = true; cam.tween = null; cam.touched = true; if (S.hover) { S.hover = null; } setFaceLit(null); }
      drag.lx = ev.clientX; drag.ly = ev.clientY;
      if (drag.mode === 'cutPush' || drag.mode === 'cutTurn') { cutDrag(drag.mode, dx, dy, ev.clientX - drag.x, ev.clientY - drag.y); return; }
      if (drag.mode === 'orbit') orbitBy(dx, dy, drag.pivot);
      else if (drag.mode === 'zoom') zoomAt(drag.zx, drag.zy, Math.exp(clamp(dy, -60, 60) * 0.006));
      else pan(dx, dy);
      redraw();
    });
    canvas.addEventListener('pointerleave', function () { S.mouse = null; clearTimeout(hoverWait); if (!drag) setFaceLit(null); if (S.hover || S.thick) { S.hover = null; S.thick = null; redraw(); } });
    function endDrag(ev, canClick) {
      var d = drag; drag = null; if (!d) return;
      if (d.pivot) setTimeout(function () { if (!drag) { S.pivot = null; redraw(); } }, 720);
      if (S.cutDragging) { S.cutDragging = null; grab = null; redraw(); if (d.moved) { var d0 = cutDepth(); say('Cut faces ' + cutState().words + ', ' + (S.cut.face ? fmt(Math.abs(d0)) + (d0 < -0.005 ? ' mm out from the face.' : ' mm in from the face.') : fmt(d0) + ' mm.') + (S.cut.stop > 1e-6 ? ' ' + stopWords(S.cut.stop) : '')); } return; }
      var far = Math.hypot(ev.clientX - d.x, ev.clientY - d.y), quick = performance.now() - d.t0 < QUICK_MS && far < QUICK_PX;
      if (!(canClick && d.button === 0 && (!d.moved || quick))) return;
      if (d.moved) { cam.target = d.cam0.target; cam.yaw = d.cam0.yaw; cam.pitch = d.cam0.pitch; cam.halfH = d.cam0.halfH; S.pivot = null; redraw(); }  // a shaky click: the view goes back
      var x = d.zx, y = d.zy, now = performance.now(), dbl = lastUp && now - lastUp.t < 420 && Math.hypot(x - lastUp.x, y - lastUp.y) < 8;
      var was = lastUp; lastUp = dbl ? null : { t: now, x: x, y: y, selected: S.selected, marks: part() ? new Map(part().marks) : null };
      S.hover = null;
      if (dbl && S.cut.on && was && part()) {     // a double-click with the cut on: the first click's pick or mark is taken back, and the cut goes there
        S.selected = was.selected; if (was.marks) { part().marks = was.marks; part().litKey = null; } buildBrowser();
      }
      if (S.cut.picking || (dbl && S.cut.on)) { layCutAt(x, y); return; }      // choosing a face: the cut goes there
      clickAt(x, y, d.keep);
    }
    function up(ev) {
      touches.delete(ev.pointerId); if (touches.size < 2) pinch = null;
      if (drag && ev.pointerId !== drag.id && ev.pointerType !== 'touch') return;
      endDrag(ev, ev.type === 'pointerup');
    }
    canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
    canvas.addEventListener('lostpointercapture', function (ev) { if (drag && ev.pointerId === drag.id) endDrag(ev, false); });
    canvas.addEventListener('wheel', function (ev) {
      ev.preventDefault();
      var r = canvas.getBoundingClientRect(), dy = ev.deltaMode === 1 ? ev.deltaY * 32 : ev.deltaY;
      if (ev.altKey && S.cut.on) { S.cut.stop = 0; pushCut(-clamp(dy, -240, 240) * 0.0004 * part().envR); S.thick = null; syncCut(); redraw(); return; }    // Alt+wheel pushes the cut
      cam.tween = null; cam.touched = true;
      zoomAt(ev.clientX - r.left, ev.clientY - r.top, Math.exp(clamp(dy, -240, 240) * 0.0016)); redraw();
    }, { passive: false });
  })();
  // ---------------------------------------------------------------- the 3D mouse (a first try: no device was here to test with)
  /* nudge({turn: [x, y, z], slide: [x, y, z]}): six small motions, each -1..1, in the camera's own frame, turning about
     the globe's centre (the point the view turns about). turn x tilts about the screen's right axis, turn y spins about
     the screen's up axis; turn z (a roll about the line of sight) is not used, as this view keeps +Z up. slide x and y
     move the model across the screen, slide z towards you zooms in. Smoothed so a stream of reports moves evenly. */
  var NUDGE = { turn: 1.8, slide: 0.9, zoom: 1.3, smooth: 0.35 };     // per second at full deflection
  var nudged = { t: 0, f: [0, 0, 0, 0, 0, 0] };
  function nudge(m, opts) {
    m = m || {}; opts = opts || {};
    var now = performance.now(), dt = opts.dt != null ? +opts.dt : clamp((now - (nudged.t || now - 16)) / 1000, 0.001, 0.05);
    nudged.t = now;
    var raw = [].concat((m.turn || [0, 0, 0]).slice(0, 3), (m.slide || [0, 0, 0]).slice(0, 3)).map(function (v) { return clamp(+v || 0, -1, 1); });
    var f = nudged.f, a = opts.smooth === false ? 1 : NUDGE.smooth;
    for (var i = 0; i < 6; i++) f[i] += (raw[i] - f[i]) * a;
    if (!f.some(function (v) { return Math.abs(v) > 1e-4; })) return nudgeState();
    if ((opts.target === 'cut' || (opts.target == null && S.cut.steer)) && S.cut.on && part()) {
      /* steering the cut instead of the view: turn tilts the plane about the screen's right and up axes, a push
         or pull on the cap (slide z) moves it along its normal */
      var Bc = basis(cam.yaw, cam.pitch);
      turnCut(Bc.r, f[0] * NUDGE.turn * 0.6 * dt); turnCut(Bc.u, f[1] * NUDGE.turn * 0.6 * dt);
      S.cut.stop = 0; pushCut(f[5] * part().envR * 0.5 * dt);
      syncCut(); redraw(); var ns = nudgeState(); ns.section = cutState(); return ns;
    }
    cam.tween = null; cam.touched = true;
    cam.pitch = clamp(cam.pitch + f[0] * NUDGE.turn * dt, -Math.PI / 2, Math.PI / 2);
    cam.yaw -= f[1] * NUDGE.turn * dt;
    var B = basis(cam.yaw, cam.pitch), k = 2 * cam.halfH * NUDGE.slide * dt;
    cam.target = add(add(cam.target, B.r, -f[3] * k), B.u, -f[4] * k);
    cam.halfH = clamp(cam.halfH * Math.exp(-f[5] * NUDGE.zoom * dt), S.sceneR * 0.004, S.sceneR * 12);
    if (Math.abs(f[0]) + Math.abs(f[1]) > 0.02) S.turnedAt = now;
    redraw();
    return nudgeState();
  }
  function nudgeState() { return { yaw: cam.yaw, pitch: cam.pitch, target: round(cam.target, 3), mmHigh: Math.round(cam.halfH * 200) / 100, smoothed: round(nudged.f, 3) }; }

  /* One input report from the device, as a pure function. Report 1 carries translation (6 bytes) or, on newer models,
     translation and rotation together (12 bytes); report 2 carries rotation; report 3 the buttons. Little-endian
     16-bit signed values, about ±350 at full deflection. */
  function spaceReport(id, bytes) {
    bytes = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes.buffer ? bytes.buffer.slice(bytes.byteOffset || 0, (bytes.byteOffset || 0) + bytes.byteLength) : bytes);
    function s16(i) { var v = bytes[i] | (bytes[i + 1] << 8); return v >= 32768 ? v - 65536 : v; }
    if (id === 1 && bytes.length >= 12) return { t: [s16(0), s16(2), s16(4)], r: [s16(6), s16(8), s16(10)] };
    if (id === 1 && bytes.length >= 6) return { t: [s16(0), s16(2), s16(4)] };
    if (id === 2 && bytes.length >= 6) return { r: [s16(0), s16(2), s16(4)] };
    if (id === 3 && bytes.length >= 1) return { buttons: bytes[0] | ((bytes[1] || 0) << 8) };
    return null;
  }
  /* Device axes to the view: a dead zone, then a gentle curve. The signs are a guess until tried on the real device. */
  var SPACE = { full: 350, dead: 0.08, curve: 1.6, map: { slide: [['t', 0, 1], ['t', 2, -1], ['t', 1, -1]], turn: [['r', 0, 1], ['r', 2, -1], ['r', 1, 1]] } };
  function shape(v) { v = clamp(v / SPACE.full, -1, 1); var a = Math.abs(v); if (a < SPACE.dead) return 0; return Math.sign(v) * Math.pow((a - SPACE.dead) / (1 - SPACE.dead), SPACE.curve); }
  var space = { t: [0, 0, 0], r: [0, 0, 0], device: null };
  function spaceInput(id, bytes) {
    var r = spaceReport(id, bytes); if (!r) return null;
    if (r.t) space.t = r.t; if (r.r) space.r = r.r;
    if (r.buttons != null) {          // the second button switches the cap between steering the view and steering the cut
      var was = space.buttons || 0; space.buttons = r.buttons;
      if ((r.buttons & 2) && !(was & 2) && S.cut.on) { S.cut.steer = !S.cut.steer; navNote(S.cut.steer ? '3D mouse steers the cut.' : '3D mouse steers the view.'); syncCut(); }
      return r;
    }
    var m = {}; ['slide', 'turn'].forEach(function (k) { m[k] = SPACE.map[k].map(function (x) { return shape(space[x[0]][x[1]]) * x[2]; }); });
    return nudge(m);
  }
  function navNote(text) {
    var n = $('nav-note'); n.textContent = text; n.hidden = false;
    clearTimeout(navNote.t); navNote.t = setTimeout(function () { n.hidden = true; }, 4200);
  }
  function useDevice(d) {
    if (!d) return Promise.resolve(false);
    return (d.opened ? Promise.resolve() : d.open()).then(function () {
      if (space.device && space.device !== d) try { space.device.close(); } catch (e) { /* already closed */ }
      space.device = d;
      d.oninputreport = function (ev) { spaceInput(ev.reportId, new Uint8Array(ev.data.buffer, ev.data.byteOffset, ev.data.byteLength)); };
      $('nav-3d').classList.add('on'); $('nav-3d').classList.remove('warn'); $('nav-3d').title = '3D mouse: ' + (d.productName || 'connected');
      return true;
    });
  }
  var SPACE_FILTERS = [{ vendorId: 0x256F }, { vendorId: 0x046D, usagePage: 0x01, usage: 0x08 }];
  $('nav-3d').addEventListener('click', function () {
    if (!navigator.hid || !navigator.hid.requestDevice) { $('nav-3d').classList.add('warn'); navNote('This browser cannot reach a 3D mouse (no WebHID).'); return; }
    if (space.device) { navNote('3D mouse connected: ' + (space.device.productName || 'device') + '.'); return; }
    navigator.hid.requestDevice({ filters: SPACE_FILTERS }).then(function (list) {
      if (!list || !list.length) { navNote('No 3D mouse chosen.'); return; }
      return useDevice(list[0]).then(function () { navNote('3D mouse connected.'); });
    }).catch(function (e) { $('nav-3d').classList.add('warn'); navNote('Could not ask for a 3D mouse here: ' + (e && e.message || e) + '.'); });
  });
  if (navigator.hid && navigator.hid.getDevices) {        // a device allowed on an earlier visit comes back by itself
    navigator.hid.getDevices().then(function (list) {
      var d = (list || []).filter(function (x) { return x.vendorId === 0x256F || x.vendorId === 0x046D; })[0];
      if (d) useDevice(d).catch(function () { /* not now */ });
    }).catch(function () { /* not allowed here */ });
    navigator.hid.addEventListener && navigator.hid.addEventListener('disconnect', function (ev) {
      if (ev.device === space.device) { space.device = null; $('nav-3d').classList.remove('on'); $('nav-3d').title = '3D mouse: connect a SpaceMouse'; }
    });
  }

  window.addEventListener('keydown', function (ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    var tg = ev.target && ev.target.tagName; if (tg === 'INPUT' || tg === 'TEXTAREA') return;
    var k = ev.key;
    if (k === 'ArrowRight') stepBy(1); else if (k === 'ArrowLeft') stepBy(-1);
    else if (k === 'Home') glideTo(0); else if (k === 'End') glideTo(1);
    else if (k === ' ') { if (S.playing) pause(); else play(); }
    else if (k === ']' || k === 'PageDown') setPart(S.cur + 1); else if (k === '[' || k === 'PageUp') setPart(S.cur - 1);
    else if (k === 'l' || k === 'L') setLabels(!S.labels);
    else if (k === 'i' || k === 'I') setSwitch('issues', !S.issues);
    else if (k === 'w' || k === 'W') setSwitch('ways', !S.ways);
    else if (k === 'a' || k === 'A') setSwitch('allParts', !S.allParts);
    else if (k === 'b' || k === 'B') setBar(!S.barOpen);
    else if (k === 'h' || k === 'H') goHome(420); else if (k === 's' || k === 'S') $('btn-cut').click();
    else if (k === 'Escape') showAll(); else return;
    ev.preventDefault();
  });
  window.addEventListener('resize', function () { measure(); redraw(); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) redraw(); });

  // ---------------------------------------------------------------- reading the window
  function hiddenList() {
    var out = []; S.hidden.forEach(function (k) { out.push(k.slice(2)); }); return out;
  }
  function state() {
    var B = basis(cam.yaw, cam.pitch), p = part();
    return {
      result: S.url, version: S.version, part: p ? p.name : null, opening: S.opening, playing: S.playing,
      parts: S.parts.map(function (q) {
        var cur = q === part();
        return { name: q.name, built: q.built, pull: q.pull ? q.pull.slice() : null, shown: !partHidden(q), pieces: q.pieces.map(function (x, i) {
            var o = { name: x.name, role: x.role, by: x.by, goes: movesText(x) };
            if (cur) { o.out = Math.round(pieceU(q, i, S.opening) * 1000) / 1000; o.offset = round(offsetAt(x, pieceU(q, i, S.opening)), 2); o.shown = !bodyHidden(q, x); }
            return o; }),
          caught: q.caught.map(function (c) { var o = { name: c.name, mm3: Math.round(c.mm3 * 10) / 10, ways: c.ways.length };
            if (hasScore(c)) { o.score = c.score ? c.score.value : null; o.open = S.open.has(openKey(q, c)); } return o; }) };
      }),
      steps: p ? p.segs.map(function (g, k, a) {
        var q = p.pieces[g[0]], o = { at: Math.round((k + 1) / a.length * 1000) / 1000, name: q.name, label: g.length > 1 ? 'step ' + q.step + ' out' : q.name + ' ' + VERB[q.role] };
        if (g.length > 1) o.pieces = g.map(function (i) { return p.pieces[i].name; });
        return o; }) : [],
      switches: { labels: S.labels, issues: S.issues, ways: S.ways, all_parts: S.allParts }, shown: shownWords(),
      section: cutState(), drawn: { cutSegments: S.cutSegs || 0, cutMs: S.cutMs || 0, glMs: S.glMs || 0, tagMs: tagVis.ms || 0, cutWords: cutWordsBox, tagBoxes: tagBoxes.map(function (o) { return [Math.round(o.x), Math.round(o.y), Math.round(o.w), Math.round(o.h)]; }) }, thickness: S.thick && S.cut.on ? { body: S.thick.body.name, mm: Math.round(S.thick.mm * 1000) / 1000, at: round(S.thick.at, 4), circle: round(S.thick.center, 4) } : null, highlighted: S.selected ? S.selected.name : null, hidden: hiddenList(), labels: S.labels, bar: S.barOpen,
      view: { from: round(B.e, 5), target: round(cam.target, 3), mmHigh: Math.round(cam.halfH * 200) / 100, yaw: cam.yaw, pitch: cam.pitch },
      lastClick: S.lastClick, text: S.said, timing: S.timing.slice(-5),
      colours: p ? colourReport(p) : null
    };
  }

  function hexOf(c) { return '#' + c.map(function (x) { return ('0' + Math.round(x * 255).toString(16)).slice(-2); }).join(''); }
  /* For the checks: every piece's colour, the pairs that touch, and whether any rule is broken. */
  function colourReport(p) {
    var bad = [];
    p.pieces.forEach(function (q) { var f = forbidden(q.color); if (f && !half(q)) bad.push(q.name + ' is ' + f); });
    (p.touch || []).forEach(function (e) { var a = p.pieces[e.a], b = p.pieces[e.b]; if (hexOf(a.color) === hexOf(b.color)) bad.push(a.name + ' and ' + b.name + ' touch and share a colour'); });
    return { palette: PALETTE + ' ' + PALETTES[PALETTE].name, pieces: p.pieces.map(function (q) { return { name: q.name, role: q.role, key: pieceKey(q), colour: hexOf(q.color), slot: q.slot }; }),
      touching: (p.touch || []).map(function (e) { return [p.pieces[e.a].name, p.pieces[e.b].name, e.edge ? 'edge ' + e.edge + ' mm' : e.mm2 + ' mm²']; }), touchMs: p.touchMs, heldMs: p.heldMs,
      broken: bad, note: p.colorNote };
  }

  // ---------------------------------------------------------------- the bridge: the app calls the window through here
  function post(path, body) {
    return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(function () { /* the app may be restarting */ });
  }
  /* show/hide by name: a piece or lump of the current part, or "all" (hide all leaves the bare part). Other parts are
     never drawn (one component at a time), so a part name is not something to show or hide: switch_part picks one. */
  function showHide(names, hide) {
    var p = part(), bad = [];
    names.forEach(function (n) {
      if (n === 'all') {
        if (hide && p) eachBody(p, function (b, kind) { if (kind !== 'part') S.hidden.add('b:' + p.name + '/' + b.name); });
        else S.hidden.clear();
        return;
      }
      var key = null, byIssue = issueByName(p, n);
      if (byIssue) n = byIssue.name;
      if (p) eachBody(p, function (b, kind) { if (kind !== 'part' && b.name === n) key = 'b:' + p.name + '/' + n; });
      if (!key) { bad.push(n); return; }
      if (hide) S.hidden.add(key); else S.hidden.delete(key);
    });
    if (S.selected && !visibleBody(S.selected)) S.selected = null;
    buildBrowser(); syncMarkers();
    return bad;
  }
  /* What the app's view tool asks for. Only what is named changes; it is drawn before the answer goes back. */
  function viewCall(a) {
    var p = part(), out = {};
    if (a.opening != null) {
      if (typeof a.opening === 'string') {
        var i = -1; if (p) p.pieces.forEach(function (q, k) { if (q.name === a.opening) i = k; });
        if (i < 0) return { error: 'There is no piece called "' + a.opening + '" on the timeline.', do: 'Pieces: ' + (p ? p.pieces.map(function (q) { return q.name; }).join(', ') : 'none') + '.' };
        pause(); setOpening((p.segOf[i] + 1) / nSeg(p), true);
      } else { pause(); setOpening(a.opening, true); }
    }
    if (a.look_from === 'home') goHome(0);
    else if (a.look_from === 'fit') fit(0);
    else if (a.look_from) lookFrom(a.look_from, 0);
    ['labels', 'issues', 'ways'].forEach(function (k) { if (typeof a[k] === 'boolean') setSwitch(k, a[k]); });
    if (typeof a.all_parts === 'boolean') setSwitch('allParts', a.all_parts);
    if (a.section === null) section(false);
    else if (a.section) { var sa = Object.assign({}, a.section); if (sa.point == null) delete sa.point; if (sa.point == null && sa.offset == null && sa.normal != null) sa.offset = 0; out.section = section(sa); if (out.section && out.section.error) return out.section; }
    var bad = [];
    if (a.show) bad = bad.concat(showHide(a.show, false));
    if (a.hide) bad = bad.concat(showHide(a.hide, true));
    if (bad.length) return { error: 'There is nothing called ' + bad.map(function (n) { return '"' + n + '"'; }).join(', ') + ' to show or hide on ' + (p ? p.name : 'screen') + '.',
      do: 'Only the current part is shown; use switch_part for another. On ' + (p ? p.name : 'screen') + ': ' + (p ? p.pieces.concat(p.caught).map(function (q) { return q.name; }).join(', ') || 'nothing' : 'nothing') + '.' };
    if (a.highlight !== undefined) {
      if (a.highlight === null) select(null);
      else { var b = findBody(a.highlight); if (!b) return { error: 'There is nothing called "' + a.highlight + '" on ' + (p ? p.name : 'screen') + '.' }; select(b); }
      buildBrowser();
    }
    var sw = null;
    if (a.show_way !== undefined) {
      var swa = a.show_way;
      if (swa === null || swa === 'off') sw = showWay(null);
      else sw = showWay(swa.issue != null ? swa.issue : swa.lump, swa.way, !!swa.hold);
      if (sw.error) return sw;
    }
    drawNow();
    var st = state(); st.text = describeOpening() + (S.cut.on ? ' Section on.' : '') + (out.section && out.section.note ? ' ' + out.section.note : '') + (S.selected ? ' ' + cap1(S.selected.name) + ' picked out.' : '') +
      (S.hidden.size ? ' Hidden: ' + hiddenList().join(', ') + '.' : '') +
      (sw && sw.showing ? ' Showing issue ' + sw.showing.issue + ' going out its way ' + sw.showing.way + (sw.showing.hold ? ', until told to stop.' : ', once.') : '');
    if (sw) st.show_way = sw.showing;
    say(st.text); return st;
  }
  var CALLS = {
    state: function () { return state(); },
    view: viewCall,
    clicked: function () {      // the last click, and every face marked on the current part (Shift+click adds)
      var p = part(); if (!S.lastClick) return null;
      var out = Object.assign({}, S.lastClick), list = [];
      if (p) p.marks.forEach(function (m) { list.push({ part: p.name, face: m.face, tri: m.tri, point: round(m.point, 4), normal: round(m.normal, 5) }); });
      out.marks = list; return out;
    },
    picture: function () { return api.screenshot(); },
    say: function (a) { say(String(a.text || ''), true); return true; }
  };
  function bridge() {
    var failures = 0, page = Math.random().toString(36).slice(2), loading = Promise.resolve();
    function next() {
      fetch('/bridge/next?page=' + page + '&have=' + encodeURIComponent(S.version == null ? '' : S.version), { cache: 'no-store' })
        .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then(function (msg) {
          failures = 0;
          if (msg.version !== S.version) {
            var v = msg.version; S.version = v;
            // a call that arrives with a new result is answered once that result is on screen
            loading = load('/result/', { version: v }).then(function () { post('/bridge/done', { shown: v }); }, function () { /* said on screen */ });
          }
          if (msg.job) {
            var job = msg.job;
            loading.then(function () {
              if (!CALLS[job.call]) throw new Error('unknown call ' + job.call);
              return CALLS[job.call](job.args || {});
            }).then(function (result) { post('/bridge/done', { n: job.n, result: result }); },
                    function (e) { post('/bridge/done', { n: job.n, error: String(e && e.message || e) }); });
          }
          next();
        })
        .catch(function () { failures++; setTimeout(next, Math.min(5000, 500 * failures)); if (failures === 3) say('Waiting for the Prometheus app…'); });
    }
    next();
  }

  // ---------------------------------------------------------------- window.prometheus
  var api = window.prometheus = {
    load: function (url) { return load(url); },
    state: state,
    setPart: function (i) { return setPart(i); },
    setOpening: function (t) { pause(); setOpening(t); drawNow(); return S.opening; },
    opening: function () { return S.opening; },
    openTo: function (name) { var r = viewCall({ opening: String(name) }); return r.error ? false : S.opening; },
    step: function (n) { stepBy(n == null ? 1 : n); drawNow(); return S.opening; },
    play: play,
    pause: pause,
    view: viewCall,
    setView: function (v, opts) {
      opts = opts || {}; var ms = opts.animate === false ? 0 : 380, p = part();
      if (v === 'home' || v == null) { goHome(ms); return true; }
      if (v === 'pull' && p && p.pull) v = p.pull; else if (typeof v === 'string') v = VIEWS[v.toLowerCase()];
      if (!v) return false; lookFrom(v, ms); return true;
    },
    home: function () { goHome(420); },
    fit: function () { fit(380); },
    highlight: function (name) { var b = name == null ? null : findBody(name); select(b); buildBrowser(); return !!b; },
    show: function (names) { return showHide([].concat(names), false); },
    hide: function (names) { return showHide([].concat(names), true); },
    nav: function (m) { if (m != null) setNav(m); return S.nav; },
    labels: function (on) { if (on != null) setLabels(on); drawNow(); return S.labels; },
    /* the switches: switches() reads them, switches({issues: false, ways: true, labels, allParts}) sets them */
    switches: function (o) { o = o || {}; Object.keys(SWITCHES).forEach(function (k) { if (typeof o[k] === 'boolean') setSwitch(k, o[k]); }); drawNow(); return { labels: S.labels, issues: S.issues, ways: S.ways, allParts: S.allParts }; },
    showWay: function (issue, way, hold) { var r = showWay(issue, way, hold); drawNow(); return r; },
    showAll: function () { showAll(); drawNow(); return shownWords(); },
    palette: function (k) { if (k != null) setPalette(k); drawNow(); return PALETTE; },
    /* open or close an issue row by its number (on = true/false, or toggle); several can be open */
    openIssue: function (no, on) { var p = part(), c = null; if (p) p.caught.forEach(function (x) { if (issueNo(x) === no) c = x; }); if (!c || !hasScore(c)) return false; var r = setOpen(p, c, on); drawNow(); return r; },
    nudge: function (m, opts) { var r = nudge(m, opts); drawNow(); return r; },
    spaceReport: spaceReport,
    spaceInput: function (id, bytes, dt) { if (dt != null) nudged.t = performance.now() - dt * 1000; var r = spaceInput(id, bytes); drawNow(); return r; },
    /* every colour any piece can take, in every palette, checked against rule 1 */
    paletteCheck: function () {
      var out = [];
      Object.keys(PALETTES).forEach(function (k) { var P = PALETTES[k]; Object.keys(P.sets).forEach(function (f) { P.sets[f].forEach(function (h) { var x = hsl(hex(h)); out.push({ palette: +k, family: f, colour: h, hue: Math.round(x[0]), sat: Math.round(x[1] * 100) / 100, bad: forbidden(hex(h)) }); }); }); });
      ['cavity', 'core'].forEach(function (r) { var x = hsl(COLORS[r]); out.push({ palette: 'all', family: r, colour: hexOf(COLORS[r]), hue: Math.round(x[0]), sat: Math.round(x[1] * 100) / 100, bad: forbidden(COLORS[r]) }); });
      return out;
    },
    /* preview(issue number, way number, hold): the ghost for one way, frozen at phase `hold` (0..1) for a picture; preview(null) ends it */
    preview: function (no, way, hold) {
      var p = part(); if (no == null) { stopPreview(); drawNow(); return null; }
      var c = null; if (p) p.caught.forEach(function (x) { if (issueNo(x) === no) c = x; });
      var w = c && c.ways[(way || 1) - 1]; if (!w) return false;
      startPreview(c, w); if (hold != null) { S.prev.hold = hold; S.prev.k = hold; } drawNow(); return true;
    },
    bar: function (open) { if (open != null) setBar(open); drawNow(); return S.barOpen; },
    section: function (a) { var r = section(a); drawNow(); return r; },
    /* draw now, and say how long the last frame took (for timing checks) */
    drawNow: function () { var t0 = performance.now(); drawNow(); return { ms: Math.round((performance.now() - t0) * 100) / 100, cutMs: S.cutMs || 0, glMs: S.glMs || 0, segments: S.cutSegs || 0 }; },
    lastClick: function () { return S.lastClick; },
    /* for checks: where a model point lands on screen (CSS pixels), and what is under a screen point */
    project: function (pt) { return round(toScreen(camera(canvas.clientWidth, canvas.clientHeight), pt), 2); },
    /* for checks: the face of a body nearest a point: how many triangles, flat or not, and how far its normals spread */
    faceNear: function (name, near) {
      var p = part(), b = p && (name === p.name ? p : findBody(name)), it = b && itemOf(b); if (!it) return null;
      var hit = nearestOnMesh(it.mesh, sub(near, it.off)), f = faceAt(it, hit.tri, hit.point), m = it.mesh, worst = 0, F = faceList(it);
      f.tris.forEach(function (t) { worst = Math.max(worst, Math.acos(clamp(Math.abs(dot(triN(m, t), f.n)), -1, 1)) * 180 / Math.PI); });
      return { name: b.name, face: F.ids[hit.tri], tris: f.tris.length, flat: f.flat, normal: round(f.n, 5), spreadDeg: Math.round(worst * 100) / 100, share: Math.round(f.share * 1000) / 1000, gap: Math.round(hit.mm * 1000) / 1000 };
    },
    pickAt: function (x, y) { var h = pick(x, y); return h ? { name: h.body.name, role: h.role, point: round(h.shown, 4), normal: round(h.normal, 5), cap: h.cap, tri: h.tri } : null; },
    mark: mark,
    clickAt: function (x, y) { return clickAt(x, y, false); },
    say: function (t) { say(String(t == null ? '' : t), true); },
    on: function (name, f) { (listeners[name] = listeners[name] || []).push(f); },
    off: function (name, f) { listeners[name] = (listeners[name] || []).filter(function (g) { return g !== f; }); },
    /* A JPEG of the window at most 1100 px wide: the model, the tags, marks and arrows over it, and the line of words. */
    screenshot: function () {
      drawNow();
      var k = Math.min(1, 1100 / canvas.width), W = Math.round(canvas.width * k), H = Math.round(canvas.height * k);
      var c2 = document.createElement('canvas'); c2.width = W; c2.height = H;
      var g = c2.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(canvas, 0, 0, W, H);
      var cw = canvas.clientWidth, ch = canvas.clientHeight, s = W / cw;
      function finish() {
        return c2.toDataURL('image/jpeg', 0.84);
      }
      if (!overlay.childNodes.length) return finish();
      var copy = overlay.cloneNode(true);
      copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); copy.setAttribute('width', cw); copy.setAttribute('height', ch); copy.setAttribute('viewBox', '0 0 ' + cw + ' ' + ch);
      copy.removeAttribute('id');
      var img = new Image();
      return new Promise(function (done) {
        img.onload = function () { g.drawImage(img, 0, 0, W, H); done(finish()); };
        img.onerror = function () { done(finish()); };
        img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy));
      });
    }
  };

  // ---------------------------------------------------------------- start
  var q = new URLSearchParams(location.search);
  try { localStorage.removeItem('pm-palette'); } catch (e) { /* private mode */ }
  setPalette(1);
  (function () {                       // the switches as he left them
    var sw = {}; try { sw = JSON.parse(localStorage.getItem('pm-switches') || '{}') || {}; } catch (e) { sw = {}; }
    Object.keys(SWITCHES).forEach(function (k) { if (typeof sw[k] === 'boolean') setSwitch(k, sw[k]); });
    ['issues', 'ways'].forEach(function (k) { if (q.get(k) === '0' || q.get(k) === '1') setSwitch(k, q.get(k) === '1'); });
    if (q.get('all') === '0' || q.get('all') === '1') setSwitch('allParts', q.get('all') === '1');
  })();
  if (q.get('labels') === '0') setLabels(false);
  if (q.get('bar') === '0') S.barOpen = false; else if (q.get('bar') === '1') S.barOpen = true;
  measure();
  if (q.get('result')) {            // a result folder, without the app
    S.noApp = true;
    load(q.get('result')).then(function () {
      if (q.get('part')) { setPart(q.get('part'), false); goHome(0); }
      if (q.get('opening') != null) { setOpening(+q.get('opening'), true); }
      if (q.get('open')) q.get('open').split(',').forEach(function (n) { api.openIssue(+n, true); });
      if (q.get('highlight')) api.highlight(q.get('highlight'));                   // for pictures: one issue lit
      if (q.get('preview')) { var pv = q.get('preview').split(',').map(Number); api.preview(pv[0], pv[1], pv[2]); }
      if (q.get('zoom')) { cam.halfH /= +q.get('zoom') || 1; }
      drawNow();
    }).catch(function () { /* said on screen */ });
  }
  else { say('Waiting for the Prometheus app…'); bridge(); }
})();
