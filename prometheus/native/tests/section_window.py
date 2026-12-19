"""The window's section tool and its 3D mouse input, tried headless (round 4, tester `section`, 18 December 2026).

    python -B prometheus/native/tests/section_window.py --port 8831 [--out FOLDER] [--only faces,door,...]

A stand-in for the tool server (it answers only what the window asks: GET /tools, GET /bridge/next, POST /bridge/*,
GET /result/<file>) serves a session folder written here, and Prometheus.exe runs once per case with
`--section-test` (a script of keys, clicks, drags, direct section calls and made-up 3D mouse reports, recorded as it
goes) and `--report`. Facts are read from those records, the bridge answers and the report; none depends on how fast
the machine is, except the frame-time ceilings of case `big`, which are many times what was measured. Cases:

    faces     the synthetic housing with its STEP faces (plane, cylinder, sphere), two mold halves, a caught lump,
              a lump whose mesh is degenerate (every triangle has no area) and one whose mesh is missing: a face cut on
              each kind of face, a tiny face, a face on the far side, an edge, empty space, a half, the lumps; huge
              numbers; then by hand-like input: S, a click in empty space, a click on a face, a second click, a
              double-click elsewhere, a knob drag, Esc, the Section button twice
    door      the view tool's section as app.py sends it: a direction with no length (what app.py makes of
              [1e308, 0, 0]), a face cut on the degenerate lump, then the result changed under the cut (its lump gone)
    spout     angled-spout.step: B-spline and cone faces
    draft     a part still checking, with its draft lumps (one drawn as a box): a face cut on a draft lump
    none      no file open: S, a click, a chip, 3D mouse reports; nothing to cut and nothing breaks
    many      40 parts in one STEP file: a cut on part 1, then Page Down to part 2 (the cut follows the part)
    focus     the handle held when focus is lost (Alt+Tab mid-drag): buttonless moves after it leave the cut alone
    sizes     a 3000 mm part and a 0.3 mm part: a face cut, its outline, the handle, a knob drag on each
    big       connector-insert.step (75,948 triangles): 300 frames turned with a cut on, frame times to the report
    space     made-up 3D mouse reports through the function WM_INPUT calls: each axis (what it does is printed, the
              signs are a guess the README names, so they are not asserted), a button report, another vendor, the
              largest values, a flood of 3,000 reports, reports while minimized (and the CPU the window uses then),
              reports during a knob drag

Exits 0 only when every fact of every case run holds. Stops every window and server it starts. Nothing here touches
any other port or the decision log.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import math
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
REPO = NATIVE.parent.parent
EXE = NATIVE / 'build' / 'Prometheus.exe'
HOUSING = REPO / 'prometheus' / 'tests' / 'parts' / 'housing.step'
SPOUT = REPO / 'examples' / 'angled-spout.step'
BIG = REPO / 'prometheus' / 'tests' / 'parts' / 'families' / 'connector-insert.step'
EYE = (0.59204, -0.6345, 0.49688)          # the window's home view, from the target toward the eye


# ------------------------------------------------------------------------------------------------ geometry
def stl_bytes(tri):
    out = [b'\0' * 80, struct.pack('<I', len(tri))]
    for t in tri:
        a, b, c = t
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        ln = math.sqrt(sum(x * x for x in n)) or 1.0
        out.append(struct.pack('<12fH', *[x / ln for x in n], *a, *b, *c, 0))
    return b''.join(out)


def write_stl(path, tri):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(stl_bytes(tri))


def box(lo, hi):
    """A closed box, outward triangles."""
    c = [[hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]] for i in range(8)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def degenerate(at, size):
    """Twelve triangles with no area: every corner on one line through `at`."""
    return [[[at[0] + size * k, at[1], at[2]], [at[0] + size * (k + 0.5), at[1], at[2]], [at[0] + size * (k + 1), at[1], at[2]]] for k in range(12)]


def boxes_step(path, boxes):
    """A STEP file with one box solid per (lo, hi), in that order."""
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopoDS import TopoDS_Compound
    comp, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(comp)
    for lo, hi in boxes:
        b.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(*lo), gp_Pnt(*hi)).Shape())
    w = STEPControl_Writer()
    w.Transfer(comp, STEPControl_AsIs)
    path.parent.mkdir(parents=True, exist_ok=True)
    w.Write(str(path))


def read_parts(step):
    """Per solid: triangles (engine order, 0.02 mm), face runs, and per face its kind, area, a point on it (the middle
    of its largest triangle) and the outward normal there."""
    sys.path.insert(0, str(REPO))
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.gp import gp_Pnt, gp_Vec
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from prometheus.engine import cad
    out = []
    for shape in cad.solids_in(str(step)):
        counts = []
        tri = np.asarray(cad.triangles(shape, 0.02, counts), dtype=float)
        runs, first, faces = [], 0, []
        ex = TopExp_Explorer(shape, TopAbs_FACE)
        for n in counts:
            face = TopoDS.Face(ex.Current())
            ex.Next()
            runs.append([first, n])
            t = tri[first:first + n]
            first += n
            if not n:
                faces.append(None)
                continue
            cr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            areas = np.linalg.norm(cr, axis=1) / 2
            k = int(areas.argmax())
            p = t[k].mean(axis=0)
            uv = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face)).ValueOfUV(gp_Pnt(*p), 1e-6)
            q, nv = gp_Pnt(), gp_Vec()
            BRepGProp_Face(face).Normal(uv.X(), uv.Y(), q, nv)
            ln = nv.Magnitude() or 1.0
            kind = str(BRepAdaptor_Surface(face).GetType()).split('.')[-1].replace('GeomAbs_', '').lower()
            faces.append(dict(kind=kind, area=float(areas.sum()), point=[float(x) for x in p],
                              normal=[nv.X() / ln, nv.Y() / ln, nv.Z() / ln]))
        out.append(dict(tri=tri.tolist(), runs=runs, faces=faces, lo=tri.reshape(-1, 3).min(0).tolist(), hi=tri.reshape(-1, 3).max(0).tolist()))
    return out


def edge_point(step):
    """The middle of an edge of the first solid between two plane faces (a point on two faces at once)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    sys.path.insert(0, str(REPO))
    from prometheus.engine import cad
    shape = cad.solids_in(str(step))[0]
    # each edge with the plane faces it bounds (this OCP has no TopTools_IndexedDataMapOfShapeListOfShape: the round 4
    # version of this failed on that import, so case faces never ran)
    edges = []                                  # [edge, number of plane faces it bounds, of all faces]
    fx = TopExp_Explorer(shape, TopAbs_FACE)
    while fx.More():
        f = TopoDS.Face(fx.Current())
        fx.Next()
        plane = 'Plane' in str(BRepAdaptor_Surface(f).GetType())
        ex = TopExp_Explorer(f, TopAbs_EDGE)
        while ex.More():
            e = TopoDS.Edge(ex.Current())
            ex.Next()
            row = next((r for r in edges if r[0].IsSame(e)), None)
            if row is None:
                row = [e, 0, 0]
                edges.append(row)
            row[1] += plane
            row[2] += 1
    best = None
    for e, planes, faces in edges:
        if faces != 2 or planes != 2:
            continue
        c = BRepAdaptor_Curve(e)
        L = c.LastParameter() - c.FirstParameter()
        if best is None or L > best[0]:
            p = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
            best = (L, [p.X(), p.Y(), p.Z()])
    return best[1]


# ------------------------------------------------------------------------------------------------ the session folder
def write_session(out, name, step, parts, current=None, mold_extra=None):
    """parts: [dict(name, solid, tri, runs, built: {pieces, caught} or None, draft: block or None, checking)]."""
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'session.json').write_text(json.dumps(dict(
        format='prometheus-session-2', file=str(step) if step else '', parts=[dict(name=p['name'], solid=p['solid']) for p in parts],
        current=current or parts[0]['name'], decisions=[]), indent=1))
    file_parts, built = [], []
    for p in parts:
        mesh = f"bodies/{p['name']}-{p['solid']}.stl"
        write_stl(folder / mesh, p['tri'])
        fp = dict(name=p['name'], mesh=mesh, built=bool(p.get('built')), pull=[0, 0, 1] if p.get('built') else None, faces=p['runs'])
        if p.get('draft'):
            fp['draft'] = p['draft']
        if p.get('checking'):
            fp['checking'] = dict(words='the exact build of pull +Z, 6 s so far', stage='halves')
            fp['built'] = True
        file_parts.append(fp)
        if p.get('built'):
            built.append(dict(name=p['name'], pull=[0, 0, 1], **p['built']))
    mold = dict(format='prometheus-mold-3', engine='prometheus', session=name, file=step.name if step else '',
                current=current or parts[0]['name'], said='Written by hand for the section test.', parts=built, file_parts=file_parts)
    mold.update(mold_extra or {})
    (folder / 'mold.json').write_text(json.dumps(mold, indent=1))
    return folder


def mesh_file(folder, rel, tri):
    write_stl(folder / rel, tri)
    return rel


# ------------------------------------------------------------------------------------------------ the stand-in
class StandIn:
    """Serves one session folder; hands bridge jobs one at a time (each after the last was answered), only once
    `ready()` is true; a job {"switch": "mold-2.json"} serves that file as mold.json under a new version and waits for
    the window to have it before the next job."""

    def __init__(self, port, folder, jobs=(), ready=lambda: True, no_file=False):
        self.folder, self.ready, self.no_file = folder, ready, no_file
        self.version = f'v1-{int(time.time() * 1000)}'
        self.mold = 'mold.json'
        self.jobs = list(jobs)
        self.answers = {}                  # job n -> answer body
        self.handed = None                 # the job handed and not yet answered
        self.n = 0
        self.lock = threading.Lock()
        self.have = ''
        stand = self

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
                    msg = dict(version=stand.version)
                    with stand.lock:
                        stand.have = have
                        job = stand.next_job(have)
                    if job is not None:
                        msg['job'] = job
                    else:
                        time.sleep(0.3)
                    return self.send(200, json.dumps(msg).encode())
                if u.path.startswith('/result/'):
                    rel = unquote(u.path[len('/result/'):])
                    if stand.no_file and rel == 'mold.json':
                        return self.send(404, b'{}')
                    if rel == 'mold.json':
                        rel = stand.mold
                    target = (stand.folder / rel).resolve()
                    if stand.folder.resolve() in target.parents and target.is_file():
                        return self.send(200, target.read_bytes(), 'application/octet-stream')
                return self.send(404, b'{}')

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n)
                try:
                    j = json.loads(body or b'null')
                except ValueError:
                    j = None
                if urlparse(self.path).path == '/bridge/done' and isinstance(j, dict):
                    with stand.lock:
                        stand.answers[j.get('n')] = j
                        if stand.handed is not None and j.get('n') == stand.handed:
                            stand.handed = None
                self.send(200, b'{}')

        class Server(ThreadingHTTPServer):
            allow_reuse_address = False

            def handle_error(self, request, client_address):
                pass

        self.server = Server(('127.0.0.1', port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def next_job(self, have):
        if have != self.version or self.handed is not None or not self.jobs or not self.ready():
            return None
        job = self.jobs[0]
        if 'switch' in job:
            self.jobs.pop(0)
            self.mold = job['switch']
            self.version = f"v2-{int(time.time() * 1000)}"
            return None
        self.jobs.pop(0)
        self.n += 1
        self.handed = self.n
        return dict(job, n=self.n)

    def done(self):
        with self.lock:
            return not self.jobs and self.handed is None and self.have == self.version

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def port_taken(port):
    import socket
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(('127.0.0.1', port)) == 0


# ------------------------------------------------------------------------------------------------ the window
user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32


def window_of(pid):
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, name, 64)
        if p.value == pid and name.value == 'PrometheusWindow':
            found.append(h)
        return True
    user32.EnumWindows(each, 0)
    return found[0] if found else None


def cpu_seconds(proc):
    k, u, a, b = wt.FILETIME(), wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
    if not kernel32.GetProcessTimes(wt.HANDLE(int(proc._handle)), ctypes.byref(a), ctypes.byref(b), ctypes.byref(k), ctypes.byref(u)):
        return None
    f = lambda t: ((t.dwHighDateTime << 32) | t.dwLowDateTime) / 1e7
    return f(k) + f(u)


def run_window(args, out, case, stand, steps, extra=(), quit_test=True, minimized_probe=None, wait_jobs=False, timeout=150):
    """Runs the window on the stand-in with a --section-test script; returns (exit code or None if killed, the
    script's records, the report, notes)."""
    script, rec, rep = out / f'{case}-script.json', out / f'{case}-records.json', out / f'{case}-report.json'
    for f in (rec, rep):
        f.unlink(missing_ok=True)
    script.write_text(json.dumps(dict(out=str(rec), quit=quit_test, steps=steps), indent=1))
    cmd = [str(EXE), '--port', str(args.port), '--home', str(out), '--report', str(rep), '--size', args.size,
           '--section-test', str(script), '--timeout', str(timeout - 30)] + list(extra)
    # the script's own "quit" closes the window when its last step is done. Not --quit: that leaves once the result has
    # settled (3 s), whatever the script still has to do, which cut every longer script short (round 5)
    notes = {}
    proc = subprocess.Popen(cmd)
    t0 = time.time()
    try:
        while proc.poll() is None and time.time() - t0 < timeout:
            if minimized_probe and 'minimized' not in notes:
                h = window_of(proc.pid)
                if h and user32.IsIconic(h):
                    c0 = cpu_seconds(proc)
                    time.sleep(minimized_probe)
                    c1 = cpu_seconds(proc)
                    notes['minimized'] = dict(seconds=minimized_probe, cpu_s=round(c1 - c0, 3) if c0 is not None and c1 is not None else None)
                    user32.ShowWindow(h, 9)          # SW_RESTORE: the script goes on
            if wait_jobs and stand.done() and rec.is_file():
                try:
                    if json.loads(rec.read_text(encoding='utf-8')).get('done'):
                        notes['jobs_done_alive'] = proc.poll() is None
                        break
                except ValueError:
                    pass
            time.sleep(0.1)
    finally:
        code = proc.poll()
        if code is None:
            proc.kill()                            # by its own handle: only the window this run started
            proc.wait(10)
        notes['seconds'] = round(time.time() - t0, 1)
    records = {}
    if rec.is_file():
        try:
            records = json.loads(rec.read_text(encoding='utf-8'))
        except ValueError:
            pass
    report = json.loads(rep.read_text(encoding='utf-8')) if rep.is_file() else {}
    return code, records, report, notes


# ------------------------------------------------------------------------------------------------ facts helpers
def unit_ok(v):
    return isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v) and abs(math.sqrt(sum(x * x for x in v)) - 1) < 1e-3


def finite(*xs):
    return all(isinstance(x, (int, float)) and math.isfinite(x) for x in xs)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class Facts:
    def __init__(self):
        self.rows = []

    def need(self, ok, words):
        self.rows.append((words, bool(ok)))


def cut_on_face(F, label, st, kind=None, expect_n=None, near=None):
    st = st or {}
    face = st.get('face') or {}
    ok = st.get('on') is True and unit_ok(st.get('normal')) and finite(st.get('offset'), st.get('depth', 0))
    words = f"{label}: cut on, unit normal {st.get('normal')}, offset {st.get('offset')}"
    if kind is not None:
        flat = kind == 'plane'
        ok = ok and face.get('flat') is flat
        words += f", face flat={face.get('flat')} (a {kind})"
    if expect_n is not None and unit_ok(st.get('normal')):
        d = abs(dot(st['normal'], expect_n))
        ok = ok and d > 0.99
        words += f", |n . surface normal| {d:.4f}"
    if near is not None:
        mm = st.get('face_from_point_mm')
        ok = ok and isinstance(mm, (int, float)) and mm < 0.1
        words += f", {mm} mm from the point given"
    F.need(ok, words)


# ------------------------------------------------------------------------------------------------ the cases
def housing_session(out, name, extra_jobs_mold=False):
    parts = read_parts(HOUSING)
    p = parts[0]
    lo, hi = p['lo'], p['hi']
    folder = out / name
    mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    pad = 5
    cav = mesh_file(folder, 'builds/x/cavity.stl', box([lo[0] - pad, lo[1] - pad, mid[2]], [hi[0] + pad, hi[1] + pad, hi[2] + pad]))
    core = mesh_file(folder, 'builds/x/core.stl', box([lo[0] - pad, lo[1] - pad, lo[2] - pad], [hi[0] + pad, hi[1] + pad, mid[2]]))
    c1at = [hi[0] - 6, mid[1], mid[2]]
    c1 = mesh_file(folder, 'builds/x/caught-1.stl', box([c1at[0] - 2, c1at[1] - 2, c1at[2] - 2], [c1at[0] + 2, c1at[1] + 2, c1at[2] + 2]))
    c2at = [lo[0] + 6, mid[1], mid[2]]
    c2 = mesh_file(folder, 'builds/x/caught-2.stl', degenerate(c2at, 0.5))
    built = dict(pieces=[dict(name='cavity', role='cavity', mesh=cav, moves=[dict(dir=[0, 0, 1], mm=40)]),
                         dict(name='core', role='core', mesh=core, moves=[dict(dir=[0, 0, -1], mm=0)])],
                 caught=[dict(name='caught-1', note='held', at=c1at, mm3=64, mesh=c1, ways=[]),
                         dict(name='caught-2', note='held', at=c2at, mm3=1, mesh=c2, ways=[]),
                         dict(name='caught-3', note='held', at=mid, mm3=8, mesh='builds/x/not-there.stl', ways=[])])
    write_session(out, name, HOUSING, [dict(name='housing', solid=0, tri=p['tri'], runs=p['runs'], built=built)])
    return p, dict(c1at=c1at, c2at=c2at, mid=mid, lo=lo, hi=hi)


def case_faces(args, out):
    p, g = housing_session(out, 'section-faces')
    faces = [(i, f) for i, f in enumerate(p['faces']) if f]
    by_kind = {}
    for i, f in faces:
        by_kind.setdefault(f['kind'], (i, f))
    tiny = min(faces, key=lambda x: x[1]['area'])
    far = min((x for x in faces if x[1]['kind'] == 'plane' and dot(x[1]['normal'], EYE) < -0.3), key=lambda x: dot(x[1]['point'], EYE))
    edge = edge_point(HOUSING)
    lo, hi, mid = g['lo'], g['hi'], g['mid']
    top = [mid[0], mid[1], hi[2]]
    steps = [dict(waitFor='housing', exact=True, settle=0.5), dict(record='start')]
    for kind, (i, f) in by_kind.items():
        steps.append(dict(label=f'kind-{kind}', cut=dict(face=dict(name='housing', near=f['point']))))
    steps += [dict(label='tiny', cut=dict(face=dict(name='housing', near=tiny[1]['point']))),
              dict(label='far', cut=dict(face=dict(name='housing', near=far[1]['point']))),
              dict(label='edge', cut=dict(face=dict(name='housing', near=edge))),
              dict(label='empty', cut=dict(face=dict(name='housing', near=[hi[0] + 500, hi[1] + 500, hi[2] + 500]))),
              dict(label='half', cut=dict(face=dict(name='cavity', near=[mid[0], mid[1], hi[2] + 5 + 40]))),
              dict(label='lump', cut=dict(face=dict(name='caught-1', near=[g['c1at'][0], g['c1at'][1], g['c1at'][2] + 2]))),
              dict(label='lump-no-mesh', cut=dict(face=dict(name='caught-3', near=mid))),
              dict(label='push-huge', cut=dict(normal='z', push=1e300)),
              dict(label='depth-huge', cut=dict(depth=-1e300)),
              dict(label='turn-huge', cut=dict(turn=[1e300, -1e300])),
              dict(label='offset-huge', cut=dict(normal=[0, 0, 1], offset=1e300)),
              dict(record='after-numbers'),
              # by hand-like input
              dict(key='ESC'), dict(record='esc'),
              dict(key='S'), dict(click='empty'), dict(record='click-empty'),
              dict(click=dict(body='housing', near=top)), dict(record='click-face'),
              dict(click=dict(body='housing', near=top)), dict(record='second-click'),
              dict(dbl=dict(body='cavity', eye=True)), dict(record='dbl-half'),
              dict(drag={'from': 'knob', 'by': [0, -40], 'steps': 12}), dict(record='knob-drag'),
              dict(key='ESC'), dict(record='esc2'),
              dict(click='button'), dict(record='button-1'), dict(click='button'), dict(record='button-2'),
              dict(label='degenerate', cut=dict(face=dict(name='caught-2', near=g['c2at']))),
              dict(record='after-degenerate'), dict(wait=0.3), dict(record='alive-after-degenerate'),
              dict(label='zero-normal', cut=dict(normal=[0, 0, 0])),
              dict(record='after-zero'), dict(wait=0.3), dict(record='alive-after-zero')]
    stand = StandIn(args.port, out / 'section-faces')
    try:
        code, R, rep, notes = run_window(args, out, 'faces', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    F.need((R.get('start') or {}).get('exact') is True, "the part's STEP faces were in before the first cut")
    for kind, (i, f) in by_kind.items():
        cut_on_face(F, f'a {kind} face (face {i})', R.get(f'kind-{kind}'), kind, f['normal'], f['point'])
    cut_on_face(F, f"the tiniest face (face {tiny[0]}, {tiny[1]['area']:.3g} mm2, a {tiny[1]['kind']})", R.get('tiny'), tiny[1]['kind'], tiny[1]['normal'], tiny[1]['point'])
    st = R.get('far') or {}
    cut_on_face(F, f'a face on the far side (face {far[0]})', st, 'plane', far[1]['normal'], far[1]['point'])
    F.need(unit_ok(st.get('normal')) and dot(st['normal'], EYE) > 0, f"the far face's cut is turned to look into the material (n . eye {dot(st.get('normal') or [0, 0, 0], EYE):.3f})")
    cut_on_face(F, 'a point on an edge between two flat faces', R.get('edge'), 'plane')
    st = R.get('empty') or {}
    F.need(st.get('on') is True and unit_ok(st.get('normal')) and (st.get('face_from_point_mm') or 0) > 400,
           f"a point in empty space: cut on the nearest face, {st.get('face_from_point_mm')} mm away, said in the answer")
    cut_on_face(F, 'a mold half (cavity, a mesh)', R.get('half'), 'plane', [0, 0, 1])
    cut_on_face(F, 'a caught lump (a mesh)', R.get('lump'), 'plane', [0, 0, 1])
    st = R.get('lump-no-mesh') or {}
    F.need('error' in st and 'caught-3' in st['error'], f"a lump with no mesh is refused by name: {st.get('error')!r}")
    for k in ('push-huge', 'depth-huge', 'turn-huge', 'offset-huge'):
        st = R.get(k) or {}
        F.need(st.get('on') is True and unit_ok(st.get('normal')) and finite(st.get('offset'), st.get('depth')),
               f"{k}: cut on, numbers finite (offset {st.get('offset')}, depth {st.get('depth')}, stopped {st.get('stopped_mm')})")
    r = R.get('esc') or {}
    F.need(not (r.get('section') or {}).get('on') and r.get('text') == 'Section off.', f"Esc: section off ({r.get('text')!r})")
    r = R.get('click-empty') or {}
    F.need((r.get('section') or {}).get('picking') and not (r.get('section') or {}).get('on') and (r.get('text') or '').startswith('No face there'),
           f"S then a click in empty space: still choosing, nothing cut ({r.get('text')!r})")
    r = R.get('click-face') or {}
    sec = r.get('section') or {}
    F.need(sec.get('on') and not sec.get('picking') and (sec.get('face') or {}).get('name') == 'housing' and unit_ok(sec.get('normal')),
           f"a second click, on the top face: cut on a face of housing ({r.get('text')!r}, normal {sec.get('normal')})")
    r2 = R.get('second-click') or {}
    F.need((r2.get('section') or {}).get('normal') == sec.get('normal') and (r2.get('section') or {}).get('offset') == sec.get('offset'),
           'one more single click with the cut on leaves the cut where it is')
    r = R.get('dbl-half') or {}
    F.need(((r.get('section') or {}).get('face') or {}).get('name') in ('cavity', 'housing', 'core'),
           f"a double-click moves the cut to the face under it ({((r.get('section') or {}).get('face') or {}).get('name')}, {r.get('text')!r})")
    r3 = R.get('knob-drag') or {}
    F.need((r3.get('section') or {}).get('on') and (r3.get('section') or {}).get('depth') != (r.get('section') or {}).get('depth'),
           f"the knob drag moved the cut (depth {(r.get('section') or {}).get('depth')} -> {(r3.get('section') or {}).get('depth')})")
    F.need(all(((R.get(k) or {}).get('view') or {}).get('from') == ((R.get('start') or {}).get('view') or {}).get('from')
               for k in ('click-face', 'second-click', 'dbl-half', 'knob-drag', 'esc2')), 'the camera never moved')
    F.need(not ((R.get('esc2') or {}).get('section') or {}).get('on'), 'Esc again: off')
    b1, b2 = (R.get('button-1') or {}).get('section') or {}, (R.get('button-2') or {}).get('section') or {}
    F.need(b1.get('picking') and not b2.get('picking') and not b2.get('on'), 'the Section button: choosing, then off')
    st = R.get('degenerate') or {}
    F.need('error' in st, f"a face cut on a lump whose mesh has no area is refused: {st.get('error')!r}")
    F.need('alive-after-degenerate' in R, 'the window still draws after that (a record two frames later)')
    st = R.get('zero-normal') or {}
    F.need('error' in st, f"a cut direction with no length is refused: {st.get('error')!r}")
    F.need('alive-after-zero' in R, 'the window still draws after that')
    return F.rows


def case_door(args, out):
    """The view tool's door: jobs exactly as app.py sends them, handed after the window's script is done."""
    p, g = housing_session(out, 'section-door')
    folder = out / 'section-door'
    mold = json.loads((folder / 'mold.json').read_text())
    mold['parts'][0]['caught'] = [c for c in mold['parts'][0]['caught'] if c['name'] != 'caught-1']
    (folder / 'mold-2.json').write_text(json.dumps(mold, indent=1))
    rec = out / 'door-records.json'
    def script_done():
        try:
            return json.loads(rec.read_text(encoding='utf-8')).get('done') is True
        except (OSError, ValueError):
            return False
    c1 = g['c1at']
    jobs = [dict(call='view', args=dict(section=dict(face=dict(name='caught-1', near=[c1[0], c1[1], c1[2] + 2])))),
            dict(switch='mold-2.json'),
            dict(call='state', args={}),
            dict(call='view', args=dict(section=dict(push=1.0))),
            dict(call='view', args=dict(section=dict(face=dict(name='caught-2', near=g['c2at'])))),
            dict(call='view', args=dict(section=dict(normal=[0.0, 0.0, 0.0], point=None))),
            dict(call='state', args={})]
    stand = StandIn(args.port, folder, jobs, ready=script_done)
    steps = [dict(waitFor='housing', exact=True, settle=0.5), dict(record='start')]
    try:
        code, R, rep, notes = run_window(args, out, 'door', stand, steps, quit_test=False, wait_jobs=True)
        A = dict(stand.answers)
    finally:
        stand.stop()
    F = Facts()
    F.need(notes.get('jobs_done_alive') is True, f"every job answered and the window still running after the last ({len(A)} answers, {notes.get('seconds')} s)")
    res = lambda n: (A.get(n) or {}).get('result') or {}
    a1 = res(1)
    F.need(((a1.get('section') or {}).get('face') or {}).get('name') == 'caught-1', f"section_on caught-1: cut on it ({(a1.get('section') or {}).get('face')})")
    a2 = res(2)
    F.need((a2.get('section') or {}).get('on') is True and unit_ok((a2.get('section') or {}).get('normal')),
           'after the result changed under the cut (caught-1 gone): state answered, the cut still on, its plane whole')
    a3 = res(3)
    F.need((a3.get('section') or {}).get('on') is True and 'error' not in (A.get(3) or {}), f"a push after that works ({(a3.get('section') or {}).get('depth')})")
    a4 = A.get(4) or {}
    F.need('error' in json.dumps(a4), f"section_on a lump whose mesh has no area: refused ({str(a4)[:160]})")
    a5 = A.get(5) or {}
    F.need('error' in json.dumps(a5), f"section with a direction of no length (app.py's [1e308, 0, 0]): refused ({str(a5)[:160]})")
    a6 = res(6)
    F.need((a6.get('section') or {}).get('on') is True and unit_ok((a6.get('section') or {}).get('normal')), 'state after both: the earlier cut stands')
    return F.rows


def case_spout(args, out):
    parts = read_parts(SPOUT)
    p = parts[0]
    write_session(out, 'section-spout', SPOUT, [dict(name='spout', solid=0, tri=p['tri'], runs=p['runs'])])
    kinds = {}
    for i, f in enumerate(p['faces']):
        if f and f['kind'] not in kinds:
            kinds[f['kind']] = (i, f)
    steps = [dict(waitFor='spout', exact=True, settle=0.5)]
    for kind, (i, f) in kinds.items():
        steps.append(dict(label=f'kind-{kind}', cut=dict(face=dict(name='spout', near=f['point']))))
        steps.append(dict(record=f'rec-{kind}'))
    stand = StandIn(args.port, out / 'section-spout')
    try:
        code, R, rep, notes = run_window(args, out, 'spout', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    F.need({'bsplinesurface', 'cone'} <= set(kinds), f'the part has B-spline and cone faces ({sorted(kinds)})')
    for kind, (i, f) in kinds.items():
        cut_on_face(F, f'a {kind} face (face {i})', R.get(f'kind-{kind}'), kind, f['normal'], f['point'])
        F.need(((R.get(f'rec-{kind}') or {}).get('lines') or 0) > 0, f"its outline drawn ({(R.get(f'rec-{kind}') or {}).get('lines')} segments)")
    return F.rows


def case_draft(args, out):
    parts = read_parts(HOUSING)
    p = parts[0]
    draft = json.loads((HERE / 'housing-draft.json').read_text(encoding='utf-8'))
    draft['status'] = 'draft'
    folder = out / 'section-draft'
    for k, lump in enumerate(draft['lumps']):
        if k == 0:
            lump.pop('mesh', None)                     # drawn as a box of its volume at its point
            continue
        h = max(1.0, lump['mm3'] ** (1 / 3)) / 2
        lump['mesh'] = mesh_file(folder, f"builds/quick/draft-{lump['n']}.stl", box([a - h for a in lump['at']], [a + h for a in lump['at']]))
    write_session(out, 'section-draft', HOUSING, [dict(name='housing', solid=0, tri=p['tri'], runs=p['runs'], draft=draft, checking=True)])
    l1, l2 = draft['lumps'][0], draft['lumps'][1]
    steps = [dict(waitFor='housing', exact=True, settle=0.5),
             dict(label='boxed', cut=dict(face=dict(name=f"draft {l1['n']}", near=l1['at']))),
             dict(label='meshed', cut=dict(face=dict(name=f"draft {l2['n']}", near=l2['at']))),
             dict(record='after')]
    stand = StandIn(args.port, folder)
    try:
        code, R, rep, notes = run_window(args, out, 'draft', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    for k in ('boxed', 'meshed'):
        st = R.get(k) or {}
        F.need(st.get('on') is True and unit_ok(st.get('normal')) and (st.get('face') or {}).get('flat') is True,
               f"while checking, a face cut on a draft lump ({k}): on, flat, {(st.get('face') or {}).get('name')}")
    return F.rows


def case_focus(args, out):
    """The section handle held when focus is lost (Alt+Tab mid-drag, round 5): the release goes to another window, so
    moving the mouse afterwards with no button held must not move the cut; a drag after it still moves it."""
    housing_session(out, 'section-focus')
    folder = out / 'section-focus'
    steps = [dict(waitFor='housing', exact=True, settle=0.5),
             dict(label='laid', cut=dict(normal='z')), dict(wait=0.5), dict(record='laid'),
             dict(drag={'from': 'knob', 'by': [0, -40], 'steps': 12, 'up': False}), dict(wait=0.3), dict(record='held'),
             dict(focus='lost'), dict(wait=0.3), dict(record='cut-off'),
             dict(drag={'from': 'knob', 'by': [0, 40], 'steps': 12, 'button': 'none'}), dict(wait=0.3), dict(record='moved'),
             dict(drag={'from': 'knob', 'by': [0, -30], 'steps': 12}), dict(wait=0.3), dict(record='again')]
    stand = StandIn(args.port, folder)
    try:
        code, R, rep, notes = run_window(args, out, 'focus', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    depth = lambda k: ((R.get(k) or {}).get('section') or {}).get('depth')
    d0, d1, d2, d3, d4 = (depth(k) for k in ('laid', 'held', 'cut-off', 'moved', 'again'))
    F.need(((R.get('laid') or {}).get('section') or {}).get('on') is True and (R.get('laid') or {}).get('handle'),
           f"a cut is laid and its handle drawn ({(R.get('laid') or {}).get('handle')})")
    F.need(finite(d0, d1) and d0 != d1, f'a knob drag, button still held, moves the cut (depth {d0} -> {d1})')
    F.need(finite(d2, d3) and d2 == d3, f'after focus was lost mid-drag, moving the mouse with no button held does not '
           f'move the cut (depth {d2} -> {d3})')
    F.need(finite(d3, d4) and d3 != d4, f'a knob drag after it still moves the cut (depth {d3} -> {d4})')
    return F.rows


def case_none(args, out):
    folder = out / 'section-none'
    folder.mkdir(parents=True, exist_ok=True)
    rot = [2, 0, 0, 0, 0, 250, 0]
    steps = [dict(wait=2.0), dict(record='start'),
             dict(key='S'), dict(click=[400, 300]), dict(record='click'),
             dict(label='chip', cut=dict(normal='x')), dict(record='chip'),
             dict(space=dict(data=rot, frames=20)), dict(space=dict(data=[2, 0, 0, 0, 0, 0, 0])), dict(wait=0.5),
             dict(record='space'), dict(key='ESC'), dict(record='esc')]
    stand = StandIn(args.port, folder, no_file=True)
    try:
        code, R, rep, notes = run_window(args, out, 'none', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    F.need((R.get('start') or {}).get('part') is None, 'no part on screen')
    r = R.get('click') or {}
    F.need((r.get('text') or '').startswith('No face there') and not (r.get('section') or {}).get('on'), f"S and a click: {r.get('text')!r}")
    F.need((R.get('chip') or {}).get('section', {}).get('on') is True, 'a chip with no part: the cut is on, waiting for a part')
    r = R.get('space') or {}
    F.need(r.get('space_events', 0) >= 21 and r.get('view', {}).get('yaw') != (R.get('start') or {}).get('view', {}).get('yaw'),
           f"3D mouse reports with no part: taken ({r.get('space_events')}), the view turned")
    F.need(not ((R.get('esc') or {}).get('section') or {}).get('on'), 'Esc: off')
    return F.rows


def case_many(args, out):
    step = out / 'many-40.step'
    boxes = [([k * 30.0, 0, 0], [k * 30.0 + 20, 10 + k % 3, 5 + k % 4]) for k in range(40)]
    boxes_step(step, boxes)
    parts = read_parts(step)
    names = [f'p{k + 1:02d}' for k in range(40)]
    write_session(out, 'section-many', step, [dict(name=n, solid=k, tri=parts[k]['tri'], runs=parts[k]['runs']) for k, n in enumerate(names)])
    lo, hi = boxes[0]
    lo2, hi2 = boxes[1]
    steps = [dict(waitFor='p01', exact=True, settle=0.5),
             dict(label='p01', cut=dict(face=dict(name='p01', near=[(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]]))),
             dict(label='other', cut=dict(face=dict(name='p05', near=[120, 5, 5]))),
             dict(key='"'),                            # Page Down: the next part
             dict(waitFor='p02', exact=True, settle=0.5), dict(record='p02')]
    stand = StandIn(args.port, out / 'section-many')
    try:
        code, R, rep, notes = run_window(args, out, 'many', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    F.need(((rep.get('result') or {}).get('parts')) == 40, f"40 parts read ({(rep.get('result') or {}).get('parts')})")
    cut_on_face(F, 'part 1 of 40, its top face', R.get('p01'), 'plane', [0, 0, 1])
    st = R.get('other') or {}
    F.need('error' in st, f"a face of another part than the current one is refused: {st.get('error')!r}")
    r = R.get('p02') or {}
    sec = r.get('section') or {}
    pt = sec.get('point') or [1e9] * 3
    inside = all(lo2[k] - 0.5 <= pt[k] <= hi2[k] + 0.5 for k in range(3))
    F.need(r.get('part') == 'p02' and sec.get('on') and inside, f"after Page Down the cut is on part 2 and passes through it (point {pt})")
    return F.rows


def case_sizes(args, out):
    step = out / 'sizes.step'
    boxes = [([0, 0, 0], [3000, 2000, 1000]), ([0, 0, 0], [0.3, 0.2, 0.1])]
    boxes_step(step, boxes)
    parts = read_parts(step)
    write_session(out, 'section-sizes', step, [dict(name=n, solid=k, tri=parts[k]['tri'], runs=parts[k]['runs']) for k, n in enumerate(('huge', 'tiny'))])
    steps = []
    for name, (lo, hi), nxt in (('huge', boxes[0], True), ('tiny', boxes[1], False)):
        steps += [dict(waitFor=name, exact=True, settle=0.5),
                  dict(label=f'{name}-cut', cut=dict(face=dict(name=name, near=[(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]]))),
                  dict(record=f'{name}-laid'),
                  dict(drag={'from': 'knob', 'by': [0, 30], 'steps': 10}), dict(record=f'{name}-dragged')]
        if nxt:
            steps.append(dict(key='"'))
    stand = StandIn(args.port, out / 'section-sizes')
    try:
        code, R, rep, notes = run_window(args, out, 'sizes', stand, steps)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    for name, (lo, hi), _ in (('huge', boxes[0], True), ('tiny', boxes[1], False)):
        cut_on_face(F, f'the {name} part ({hi[0]} mm long), its top face', R.get(f'{name}-cut'), 'plane', [0, 0, 1])
        a, b = R.get(f'{name}-laid') or {}, R.get(f'{name}-dragged') or {}
        F.need((a.get('lines') or 0) > 0 and a.get('handle') is not None, f"{name}: outline ({a.get('lines')} segments) and handle shown")
        da, db = (a.get('section') or {}).get('depth'), (b.get('section') or {}).get('depth')
        F.need(finite(da, db) and da != db and (b.get('section') or {}).get('on'), f"{name}: a knob drag moved the cut (depth {da} -> {db})")
    return F.rows


def case_big(args, out):
    parts = read_parts(BIG)
    p = parts[0]
    n_tri = len(p['tri'])
    write_session(out, 'section-big', BIG, [dict(name='insert', solid=0, tri=p['tri'], runs=p['runs'])])
    steps = [dict(waitFor='insert', exact=True, settle=0), dict(label='laid', cut=dict(normal='z')), dict(record='laid')]
    stand = StandIn(args.port, out / 'section-big')
    try:
        code, R, rep, notes = run_window(args, out, 'big', stand, steps, extra=['--spin', '300', '--settle', '8', '--quit'], quit_test=False)   # --quit: leave after the spin
    finally:
        stand.stop()
    F = Facts()
    spin = rep.get('spin') or {}
    sec = rep.get('section') or {}
    work = spin.get('frame_work') or {}
    F.need(code == 0 and spin, f'the window turned 300 frames and quit (exit {code}, {notes.get("seconds")} s)')
    F.need(n_tri > 75000, f'the part has {n_tri} triangles')
    F.need(sec.get('spin_frames', 0) >= 300 and sec.get('spin_frames_cut_on') == sec.get('spin_frames'),
           f"every turned frame was drawn with the cut on ({sec.get('spin_frames_cut_on')} of {sec.get('spin_frames')})")
    F.need((R.get('laid') or {}).get('lines', 0) > 0, f"the cut's outline: {(R.get('laid') or {}).get('lines')} segments")
    F.need(finite(work.get('median_ms'), work.get('worst_ms')) and work['median_ms'] < 50 and work['worst_ms'] < 1000,
           f"frame work with the cut on: median {work.get('median_ms')} ms, 95th {work.get('p95_ms')}, worst {work.get('worst_ms')} "
           f"(ceilings 50 and 1000 ms); swap to swap median {(spin.get('frame_interval') or {}).get('median_ms')} ms")
    return F.rows


def case_space(args, out):
    parts = read_parts(HOUSING)
    p = parts[0]
    write_session(out, 'section-space', HOUSING, [dict(name='housing', solid=0, tri=p['tri'], runs=p['runs'])])
    def pk(kind, vals):
        b = [kind]
        for v in vals:
            b += list(struct.pack('<h', v))
        return b
    zero_t, zero_r = pk(1, (0, 0, 0)), pk(2, (0, 0, 0))
    axes = [('tx', 1, 0), ('ty', 1, 1), ('tz', 1, 2), ('rx', 2, 0), ('ry', 2, 1), ('rz', 2, 2)]
    steps = [dict(waitFor='housing', settle=0.5), dict(key='H'), dict(wait=0.3), dict(record='rest')]
    for name, kind, i in axes:
        vals = [0, 0, 0]
        vals[i] = 300
        steps += [dict(space=dict(data=pk(kind, vals), frames=15)), dict(space=dict(data=zero_t if kind == 1 else zero_r)),
                  dict(wait=0.6), dict(record=f'{name}+'), dict(wait=0.3), dict(record=f'{name}-still'), dict(key='H'), dict(wait=0.3)]
    steps += [dict(record='home'),
              dict(space=dict(data=[3, 1, 0, 0, 0], frames=5)), dict(wait=0.4), dict(record='button'),
              dict(space=dict(data=pk(2, (0, 0, 300)), frames=5, vendor=0x1234)), dict(wait=0.4), dict(record='vendor'),
              dict(space=dict(data=pk(2, (32767, 0, 0)), frames=90)), dict(space=dict(data=zero_r)), dict(wait=0.6), dict(record='max-up'),
              dict(space=dict(data=pk(2, (-32768, 0, 0)), frames=180)), dict(space=dict(data=zero_r)), dict(wait=0.6), dict(record='max-down'),
              dict(space=dict(data=pk(1, (-32768, 32767, -32768)), frames=10)), dict(space=dict(data=zero_t)), dict(wait=0.6), dict(record='max-slide'),
              dict(key='H'), dict(wait=0.3), dict(record='before-flood'),
              dict(space=dict(data=pk(2, (0, 0, 200)), frames=3, per_frame=1000)), dict(space=dict(data=zero_r)), dict(wait=0.6), dict(record='flood'),
              dict(key='H'), dict(wait=0.3), dict(record='before-min'),
              dict(minimize=dict(data=pk(2, (0, 0, 300)))),     # a report while minimized; restored by this script
              dict(wait=0.6), dict(record='after-min'),
              # a knob drag with the 3D mouse turning the view at the same time
              dict(key='H'), dict(wait=0.3), dict(key='S'), dict(click=dict(body='housing', near=[0, 0, 100])), dict(record='laid'),
              dict(space=dict(data=pk(2, (0, 0, 250)), frames=25, beside=True)),
              dict(drag={'from': 'knob', 'by': [0, -30], 'steps': 20}), dict(space=dict(data=zero_r)), dict(wait=0.6), dict(record='drag-space')]
    stand = StandIn(args.port, out / 'section-space')
    try:
        code, R, rep, notes = run_window(args, out, 'space', stand, steps, minimized_probe=3.0)
    finally:
        stand.stop()
    F = Facts()
    F.need(code == 0, f'the window ran its script and quit by itself (exit {code}, {notes.get("seconds")} s)')
    rest = (R.get('rest') or {}).get('view') or {}
    what = {}
    for name, kind, i in axes:
        v = (R.get(f'{name}+') or {}).get('view') or {}
        still = (R.get(f'{name}-still') or {}).get('view') or {}
        if not v:
            what[name] = 'no record'
            continue
        d = []
        if abs(v['yaw'] - rest['yaw']) > 1e-3:
            d.append(f"yaw {math.degrees(v['yaw'] - rest['yaw']):+.1f} deg")
        if abs(v['pitch'] - rest['pitch']) > 1e-3:
            d.append(f"pitch {math.degrees(v['pitch'] - rest['pitch']):+.1f} deg")
        if abs(v['mmHigh'] - rest['mmHigh']) > 1e-2:
            d.append(f"mm high {v['mmHigh'] - rest['mmHigh']:+.1f} ({'zoom out' if v['mmHigh'] > rest['mmHigh'] else 'zoom in'})")
        moved = [v['target'][k] - rest['target'][k] for k in range(3)]
        if max(abs(x) for x in moved) > 1e-2:
            d.append(f"target moves {[round(x, 1) for x in moved]} mm")
        what[name] = ', '.join(d) or 'nothing'
        F.need(v == still or not v, f"{name}+300: {what[name]}; at rest again after the zero report (two records 0.3 s apart agree)")
        up = v.get('up') or [0, 0, 0]
        F.need(up[2] > 0 and abs(v['pitch']) <= math.radians(89) + 1e-6, f"{name}: +Z stays up (up {up}), tilt within 89 deg")
    h = (R.get('home') or {}).get('view')
    F.need((R.get('button') or {}).get('view') == h, 'a button report moves nothing')
    F.need((R.get('vendor') or {}).get('space_events') == (R.get('button') or {}).get('space_events'),
           "another vendor's reports are not taken")
    for k, sign in (('max-up', 1), ('max-down', -1)):
        v = (R.get(k) or {}).get('view') or {}
        F.need(v and abs(v['pitch']) <= math.radians(89) + 1e-6 and finite(*v['from']), f"{k} (+/-32767 tilt for many frames): pitch {math.degrees(v.get('pitch', 0)):.2f} deg, within 89")
    v = (R.get('max-slide') or {}).get('view') or {}
    F.need(v and finite(*v['target'], v['mmHigh']) and v['mmHigh'] > 0, f"largest slide and zoom values: view finite ({v.get('mmHigh')} mm high)")
    a, b = R.get('before-flood') or {}, R.get('flood') or {}
    F.need(b.get('space_events', 0) - a.get('space_events', 0) == 3001 and finite(*(b.get('view') or {}).get('from', [math.nan])),
           f"a flood of 3,000 reports in 3 frames: all taken ({b.get('space_events', 0) - a.get('space_events', 0) - 1}), view finite, turned "
           f"{math.degrees((b.get('view') or {}).get('yaw', 0) - (a.get('view') or {}).get('yaw', 0)):+.1f} deg")
    mn = notes.get('minimized') or {}
    F.need(mn.get('cpu_s') is not None and mn['cpu_s'] < 0.5 * mn['seconds'],
           f"minimized for {mn.get('seconds')} s: the window used {mn.get('cpu_s')} s of CPU (ceiling half the time)")
    a, b = R.get('before-min') or {}, R.get('after-min') or {}
    F.need(b and a and b.get('view') == a.get('view') and b.get('space_events', 0) == a.get('space_events', 0) + 1,
           'a report sent while minimized is taken, and the view does not jump when the window is restored seconds later')
    r1, r2 = R.get('laid') or {}, R.get('drag-space') or {}
    s1, s2 = r1.get('section') or {}, r2.get('section') or {}
    F.need(s1.get('on') and s2.get('on') and finite(s2.get('depth')) and s2.get('depth') != s1.get('depth')
           and (r2.get('view') or {}).get('yaw') != (r1.get('view') or {}).get('yaw'),
           f"a knob drag while the 3D mouse turns the view: the cut moved (depth {s1.get('depth')} -> {s2.get('depth')}) and the view turned")
    print('      3D mouse axes, +300 for 15 frames from home (signs are a guess, README):')
    for name in what:
        print(f'        {name}: {what[name]}')
    return F.rows


CASES = dict(faces=case_faces, door=case_door, spout=case_spout, draft=case_draft, none=case_none, many=case_many, focus=case_focus,
             sizes=case_sizes, big=case_big, space=case_space)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'section-window'))
    ap.add_argument('--only', default=','.join(CASES))
    ap.add_argument('--size', default='1600x900')
    args = ap.parse_args()
    if args.port == 8765:
        sys.exit("8765 is the owner's own app; pick another port.")
    if port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; the window would join it. Pick a free port.')
    if not EXE.is_file():
        sys.exit(f'No {EXE.name}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for case in args.only.split(','):
        t0 = time.time()
        try:
            facts = CASES[case](args, out)
        except Exception as e:                     # a case that cannot even run is a failure, said plainly
            facts = [(f'the case ran ({type(e).__name__}: {e})', False)]
        bad = [w for w, ok in facts if not ok]
        failed += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'}  {case:<6} {len(facts) - len(bad)}/{len(facts)} facts hold ({time.time() - t0:.0f} s)")
        for w, ok in facts:
            print(f"      {'ok ' if ok else 'NO '} {w}")
    print(f'records and reports in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
