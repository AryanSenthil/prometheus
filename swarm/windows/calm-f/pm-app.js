/* Prometheus window: the page itself.
   State, camera, the opening timeline, clicking, the section cut, and the small
   object on window.prometheus that an outside agent drives. */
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

  // ---------------------------------------------------------------- the look
  var THEME = {
    bgTop: hex('#262b31'), bgBot: hex('#181b1f'), grid: [0.78, 0.84, 0.9],
    edge: [0.06, 0.07, 0.085, 0.82], edgePart: [0.16, 0.15, 0.14, 0.8],
    accent: hex('#5b9fdc'), mark: hex('#4f9de6')
  };
  var THUMB_THEME = { bgTop: hex('#23282e'), bgBot: hex('#1d2126'), grid: THEME.grid, edge: THEME.edge, edgePart: THEME.edgePart, accent: THEME.accent, mark: THEME.mark };
  var COLORS = { part: hex('#ddd6ca'), caught: hex('#d9544e'), cavity: hex('#6c8bb3'), core: hex('#5d9a92'), slider: hex('#c39a57'), lifter: hex('#9783bf'), pin: hex('#a2a56f') };
  var VERB = { cavity: 'opens', core: 'opens', slider: 'out', lifter: 'out', pin: 'out' };
  var MOVING = { cavity: 'opening', core: 'opening', slider: 'moving out', lifter: 'moving out', pin: 'moving out' };
  var DONE = { cavity: 'open', core: 'open', slider: 'out', lifter: 'out', pin: 'out' };

  /* The second, third... piece with the same job gets the same colour, a little shifted. */
  function variant(c, j) {
    if (!j) return c;
    var mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]), l = (mx + mn) / 2, d = mx - mn, h = 0, s = 0;
    if (d > 1e-6) {
      s = d / (1 - Math.abs(2 * l - 1));
      h = mx === c[0] ? ((c[1] - c[2]) / d) % 6 : mx === c[1] ? (c[2] - c[0]) / d + 2 : (c[0] - c[1]) / d + 4;
    }
    var step = (Math.ceil(j / 2) - 1) % 3 + 1, sign = j % 2 ? 1 : -1;
    h = (h * 60 + sign * 9 * step + 720) % 360; l = clamp(l + sign * 0.055 * step, 0.25, 0.8);
    var C = (1 - Math.abs(2 * l - 1)) * s, X = C * (1 - Math.abs((h / 60) % 2 - 1)), m = l - C / 2;
    var r = [[C, X, 0], [X, C, 0], [0, C, X], [0, X, C], [X, 0, C], [C, 0, X]][Math.floor(h / 60) % 6];
    return [r[0] + m, r[1] + m, r[2] + m];
  }

  // ---------------------------------------------------------------- state
  var canvas = $('view'), overlay = $('overlay');
  var R = new PM.Renderer(canvas);
  var S = {
    url: null, engine: '', parts: [], cur: 0,
    opening: 0,               // the timeline. Only the timeline, play and setOpening change it.
    playing: false, glide: null, playT: 0,
    cut: { on: false, axis: null, n: [1, 0, 0], offset: 0, picked: false },
    style: 'auto', selected: null, hover: null,
    lastClick: null, clickSeq: 0, loadSeq: 0, said: '', stepText: '',
    sceneC: [0, 0, 0], sceneR: 1
  };
  var HOME = { yaw: -0.82, pitch: 0.52 };
  var cam = { target: [0, 0, 0], yaw: HOME.yaw, pitch: HOME.pitch, halfH: 100, tween: null };
  var listeners = {};
  function emit(name, detail) {
    (listeners[name] || []).forEach(function (f) { try { f(detail); } catch (e) { console.error(e); } });
    try { window.dispatchEvent(new CustomEvent('prometheus:' + name, { detail: detail })); } catch (e) { /* ignore */ }
    if (window.parent && window.parent !== window) { try { window.parent.postMessage({ type: 'prometheus:' + name, detail: detail }, '*'); } catch (e2) { /* ignore */ } }
  }
  function part() { return S.parts[S.cur]; }

  // ---------------------------------------------------------------- camera
  function basis(yaw, pitch) {
    var cp = Math.cos(pitch), sp = Math.sin(pitch), cy = Math.cos(yaw), sy = Math.sin(yaw);
    var e = [cp * cy, cp * sy, sp], r = [-sy, cy, 0];
    return { e: e, r: r, u: cross(e, r) };
  }
  /* The room the model has: the window less the list, the switcher and the bar. */
  var inset = { l: 0, r: 0, t: 0, b: 0 };
  function measure() {
    var W = canvas.clientWidth, H = canvas.clientHeight;
    var p = $('pieces').getBoundingClientRect(), s = $('switcher').getBoundingClientRect(), y = $('say').getBoundingClientRect(), b = $('bar').getBoundingClientRect();
    inset.l = W > 700 && p.width ? p.right + 6 : 0; inset.r = 0;
    inset.t = s.height && s.top < H / 2 ? s.bottom : 8;
    inset.b = H - Math.min(b.top, y.height ? y.top : b.top) + 4;
    if (inset.l + inset.r > W * 0.6) inset.l = 0;
    if (inset.t + inset.b > H * 0.6) { inset.t = 0; inset.b = H - b.top; }
  }
  function camera(W, H, ins, c) {
    c = c || cam; ins = ins || inset;
    var B = basis(c.yaw, c.pitch), hh = c.halfH, hw = hh * W / H;
    var sx = (ins.l - ins.r) / W, sy = (ins.b - ins.t) / H;
    var T = c.target, r = B.r, u = B.u, e = B.e;
    var D = S.sceneR * 8 + Math.hypot(T[0] - S.sceneC[0], T[1] - S.sceneC[1], T[2] - S.sceneC[2]) + 1;
    var vp = new Float32Array([
      r[0] / hw, u[0] / hh, -e[0] / D, 0,
      r[1] / hw, u[1] / hh, -e[1] / D, 0,
      r[2] / hw, u[2] / hh, -e[2] / D, 0,
      -dot(r, T) / hw + sx, -dot(u, T) / hh + sy, dot(e, T) / D, 1]);
    return { vp: vp, eye: e, right: r, up: u, hw: hw, hh: hh, sx: sx, sy: sy, D: D, W: W, H: H, target: T };
  }
  function toScreen(C, p) {
    var x = dot(C.right, sub(p, C.target)) / C.hw + C.sx, y = dot(C.up, sub(p, C.target)) / C.hh + C.sy;
    return [(x * 0.5 + 0.5) * C.W, (1 - (y * 0.5 + 0.5)) * C.H];
  }
  function rayAt(C, px, py) {
    var x = ((px / C.W) * 2 - 1 - C.sx) * C.hw, y = ((1 - py / C.H) * 2 - 1 - C.sy) * C.hh;
    var o = add(add(add(C.target, C.right, x), C.up, y), C.eye, C.D * 0.9);
    return { o: o, d: neg(C.eye) };
  }
  function fitHalfH(radius) {
    var W = canvas.clientWidth, H = canvas.clientHeight;
    var free = Math.min(W - inset.l - inset.r, H - inset.t - inset.b);
    return (H / 2) * radius / Math.max(40, free * 0.5 * 0.94);
  }
  function tweenTo(to, ms) {
    if (!ms) {
      cam.tween = null;
      if (to.target) cam.target = to.target.slice(); if (to.yaw != null) cam.yaw = to.yaw;
      if (to.pitch != null) cam.pitch = to.pitch; if (to.halfH) cam.halfH = to.halfH;
      redraw(); return;
    }
    var dy = to.yaw != null ? ((to.yaw - cam.yaw + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI : 0;
    cam.tween = {
      t0: performance.now(), ms: ms,
      a: { target: cam.target.slice(), yaw: cam.yaw, pitch: cam.pitch, halfH: cam.halfH },
      b: { target: (to.target || cam.target).slice(), yaw: cam.yaw + dy, pitch: to.pitch != null ? to.pitch : cam.pitch, halfH: to.halfH || cam.halfH }
    };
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
  /* Look from a direction. `from` is where the eye is, seen from the model. */
  function lookFrom(from, ms, extra) {
    var f = unit(from), h = Math.hypot(f[0], f[1]), to = extra || {};
    to.pitch = Math.asin(clamp(f[2], -1, 1)); to.yaw = h > 1e-4 ? Math.atan2(f[1], f[0]) : cam.yaw;
    tweenTo(to, ms);
  }
  function goHome(ms) {
    var p = part(); if (!p) return;
    tweenTo({ target: p.envC, yaw: HOME.yaw, pitch: HOME.pitch, halfH: fitHalfH(p.envR) }, ms);
  }

  // ---------------------------------------------------------------- the opening
  function pieceU(p, i, t) { return clamp(t * p.pieces.length - i, 0, 1); }
  function offsetAt(piece, u) {
    var walked = u * piece.total, off = [0, 0, 0];
    for (var i = 0; i < piece.moves.length && walked > 0; i++) {
      var m = piece.moves[i], s = Math.min(walked, m.mm);
      off[0] += m.dir[0] * s; off[1] += m.dir[1] * s; off[2] += m.dir[2] * s; walked -= s;
    }
    return off;
  }
  function solidness(u) {
    if (S.cut.on || S.style === 'solid') return 1;
    if (S.style === 'glass') return 0;
    return smooth(0.10, 0.45, u);
  }
  function cap1(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function lumps(n) { return n + (n === 1 ? ' lump' : ' lumps'); }
  function describeOpening() {
    var p = part(); if (!p) return '';
    var n = p.pieces.length, t = S.opening;
    if (!n) return 'No moving pieces.';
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
  function glideTo(t, ms) { S.playing = false; S.glide = { a: S.opening, b: clamp(t, 0, 1), t0: performance.now(), ms: ms || 320 }; syncPlay(); redraw(); }
  function stepBy(dir) {
    var b = boundaries(), t = S.glide ? S.glide.b : S.opening, i;
    if (dir > 0) { for (i = 0; i < b.length; i++) if (b[i] > t + 1e-6) return glideTo(b[i]); }
    else { for (i = b.length - 1; i >= 0; i--) if (b[i] < t - 1e-6) return glideTo(b[i]); }
  }
  function play() {
    var p = part(); if (!p || !p.pieces.length) return;
    S.glide = null; if (S.opening >= 1 - 1e-6) setOpening(0, true);
    S.playing = true; S.playT = performance.now(); syncPlay(); redraw();
  }
  function pause() { S.playing = false; S.glide = null; syncPlay(); }
  function syncPlay() {
    $('t-play-icon').setAttribute('href', S.playing ? '#i-pause' : '#i-play');
    $('t-play').title = S.playing ? 'Pause  ( Space )' : 'Play  ( Space )';
  }

  // ---------------------------------------------------------------- the one line of text
  function say(text) { S.said = text || ''; $('say').textContent = S.said; }
  function fmt(x) { var s = (Math.abs(x) < 0.005 ? 0 : x).toFixed(2).replace(/\.?0+$/, ''); return s === '-0' ? '0' : s; }
  function dirText(d) {
    var names = ['X', 'Y', 'Z'];
    for (var k = 0; k < 3; k++) if (Math.abs(d[k]) > 0.99996) return (d[k] > 0 ? '+' : '−') + names[k];
    return fmt(d[0]) + ', ' + fmt(d[1]) + ', ' + fmt(d[2]);
  }
  function mm3(v) { return (v >= 100 ? Math.round(v).toLocaleString('en-US') : v.toFixed(1)) + ' mm³'; }
  function summary(p) {
    var n = p.pieces.length, c = p.caught.length, vol = 0;
    p.caught.forEach(function (x) { vol += x.mesh.volume; });
    return cap1(p.name) + '. Pull ' + dirText(p.pull) + '. ' + n + (n === 1 ? ' piece. ' : ' pieces. ') +
      (c ? lumps(c) + ' caught, ' + mm3(vol) + '.' : 'Nothing caught.');
  }

  // ---------------------------------------------------------------- loading
  function fetchMesh(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error(url + ' (' + r.status + ')'); return r.arrayBuffer(); })
      .then(function (b) { return PM.buildMesh(PM.parseSTL(b)); });
  }
  function load(url) {
    var seq = ++S.loadSeq, first = !S.parts.length;
    url = String(url || '').replace(/mold\.json$/i, '');
    var base = url.replace(/\/*$/, '/');
    if (first) say('Loading…');
    return fetch(base + 'mold.json', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('no mold.json in ' + url);
      return r.json();
    }).then(function (mold) {
      if (!mold || !Array.isArray(mold.parts) || !mold.parts.length) throw new Error('mold.json has no parts');
      return Promise.all(mold.parts.map(function (mp, pi) {
        var p = { name: mp.name || 'part ' + (pi + 1), pull: unit(mp.pull || [0, 0, 1]), seconds: mp.seconds, pieces: [], caught: [], marks: new Map() };
        var jobs = [fetchMesh(base + mp.part).then(function (m) { p.mesh = m; })];
        var seen = {};
        (mp.pieces || []).forEach(function (q, i) {
          var role = VERB[q.role] ? q.role : 'slider';
          var j = seen[role] = (seen[role] || 0) + 1;
          var piece = { name: q.name || role + '-' + j, role: role, color: variant(COLORS[role], j - 1), total: 0,
            moves: (q.moves || []).map(function (m) { return { dir: unit(m.dir), mm: Math.max(0, +m.mm || 0) }; }) };
          piece.moves.forEach(function (m) { piece.total += m.mm; });
          p.pieces[i] = piece;
          jobs.push(fetchMesh(base + q.mesh).then(function (m) { piece.mesh = m; }));
        });
        (mp.caught || []).forEach(function (q, i) {
          var c = { name: q.name || 'caught-' + (i + 1), note: q.note || '', color: COLORS.caught };
          p.caught[i] = c;
          jobs.push(fetchMesh(base + q.mesh).then(function (m) { c.mesh = m; }));
        });
        return Promise.all(jobs).then(function () { return p; });
      })).then(function (parts) { return { mold: mold, parts: parts }; });
    }).then(function (res) {
      if (seq !== S.loadSeq) return state();
      install(res.parts, res.mold, base, first);
      return state();
    }).catch(function (err) {
      if (seq === S.loadSeq) say('Could not load the result: ' + err.message);
      throw err;
    });
  }
  function eachBody(p, f) { f(p, 'part'); p.pieces.forEach(function (x) { f(x, 'piece'); }); p.caught.forEach(function (x) { f(x, 'caught'); }); }
  function install(parts, mold, base, first) {
    var keepName = part() ? part().name : null;
    S.parts.forEach(function (p) { eachBody(p, function (b) { R.free(b.mesh); }); });
    S.parts = parts; S.url = base; S.engine = mold.engine || '';
    var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    parts.forEach(function (p) {
      eachBody(p, function (b) { R.upload(b.mesh); });
      p.color = COLORS.part;
      // Everything the opening will ever show: each body at rest and at the end of each move.
      var pts = [];
      function box(m, off) { for (var i = 0; i < 8; i++) pts.push([(i & 1 ? m.hi : m.lo)[0] + off[0], (i & 2 ? m.hi : m.lo)[1] + off[1], (i & 4 ? m.hi : m.lo)[2] + off[2]]); }
      box(p.mesh, [0, 0, 0]);
      p.caught.forEach(function (c) { box(c.mesh, [0, 0, 0]); });
      p.pieces.forEach(function (q) {
        var off = [0, 0, 0]; box(q.mesh, off);
        q.moves.forEach(function (m) { off = add(off, m.dir, m.mm); box(q.mesh, off); });
      });
      var a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
      pts.forEach(function (q) { for (var k = 0; k < 3; k++) { if (q[k] < a[k]) a[k] = q[k]; if (q[k] > b[k]) b[k] = q[k]; if (q[k] < lo[k]) lo[k] = q[k]; if (q[k] > hi[k]) hi[k] = q[k]; } });
      p.envC = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2]; p.envR = 1e-3; p.floor = a[2];
      pts.forEach(function (q) { var d = Math.hypot(q[0] - p.envC[0], q[1] - p.envC[1], q[2] - p.envC[2]); if (d > p.envR) p.envR = d; });
      p.center = [(p.mesh.lo[0] + p.mesh.hi[0]) / 2, (p.mesh.lo[1] + p.mesh.hi[1]) / 2, (p.mesh.lo[2] + p.mesh.hi[2]) / 2];
      // closed size, for the cut slider
      var ca = p.mesh.lo.slice(), cb = p.mesh.hi.slice();
      p.pieces.concat(p.caught).forEach(function (q) { for (var k = 0; k < 3; k++) { ca[k] = Math.min(ca[k], q.mesh.lo[k]); cb[k] = Math.max(cb[k], q.mesh.hi[k]); } });
      p.closedLo = ca; p.closedHi = cb;
    });
    S.sceneC = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    S.sceneR = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 || 1;
    S.cur = 0;
    if (keepName) parts.forEach(function (p, i) { if (p.name === keepName) S.cur = i; });
    S.selected = null; S.hover = null;
    buildSwitcher(); buildPart(); measure();
    var p = part();
    if (first) { cam.target = p.envC.slice(); cam.yaw = HOME.yaw; cam.pitch = HOME.pitch; cam.halfH = fitHalfH(p.envR); cam.tween = null; }
    else if (!fitsNow(p)) tweenTo({ target: p.envC, halfH: fitHalfH(p.envR) }, 450);
    S.stepText = describeOpening();
    say(summary(p));
    emit('load', state()); redraw();
  }
  /* Is the whole opening of this part already inside the view? Then the view is left alone. */
  function fitsNow(p) {
    var C = camera(canvas.clientWidth, canvas.clientHeight), c = toScreen(C, p.envC), r = p.envR / C.hh * C.H / 2;
    return c[0] - r > inset.l - 30 && c[0] + r < C.W - inset.r + 30 && c[1] - r > inset.t - 30 && c[1] + r < C.H - inset.b + 30 && cam.halfH < fitHalfH(p.envR) * 4;
  }

  // ---------------------------------------------------------------- part switcher
  function thumbScene(p, w, h) {
    var r = Math.hypot(p.mesh.hi[0] - p.mesh.lo[0], p.mesh.hi[1] - p.mesh.lo[1], p.mesh.hi[2] - p.mesh.lo[2]) / 2;
    var c = { target: p.center, yaw: HOME.yaw, pitch: HOME.pitch, halfH: r * 1.04 * Math.max(1, h / w * 1.2) };
    var C = camera(w, h, { l: 0, r: 0, t: 0, b: 0 }, c);
    var items = [{ mesh: p.mesh, off: [0, 0, 0], color: p.color, alpha: 1, role: 'part' }];
    p.caught.forEach(function (x) { items.push({ mesh: x.mesh, off: [0, 0, 0], color: x.color, alpha: 1, role: 'caught' }); });
    return { cam: { vp: C.vp, eye: C.eye, right: C.right, up: C.up, pxW: w, pxH: h, dpr: 2, biasNdc: (2 * c.halfH / h) * 2 / C.D },
      items: items, clip: null, grid: null, theme: THUMB_THEME, xray: true };
  }
  function buildSwitcher() {
    var box = $('sw-cards'); box.textContent = '';
    $('switcher').classList.toggle('single', S.parts.length < 2);
    S.parts.forEach(function (p, i) {
      var b = el('button', 'card'); b.title = p.name;
      var big = R.thumbnail(thumbScene(p, 344, 224), 344, 224);
      var cv = el('canvas'); cv.width = 172; cv.height = 112;
      var ctx = cv.getContext('2d'); ctx.imageSmoothingQuality = 'high'; ctx.drawImage(big, 0, 0, 172, 112);
      b.appendChild(cv);
      var nm = el('span', 'nm'); if (S.parts.length > 1) nm.appendChild(el('span', 'n', String(i + 1))); nm.appendChild(document.createTextNode(p.name)); b.appendChild(nm);
      if (p.caught.length) { var bd = el('span', 'badge', String(p.caught.length)); bd.title = lumps(p.caught.length) + ' caught'; b.appendChild(bd); }
      b.addEventListener('click', function () { setPart(i); });
      box.appendChild(b); p.card = b;
    });
  }
  function setPart(i, ms) {
    if (typeof i === 'string') { var name = i; i = -1; S.parts.forEach(function (p, k) { if (p.name === name) i = k; }); }
    if (!(i >= 0 && i < S.parts.length)) return false;
    var changed = i !== S.cur;
    S.cur = i; S.selected = null; S.hover = null;
    buildPart(); measure();
    var p = part();
    // The whole view moves to this part and its tooling. The timeline is not touched.
    tweenTo({ target: p.envC, halfH: fitHalfH(p.envR) }, ms == null ? 520 : ms);
    S.stepText = describeOpening();
    if (changed) { say(summary(p)); emit('part', { index: i, name: p.name }); }
    redraw(); return true;
  }

  // ---------------------------------------------------------------- list and timeline for the current part
  var rowDirs = [];
  function dirGlyph(d) { var s = icon('i-arrow'); rowDirs.push({ svg: s, dir: d, mode: 'i-arrow' }); return s; }
  function buildPart() {
    var p = part(), rows = $('rows'), cells = $('tl-cells'), ticks = $('tl-ticks');
    rows.textContent = ''; cells.textContent = ''; ticks.textContent = ''; rowDirs = [];
    S.parts.forEach(function (q, i) { if (q.card) q.card.classList.toggle('cur', i === S.cur); });
    if (p && p.card) { var box = $('sw-cards'); box.scrollLeft = clamp(box.scrollLeft, p.card.offsetLeft + p.card.offsetWidth - box.clientWidth, p.card.offsetLeft); }
    $('sw-prev').disabled = S.cur <= 0; $('sw-next').disabled = S.cur >= S.parts.length - 1;
    if (!p) return;
    function row(cls, body, color, name, dirNode, title) {
      var li = el('li', 'row ' + cls), sw = el('i', 'sw'); sw.style.background = css(color);
      li.appendChild(sw); li.appendChild(el('span', 'nm', name)); li.appendChild(dirNode); if (title) li.title = title;
      li.addEventListener('pointerenter', function () { S.hover = body; redraw(); });
      li.addEventListener('pointerleave', function () { if (S.hover === body) { S.hover = null; redraw(); } });
      li.addEventListener('click', function () { select(body === S.selected ? null : body, true); });
      rows.appendChild(li); body.row = li;
    }
    var d = el('span', 'dir'); d.appendChild(dirGlyph(p.pull)); d.appendChild(document.createTextNode('pull ' + dirText(p.pull)));
    row('part', p, p.color, p.name, d, 'The part. Pull ' + dirText(p.pull) + '.');
    p.pieces.forEach(function (q, i) {
      var d = el('span', 'dir'), last = q.moves[q.moves.length - 1];
      if (last) { d.appendChild(dirGlyph(last.dir)); d.appendChild(document.createTextNode(dirText(last.dir))); }
      row('piece', q, q.color, q.name, d, q.name + ' (' + q.role + '): ' + q.moves.map(function (m) { return fmt(m.mm) + ' mm along ' + dirText(m.dir); }).join(', then '));
      var c = el('button', 'cell'), wash = el('span', 'wash'); wash.style.background = css(q.color);
      c.appendChild(wash); c.appendChild(icon('r-' + q.role)); c.appendChild(el('span', 'lb', q.name + ' ' + VERB[q.role]));
      c.title = 'Step ' + (i + 1) + ': ' + q.name + ' ' + VERB[q.role];
      c.dataset.step = i; c.tabIndex = -1; cells.appendChild(c); q.cell = c; q.wash = wash;
    });
    p.caught.forEach(function (q) {
      row('caught', q, q.color, q.name, el('span', 'dir', 'caught'), q.name + ': caught. ' + q.note + ' (' + mm3(q.mesh.volume) + ')');
    });
    for (var i = 1; i < p.pieces.length; i++) { var t = el('i'); t.style.left = (i / p.pieces.length * 100) + '%'; ticks.appendChild(t); }
    if (!p.pieces.length) cells.appendChild(el('div', 'cell', 'No moving pieces'));
    syncCut();
  }
  function findBody(name) {
    var p = part(), hit = null; if (!p || name == null) return null;
    eachBody(p, function (b, kind) { if (!hit && (b.name === name || (kind === 'part' && name === 'part'))) hit = b; });
    return hit;
  }
  function kindOf(b) { var p = part(); return b === p ? 'part' : p.caught.indexOf(b) >= 0 ? 'caught' : 'piece'; }
  function describe(b) {
    var k = kindOf(b);
    if (k === 'part') return cap1(b.name) + '. Pull ' + dirText(b.pull) + '.';
    if (k === 'caught') return cap1(b.name) + ' is caught' + (b.note ? ': ' + b.note : '') + '. ' + mm3(b.mesh.volume) + '.';
    return cap1(b.name) + '. ' + cap1(b.moves.map(function (m) { return fmt(m.mm) + ' mm along ' + dirText(m.dir); }).join(', then ')) + '.';
  }
  function select(b, talk) {
    S.selected = b || null;
    if (b && talk) say(describe(b));
    redraw();
  }

  // ---------------------------------------------------------------- timeline input
  (function () {
    var tl = $('tl'), down = null;
    function tAt(ev) {
      var r = tl.getBoundingClientRect(), t = clamp((ev.clientX - r.left) / r.width, 0, 1);
      if (!ev.altKey) { var b = boundaries(); for (var i = 0; i < b.length; i++) if (Math.abs(b[i] - t) * r.width < 6) t = b[i]; }
      return t;
    }
    tl.addEventListener('pointerdown', function (ev) {
      if (ev.button !== 0) return;
      var cell = ev.target.closest ? ev.target.closest('.cell') : null;
      down = { x: ev.clientX, cell: cell && cell.dataset.step != null ? +cell.dataset.step : null, moved: false };
      tl.setPointerCapture(ev.pointerId); ev.preventDefault();
      if (down.cell == null) { pause(); tl.classList.add('drag'); down.moved = true; setOpening(tAt(ev)); }
    });
    tl.addEventListener('pointermove', function (ev) {
      if (!down) return;
      if (!down.moved && Math.abs(ev.clientX - down.x) < 4) return;
      if (!down.moved) { down.moved = true; pause(); tl.classList.add('drag'); }
      setOpening(tAt(ev));
    });
    function up() {
      if (!down) return;
      var d = down; down = null; tl.classList.remove('drag');
      if (!d.moved && d.cell != null && part()) glideTo((d.cell + 1) / part().pieces.length, 420);
    }
    tl.addEventListener('pointerup', up); tl.addEventListener('pointercancel', up);
    $('t-back').addEventListener('click', function () { stepBy(-1); });
    $('t-fwd').addEventListener('click', function () { stepBy(1); });
    $('t-play').addEventListener('click', function () { if (S.playing) pause(); else play(); });
    $('sw-prev').addEventListener('click', function () { setPart(S.cur - 1); });
    $('sw-next').addEventListener('click', function () { setPart(S.cur + 1); });
    $('home').addEventListener('click', function () { goHome(420); });
  })();

  // ---------------------------------------------------------------- section cut
  function axisVec(a) {
    var p = part();
    if (a === 'x') return [1, 0, 0]; if (a === 'y') return [0, 1, 0]; if (a === 'z') return [0, 0, 1];
    if (a === 'pull' && p) {            // a plane that contains the pull, facing the viewer as well as it can
      var e = basis(cam.yaw, cam.pitch).e, k = dot(e, p.pull), n = [e[0] - p.pull[0] * k, e[1] - p.pull[1] * k, e[2] - p.pull[2] * k];
      if (Math.hypot(n[0], n[1], n[2]) < 0.05) n = cross(p.pull, Math.abs(p.pull[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
      return unit(n);
    }
    return null;
  }
  function cutExtent(n) {
    var p = part(), lo = Infinity, hi = -Infinity;
    for (var i = 0; i < 8; i++) {
      var c = [(i & 1 ? p.closedHi : p.closedLo)[0], (i & 2 ? p.closedHi : p.closedLo)[1], (i & 4 ? p.closedHi : p.closedLo)[2]], s = dot(n, sub(c, p.center));
      if (s < lo) lo = s; if (s > hi) hi = s;
    }
    return [lo, hi];
  }
  /* section(false) | section(true) | section('x') | section([nx,ny,nz]) | section({normal, offset, flip, on})
     The normal points at the side that is taken away. Offset is in mm from the middle of the part. */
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
      // First time: the main axis that faces the viewer most.
      var best = 'x', bv = 0; ['x', 'y', 'z'].forEach(function (k) { var d = Math.abs(dot(axisVec(k), e)); if (d > bv) { bv = d; best = k; } });
      var v2 = axisVec(best); c.axis = best; c.n = dot(v2, e) < 0 ? neg(v2) : v2;
    }
    c.picked = true;
    if (arg.offset != null) c.offset = +arg.offset || 0;
    if (arg.flip) { c.n = neg(c.n); c.offset = -c.offset; }
    c.on = true;
    if (p) { var ex = cutExtent(c.n); c.offset = clamp(c.offset, ex[0], ex[1]); }
    syncCut(); redraw(); return cutState();
  }
  function cutState() { var c = S.cut; return { on: c.on, normal: c.n.slice(), offset: c.offset, axis: c.axis }; }
  function syncCut() {
    var c = S.cut, p = part();
    $('btn-cut').classList.toggle('on', c.on); $('cut').hidden = !c.on;
    Array.prototype.forEach.call($('cut-axes').children, function (b) { b.classList.toggle('on', c.on && b.dataset.axis === c.axis); });
    if (c.on && p) { var ex = cutExtent(c.n), s = $('cut-pos'); s.min = ex[0]; s.max = ex[1]; s.step = (ex[1] - ex[0]) / 500 || 0.1; s.value = c.offset; }
  }
  $('btn-cut').addEventListener('click', function () { section(!S.cut.on); say(S.cut.on ? 'Section on.' : 'Section off.'); });
  $('cut-axes').addEventListener('click', function (ev) { var a = ev.target.dataset && ev.target.dataset.axis; if (a) section({ normal: a, offset: 0 }); });
  $('cut-pos').addEventListener('input', function () { S.cut.offset = +this.value; redraw(); });
  $('cut-flip').addEventListener('click', function () { section({ flip: true }); });

  // ---------------------------------------------------------------- what is on screen
  function sceneItems() {
    var p = part(), items = []; if (!p) return items;
    var lit = S.hover || S.selected;
    S.parts.forEach(function (q, i) { if (i !== S.cur) items.push({ mesh: q.mesh, off: [0, 0, 0], color: q.color, alpha: 0, role: 'ghost', body: q, partIndex: i }); });
    items.push({ mesh: p.mesh, off: [0, 0, 0], color: p.color, alpha: 1, role: 'part', body: p, lit: lit === p });
    p.caught.forEach(function (c) { items.push({ mesh: c.mesh, off: [0, 0, 0], color: c.color, alpha: 1, role: 'caught', body: c, lit: lit === c }); });
    p.pieces.forEach(function (q, i) {
      var u = pieceU(p, i, S.opening);
      items.push({ mesh: q.mesh, off: offsetAt(q, u), color: q.color, alpha: solidness(u), role: 'piece', body: q, lit: lit === q, u: u });
    });
    return items;
  }
  function clipPlane() {
    var c = S.cut, p = part(); if (!c.on || !p) return null;
    var n = c.n, d = dot(n, p.center) + c.offset;
    var u = unit(cross(n, Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), v = cross(n, u);
    return { n: n, d: d, u: u, v: v, h: unit(add(u, v)), hatchStep: Math.max(0.5, p.envR / 70) };
  }

  // ---------------------------------------------------------------- drawing a frame
  var dirty = true, raf = 0, timer = 0, dpr = 1;
  function redraw() { dirty = true; schedule(); }
  function schedule() {
    if (raf || timer) return;
    raf = requestAnimationFrame(tick);
    timer = setTimeout(tick, 120);      // a hidden page gets no animation frames; an agent may still be driving it
  }
  function tick() {
    if (raf) cancelAnimationFrame(raf); if (timer) clearTimeout(timer); raf = 0; timer = 0;
    frame(performance.now());
  }
  function frame(now, sync) {
    var moving = false;
    if (stepTween(now, sync)) moving = true;
    if (S.glide) {
      var g = S.glide, k = sync ? 1 : clamp((now - g.t0) / g.ms, 0, 1);
      setOpening(g.a + (g.b - g.a) * ease(k)); if (k >= 1) S.glide = null; moving = true;
    } else if (S.playing) {
      var pp = part(), n = pp ? Math.max(1, pp.pieces.length) : 1, dt = Math.min(0.1, (now - S.playT) / 1000); S.playT = now;
      setOpening(S.opening + dt / (n * 1.6));
      if (S.opening >= 1) { S.playing = false; syncPlay(); }
      moving = true;
    }
    if (!dirty && !moving) return;
    dirty = false;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    R.resize(dpr);
    var W = canvas.clientWidth, H = canvas.clientHeight;
    if (!part() || !W || !H) return;
    var C = camera(W, H), p = part(), clip = clipPlane();
    var step = Math.pow(10, Math.round(Math.log10(Math.max(p.envR, 1) / 12)));
    var scene = {
      cam: { vp: C.vp, eye: C.eye, right: C.right, up: C.up, pxW: canvas.width, pxH: canvas.height, dpr: dpr, biasNdc: (2 * cam.halfH / H) * 2.0 / C.D },
      items: sceneItems(), clip: clip, theme: THEME, xray: true,
      grid: { z: p.floor - p.envR * 0.004, center: [p.envC[0], p.envC[1], 0], size: p.envR * 3.2, step: step }
    };
    if (clip) { scene.capCenter = add(p.center, clip.n, clip.d - dot(clip.n, p.center)); scene.capSize = S.sceneR * 4 + p.envR * 4; }
    R.draw(scene);
    drawAxes(C); drawOverlay(C, scene.items); syncTimeline(); syncRows(C);
    if (moving || cam.tween || S.playing || S.glide) schedule();
  }
  function syncTimeline() {
    var p = part(), t = S.opening;
    $('tl-marker').style.left = (t * 100) + '%'; $('tl-fill').style.width = (t * 100) + '%';
    p.pieces.forEach(function (q, i) {
      var u = pieceU(p, i, t);
      q.wash.style.width = (u * 100) + '%';
      q.cell.classList.toggle('done', u >= 1); q.cell.classList.toggle('live', u > 0 && u < 1);
      if (q.row) q.row.classList.toggle('gone', u >= 1);
    });
  }
  function syncRows(C) {
    var p = part(), lit = S.selected;
    eachBody(p, function (b) { if (b.row) b.row.classList.toggle('sel', b === lit); });
    rowDirs.forEach(function (g) {
      var x = dot(g.dir, C.right), y = dot(g.dir, C.up), z = dot(g.dir, C.eye);
      var mode = Math.hypot(x, y) < 0.2 ? (z > 0 ? 'i-toward' : 'i-away') : 'i-arrow';
      if (mode !== g.mode) { g.mode = mode; g.svg.firstChild.setAttribute('href', '#' + mode); }
      g.svg.style.transform = mode === 'i-arrow' ? 'rotate(' + (-Math.atan2(y, x) * 180 / Math.PI).toFixed(1) + 'deg)' : '';
    });
  }

  // ---------------------------------------------------------------- axes marker
  var axesCv = $('axes'), axesHot = [], axesHover = -1;
  function drawAxes(C) {
    var s = Math.min(window.devicePixelRatio || 1, 2), n = 96;
    if (axesCv.width !== n * s) { axesCv.width = n * s; axesCv.height = n * s; }
    var g = axesCv.getContext('2d'); g.setTransform(s, 0, 0, s, 0, 0); g.clearRect(0, 0, n, n);
    var c = n / 2, L = 30, list = [], cols = ['#c9756d', '#7fae72', '#6f97d2'], names = ['X', 'Y', 'Z'];
    for (var k = 0; k < 3; k++) for (var sg = 1; sg >= -1; sg -= 2) {
      var a = [0, 0, 0]; a[k] = sg;
      list.push({ k: k, sg: sg, x: c + dot(a, C.right) * L, y: c - dot(a, C.up) * L, z: dot(a, C.eye), axis: a });
    }
    list.sort(function (p, q) { return p.z - q.z; });
    axesHot = list;
    g.font = '600 9.5px "Segoe UI", system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineCap = 'round';
    list.forEach(function (p) {
      var hot = axesHover === p.k * 2 + (p.sg > 0 ? 0 : 1);
      if (p.sg > 0) {
        g.strokeStyle = cols[p.k]; g.globalAlpha = 0.6 + 0.4 * smooth(-1, 0.4, p.z); g.lineWidth = 1.6;
        g.beginPath(); g.moveTo(c, c); g.lineTo(p.x, p.y); g.stroke();
        g.fillStyle = cols[p.k]; g.beginPath(); g.arc(p.x, p.y, hot ? 8.5 : 7.5, 0, 7); g.fill();
        g.fillStyle = '#14171a'; g.fillText(names[p.k], p.x, p.y + 0.5);
      } else {
        g.globalAlpha = hot ? 0.95 : 0.5 + 0.2 * smooth(-1, 0.4, p.z);
        g.fillStyle = '#1b1f24'; g.strokeStyle = cols[p.k]; g.lineWidth = 1.2;
        g.beginPath(); g.arc(p.x, p.y, hot ? 6 : 4.5, 0, 7); g.fill(); g.stroke();
      }
      g.globalAlpha = 1;
    });
  }
  function axesAt(ev) {
    var r = axesCv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    for (var i = axesHot.length - 1; i >= 0; i--) { var p = axesHot[i]; if (Math.hypot(p.x - x, p.y - y) < 9) return p; }
    return null;
  }
  axesCv.addEventListener('pointermove', function (ev) { var p = axesAt(ev), h = p ? p.k * 2 + (p.sg > 0 ? 0 : 1) : -1; axesCv.style.cursor = p ? 'pointer' : 'default'; if (h !== axesHover) { axesHover = h; redraw(); } });
  axesCv.addEventListener('pointerleave', function () { if (axesHover !== -1) { axesHover = -1; redraw(); } });
  axesCv.addEventListener('click', function (ev) { var p = axesAt(ev); if (p) lookFrom(p.axis, 380); });

  // ---------------------------------------------------------------- marks over the model
  function svgEl(tag, attrs) { var e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (var k in attrs) e.setAttribute(k, attrs[k]); return e; }
  function drawOverlay(C, items) {
    overlay.textContent = '';
    var p = part();
    p.marks.forEach(function (m) {
      var a = toScreen(C, m.point), nx = dot(m.normal, C.right), ny = -dot(m.normal, C.up), g = svgEl('g', { 'class': 'pin' });
      g.appendChild(svgEl('circle', { cx: a[0], cy: a[1], r: 4.5 }));
      g.appendChild(svgEl('circle', { 'class': 'dot', cx: a[0], cy: a[1], r: 1.4 }));
      var l = Math.hypot(nx, ny);
      if (l > 0.12) g.appendChild(svgEl('line', { x1: a[0] + nx / l * 4.5, y1: a[1] + ny / l * 4.5, x2: a[0] + nx * 26 + nx / l * 4.5, y2: a[1] + ny * 26 + ny / l * 4.5 }));
      overlay.appendChild(g);
    });
    // which way the highlighted body goes next
    var b = S.hover || S.selected; if (!b) return;
    var it = null; items.forEach(function (x) { if (x.body === b && x.role !== 'ghost') it = x; }); if (!it) return;
    var dir = null;
    if (it.role === 'part') dir = p.pull;
    else if (it.role === 'piece' && b.moves.length) {
      var walked = it.u * b.total, i = 0; while (i < b.moves.length - 1 && walked >= b.moves[i].mm - 1e-9) { walked -= b.moves[i].mm; i++; }
      dir = b.moves[i].dir;
    }
    if (!dir) return;
    var m = b.mesh, c0 = add([(m.lo[0] + m.hi[0]) / 2, (m.lo[1] + m.hi[1]) / 2, (m.lo[2] + m.hi[2]) / 2], it.off);
    var s0 = toScreen(C, c0), dx = dot(dir, C.right), dy = -dot(dir, C.up), len = Math.hypot(dx, dy), col = css([it.color[0] * 0.45 + 0.55, it.color[1] * 0.45 + 0.55, it.color[2] * 0.45 + 0.55]);
    var g2 = svgEl('g', { 'class': 'way' });
    if (len < 0.2) {
      g2.appendChild(svgEl('circle', { cx: s0[0], cy: s0[1], r: 7, fill: 'none', stroke: col, 'stroke-width': 1.8 }));
      if (dot(dir, C.eye) > 0) g2.appendChild(svgEl('circle', { cx: s0[0], cy: s0[1], r: 2, fill: col }));
    } else {
      var L = 30 + 46 * len, ux = dx / len, uy = dy / len, x1 = s0[0] + ux * L, y1 = s0[1] + uy * L;
      var path = 'M' + s0[0] + ' ' + s0[1] + 'L' + x1 + ' ' + y1 + 'M' + (x1 - ux * 9 - uy * 5) + ' ' + (y1 - uy * 9 + ux * 5) + 'L' + x1 + ' ' + y1 + 'L' + (x1 - ux * 9 + uy * 5) + ' ' + (y1 - uy * 9 - ux * 5);
      g2.appendChild(svgEl('path', { d: path, stroke: '#101214', 'stroke-width': 4.2, opacity: 0.5 }));
      g2.appendChild(svgEl('path', { d: path, stroke: col }));
    }
    overlay.appendChild(g2);
  }

  // ---------------------------------------------------------------- clicking
  /* What is under a point of the window, with every piece where the timeline has put it. */
  function pick(px, py) {
    var W = canvas.clientWidth, H = canvas.clientHeight, C = camera(W, H), ray = rayAt(C, px, py), clip = clipPlane();
    var cands = [], items = sceneItems();
    var tP = null, f0 = 0, dead = false;       // where the ray meets the cut plane
    if (clip) {
      f0 = dot(clip.n, ray.o) - clip.d; var dn = dot(clip.n, ray.d);
      if (f0 > 0) { if (dn < -1e-9) tP = f0 / -dn; else dead = true; }
      else if (dn > 1e-9) tP = -f0 / dn;
    }
    items.forEach(function (it) {
      var cut = clip && it.role !== 'ghost';
      if (cut && dead) return;
      var hits = it.mesh.hits(sub(ray.o, it.off), ray.d), h = null, onCut = false;
      if (cut && f0 > 0) {                        // the eye is on the side that was cut away
        var after = hits.filter(function (x) { return x.t > tP; });
        if (after.length % 2 === 1) onCut = true; else h = after[0] || null;
      } else if (cut) h = hits.filter(function (x) { return tP == null || x.t <= tP; })[0] || null;
      else h = hits[0] || null;
      if (onCut) cands.push({ it: it, t: tP, cap: true });
      else if (h) cands.push({ it: it, t: h.t, tri: h.tri });
    });
    cands.sort(function (a, b) { return a.t - b.t; });
    // A click goes through glass to the part or a caught lump; solid steel stops it.
    var chosen = null, i;
    for (i = 0; i < cands.length && !chosen; i++) { var c = cands[i]; if (c.it.role === 'part' || c.it.role === 'caught' || (c.it.role === 'piece' && c.it.alpha >= 0.5)) chosen = c; }
    for (i = 0; i < cands.length && !chosen; i++) if (cands[i].it.role === 'piece') chosen = cands[i];
    if (!chosen) chosen = cands[0] || null;
    if (!chosen) return null;
    var it = chosen.it, shown = add(ray.o, ray.d, chosen.t), n;
    if (chosen.cap) n = clip.n.slice();
    else { var tn = it.mesh.triNormal; n = [tn[chosen.tri * 3], tn[chosen.tri * 3 + 1], tn[chosen.tri * 3 + 2]]; }
    return { item: it, body: it.body, role: it.role, shown: shown, point: sub(shown, it.off), normal: n, tri: chosen.cap ? -1 : chosen.tri, cap: !!chosen.cap, partIndex: it.role === 'ghost' ? it.partIndex : S.cur };
  }
  function refreshMarks(p) {
    var m = p.mesh, bytes = new Uint8Array(m.nT * 3);
    if (p.marks.size) for (var t = 0; t < m.nT; t++) if (p.marks.has(m.faceOf[t])) { bytes[t * 3] = bytes[t * 3 + 1] = bytes[t * 3 + 2] = 255; }
    R.setMarks(m, bytes);
  }
  function round(v, n) { var k = Math.pow(10, n); return v.map(function (x) { return Math.round(x * k) / k; }); }
  function clickAt(px, py, keep) {
    var h = pick(px, py);
    if (!h) { if (S.selected) select(null); return null; }
    if (h.role === 'ghost') { setPart(h.partIndex); return null; }
    var p = part(), kind = h.role, face = h.cap ? null : h.item.mesh.faceOf[h.tri];
    var rec = {
      seq: ++S.clickSeq, part: p.name, partIndex: S.cur, kind: kind, name: h.body.name,
      point: round(h.point, 4), normal: round(h.normal, 5), shown: round(h.shown, 4),
      face: face, onCut: h.cap, opening: S.opening, marked: false
    };
    if (kind === 'part') {
      S.selected = null;
      if (!h.cap) {
        var had = p.marks.has(face);
        if (!keep) p.marks.clear();
        if (had) p.marks.delete(face); else p.marks.set(face, { face: face, point: h.point, normal: h.normal });
        rec.marked = !had; refreshMarks(p);
        say(had ? 'Mark removed from ' + p.name + '.' : 'Face marked on ' + p.name + ', facing ' + dirText(h.normal) + '.');
      } else say(cap1(p.name) + ', on the cut.');
    } else select(h.body, true);
    S.lastClick = rec; emit('click', rec); redraw();
    return rec;
  }
  /* An outside agent points at a face of the part: the face nearest a point is marked. */
  function mark(arg) {
    arg = arg || {};
    var p = arg.part != null ? S.parts[typeof arg.part === 'number' ? arg.part : S.parts.map(function (q) { return q.name; }).indexOf(arg.part)] : part();
    if (!p || !arg.point) return null;
    var t = p.mesh.nearestTri(arg.point, arg.normal); if (t < 0) return null;
    var face = p.mesh.faceOf[t], tn = p.mesh.triNormal;
    if (!arg.keep) p.marks.clear();
    var m = { face: face, point: arg.point.slice(0, 3), normal: [tn[t * 3], tn[t * 3 + 1], tn[t * 3 + 2]] };
    p.marks.set(face, m); refreshMarks(p); redraw();
    return { part: p.name, face: face, point: m.point, normal: round(m.normal, 5) };
  }
  function clearMarks() { S.parts.forEach(function (p) { if (p.marks.size) { p.marks.clear(); refreshMarks(p); } }); redraw(); }

  // ---------------------------------------------------------------- mouse on the model
  (function () {
    var drag = null, touches = new Map(), pinch = null;
    canvas.addEventListener('contextmenu', function (ev) { ev.preventDefault(); });
    canvas.addEventListener('pointerdown', function (ev) {
      canvas.focus({ preventScroll: true });
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* synthetic event */ }
      touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (ev.pointerType === 'touch' && touches.size === 2) { drag = null; pinch = pinchNow(); return; }
      var orbit = ev.button === 0 ? !ev.shiftKey : ev.button === 1 ? ev.shiftKey : false;
      drag = { x: ev.clientX, y: ev.clientY, lx: ev.clientX, ly: ev.clientY, button: ev.button, orbit: orbit, moved: false, keep: ev.shiftKey || ev.ctrlKey || ev.metaKey };
      ev.preventDefault();
    });
    function pinchNow() { var a = Array.from(touches.values()); return { d: Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1]) || 1, x: (a[0][0] + a[1][0]) / 2, y: (a[0][1] + a[1][1]) / 2 }; }
    function pan(dx, dy) {
      var H = canvas.clientHeight, B = basis(cam.yaw, cam.pitch), k = 2 * cam.halfH / H;
      cam.target = add(add(cam.target, B.r, -dx * k), B.u, dy * k);
    }
    function zoomAt(px, py, f) {
      var W = canvas.clientWidth, H = canvas.clientHeight, C = camera(W, H);
      var x = ((px / W) * 2 - 1 - C.sx) * C.hw, y = ((1 - py / H) * 2 - 1 - C.sy) * C.hh;
      var nh = clamp(cam.halfH * f, S.sceneR * 0.004, S.sceneR * 12); f = nh / cam.halfH;
      cam.target = add(add(cam.target, C.right, x * (1 - f)), C.up, y * (1 - f)); cam.halfH = nh;
    }
    canvas.addEventListener('pointermove', function (ev) {
      if (touches.has(ev.pointerId)) touches.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pinch && touches.size === 2) {
        var now = pinchNow(); cam.tween = null; pan(now.x - pinch.x, now.y - pinch.y);
        var r = canvas.getBoundingClientRect(); zoomAt(now.x - r.left, now.y - r.top, pinch.d / now.d); pinch = now; redraw(); return;
      }
      if (!drag) return;
      var dx = ev.clientX - drag.lx, dy = ev.clientY - drag.ly;
      if (!drag.moved && Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y) < 4) return;
      if (!drag.moved) { drag.moved = true; cam.tween = null; }
      drag.lx = ev.clientX; drag.ly = ev.clientY;
      if (drag.orbit) { cam.yaw -= dx * 0.0062; cam.pitch = clamp(cam.pitch + dy * 0.0062, -Math.PI / 2, Math.PI / 2); }
      else pan(dx, dy);
      redraw();
    });
    function up(ev) {
      touches.delete(ev.pointerId); if (touches.size < 2) pinch = null;
      var d = drag; drag = null; if (!d) return;
      if (!d.moved && d.button === 0 && ev.type === 'pointerup') { var r = canvas.getBoundingClientRect(); clickAt(ev.clientX - r.left, ev.clientY - r.top, d.keep); }
    }
    canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
    canvas.addEventListener('wheel', function (ev) {
      ev.preventDefault(); cam.tween = null;
      var r = canvas.getBoundingClientRect(), dy = ev.deltaMode === 1 ? ev.deltaY * 32 : ev.deltaY;
      zoomAt(ev.clientX - r.left, ev.clientY - r.top, Math.exp(clamp(dy, -240, 240) * 0.0016)); redraw();
    }, { passive: false });
  })();

  window.addEventListener('keydown', function (ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    var tag = ev.target && ev.target.tagName; if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    var k = ev.key;
    if (k === ' ') { if (S.playing) pause(); else play(); }
    else if (k === 'ArrowRight') stepBy(1);
    else if (k === 'ArrowLeft') stepBy(-1);
    else if (k === ']' || k === 'PageDown') setPart(S.cur + 1);
    else if (k === '[' || k === 'PageUp') setPart(S.cur - 1);
    else if (k === 'h' || k === 'H') goHome(420);
    else if (k === 's' || k === 'S') $('btn-cut').click();
    else if (k === 'Escape') select(null);
    else return;
    ev.preventDefault();
  });
  window.addEventListener('resize', function () { measure(); redraw(); });

  // ---------------------------------------------------------------- for an outside agent
  function state() {
    var B = basis(cam.yaw, cam.pitch);
    return {
      result: S.url, engine: S.engine, part: S.cur, opening: S.opening, playing: S.playing,
      parts: S.parts.map(function (p) {
        return { name: p.name, pull: p.pull.slice(), seconds: p.seconds,
          pieces: p.pieces.map(function (q) { return { name: q.name, role: q.role, moves: q.moves.map(function (m) { return { dir: m.dir.slice(), mm: m.mm }; }) }; }),
          caught: p.caught.map(function (c) { return { name: c.name, note: c.note, mm3: Math.round(c.mesh.volume * 10) / 10 }; }),
          marks: Array.from(p.marks.values()).map(function (m) { return { face: m.face, point: round(m.point, 4), normal: round(m.normal, 5) }; }) };
      }),
      steps: part() ? part().pieces.map(function (q, i, a) { return { at: (i + 1) / a.length, name: q.name, label: q.name + ' ' + VERB[q.role] }; }) : [],
      section: cutState(), style: S.style, highlighted: S.selected ? S.selected.name : null,
      view: { from: round(B.e, 5), target: round(cam.target, 3), mmHigh: Math.round(cam.halfH * 200) / 100 },
      lastClick: S.lastClick, text: S.said
    };
  }
  var readyResolve, ready = new Promise(function (r) { readyResolve = r; });
  window.prometheus = {
    ready: ready,
    load: load,
    state: state,
    setPart: function (i) { return setPart(i); },
    nextPart: function () { return setPart(S.cur + 1); },
    prevPart: function () { return setPart(S.cur - 1); },
    setOpening: function (t) { pause(); setOpening(t); return S.opening; },
    opening: function () { return S.opening; },
    openTo: function (name) {
      var p = part(), i = -1; if (!p) return false;
      p.pieces.forEach(function (q, k) { if (q.name === name) i = k; });
      if (i < 0) return false; pause(); setOpening((i + 1) / p.pieces.length); return S.opening;
    },
    step: function (n) { stepBy(n == null ? 1 : n); frame(performance.now(), true); return S.opening; },
    play: play,
    pause: pause,
    setView: function (v, opts) {
      opts = opts || {}; var ms = opts.animate === false ? 0 : 380, p = part();
      if (v === 'home' || v == null) { goHome(ms); return true; }
      if (v === 'pull' && p) v = p.pull; else if (typeof v === 'string') v = VIEWS[v.toLowerCase()];
      if (!v) return false;
      lookFrom(v, ms, opts.fit && p ? { target: p.envC, halfH: fitHalfH(p.envR) } : null);
      return true;
    },
    home: function () { goHome(420); },
    fit: function () { var p = part(); if (p) tweenTo({ target: p.envC, halfH: fitHalfH(p.envR) }, 380); },
    highlight: function (name) { var b = name == null ? null : findBody(name); select(b, false); return !!b; },
    section: section,
    setStyle: function (s) { if (s === 'auto' || s === 'glass' || s === 'solid') { S.style = s; redraw(); } return S.style; },
    lastClick: function () { return S.lastClick; },
    marks: function () { var p = part(); return p ? Array.from(p.marks.values()).map(function (m) { return { part: p.name, face: m.face, point: round(m.point, 4), normal: round(m.normal, 5) }; }) : []; },
    mark: mark,
    clearMarks: clearMarks,
    clickAt: function (x, y) { return clickAt(x, y, false); },
    say: function (t) { say(String(t == null ? '' : t)); },
    on: function (name, f) { (listeners[name] = listeners[name] || []).push(f); },
    off: function (name, f) { listeners[name] = (listeners[name] || []).filter(function (g) { return g !== f; }); },
    screenshot: function () { dirty = true; frame(performance.now(), true); return canvas.toDataURL('image/png'); }
  };

  // ---------------------------------------------------------------- start
  var q = new URLSearchParams(location.search), result = q.get('result');
  if (q.get('open') != null) S.opening = clamp(parseFloat(q.get('open')) || 0, 0, 1);
  measure();
  if (!result) { say('No result to show. Add ?result=<folder> to the address.'); readyResolve(null); }
  else load(result).then(function (s) {
    var want = q.get('part');
    if (want != null) setPart(/^\d+$/.test(want) ? +want : want, 0);
    readyResolve(s);
  }, function () { readyResolve(null); });
})();
