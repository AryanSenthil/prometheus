/* Prometheus window (engineering look) - the model on screen, the timeline, and the outside door.
   One rule runs through this file: the opening of a part is a number that only the timeline,
   the play button and prometheus.opening() may change. Nothing else touches it. */
'use strict';
(function () {
  const $ = (id) => document.getElementById(id);
  const canvas = $('gl');

  // ------------------------------------------------------------------ small maths
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const len = (a) => Math.hypot(a[0], a[1], a[2]);
  const unit = (a) => { const l = len(a); return l > 1e-12 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 1]; };
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const mix = (a, b, k) => a + (b - a) * k;
  const smooth = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
  const round = (x, d) => { const k = Math.pow(10, d); return Math.round(x * k) / k; };

  // ------------------------------------------------------------------ the look
  const ROLES = {
    cavity: { color: [0.13, 0.40, 0.84], word: 'opens' },
    core:   { color: [0.93, 0.50, 0.07], word: 'opens' },
    slider: { color: [0.07, 0.62, 0.35], word: 'out' },
    lifter: { color: [0.50, 0.31, 0.86], word: 'out' },
    pin:    { color: [0.02, 0.60, 0.68], word: 'out' },
    other:  { color: [0.50, 0.56, 0.63], word: 'out' },
  };
  const SHADES = [1, 0.80, 1.16, 0.66, 0.92, 1.08];
  const PLASTIC = [0.91, 0.89, 0.82];
  const CAUGHT = [0.86, 0.13, 0.13];
  const INK = [0.06, 0.08, 0.11];
  const MARK = [0.88, 0.0, 0.48];
  const BACK = [[0.957, 0.965, 0.976], [0.792, 0.824, 0.863]];
  const css = (c) => 'rgb(' + c.map((v) => Math.round(clamp(v, 0, 1) * 255)).join(',') + ')';

  const svg = (body, size) => '<svg width="' + (size || 16) + '" height="' + (size || 16) + '" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round">' + body + '</svg>';
  const ICON = {
    cavity: svg('<path d="M2 3h12v9h-3V7.5H5V12H2z" fill="currentColor" stroke="none"/>'),
    core: svg('<path d="M2 13h12V9.5h-3.5V4h-5v5.5H2z" fill="currentColor" stroke="none"/>'),
    slider: svg('<path d="M1.5 4.5h7v7h-7z" fill="currentColor" stroke="none"/><path d="M10 8h4.5M12.5 5.8 14.7 8l-2.2 2.2"/>'),
    lifter: svg('<path d="M3.5 14h3.4L10.5 3.5V2H7.6z" fill="currentColor" stroke="none"/><path d="M11 12.5l3-3M14 12.2V9.5h-2.7"/>'),
    pin: svg('<path d="M6.8 5h2.4v9H6.8z" fill="currentColor" stroke="none"/><path d="M8 4V1.2M6 3l2-2 2 2"/>'),
    other: svg('<path d="M3 4h10v8H3z" fill="currentColor" stroke="none"/>'),
    play: svg('<path d="M4.5 2.8v10.4l8.6-5.2z" fill="currentColor" stroke="none"/>', 18),
    pause: svg('<path d="M4 3h3v10H4zM9 3h3v10H9z" fill="currentColor" stroke="none"/>', 18),
    start: svg('<path d="M3.5 3v10" /><path d="M12.5 3.2v9.6L5.6 8z" fill="currentColor" stroke="none"/>'),
    end: svg('<path d="M12.5 3v10" /><path d="M3.5 3.2v9.6L10.4 8z" fill="currentColor" stroke="none"/>'),
    prev: svg('<path d="M9.8 3.2 5 8l4.8 4.8"/>'),
    next: svg('<path d="M6.2 3.2 11 8l-4.8 4.8"/>'),
    left: svg('<path d="M9.8 3.2 5 8l4.8 4.8"/>', 14),
    right: svg('<path d="M6.2 3.2 11 8l-4.8 4.8"/>', 14),
    home: svg('<path d="M2.2 8 8 2.6 13.8 8"/><path d="M4 7v6.2h8V7"/>', 14),
    section: svg('<path d="M2.5 4.2 8 1.8l5.5 2.4v7.6L8 14.2l-5.5-2.4z"/><path d="M8 1.8v12.4" stroke-dasharray="1.6 1.6"/><path d="M8 6.6l5.5-2.4v7.6L8 14.2z" fill="currentColor" stroke="none" opacity=".9"/>', 18),
    steelAuto: svg('<path d="M2.5 2.5h11v11h-11z"/><path d="M2.5 13.5l11-11v11z" fill="currentColor" stroke="none"/>', 18),
    steelSolid: svg('<path d="M2.5 2.5h11v11h-11z" fill="currentColor"/>', 18),
    steelGlass: svg('<path d="M2.5 2.5h11v11h-11z"/><path d="M5.5 5.5h5v5h-5z" stroke-dasharray="1.5 1.5"/>', 18),
    flip: svg('<path d="M3 5.5h9M9.8 3.2 12.2 5.5 9.8 7.8M13 10.5H4M6.2 8.2 3.8 10.5l2.4 2.3"/>', 14),
    unmark: svg('<circle cx="8" cy="8" r="5.2"/><path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4"/>', 18),
  };
  const arrowSVG = '<svg class="arrow" viewBox="-10 -10 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><g><path d="M-6.5 0H6M2.4 -3.4 6.2 0 2.4 3.4"/></g></svg>';

  // ------------------------------------------------------------------ state
  let R = null;
  try { R = new PRenderer(canvas); } catch (error) { fatal('This window needs WebGL2, and this browser did not provide it.'); return; }

  const S = {
    url: null, name: '', parts: [], cur: 0,
    cam: { target: [0, 0, 0], az: -0.92, el: 0.47, wpp: 1 },
    section: { on: false, axis: 'pull', n: [0, -1, 0], depth: 0, flip: false, d: 0 },
    steel: 'auto',            // auto: steel is see-through until it moves. solid. glass.
    selected: null, hover: null, hoverFace: -1,
    playing: false, lastClick: null,
    scene: { centre: [0, 0, 0], radius: 100 },
  };
  const HOME = { az: -0.92, el: 0.47 };
  let dirty = true, camFly = null, timeFly = null, lastTick = 0, loadToken = 0, cutKey = '';
  const listeners = {};

  function fatal(text) {
    const box = document.createElement('div');
    box.id = 'fatal'; box.innerHTML = '<div>' + text + '</div>';
    document.body.appendChild(box);
  }
  const part = () => S.parts[S.cur] || null;
  const invalidate = () => { if (!dirty) { dirty = true; requestAnimationFrame(tick); } };

  function emit(name, detail) {
    (listeners[name] || []).forEach((fn) => { try { fn(detail); } catch (error) { console.error(error); } });
    try { window.dispatchEvent(new CustomEvent('prometheus:' + name, { detail })); } catch (error) { /* old browser */ }
    if (window.parent && window.parent !== window) {
      try { window.parent.postMessage({ prometheus: name, detail }, '*'); } catch (error) { /* not allowed */ }
    }
  }

  // ------------------------------------------------------------------ one line of text
  const WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve'];
  const count = (n, one, many) => (n < WORDS.length ? WORDS[n] : String(n)) + ' ' + (n === 1 ? one : many);
  const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const mm3 = (v) => Math.round(v).toLocaleString('en-US') + ' mm³';
  function say(text, bad) {
    const el = $('say');
    el.textContent = text;
    el.classList.toggle('bad', !!bad);
    el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
    el.title = text;
  }
  function caughtLine(P) {
    if (!P.caught.length) return 'Nothing caught.';
    return capital(count(P.caught.length, 'lump', 'lumps')) + ' caught, ' + mm3(P.caughtVolume) + '.';
  }
  function partLine(P) {
    return P.name + ': ' + count(P.pieces.length, 'piece', 'pieces') + '. ' + caughtLine(P);
  }

  // ------------------------------------------------------------------ loading a result folder
  async function load(url, options) {
    options = options || {};
    const token = ++loadToken;
    const base = String(url).replace(/\\/g, '/').replace(/\/mold\.json$/i, '').replace(/\/+$/, '');
    const fetchOne = async (relative, kind) => {
      const response = await fetch(base + '/' + relative, { cache: 'no-store' });
      if (!response.ok) throw new Error(relative + ' (' + response.status + ')');
      return kind === 'json' ? response.json() : response.arrayBuffer();
    };
    let mold;
    try { mold = await fetchOne('mold.json', 'json'); }
    catch (error) {
      if (!options.quiet) say('Could not read ' + base + '/mold.json.', true);
      throw error;
    }
    const missing = [];
    const meshOf = async (relative) => {
      if (!relative) return null;
      try { return PMesh.build(PMesh.parseSTL(await fetchOne(relative))); }
      catch (error) { missing.push(relative); return null; }
    };
    const specs = Array.isArray(mold.parts) ? mold.parts : [];
    const loaded = await Promise.all(specs.map(async (spec) => ({
      spec,
      part: await meshOf(spec.part),
      pieces: await Promise.all((spec.pieces || []).map((p) => meshOf(p.mesh))),
      caught: await Promise.all((spec.caught || []).map((p) => meshOf(p.mesh))),
    })));
    if (token !== loadToken) return api.state();

    // What to carry over, so a rebuilt result opens exactly where the last one was left.
    const before = { url: S.url, cur: S.cur, parts: S.parts.map((P) => ({ name: P.name, t: P.t, env: P.env })) };
    const saved = (!before.url && !options.fresh) ? recall(base) : null;
    S.parts.forEach((P) => P.bodies.forEach((b) => R.free(b.gpu)));
    S.selected = S.hover = null; S.hoverFace = -1;
    S.parts = loaded.map((entry, index) => makePart(entry, index));
    S.url = base;
    S.name = base.split('/').filter(Boolean).pop() || 'result';
    const same = before.url === base && before.parts.length === S.parts.length;
    S.parts.forEach((P, i) => {
      const old = same ? before.parts[i] : null;
      if (old && old.name === P.name) P.t = old.t;
      else if (saved && saved.t && saved.names && saved.names[i] === P.name) P.t = clamp(+saved.t[i] || 0, 0, 1);
      pose(P);
    });
    S.cur = same ? clamp(before.cur, 0, Math.max(0, S.parts.length - 1)) : (saved ? clamp(saved.cur | 0, 0, Math.max(0, S.parts.length - 1)) : 0);
    measureScene();
    buildChrome();
    const P = part();
    if (P) {
      const old = same ? before.parts[S.cur] : null;
      const alike = old && old.env && len(sub(boxCentre(old.env), boxCentre(P.env))) < 0.03 * P.reach && Math.abs(boxReach(old.env) - P.reach) < 0.03 * P.reach;
      if (alike) { /* same place, same size: leave the view exactly as it is */ }
      else if (same) flyTo(Object.assign({ az: S.cam.az, el: S.cam.el }, fit(P, S.cam.az, S.cam.el)), 500);
      else if (saved && saved.cam) { Object.assign(S.cam, saved.cam); camFly = null; }
      else { Object.assign(S.cam, HOME, fit(P, HOME.az, HOME.el)); camFly = null; }
      if (saved && saved.steel) setSteel(saved.steel, true);
    }
    updateSection();
    $('resultName').textContent = S.name;
    document.title = 'Prometheus - ' + S.name;
    if (missing.length) say('Could not read ' + missing.join(', ') + '. Everything else is shown.', true);
    else if (!options.quiet) {
      if (!S.parts.length) say('This result holds no parts.', true);
      else if (S.parts.length === 1) say(partLine(S.parts[0]), S.parts[0].caught.length > 0);
      else say(capital(count(S.parts.length, 'part', 'parts')) + '. ' + S.parts.map((Q) => Q.name + ': ' + (Q.caught.length ? count(Q.caught.length, 'lump', 'lumps') + ' caught' : 'nothing caught')).join('. ') + '.', S.parts.some((Q) => Q.caught.length));
    }
    invalidate();
    requestAnimationFrame(drawThumbs);
    emit('load', api.state());
    return api.state();
  }

  function makePart(entry, index) {
    const spec = entry.spec;
    const P = {
      index, name: String(spec.name || 'part ' + (index + 1)), pull: unit(spec.pull || [0, 0, 1]),
      bodies: [], pieces: [], caught: [], steps: [], t: 0, marks: new Map(), markSerial: 0, partBody: null, caughtVolume: 0,
      seconds: spec.seconds,
    };
    const addBody = (kind, name, mesh, extra) => {
      if (!mesh) return null;
      const body = Object.assign({ kind, name, mesh, gpu: R.body(mesh), off: [0, 0, 0], moved: 0, travel: 0, moves: [], part: P }, extra);
      P.bodies.push(body);
      return body;
    };
    P.partBody = addBody('part', P.name, entry.part, { color: PLASTIC });
    const seen = {};
    (spec.pieces || []).forEach((piece, i) => {
      const role = ROLES[piece.role] ? piece.role : 'other';
      const nth = seen[role] = (seen[role] || 0) + 1;
      const shade = SHADES[(nth - 1) % SHADES.length];
      const color = ROLES[role].color.map((v) => clamp(v * shade + (shade > 1 ? 0.04 : 0), 0, 1));
      const moves = (piece.moves || []).map((m) => ({ dir: unit(m.dir || [0, 0, 1]), mm: Math.max(0, +m.mm || 0) }));
      const body = addBody('piece', String(piece.name || role + '-' + nth), entry.pieces[i], { role, color, moves, order: i });
      if (!body) return;
      body.travel = moves.reduce((s, m) => s + m.mm, 0);
      P.pieces.push(body);
      moves.forEach((move, j) => {
        const last = j === moves.length - 1;
        const word = last ? ROLES[role].word : (role === 'lifter' ? 'steps' : 'shifts');
        P.steps.push({ body, dir: move.dir, mm: move.mm, label: body.name + ' ' + word, last });
      });
    });
    (spec.caught || []).forEach((lump, i) => {
      const body = addBody('caught', String(lump.name || 'caught-' + (i + 1)), entry.caught[i], { color: CAUGHT, note: lump.note || '' });
      if (!body) return;
      P.caught.push(body);
      P.caughtVolume += body.mesh.volume;
    });
    // The closed mold, and everything the opening sweeps through. The view is fitted to the second.
    const box = emptyBox(), env = emptyBox();
    P.bodies.forEach((b) => {
      growBox(box, b.mesh.box.min); growBox(box, b.mesh.box.max);
      growBox(env, b.mesh.box.min); growBox(env, b.mesh.box.max);
      let off = [0, 0, 0];
      b.moves.forEach((m) => {
        off = add(off, mul(m.dir, m.mm));
        growBox(env, add(b.mesh.box.min, off)); growBox(env, add(b.mesh.box.max, off));
      });
    });
    if (!P.bodies.length) { growBox(box, [0, 0, 0]); growBox(env, [0, 0, 0]); }
    P.box = box; P.env = env;
    P.centre = boxCentre(box);
    P.size = Math.max(1e-3, len(sub(box.max, box.min)));
    P.reach = boxReach(env);
    return P;
  }
  const emptyBox = () => ({ min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] });
  function growBox(box, p) { for (let k = 0; k < 3; k++) { if (p[k] < box.min[k]) box.min[k] = p[k]; if (p[k] > box.max[k]) box.max[k] = p[k]; } }
  const boxCentre = (box) => mul(add(box.min, box.max), 0.5);
  const boxReach = (box) => Math.max(1e-3, len(sub(box.max, box.min)) / 2);
  function boxCorners(box) {
    const out = [];
    for (let i = 0; i < 8; i++) out.push([i & 1 ? box.max[0] : box.min[0], i & 2 ? box.max[1] : box.min[1], i & 4 ? box.max[2] : box.min[2]]);
    return out;
  }
  function measureScene() {
    const all = emptyBox();
    S.parts.forEach((P) => { growBox(all, P.env.min); growBox(all, P.env.max); });
    if (!S.parts.length) { growBox(all, [-50, -50, -50]); growBox(all, [50, 50, 50]); }
    S.scene = { centre: boxCentre(all), radius: boxReach(all) };
  }

  // ------------------------------------------------------------------ the opening
  function pose(P) {
    const at = P.t * P.steps.length;
    P.pieces.forEach((b) => { b.off = [0, 0, 0]; b.moved = 0; });
    P.steps.forEach((step, i) => {
      const k = clamp(at - i, 0, 1);
      if (k <= 0) return;
      step.body.off = add(step.body.off, mul(step.dir, step.mm * k));
      step.body.moved += step.mm * k;
    });
  }
  function setOpening(t, P, source) {
    P = P || part();
    if (!P) return 0;
    t = clamp(+t || 0, 0, 1);
    if (t === P.t) return t;
    P.t = t;
    pose(P);
    if (P === part()) paintTimeline();
    invalidate();
    remember();
    emit('opening', { part: P.name, partIndex: P.index, opening: t, step: stepAt(P), source: source || 'api' });
    return t;
  }
  function stepAt(P) {
    const n = P.steps.length;
    if (!n) return { index: 0, of: 0, label: '', done: 0 };
    const at = P.t * n, i = Math.min(n - 1, Math.floor(at + 1e-9));
    return { index: at >= n - 1e-9 ? n : i, of: n, label: P.steps[i].label, done: clamp(at - i, 0, 1) };
  }
  function boundary(P, direction) {
    const n = P.steps.length;
    if (!n) return 0;
    const at = P.t * n, eps = 1e-6;
    return direction > 0 ? Math.min(n, Math.floor(at + eps) + 1) / n : Math.max(0, Math.ceil(at - eps) - 1) / n;
  }
  function glide(to, P) {                    // move the timeline to a place over a short time
    P = P || part();
    if (!P) return;
    stopPlay();
    const distance = Math.abs(to - P.t) * Math.max(1, P.steps.length);
    if (distance < 1e-6) return;
    timeFly = { P, from: P.t, to, start: performance.now(), ms: clamp(distance * 620, 180, 1400) };
    invalidate();
  }
  function play() {
    const P = part();
    if (!P || !P.steps.length) return false;
    timeFly = null;
    if (P.t >= 1 - 1e-6) setOpening(0, P, 'play');
    S.playing = true; lastTick = performance.now();
    paintPlay(); invalidate(); emit('play', { playing: true });
    return true;
  }
  function stopPlay() {
    if (!S.playing) return;
    S.playing = false; paintPlay(); emit('play', { playing: false });
  }

  // ------------------------------------------------------------------ the camera (parallel, Z up)
  function basis(az, el) {
    const ca = Math.cos(az), sa = Math.sin(az), ce = Math.cos(el), se = Math.sin(el);
    const d = [ce * ca, ce * sa, se];                 // from the model towards the eye
    const r = [-sa, ca, 0];
    const f = [-d[0], -d[1], -d[2]];
    return { d, r, f, u: cross(r, f) };
  }
  function insets() {
    const side = $('pieces').hidden ? 20 : $('pieces').offsetWidth + 26;
    return { l: 58, r: Math.max(side, 126), t: 64, b: $('dock').offsetHeight + 16 };
  }
  function fit(P, az, el, box) {
    const { r, u } = basis(az, el);
    box = box || P.env;
    const c = boxCentre(box);
    let ex = 1e-3, ey = 1e-3;
    boxCorners(box).forEach((p) => { const v = sub(p, c); ex = Math.max(ex, Math.abs(dot(v, r))); ey = Math.max(ey, Math.abs(dot(v, u))); });
    const ins = insets();
    const w = Math.max(160, canvas.clientWidth - ins.l - ins.r), h = Math.max(160, canvas.clientHeight - ins.t - ins.b);
    return { target: c, wpp: Math.max(2 * ex / w, 2 * ey / h) * 1.07 };
  }
  function viewOf(cam, W, H, cx, cy) {
    const b = basis(cam.az, cam.el), T = cam.target;
    const zr = len(sub(T, S.scene.centre)) + S.scene.radius * 1.05 + 1;
    const sx = 2 / (cam.wpp * W), sy = 2 / (cam.wpp * H), sz = 1 / zr;
    const vp = new Float32Array([
      b.r[0] * sx, b.u[0] * sy, b.f[0] * sz, 0,
      b.r[1] * sx, b.u[1] * sy, b.f[1] * sz, 0,
      b.r[2] * sx, b.u[2] * sy, b.f[2] * sz, 0,
      -dot(T, b.r) * sx + cx * 2 / W, -dot(T, b.u) * sy + cy * 2 / H, -dot(T, b.f) * sz, 1]);
    const view = new Float32Array([b.r[0], b.u[0], b.d[0], b.r[1], b.u[1], b.d[1], b.r[2], b.u[2], b.d[2]]);
    return { vp, view, b, zr, W, H, cx, cy, cam };
  }
  function liveView() {
    const ins = insets();
    return viewOf(S.cam, canvas.clientWidth, canvas.clientHeight, (ins.l - ins.r) / 2, (ins.b - ins.t) / 2);
  }
  function toScreen(v, p) {
    const q = sub(p, v.cam.target);
    return [v.W / 2 + v.cx + dot(q, v.b.r) / v.cam.wpp, v.H / 2 - v.cy - dot(q, v.b.u) / v.cam.wpp];
  }
  function rayAt(v, x, y) {
    const px = (x - v.W / 2 - v.cx) * v.cam.wpp, py = (v.H / 2 - y - v.cy) * v.cam.wpp;
    const o = add(add(add(v.cam.target, mul(v.b.r, px)), mul(v.b.u, py)), mul(v.b.f, -v.zr * 2));
    return { o, f: v.b.f };
  }
  function flyTo(to, ms) {
    const from = { target: S.cam.target.slice(), az: S.cam.az, el: S.cam.el, wpp: S.cam.wpp };
    const goal = Object.assign({}, from, to);
    let turn = goal.az - from.az;
    turn = Math.atan2(Math.sin(turn), Math.cos(turn));
    goal.az = from.az + turn;
    if (!ms) { Object.assign(S.cam, goal); camFly = null; invalidate(); remember(); return; }
    camFly = { from, goal, start: performance.now(), ms };
    invalidate();
  }
  function setView(what, up) {
    const P = part();
    let d = null;
    if (typeof what === 'string') {
      const name = what.toLowerCase();
      if (name === 'home' || name === 'iso') { goHome(); return true; }
      const named = { top: [0, 0, -1], bottom: [0, 0, 1], front: [0, 1, 0], back: [0, -1, 0], left: [1, 0, 0], right: [-1, 0, 0] };
      if (named[name]) d = named[name];
      else if (name === 'pull' && P) d = mul(P.pull, -1);
      else if (name === 'against' && P) d = P.pull;
      else if (name === 'side' && P) { const s = cross(P.pull, Math.abs(P.pull[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]); d = unit(s); }
      else return false;
    } else if (Array.isArray(what) && what.length === 3) d = what.map(Number);
    else return false;
    const eye = mul(unit(d), -1);                     // the eye sits opposite to where it looks
    const el = Math.asin(clamp(eye[2], -1, 1));
    let az = S.cam.az;
    if (Math.hypot(eye[0], eye[1]) > 1e-4) az = Math.atan2(eye[1], eye[0]);
    else if (Array.isArray(up) && Math.hypot(up[0], up[1]) > 1e-4) az = Math.atan2(-up[1] * Math.sign(eye[2] || 1), -up[0] * Math.sign(eye[2] || 1));
    flyTo({ az, el }, 420);
    return true;
  }
  function goHome() {
    const P = part();
    if (!P) return;
    flyTo(Object.assign({}, HOME, fit(P, HOME.az, HOME.el)), 480);
  }

  // ------------------------------------------------------------------ steel: glass or solid
  function solidity(b) {
    if (b.kind !== 'piece') return 1;
    if (S.steel === 'solid') return 1;
    if (S.steel === 'glass') return 0;
    if (S.section.on) return 1;
    const enough = Math.max(1e-6, Math.min(0.06 * b.part.size, 0.5 * b.travel));
    return smooth(b.moved / enough);
  }
  function setSteel(mode, quiet) {
    if (!['auto', 'solid', 'glass'].includes(mode)) return S.steel;
    S.steel = mode;
    const button = $('toolSteel');
    button.innerHTML = ICON[{ auto: 'steelAuto', solid: 'steelSolid', glass: 'steelGlass' }[mode]];
    button.title = { auto: 'Steel: see-through until it moves', solid: 'Steel: solid', glass: 'Steel: see-through' }[mode] + '  (D)';
    button.classList.toggle('on', mode !== 'auto');
    if (!quiet) { say({ auto: 'Steel is see-through until it moves.', solid: 'Steel shown solid.', glass: 'Steel shown see-through.' }[mode]); remember(); }
    invalidate();
    return mode;
  }

  // ------------------------------------------------------------------ section cut
  function sectionNormal(axis) {
    const P = part(), b = basis(S.cam.az, S.cam.el);
    let n;
    if (axis === 'x') n = [1, 0, 0];
    else if (axis === 'y') n = [0, 1, 0];
    else if (axis === 'z') n = [0, 0, 1];
    else {
      const pull = P ? P.pull : [0, 0, 1];
      n = sub(b.d, mul(pull, dot(b.d, pull)));        // facing the eye, and holding the pull line
      if (len(n) < 0.05) n = sub(b.r, mul(pull, dot(b.r, pull)));
      n = unit(n);
    }
    if (dot(n, b.d) < 0) n = mul(n, -1);              // take away the half that faces the eye
    return n;
  }
  function updateSection() {
    const P = part(), s = S.section;
    if (P) {
      const half = sub(P.box.max, P.box.min).reduce((sum, e, k) => sum + Math.abs(s.n[k]) * e / 2, 0);
      s.d = dot(s.n, P.centre) + s.depth * half * (s.flip ? -1 : 1);
    }
    $('toolSection').classList.toggle('on', s.on);
    $('sectionBox').hidden = !s.on;
    $('sectionDepth').value = Math.round(s.depth * 1000);
    document.querySelectorAll('#sectionAxis button').forEach((b) => b.classList.toggle('on', b.dataset.axis === s.axis));
    cutKey = '';
    invalidate();
  }
  function setSection(spec, quiet) {
    const s = S.section, P = part();
    if (spec === false || spec === null || spec === 'off') s.on = false;
    else {
      if (spec === true || spec === undefined || spec === 'on') spec = {};
      if (typeof spec === 'string') spec = { axis: spec };
      const wasOn = s.on;
      s.on = spec.on !== false;
      if (Array.isArray(spec.normal)) { s.axis = 'custom'; s.n = unit(spec.normal.map(Number)); s.flip = false; }
      else if (spec.axis !== undefined) {
        const axis = String(spec.axis).toLowerCase();
        s.axis = ['x', 'y', 'z', 'pull'].includes(axis) ? axis : 'pull';
        s.n = sectionNormal(s.axis); s.flip = false;
      } else if (!wasOn && s.axis !== 'custom') { s.n = sectionNormal(s.axis); s.flip = false; }   // switched on again: face the eye again
      if (spec.flip) { s.n = mul(s.n, -1); s.flip = !s.flip; }
      if (typeof spec.depth === 'number') s.depth = clamp(spec.depth, -1, 1);
      if (P && (typeof spec.offset === 'number' || Array.isArray(spec.point))) {
        const half = sub(P.box.max, P.box.min).reduce((sum, e, k) => sum + Math.abs(s.n[k]) * e / 2, 0) || 1;
        const mm = Array.isArray(spec.point) ? dot(s.n, sub(spec.point.map(Number), P.centre)) : spec.offset;
        s.depth = clamp(mm / half * (s.flip ? -1 : 1), -1, 1);
      }
    }
    updateSection();
    if (!quiet) say(s.on ? 'Section cut ' + ({ x: 'across X', y: 'across Y', z: 'across Z', pull: 'along the pull', custom: 'on a chosen plane' }[s.axis]) + '.' : 'Section cut off.');
    remember();
    return { on: s.on, axis: s.axis, normal: s.n.slice(), depth: s.depth };
  }

  // ------------------------------------------------------------------ what is under the pointer
  function pick(x, y) {
    const P = part();
    if (!P) return null;
    const v = liveView(), ray = rayAt(v, x, y), o = ray.o, f = ray.f, s = S.section;
    let tMin = 0, tMax = Infinity, capT = null;
    if (s.on) {
      const along = dot(f, s.n), from = dot(o, s.n) - s.d;      // kept where n.p - d <= 0
      if (Math.abs(along) > 1e-9) {
        const tp = -from / along;
        if (along < 0) { tMin = Math.max(0, tp); capT = tp; } else tMax = tp;
      } else if (from > 0) return null;
    }
    let solid = null, glass = null;
    for (const b of P.bodies) {
      const ox = o[0] - b.off[0], oy = o[1] - b.off[1], oz = o[2] - b.off[2];
      let hit = null;
      if (capT !== null && capT > 0 && PMesh.inside(b.mesh, ox, oy, oz, f[0], f[1], f[2], capT)) hit = { t: capT, triangle: -1 };
      else hit = PMesh.raycast(b.mesh, ox, oy, oz, f[0], f[1], f[2], tMin, tMax);
      if (!hit) continue;
      hit.body = b;
      const seeThrough = hit.triangle >= 0 && solidity(b) < 0.5;
      if (seeThrough) { if (!glass || hit.t < glass.t) glass = hit; }
      else if (!solid || hit.t < solid.t) solid = hit;
    }
    const hit = solid || glass;
    if (!hit) return null;
    const b = hit.body, shown = add(o, mul(f, hit.t));
    hit.cut = hit.triangle < 0;
    hit.shown = shown;
    hit.point = sub(shown, b.off);                               // in the STEP file's own coordinates
    hit.normal = hit.cut ? s.n.slice() : [b.mesh.fn[hit.triangle * 3], b.mesh.fn[hit.triangle * 3 + 1], b.mesh.fn[hit.triangle * 3 + 2]];
    hit.face = hit.cut ? -1 : b.mesh.face[hit.triangle];
    return hit;
  }
  function dirText(v) {
    const names = ['X', 'Y', 'Z'];
    for (let k = 0; k < 3; k++) if (Math.abs(v[k]) > 0.99985) return (v[k] > 0 ? '+' : '−') + names[k];
    return v.map((c) => { const r = round(c, 2); return (Object.is(r, -0) ? 0 : r).toString().replace('-', '−'); }).join(', ');
  }
  function describe(b) {
    if (b.kind === 'part') return b.name + ': the part. Pull ' + dirText(b.part.pull) + '.';
    if (b.kind === 'caught') return b.name + ' cannot come out' + (b.note ? ': ' + b.note : '') + '. ' + mm3(b.mesh.volume) + '.';
    const way = b.moves.map((m) => dirText(m.dir) + ', ' + round(m.mm, 1) + ' mm').join(', then ');
    const kind = b.role === 'other' || b.name.toLowerCase().indexOf(b.role) === 0 ? '' : ' (' + b.role + ')';
    return b.name + kind + (way ? '. Moves ' + way + '.' : '. It does not move.');
  }
  function click(x, y) {
    const P = part(), hit = pick(x, y);
    if (!P) return;
    if (!hit) { if (S.selected) { S.selected = null; paintList(); invalidate(); } return; }
    const b = hit.body;
    const record = {
      part: P.name, partIndex: P.index, body: b.kind, name: b.name, role: b.role || null,
      point: hit.point.map((c) => round(c, 4)), normal: hit.normal.map((c) => round(c, 5)),
      shownAt: hit.shown.map((c) => round(c, 4)), face: hit.face, onSection: hit.cut, marked: false,
      opening: P.t, time: Date.now(),
    };
    if (b.kind === 'part' && !hit.cut) {
      if (P.marks.has(hit.face)) { P.marks.delete(hit.face); say('Mark removed from ' + P.name + '.'); }
      else {
        P.marks.set(hit.face, { n: ++P.markSerial, face: hit.face, point: record.point, normal: record.normal, area: round(b.mesh.faces[hit.face].area, 2) });
        record.marked = true;
        say('Face ' + P.markSerial + ' marked on ' + P.name + ' at ' + record.point.map((c) => round(c, 1)).join(', ') + ', facing ' + dirText(hit.normal) + '.');
      }
      paintFlags(P); paintMarksTool();
    } else {
      S.selected = b;
      paintList();
      say(describe(b), b.kind === 'caught');
    }
    S.lastClick = record;
    invalidate();
    emit('click', record);
  }
  function paintFlags(P) {
    const b = P.partBody;
    if (!b) return;
    const flags = b.gpu.flags, face = b.mesh.face, hot = (P === part()) ? S.hoverFace : -1;
    for (let t = 0; t < face.length; t++) {
      const value = (P.marks.has(face[t]) ? 1 : 0) + (face[t] === hot ? 2 : 0);
      flags[t * 3] = flags[t * 3 + 1] = flags[t * 3 + 2] = value;
    }
    R.setFlags(b.gpu, flags);
  }
  function paintMarksTool() {
    const P = part();
    $('toolMarks').hidden = !(P && P.marks.size);
  }
  function hoverAt(x, y) {
    const hit = (x === null) ? null : pick(x, y);
    const body = hit ? hit.body : null;
    const face = hit && body.kind === 'part' && !hit.cut ? hit.face : -1;
    canvas.classList.toggle('point', face >= 0);
    if (body === S.hover && face === S.hoverFace) return;
    S.hover = body && body.kind !== 'part' ? body : null;
    S.hoverFace = face;
    const P = part();
    if (P) paintFlags(P);
    paintList();
    invalidate();
  }

  // ------------------------------------------------------------------ building a frame
  function buildFrame(v, only) {
    const P = only || part(), s = S.section;
    const frame = {
      vp: v.vp, view: v.view, look: v.b.f, clip: null, capQuad: null, pixel: v.cam.wpp / R.dpr,
      background: only ? [[1, 1, 1], [1, 1, 1]] : BACK, mark: MARK, ink: [INK[0], INK[1], INK[2], 1],
      solids: [], glass: [], caps: [], traces: null, arrows: null, traceColor: [0.1, 0.12, 0.16, 0.75], arrowColor: [INK[0], INK[1], INK[2], 1],
    };
    if (!P) return frame;
    const cutting = s.on && !only;
    if (cutting) {
      frame.clip = [s.n[0], s.n[1], s.n[2], s.d];
      const helper = Math.abs(s.n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
      const tu = unit(cross(helper, s.n)), tv = cross(s.n, tu);
      const c = add(P.centre, mul(s.n, s.d - dot(s.n, P.centre))), big = (S.scene.radius + len(sub(P.centre, S.scene.centre))) * 3;
      const q = (a, b) => add(c, add(mul(tu, a * big), mul(tv, b * big)));
      frame.capQuad = new Float32Array([].concat(q(-1, -1), q(1, -1), q(-1, 1), q(1, 1)));
      frame.tu = tu; frame.tv = tv;
    }
    const gap = Math.pow(2, Math.round(Math.log2(Math.max(1e-6, v.cam.wpp * 9))));
    const traces = [], arrows = [];
    const others = only ? [] : S.parts.filter((Q) => Q !== P);
    for (const Q of others) {
      for (const b of Q.bodies) {
        frame.glass.push({ body: b.gpu, offset: b.off, color: b.kind === 'part' ? [0.62, 0.65, 0.69] : [0.70, 0.73, 0.77], alpha: b.kind === 'part' ? 0.55 : 0.22, glass: 1,
          edge: [0.30, 0.34, 0.40, b.kind === 'part' ? 0.45 : 0.22], edgeWidth: 1, soft: 0, clip: false });
      }
    }
    P.bodies.forEach((b, i) => {
      if (only && b.kind === 'piece') return;
      const hot = !only && (b === S.selected || b === S.hover);
      const solidness = only ? 1 : solidity(b);
      const item = {
        body: b.gpu, offset: only ? [0, 0, 0] : b.off, color: b.color, alpha: hot ? 0.62 : 0.36, glass: 1 - solidness,
        shine: b.kind === 'part' ? 0.07 : 0.2, lift: hot ? 0.16 : 0,
        edge: [INK[0], INK[1], INK[2], 0.92], edgeWidth: hot ? 2.1 : 1.25, clip: true,
      };
      if (solidness < 0.995) {
        const dark = b.color.map((c) => c * 0.55);
        item.edge = [mix(dark[0], INK[0], solidness), mix(dark[1], INK[1], solidness), mix(dark[2], INK[2], solidness), mix(hot ? 0.95 : 0.7, 0.92, solidness)];
        frame.glass.push(item);
      } else frame.solids.push(item);
      if (cutting) {
        const sign = i % 2 ? -1 : 1;
        item.capColor = b.kind === 'part' ? b.color.map((c) => c * 0.62) : b.color.map((c) => mix(c, 1, 0.10));
        item.capInk = b.kind === 'part' ? b.color.map((c) => c * 0.34) : b.color.map((c) => c * 0.52);
        item.hatch = unit(add(frame.tu, mul(frame.tv, sign)));
        item.hatchGap = b.kind === 'part' ? gap / 2 : gap;
        frame.caps.push(item);
      }
      if (only || b.kind !== 'piece') return;
      // a dashed trace from where the piece sat to where it is now
      if (b.moved > 1e-6) {
        let from = b.mesh.centre, at = P.t * P.steps.length;
        P.steps.forEach((step, k) => {
          if (step.body !== b) return;
          const done = clamp(at - k, 0, 1);
          if (done <= 0) return;
          const to = add(from, mul(step.dir, step.mm * done));
          traces.push(from[0], from[1], from[2], to[0], to[1], to[2], 0, 0, 1, 0, 0, 1, 2);
          from = to;
        });
      }
      // the way out of a piece that is pointed at
      if (hot && b.moves.length) {
        const at = P.t * P.steps.length;
        let move = b.moves[b.moves.length - 1];
        for (let k = 0, seen = 0; k < P.steps.length; k++) {
          if (P.steps[k].body !== b) continue;
          if (at < k + 1 - 1e-9) { move = b.moves[seen]; break; }
          seen++;
        }
        const from = add(b.mesh.centre, b.off), reach = Math.max(46 * v.cam.wpp, Math.min(0.3 * P.size, 110 * v.cam.wpp));
        const to = add(from, mul(move.dir, reach));
        arrows.push(from[0], from[1], from[2], to[0], to[1], to[2], 0, 0, 1, 0, 0, 1, 2);
        const side = cross(move.dir, v.b.f);
        if (len(side) > 0.2) {
          const wing = mul(unit(side), 6.5 * v.cam.wpp), back = mul(move.dir, -11 * v.cam.wpp);
          const a = add(to, add(back, wing)), c = add(to, sub(back, wing));
          arrows.push(to[0], to[1], to[2], a[0], a[1], a[2], 0, 0, 1, 0, 0, 1, 2, to[0], to[1], to[2], c[0], c[1], c[2], 0, 0, 1, 0, 0, 1, 2);
        }
      }
    });
    if (traces.length) frame.traces = new Float32Array(traces);
    if (arrows.length) frame.arrows = new Float32Array(arrows);
    if (cutting) {
      const key = s.n.join() + '|' + s.d + '|' + P.index + '|' + P.t + '|' + S.url;
      if (key !== cutKey) {
        cutKey = key;
        const rows = [];
        P.bodies.forEach((b) => PMesh.slice(b.mesh, b.off, s.n[0], s.n[1], s.n[2], s.d, rows));
        R.refill(R.cut, new Float32Array(rows.length ? rows : 13));
        if (!rows.length) R.cut.count = 0;
      }
    }
    return frame;
  }

  // ------------------------------------------------------------------ every frame
  function tick(now) {
    dirty = false;
    now = now || performance.now();
    let more = false;
    if (camFly) {
      const k = clamp((now - camFly.start) / camFly.ms, 0, 1), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      const a = camFly.from, g = camFly.goal;
      S.cam.target = [mix(a.target[0], g.target[0], e), mix(a.target[1], g.target[1], e), mix(a.target[2], g.target[2], e)];
      S.cam.az = mix(a.az, g.az, e); S.cam.el = mix(a.el, g.el, e);
      S.cam.wpp = Math.exp(mix(Math.log(a.wpp), Math.log(g.wpp), e));
      if (k >= 1) { camFly = null; remember(); } else more = true;
    }
    if (timeFly) {
      const k = clamp((now - timeFly.start) / timeFly.ms, 0, 1), e = k * k * (3 - 2 * k);
      setOpening(mix(timeFly.from, timeFly.to, e), timeFly.P, 'glide');
      if (k >= 1) { const done = timeFly; timeFly = null; setOpening(done.to, done.P, 'glide'); } else more = true;
    }
    if (S.playing) {
      const P = part();
      if (!P || !P.steps.length) stopPlay();
      else {
        const dt = Math.min(80, now - lastTick);
        const t = P.t + dt / 1500 / P.steps.length;
        setOpening(t, P, 'play');
        if (t >= 1) stopPlay(); else more = true;
      }
    }
    lastTick = now;
    R.resize();
    const v = liveView();
    R.draw(buildFrame(v, null));
    paintOverlays(v);
    if (more) invalidate();
  }

  // ------------------------------------------------------------------ things drawn beside the model
  function paintOverlays(v) {
    const P = part();
    // numbered pins on marked faces
    const host = $('pins'), marks = P ? Array.from(P.marks.values()) : [];
    while (host.children.length > marks.length) host.lastChild.remove();
    while (host.children.length < marks.length) { const pin = document.createElement('div'); pin.className = 'pin'; pin.innerHTML = '<b></b>'; host.appendChild(pin); }
    marks.forEach((m, i) => {
      const pin = host.children[i], at = toScreen(v, m.point);
      pin.style.transform = 'translate(' + at[0].toFixed(1) + 'px,' + at[1].toFixed(1) + 'px)';
      pin.firstChild.textContent = m.n;
      pin.classList.toggle('away', dot(m.normal, v.b.d) < -0.05);
    });
    paintAxes(v);
    paintArrows(v);
    // scale bar: true because the view has no perspective
    const want = 110 * v.cam.wpp, power = Math.pow(10, Math.floor(Math.log10(want)));
    const nice = [1, 2, 5, 10].map((k) => k * power).reduce((best, x) => Math.abs(x - want) < Math.abs(best - want) ? x : best);
    const bar = $('scale');
    bar.firstElementChild.style.width = (nice / v.cam.wpp).toFixed(1) + 'px';
    bar.lastElementChild.textContent = (nice >= 1 ? nice : round(nice, 3)) + ' mm';
  }
  function paintAxes(v) {
    const c = $('axes'), ratio = Math.min(window.devicePixelRatio || 1, 2), size = 104;
    if (c.width !== size * ratio) { c.width = c.height = size * ratio; }
    const g = c.getContext('2d');
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, size, size);
    const cx = 52, cy = 54, L = 31, b = v.b;
    const flat = (a, k) => [cx + dot(a, b.r) * k, cy - dot(a, b.u) * k];
    const axes = [['X', [1, 0, 0]], ['Y', [0, 1, 0]], ['Z', [0, 0, 1]]].map(([name, a]) => ({ name, a, depth: dot(a, b.d) }));
    g.lineCap = 'round';
    axes.forEach((axis) => {                         // the far ends, faint
      const p = flat(axis.a, -L * 0.55);
      g.strokeStyle = 'rgba(76,87,100,.35)'; g.lineWidth = 1; g.setLineDash([2, 3]);
      g.beginPath(); g.moveTo(cx, cy); g.lineTo(p[0], p[1]); g.stroke();
    });
    g.setLineDash([]);
    axes.sort((p, q) => p.depth - q.depth).forEach((axis) => {
      const p = flat(axis.a, L), near = axis.depth > -0.35;
      g.strokeStyle = near ? '#12171d' : '#8691a0'; g.lineWidth = axis.name === 'Z' ? 2 : 1.4;
      g.beginPath(); g.moveTo(cx, cy); g.lineTo(p[0], p[1]); g.stroke();
      const q = flat(axis.a, L + 10);
      g.fillStyle = near ? '#12171d' : '#8691a0';
      g.font = '700 11px "Cascadia Mono", Consolas, monospace'; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillText(axis.name, q[0], q[1] + 0.5);
    });
    g.fillStyle = '#12171d'; g.beginPath(); g.arc(cx, cy, 2.2, 0, 7); g.fill();
    const P = part();
    if (P) {                                          // the pull of this part, as a heavy arrow
      const p = flat(P.pull, L * 0.72), dx = p[0] - cx, dy = p[1] - cy, l = Math.hypot(dx, dy);
      g.strokeStyle = g.fillStyle = '#e0007a'; g.lineWidth = 3;
      if (l > 5) {
        const ux = dx / l, uy = dy / l;
        g.beginPath(); g.moveTo(cx, cy); g.lineTo(p[0] - ux * 5, p[1] - uy * 5); g.stroke();
        g.beginPath(); g.moveTo(p[0] + ux * 2, p[1] + uy * 2); g.lineTo(p[0] - ux * 7 - uy * 4.6, p[1] - uy * 7 + ux * 4.6); g.lineTo(p[0] - ux * 7 + uy * 4.6, p[1] - uy * 7 - ux * 4.6); g.closePath(); g.fill();
      } else {
        g.lineWidth = 2; g.beginPath(); g.arc(cx, cy, 6, 0, 7); g.stroke();
        if (dot(P.pull, b.d) > 0) { g.beginPath(); g.arc(cx, cy, 2.4, 0, 7); g.fill(); }
        else { g.beginPath(); g.moveTo(cx - 4, cy - 4); g.lineTo(cx + 4, cy + 4); g.moveTo(cx + 4, cy - 4); g.lineTo(cx - 4, cy + 4); g.stroke(); }
      }
      g.font = '600 9px "Segoe UI", system-ui, sans-serif'; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
      g.fillText('PULL', 2, 101);
    }
  }
  function paintArrows(v) {                           // the little arrows in the list follow the view
    document.querySelectorAll('#pieceList .arrow').forEach((el) => {
      const d = el._dir;
      if (!d) return;
      const x = dot(d, v.b.r), y = dot(d, v.b.u), group = el.firstChild;
      const flatLen = Math.hypot(x, y);
      const mode = flatLen < 0.3 ? (dot(d, v.b.d) > 0 ? 'near' : 'far') : 'flat';
      if (el._mode !== mode) {
        el._mode = mode;
        group.innerHTML = mode === 'flat' ? '<path d="M-6.5 0H6M2.4 -3.4 6.2 0 2.4 3.4"/>'
          : mode === 'near' ? '<circle r="5.5"/><circle r="1.6" fill="currentColor"/>' : '<circle r="5.5"/><path d="M-3.6 -3.6 3.6 3.6M3.6 -3.6 -3.6 3.6"/>';
      }
      group.setAttribute('transform', mode === 'flat' ? 'rotate(' + (Math.atan2(-y, x) * 180 / Math.PI).toFixed(1) + ')' : '');
    });
  }

  // ------------------------------------------------------------------ switcher, list, timeline
  function buildChrome() {
    const chips = $('chips');
    chips.innerHTML = '';
    $('switcher').hidden = S.parts.length === 0;
    S.parts.forEach((P, i) => {
      const chip = document.createElement('button');
      chip.className = 'chip';
      chip.title = P.name + (S.parts.length > 1 && i < 9 ? '  (' + (i + 1) + ')' : '');
      chip.innerHTML = '<canvas width="72" height="72"></canvas><span><span class="num"></span><span class="name"></span></span>' + (P.caught.length ? '<span class="bad"></span>' : '');
      chip.querySelector('.num').textContent = (i + 1) + ' / ' + S.parts.length;
      chip.querySelector('.name').textContent = P.name;
      if (P.caught.length) { chip.querySelector('.bad').textContent = P.caught.length; chip.querySelector('.bad').title = caughtLine(P); }
      chip.addEventListener('click', () => switchPart(i));
      chips.appendChild(chip);
    });
    const many = S.parts.length > 1;
    $('partPrev').hidden = $('partNext').hidden = !many;
    buildPart();
  }
  function buildPart() {
    const P = part();
    document.querySelectorAll('#chips .chip').forEach((chip, i) => {
      chip.classList.toggle('on', i === S.cur);
      if (i === S.cur && chip.scrollIntoView) chip.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });
    $('partPrev').disabled = S.cur <= 0;
    $('partNext').disabled = S.cur >= S.parts.length - 1;
    // the list
    const list = $('pieceList');
    list.innerHTML = '';
    $('pieces').hidden = !P;
    if (P) {
      $('piecesTitle').textContent = P.name;
      $('piecesPull').textContent = 'pull ' + dirText(P.pull);
      const row = (b) => {
        const li = document.createElement('li');
        li._body = b;
        if (b.kind === 'caught') li.className = 'caught';
        li.innerHTML = '<span class="sw"></span><span class="nm"></span><span class="dir"></span>' + (b.kind === 'piece' && b.moves.length ? arrowSVG : '<span></span>');
        li.querySelector('.sw').style.background = css(b.color);
        li.querySelector('.nm').textContent = b.name;
        li.querySelector('.dir').textContent = b.kind === 'caught' ? 'caught' : b.moves.map((m) => dirText(m.dir)).join(' › ') || 'fixed';
        li.title = describe(b);
        const arrow = li.querySelector('.arrow');
        if (arrow) arrow._dir = b.moves[b.moves.length - 1].dir;
        li.addEventListener('click', () => {
          S.selected = S.selected === b ? null : b;
          paintList(); invalidate();
          if (S.selected) say(describe(b), b.kind === 'caught');
        });
        li.addEventListener('pointerenter', () => { S.hover = b; paintList(); invalidate(); });
        li.addEventListener('pointerleave', () => { if (S.hover === b) { S.hover = null; paintList(); invalidate(); } });
        list.appendChild(li);
      };
      P.pieces.forEach(row);
      if (!P.pieces.length) { const li = document.createElement('li'); li.className = 'none'; li.textContent = 'No steel pieces.'; list.appendChild(li); }
      if (P.caught.length) { const rule = document.createElement('li'); rule.className = 'rule'; list.appendChild(rule); }
      P.caught.forEach(row);
    }
    // the timeline
    const cells = $('cells');
    cells.innerHTML = '';
    $('head').hidden = !(P && P.steps.length);
    if (P && !P.steps.length) cells.innerHTML = '<div class="empty">Nothing moves in this part.</div>';
    if (P) P.steps.forEach((step, i) => {
      const cell = document.createElement('div');
      cell.className = 'cell';
      cell.style.setProperty('--c', css(step.body.color));
      cell.innerHTML = '<span class="tile">' + ICON[step.body.role] + '</span><span class="rail"><i></i></span><button class="lab"><b></b><span></span></button>';
      cell.querySelector('.lab b').textContent = i + 1;
      cell.querySelector('.lab span').textContent = step.label;
      const lab = cell.querySelector('.lab');
      lab.title = step.label + ': ' + dirText(step.dir) + ', ' + round(step.mm, 1) + ' mm. Click to go to the end of this step.';
      lab.addEventListener('pointerdown', (e) => e.stopPropagation());
      lab.addEventListener('click', () => glide((i + 1) / P.steps.length, P));
      cells.appendChild(cell);
    });
    paintList(); paintTimeline(); paintMarksTool();
    if (P) paintFlags(P);
  }
  function paintList() {
    document.querySelectorAll('#pieceList li').forEach((li) => {
      if (!li._body) return;
      li.classList.toggle('on', li._body === S.selected);
      li.classList.toggle('hot', li._body === S.hover);
    });
  }
  function paintTimeline() {
    const P = part();
    if (!P) { $('readout').textContent = ''; return; }
    const n = P.steps.length, at = P.t * n;
    const cells = $('cells').children;
    for (let i = 0; i < n && i < cells.length; i++) {
      const k = clamp(at - i, 0, 1), cell = cells[i];
      cell.querySelector('.rail i').style.width = (k * 100).toFixed(2) + '%';
      cell.classList.toggle('done', k >= 1 - 1e-9);
      cell.classList.toggle('now', k > 1e-9 && k < 1 - 1e-9);
    }
    $('head').style.left = (P.t * 100).toFixed(3) + '%';
    if (!n) { $('readout').textContent = ''; return; }
    const s = stepAt(P);
    let text;
    if (P.t <= 1e-9) text = 'closed';
    else if (P.t >= 1 - 1e-9) text = 'open';
    else if (s.done >= 1 - 1e-9 || s.done <= 1e-9) text = 'after step ' + Math.round(at) + ' of ' + n;
    else text = 'step ' + (s.index + 1) + ' of ' + n + '  ·  ' + s.label + '  ·  ' + (P.steps[s.index].mm * s.done).toFixed(1) + ' of ' + P.steps[s.index].mm.toFixed(1) + ' mm';
    $('readout').textContent = text;
  }
  function paintPlay() {
    $('tPlay').innerHTML = S.playing ? ICON.pause : ICON.play;
    $('tPlay').title = (S.playing ? 'Pause' : 'Play') + '  (Space)';
  }
  function switchPart(index, quiet) {
    if (typeof index === 'string') { const found = S.parts.findIndex((Q) => Q.name === index); if (found < 0) return false; index = found; }
    index = Math.round(+index);
    if (!(index >= 0 && index < S.parts.length)) return false;
    if (index === S.cur) return true;
    stopPlay(); timeFly = null;
    const old = part();
    S.cur = index;
    S.selected = S.hover = null; S.hoverFace = -1;
    if (old) paintFlags(old);
    const P = part();
    buildPart();
    updateSection();
    flyTo(fit(P, S.cam.az, S.cam.el), 620);            // the view moves over; its direction stays as it was
    if (!quiet) say('Part ' + (index + 1) + ' of ' + S.parts.length + '. ' + partLine(P), P.caught.length > 0);
    remember();
    emit('part', { part: P.name, partIndex: P.index });
    return true;
  }
  function drawThumbs() {
    if (!S.parts.length) return;
    const W = canvas.clientWidth, H = canvas.clientHeight, side = Math.min(W, H);
    if (side < 40) return;
    R.resize();
    document.querySelectorAll('#chips .chip canvas').forEach((target, i) => {
      const P = S.parts[i];
      if (!P || !P.partBody) return;
      const b = basis(HOME.az, HOME.el), c = boxCentre(P.partBody.mesh.box);
      let reach = 1e-3;
      boxCorners(P.partBody.mesh.box).forEach((p) => { const q = sub(p, c); reach = Math.max(reach, Math.abs(dot(q, b.r)), Math.abs(dot(q, b.u))); });
      const v = viewOf({ target: c, az: HOME.az, el: HOME.el, wpp: 2 * reach * 1.12 / side }, W, H, 0, 0);
      R.draw(buildFrame(v, P));
      const g = target.getContext('2d'), k = canvas.width / W;
      g.clearRect(0, 0, 72, 72);
      g.drawImage(canvas, (W - side) / 2 * k, (H - side) / 2 * k, side * k, side * k, 0, 0, 72, 72);
    });
    dirty = false; tick();
  }

  // ------------------------------------------------------------------ remembering across a page reload
  let memoTimer = 0;
  function remember() {
    if (!S.url) return;
    clearTimeout(memoTimer);
    memoTimer = setTimeout(() => {
      try {
        sessionStorage.setItem('prometheus-eng-f:' + S.url, JSON.stringify({
          cur: S.cur, names: S.parts.map((P) => P.name), t: S.parts.map((P) => P.t), steel: S.steel,
          cam: camFly ? camFly.goal : S.cam,
        }));
      } catch (error) { /* storage is optional */ }
    }, 200);
  }
  function recall(url) {
    try { return JSON.parse(sessionStorage.getItem('prometheus-eng-f:' + url) || 'null'); } catch (error) { return null; }
  }

  // ------------------------------------------------------------------ pointer on the model
  const touches = new Map();
  let drag = null, hoverXY = null, hoverQueued = false;
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  canvas.addEventListener('pointerdown', (e) => {
    canvas.focus({ preventScroll: true });
    canvas.setPointerCapture(e.pointerId);
    touches.set(e.pointerId, [e.clientX, e.clientY]);
    const pan = e.button === 1 || e.button === 2 || e.shiftKey;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, pan, moved: false, button: e.button, two: null };
    if (touches.size === 2) { const p = Array.from(touches.values()); drag.two = { gap: Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), mx: (p[0][0] + p[1][0]) / 2, my: (p[0][1] + p[1][1]) / 2 }; drag.moved = true; }
    e.preventDefault();
  });
  canvas.addEventListener('pointermove', (e) => {
    if (touches.has(e.pointerId)) touches.set(e.pointerId, [e.clientX, e.clientY]);
    if (!drag) {
      hoverXY = [e.clientX, e.clientY];
      if (!hoverQueued) { hoverQueued = true; requestAnimationFrame(() => { hoverQueued = false; if (hoverXY && !drag) hoverAt(hoverXY[0], hoverXY[1]); }); }
      return;
    }
    if (drag.two && touches.size === 2) {
      const p = Array.from(touches.values());
      const gap = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), mx = (p[0][0] + p[1][0]) / 2, my = (p[0][1] + p[1][1]) / 2;
      camFly = null;
      panBy(mx - drag.two.mx, my - drag.two.my);
      zoomAt(mx, my, drag.two.gap / Math.max(1, gap));
      drag.two = { gap, mx, my };
      return;
    }
    if (e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 4) return;
    if (!drag.moved) { drag.moved = true; canvas.classList.add('turn'); canvas.classList.remove('point'); }
    drag.x = e.clientX; drag.y = e.clientY;
    camFly = null;
    if (drag.pan) panBy(dx, dy);
    else {
      S.cam.az -= dx * 0.0075;
      S.cam.el = clamp(S.cam.el + dy * 0.0075, -Math.PI / 2, Math.PI / 2);
      invalidate();
    }
  });
  const release = (e) => {
    touches.delete(e.pointerId);
    if (!drag) return;
    if (e.pointerId === drag.id || touches.size === 0) {
      const wasClick = !drag.moved && drag.button === 0 && e.type === 'pointerup';
      const x = drag.x0, y = drag.y0;
      drag = null;
      canvas.classList.remove('turn');
      if (wasClick) click(x, y); else remember();
    } else if (drag.two) { drag.two = null; const p = Array.from(touches.values())[0]; drag.x = p[0]; drag.y = p[1]; drag.id = Array.from(touches.keys())[0]; }
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('pointerleave', () => { hoverXY = null; if (!drag) hoverAt(null); });
  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    camFly = null;
    const step = e.deltaMode === 1 ? e.deltaY * 32 : e.deltaY;
    zoomAt(e.clientX, e.clientY, Math.exp(clamp(step, -400, 400) * 0.0016));
    remember();
  }, { passive: false });
  function panBy(dx, dy) {
    const b = basis(S.cam.az, S.cam.el);
    S.cam.target = add(S.cam.target, add(mul(b.r, -dx * S.cam.wpp), mul(b.u, dy * S.cam.wpp)));
    invalidate();
  }
  function zoomAt(x, y, factor) {
    const v = liveView();
    const reach = Math.max(S.scene.radius, 1);
    const next = clamp(S.cam.wpp * factor, reach / 2e5, reach / 20);
    const px = x - v.W / 2 - v.cx, py = v.H / 2 - y - v.cy, k = S.cam.wpp - next;
    S.cam.target = add(S.cam.target, add(mul(v.b.r, px * k), mul(v.b.u, py * k)));
    S.cam.wpp = next;
    invalidate();
  }

  // ------------------------------------------------------------------ the timeline under the hand
  const track = $('track');
  let scrub = null;
  const scrubTo = (e) => {
    const P = part();
    if (!P || !P.steps.length) return;
    const box = $('cells').getBoundingClientRect(), n = P.steps.length;
    let t = clamp((e.clientX - box.left) / Math.max(1, box.width), 0, 1);
    const nearest = Math.round(t * n) / n;
    if (Math.abs(nearest - t) * box.width < 5 && !e.altKey) t = nearest;      // a light catch at every step mark
    setOpening(t, P, 'timeline');
  };
  track.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    stopPlay(); timeFly = null;
    scrub = e.pointerId; track.setPointerCapture(e.pointerId); track.classList.add('drag');
    scrubTo(e); e.preventDefault();
  });
  track.addEventListener('pointermove', (e) => { if (scrub === e.pointerId) scrubTo(e); });
  const scrubEnd = (e) => { if (scrub === e.pointerId) { scrub = null; track.classList.remove('drag'); } };
  track.addEventListener('pointerup', scrubEnd);
  track.addEventListener('pointercancel', scrubEnd);

  const stepBy = (direction) => { const P = part(); if (P) glide(boundary(P, direction), P); };
  const togglePlay = () => { if (S.playing) stopPlay(); else play(); };
  $('tStart').innerHTML = ICON.start; $('tEnd').innerHTML = ICON.end; $('tPrev').innerHTML = ICON.prev; $('tNext').innerHTML = ICON.next;
  $('tStart').addEventListener('click', () => glide(0));
  $('tEnd').addEventListener('click', () => glide(1));
  $('tPrev').addEventListener('click', () => stepBy(-1));
  $('tNext').addEventListener('click', () => stepBy(1));
  $('tPlay').addEventListener('click', togglePlay);
  paintPlay();

  // ------------------------------------------------------------------ the few buttons
  $('partPrev').innerHTML = ICON.left; $('partNext').innerHTML = ICON.right;
  $('partPrev').addEventListener('click', () => switchPart(S.cur - 1));
  $('partNext').addEventListener('click', () => switchPart(S.cur + 1));
  $('home').innerHTML = ICON.home;
  $('home').addEventListener('click', goHome);
  $('toolSection').innerHTML = ICON.section;
  $('toolSection').addEventListener('click', () => setSection(S.section.on ? false : true));
  $('sectionFlip').innerHTML = ICON.flip;
  $('sectionFlip').addEventListener('click', () => setSection({ flip: true }, true));
  $('sectionDepth').addEventListener('input', (e) => { S.section.depth = clamp(e.target.value / 1000, -1, 1); updateSection(); });
  document.querySelectorAll('#sectionAxis button').forEach((b) => b.addEventListener('click', () => setSection({ axis: b.dataset.axis })));
  $('toolSteel').addEventListener('click', () => setSteel({ auto: 'solid', solid: 'glass', glass: 'auto' }[S.steel]));
  $('toolMarks').innerHTML = ICON.unmark;
  $('toolMarks').addEventListener('click', () => api.clearMarks());
  setSteel('auto', true);

  $('axes').addEventListener('click', (e) => {
    const box = e.target.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    const b = basis(S.cam.az, S.cam.el);
    let best = null;
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((a) => {
      const px = 52 + dot(a, b.r) * 41, py = 54 - dot(a, b.u) * 41, d = Math.hypot(px - x, py - y);
      if (d < 13 && (!best || d < best.d)) best = { d, a };
    });
    if (best) setView(mul(best.a, dot(best.a, b.d) > 0.999 ? 1 : -1));      // a second click looks from the other side
  });

  window.addEventListener('keydown', (e) => {
    const tag = e.target && e.target.tagName;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (tag === 'INPUT' && !['[', ']', ' '].includes(e.key)) return;
    const key = e.key;
    let used = true;
    if (key === 'ArrowRight') stepBy(1);
    else if (key === 'ArrowLeft') stepBy(-1);
    else if (key === ' ') { if (tag === 'BUTTON') return; togglePlay(); }
    else if (key === 'Home') glide(0);
    else if (key === 'End') glide(1);
    else if (key === ']' || key === 'PageDown') switchPart(S.cur + 1);
    else if (key === '[' || key === 'PageUp') switchPart(S.cur - 1);
    else if (key >= '1' && key <= '9' && S.parts.length > 1) switchPart(+key - 1);
    else if (key === 's' || key === 'S') setSection(S.section.on ? false : true);
    else if (key === 'd' || key === 'D') setSteel({ auto: 'solid', solid: 'glass', glass: 'auto' }[S.steel]);
    else if (key === 'h' || key === 'H') goHome();
    else if (key === 'Escape') { S.selected = null; paintList(); invalidate(); }
    else used = false;
    if (used) e.preventDefault();
  });
  new ResizeObserver(() => invalidate()).observe(canvas);
  window.addEventListener('resize', invalidate);

  // ------------------------------------------------------------------ the outside door
  const api = {
    /* load(folder) -> Promise(state). Reloading the folder that is already shown keeps the opening and the view. */
    load: (url, options) => load(url, options),
    /* part() -> index now. part(1) or part('ring') switches. next() and previous() step through the parts. */
    part: (which) => { if (which !== undefined) switchPart(which); return S.cur; },
    next: () => switchPart(S.cur + 1),
    previous: () => switchPart(S.cur - 1),
    /* opening() -> 0..1 for this part. opening(0.5) sets it. step(n) puts it just after step n (0 = closed). */
    opening: (t, which) => {
      const P = which === undefined ? part() : S.parts[typeof which === 'string' ? S.parts.findIndex((Q) => Q.name === which) : which];
      if (!P) return 0;
      if (t !== undefined && t !== null) { stopPlay(); timeFly = null; setOpening(t, P, 'api'); }
      return P.t;
    },
    step: (n) => { const P = part(); if (!P || !P.steps.length) return 0; stopPlay(); timeFly = null; return setOpening(clamp(Math.round(n), 0, P.steps.length) / P.steps.length, P, 'api'); },
    play: () => play(),
    pause: () => { stopPlay(); timeFly = null; return true; },
    /* view([x, y, z]) looks along that direction. Also 'home', 'top', 'bottom', 'front', 'back', 'left', 'right', 'pull', 'side'. */
    view: (direction, up) => {
      if (direction !== undefined) setView(direction, up);
      const b = basis(S.cam.az, S.cam.el);
      return { direction: b.f.map((c) => round(c, 5)), up: b.u.map((c) => round(c, 5)), mmPerPixel: S.cam.wpp };
    },
    home: () => { goHome(); return true; },
    /* highlight('slider-1') points at a piece or a caught lump of this part. highlight(null) stops. */
    highlight: (name) => {
      const P = part();
      const b = P && name ? P.bodies.find((x) => x.name === name && x.kind !== 'part') || (name === 'part' ? P.partBody : null) : null;
      S.selected = b || null;
      paintList(); invalidate();
      return !!b;
    },
    /* section(true), section(false), section('x'|'y'|'z'|'pull'), or section({normal, offset mm from the part centre, point, depth -1..1, flip}). */
    section: (spec) => setSection(spec, false),
    /* steel('auto'|'solid'|'glass') */
    steel: (mode) => (mode === undefined ? S.steel : setSteel(mode)),
    /* lastClick() -> {part, partIndex, body, name, point, normal, face, marked, onSection, opening} or null.
       point and normal are in the STEP file's own coordinates, also when the clicked piece had moved. */
    lastClick: () => (S.lastClick ? JSON.parse(JSON.stringify(S.lastClick)) : null),
    marks: () => S.parts.map((P) => ({ part: P.name, partIndex: P.index, faces: Array.from(P.marks.values()).map((m) => Object.assign({}, m)) })).filter((x) => x.faces.length),
    clearMarks: () => { S.parts.forEach((P) => { P.marks.clear(); P.markSerial = 0; paintFlags(P); }); paintMarksTool(); invalidate(); say('Marks cleared.'); return true; },
    /* say('Pull set. Six lumps caught.') writes the one line of text. */
    say: (text, bad) => { say(String(text), bad); return true; },
    state: () => ({
      result: S.url, part: S.cur, playing: S.playing, steel: S.steel,
      section: { on: S.section.on, axis: S.section.axis, normal: S.section.n.slice(), depth: S.section.depth },
      view: (() => { const b = basis(S.cam.az, S.cam.el); return { direction: b.f, up: b.u, mmPerPixel: S.cam.wpp }; })(),
      parts: S.parts.map((P) => ({
        name: P.name, pull: P.pull, opening: P.t, steps: P.steps.map((s) => s.label),
        pieces: P.pieces.map((b) => ({ name: b.name, role: b.role, moves: b.moves, offset: b.off })),
        caught: P.caught.map((b) => ({ name: b.name, note: b.note, mm3: round(b.mesh.volume, 1) })),
        caughtMm3: round(P.caughtVolume, 1),
      })),
      lastClick: S.lastClick,
    }),
    /* on('click'|'opening'|'part'|'play'|'load', fn). The same events are sent to the window as 'prometheus:click' and so on. */
    on: (name, fn) => { (listeners[name] = listeners[name] || []).push(fn); return () => { listeners[name] = (listeners[name] || []).filter((f) => f !== fn); }; },
  };
  window.prometheus = api;
  // A frame around this page can call the same functions: postMessage({prometheus: 'opening', args: [0.5], id: 7}).
  window.addEventListener('message', (e) => {
    const m = e.data;
    if (!m || typeof m.prometheus !== 'string' || !Array.isArray(m.args) || typeof api[m.prometheus] !== 'function' || m.prometheus === 'on') return;
    Promise.resolve().then(() => api[m.prometheus].apply(null, m.args)).then(
      (result) => { try { e.source.postMessage({ prometheusReply: m.id, result }, '*'); } catch (error) { /* gone */ } },
      (error) => { try { e.source.postMessage({ prometheusReply: m.id, error: String(error) }, '*'); } catch (err) { /* gone */ } });
  });

  // ------------------------------------------------------------------ start
  const asked = new URLSearchParams(location.search).get('result');
  if (asked) load(asked).catch((error) => console.error(error));
  else {
    load('demo', { quiet: true })
      .then(() => say('Showing the built-in demo. Put ?result=<folder> in the address to show a result. ' + partLine(part())))
      .catch(() => load('../../samples/pair', { quiet: true })
        .then(() => say('Showing the sample "pair". Put ?result=<folder> in the address to show another result.'))
        .catch(() => say('Nothing to show yet. Put ?result=<folder> in the address, or call prometheus.load(folder).')));
  }
  tick();
})();
