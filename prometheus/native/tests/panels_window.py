"""Hand-made results shown to Prometheus.exe, to try how it reads and draws them (round 4, tester `panels`).

    python -B prometheus/native/tests/panels_window.py --port 8823 [--out FOLDER] [--only one,nine,...] [--list]

In the pattern of `draft_window.py`: each case writes a session folder by hand and serves it with a small stand-in
for the tool server (GET /tools, /bridge/next, /result/<file>; POST /bridge/*). The window joins it, draws, and the
facts are read from what it reports: its `--report` file, its answers to `state` calls handed to it as bridge jobs,
its `--section-test` record, its exit code. Nothing here depends on how fast the machine is: the stand-in waits for
the window to say it has shown a result (`/bridge/done {"shown": version}`) before it asks anything, and every
ceiling is many times the time measured.

Cases (one window each, or one per size):

    one          one part, two pieces, three scored lumps with ways, Ways on: the list, the bar, the timeline
    nine         the demo assembly's nine parts, read from prometheus/demo/assembly.step (exact faces)
    many-<size>  40 parts with long and non-ASCII names; the current one has 200 pieces and 60 lumps.
                 Sizes 640x400, 900x1600, 3840x1000: every name drawn in the parts bar and the part switcher is
                 whole UTF-8 (a cut name ends in one ellipsis), every row and marker is there
    states       one window, results replaced while it is up: draft, checking, checked, No proved build, stale,
                 no parts, a part with no build, a build with no lumps, then hand-broken mold.json files (wrong
                 types, a missing field, NaN, cut short) and a good one again; a `state` call after each
    meshes       a mesh missing (404), empty (0 bytes), corrupt, and a lump whose STL has no triangles, on a part
                 far from the origin: the problems are named and the home view frames the part, not the origin
    sizes        a 2 m part and a 0.1 mm part: the home view frames each
    press        a press on a timeline marker held while a newer result with no lumps replaces the old one, then
                 let go (a stale marker index): the window must not crash
    names        a lump note with non-ASCII text longer than the issue row's 44 bytes: the row's words stay whole

The settings file beside the exe (`build\\prometheus-panels.json`) is set to the defaults for each case and put
back as it was at the end. Exit 0 only when every fact of every case run holds.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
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
SETTINGS = NATIVE / 'build' / 'prometheus-panels.json'
LOG = NATIVE / 'build' / 'prometheus-native.log'
DEFAULTS = dict(labels=True, issues=True, ways=False, all_parts=False, bar_open=True, words=False, name='')
ELLIPSIS = '\u2026'


# ------------------------------------------------------------------------------------------------ geometry
def box(lo, hi):
    """A closed box, outward triangles."""
    c = [[hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]] for i in range(8)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def stl_bytes(tri):
    out = [b'\0' * 80, struct.pack('<I', len(tri))]
    for a, b, c in tri:
        out.append(struct.pack('<12fH', 0, 0, 0, *a, *b, *c, 0))
    return b''.join(out)


def put(folder, rel, data):
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else stl_bytes(data))
    return rel


def cube_at(at, side):
    h = side / 2
    return box([at[0] - h, at[1] - h, at[2] - h], [at[0] + h, at[1] + h, at[2] + h])


def built_part(folder, name, key, at=(0, 0, 0), size=40.0, pieces=2, lumps=3, scored=True, ways=True, note=None):
    """A built part's mold.json entry and its file_parts row, meshes written under `folder`. Lumps sit on a line."""
    x, y, z = at
    s = size
    body = put(folder, f'bodies/{key}.stl', box([x, y, z], [x + s, y + s, z + s / 2]))
    ps = []
    for i in range(pieces):
        if i == 0:
            ps.append(dict(name='cavity', role='cavity', by='pull', moves=[dict(dir=[0, 0, 1], mm=s)],
                           mesh=put(folder, f'builds/{key}/cavity.stl', box([x - 5, y - 5, z + s / 2], [x + s + 5, y + s + 5, z + s]))))
        elif i == 1:
            ps.append(dict(name='core', role='core', by='pull', moves=[dict(dir=[0, 0, -1], mm=s)],
                           mesh=put(folder, f'builds/{key}/core.stl', box([x - 5, y - 5, z - s / 2], [x + s + 5, y + s + 5, z]))))
        else:
            k = i - 1
            ang = 2 * math.pi * k / max(1, pieces - 2)
            d = [round(math.cos(ang), 6), round(math.sin(ang), 6), 0]
            c = [x + s / 2 + d[0] * s * 0.7, y + s / 2 + d[1] * s * 0.7, z + s / 4]
            ps.append(dict(name=f'slider-{k}', role='slider', by=f'decision {k}', step=1 + k // 4,
                           moves=[dict(dir=d, mm=10)], mesh=put(folder, f'builds/{key}/slider-{k}.stl', cube_at(c, 3))))
    cs = []
    for k in range(lumps):
        a = [x + 2 + (k % 10) * s / 10, y + 2 + (k // 10) * 2.0, z + s / 4]
        w = [dict(kind='slider', goes='+X', dir=[1, 0, 0], whole=True, frees_mm3=8.0, step_mm=4.0)] if ways else []
        sc = dict(value=82 - k % 70, band='plain' if 82 - k % 70 >= 80 else 'moderate',
                  because=[dict(fact='frees', value=1.0, text='One slider frees all of it.')]) if scored else None
        lump = dict(name=f'caught-{k + 1}', note=note or 'held above and below along the pull', at=a, mm3=8.0,
                    mesh=put(folder, f'builds/{key}/caught-{k + 1}.stl', cube_at(a, 1.5)), ways=w)
        if sc:
            lump['score'] = sc
        cs.append(lump)
    entry = dict(name=name, pull=[0, 0, 1], part=body, pieces=ps, caught=cs)
    if scored and cs:
        entry['score'] = dict(value=min(c['score']['value'] for c in cs), band='moderate')
    row = dict(name=name, mesh=body, built=True, pull=[0, 0, 1], faces=[])
    return entry, row


def mold(session, parts, rows, current, said='Written by hand for the window test.'):
    return dict(format='prometheus-mold-3', engine='prometheus', session=session, file='hand-made.step',
                current=current, said=said, parts=parts, file_parts=rows)


# ------------------------------------------------------------------------------------------------ the stand-in
class StandIn:
    """Serves one session folder and whichever mold.json is published; hands out bridge jobs; keeps what comes back."""

    def __init__(self, port, folder):
        self.folder, self.lock = folder, threading.Lock()
        self.version, self.mold = 'none', b''
        self.jobs, self.answers, self.shown, self.posts, self.haves = [], {}, [], [], []
        self.n = 0
        me = self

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
                    t0 = time.time()
                    while True:
                        with me.lock:
                            me.haves.append(have)
                            msg = dict(version=me.version)
                            if have == me.version and me.jobs:
                                msg['job'] = me.jobs.pop(0)
                            if have != me.version or 'job' in msg or time.time() - t0 > 0.3:
                                break
                        time.sleep(0.02)
                    return self.send(200, json.dumps(msg).encode())
                if u.path == '/result/mold.json':
                    with me.lock:
                        body = me.mold
                    return self.send(200, body) if body else self.send(404, b'{}')
                if u.path.startswith('/result/'):
                    target = (me.folder / unquote(u.path[len('/result/'):])).resolve()
                    if me.folder.resolve() in target.parents and target.is_file():
                        return self.send(200, target.read_bytes(), 'application/octet-stream')
                return self.send(404, b'{}')

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(n)
                try:
                    body = json.loads(raw or b'null')
                except ValueError:
                    body = None
                with me.lock:
                    me.posts.append(dict(path=urlparse(self.path).path, body=body, at=time.time()))
                    if isinstance(body, dict) and 'shown' in body:
                        me.shown.append((body['shown'], time.time()))
                    elif isinstance(body, dict) and 'n' in body:
                        me.answers[body['n']] = body
                self.send(200, b'{}')

        class Server(ThreadingHTTPServer):
            allow_reuse_address = False
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass

        self.server = Server(('127.0.0.1', port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, doc, version):
        """`doc` a dict (dumped) or bytes (served as they are: for broken files)."""
        body = doc if isinstance(doc, bytes) else json.dumps(doc, indent=1).encode('utf-8')
        with self.lock:
            self.mold, self.version = body, version

    def ask(self, call, args=None):
        with self.lock:
            self.n += 1
            self.jobs.append(dict(n=self.n, call=call, args=args or {}))
            return self.n

    def wait(self, what, timeout):
        t0 = time.time()
        while time.time() - t0 < timeout:
            with self.lock:
                got = what()
            if got:
                return got
            time.sleep(0.05)
        return None

    def wait_shown(self, version, timeout=60):
        return self.wait(lambda: next((t for v, t in self.shown if v == version), None), timeout)

    def wait_have(self, version, timeout=60):
        return self.wait(lambda: version in self.haves, timeout)

    def state(self, timeout=60):
        n = self.ask('state')
        a = self.wait(lambda: self.answers.get(n), timeout)
        return (a or {}).get('result')

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def port_taken(port):
    import socket
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(('127.0.0.1', port)) == 0


# ------------------------------------------------------------------------------------------------ the window
user32 = ctypes.windll.user32


def windows_of(pid):
    """The process's own Prometheus windows (class PrometheusWindow)."""
    found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, name, 64)
        if p.value == pid and name.value == 'PrometheusWindow':
            found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return found


def close(proc, timeout=30):
    """WM_CLOSE to the window's own windows (its normal way out), then wait; killed by its id if it does not go."""
    if proc.poll() is None:
        for h in windows_of(proc.pid):
            user32.PostMessageW(h, 0x0010, 0, 0)
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(10)
    return proc.returncode


def start(args, out, size, extra=(), scale=None):
    env = dict(os.environ)
    env.pop('PROMETHEUS_UI_SCALE', None)
    if scale:
        env['PROMETHEUS_UI_SCALE'] = str(scale)
    SETTINGS.write_text(json.dumps(DEFAULTS), encoding='utf-8')
    cmd = [str(EXE), '--port', str(args.port), '--home', str(out), '--size', size] + list(extra)
    return subprocess.Popen(cmd, env=env)


def log_tail(since, pid):
    """This window's own log lines (each carries its process id) written after `since` bytes: a crash is said there."""
    try:
        data = LOG.read_bytes()[since:]
    except OSError:
        return ''
    return '\n'.join(l for l in data.decode('utf-8', 'replace').splitlines() if f'[{pid}]' in l)


def log_size():
    try:
        return LOG.stat().st_size
    except OSError:
        return 0


def whole_utf8(s):
    """A string read back from the window's JSON: no replacement character (an invalid byte sequence was drawn)."""
    return isinstance(s, str) and '\ufffd' not in s


# ------------------------------------------------------------------------------------------------ cases
class Case:
    def __init__(self, name):
        self.name, self.facts = name, []

    def need(self, ok, words):
        self.facts.append((words, bool(ok)))
        return bool(ok)


def run_report_case(args, out, name, session, doc, size='1600x900', extra=(), scale=None, settle=2):
    """One window, --shot --report --quit: returns (exit code, report, seconds, log)."""
    folder = out / session
    srv = StandIn(args.port, folder)
    srv.publish(doc, f'{name}-{int(time.time())}')
    shot, report = out / f'{name}.png', out / f'{name}.json'
    for f in (shot, report):
        f.unlink(missing_ok=True)
    t0, mark = time.time(), log_size()
    proc = start(args, out, size, ['--shot', str(shot), '--report', str(report), '--settle', str(settle), '--quit', '--timeout', '120']
                 + list(extra), scale)
    try:
        proc.wait(180)
    except subprocess.TimeoutExpired:
        pass
    finally:
        code = close(proc)
        srv.stop()
    try:
        rep = json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {}
    except ValueError:
        rep = {}                                 # an empty or broken report: the window failed writing it
    return code, rep, time.time() - t0, log_tail(mark, proc.pid)


def session_json(folder, step=None, parts=()):
    doc = dict(format='prometheus-session-2', parts=[dict(name=n, solid=i) for i, n in enumerate(parts)], decisions=[])
    if step:
        doc['file'] = str(step)
    (folder / 'session.json').write_text(json.dumps(doc, indent=1), encoding='utf-8')


def case_one(args, out):
    c = Case('one')
    session = 'pw-one'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    e, r = built_part(folder, 'box', 'box', lumps=3)
    code, rep, secs, log = run_report_case(args, out, 'one', session, mold(session, [e], [r], 'box'),
                                           extra=['--test', 'caught.ways=1'])
    c.need(code == 0 and rep, f'the window ran and quit (exit {code}, {secs:.1f} s)')
    res = rep.get('result') or {}
    c.need(res.get('parts') == 1 and res.get('pieces') == 2 and res.get('lumps') == 3,
           f"read 1 part, 2 pieces, 3 lumps ({res.get('parts')}, {res.get('pieces')}, {res.get('lumps')})")
    pan = rep.get('panels') or {}
    iss = pan.get('issues') or {}
    c.need([x.get('n') for x in iss.get('rows') or []] == [1, 2, 3], f"issue rows numbered 1 to 3 ({[x.get('n') for x in iss.get('rows') or []]})")
    c.need(iss.get('title', '').startswith('3 caught'), f"the list's title {iss.get('title')!r}")
    c.need(iss.get('says') == 'lowest 80', f"the list says {iss.get('says')!r} (lowest of 82, 81, 80)")
    c.need(pan.get('parts') == ['box'], f"the parts bar's rows {pan.get('parts')}")
    c.need(pan.get('switcher') is None, 'no part switcher for one part')
    c.need(pan.get('status_line') == '', f"no status line ({pan.get('status_line')!r})")
    c.need('crashed' not in log and 'nobody caught' not in log, 'no crash in the log')
    return c


def case_nine(args, out):
    c = Case('nine')
    step = REPO / 'prometheus' / 'demo' / 'assembly.step'
    names = [p['name'] for p in json.loads((REPO / 'prometheus' / 'demo' / 'assembly.json').read_text(encoding='utf-8'))['parts']]
    session = 'pw-nine'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder, step, names)
    sys.path.insert(0, str(REPO))
    from prometheus.engine import cad
    solids = cad.solids_in(str(step))
    parts, rows = [], []
    for i, n in enumerate(names):
        counts = []
        tri = cad.triangles(solids[i], 0.05, counts)
        put(folder, f'bodies/nine-{i}.stl', [[list(map(float, v)) for v in t] for t in tri])
        rows.append(dict(name=n, mesh=f'bodies/nine-{i}.stl', built=False, pull=None, faces=[]))
    # SkewBody:1 built with two lumps, the others not built
    e, r = built_part(folder, 'SkewBody:1', 'skew', at=(0, 0, 0), lumps=2)
    e['part'] = rows[2]['mesh']
    parts.append(e)
    rows[2].update(built=True, pull=[0, 0, 1])
    code, rep, secs, log = run_report_case(args, out, 'nine', session, mold(session, parts, rows, 'SkewBody:1'))
    c.need(code == 0 and rep, f'the window ran and quit (exit {code}, {secs:.1f} s)')
    res = rep.get('result') or {}
    c.need(res.get('parts') == 9, f"9 parts read ({res.get('parts')})")
    c.need(res.get('exact_parts') == 9, f"all 9 parts drawn from the STEP file's exact solids ({res.get('exact_parts')})")
    c.need(res.get('current') == 'SkewBody:1', f"current part {res.get('current')!r}")
    pan = rep.get('panels') or {}
    c.need(pan.get('parts') == names, f"the parts bar names all nine as they are ({pan.get('parts')})")
    c.need(pan.get('switcher') == 'SkewBody:1', f"the switcher names the current part ({pan.get('switcher')!r})")
    c.need(len((pan.get('issues') or {}).get('rows') or []) == 2, 'the current part lists its 2 lumps')
    c.need('crashed' not in log and 'nobody caught' not in log, 'no crash in the log')
    return c


LONG_NAMES = [
    'Gehäuseoberteil_Rückwand_Variante_Größe_XL_mit_Schnapphaken_und_Lüftungsschlitzen:1',
    'ハウジング上部カバー_スナップフィット付き_試作品第三版:1',
    'Boîtier_inférieur_côté_gauche_révision_été_numéro_deux:1',
    'Корпус_нижний_левый_вариант_для_испытаний:1',
    'A' * 120 + ':1',
    'Ωmega-ring ±0.05 µm ✓ (déjà vu) — long name with symbols:1',
]


def many_names():
    names = []
    for i in range(40):
        base = LONG_NAMES[i % len(LONG_NAMES)]
        names.append(f'{i + 1:02d} {base}')
    return names


def case_many(args, out, size, scale=None):
    c = Case(f'many-{size}')
    session = 'pw-many'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    names = many_names()
    parts, rows = [], []
    for i, n in enumerate(names):
        if i == 1:      # the current one: 200 pieces, 60 lumps
            e, r = built_part(folder, n, f'many-{i}', at=(0, 0, 0), size=80, pieces=200, lumps=60)
        else:
            e, r = built_part(folder, n, f'many-{i}', at=(i * 100, 0, 0), size=30, pieces=2, lumps=i % 3)
        parts.append(e)
        rows.append(r)
    code, rep, secs, log = run_report_case(args, out, c.name, session, mold(session, parts, rows, names[1]), size=size, scale=scale)
    c.need(code == 0 and rep, f'the window ran and quit (exit {code}, {secs:.1f} s)')
    res = rep.get('result') or {}
    c.need(res.get('parts') == 40, f"40 parts read ({res.get('parts')})")
    pan = rep.get('panels') or {}
    drawn = pan.get('parts')
    if drawn is None:
        c.need(True, 'the parts bar starts closed in this narrow window (app.js); no rows to read')
    else:
        c.need(len(drawn) == 40, f'40 rows in the parts bar ({len(drawn)})')
        bad = [d for d in drawn if not whole_utf8(d)]
        c.need(not bad, f'every drawn name is whole UTF-8 ({len(bad)} broken, e.g. {bad[:1]!r})')
        wrong = [d for d, n in zip(drawn, names) if d != n and not (d.endswith(ELLIPSIS) and n.startswith(d[:-1]))]
        c.need(not wrong, f'each row is the name, or its start and one ellipsis ({len(wrong)} not, e.g. {wrong[:1]!r})')
    sw = pan.get('switcher')
    c.need(whole_utf8(sw) and (sw == names[1] or (sw.endswith(ELLIPSIS) and names[1].startswith(sw[:-1]))),
           f'the switcher names the current part, whole UTF-8 ({sw!r})')
    iss = pan.get('issues') or {}
    c.need(len(iss.get('rows') or []) == 60, f"60 issue rows ({len(iss.get('rows') or [])})")
    c.need(res.get('pieces') == 200 + 39 * 2 and res.get('lumps') == 60 + sum(i % 3 for i in range(40) if i != 1),
           f"pieces {res.get('pieces')}, lumps {res.get('lumps')} read")
    c.need(not rep.get('problems'), f"no problems ({rep.get('problems')})")
    c.need('crashed' not in log and 'nobody caught' not in log, 'no crash in the log')
    return c


def case_states(args, out):
    """One window; each result replaced by the next while it is up; a state call after each."""
    c = Case('states')
    session = 'pw-states'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    e, r = built_part(folder, 'lid', 'lid', lumps=2)
    body = r['mesh']
    draft_lumps = [dict(n=k + 1, name='snap ledge', feature='snap ledge, 10 mm wide', at=[5 + 8 * k, 5, 10], mm3=30.0,
                        action=dict(kind='slider', dir=[1, 0, 0], frees=1.0)) for k in range(3)]
    def draft(status):
        return dict(status=status, pull=[0, 0, 1], lumps=json.loads(json.dumps(draft_lumps)))
    bare = dict(name='lid', mesh=body, built=False, pull=None, faces=[])
    steps = []
    steps.append(('draft', mold(session, [], [dict(bare, draft=draft('draft'))], 'lid'),
                  dict(caught=0, draft_shown=True, draft_lumps=3)))
    steps.append(('checking', mold(session, [], [dict(bare, pull=[0, 0, 1], draft=draft('draft'),
                                                      checking=dict(words='the halves are not proved yet', stage='halves'))], 'lid'),
                  dict(caught=0, draft_shown=True, checking=True)))
    steps.append(('checked', mold(session, [e], [dict(r, draft=draft('checked'))], 'lid'), dict(caught=2, draft_shown=False)))
    steps.append(('stopped', mold(session, [], [dict(bare, pull=[0, 0, 1], draft=draft('stale'),
                                                     checking=dict(words='the exact build stopped at the 120 s ceiling', stage='stopped'))], 'lid'),
                  dict(caught=0, draft_shown=False, checking=True)))
    steps.append(('stale', mold(session, [], [dict(bare, pull=[0, 0, 1], draft=draft('stale'))], 'lid'), dict(caught=0, draft_shown=False)))
    steps.append(('no-parts', mold(session, [], [], ''), dict(parts=0)))
    steps.append(('no-build', mold(session, [], [bare], 'lid'), dict(caught=0)))
    e0, r0 = built_part(folder, 'lid', 'lid0', lumps=0)
    steps.append(('no-lumps', mold(session, [e0], [r0], 'lid'), dict(caught=0, pieces=2)))
    steps.append(('checked-again', mold(session, [e], [r], 'lid'), dict(caught=2)))
    # broken files: the window keeps going and still answers; what it shows then is read and written down
    broken = []
    def variant(label, fn):
        d = json.loads(json.dumps(mold(session, [e], [r], 'lid')))
        fn(d)
        broken.append((label, d))
    variant('mm3 null', lambda d: d['parts'][0]['caught'][0].__setitem__('mm3', None))
    variant('ways not objects', lambda d: d['parts'][0]['caught'][0].__setitem__('ways', ['slider +X', 3]))
    variant('frees_mm3 null', lambda d: d['parts'][0]['caught'][0]['ways'][0].__setitem__('frees_mm3', None))
    variant('kind a number', lambda d: d['parts'][0]['caught'][0]['ways'][0].__setitem__('kind', 7))
    variant('because not objects', lambda d: d['parts'][0]['caught'][0]['score'].__setitem__('because', ['frees', None]))
    variant('score a string', lambda d: d['parts'][0]['caught'][0].__setitem__('score', 'high'))
    variant('pull missing', lambda d: d['parts'][0].pop('pull'))
    variant('pieces not a list', lambda d: d['parts'][0].__setitem__('pieces', {'cavity': 1}))
    variant('name a number', lambda d: d['file_parts'][0].__setitem__('name', 12))
    variant('faces strings', lambda d: d['file_parts'][0].__setitem__('faces', [['a', 'b']]))
    variant('parts an object', lambda d: d.__setitem__('parts', {'lid': 1}))
    variant('whole document a list', lambda d: d.clear())
    for label, d in broken:
        steps.append((label, d if d else [], None))
    good = json.dumps(mold(session, [e], [r], 'lid'), indent=1).encode()
    steps.append(('NaN', good.replace(b'"mm3": 8.0', b'"mm3": NaN', 1), None))
    steps.append(('cut short', good[:len(good) // 2], None))
    steps.append(('empty file', b'', None))
    steps.append(('good again', mold(session, [e], [r], 'lid', said='The good one again.'), dict(caught=2)))

    srv = StandIn(args.port, folder)
    mark = log_size()
    srv.publish(steps[0][1], 'v0')
    proc = start(args, out, '1400x800', ['--test', 'caught.ways=1'])
    rows = []
    try:
        for k, (label, doc, want) in enumerate(steps):
            v = f'v{k}'
            if k:
                srv.publish(doc if isinstance(doc, (dict, bytes)) else json.dumps(doc).encode(), v)
            if proc.poll() is not None:
                c.need(False, f'{label}: the window is gone (exit {proc.returncode})')
                break
            if want is not None:
                ok = srv.wait_shown(v, 90)
                if not c.need(ok, f'{label}: shown'):
                    continue
            else:
                srv.wait_have(v, 90)
            st = srv.state(60)
            alive = proc.poll() is None and st is not None
            row = dict(step=label, alive=alive)
            if not c.need(alive, f'{label}: the window is up and answers state'):
                rows.append(row)
                break
            parts = st.get('parts') or []
            p = next((q for q in parts if q.get('name') == st.get('part')), None)
            row.update(version=st.get('version'), parts=len(parts), part=st.get('part'),
                       caught=len((p or {}).get('caught') or []), pieces=len((p or {}).get('pieces') or []),
                       draft=(p or {}).get('draft'), checking=(p or {}).get('checking'))
            rows.append(row)
            if want is None:
                continue
            c.need(st.get('version') == v, f"{label}: the state is of this result ({st.get('version')})")
            if 'parts' in want:
                c.need(len(parts) == want['parts'], f"{label}: {len(parts)} parts")
            if 'caught' in want:
                c.need(row['caught'] == want['caught'], f"{label}: {row['caught']} caught lumps listed (want {want['caught']})")
            if 'pieces' in want:
                c.need(row['pieces'] == want['pieces'], f"{label}: {row['pieces']} pieces")
            if 'draft_shown' in want:
                shown = bool((row['draft'] or {}).get('shown'))
                c.need(shown == want['draft_shown'], f"{label}: draft drawn {shown}")
            if 'draft_lumps' in want:
                c.need(len((row['draft'] or {}).get('lumps') or []) == want['draft_lumps'], f'{label}: draft lumps listed')
            if want.get('checking'):
                c.need(bool(row['checking']), f"{label}: the part is checking ({row['checking']!r})")
    finally:
        code = close(proc)
        srv.stop()
    log = log_tail(mark, proc.pid)
    (out / 'states-rows.json').write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding='utf-8')
    c.need(code == 0, f'the window left normally when closed (exit {code})')
    c.need('crashed' not in log and 'nobody caught' not in log, 'no crash in the log' + (f": {[l for l in log.splitlines() if 'crash' in l or 'nobody' in l][:2]}" if 'crash' in log or 'nobody' in log else ''))
    c.rows = rows
    return c


def case_meshes(args, out):
    c = Case('meshes')
    session = 'pw-meshes'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    at = (1000.0, 1000.0, 1000.0)
    e, r = built_part(folder, 'far', 'far', at=at, size=20, lumps=4)
    put(folder, 'builds/far/empty.stl', b'')
    put(folder, 'builds/far/corrupt.stl', b'solid not binary\n' + os.urandom(60))
    put(folder, 'builds/far/none.stl', [])
    e['caught'][0]['mesh'] = 'builds/far/missing.stl'
    e['caught'][1]['mesh'] = 'builds/far/empty.stl'
    e['caught'][2]['mesh'] = 'builds/far/corrupt.stl'
    e['caught'][3]['mesh'] = 'builds/far/none.stl'
    code, rep, secs, log = run_report_case(args, out, 'meshes', session, mold(session, [e], [r], 'far'))
    c.need(code == 0 and rep, f'the window ran and quit (exit {code}, {secs:.1f} s)')
    probs = (rep.get('result') or {}).get('problems') or []
    c.need(any('missing.stl' in p for p in probs), 'the missing mesh is named')
    c.need(any('empty.stl' in p for p in probs) and any('corrupt.stl' in p for p in probs), f'the empty and corrupt meshes are named ({probs})')
    c.need(len(((rep.get('panels') or {}).get('issues') or {}).get('rows') or []) == 4, 'all 4 lumps stay in the issue list')
    c.need('crashed' not in log and 'nobody caught' not in log, 'no crash in the log')
    return c


def view_of(args, out, name, session, doc, size='1200x800'):
    """The camera after the first result (a state call), in a window that is then closed."""
    folder = out / session
    srv = StandIn(args.port, folder)
    srv.publish(doc, f'{name}-1')
    mark = log_size()
    proc = start(args, out, size)
    try:
        ok = srv.wait_shown(f'{name}-1', 90)
        st = srv.state(60) if ok else None
    finally:
        code = close(proc)
        srv.stop()
    return code, st, log_tail(mark, proc.pid)


def case_frames(args, out):
    """The home view frames the part: a far part with a lump whose STL has no triangles, a 2 m part, a 0.1 mm part."""
    c = Case('frames')
    tries = []
    # a part 1 m away from the origin whose last lump's STL holds no triangles
    session = 'pw-far'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    e, r = built_part(folder, 'far', 'far', at=(1000.0, 1000.0, 1000.0), size=20, lumps=2)
    e['caught'][1]['mesh'] = put(folder, 'builds/far/none.stl', [])
    tries.append(('far, a lump with no triangles', session, mold(session, [e], [r], 'far'), [1010, 1010, 1005], 20 * 1.5))
    for label, key, size in (('2 m', 'huge', 2000.0), ('0.1 mm', 'tiny', 0.1)):
        session = f'pw-{key}'
        folder = out / session
        folder.mkdir(parents=True, exist_ok=True)
        session_json(folder)
        e, r = built_part(folder, key, key, at=(0, 0, 0), size=size, pieces=2, lumps=1)
        e['caught'][0]['at'] = [size / 2, size / 2, size / 4]
        e['caught'][0]['mesh'] = put(folder, f'builds/{key}/lump.stl', cube_at([size / 2, size / 2, size / 4], size / 20))
        tries.append((label, session, mold(session, [e], [r], key), [size / 2, size / 2, size / 2], size * 1.5))
    for label, session, doc, centre, extent in tries:
        code, st, log = view_of(args, out, session, session, doc)
        if not c.need(st is not None and code == 0, f'{label}: the window answered and left (exit {code})'):
            continue
        v = st.get('view') or {}
        tgt, high = v.get('target') or [0, 0, 0], v.get('mmHigh') or 0
        off = math.dist(tgt, centre)
        c.need(off < extent, f'{label}: the view turns about the part (target {tgt}, {off:.4g} mm from its middle; within {extent:.3g})')
        c.need(extent / 20 < high < extent * 8, f'{label}: the view is {high} mm high for a mold about {extent / 1.5:.3g} mm across')
        c.need('crashed' not in log and 'nobody caught' not in log, f'{label}: no crash in the log')
    return c


def case_press(args, out):
    """Press on issue 1's timeline marker, a newer result with no lumps lands, then let go (section-test steps)."""
    c = Case('press')
    session = 'pw-press'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    e, r = built_part(folder, 'press', 'press', pieces=0, lumps=3, scored=True)
    e0 = dict(e, caught=[])
    e0.pop('score', None)
    W, H = 1200, 700
    # with the panels at scale 1: the timeline starts at 8 + 130 px; no pieces, so lump k's marker centre is
    # at x = 138 + 8 + 24 k + 10, y = H - 46 + 23
    x, y = 138 + 8 + 10, H - 23
    test = dict(out=str(out / 'press-test.json'), quit=True, steps=[
        dict(waitFor='press', settle=1.0), dict(record='before'),
        dict(drag={'from': [x, y], 'by': [0.5, 0], 'steps': 300}),
        dict(wait=0.5), dict(record='after')])
    tf = out / 'press-steps.json'
    tf.write_text(json.dumps(test, indent=1), encoding='utf-8')
    Path(test['out']).unlink(missing_ok=True)
    srv = StandIn(args.port, folder)
    srv.publish(mold(session, [e], [r], 'press'), 'p1')
    mark = log_size()
    proc = start(args, out, f'{W}x{H}', ['--section-test', str(tf)], scale=1)
    swapped_at = None
    try:
        before = None
        t0 = time.time()
        while time.time() - t0 < 120 and proc.poll() is None:
            try:
                rec = json.loads(Path(test['out']).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                rec = {}
            if 'before' in rec:
                before = time.time()
                break
            time.sleep(0.1)
        if c.need(before, 'the scripted test reached its press'):
            time.sleep(2.0)                      # the press is down (the drag holds it for 300 frames)
            srv.publish(mold(session, [e0], [r], 'press'), 'p2')
            swapped_at = srv.wait_shown('p2', 60)
            c.need(swapped_at, 'the newer result (no lumps) was shown while the button was held')
        try:
            proc.wait(120)
        except subprocess.TimeoutExpired:
            pass
    finally:
        code = close(proc)
        srv.stop()
    log = log_tail(mark, proc.pid)
    try:
        rec = json.loads(Path(test['out']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        rec = {}
    c.need(code == 0, f'the window left normally (exit {code})')
    c.need(rec.get('done') and 'after' in rec, 'the scripted test ran to its end')
    crash = [l for l in log.splitlines() if 'crashed' in l or 'nobody caught' in l]
    c.need(not crash, f'no crash in the log {crash[:1]}')
    c.need(not rec.get('cursor-not-over-window'), f"the cursor stayed over the window ({rec.get('cursor-not-over-window', 0)} moves elsewhere)")
    return c


def case_names(args, out):
    """A lump note with non-ASCII text past the row's 44-byte cut: the row's words stay whole UTF-8."""
    c = Case('names')
    session = 'pw-names'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    session_json(folder)
    note = 'held between the rib\u2019s inner wall and the boss \u2014 caught on both sides'
    e, r = built_part(folder, 'Gehäuse', 'names', pieces=2, lumps=2, scored=False, ways=False, note=note)
    code, rep, secs, log = run_report_case(args, out, 'names', session, mold(session, [e], [r], 'Gehäuse'))
    c.need(code == 0 and rep, f'the window ran and quit with its report (exit {code}, {secs:.1f} s)')
    rows = ((rep.get('panels') or {}).get('issues') or {}).get('rows') or []
    words = [x.get('words') for x in rows]
    c.need(len(rows) == 2, f'2 rows ({len(rows)})')
    c.need(all(whole_utf8(w) for w in words), f'each row\'s words are whole UTF-8 ({words})')
    crash = [l for l in log.splitlines() if 'crashed' in l or 'nobody caught' in l]
    c.need(not crash, f'no crash in the log {crash[:1]}')
    return c


CASES = {
    'one': case_one,
    'nine': case_nine,
    'many-640x400': lambda a, o: case_many(a, o, '640x400'),
    'many-900x1600': lambda a, o: case_many(a, o, '900x1600'),
    'many-3840x1000': lambda a, o: case_many(a, o, '3840x1000'),
    'states': case_states,
    'meshes': case_meshes,
    'frames': case_frames,
    'press': case_press,
    'names': case_names,
}


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'panels-window'))
    ap.add_argument('--only', default=','.join(CASES))
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()
    if args.list:
        print('\n'.join(CASES))
        return
    if args.port == 8765:
        sys.exit("8765 is the owner's own app; pick another port.")
    if port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; the window would join it. Pick a free port.')
    if not EXE.is_file():
        sys.exit(f'No {EXE.name}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    kept = SETTINGS.read_bytes() if SETTINGS.is_file() else None
    failed, results = 0, []
    try:
        for name in args.only.split(','):
            t0 = time.time()
            case = CASES[name](args, out)
            bad = [w for w, ok in case.facts if not ok]
            failed += bool(bad) or not case.facts
            results.append(dict(case=name, seconds=round(time.time() - t0, 1), facts=[dict(fact=w, held=ok) for w, ok in case.facts]))
            print(f"{'PASS' if not bad and case.facts else 'FAIL'}  {name:<16} {len(case.facts) - len(bad)}/{len(case.facts)} facts hold  ({time.time() - t0:.1f} s)")
            for w, ok in case.facts:
                print(f"      {'ok ' if ok else 'NO '} {w}")
    finally:
        if kept is None:
            SETTINGS.unlink(missing_ok=True)
        else:
            SETTINGS.write_bytes(kept)
    (out / 'panels-window.json').write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'pictures, reports and records in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
