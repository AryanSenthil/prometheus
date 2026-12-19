"""Shows Prometheus.exe hand-made caught steel and checks what the caught module draws (round 4, tester `caught`).

    python -B prometheus/native/tests/caught_window.py --port 8827 [--out FOLDER] [--only none,one,...] [--list]

In the pattern of draft_window.py: each case writes a session folder by hand (a box part 80 x 60 x 30 mm, its STEP
written here with OpenCASCADE, its triangles a 1 mm grid so the held-face search has faces to find; caught lumps are
cubes lying against its walls; pieces are plain boxes), serves it with a stand-in for the tool server, and runs
build\\Prometheus.exe --port N --home <out> --shot --report --quit --timeout headless, then checks the report (and,
for the colour rule, the picture's pixels). A case may serve two results one after the other (the result changing
underneath the window) and hand the window bridge jobs (view calls). Facts are counts, names, numbers and boxes, never
times. Exits 0 only when every fact of every case run holds. Nothing here touches any other port or the decision log.

Cases (one window run each, except `edges`, which runs one window per hovered lump):
    none       an exact build with pieces and no caught steel: nothing caught drawn, no red pixel anywhere
    one        one lump with a way: pin 1, its stripes, list row 1, its card
    kinds      a lump with a way and one with none: both pinned and striped, the card of the second says no way out
    sixty      60 lumps, pieces, Ways on: pins 1..60 once each, every lump striped, rows as pins, tags clear of each
               other, the pins and the panels
    sixty-off  the same with Ways off: no card or tag names an axis or a way out
    issues-off the same with Issues off: no pin, no stripe shown, no red pixel anywhere
    many       200 lumps and --spin 120: the tags stay clear of each other and the panels in every frame
    trouble    lumps with no mesh, a missing mesh file, an empty mesh, a degenerate mesh, a NaN in a mesh, a mesh far
               from the part, beside good ones: the window lives, the good lumps keep exactly their stripes, the
               troubled ones claim no face of the part
    hostile    a lump whose point holds a null, ways that are not objects or have no numbers: the window lives
    draft      a quick draft of 12 lumps, some with no mesh, an empty one, one far away: drawn, numbered as the
               draft's n, no stripes on the part
    together   an exact build and a draft whose status is still "draft": only the exact steel is drawn
    stale      result A (5 lumps, issue 5 picked, issue 2 playing its way 2, held) then result B (3 lumps, issue 2 has
               one way): the window lives, nothing stale is played or picked, the pins and rows are B's
    section    lumps and a section cut through them (a view call): the window lives and answers "Section on."
    edges      a small window (760 x 480): the card of a lump at each edge of the view (exact, no way out, draft,
               picked) stays inside the window and off the issue list
    remember   a run with --test caught.issues=0 (and labels, ways): the settings file beside the exe is not changed
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
REPO = NATIVE.parent.parent
EXE = NATIVE / 'build' / 'Prometheus.exe'
sys.path.insert(0, str(HERE))
import draft_window as dw          # noqa: E402  stl(), cube(), port_taken()

PART = 'box'
LO, HI = (-40.0, -30.0, 0.0), (40.0, 30.0, 30.0)


# ------------------------------------------------------------------------------------------------ geometry
def box(lo, hi, step=None):
    """A closed box, outward triangles; with step, each face a grid of cells about step mm."""
    out = []
    for axis, (u, v) in enumerate(((1, 2), (2, 0), (0, 1))):     # u x v points along +axis
        nu = max(1, round((hi[u] - lo[u]) / step)) if step else 1
        nv = max(1, round((hi[v] - lo[v]) / step)) if step else 1
        for side in (0, 1):
            w = hi[axis] if side else lo[axis]
            def p(a, b):
                q = [0.0, 0.0, 0.0]
                q[axis] = w
                q[u] = lo[u] + (hi[u] - lo[u]) * a / nu
                q[v] = lo[v] + (hi[v] - lo[v]) * b / nv
                return q
            for i in range(nu):
                for j in range(nv):
                    a, b, c, d = p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)
                    out += [[a, b, c], [a, c, d]] if side else [[a, c, b], [a, d, c]]
    return out


def wall_spots(n, s, pitch, rows):
    """n places for an s-mm cube lying against the part's four side walls: (lo corner, outward wall normal)."""
    spots = []
    for z0 in rows:
        for wall in ('+X', '+Y', '-X', '-Y'):
            axis = 0 if wall[1] == 'X' else 1
            other = 1 - axis
            a = LO[other] + 2
            while a + s <= HI[other] - 2 and len(spots) < n:
                lo = [0.0, 0.0, float(z0)]
                lo[other] = float(a)
                lo[axis] = HI[axis] if wall[0] == '+' else LO[axis] - s
                d = [0, 0, 0]
                d[axis] = 1 if wall[0] == '+' else -1
                spots.append((lo, d, wall))
                a += pitch
    if len(spots) < n:
        raise SystemExit(f'only {len(spots)} places for {n} lumps')
    return spots[:n]


def write_step(path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    import io
    import contextlib
    shape = BRepPrimAPI_MakeBox(gp_Pnt(*LO), gp_Pnt(*HI)).Shape()
    w = STEPControl_Writer()
    with contextlib.redirect_stdout(io.StringIO()):
        w.Transfer(shape, STEPControl_AsIs)
        ok = w.Write(str(path)) == IFSelect_RetDone
    if not ok:
        raise SystemExit(f'could not write {path}')


PIECES = [  # name, role, lo, hi, moves
    ('cavity', 'cavity', (-60, -50, 15), (60, 50, 45), [([0, 0, 1], 60)]),
    ('core', 'core', (-60, -50, -15), (60, 50, 15), []),
    ('slider-1', 'slider', (62, -40, 0), (74, -22, 30), [([1, 0, 0], 20)]),
    ('slider-2', 'slider', (62, -20, 0), (74, -2, 30), [([1, 0, 0], 20)]),
    ('slider-3', 'slider', (62, 0, 0), (74, 18, 30), [([1, 0, 0], 20)]),
    ('slider-4', 'slider', (-74, -20, 0), (-62, -2, 30), [([-1, 0, 0], 20)]),
    ('slider-5', 'slider', (-74, 0, 0), (-62, 18, 30), [([-1, 0, 0], 20)]),
    ('lifter-1', 'lifter', (-20, 52, 0), (-5, 64, 30), [([0, 1, 0.3], 10), ([0, 0, 1], 40)]),
    ('lifter-2', 'lifter', (5, 52, 0), (20, 64, 30), [([0, 1, 0.3], 10), ([0, 0, 1], 40)]),
    ('ejector-1', 'ejector', (-5, -64, 0), (5, -52, 30), [([0, 0, 1], 15)]),
]


class Case:
    """One hand-made session: what the stand-in serves (one or more results) and how the window is run."""
    def __init__(self, name, out):
        self.name, self.out = name, out
        self.session = f'caught-window-{name}'
        self.folder = out / self.session
        self.folder.mkdir(parents=True, exist_ok=True)
        self.stages = []          # mold.json documents, served one after the other
        self.jobs = []            # bridge jobs handed to the window once it has the last result
        self.tests = []           # --test KEY=VALUE
        self.args = []
        self.size = '1280x800'
        self.settle = 2

    def write_session(self, step, body_rel, body_tri):
        (self.folder / 'session.json').write_text(json.dumps(dict(format='prometheus-session-2', file=str(step),
                                                                  parts=[dict(name=PART, solid=0)], current=PART, decisions=[])))
        dw.stl(self.folder / body_rel, body_tri)

    def mesh(self, rel, tri):
        dw.stl(self.folder / rel, tri)
        return rel


def exact_lump(case, k, lo, s, d, wall, stage='a', ways='one', note=None, score=None):
    """caught-k: an s-mm cube at lo against a wall, with ways 'one', 'two' or 'none'."""
    centre = [lo[0] + s / 2, lo[1] + s / 2, lo[2] + s / 2]
    rel = case.mesh(f'{stage}/caught-{k}.stl', dw.cube(centre, s ** 3))
    w = []
    if ways in ('one', 'two'):
        w.append(dict(kind='slider', dir=d, goes=wall, whole=True))
    if ways == 'two':
        w.append(dict(kind='lifter', dir=[d[0] * 0.5, d[1] * 0.5, 0.866], leaves_with='core', whole=False))
    lump = dict(name=f'caught-{k}', note=note or f'held in the {wall} wall along the pull', at=centre, mm3=round(s ** 3, 1),
                mesh=rel, ways=w)
    if score is not None:
        lump['score'] = score
    return lump


def lump_at(case, k, spot, **kw):
    lo, d, wall = spot
    return exact_lump(case, k, lo, 5, d, wall, **kw)


def pieces(case, stage='a'):
    out = []
    for name, role, lo, hi, moves in PIECES:
        rel = case.mesh(f'{stage}/{name}.stl', box(lo, hi))
        out.append(dict(name=name, role=role, by='pull' if role in ('cavity', 'core') else 'guess', mesh=rel,
                        moves=[dict(dir=d, mm=mm) for d, mm in moves]))
    return out


def mold(case, version_said, caught=None, with_pieces=True, draft=None, built=True, stage='a'):
    fp = dict(name=PART, mesh='bodies/box-0.stl', built=built, pull=[0, 0, 1] if built else None, faces=[[k, 2] for k in range(0)])
    if draft is not None:
        fp['draft'] = draft
    parts = []
    if built:
        parts.append(dict(name=PART, pull=[0, 0, 1], pieces=pieces(case, stage) if with_pieces else [], caught=caught or []))
    return dict(format='prometheus-mold-3', engine='prometheus', session=case.session, file='box.step', current=PART,
                said=version_said, parts=parts, file_parts=[fp])


# ------------------------------------------------------------------------------------------------ the stand-in
def serve(port, case, posts, switch_after=1.5):
    """Serves case.stages[0], then each next one `switch_after` s after the window said it has the one before;
    hands case.jobs once the window has the last."""
    st = dict(k=0, since=None)
    stamp = int(time.time())
    versions = [f'{case.name}-{k}-{stamp}' for k in range(len(case.stages))]
    jobs = [dict(job, n=k) for k, job in enumerate(case.jobs, 1)]
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/tools':
                return self.send(200, json.dumps(dict(tools=[])).encode())
            if u.path == '/bridge/next':
                have = parse_qs(u.query).get('have', [''])[0]
                with lock:
                    k = st['k']
                    if have == versions[k]:
                        if st['since'] is None:
                            st['since'] = time.time()
                        if k + 1 < len(versions) and time.time() - st['since'] >= switch_after:
                            st['k'], st['since'] = k + 1, None
                            return self.send(200, json.dumps(dict(version=versions[k + 1])).encode())
                        if k + 1 == len(versions) and jobs:
                            return self.send(200, json.dumps(dict(version=versions[k], job=jobs.pop(0))).encode())
                    else:
                        return self.send(200, json.dumps(dict(version=versions[k])).encode())
                time.sleep(0.5)
                return self.send(200, json.dumps(dict(version=versions[st['k']])).encode())
            if u.path == '/result/mold.json':
                return self.send(200, json.dumps(case.stages[st['k']]).encode())
            if u.path.startswith('/result/'):
                rel = unquote(u.path[len('/result/'):])
                target = (case.folder / rel).resolve()
                if case.folder.resolve() in target.parents and target.is_file():
                    return self.send(200, target.read_bytes(), 'application/octet-stream')
            return self.send(404, b'{}')

        def do_POST(self):
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n)
            try:
                posts.append(dict(path=urlparse(self.path).path, body=json.loads(body or b'null')))
            except ValueError:
                posts.append(dict(path=urlparse(self.path).path, body=None))
            self.send(200, b'{}')

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False
        daemon_threads = True

        def handle_error(self, request, client_address):
            pass

    server = Server(('127.0.0.1', port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, st


def run_window(case, port, tag=None, extra_tests=()):
    """Runs the window once on the case; returns (exit code, report, picture path, posts, seconds)."""
    tag = tag or case.name
    posts = []
    server, st = serve(port, case, posts)
    shot, report = case.out / f'{tag}.png', case.out / f'{tag}.json'
    for f in (shot, report):
        f.unlink(missing_ok=True)
    t0 = time.time()
    proc = None
    try:
        cmd = [str(EXE), '--port', str(port), '--home', str(case.out), '--shot', str(shot), '--report', str(report),
               '--size', case.size, '--settle', str(case.settle), '--quit', '--timeout', '120']
        keys = {'caught.issues': '1', 'caught.labels': '1', 'caught.ways': '1'}     # the window remembers switches
        for t in list(case.tests) + list(extra_tests):
            k, _, v = t.partition('=')
            keys[k] = v
        for k, v in keys.items():
            cmd += ['--test', f'{k}={v}']
        cmd += case.args
        env = dict(os.environ)
        if getattr(case, 'ui_scale', None):      # a fixed screen scale, so the layout is the same on any screen
            env['PROMETHEUS_UI_SCALE'] = case.ui_scale
        proc = subprocess.Popen(cmd, env=env)
        try:
            code = proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            code = 'hung'
    finally:
        if proc and proc.poll() is None:      # never leave a window behind: stopped by its own process id
            proc.kill()
            proc.wait(timeout=30)
        server.shutdown()
        server.server_close()
    (case.out / f'{tag}-posts.json').write_text(json.dumps(posts, indent=1), encoding='utf-8')
    rep = json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {}
    rep['_stage_served'] = st['k']
    return code, rep, shot, posts, time.time() - t0


# ------------------------------------------------------------------------------------------------ pixels
def read_png(path):
    """(w, h, rows of bytes RGB) from an 8-bit RGB or RGBA PNG, not interlaced (what stb writes)."""
    b = Path(path).read_bytes()
    pos, idat, w = 8, b'', 0
    while pos < len(b):
        n, kind = struct.unpack('>I4s', b[pos:pos + 8])
        data = b[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, ctype = struct.unpack('>IIBB', data[:10])
            ch = {2: 3, 6: 4}[ctype]
        elif kind == b'IDAT':
            idat += data
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = w * ch
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - ch] if x >= ch else 0
            up = prev[x]
            c = prev[x - ch] if x >= ch else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + up) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + up) >> 1)) & 255
            elif f == 4:
                p = a + up - c
                pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    return w, h, ch, rows


def red_pixels(path, rep, box=None):
    """Pixels of the caught reds' hue (within 14 degrees of #e5483f and #7c1d18), saturated and not dark: the colour
    rule says only caught steel may have it. The corner axes are left out: their X is #e5534b, the browser's own
    axes (panels.cpp drawCorner, job globe's file), written in the report for the owner. Returns (count, places)."""
    w, h, ch, rows = read_png(path)
    s = (rep.get('window') or {}).get('dpi_scale', 1)
    n, where = 0, []
    for y, row in enumerate(rows):
        for x in range(0, w * ch, ch):
            if x // ch >= w - 100 * s and y <= 100 * s:
                continue
            if box and not (box[0] <= x // ch < box[0] + box[2] and box[1] <= y < box[1] + box[3]):
                continue
            r, g, b = row[x], row[x + 1], row[x + 2]
            mx, mn = max(r, g, b), min(r, g, b)
            if mx != r or mx < 70 or mx - mn < 0.45 * mx:
                continue
            hue = 60 * ((g - b) / (mx - mn)) % 360
            if hue <= 17 or hue >= 349:
                n += 1
                if len(where) < 5:
                    where.append((x // ch, y))
    return n, where


# ------------------------------------------------------------------------------------------------ facts
def overlaps(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def base_facts(code, rep, shot, seconds, allow_problems=()):
    facts = [(f'the window ran and quit (exit {code}, {seconds:.1f} s)', code == 0 and shot.is_file() and bool(rep.get('caught')))]
    probs = [p for p in rep.get('problems') or [] if not any(a in p for a in allow_problems)]
    facts.append((f'no problems in the report {probs[:3]}', not probs))
    return facts


def tag_facts(rep):
    """The tags drawn: none on another, none on a pin, none outside the free space."""
    c = rep.get('caught', {})
    tags = [t for t in c.get('tags') or [] if 'box' in t]
    pins = c.get('pins') or []
    cov = (c.get('tags_spin') or {}).get('covered')
    bad_pairs = [(a['tag'], b['tag']) for i, a in enumerate(tags) for b in tags[i + 1:] if overlaps(a['box'], b['box'])]
    on_pin = [(t['tag'], p['no']) for t in tags for p in pins
              if overlaps(t['box'], [p['at'][0] - p['r'], p['at'][1] - p['r'], 2 * p['r'], 2 * p['r']])]
    facts = [(f'{len(tags)} tags drawn, no two on each other {bad_pairs[:2]}', not bad_pairs),
             (f'no tag on a pin {on_pin[:3]}', not on_pin)]
    return facts


def card_facts(rep, who):
    cb = rep.get('caught', {}).get('card_box')
    if not cb:
        return [(f'a card is drawn for {who}', False)]
    x, y, w, h = cb['box']
    W, H = cb['window']
    lx0, ly0, lx1, ly1 = cb['list']
    inside = x >= 0 and y >= 0 and x + w <= W and y + h <= H
    on_list = lx1 > lx0 and overlaps([x, y, w, h], [lx0, ly0, lx1 - lx0, ly1 - ly0])
    fx, fy, fw, fh = cb['free']
    in_free = x >= fx and y >= fy and x + w <= fx + fw and y + h <= fy + fh
    return [(f"{who}: the card {cb['box']} is inside the window {cb['window']}", inside),
            (f"{who}: the card is off the issue list {cb['list']}", not on_list),
            (f"{who}: the card is inside the space the panels leave free {cb['free']}", in_free)]


def pins_of(rep):
    return sorted(p['no'] for p in rep.get('caught', {}).get('pins') or [])


def rows_of(rep):
    return [r['n'] for r in ((rep.get('panels') or {}).get('issues') or {}).get('rows') or []]


def stripes_of(rep):
    return {s['lump']: s for s in rep.get('caught', {}).get('stripes') or []}


# ------------------------------------------------------------------------------------------------ the cases
def make_exact(name, out, step, body, n, s=5, pitch=8, rows=(3, 12, 21), ways_of=None, size=None):
    c = Case(name, out)
    c.write_session(step, 'bodies/box-0.stl', body)
    lumps = []
    for k, (lo, d, wall) in enumerate(wall_spots(n, s, pitch, rows), 1):
        ways = ways_of(k) if ways_of else ('none' if k % 7 == 0 else 'two' if k % 5 == 0 else 'one')
        lumps.append(exact_lump(c, k, lo, s, d, wall, ways=ways, score=dict(value=82, band='plain') if k % 3 == 0 else None))
    c.stages.append(mold(c, f'{n} caught, by hand', lumps))
    if size:
        c.size = size
    return c, lumps


def expected_held(s):
    """Triangles of the 1 mm grid whose middles lie on an s-mm lump's face: two per cell."""
    return 2 * s * s


def case_none(out, step, body, port):
    c, _ = make_exact('none', out, step, body, 0)
    c.tests = ['caught.ways=1', 'caught.labels=1']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    f.append((f'no pin {pins_of(rep)}', not pins_of(rep)))
    f.append(('no issue list', not (rep.get('panels') or {}).get('issues')))
    f.append((f'no stripe object {list(stripes_of(rep))}', not stripes_of(rep)))
    if shot.is_file():
        n, where = red_pixels(shot, rep)
        f.append((f'no pixel of the caught red anywhere ({n}, at {where})', n == 0))
    f += tag_facts(rep)
    return f


def case_one(out, step, body, port):
    c, lumps = make_exact('one', out, step, body, 1, ways_of=lambda k: 'one')
    c.tests = ['caught.ways=1', 'caught.hover=caught-1']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    st = stripes_of(rep).get('caught-1') or {}
    f.append((f'pins {pins_of(rep)} == [1]', pins_of(rep) == [1]))
    f.append((f"caught-1 striped on {st.get('triangles')} part triangles (expected {expected_held(5)}), shown", st.get('triangles') == expected_held(5) and st.get('shown')))
    f.append((f'rows {rows_of(rep)} == [1]', rows_of(rep) == [1]))
    card = rep.get('caught', {}).get('card') or ''
    f.append((f'the card says Issue 1 and its way ({card.splitlines()[:1]})', card.startswith('Issue 1') and 'way out: slider +X' in card))
    f += card_facts(rep, 'caught-1')
    return f


def case_kinds(out, step, body, port):
    c, lumps = make_exact('kinds', out, step, body, 2, ways_of=lambda k: 'one' if k == 1 else 'none')
    c.tests = ['caught.ways=1', 'caught.hover=issue 2']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    st = stripes_of(rep)
    f.append((f'pins {pins_of(rep)} == [1, 2]', pins_of(rep) == [1, 2]))
    f.append((f"both striped ({[(k, v['triangles']) for k, v in st.items()]})", all(st.get(f'caught-{k}', {}).get('triangles') == expected_held(5) for k in (1, 2))))
    card = rep.get('caught', {}).get('card') or ''
    f.append((f'the card of issue 2 says no way out ({card.splitlines()[:1]})', card.startswith('Issue 2') and 'no way out' in card))
    says = ((rep.get('panels') or {}).get('issues') or {}).get('says')
    f.append((f'the list says {says!r}', says == '1 with a way out, 1 without'))
    return f


def case_sixty(out, step, body, port, ways=True, issues=True, name='sixty'):
    c, lumps = make_exact(name, out, step, body, 60)
    c.tests = [f'caught.ways={int(ways)}', f'caught.issues={int(issues)}', 'caught.labels=1'] + (['caught.hover=caught-37'] if issues else [])
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    st = stripes_of(rep)
    if issues:
        f.append((f'60 pins numbered 1..60 once each ({len(pins_of(rep))})', pins_of(rep) == list(range(1, 61))))
        f.append((f'rows numbered as the pins ({len(rows_of(rep))})', sorted(rows_of(rep)) == list(range(1, 61))))
        good = [k for k in range(1, 61) if st.get(f'caught-{k}', {}).get('triangles') == expected_held(5) and st[f'caught-{k}']['shown']]
        f.append((f'{len(good)} of 60 lumps striped on exactly their {expected_held(5)} part triangles, shown', len(good) == 60))
        f += card_facts(rep, 'caught-37')
    else:
        f.append((f'no pin with Issues off ({len(pins_of(rep))})', not pins_of(rep)))
        shown = [k for k, v in st.items() if v['shown']]
        f.append((f'no stripes shown with Issues off ({len(shown)})', not shown))
        if shot.is_file():
            free = rep.get('caught', {}).get('free')
            n, where = red_pixels(shot, rep, free)
            f.append((f'no pixel of the caught red in the view with Issues off ({n}, at {where}; free space {free}; the panels\' '
                      f'issue markers stay red, as caught)', free is not None and n == 0))
    wc = rep.get('caught', {}).get('words_check') or {}
    f.append((f"with Ways off no card or tag names an axis or a way out ({wc.get('cards_and_tags_read')} read, bad {wc.get('naming_an_axis_or_a_way', [])[:2]})",
              wc.get('cards_and_tags_read', 0) > 60 and not wc.get('naming_an_axis_or_a_way')))
    if not ways and issues:
        card = rep.get('caught', {}).get('card') or ''
        f.append((f'the card of caught-37 with Ways off names no axis and no way ({card!r})', card.startswith('Issue 37') and '+X' not in card and '-X' not in card
                  and '+Y' not in card and '-Y' not in card and 'way out' not in card))
    f += tag_facts(rep)
    return f


def case_many(out, step, body, port):
    c, lumps = make_exact('many', out, step, body, 200, s=3, pitch=5, rows=(2, 8, 14, 20, 26))
    c.tests = ['caught.ways=1', 'caught.labels=1']
    c.args = ['--spin', '120']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    st = stripes_of(rep)
    f.append((f'200 pins numbered 1..200 once each ({len(pins_of(rep))})', pins_of(rep) == list(range(1, 201))))
    good = [k for k in range(1, 201) if st.get(f'caught-{k}', {}).get('triangles') == expected_held(3)]
    f.append((f'{len(good)} of 200 lumps striped on exactly their {expected_held(3)} part triangles', len(good) == 200))
    ts = rep.get('caught', {}).get('tags_spin') or {}
    f.append((f"spin: {ts.get('frames')} frames, tags {ts.get('tags_min')}..{ts.get('tags_max')}, {ts.get('tag_overlaps')} overlaps, "
              f"{ts.get('tags_on_panels')} on the panels", ts.get('frames', 0) >= 100 and ts.get('tag_overlaps') == 0 and ts.get('tags_on_panels') == 0))
    f += tag_facts(rep)
    return f


def case_trouble(out, step, body, port):
    c = Case('trouble', out)
    c.write_session(step, 'bodies/box-0.stl', body)
    spots = wall_spots(12, 5, 8, (3, 12, 21))
    lumps = [lump_at(c, k, spots[k - 1], ways='one') for k in range(1, 4)]          # 1..3 good
    # 4: no mesh at all, a point; 5: a mesh named that is not there; 6: an empty STL; 7: every triangle of no area
    lumps.append(dict(name='caught-4', note='no mesh', at=[45, 0, 15], mm3=50, ways=[]))
    lumps.append(dict(name='caught-5', note='missing file', at=[45, 5, 15], mm3=50, mesh='a/missing.stl', ways=[]))
    (c.folder / 'a').mkdir(exist_ok=True)
    (c.folder / 'a/empty.stl').write_bytes(b'\0' * 80 + struct.pack('<I', 0))
    lumps.append(dict(name='caught-6', note='empty', at=[45, 10, 15], mm3=50, mesh='a/empty.stl', ways=[]))
    lo, d, wall = spots[6]
    flat = [[[lo[0], lo[1] + i, lo[2]], [lo[0], lo[1] + i, lo[2]], [lo[0], lo[1] + i + 1, lo[2]]] for i in range(5)]
    lumps.append(dict(name='caught-7', note='no area', at=lo, mm3=1, mesh=c.mesh('a/flat.stl', flat), ways=[]))
    # 8: a cube against a wall with one corner NaN; 9: a cube 1000 mm away; 10..12 good
    lo8, d8, wall8 = spots[7]
    cube8 = dw.cube([lo8[0] + 2.5, lo8[1] + 2.5, lo8[2] + 2.5], 125)
    cube8[0][0] = [float('nan')] * 3
    lumps.append(dict(name='caught-8', note='nan', at=[lo8[0] + 2.5, lo8[1] + 2.5, lo8[2] + 2.5], mm3=125, mesh=c.mesh('a/nan.stl', cube8), ways=[]))
    lumps.append(dict(name='caught-9', note='far', at=[1000, 1000, 1000], mm3=125, mesh=c.mesh('a/far.stl', dw.cube([1000, 1000, 1000], 125)), ways=[]))
    lumps += [lump_at(c, k, spots[k - 1], ways='one') for k in range(10, 13)]
    c.stages.append(mold(c, 'troubled lumps, by hand', lumps))
    c.tests = ['caught.ways=1', 'caught.hover=caught-4']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec, allow_problems=('could not fetch a/missing.stl',))
    st = stripes_of(rep)
    good = [k for k in (1, 2, 3, 10, 11, 12) if st.get(f'caught-{k}', {}).get('triangles') == expected_held(5)]
    f.append((f'the six good lumps keep exactly their {expected_held(5)} striped triangles ({good})', len(good) == 6))
    bad = {k: st.get(f'caught-{k}', {}).get('triangles') for k in (4, 5, 6, 7, 9)}
    f.append((f'the troubled lumps claim no face of the part ({bad})', all(v == 0 for v in bad.values())))
    # lump 8 is a cube against the wall with one NaN corner: its good triangles do hold it, so its stripes are right
    # (round 4's tester: the test's own error); the NaN triangle is skipped, nothing more is claimed
    n8 = st.get('caught-8', {}).get('triangles')
    f.append((f'the cube with a NaN corner claims exactly its wall ({n8} == {expected_held(5)})', n8 == expected_held(5)))
    f.append((f'pins {pins_of(rep)} == 1..12', pins_of(rep) == list(range(1, 13))))
    f.append(('the card of the meshless lump is drawn', bool((rep.get('caught', {}).get('card') or '').startswith('Issue 4'))))
    return f


def case_hostile(out, step, body, port):
    c = Case('hostile', out)
    c.write_session(step, 'bodies/box-0.stl', body)
    spots = wall_spots(4, 5, 8, (3, 12, 21))
    lumps = [lump_at(c, k, spots[k - 1], ways='one') for k in range(1, 5)]
    lumps[0]['at'] = [41, None, 15]                                     # a point with a hole in it
    lumps[1]['ways'] = ['slider +X']                                    # a way that is not an object
    lumps[2]['ways'] = [dict(kind='slider', dir=[None, 'x', 0])]        # a way whose direction is not numbers
    lumps[3]['score'] = 'high'                                          # a score that is not a number or object
    # round 5: two lumps that cannot be read at all are left out, never drawn as caught
    lumps.append('caught-5')                                            # a lump that is not an object
    lumps.append(dict(lumps[3], name='caught-6', mm3='lots'))           # its volume is not a number
    c.stages.append(mold(c, 'hostile lumps, by hand', lumps))
    c.tests = ['caught.ways=1', 'caught.hover=caught-3', 'caught.show_way=3:1:1']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec, allow_problems=('There is no', 'Issue '))
    f.append((f'pins {pins_of(rep)} == 1..4', pins_of(rep) == [1, 2, 3, 4]))
    probs = (rep.get('result') or {}).get('problems') or []
    for what, words in (('the point of caught-1', "caught-1's point"), ('the way of caught-2', "caught-2's way 1"),
                        ('the way of caught-3', "caught-3's way 1"), ('the score of caught-4', 'caught-4: its score'),
                        ('lump 5', 'caught lump 5 cannot be read'), ('lump 6', 'caught lump 6 cannot be read')):
        f.append((f'{what} is named as left out in the result problems', any(words in p for p in probs)))
    stripes = stripes_of(rep)
    f.append((f'the two unreadable lumps are not drawn ({sorted(stripes)})', 'caught-5' not in stripes and 'caught-6' not in stripes))
    return f


def case_remember(out, step, body, port):
    """A run's --test caught.issues|labels|ways switches are the test's, never remembered as the user's own (round 5):
    the settings file beside the exe says after the run what it said before."""
    settings = EXE.parent / 'prometheus-panels.json'
    kept = settings.read_bytes() if settings.is_file() else None
    mine = dict(labels=False, issues=True, ways=False)
    try:
        settings.write_text(json.dumps(mine), encoding='utf-8')
        c, lumps = make_exact('remember', out, step, body, 3, ways_of=lambda k: 'one')
        c.tests = ['caught.issues=0', 'caught.labels=1', 'caught.ways=1']           # each the other way from the file
        code, rep, shot, posts, sec = run_window(c, port)
        f = base_facts(code, rep, shot, sec)
        f.append((f'the run took its switches: Issues off, no pin ({pins_of(rep)})', not pins_of(rep)))
        time.sleep(1.0)                        # the window writes the file off its thread: time for a late write
        after = json.loads(settings.read_text(encoding='utf-8')) if settings.is_file() else {}
        got = {k: after.get(k) for k in mine}
        f.append((f'the settings file still says {mine} after the run ({got})', got == mine))
    finally:
        if kept is None:
            settings.unlink(missing_ok=True)
        else:
            settings.write_bytes(kept)
    return f


def draft_block(c, n, troubles=True, step=1):
    """n draft lumps against the walls, numbered step, 2 step, ... (the draft's own n, gaps and all)."""
    lumps = []
    spots = wall_spots(n, 5, 8, (3, 12, 21))
    for k, (lo, d, wall) in enumerate(spots, 1):
        centre = [lo[0] + 2.5, lo[1] + 2.5, lo[2] + 2.5]
        lump = dict(n=k * step, name=f'snap ledge {k}', feature=f'snap ledge {k}, 5 mm wide, in the {wall} wall', at=centre, mm3=125,
                    action=dict(kind='slider' if k % 2 else 'lifter', dir=d, frees=0.9))
        if not (troubles and k in (3, 4, 5)):
            lump['mesh'] = c.mesh(f'a/draft-{k}.stl', dw.cube(centre, 125))
        lumps.append(lump)
    if troubles:
        (c.folder / 'a').mkdir(exist_ok=True)
        (c.folder / 'a/draft-empty.stl').write_bytes(b'\0' * 80 + struct.pack('<I', 0))
        lumps[3]['mesh'] = 'a/draft-empty.stl'                      # 4: an empty mesh (5: none, a cube stands in)
        lumps[2]['mesh'] = 'a/draft-missing.stl'                    # 3: a mesh that is not there
        lumps[n - 1]['at'] = [800, 800, 800]                         # the last: a mesh near the part, a point far away
    return dict(status='draft', pull=[0, 0, 1], grid_mm=2.0, lumps=lumps)


def case_draft(out, step, body, port):
    c = Case('draft', out)
    c.write_session(step, 'bodies/box-0.stl', body)
    c.stages.append(mold(c, 'a quick draft, by hand', built=False, draft=draft_block(c, 12, step=3)))
    c.tests = ['caught.ways=0', 'caught.hover=draft 21']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec, allow_problems=('could not fetch a/draft-missing.stl',))
    ns = list(range(3, 37, 3))
    f.append((f'balloons {pins_of(rep)} == the draft\'s n {ns}', pins_of(rep) == ns))
    f.append((f'rows {rows_of(rep)} == the draft\'s n', rows_of(rep) == ns))
    d = (rep.get('caught', {}).get('drafts') or [{}])[0]
    f.append((f"the draft is drawn with no exact steel ({d.get('drawn')}, {d.get('exact_lumps')})", d.get('drawn') is True and d.get('exact_lumps') == 0))
    st = stripes_of(rep)
    own = {x['n']: x['stripes'] for x in d.get('lumps') or []}
    f.append((f"every stripe of a draft lump is on its own mesh ({own})", own and all(st.get(f'draft {k}', {}).get('triangles') == own.get(k) for k in own)))
    f.append(('the empty draft mesh carries no stripes', own.get(12) == 0))
    card = rep.get('caught', {}).get('card') or ''
    f.append((f'the card of draft 21 says draft, not proved, with no axis ({card.splitlines()[:2]})', card.startswith('Draft 21') and 'not proved' in card and '+X' not in card and '-X' not in card and '+Y' not in card and '-Y' not in card))
    f += card_facts(rep, 'draft 21')
    return f


def case_nan(out, step, body, port):
    """A NaN in a piece's mesh (the touching grid) and in the part's own triangles (the held-face grid and the rays'
    column): the window lives, the lumps keep their stripes."""
    c = Case('nan', out)
    nb = [list(map(list, t)) for t in body]
    nb[5][0] = [float('nan')] * 3                    # one corner of one triangle of the bottom face
    c.write_session(step, 'bodies/box-0.stl', nb)
    spots = wall_spots(3, 5, 8, (3, 12, 21))
    lumps = [lump_at(c, k, spots[k - 1], ways='one') for k in range(1, 4)]
    m = mold(c, 'a NaN in a piece and in the part', lumps)
    sl = box((62, -40, 0), (74, -22, 30))
    sl[0][0] = [float('nan')] * 3
    m['parts'][0]['pieces'][2]['mesh'] = c.mesh('a/slider-1-nan.stl', sl)
    c.stages.append(m)
    c.tests = ['caught.ways=1']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    st = stripes_of(rep)
    f.append((f"the lumps keep exactly their striped triangles ({[(k, v['triangles']) for k, v in st.items()]})",
              all(st.get(f'caught-{k}', {}).get('triangles') == expected_held(5) for k in (1, 2, 3))))
    col = (rep.get('caught', {}).get('colours') or [{}])[0]
    f.append((f"the pieces are coloured, none red ({col.get('red_or_green_pieces')})", len(col.get('colours') or {}) == len(PIECES) and not col.get('red_or_green_pieces')))
    return f


def case_together(out, step, body, port):
    c = Case('together', out)
    c.write_session(step, 'bodies/box-0.stl', body)
    spots = wall_spots(3, 5, 8, (3, 12, 21))
    lumps = [lump_at(c, k, spots[k - 1], ways='one') for k in range(1, 4)]
    c.stages.append(mold(c, 'an exact build and a draft still marked draft', lumps, draft=draft_block(c, 8, troubles=False)))
    c.tests = ['caught.ways=1']
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    pins = rep.get('caught', {}).get('pins') or []
    f.append((f"only the exact lumps are pinned ({[p['lump'] for p in pins]})", sorted(p['lump'] for p in pins) == ['caught-1', 'caught-2', 'caught-3']))
    d = (rep.get('caught', {}).get('drafts') or [{}])[0]
    f.append((f"the draft is read but not drawn ({d.get('status')}, drawn {d.get('drawn')})", d.get('status') == 'draft' and d.get('drawn') is False))
    return f


def case_stale(out, step, body, port):
    c = Case('stale', out)
    c.write_session(step, 'bodies/box-0.stl', body)
    spots = wall_spots(5, 5, 8, (3, 12, 21))
    a = [lump_at(c, k, spots[k - 1], stage='a', ways='two' if k == 2 else 'one') for k in range(1, 6)]
    b = [lump_at(c, k, spots[k - 1], stage='b', ways='one' if k < 3 else 'none') for k in range(1, 4)]
    c.stages.append(mold(c, 'result A: 5 caught', a, stage='a'))
    c.stages.append(mold(c, 'result B: 3 caught, issue 2 has one way now', b, stage='b'))
    c.tests = ['caught.ways=1', 'caught.highlight=caught-5', 'caught.show_way=2:2:1', 'caught.hover=issue 3', 'caught.hover_after=1']
    c.settle = 4
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    f.append((f"the window was given result B (stage {rep.get('_stage_served')})", rep.get('_stage_served') == 1))
    f.append((f'pins {pins_of(rep)} are B\'s [1, 2, 3]', pins_of(rep) == [1, 2, 3]))
    f.append((f'rows {rows_of(rep)} are B\'s', rows_of(rep) == [1, 2, 3]))
    sh = rep.get('caught', {}).get('showing', 'missing')
    f.append((f'no way of B is played that B does not have (showing {sh})', sh is None or (isinstance(sh, dict) and sh.get('way', 0) <= 1)))
    card = rep.get('caught', {}).get('card') or ''
    f.append((f'the card of B\'s issue 3 ({card.splitlines()[:1]})', card.startswith('Issue 3')))
    return f


def case_section(out, step, body, port):
    c, lumps = make_exact('section', out, step, body, 12)
    c.tests = ['caught.ways=1', 'caught.labels=1']
    c.jobs = [dict(call='view', args=dict(section=dict(normal=[1, 0, 0], point=[41, 0, 15])))]
    c.settle = 4
    code, rep, shot, posts, sec = run_window(c, port)
    f = base_facts(code, rep, shot, sec)
    done = [p['body'] for p in posts if p['path'] == '/bridge/done']
    words = json.dumps(done)
    f.append((f'the view call was answered with the cut on ({words[:160]})', 'Section on.' in words))
    f.append((f'pins {len(pins_of(rep))} == 12', pins_of(rep) == list(range(1, 13))))
    f += tag_facts(rep)
    return f


def case_edges(out, step, body, port):
    """A small window: the card of the lump at each edge of the view (by the pins' places) stays in the window."""
    c, lumps = make_exact('edges', out, step, body, 60, size='760x480', ways_of=lambda k: 'none' if k % 2 else 'one')
    # at 100%: at this machine's 150% a 760 x 480 window has no room beside the issue list for a 361 px card, so
    # the facts depended on the screen's scaling (round 5; at 150% the card runs 18 px under the list)
    c.ui_scale = '1'
    c.tests = ['caught.ways=1', 'caught.labels=1']
    code, rep, shot, posts, sec = run_window(c, port, tag='edges-pins')
    f = base_facts(code, rep, shot, sec)
    pins = rep.get('caught', {}).get('pins') or []
    if not pins:
        return f + [('pins to choose the edges from', False)]
    pick = {'left': min(pins, key=lambda p: p['at'][0]), 'right': max(pins, key=lambda p: p['at'][0]),
            'top': min(pins, key=lambda p: p['at'][1]), 'bottom': max(pins, key=lambda p: p['at'][1])}
    for edge, p in pick.items():
        code, rep2, shot2, _, sec2 = run_window(c, port, tag=f'edges-{edge}', extra_tests=[f"caught.hover={p['lump']}"])
        f += base_facts(code, rep2, shot2, sec2)
        f += card_facts(rep2, f"{edge} {p['lump']} ({'no way' if p['no'] % 2 else 'a way'})")
    # picked (no hover): the right-most lump, picked
    code, rep2, shot2, _, sec2 = run_window(c, port, tag='edges-picked', extra_tests=[f"caught.highlight={pick['right']['lump']}"])
    f += base_facts(code, rep2, shot2, sec2)
    f += card_facts(rep2, f"picked {pick['right']['lump']}")
    # a draft lump at the right edge
    d = Case('edges-draft', out)
    d.size = '760x480'
    d.ui_scale = '1'
    d.write_session(step, 'bodies/box-0.stl', body)
    d.stages.append(mold(d, 'a quick draft, by hand', built=False, draft=draft_block(d, 12, troubles=False)))
    d.tests = ['caught.ways=1']
    code, rep3, shot3, _, sec3 = run_window(d, port, tag='edges-draft-pins')
    pins = rep3.get('caught', {}).get('pins') or []
    if pins:
        for edge, p in (('right', max(pins, key=lambda p: p['at'][0])), ('bottom', max(pins, key=lambda p: p['at'][1]))):
            code, rep4, shot4, _, sec4 = run_window(d, port, tag=f'edges-draft-{edge}', extra_tests=[f"caught.hover={p['lump']}"])
            f += base_facts(code, rep4, shot4, sec4)
            f += card_facts(rep4, f"draft {edge} {p['lump']}")
    else:
        f.append(('draft pins to choose the edges from', False))
    return f


CASES = dict(none=case_none, one=case_one, kinds=case_kinds, sixty=case_sixty,
             **{'sixty-off': lambda o, s, b, p: case_sixty(o, s, b, p, ways=False, name='sixty-off'),
                'issues-off': lambda o, s, b, p: case_sixty(o, s, b, p, issues=False, name='issues-off')},
             many=case_many, trouble=case_trouble, nan=case_nan, hostile=case_hostile, draft=case_draft, together=case_together,
             stale=case_stale, section=case_section, edges=case_edges, remember=case_remember)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'caught-window'))
    ap.add_argument('--only', default=','.join(CASES))
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()
    if args.list:
        print('\n'.join(CASES))
        return
    if args.port == 8765:
        sys.exit("8765 is the owner's own app; pick another port.")
    if dw.port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; the window would join it. Pick a free port.')
    if not EXE.is_file():
        sys.exit(f'No {EXE.name}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    step = out / 'box.step'
    write_step(step)
    body = box(LO, HI, 1.0)
    failed = 0
    t0 = time.time()
    for name in args.only.split(','):
        facts = CASES[name](out, step, body, args.port)
        bad = [w for w, ok in facts if not ok]
        failed += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'}  {name:<10} {len(facts) - len(bad)}/{len(facts)} facts hold")
        for w, ok in facts:
            print(f"      {'ok ' if ok else 'NO '} {w}")
        sys.stdout.flush()
    print(f'{time.time() - t0:.0f} s; pictures and reports in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
