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
  var ROLE_HEX = { part: '#e2d9c8', caught: '#e5483f', cavity: '#3d7be0', core: '#14a394', slider: '#f2961b', lifter: '#8a5cf0', ejector: '#6cb22a' };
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
  var VERB = { cavity: 'opens', core: 'opens', slider: 'out', lifter: 'out', ejector: 'out' };
  var MOVING = { cavity: 'opening', core: 'opening', slider: 'moving out', lifter: 'moving out', ejector: 'moving out' };
  var DONE = { cavity: 'open', core: 'open', slider: 'out', lifter: 'out', ejector: 'out' };
  var PROPOSED = 0.45;          // guessed pieces never go more solid than this: they are proposals, not decisions

  function variant(c, j) {
    if (!j) return c;
    var mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]), l = (mx + mn) / 2, d = mx - mn, h = 0, s = 0;
    if (d > 1e-6) { s = d / (1 - Math.abs(2 * l - 1)); h = mx === c[0] ? ((c[1] - c[2]) / d) % 6 : mx === c[1] ? (c[2] - c[0]) / d + 2 : (c[0] - c[1]) / d + 4; }
    var step = (Math.ceil(j / 2) - 1) % 3 + 1, sign = j % 2 ? 1 : -1;
    h = (h * 60 + sign * 9 * step + 720) % 360; l = clamp(l + sign * 0.055 * step, 0.25, 0.8);
    var C = (1 - Math.abs(2 * l - 1)) * s, X = C * (1 - Math.abs((h / 60) % 2 - 1)), m = l - C / 2;
    var r = [[C, X, 0], [X, C, 0], [0, C, X], [0, X, C], [X, 0, C], [C, 0, X]][Math.floor(h / 60) % 6];
    return [r[0] + m, r[1] + m, r[2] + m];
  }
  /* The detail letter follows the lump's name (caught-2 is B), so a letter never jumps to another lump when one is freed. */
  function lumpLetter(c, i) {
    var m = /(\d+)\s*$/.exec(c.name || ''), n = m ? Math.max(0, +m[1] - 1) : i, s = '';
    do { s = String.fromCharCode(65 + n % 26) + s; n = Math.floor(n / 26) - 1; } while (n >= 0);
    return s;
  }
  function colorParts(parts) {
    parts.forEach(function (p) {
      p.color = COLORS.part; p.ghostColor = mixc(COLORS.part, THEME.bgTop, THEME.ghost);
      p.pieces.forEach(function (q) { q.color = variant(COLORS[q.role], q.j); });
      // a caught lump is not one more tagged piece: on the model it is quiet, a little warmer than the part,
      // and it carries a detail letter, as a drawing does; the detail view says why and whether there is a way out
      p.caught.forEach(function (c, i) { c.color = mixc(COLORS.part, COLORS.caught, c.ways.length ? 0.32 : 0.5); c.letter = lumpLetter(c, i); });
    });
  }

  // ---------------------------------------------------------------- state
  var canvas = $('view'), overlay = $('overlay'), tag = $('tag');
  var R = new PM.Renderer(canvas);
  var S = {
    url: null, parts: [], cur: 0, version: null, loads: 0,
    opening: 0,               // the timeline. Only the engineer's drag, the keys and buttons, play and a view call change it.
    playing: false, glide: null, playT: 0,
    cut: { on: false, axis: null, n: [1, 0, 0], offset: 0, picked: false },
    selected: null, hover: null, mouse: null,
    lastClick: null, clickSeq: 0, said: '', stepText: '', sceneC: [0, 0, 0], sceneR: 1, timing: [],
    hidden: new Set(),        // 'p:<part>' hides a part and its tooling; 'b:<part>/<body>' one piece or lump
    nav: 'orbit', labels: true, barOpen: (window.innerWidth || 800) >= 640, fromApp: false
  };
  var HOME = { yaw: -0.82, pitch: 0.52 };
  var cam = { target: [0, 0, 0], yaw: HOME.yaw, pitch: HOME.pitch, halfH: 100, tween: null };
  var listeners = {};
  function emit(name, detail) { (listeners[name] || []).forEach(function (f) { try { f(detail); } catch (e) { console.error(e); } }); }
  function part() { return S.parts[S.cur]; }
  function partHidden() { return false; }      // one component at a time: other parts are never drawn, so a part is never hidden
  function bodyHidden(p, b) { return S.hidden.has('b:' + p.name + '/' + b.name); }

  // ---------------------------------------------------------------- words
  function fmt(x) { var s = (Math.abs(x) < 0.005 ? 0 : x).toFixed(1).replace(/\.0$/, ''); return s === '-0' ? '0' : s; }
  /* A direction as the nearest axis and the angle off it: +Z, +Y 15°. */
  function dirText(d) {
    var k = 0; for (var i = 1; i < 3; i++) if (Math.abs(d[i]) > Math.abs(d[k])) k = i;
    var name = (d[k] > 0 ? '+' : '−') + 'XYZ'[k], off = Math.acos(Math.min(1, Math.abs(d[k]))) * 180 / Math.PI;
    return off < 0.5 ? name : name + ' ' + Math.round(off) + '°';
  }
  function movesText(q, sep) { return q.moves.map(function (m) { return dirText(m.dir); }).join(sep || ' then '); }
  function mm3(v) { return (v >= 100 ? Math.round(v).toLocaleString('en-US') : v >= 1 ? v.toFixed(1) : v.toPrecision(2)) + ' mm³'; }
  function cap1(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function lumps(n) { return n + (n === 1 ? ' lump' : ' lumps'); }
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
    $('pills').style.left = (brR + 8) + 'px';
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
  function pieceU(p, i, t) { return clamp(t * p.pieces.length - i, 0, 1); }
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
    var n = p.pieces.length, t = S.opening;
    if (!n) return p.built ? 'No moving pieces.' : summary(p);
    if (t <= 1e-6) return 'Mold closed.';
    if (t >= 1 - 1e-6) return 'Mold open.' + (p.caught.length ? ' ' + lumps(p.caught.length) + (p.caught.length === 1 ? ' stays caught.' : ' stay caught.') : '');
    var x = t * n, i = Math.min(n - 1, Math.floor(x + 1e-6)), u = x - i;
    if (u < 1e-4 && i > 0) return cap1(p.pieces[i - 1].name) + ' ' + DONE[p.pieces[i - 1].role] + '.';
    return cap1(p.pieces[i].name) + ' ' + MOVING[p.pieces[i].role] + '.';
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
  function boundaries() { var p = part(), n = p ? p.pieces.length : 0, out = [0]; for (var i = 1; i <= n; i++) out.push(i / n); return out; }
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
  function play() { var p = part(); if (!p || !p.pieces.length) return; S.glide = null; if (S.opening >= 1 - 1e-6) setOpening(0, true); S.playing = true; S.playT = performance.now(); redraw(); }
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
      var built = {};
      var jobs = (mold.parts || []).map(function (mp, pi) {
        var p = { name: mp.name || 'part ' + (pi + 1), built: true, pull: unit(mp.pull || [0, 0, 1]), seconds: mp.seconds, pieces: [], caught: [], marks: new Map() };
        built[p.name] = p;
        var jobs = [fetchMesh(base + mp.part, used).then(function (m) { p.mesh = m; })], seen = {};
        (mp.pieces || []).forEach(function (q, i) {
          var role = VERB[q.role] ? q.role : 'slider', j = seen[role] = (seen[role] || 0) + 1;
          var piece = { name: q.name || role + '-' + j, role: role, by: q.by || 'pull', as: q.as_decision || null, total: 0, j: j - 1,
            moves: (q.moves || []).map(function (m) { return { dir: unit(m.dir), mm: Math.max(0, +m.mm || 0) }; }) };
          piece.moves.forEach(function (m) { piece.total += m.mm; });
          p.pieces[i] = piece;
          jobs.push(fetchMesh(base + q.mesh, used).then(function (m) { piece.mesh = m; }));
        });
        (mp.caught || []).forEach(function (q, i) {
          var c = { name: q.name || 'caught-' + (i + 1), note: q.note || '', at: q.at || null, ways: q.ways || [], mm3: +q.mm3 || 0 };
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
          var p = { name: fp.name, built: false, pull: fp.pull ? unit(fp.pull) : null, pieces: [], caught: [], marks: new Map() };
          return fetchMesh(base + fp.mesh, used).then(function (m) { p.mesh = m; return p; });
        }));
      }).then(function (parts) { return { mold: mold, parts: parts }; });
    }).then(function (res) {
      if (seq !== S.loads) return state();
      install(res.parts, res.mold, base, first, used);
      S.version = opts.version != null ? opts.version : S.version;
      S.timing.push({ version: S.version, ms: Math.round(performance.now() - t0) });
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
    var n = oldP.pieces.length, m = newP.pieces.length, k, j;
    if (!n || !m || t <= 1e-9 || t >= 1 - 1e-9) return t;
    function at(q) { var key = pieceKey(q); for (var i = 0; i < m; i++) if (pieceKey(newP.pieces[i]) === key) return i; return -1; }
    var x = t * n, i = Math.min(n - 1, Math.floor(x + 1e-9)), u = x - i;
    if (u > 1e-6) { j = at(oldP.pieces[i]); if (j >= 0) return (j + u) / m; }
    for (k = i - 1; k >= 0; k--) { j = at(oldP.pieces[k]); if (j >= 0) return (j + 1) / m; }
    for (k = i; k < n; k++) { j = at(oldP.pieces[k]); if (j >= 0) return j / m; }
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
  }
  function install(parts, mold, base, first, used) {
    var selName = S.selected ? S.selected.name : null, oldPart = part(), oldName = oldPart ? oldPart.name : null;
    meshes.forEach(function (m, k) { if (!used.has(k)) { R.free(m); meshes.delete(k); } });
    if (mold.session !== S.session) { S.hidden.clear(); S.session = mold.session; }     // a new file: everything shows again
    S.parts = parts; S.url = base;
    colorParts(parts);
    var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    parts.forEach(function (p) {
      eachBody(p, function (b) { if (!b.mesh.gpu) R.upload(b.mesh); });
      envelope(p);
      for (var k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p.fullLo[k]); hi[k] = Math.max(hi[k], p.fullHi[k]); }
    });
    if (parts.length) { S.sceneC = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]; S.sceneR = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 || 1; }
    S.cur = 0;
    var want = mold.current || oldName;
    parts.forEach(function (p, i) { if (p.name === want) S.cur = i; });
    S.hover = null; S.selected = selName ? findBody(selName) : null;
    if (!first) S.opening = anchorOpening(oldPart, part(), S.opening);
    buildBrowser(); buildPart(); measure();
    var p = part();
    if (first && p) { cam.target = p.envC.slice(); cam.yaw = HOME.yaw; cam.pitch = HOME.pitch; cam.halfH = fitHalfH(p.envR); cam.tween = null; cam.touched = false; }
    var glide = p && !first && ((oldName && p.name !== oldName) ||      // the agent switched part: the eye goes with it
      (oldPart && !oldPart.built && p.built && !cam.touched));          // its first build, and the eye was never moved: frame the tooling
    S.stepText = describeOpening();
    if (!p) say(mold.said || 'No part is built yet.', true);
    else say(mold.said || summary(p), !!mold.said);
    drawNow();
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
    S.cur = i; S.selected = null; S.hover = null;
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
      var noway = p.caught.filter(function (c) { return !c.ways.length; }).length;
      if (p.caught.length) {
        var ring = el('span', 'ring' + (noway ? ' noway' : ''));
        ring.title = lumps(p.caught.length) + ' caught' + (noway ? ', ' + noway + ' with no way out' : ', each with a way out');
        row.appendChild(ring);
      }
      row.addEventListener('click', function () { setPart(i); });
      list.appendChild(row);
      if (cur && (p.pieces.length || p.caught.length)) {
        var kids = el('div', 'kids');
        p.pieces.concat(p.caught).forEach(function (b) {
          var caught = p.caught.indexOf(b) >= 0, hid = bodyHidden(p, b), k = el('div', 'row' + (hid ? ' off' : '') + (S.selected === b ? ' lit' : ''));
          var chip = el('span', 'chip' + (b.by === 'guess' ? ' guess' : '') + (caught ? ' letter' + (b.ways.length ? '' : ' noway') : ''));
          if (caught) chip.textContent = b.letter; else { chip.style.background = css(b.color); chip.appendChild(icon('r-' + b.role)); }
          k.appendChild(chip);
          k.appendChild(el('span', 'nm', caught ? 'Detail ' + b.letter + ' · ' + b.name : b.name));
          k.title = caught ? b.name + ', caught, ' + mm3(b.mm3) + (b.ways.length ? '' : ', no way out') : b.name + ', ' + b.role + ', goes ' + movesText(b) + (b.by === 'guess' ? ' (proposed)' : '');
          if (caught) k.addEventListener('pointerenter', function () { if (!hid) { S.hover = b; redraw(); } });
          if (caught) k.addEventListener('pointerleave', function () { if (S.hover === b) { S.hover = null; redraw(); } });
          k.appendChild(eyeBtn(hid, hid ? 'Show ' + b.name : 'Hide ' + b.name, function () { toggleHidden('b:' + p.name + '/' + b.name); }));
          k.addEventListener('click', function () { if (!hid) { select(S.selected === b ? null : b); buildBrowser(); syncMarkers(); } });
          kids.appendChild(k);
        });
        list.appendChild(kids);
      }
      var d = el('button', (cur ? 'cur' : '') + (p.caught.length ? ' ring' + (noway ? ' noway' : '') : '') + (off ? ' off' : '')); d.title = p.name;
      d.addEventListener('click', function () { setPart(i); });
      dots.appendChild(d);
    });
    // the switcher in the bottom bar: the same thing, one step at a time
    var sw = $('switch'), p = part();
    sw.hidden = S.parts.length < 2;
    if (p) { $('sw-name').querySelector('b').textContent = p.name; $('sw-name').querySelector('span').textContent = (S.cur + 1) + ' of ' + S.parts.length; $('sw-name').title = p.name; }
    $('sw-prev').disabled = S.cur <= 0; $('sw-next').disabled = S.cur >= S.parts.length - 1;
  }
  function setBar(open) { S.barOpen = !!open; buildBrowser(); measure(); redraw(); }
  $('br-toggle').addEventListener('click', function () { setBar(!S.barOpen); });
  $('sw-prev').addEventListener('click', function () { setPart(S.cur - 1); });
  $('sw-next').addEventListener('click', function () { setPart(S.cur + 1); });

  // ---------------------------------------------------------------- the timeline, the way Fusion's works
  /* One small marker of fixed size per piece, packed from the left. Crossing one marker's width is that piece's
     whole travel, so the playhead stops anywhere. Adding a piece adds a marker and moves no other. */
  var MK = 24, PAD = 8, GAP = 14;
  function headX(t, n) { return PAD - 2 + t * n * MK; }
  function buildPart() {
    var p = part(), marks = $('tl-marks');
    marks.textContent = '';
    var n = p ? p.pieces.length : 0, nc = p ? p.caught.length : 0;
    if (p) p.pieces.forEach(function (q, i) {
      var m = el('div', 'mk' + (q.by === 'guess' ? ' guess' : ''));
      m.style.left = (PAD + i * MK) + 'px';
      m.style.setProperty('--c', css(q.color)); m.style.setProperty('--cg', css(mixc(q.color, [1, 1, 1], 0.7)));
      m.appendChild(icon('r-' + q.role)); m.dataset.i = i; q.mk = m;
      marks.appendChild(m);
    });
    /* Every caught lump too, after the moving pieces and a short gap: red, square, it does not move.
       The playhead's range stays the moving pieces. */
    var c0 = PAD + n * MK + (n ? GAP : 0);
    if (nc && n) { var sep = el('i'); sep.id = 'tl-sep'; sep.style.left = (c0 - GAP / 2 - 2) + 'px'; marks.appendChild(sep); }
    if (p) p.caught.forEach(function (c, k) {
      var m = el('div', 'mk caught' + (c.ways.length ? '' : ' noway')); m.style.left = (c0 + k * MK + 1) + 'px';
      m.textContent = c.letter; m.dataset.c = k; c.mk = m;
      m.title = 'Detail ' + c.letter + ': ' + c.name + ', ' + mm3(c.mm3) + (c.ways.length ? '' : ', no way out');
      marks.appendChild(m);
    });
    $('tl-rail').style.left = (PAD - 2) + 'px'; $('tl-rail').style.width = (n * MK) + 'px';
    $('tl-in').style.width = (c0 + nc * MK + 24) + 'px';
    ['tp-start', 'tp-back', 'tp-play', 'tp-fwd', 'tp-end'].forEach(function (id) { $(id).disabled = !n; });
    $('tl-head').hidden = !n;
    syncMarkers(); syncCut();
  }
  function syncMarkers() {
    var p = part(); if (!p) return;
    p.pieces.concat(p.caught).forEach(function (q) { if (q.mk) { q.mk.classList.toggle('sel', S.selected === q); q.mk.classList.toggle('off', bodyHidden(p, q)); } });
  }
  var lastHead = -1, lastPlay = null;
  function syncTimeline() {
    var p = part(), t = S.opening, n = p ? p.pieces.length : 0, x = headX(t, n);
    $('tl-head').style.left = x + 'px'; $('tl-fill').style.width = (t * n * MK) + 'px';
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
  function findBody(name) {
    var p = part(), hit = null; if (!p || name == null) return null;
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
      var p = part(), n = p ? p.pieces.length : 0; if (!n) return S.opening;
      var x = ev.clientX - tin.getBoundingClientRect().left, t = clamp((x - (PAD - 2)) / (n * MK), 0, 1);
      if (!ev.altKey) { var b = boundaries(); for (var i = 0; i < b.length; i++) if (Math.abs(b[i] - t) * n * MK < 2) t = b[i]; }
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
        if (q && !bodyHidden(p, q)) { select(S.selected === q ? null : q); buildBrowser(); }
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
  function setNav(mode) {
    if (mode === 'fit') { fit(380); return S.nav; }
    if (['orbit', 'pan', 'zoom'].indexOf(mode) < 0) return S.nav;
    S.nav = mode;
    ['orbit', 'pan', 'zoom'].forEach(function (m) { $('nav-' + m).classList.toggle('on', m === mode); });
    canvas.style.cursor = mode === 'pan' ? 'move' : mode === 'zoom' ? 'ns-resize' : '';
    return mode;
  }
  ['orbit', 'pan', 'zoom'].forEach(function (m) { $('nav-' + m).addEventListener('click', function () { setNav(m); }); });
  $('nav-fit').addEventListener('click', function () { cam.touched = true; fit(380); });

  // ---------------------------------------------------------------- the Labels switch
  function setLabels(on) { S.labels = !!on; $('pill-labels').classList.toggle('on', S.labels); redraw(); }
  $('pill-labels').addEventListener('click', function () { setLabels(!S.labels); });

  // ---------------------------------------------------------------- section cut
  function axisVec(a) {
    var p = part();
    if (a === 'x') return [1, 0, 0]; if (a === 'y') return [0, 1, 0]; if (a === 'z') return [0, 0, 1];
    if (a === 'pull' && p && p.pull) {
      var e = basis(cam.yaw, cam.pitch).e, k = dot(e, p.pull), n = sub(e, [p.pull[0] * k, p.pull[1] * k, p.pull[2] * k]);
      if (Math.hypot(n[0], n[1], n[2]) < 0.05) n = cross(p.pull, Math.abs(p.pull[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
      return unit(n);
    }
    return null;
  }
  function cutExtent(n) {
    var p = part(), lo = Infinity, hi = -Infinity;
    for (var i = 0; i < 8; i++) {
      var c = [(i & 1 ? p.closedHi : p.closedLo)[0], (i & 2 ? p.closedHi : p.closedLo)[1], (i & 4 ? p.closedHi : p.closedLo)[2]], s = dot(n, sub(c, p.center));
      lo = Math.min(lo, s); hi = Math.max(hi, s);
    }
    return [lo, hi];
  }
  /* section(false) | section(true) | section('x') | section([nx,ny,nz]) | section({normal, offset, point, flip})
     The normal points at the side taken away. Offset is mm from the middle of the part; point is a place the cut passes. */
  function section(arg) {
    var c = S.cut, p = part(), e = basis(cam.yaw, cam.pitch).e;
    if (arg === false || arg == null || (typeof arg === 'object' && !Array.isArray(arg) && arg.on === false)) { c.on = false; syncCut(); redraw(); return cutState(); }
    if (arg === true) arg = {};
    if (typeof arg === 'string' || Array.isArray(arg)) arg = { normal: arg };
    var nrm = arg.normal;
    if (typeof nrm === 'string') {
      var sign = nrm.charAt(0), a = nrm.toLowerCase().replace(/^[+-]/, ''), v = axisVec(a);
      if (v) { c.axis = a; c.n = sign === '-' ? neg(v) : sign === '+' ? v : dot(v, e) < 0 ? neg(v) : v; }
    } else if (Array.isArray(nrm)) { c.axis = null; c.n = unit(nrm); }
    else if (!c.picked) {
      var best = 'x', bv = 0; ['x', 'y', 'z'].forEach(function (k) { var d = Math.abs(dot(axisVec(k), e)); if (d > bv) { bv = d; best = k; } });
      var v2 = axisVec(best); c.axis = best; c.n = dot(v2, e) < 0 ? neg(v2) : v2;
    }
    c.picked = true;
    if (arg.point && p) c.offset = dot(c.n, sub(arg.point, p.center));
    else if (arg.offset != null) c.offset = +arg.offset || 0;
    else if (Array.isArray(nrm)) c.offset = 0;
    if (arg.flip) { c.n = neg(c.n); c.offset = -c.offset; }
    c.on = true;
    if (p) { var ex = cutExtent(c.n); c.offset = clamp(c.offset, ex[0], ex[1]); }
    syncCut(); redraw(); return cutState();
  }
  function cutState() { var c = S.cut; return { on: c.on, normal: c.n.map(function (x) { return Math.round(x * 1e5) / 1e5; }), offset: Math.round(c.offset * 1000) / 1000, axis: c.axis }; }
  function syncCut() {
    var c = S.cut, p = part();
    $('btn-cut').classList.toggle('on', c.on); $('cut').hidden = !c.on; document.body.classList.toggle('cutting', c.on);
    Array.prototype.forEach.call($('cut-axes').children, function (b) { b.classList.toggle('on', c.on && b.dataset.axis === c.axis); });
    if (c.on && p) { var ex = cutExtent(c.n), s = $('cut-pos'); s.min = ex[0]; s.max = ex[1]; s.step = (ex[1] - ex[0]) / 500 || 0.1; s.value = c.offset; }
  }
  $('btn-cut').addEventListener('click', function () { section(!S.cut.on); say(S.cut.on ? 'Section on. Cut faces are filled.' : 'Section off.'); });
  $('cut-axes').addEventListener('click', function (ev) { var a = ev.target.dataset && ev.target.dataset.axis; if (a) section({ normal: a, offset: 0 }); });
  $('cut-pos').addEventListener('input', function () { S.cut.offset = +this.value; redraw(); });
  $('cut-flip').addEventListener('click', function () { section({ flip: true }); });

  // ---------------------------------------------------------------- what is on screen
  function sceneItems() {
    var p = part(), items = []; if (!p) return items;
    var lit = S.hover || S.selected;
    // one component at a time: only the current part and its tooling are in the scene
    if (partHidden(p)) return items;
    items.push({ mesh: p.mesh, off: [0, 0, 0], color: p.color, alpha: 1, role: 'part', body: p, lit: lit === p });
    p.caught.forEach(function (c) { if (!bodyHidden(p, c)) items.push({ mesh: c.mesh, off: [0, 0, 0], color: c.color, alpha: 1, role: 'caught', body: c, lit: lit === c }); });
    p.pieces.forEach(function (q, i) {
      if (bodyHidden(p, q)) return;
      var u = pieceU(p, i, S.opening);
      items.push({ mesh: q.mesh, off: offsetAt(q, u), color: q.color, alpha: solidness(q, u), role: 'piece', body: q, lit: lit === q, u: u });
    });
    return items;
  }
  function clipPlane() {
    var c = S.cut, p = part(); if (!c.on || !p) return null;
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
      var pp = part(), n = pp ? Math.max(1, pp.pieces.length) : 1, dt = Math.min(0.1, (now - S.playT) / 1000); S.playT = now;
      setOpening(S.opening + dt / (n * 1.6)); if (S.opening >= 1) S.playing = false; moving = true;
    }
    if (!dirty && !moving) return;
    dirty = false;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    R.resize(dpr);
    var W = canvas.clientWidth, H = canvas.clientHeight, p = part();
    if (!W || !H) return;
    if (!p) { R.draw({ cam: camera(W, H), items: [], clip: null, theme: THEME, grid: null }); overlay.textContent = ''; S.rings = []; syncTimeline(); syncDetail(); return; }
    var C = camera(W, H), clip = clipPlane(), items = sceneItems();
    var step = Math.pow(10, Math.round(Math.log10(Math.max(p.fullR, 1) / 12)));
    var floor = p.floor, shadows = [];
    items.forEach(function (it) { if (it.role === 'ghost') floor = Math.min(floor, it.mesh.lo[2]); });
    floor -= p.envR * 0.004;
    items.forEach(function (it) {
      if (it.role === 'ghost') shadows.push({ lo: it.mesh.lo, hi: it.mesh.hi, z: floor, blur: Math.max(1, (it.mesh.hi[0] - it.mesh.lo[0] + it.mesh.hi[1] - it.mesh.lo[1]) * 0.5 * THEME.blur), k: 0.55 });
    });
    if (!partHidden(p)) shadows.push({ lo: p.closedLo, hi: p.closedHi, z: floor, blur: Math.max(1, (p.closedHi[0] - p.closedLo[0] + p.closedHi[1] - p.closedLo[1]) * 0.5 * THEME.blur) });
    var scene = {
      cam: { vp: C.vp, eye: C.eye, right: C.right, up: C.up, pxW: canvas.width, pxH: canvas.height, dpr: dpr, biasNdc: (2 * cam.halfH / H) * 2.0 / C.D },
      items: items, clip: clip, theme: THEME, xray: true, shadows: C.eye[2] > 0.02 ? shadows : [],
      grid: { z: floor, center: [p.fullC[0], p.fullC[1], 0], size: p.fullR * 3.2, step: step }
    };
    if (clip) { scene.capCenter = add(p.center, clip.n, clip.d - dot(clip.n, p.center)); scene.capSize = S.sceneR * 4 + p.envR * 4; }
    R.draw(scene);
    drawAxes(C); drawOverlay(C, scene.items); syncTimeline(); drawTag(C, scene.items); syncDetail();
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
  /* Name tags pinned to the pieces with a short leader. A tag that would overlap one already placed is left out. */
  function drawTags(C, items, g) {
    var p = part(), W = C.W, H = C.H, placed = [], list = [];
    var lim = { l: inset.l + 2, r: W - 96, t: 6, b: H - inset.b };
    items.forEach(function (it) {
      if (it.role === 'ghost' || it.role === 'caught') return;      // a lump has its detail letter instead of a tag
      var b = it.body, k = it.role === 'part' ? 3 : it.role === 'caught' ? 1 : 2;
      if (b === S.selected || b === S.hover) k = 0;
      var text = it.role === 'part' ? p.name + (p.pull ? ' · pull ' + dirText(p.pull) : '') : it.role === 'caught' ? b.name + ' · ' + mm3(b.mm3) : b.name + ' · ' + movesText(b, ' → ');
      var at = toScreen(C, it.role === 'part' ? p.center : add(center(b.mesh), it.off));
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
  function drawOverlay(C, items) {
    overlay.textContent = '';
    var p = part();
    if (S.labels) { var tg = svgEl('g', { 'class': 'tags' }); drawTags(C, items, tg); overlay.appendChild(tg); }
    p.marks.forEach(function (m) {
      var a = toScreen(C, m.point), nx = dot(m.normal, C.right), ny = -dot(m.normal, C.up), g = svgEl('g', { 'class': 'pin' });
      g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: 4.5, fill: 'none', stroke: '#1f2933', 'stroke-width': 1.6 })); g.appendChild(svgEl('circle', { 'class': 'dot', cx: a[0], cy: a[1], r: 1.5, fill: '#1f2933' }));
      var l = Math.hypot(nx, ny);
      if (l > 0.12) g.appendChild(svgEl('line', { stroke: '#1f2933', 'stroke-width': 1.6, 'stroke-linecap': 'round', x1: a[0] + nx / l * 4.5, y1: a[1] + ny / l * 4.5, x2: a[0] + nx * 26 + nx / l * 4.5, y2: a[1] + ny * 26 + ny / l * 4.5 }));
      overlay.appendChild(g);
    });
    drawRings(C, items);
    var b = S.selected || S.hover; if (!b) return;
    var it = null; items.forEach(function (x) { if (x.body === b && x.role !== 'ghost') it = x; }); if (!it) return;
    var g2 = svgEl('g', { 'class': 'way' });
    if (it.role === 'caught') {
      // nothing more on the model: the detail view explains the lump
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
    if (!b || !p) { tag.hidden = true; return; }
    var k = kindOf(b), h = '';
    if (k === 'caught') { tag.hidden = true; return; }          // the detail view is the card for a lump
    if (k === 'ghost') h = '<b>' + esc(b.name) + '</b> <span class="k">part</span><br><span class="k">click to make it current</span>';
    else if (k === 'part') h = '<b>' + esc(b.name) + '</b> <span class="k">part</span><br>' + (b.pull ? 'pull ' + dirText(b.pull) : 'no pull yet');
    else if (k === 'caught') {
      h = '<b class="red">' + esc(b.name) + '</b> <span class="k">caught</span> ' + mm3(b.mm3) +
        (b.ways.length ? '<br>' + b.ways.map(function (w) { return esc(w.kind) + ' ' + dirText(unit(w.dir)) + (w.whole === false ? ' (part of it)' : ''); }).join('<br>') : '<br>no proved way out') +
        (b.note ? '<div class="note">' + esc(b.note) + '</div>' : '');
    } else {
      h = '<b>' + esc(b.name) + '</b> <span class="k">' + b.role + '</span><br>goes ' + movesText(b) + ', ' + fmt(b.total) + ' mm' +
        '<br>' + (b.by === 'guess' ? '<span class="prop">proposed by the engine</span>' : b.by === 'pull' ? '<span class="k">from the pull</span>' : '<span class="k">decision ' + esc(b.by) + '</span>');
    }
    tag.innerHTML = h; tag.hidden = false;
    var at;
    if (S.hover && S.mouse) at = [S.mouse[0] + 14, S.mouse[1] + 14];
    else { var it = null; items.forEach(function (x) { if (x.body === b) it = x; }); at = toScreen(C, add(k === 'part' || k === 'ghost' ? center(b.mesh) : center(b.mesh), it ? it.off : [0, 0, 0])); at = [at[0] + 16, at[1] - 10]; }
    var W = canvas.clientWidth, H = canvas.clientHeight, w = tag.offsetWidth, hh = tag.offsetHeight;
    tag.style.left = clamp(at[0], 4, W - w - 4) + 'px'; tag.style.top = clamp(at[1], 4, H - hh - 60) + 'px';
  }

  // ---------------------------------------------------------------- caught steel as drawing details
  /* On the model each lump is a callout ring with its detail letter. The detail view is a flat cut through one lump,
     taken in the plane that holds the pull and the lump's best way out (with no way out, the plane square to the eye
     that holds the pull). Part hatched, caught steel filled, the pull drawn into the part, the way out drawn clear.
     Only one detail shows: the lump under the mouse, else the selected one, else the pinned one. */
  var DT = { cache: new Map(), shownKey: null, pinned: null, holding: null, W: 316, HDR: 34, DH: 204 };
  var INK = '#1f2933', RED = '#e5483f', GO = '#12804f';
  function detailLump() {
    var p = part(); if (!p) return null;
    function ok(b) { return b && p.caught.indexOf(b) >= 0 && !bodyHidden(p, b) ? b : null; }
    function named(x) { var f = null; if (x && x.part === p.name) p.caught.forEach(function (c) { if (c.name === x.name) f = c; }); return f; }
    return ok(S.hover) || ok(named(DT.holding)) || ok(S.selected) || ok(named(DT.pinned));
  }
  /* A plane cut through a mesh, as 2D segments [x0, y0, x1, y1, ...] in mm on the plane's own axes u, v about o. */
  function sliceMesh(mesh, off, o, u, v, n) {
    var tri = mesh.tri, out = [], d0 = dot(n, sub(o, off)) + 0.000137, pts = [0, 0, 0, 0], k = 0;
    var ox = o[0] - off[0], oy = o[1] - off[1], oz = o[2] - off[2];
    function edge(a, sa, b, sb) {
      if ((sa > 0) === (sb > 0)) return;
      var f = sa / (sa - sb), x = tri[a] + (tri[b] - tri[a]) * f - ox, y = tri[a + 1] + (tri[b + 1] - tri[a + 1]) * f - oy, z = tri[a + 2] + (tri[b + 2] - tri[a + 2]) * f - oz;
      pts[k++] = x * u[0] + y * u[1] + z * u[2]; pts[k++] = x * v[0] + y * v[1] + z * v[2];
    }
    for (var t = 0, p = 0; t < mesh.nT; t++, p += 9) {
      var s0 = n[0] * tri[p] + n[1] * tri[p + 1] + n[2] * tri[p + 2] - d0, s1 = n[0] * tri[p + 3] + n[1] * tri[p + 4] + n[2] * tri[p + 5] - d0, s2 = n[0] * tri[p + 6] + n[1] * tri[p + 7] + n[2] * tri[p + 8] - d0;
      if ((s0 > 0 && s1 > 0 && s2 > 0) || (s0 <= 0 && s1 <= 0 && s2 <= 0)) continue;
      k = 0; edge(p, s0, p + 3, s1); edge(p + 3, s1, p + 6, s2); edge(p + 6, s2, p, s0);
      if (k === 4) out.push(pts[0], pts[1], pts[2], pts[3]);
    }
    return out;
  }
  /* The first crossing of a ray (ox, oy) + t (dx, dy) with the segments, beyond a hair. */
  function rayHit(segs, ox, oy, dx, dy) {
    var best = Infinity;
    for (var i = 0; i < segs.length; i += 4) {
      var ax = segs[i], ay = segs[i + 1], ex = segs[i + 2] - ax, ey = segs[i + 3] - ay, den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-12) continue;
      var wx = ax - ox, wy = ay - oy, t = (wx * ey - wy * ex) / den, s = (wx * dy - wy * dx) / den;
      if (s >= 0 && s <= 1 && t > 1e-4 && t < best) best = t;
    }
    return best;
  }
  function detailOf(c) {
    var p = part(), key = p.name + '/' + c.name + '/' + (c.mesh.key || '') + '/' + (p.mesh.key || '');
    var D = DT.cache.get(key); if (D) return D;
    var P = p.pull, at = c.at || center(c.mesh), best = c.ways[0] || null, u = null;
    if (best) { var w = unit(best.dir); u = sub(w, [P[0] * dot(w, P), P[1] * dot(w, P), P[2] * dot(w, P)]); if (Math.hypot(u[0], u[1], u[2]) < 0.2) u = null; }
    if (!u) {        // no way out: the plane that holds the pull, as square to the eye as it can be
      var r = basis(cam.yaw, cam.pitch).r; u = sub(r, [P[0] * dot(r, P), P[1] * dot(r, P), P[2] * dot(r, P)]);
      if (Math.hypot(u[0], u[1], u[2]) < 0.2) u = cross(P, Math.abs(P[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
    }
    u = unit(u); var v = P.slice(), n = unit(cross(u, v));
    D = { key: key, at: at, u: u, v: v, n: n, lump: sliceMesh(c.mesh, [0, 0, 0], at, u, v, n), part: sliceMesh(p.mesh, [0, 0, 0], at, u, v, n), steel: [] };
    p.pieces.forEach(function (q) { if ((q.role === 'cavity' || q.role === 'core') && q.mesh) D.steel.push({ role: q.role, color: q.color, segs: sliceMesh(q.mesh, [0, 0, 0], at, u, v, n) }); });
    // how big the lump is here, from the middle of it out to its own faces
    var f = Math.cbrt(Math.max(c.mm3, 1e-9)) / 2, ex = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(function (d) { var t = rayHit(D.lump, 0, 0, d[0], d[1]); return isFinite(t) ? t : f; });
    var loc = Math.max(ex[0] + ex[1], ex[2] + ex[3]) / 2;
    D.cx = (ex[0] - ex[1]) / 2; D.cy = (ex[2] - ex[3]) / 2;
    D.half = Math.min(Math.max(loc * 2.4, f * 0.6), p.mesh.diag * 0.6);
    DT.cache.set(key, D);
    if (DT.cache.size > 60) DT.cache.delete(DT.cache.keys().next().value);
    return D;
  }
  function wayText(c, w) {
    var d = dirText(unit(w.dir)), s = w.kind + ' ' + d;
    if (w.kind === 'lifter') s += ', ' + fmt(w.step_mm || 0) + ' mm, then out with the ' + (w.leaves_with || 'cavity');
    if (w.whole === false) s += '; frees ' + mm3(w.frees_mm3 || 0) + ' of ' + mm3(c.mm3);
    return s;
  }
  function niceLen(x) { var e = Math.pow(10, Math.floor(Math.log10(x))), m = x / e; return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * e; }
  function wrap(g, text, w) {
    var words = String(text).split(/\s+/), lines = [], cur = '';
    words.forEach(function (wd) { var t = cur ? cur + ' ' + wd : wd; if (g.measureText(t).width > w && cur) { lines.push(cur); cur = wd; } else cur = t; });
    if (cur) lines.push(cur); return lines;
  }
  /* Fill the inside of closed section loops by rows: the even-odd rule, no stitching needed. */
  function spanPath(px, top, bot, step) {
    var path = new Path2D(), xs = [];
    for (var y = top + step / 2; y < bot; y += step) {
      xs.length = 0;
      for (var i = 0; i < px.length; i += 4) { var y0 = px[i + 1], y1 = px[i + 3]; if ((y0 <= y) !== (y1 <= y)) xs.push(px[i] + (px[i + 2] - px[i]) * (y - y0) / (y1 - y0)); }
      if (xs.length < 2) continue;
      xs.sort(function (a, b) { return a - b; });
      for (var k = 0; k + 1 < xs.length; k += 2) path.rect(xs[k], y - step / 2, xs[k + 1] - xs[k], step + 0.02);
    }
    return path;
  }
  function inkArrow(g, pts, col, w, head) {
    g.strokeStyle = col; g.fillStyle = col; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round';
    g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (var i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]); g.stroke();
    var a = pts[pts.length - 2], b = pts[pts.length - 1], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l, h = head || 9;
    g.beginPath(); g.moveTo(b[0] + ux * 2, b[1] + uy * 2); g.lineTo(b[0] - ux * h - uy * h * 0.5, b[1] - uy * h + ux * h * 0.5); g.lineTo(b[0] - ux * h + uy * h * 0.5, b[1] - uy * h - ux * h * 0.5); g.closePath(); g.fill();
  }
  function label(g, text, x, y, col, align) {
    g.font = '600 10.5px ' + FONT; g.textAlign = align || 'left'; g.textBaseline = 'middle';
    g.lineWidth = 3.5; g.strokeStyle = 'rgba(255,255,255,0.95)'; g.strokeText(text, x, y); g.fillStyle = col; g.fillText(text, x, y);
  }
  function renderDetail(c, D) {
    var p = part(), cv = $('dt-cv'), W = DT.W, HDR = DT.HDR, DH = DT.DH, dpr = Math.min(window.devicePixelRatio || 1, 2), g = cv.getContext('2d');
    var noway = !c.ways.length, best = c.ways[0] || null;
    // the words under the drawing, measured first so the canvas is the right height
    g.font = '600 11.5px ' + FONT;
    var head = noway ? 'No proved way out.' : 'Way out: ' + wayText(c, best);
    var l1 = wrap(g, head, W - 34);
    g.font = '11px ' + FONT;
    var others = c.ways.slice(1).map(function (w) { return w.kind + ' ' + dirText(unit(w.dir)); });
    var l2 = others.length ? wrap(g, 'Also proved: ' + others.join(', ') + '.', W - 24) : [];
    var l3 = c.note ? wrap(g, c.note, W - 24) : [];
    var FH = 10 + l1.length * 15 + l2.length * 14 + l3.length * 14 + 30, H = HDR + DH + FH;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.width = W + 'px'; cv.style.height = H + 'px';
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, W, H);
    // header: the detail letter, as on a drawing
    g.beginPath(); g.arc(19, HDR / 2 + 1, 11, 0, 7);
    g.fillStyle = noway ? RED : '#fff'; g.fill(); g.lineWidth = 1.6; g.strokeStyle = noway ? RED : INK; g.stroke();
    g.font = '700 12.5px ' + FONT; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = noway ? '#fff' : INK; g.fillText(c.letter, 19, HDR / 2 + 1.5);
    g.textAlign = 'left'; g.fillStyle = INK; g.font = '700 12px ' + FONT; g.fillText('DETAIL ' + c.letter, 38, HDR / 2 - 5);
    g.font = '11px ' + FONT; g.fillStyle = '#5d6975'; g.fillText(c.name + ' · ' + mm3(c.mm3) + ' · ' + p.name, 38, HDR / 2 + 9);
    g.fillStyle = 'rgba(22,32,46,0.10)'; g.fillRect(0, HDR - 1, W, 1);
    // the drawing
    var top = HDR, s = Math.min(W, DH) / (2 * D.half), X0 = W / 2, Y0 = top + DH / 2;
    function X(x) { return X0 + (x - D.cx) * s; } function Y(y) { return Y0 - (y - D.cy) * s; }
    function px(segs) { var o = new Float32Array(segs.length); for (var i = 0; i < segs.length; i += 2) { o[i] = X(segs[i]); o[i + 1] = Y(segs[i + 1]); } return o; }
    function outline(pp, col, w) { g.strokeStyle = col; g.lineWidth = w; g.beginPath(); for (var i = 0; i < pp.length; i += 4) { g.moveTo(pp[i], pp[i + 1]); g.lineTo(pp[i + 2], pp[i + 3]); } g.stroke(); }
    var step = 1 / dpr;
    g.save(); g.beginPath(); g.rect(0, top, W, DH); g.clip();
    g.fillStyle = noway ? '#fff7f6' : '#fbfcfd'; g.fillRect(0, top, W, DH);
    D.steel.forEach(function (st) {           // the cavity and the core, closed, faintly: where the steel around the lump goes
      var pp = px(st.segs), col = st.color;
      g.fillStyle = 'rgba(' + Math.round(col[0] * 255) + ',' + Math.round(col[1] * 255) + ',' + Math.round(col[2] * 255) + ',0.10)'; g.fill(spanPath(pp, top, top + DH, step));
      outline(pp, 'rgba(' + Math.round(col[0] * 255) + ',' + Math.round(col[1] * 255) + ',' + Math.round(col[2] * 255) + ',0.45)', 0.8);
    });
    var partPx = px(D.part), partPath = spanPath(partPx, top, top + DH, step);
    g.fillStyle = '#f3eee4'; g.fill(partPath);
    g.save(); g.clip(partPath); g.strokeStyle = 'rgba(60,52,44,0.55)'; g.lineWidth = 0.9; g.beginPath();
    for (var hx = -DH; hx < W + DH; hx += 5.5) { g.moveTo(hx, top + DH); g.lineTo(hx + DH, top); } g.stroke(); g.restore();
    outline(partPx, INK, 1.3);
    var lumpPx = px(D.lump);
    g.fillStyle = RED; g.fill(spanPath(lumpPx, top, top + DH, step)); outline(lumpPx, '#a3261f', 1.2);
    // arrows from the middle of the lump. The pull, both ways, runs into the part; the way out runs clear.
    var O = [X(0), Y(0)], edgeT = function (dx, dy) {       // mm from the lump's middle to the edge of the drawing, along a direction
      var tx = dx > 1e-9 ? (W - 10 - O[0]) / (dx * s) : dx < -1e-9 ? (10 - O[0]) / (dx * s) : Infinity;
      var ty = dy > 1e-9 ? (O[1] - top - 10) / (dy * s) : dy < -1e-9 ? (O[1] - top - DH + 10) / (dy * s) : Infinity;
      return Math.min(tx, ty);
    };
    function blocked(dx, dy, text) {
      var t = rayHit(D.part, 0, 0, dx, dy), lim = edgeT(dx, dy);
      if (!(t < lim)) {           // nothing in the way in this cut
        g.setLineDash([3, 3]); inkArrow(g, [O, [O[0] + dx * lim * s, O[1] - dy * lim * s]], '#98a2ad', 1.3, 7); g.setLineDash([]);
        return;
      }
      var hit = [O[0] + dx * t * s, O[1] - dy * t * s], deep = Math.min(14, Math.max(8, lim * s - t * s - 2)), tip = [hit[0] + dx * deep, hit[1] - dy * deep];
      g.lineWidth = 5; g.strokeStyle = 'rgba(255,255,255,0.95)'; g.lineCap = 'round'; g.beginPath(); g.moveTo(O[0], O[1]); g.lineTo(tip[0], tip[1]); g.stroke();
      inkArrow(g, [O, tip], INK, 1.8, 8);
      // a stop where the arrow meets the part: a red bar across it, with a white edge
      g.lineCap = 'butt'; g.beginPath(); g.moveTo(hit[0] - dy * 8, hit[1] - dx * 8); g.lineTo(hit[0] + dy * 8, hit[1] + dx * 8);
      g.strokeStyle = '#fff'; g.lineWidth = 5.5; g.stroke(); g.strokeStyle = '#c0231b'; g.lineWidth = 3; g.stroke();
      if (text) {          // the words go on the side away from the way out
        var side = wayX >= 0 ? -1 : 1;
        label(g, text, hit[0] + side * 12, hit[1] + (dy > 0 ? -6 : 6), INK, side < 0 ? 'right' : 'left');
      }
    }
    var pw = dirText(p.pull), pn = dirText(neg(p.pull)), wayX = best ? 1 : 1;
    blocked(0, 1, 'cavity ' + pw + ' blocked'); blocked(0, -1, 'core ' + pn + ' blocked');
    if (noway) { blocked(1, 0, null); blocked(-1, 0, null); }
    c.ways.forEach(function (w, i) {
      var d = unit(w.dir), dx = dot(d, D.u), dy = dot(d, D.v);
      if (Math.abs(dot(d, D.n)) > 0.1 || Math.hypot(dx, dy) < 0.2) return;          // not in this cut
      var col = i ? 'rgba(18,128,79,0.45)' : GO, lw = i ? 1.4 : 2.6, pts = [O], txt = i ? null : w.kind + ' ' + dirText(d);
      if (w.kind === 'lifter') {
        var st = Math.max((w.step_mm || 0) * s, 10), c1 = [O[0] + dx * st, O[1] - dy * st], up = w.leaves_with === 'core' ? -1 : 1;
        var lim2 = up > 0 ? c1[1] - top - 12 : top + DH - 12 - c1[1];
        pts.push(c1, [c1[0], c1[1] - up * lim2]);
      } else pts.push([O[0] + dx * edgeT(dx, dy) * s, O[1] - dy * edgeT(dx, dy) * s]);
      g.lineWidth = lw + 3.5; g.strokeStyle = 'rgba(255,255,255,0.9)'; g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (var k = 1; k < pts.length; k++) g.lineTo(pts[k][0], pts[k][1]); g.stroke();
      if (w.whole === false) g.setLineDash([6, 3]);          // it frees only a share of the lump
      inkArrow(g, pts, col, lw, i ? 7 : 10); g.setLineDash([]);
      if (txt) { var e = pts[pts.length - 1]; label(g, txt, e[0] + (e[0] > W - 90 ? -8 : 8), e[1] + (pts.length > 2 ? 4 : -11), GO, e[0] > W - 90 ? 'right' : 'left'); }
    });
    // the middle of the lump
    g.beginPath(); g.arc(O[0], O[1], 2.6, 0, 7); g.fillStyle = '#fff'; g.fill(); g.lineWidth = 1.2; g.strokeStyle = '#7d1d18'; g.stroke();
    // scale bar
    var bar = niceLen(D.half * 0.45), bw = bar * s, by = top + DH - 12;
    g.strokeStyle = INK; g.lineWidth = 1.2; g.beginPath(); g.moveTo(10, by - 3); g.lineTo(10, by + 3); g.moveTo(10, by); g.lineTo(10 + bw, by); g.moveTo(10 + bw, by - 3); g.lineTo(10 + bw, by + 3); g.stroke();
    label(g, (bar < 1 ? bar.toPrecision(1) : fmt(bar)) + ' mm', 16 + bw, by, INK);
    g.restore();
    if (noway) { g.strokeStyle = RED; g.lineWidth = 2; g.strokeRect(1, top + 1, W - 2, DH - 2); }
    g.fillStyle = 'rgba(22,32,46,0.10)'; g.fillRect(0, top + DH, W, 1);
    // the words
    var y = top + DH + 14;
    if (noway) { g.beginPath(); g.arc(17, y, 5.5, 0, 7); g.fillStyle = RED; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 1.6; g.beginPath(); g.moveTo(14.5, y - 2.5); g.lineTo(19.5, y + 2.5); g.moveTo(19.5, y - 2.5); g.lineTo(14.5, y + 2.5); g.stroke(); }
    else { inkArrow(g, [[11, y], [22, y]], GO, 2, 6); }
    g.textAlign = 'left'; g.textBaseline = 'middle'; g.font = '600 11.5px ' + FONT; g.fillStyle = noway ? '#b8312a' : GO;
    l1.forEach(function (t) { g.fillText(t, 30, y); y += 15; });
    g.font = '11px ' + FONT; g.fillStyle = '#3d4853'; l2.forEach(function (t) { g.fillText(t, 12, y); y += 14; });
    g.fillStyle = '#5d6975'; l3.forEach(function (t) { g.fillText(t, 12, y); y += 14; });
    // legend and caption
    y += 6; var lx = 12;
    function sw(fill, hatch, text) {
      g.fillStyle = fill; g.fillRect(lx, y - 5, 12, 10);
      if (hatch) { g.save(); g.beginPath(); g.rect(lx, y - 5, 12, 10); g.clip(); g.strokeStyle = 'rgba(60,52,44,0.6)'; g.lineWidth = 0.8; g.beginPath(); for (var k = -10; k < 14; k += 4) { g.moveTo(lx + k, y + 5); g.lineTo(lx + k + 10, y - 5); } g.stroke(); g.restore(); }
      g.strokeStyle = 'rgba(31,41,51,0.6)'; g.lineWidth = 0.8; g.strokeRect(lx + 0.5, y - 4.5, 11, 9);
      g.fillStyle = '#5d6975'; g.font = '10.5px ' + FONT; g.fillText(text, lx + 16, y); lx += 16 + g.measureText(text).width + 10;
    }
    sw('#f3eee4', true, 'part'); sw(RED, false, 'caught steel');
    g.font = '600 10px ' + FONT; g.fillStyle = '#98a2ad'; g.textAlign = 'right';
    g.fillText('SECTION ' + c.letter + '–' + c.letter + (best ? ', pull and way out' : ', holds the pull'), W - 10, y);
    g.textAlign = 'left';
  }
  function syncDetail() {
    var box = $('detail'), c = detailLump();
    if (!c) { box.hidden = true; DT.shownKey = null; return; }
    var D = detailOf(c), key = D.key + '|' + c.ways.length + '|' + (c.note || '');
    if (DT.shownKey !== key) { DT.shownKey = key; renderDetail(c, D); }
    box.hidden = false;
    var pinned = !!(DT.pinned && DT.pinned.part === part().name && DT.pinned.name === c.name);
    box.classList.toggle('pinned', pinned); $('dt-pin').classList.toggle('on', pinned);
    $('dt-pin').title = pinned ? 'Unpin this detail' : 'Pin this detail: it stays when the mouse moves away';
  }
  $('dt-pin').addEventListener('click', function () {
    var c = detailLump(); if (!c) return;
    var on = DT.pinned && DT.pinned.part === part().name && DT.pinned.name === c.name;
    DT.pinned = on ? null : { part: part().name, name: c.name }; redraw();
  });
  $('dt-save').addEventListener('click', function () {
    var c = detailLump(); if (!c) return;
    var a = document.createElement('a'); a.href = $('dt-cv').toDataURL('image/png');
    a.download = 'detail-' + c.letter + '-' + part().name.replace(/[^\w.-]+/g, '-') + '-' + c.name + '.png'; a.click();
  });
  $('detail').addEventListener('pointerenter', function () { var c = detailLump(); DT.holding = c ? { part: part().name, name: c.name } : null; });
  $('detail').addEventListener('pointerleave', function () { DT.holding = null; redraw(); });
  /* The callout rings on the model: a thin ink ring and a letter where there is a way out; red, doubled and
     filled where there is none. The lump in the detail view also gets its cut line, dash-dot, through the ring. */
  function drawRings(C, items) {
    var p = part(), shown = detailLump(), g = svgEl('g', { 'class': 'rings' }), pxmm = C.H / (2 * C.hh);
    S.rings = [];
    p.caught.forEach(function (c) {
      if (bodyHidden(p, c)) return;
      var at = c.at || center(c.mesh), s = toScreen(C, at), noway = !c.ways.length, on = c === shown || c === S.selected;
      var r = clamp(Math.cbrt(Math.max(c.mm3, 1e-9)) * 0.45 * pxmm + 5, 9, 22);
      if (c === shown) {
        var D = detailOf(c), du = [dot(D.u, C.right), -dot(D.u, C.up)], dl = Math.hypot(du[0], du[1]);
        if (dl > 0.15) {
          var L = r + 26, ux = du[0] / dl, uy = du[1] / dl;
          g.appendChild(svgEl('line', { x1: s[0] - ux * L, y1: s[1] - uy * L, x2: s[0] + ux * L, y2: s[1] + uy * L, stroke: INK, 'stroke-width': 1.1, 'stroke-dasharray': '9 3 2 3', opacity: 0.8 }));
          [-1, 1].forEach(function (k) {
            var ex = s[0] + ux * (L + 7) * k, ey = s[1] + uy * (L + 7) * k;
            g.appendChild(svgEl('text', { x: ex, y: ey + 4, 'text-anchor': 'middle', fill: INK, stroke: '#fff', 'stroke-width': 3, 'paint-order': 'stroke', 'font-family': FONT, 'font-size': 10.5, 'font-weight': 700 }, c.letter));
          });
        }
      }
      if (noway) g.appendChild(svgEl('circle', { cx: s[0], cy: s[1], r: r + 3.5, fill: 'none', stroke: RED, 'stroke-width': 1, opacity: 0.8 }));
      g.appendChild(svgEl('circle', { cx: s[0], cy: s[1], r: r, fill: 'none', stroke: '#ffffff', 'stroke-width': on ? 4.5 : 3.5, opacity: 0.85 }));
      g.appendChild(svgEl('circle', { cx: s[0], cy: s[1], r: r, fill: 'none', stroke: on ? '#2f6bff' : noway ? RED : INK, 'stroke-width': on ? 2 : noway ? 1.8 : 1.2 }));
      var k2 = Math.SQRT1_2, bx = s[0] + (r + 10) * k2, by = s[1] - (r + 10) * k2;
      g.appendChild(svgEl('line', { x1: s[0] + r * k2, y1: s[1] - r * k2, x2: bx - 6 * k2, y2: by + 6 * k2, stroke: noway ? RED : INK, 'stroke-width': 1 }));
      g.appendChild(svgEl('circle', { cx: bx, cy: by, r: 8, fill: noway ? RED : '#ffffff', stroke: on ? '#2f6bff' : noway ? RED : INK, 'stroke-width': on ? 1.8 : 1.2 }));
      g.appendChild(svgEl('text', { x: bx, y: by + 3.6, 'text-anchor': 'middle', fill: noway ? '#ffffff' : INK, 'font-family': FONT, 'font-size': c.letter.length > 1 ? 8.5 : 10.5, 'font-weight': 700 }, c.letter));
      S.rings.push({ c: c, x: s[0], y: s[1], r: r, bx: bx, by: by });
    });
    overlay.appendChild(g);
  }
  function ringAt(x, y) {
    var hit = null, bd = Infinity;
    (S.rings || []).forEach(function (q) {
      var d = Math.min(Math.hypot(x - q.x, y - q.y) <= q.r + 3 ? 0 : Infinity, Math.hypot(x - q.bx, y - q.by) <= 10 ? 0 : Infinity);
      var dc = Math.hypot(x - q.x, y - q.y);
      if (d === 0 && dc < bd) { bd = dc; hit = q.c; }
    });
    return hit;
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
    if (chosen.cap) n = clip.n.slice(); else { var tn = it.mesh.triNormal; n = [tn[chosen.tri * 3], tn[chosen.tri * 3 + 1], tn[chosen.tri * 3 + 2]]; }
    return { item: it, body: it.body, role: it.role, shown: shown, point: sub(shown, it.off), normal: n, tri: chosen.cap ? -1 : chosen.tri, cap: !!chosen.cap, partIndex: it.role === 'ghost' ? it.partIndex : S.cur };
  }
  function refreshMarks(p) {
    var m = p.mesh, bytes = new Uint8Array(m.nT * 3);
    if (p.marks.size) for (var t = 0; t < m.nT; t++) if (p.marks.has(m.faceOf[t])) bytes[t * 3] = bytes[t * 3 + 1] = bytes[t * 3 + 2] = 255;
    R.setMarks(m, bytes);
  }
  function round(v, n) { var k = Math.pow(10, n); return v.map(function (x) { return Math.round(x * k) / k; }); }
  /* A click: on the part it marks the face; on a piece or a lump it selects it; on another part it makes that part
     current. Never moves the timeline. */
  function clickAt(px, py, keep) {
    var h = pick(px, py);
    if (!h) { if (S.selected) { select(null); buildBrowser(); } return null; }
    if (h.role === 'ghost') { setPart(h.partIndex); return null; }
    var p = part(), face = h.cap ? null : h.item.mesh.faceOf[h.tri];
    var rec = { seq: ++S.clickSeq, part: p.name, kind: h.role, name: h.body.name, point: round(h.point, 4), normal: round(h.normal, 5),
      face: face, onCut: h.cap, opening: S.opening };
    if (h.role === 'part') {
      S.selected = null;
      if (!h.cap) {
        var had = p.marks.has(face);
        if (!keep) p.marks.clear();
        if (had) p.marks.delete(face); else p.marks.set(face, { face: face, point: h.point, normal: h.normal });
        refreshMarks(p);
        say(had ? 'Mark taken off ' + p.name + '.' : 'Face marked on ' + p.name + ', facing ' + dirText(h.normal) + '.');
      } else say(cap1(p.name) + ', on the cut.');
    } else {
      select(h.body === S.selected ? null : h.body);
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
    var face = p.mesh.faceOf[t], tn = p.mesh.triNormal;
    if (!arg.keep) p.marks.clear();
    var m = { face: face, point: arg.point.slice(0, 3), normal: [tn[t * 3], tn[t * 3 + 1], tn[t * 3 + 2]] };
    p.marks.set(face, m); refreshMarks(p); redraw();
    return { part: p.name, face: face, point: m.point, normal: round(m.normal, 5) };
  }

  // ---------------------------------------------------------------- the mouse on the model
  (function () {
    var drag = null, touches = new Map(), pinch = null, hoverT = 0;
    canvas.addEventListener('contextmenu', function (ev) { ev.preventDefault(); });
    canvas.addEventListener('pointerdown', function (ev) {
      canvas.focus({ preventScroll: true });
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic */ }
      touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (ev.pointerType === 'touch' && touches.size === 2) { drag = null; pinch = pinchNow(); return; }
      // a plain left drag does what the lit navigation button says; Shift+drag pans, the middle button pans (Shift: orbit), right pans
      var mode = ev.button === 0 ? (ev.shiftKey ? 'pan' : S.nav) : ev.button === 1 ? (ev.shiftKey ? 'orbit' : 'pan') : 'pan';
      var r0 = canvas.getBoundingClientRect();
      drag = { x: ev.clientX, y: ev.clientY, lx: ev.clientX, ly: ev.clientY, button: ev.button, mode: mode, moved: false, keep: ev.shiftKey || ev.ctrlKey || ev.metaKey,
        zx: ev.clientX - r0.left, zy: ev.clientY - r0.top };
      ev.preventDefault();
    });
    function pinchNow() { var a = Array.from(touches.values()); return { d: Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1]) || 1, x: (a[0][0] + a[1][0]) / 2, y: (a[0][1] + a[1][1]) / 2 }; }
    function pan(dx, dy) { var B = basis(cam.yaw, cam.pitch), k = 2 * cam.halfH / canvas.clientHeight; cam.target = add(add(cam.target, B.r, -dx * k), B.u, dy * k); }
    function zoomAt(px, py, f) {
      var C = camera(canvas.clientWidth, canvas.clientHeight), x = ((px / C.W) * 2 - 1 - C.sx) * C.hw, y = ((1 - py / C.H) * 2 - 1 - C.sy) * C.hh;
      var nh = clamp(cam.halfH * f, S.sceneR * 0.004, S.sceneR * 12); f = nh / cam.halfH;
      cam.target = add(add(cam.target, C.right, x * (1 - f)), C.up, y * (1 - f)); cam.halfH = nh;
    }
    canvas.addEventListener('pointermove', function (ev) {
      var r = canvas.getBoundingClientRect();
      S.mouse = [ev.clientX - r.left, ev.clientY - r.top];
      if (touches.has(ev.pointerId)) touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pinch && touches.size === 2) { var nw = pinchNow(); cam.tween = null; pan(nw.x - pinch.x, nw.y - pinch.y); zoomAt(nw.x - r.left, nw.y - r.top, pinch.d / nw.d); pinch = nw; redraw(); return; }
      if (!drag) {                                   // hover: what is under the mouse, a few times a second
        var now = performance.now(); if (now - hoverT < 70 || !part()) return; hoverT = now;
        var rc = ringAt(S.mouse[0], S.mouse[1]), h = rc ? null : pick(S.mouse[0], S.mouse[1]), b = rc || (h ? h.body : null);
        if (b !== S.hover) { S.hover = b; redraw(); } else if (b) drawTag(camera(canvas.clientWidth, canvas.clientHeight), sceneItems());
        return;
      }
      var dx = ev.clientX - drag.lx, dy = ev.clientY - drag.ly;
      if (!drag.moved && Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y) < 4) return;
      if (!drag.moved) { drag.moved = true; cam.tween = null; cam.touched = true; if (S.hover) { S.hover = null; } }
      drag.lx = ev.clientX; drag.ly = ev.clientY;
      if (drag.mode === 'orbit') { cam.yaw -= dx * 0.0062; cam.pitch = clamp(cam.pitch + dy * 0.0062, -Math.PI / 2, Math.PI / 2); }
      else if (drag.mode === 'zoom') zoomAt(drag.zx, drag.zy, Math.exp(clamp(dy, -60, 60) * 0.006));
      else pan(dx, dy);
      redraw();
    });
    canvas.addEventListener('pointerleave', function () { S.mouse = null; if (S.hover) { S.hover = null; redraw(); } });
    function up(ev) {
      touches.delete(ev.pointerId); if (touches.size < 2) pinch = null;
      var d = drag; drag = null; if (!d) return;
      if (!d.moved && d.button === 0 && ev.type === 'pointerup') {
        var r = canvas.getBoundingClientRect(), rc = ringAt(ev.clientX - r.left, ev.clientY - r.top);
        if (rc) { S.hover = null; select(S.selected === rc ? null : rc); buildBrowser(); return; }       // a click on a callout picks its lump
        S.hover = null; clickAt(ev.clientX - r.left, ev.clientY - r.top, d.keep);
      }
    }
    canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
    canvas.addEventListener('wheel', function (ev) {
      ev.preventDefault(); cam.tween = null; cam.touched = true;
      var r = canvas.getBoundingClientRect(), dy = ev.deltaMode === 1 ? ev.deltaY * 32 : ev.deltaY;
      zoomAt(ev.clientX - r.left, ev.clientY - r.top, Math.exp(clamp(dy, -240, 240) * 0.0016)); redraw();
    }, { passive: false });
  })();
  window.addEventListener('keydown', function (ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    var tg = ev.target && ev.target.tagName; if (tg === 'INPUT' || tg === 'TEXTAREA') return;
    var k = ev.key;
    if (k === 'ArrowRight') stepBy(1); else if (k === 'ArrowLeft') stepBy(-1);
    else if (k === 'Home') glideTo(0); else if (k === 'End') glideTo(1);
    else if (k === ' ') { if (S.playing) pause(); else play(); }
    else if (k === ']' || k === 'PageDown') setPart(S.cur + 1); else if (k === '[' || k === 'PageUp') setPart(S.cur - 1);
    else if (k === 'l' || k === 'L') setLabels(!S.labels);
    else if (k === 'b' || k === 'B') setBar(!S.barOpen);
    else if (k === 'h' || k === 'H') goHome(420); else if (k === 's' || k === 'S') $('btn-cut').click();
    else if (k === 'Escape') { select(null); buildBrowser(); } else return;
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
          caught: q.caught.map(function (c) { return { name: c.name, mm3: Math.round(c.mm3 * 10) / 10, ways: c.ways.length }; }) };
      }),
      steps: p ? p.pieces.map(function (q, i, a) { return { at: Math.round((i + 1) / a.length * 1000) / 1000, name: q.name, label: q.name + ' ' + VERB[q.role] }; }) : [],
      section: cutState(), highlighted: S.selected ? S.selected.name : null, hidden: hiddenList(), labels: S.labels, bar: S.barOpen,
      view: { from: round(B.e, 5), target: round(cam.target, 3), mmHigh: Math.round(cam.halfH * 200) / 100, yaw: cam.yaw, pitch: cam.pitch },
      lastClick: S.lastClick, text: S.said, timing: S.timing.slice(-5)
    };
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
      var key = null;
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
        pause(); setOpening((i + 1) / p.pieces.length, true);
      } else { pause(); setOpening(a.opening, true); }
    }
    if (a.look_from === 'home') goHome(0);
    else if (a.look_from === 'fit') fit(0);
    else if (a.look_from) lookFrom(a.look_from, 0);
    if (a.section === null) section(false);
    else if (a.section) section({ normal: a.section.normal, point: a.section.point || null, offset: a.section.point ? null : 0 });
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
    drawNow();
    var st = state(); st.text = describeOpening() + (S.cut.on ? ' Section on.' : '') + (S.selected ? ' ' + cap1(S.selected.name) + ' picked out.' : '') +
      (S.hidden.size ? ' Hidden: ' + hiddenList().join(', ') + '.' : '');
    say(st.text); return st;
  }
  var CALLS = {
    state: function () { return state(); },
    view: viewCall,
    clicked: function () { return S.lastClick; },
    picture: function () { return api.screenshot(); },
    say: function (a) { say(String(a.text || ''), true); return true; }
  };
  function bridge() {
    var failures = 0, page = Math.random().toString(36).slice(2);
    function next() {
      fetch('/bridge/next?page=' + page + '&have=' + encodeURIComponent(S.version == null ? '' : S.version), { cache: 'no-store' })
        .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then(function (msg) {
          failures = 0;
          if (msg.version !== S.version) {
            var v = msg.version; S.version = v;
            load('/result/', { version: v }).then(function () { post('/bridge/done', { shown: v }); }, function () { /* said on screen */ });
          }
          if (msg.job) {
            var job = msg.job;
            Promise.resolve().then(function () {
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
    bar: function (open) { if (open != null) setBar(open); drawNow(); return S.barOpen; },
    section: section,
    lastClick: function () { return S.lastClick; },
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
        var box = $('detail');            // the detail view goes into the picture too
        if (!box.hidden) {
          var br = box.getBoundingClientRect(), cr = canvas.getBoundingClientRect();
          g.fillStyle = 'rgba(22,32,46,0.25)'; g.fillRect((br.left - cr.left) * s - 1, (br.top - cr.top) * s - 1, br.width * s + 2, br.height * s + 2);
          g.drawImage($('dt-cv'), (br.left - cr.left + 1) * s, (br.top - cr.top + 1) * s, (br.width - 2) * s, (br.height - 2) * s);
        }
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
  if (q.get('labels') === '0') setLabels(false);
  if (q.get('bar') === '0') S.barOpen = false; else if (q.get('bar') === '1') S.barOpen = true;
  measure();
  if (q.get('result')) {            // a result folder, without the app
    S.noApp = true;
    load(q.get('result')).then(function () {
      if (q.get('part')) { setPart(q.get('part'), false); goHome(0); }
      if (q.get('opening') != null) { setOpening(+q.get('opening'), true); }
      drawNow();
    }).catch(function () { /* said on screen */ });
  }
  else { say('Waiting for the Prometheus app…'); bridge(); }
})();
