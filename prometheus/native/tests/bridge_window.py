"""The window's link to the tool server, tried the ways it can fail (round 4, job t-bridge, 18 December 2026).

    python -B prometheus\\native\\tests\\bridge_window.py --port 8819 --out FOLDER [--only a,b] [--runs N] [--exe PATH]

Every case runs build\\Prometheus.exe on --port against a stand-in for the tool server, a process of its own (this
same file with --serve), whose bad behaviours are switched on per case, or against the real app for the two-window
case. The cases where the window starts the server itself copy the exe into a fake repository folder in the
temporary folder (a name with a space and non-ASCII letters), whose prometheus\\app.py is the stand-in: so no
Python found, a server that dies at start, one that never answers, the window closing or being killed while it
starts can all be made to happen. Facts are read from the window's --report, its exit code, what the stand-in saw
(a log of every request and post), and the process table. Nothing depends on the machine's speed beyond generous
ceilings. Every process started here is stopped by its process id, and each case ends by checking that nothing
listens on --port any more and that every process it started is gone.

    join             a server that answers: the window shows its result, answers two calls, leaves the server running
    slow-0.5|5|25    every /bridge/next answer held 0.5, 5 or 25 s (the window waits 40 s): still shown and answered
    restart          the server dies mid-session; a new process on the same port with a new result: shown, answered,
                     and the window (closed by WM_CLOSE) leaves the new server running
    restart-no-file  the same, but the new server has no file open (what the window then shows is written down)
    malformed-spin   6 s of 200 replies that are not the bridge's JSON (text, empty, non-UTF-8, {}): the window waits
                     between tries as the browser window does (not thousands of tries), then recovers
    malformed-errors 6 s of HTTP 500 and truncated replies: the same
    malformed-<kind> one reply of JSON of the wrong shape ([], null, a number version, a job with wrong types):
                     the window carries on and recovers (one window run each)
    huge             a 30 MB /bridge/next answer and a 30 MB mold.json: shown and answered
    other-404|json|silent  the port held by a program that is not Prometheus: the window says so, starts nothing,
                     and leaves that program running
    fast-close       the stand-in answers /bridge/next at once, so a call is always in flight as the window quits
                     (the shutdown race of quick-window.md); --runs N runs (default 10), every one exits 0
    two-windows      the real app with a file open and two windows on it: after the first one asks again (its 20 s
                     wait), a view call is still answered by one of them
    helper-*         the window starts the server: no-python, missing-python, fails, slow-start (with --home holding
                     a space and non-ASCII, and a grandchild), never (60 s), close-while-starting (x3 by --timeout,
                     x1 by WM_CLOSE), killed, replaced (its server dies, another starts on the port: kept on exit),
                     bad-reply (a started server sends [] : the window carries on, and the server is stopped)

Exits 0 only when every fact of every case run holds.
"""
import argparse
import ctypes
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
REPO = NATIVE.parent.parent
EXE = NATIVE / 'build' / 'Prometheus.exe'
PART = 'block'


# ================================================================================================ the stand-in server
def note(cfg, **event):
    event['t'] = round(time.time(), 3)
    line = json.dumps(event, ensure_ascii=True)
    with open(cfg['log'], 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def bad_reply(kind, version):
    """(status, body bytes, declared length or None) for a reply that is not the bridge's own."""
    if kind == 'text':
        return 200, b'<html><body>hello from another program</body></html>', None
    if kind == 'empty':
        return 200, b'', None
    if kind == 'bytes':
        return 200, b'{"version": "\xff\xfe\xfd"}', None
    if kind == 'no-version':
        return 200, b'{}', None
    if kind == '500':
        return 500, b'{"error": "inside"}', None
    if kind == 'truncated':
        return 200, b'{"version": "', 5000
    if kind == 'array':
        return 200, b'[]', None
    if kind == 'null':
        return 200, b'null', None
    if kind == 'number-version':
        return 200, b'{"version": 5}', None
    if kind == 'bad-job':
        return 200, json.dumps({'version': version, 'job': {'n': 'one', 'call': 7, 'args': []}}).encode(), None
    if kind == 'huge':
        return 200, json.dumps({'version': version, 'pad': 'x' * 30_000_000}).encode(), None
    if kind == 'huge-garbage':
        return 200, b'x' * 30_000_000, None
    raise ValueError(kind)


def serve(cfg):
    """The stand-in: GET /tools, GET /bridge/next, GET /result/<file>, POST anything. Blocks."""
    state = dict(first_next=None, bad_given=0, shown=set(), jobs=[dict(j, n=k) for k, j in enumerate(cfg.get('jobs', []), 1)])
    lock = threading.Lock()
    version = cfg.get('version', 'v1')
    folder = Path(cfg['folder']) if cfg.get('folder') else None

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json', length=None):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body) if length is None else length))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
            if length is not None:                          # truncated: the length promised more; hang up
                self.wfile.flush()
                self.close_connection = True
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == '/tools':
                note(cfg, event='tools')
                mode = cfg.get('tools', 'prometheus')
                if mode == 'other':
                    return self.send(404, b'<html><body>Not Found</body></html>', 'text/html')
                if mode == 'json':
                    return self.send(200, b'{"name": "SomePluginService", "version": "6.1"}')
                if mode == 'silent':
                    time.sleep(600)
                    return
                return self.send(200, json.dumps(dict(tools=[])).encode())
            if u.path == '/bridge/next':
                have = q.get('have', [''])[0]
                with lock:
                    if state['first_next'] is None:
                        state['first_next'] = time.time()
                    bad = cfg.get('bad') or []
                    in_bad = bad and ((cfg.get('bad_seconds') and time.time() - state['first_next'] < cfg['bad_seconds'])
                                      or state['bad_given'] < cfg.get('bad_count', 0))
                    kind = bad[state['bad_given'] % len(bad)] if in_bad else None
                    if in_bad:
                        state['bad_given'] += 1
                note(cfg, event='next', have=have, page=q.get('page', [''])[0], bad=kind)
                if kind:
                    code, body, length = bad_reply(kind, version)
                    return self.send(code, body, 'application/json', length)
                time.sleep(cfg.get('delay', 0))
                msg = dict(version=version)
                until = time.time() + cfg.get('wait', 2.0)
                while True:
                    with lock:
                        if have == version and version in state['shown'] and state['jobs']:
                            msg['job'] = state['jobs'].pop(0)
                            break
                    if have != version or time.time() >= until:
                        break
                    time.sleep(0.05)
                return self.send(200, json.dumps(msg).encode())
            if u.path.startswith('/result/'):
                rel = unquote(u.path[len('/result/'):])
                note(cfg, event='result', rel=rel)
                if cfg.get('no_file') or not folder:
                    return self.send(404, b'{"error": "No file is open."}')
                target = (folder / rel).resolve()
                if folder.resolve() in target.parents and target.is_file():
                    data = target.read_bytes()
                    if rel == 'mold.json' and cfg.get('huge_mold'):
                        mold = json.loads(data)
                        mold['pad'] = 'y' * 30_000_000
                        data = json.dumps(mold).encode()
                    return self.send(200, data, 'application/octet-stream')
            return self.send(404, b'{"error": "Not found."}')

        def do_POST(self):
            n = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(n)
            try:
                body = json.loads(raw or b'null')
            except ValueError:
                body = None
            if isinstance(body, dict) and body.get('shown') is not None:
                with lock:
                    state['shown'].add(str(body['shown']))
            if isinstance(body, dict) and isinstance(body.get('result'), str) and len(body['result']) > 200:
                body = dict(body, result=body['result'][:60] + '...')
            note(cfg, event='post', path=urlparse(self.path).path, body=body)
            self.send(200, b'{}')

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False
        daemon_threads = True

        def handle_error(self, request, client_address):
            pass

    for _ in range(50):                                   # the port can stay busy a moment after a killed server
        try:
            server = Server(('127.0.0.1', cfg['port']), Handler)
            break
        except OSError:
            time.sleep(0.1)
    else:
        note(cfg, event='bind-failed')
        sys.exit(4)
    note(cfg, event='listening', port=cfg['port'])
    server.serve_forever()


def fake_app(config):
    """prometheus\\app.py of the fake repository folder: what the window started, with the case's behaviour."""
    cfg = json.loads(Path(config).read_text(encoding='utf-8'))
    argv = sys.argv[1:]
    cfg['port'] = int(argv[argv.index('--port') + 1]) if '--port' in argv else 0
    note(cfg, event='start', pid=os.getpid(), ppid=os.getppid(), argv=argv, cwd=os.getcwd(),
         home=argv[argv.index('--home') + 1] if '--home' in argv else None)
    if cfg.get('child'):
        child = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(600)'])
        note(cfg, event='child', pid=child.pid)
    if cfg.get('exit_at_start') is not None:
        print(f"Prometheus did not start: a stand-in told to fail (exit {cfg['exit_at_start']}).", flush=True)
        sys.exit(cfg['exit_at_start'])
    time.sleep(cfg.get('start_delay', 0))
    if cfg.get('never_listen'):
        time.sleep(600)
        return
    print(f"stand-in at http://127.0.0.1:{cfg['port']}/", flush=True)
    serve(cfg)


# ================================================================================================ processes (Windows)
K32 = ctypes.windll.kernel32 if os.name == 'nt' else None
if K32:
    K32.OpenProcess.restype = ctypes.c_void_p
    K32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    K32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    K32.CloseHandle.argtypes = [ctypes.c_void_p]


def alive(pid):
    if not pid:
        return False
    h = K32.OpenProcess(0x1000, False, int(pid))         # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong(0)
        return bool(K32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259     # STILL_ACTIVE
    finally:
        K32.CloseHandle(h)


def kill(pid):
    """Stops one process by its id (TerminateProcess)."""
    if alive(pid):
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass


def gone_within(pids, seconds):
    until = time.time() + seconds
    while time.time() < until:
        if not any(alive(p) for p in pids):
            return True
        time.sleep(0.1)
    return not any(alive(p) for p in pids)


def descendants(pid):
    sys.path.insert(0, str(REPO))
    from prometheus import ports
    tree = ports.parents()
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        kids = [c for c, parent in tree.items() if parent == p and c != p]
        out += kids
        todo += kids
    return out


def listeners_on(port):
    sys.path.insert(0, str(REPO))
    from prometheus import ports
    return ports.listeners().get(port, [])


def close_window(pid):
    """Posts WM_CLOSE to the process's visible top-level windows, as a click on the close box does."""
    u32 = ctypes.windll.user32
    found = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def each(hwnd, _):
        owner = ctypes.c_ulong(0)
        u32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(owner))
        if owner.value == pid and u32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            found.append(hwnd)
        return True
    u32.EnumWindows(proc(each), 0)
    for hwnd in found:
        u32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)       # WM_CLOSE
    return len(found)


def port_answers(port):
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(('127.0.0.1', port)) == 0


# ================================================================================================ the test's pieces
def stl(path, tri):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b'\0' * 80 + struct.pack('<I', len(tri))
    for t in tri:
        data += struct.pack('<3f', 0, 0, 0) + b''.join(struct.pack('<3f', *v) for v in t) + b'\0\0'
    path.write_bytes(data)


def cube(h):
    c = [[(h if i & 1 else -h), (h if i & 2 else -h), (h if i & 4 else -h)] for i in range(8)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def make_result(folder, session, part=PART, size=10.0):
    """A session folder with one part drawn from a cube: what /result/ serves."""
    folder.mkdir(parents=True, exist_ok=True)
    stl(folder / 'bodies' / f'{part}-0.stl', cube(size))
    mold = dict(format='prometheus-mold-3', engine='stand-in', session=session, file='none.step', current=part,
                said=f'{part}, from the stand-in.', parts=[], file_parts=[dict(name=part, mesh=f'bodies/{part}-0.stl', built=False, pull=None)])
    (folder / 'mold.json').write_text(json.dumps(mold), encoding='utf-8')
    return folder


class Case:
    def __init__(self, name, args, out):
        self.name, self.args, self.port = name, args, args.port
        self.dir = out / name
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.facts, self.notes, self.started, self.temps = [], [], [], []

    def need(self, ok, words):
        self.facts.append((words, bool(ok)))
        return bool(ok)

    def stand_in(self, name='server', **cfg):
        cfg.setdefault('port', self.port)
        cfg['log'] = str(self.dir / f'{name}.log')
        Path(cfg['log']).write_text('', encoding='utf-8')
        path = self.dir / f'{name}.json'
        path.write_text(json.dumps(cfg), encoding='utf-8')
        p = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--serve', str(path)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        self.started.append(p)
        until = time.time() + 30
        while time.time() < until and not any(e['event'] == 'listening' for e in events(cfg['log'])):
            time.sleep(0.05)
        self.need(any(e['event'] == 'listening' for e in events(cfg['log'])), f'the stand-in {name} listens on {self.port}')
        return p, cfg['log']

    def fake_root(self, **cfg):
        """A repository folder of its own: the exe copied into bin\\, prometheus\\app.py the stand-in."""
        root = Path(tempfile.mkdtemp(prefix='bridge window ü '))
        self.temps.append(root)
        (root / 'prometheus').mkdir()
        (root / 'bin').mkdir()
        shutil.copy2(self.args.exe, root / 'bin' / 'Prometheus.exe')
        cfg['log'] = str(self.dir / 'app.log')
        Path(cfg['log']).write_text('', encoding='utf-8')
        (root / 'fake.json').write_text(json.dumps(cfg), encoding='utf-8')
        (root / 'prometheus' / 'app.py').write_text(
            'import sys\n'
            f'sys.path.insert(0, {str(HERE)!r})\n'
            'import bridge_window\n'
            f'bridge_window.fake_app({str(root / "fake.json")!r})\n', encoding='utf-8')
        return root

    def window(self, *extra, exe=None, quit=True, timeout=60, wait=True):
        """Starts the window; returns its Popen (waited for when `wait`)."""
        exe = Path(exe or self.args.exe)
        report = self.dir / 'report.json'
        report.unlink(missing_ok=True)
        cmd = [str(exe), '--port', str(self.port), '--report', str(report), '--settle', '3', '--size', '900x600']
        if quit:
            cmd += ['--quit', '--timeout', str(timeout)]
        cmd += [str(a) for a in extra]
        env = dict(os.environ)
        # the DLLs, for a copied exe: beside the exe given, else in this checkout's build folder
        env['PATH'] = os.pathsep.join([str(Path(self.args.exe).parent), str(EXE.parent), env.get('PATH', '')])
        p = subprocess.Popen(cmd, env=env)
        self.started.append(p)
        if wait:
            try:
                p.wait(timeout=timeout + 90)
            except subprocess.TimeoutExpired:
                kill(p.pid)
                p.wait(timeout=30)
                self.need(False, f'the window ended by itself within {timeout + 90} s')
        return p

    def report(self):
        f = self.dir / 'report.json'
        try:
            return json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {}
        except ValueError:
            return {}

    def finish(self):
        """Stops everything this case started, by process id, and checks nothing is left on the port."""
        for p in self.started:                         # Popen objects: the id cannot have gone to another program
            if p.poll() is None:
                kill(p.pid)
        left = [p.pid for p in self.started if not gone_within([p.pid], 10)]
        self.need(not left, f'every process this case started is gone ({len(self.started)} started)')
        until = time.time() + 10
        while time.time() < until and listeners_on(self.port):
            time.sleep(0.2)
        holders = listeners_on(self.port)
        self.need(not holders, f'nothing listens on {self.port} at the end ({holders})')
        for t in self.temps:
            shutil.rmtree(t, ignore_errors=True)


def events(log):
    out = []
    try:
        for line in Path(log).read_text(encoding='utf-8').splitlines():
            if line.strip():
                out.append(json.loads(line))
    except (OSError, ValueError):
        pass
    return out


def posts(log, path='/bridge/done'):
    return [e['body'] for e in events(log) if e['event'] == 'post' and e['path'] == path]


def answer(log, n):
    return next((b for b in posts(log) if isinstance(b, dict) and b.get('n') == n), None)


def shown(log, version):
    return any(isinstance(b, dict) and str(b.get('shown')) == version for b in posts(log))


JOBS = [dict(call='state', args={}), dict(call='say', args={'text': 'hello from the stand-in'})]


def answered(c, log, version, part=PART):
    """Facts: the window showed the version and answered the two jobs from the stand-in."""
    c.need(shown(log, version), f'the window said it shows {version}')
    st = answer(log, 1)
    res = st.get('result') if isinstance(st, dict) else None
    c.need(isinstance(res, dict) and res.get('version') == version and res.get('part') == part,
           f'call 1 (state) answered with version {version} and part {part} '
           f"({(res or {}).get('version') if isinstance(res, dict) else st})")
    say = answer(log, 2)
    c.need(isinstance(say, dict) and say.get('result') is True, f'call 2 (say) answered ({say})')


# ================================================================================================ the cases
def case_join(c):
    folder = make_result(c.dir / 'result', 'bridge-join')
    server, log = c.stand_in(version='j1', folder=str(folder), jobs=JOBS)
    w = c.window('--home', c.dir / 'home', timeout=60)
    rep = c.report()
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    h = rep.get('helper') or {}
    c.need(h.get('ok') is True and h.get('started_here') is False, f"it joined the server already there: {h.get('words')!r}")
    answered(c, log, 'j1')
    c.need(alive(server.pid) and port_answers(c.port), 'the server it joined still runs after the window quit')


def case_slow(c, delay):
    folder = make_result(c.dir / 'result', 'bridge-slow')
    server, log = c.stand_in(version='s1', folder=str(folder), jobs=JOBS, delay=delay, wait=0.5)
    # each job comes in a /bridge/next answer held `delay` s, after the result's: the window must stay past the 3 s
    # it lets a result settle before --quit, or it leaves before the jobs arrive (round 5: why slow-5 and slow-25 failed)
    w = c.window('--settle', str(3 * delay + 3), timeout=60 + 4 * delay)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    answered(c, log, 's1')
    nexts = [e for e in events(log) if e['event'] == 'next']
    c.notes.append(f'{len(nexts)} waits at /bridge/next, each answered {delay} s late')


def case_restart(c, no_file=False):
    folder1 = make_result(c.dir / 'result1', 'bridge-restart-1', part='alpha')
    folder2 = make_result(c.dir / 'result2', 'bridge-restart-2', part='beta')
    s1, log1 = c.stand_in('server1', version='r1', folder=str(folder1))
    w = c.window(quit=False, wait=False)
    until = time.time() + 60
    while time.time() < until and not shown(log1, 'r1'):
        time.sleep(0.2)
    c.need(shown(log1, 'r1'), 'the window showed the first server\'s result r1')
    kill(s1.pid)
    c.need(gone_within([s1.pid], 10), 'the first server was stopped (by its process id)')
    time.sleep(3)                                            # the window finds it gone and keeps asking
    jobs = [dict(call='state', args={})]
    s2, log2 = c.stand_in('server2', version='r2', folder=str(folder2), jobs=jobs, no_file=no_file)
    until = time.time() + 60
    got = None
    while time.time() < until and got is None:
        got = answer(log2, 1)
        if no_file and got is None:
            # with no file the window never says "shown": hand the call over without waiting for it
            pass
        time.sleep(0.2)
    res = got.get('result') if isinstance(got, dict) else None
    if not no_file:
        c.need(shown(log2, 'r2'), 'the window showed the new server\'s result r2')
        c.need(isinstance(res, dict) and res.get('version') == 'r2' and res.get('part') == 'beta',
               f"the new server's state call answered: version r2, part beta ({(res or {}).get('version')}, {(res or {}).get('part')})")
    else:
        asked = [e for e in events(log2) if e['event'] == 'next']
        c.need(asked, f'the window asked the new server for work ({len(asked)} waits)')
        fetched = [e for e in events(log2) if e['event'] == 'result']
        c.need(fetched, 'the window asked the new server for its result (404: no file open)')
        c.notes.append('with no file open on the new server, the window answered no call (the stand-in hands calls only '
                       f'after "shown"); it keeps the old result on screen: state answer {res}')
    n = close_window(w.pid)
    try:
        w.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass
    c.need(n >= 1 and w.returncode == 0, f'the window closed on WM_CLOSE (windows {n}, exit {w.returncode})')
    c.need(alive(s2.pid) and port_answers(c.port), 'the new server (not started by the window) still runs after it closed')


def case_malformed_spin(c, kinds):
    folder = make_result(c.dir / 'result', 'bridge-malformed')
    server, log = c.stand_in(version='m1', folder=str(folder), jobs=JOBS, bad=kinds, bad_seconds=6)
    w = c.window(timeout=90)
    rep = c.report()
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    bad = [e for e in events(log) if e['event'] == 'next' and e.get('bad')]
    seen = sorted({e['bad'] for e in bad})
    c.need(len(bad) <= 60, f'{len(bad)} requests in the 6 s of bad replies (the browser window waits 0.5 s more after each '
                           f'failure, so about 5; at most 60 allowed); kinds given: {seen}')
    answered(c, log, 'm1')
    c.need(rep.get('result', {}).get('version') == 'm1', f"the report shows result m1 ({rep.get('result', {}).get('version')})")


def case_malformed_kind(c, kind):
    folder = make_result(c.dir / 'result', 'bridge-malformed')
    server, log = c.stand_in(version='k1', folder=str(folder), jobs=JOBS, bad=[kind], bad_count=1)
    w = c.window(timeout=60)
    c.need(w.returncode == 0, f'the window did not crash on one reply of {kind} and quit by itself (exit {w.returncode})')
    c.need(c.report(), 'the window wrote its report')
    answered(c, log, 'k1')


def case_huge(c):
    folder = make_result(c.dir / 'result', 'bridge-huge')
    server, log = c.stand_in(version='h1', folder=str(folder), jobs=JOBS, bad=['huge-garbage', 'huge'], bad_count=2, huge_mold=True)
    w = c.window(timeout=120)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    answered(c, log, 'h1')


def case_other(c, mode):
    server, log = c.stand_in('holder', tools=mode)
    root = c.fake_root()
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', timeout=60)
    rep = c.report()
    h = rep.get('helper') or {}
    words = h.get('words') or ''
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    c.need(h.get('ok') is False and 'not the Prometheus tool server' in words and str(c.port) in words,
           f'it says the port is held by something else: {words!r}')
    c.need(not events(Path(c.dir / 'app.log')), 'it started no tool server of its own')
    c.need(not any(e['event'] == 'next' for e in events(log)), 'it never waited at the other program\'s /bridge/next')
    c.need(alive(server.pid), 'the other program still runs')


def case_fast_close(c, runs, exe=None):
    folder = make_result(c.dir / 'result', 'bridge-fast')
    server, log = c.stand_in(version='f1', folder=str(folder), wait=0.0)
    codes = []
    for i in range(runs):
        w = c.window(exe=exe, timeout=60)
        codes.append(w.returncode)
    crashed = [x for x in codes if x != 0]
    c.need(not crashed, f'{runs} runs with a call always in flight at quit: exit codes {sorted(set(codes))}, {len(crashed)} not 0')
    c.notes.append(f'exit codes: {codes}')


def case_two_windows(c):
    """Two windows on the real app with a file open: after the first window asks again, a view call is answered."""
    home = Path(tempfile.mkdtemp(prefix='bridge-two-'))
    c.temps.append(home)
    log = open(c.dir / 'app-output.txt', 'wb')
    app = subprocess.Popen([sys.executable, '-B', str(REPO / 'prometheus' / 'app.py'), '--port', str(c.port), '--home', str(home),
                            '--feedback', str(home / 'feedback')], cwd=str(REPO), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    c.started.append(app)
    until = time.time() + 60
    while time.time() < until and not port_answers(c.port):
        time.sleep(0.2)

    def tool(name, args=None, timeout=120):
        req = urllib.request.Request(f'http://127.0.0.1:{c.port}/tool/{name}', data=json.dumps(args or {}).encode(),
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    opened = tool('open_file', {'path': str(REPO / 'examples' / 'skew-sliders.step')})
    c.need('error' not in opened, f"the app opened skew-sliders.step ({opened.get('say', '')[:80]!r})")
    a = c.window(quit=False, wait=False)
    time.sleep(8)
    b = c.window(quit=False, wait=False)
    time.sleep(8)
    first = tool('view', {'opening': 0.25}, timeout=60)
    c.need('error' not in first, f"with both windows up, view answered ({first.get('say', '')[:70]!r})")
    time.sleep(24)                          # the first window's 20 s wait ends: it asks again, and the bridge is its
    later = [tool('view', {'opening': x}, timeout=60) for x in (0.5, 0.75)]
    for x, got in zip((0.5, 0.75), later):
        c.need('error' not in got, f"after the first window asked again, view opening={x} answered "
                                   f"({(got.get('error') or got.get('say', ''))[:70]!r})")
    for w in (a, b):
        close_window(w.pid)
        try:
            w.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
    c.need(a.returncode == 0 and b.returncode == 0, f'both windows closed on WM_CLOSE (exit {a.returncode}, {b.returncode})')
    c.need(alive(app.pid), 'the app (not started by either window) still runs after both closed')
    kill(app.pid)
    app.wait(timeout=30)
    log.close()


# -------------------------------------------------------------------------------- the window starts the server
def helper_words(c):
    return ((c.report().get('helper') or {}).get('words')) or ''


def app_events(c, kind):
    return [e for e in events(c.dir / 'app.log') if e['event'] == kind]


def server_pids(c):
    pids = [e['pid'] for e in app_events(c, 'start')] + [e['pid'] for e in app_events(c, 'child')]
    h = c.report().get('helper') or {}
    if h.get('pid'):
        pids.append(h['pid'])
    return pids


def case_helper_no_python(c):
    root = c.fake_root()
    above = [p for p in [root, *root.parents] if (p / '.venv' / 'Scripts' / 'python.exe').is_file()]
    if above:
        c.need(True, f'not tried: a .venv is above the temporary folder ({above[0]})')
        return
    w = c.window(exe=root / 'bin' / 'Prometheus.exe', timeout=60)
    words = helper_words(c)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    c.need(words.startswith('Could not find Python'), f'it says so: {words!r}')
    c.need(not app_events(c, 'start'), 'nothing was started')


def case_helper_missing_python(c):
    root = c.fake_root()
    w = c.window('--python', root / 'no such' / 'python.exe', exe=root / 'bin' / 'Prometheus.exe', timeout=60)
    words = helper_words(c)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    c.need(words.startswith('There is no Python at'), f'it says so: {words!r}')
    c.need(not app_events(c, 'start'), 'nothing was started')


def case_helper_fails(c):
    root = c.fake_root(exit_at_start=2)
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', timeout=60)
    words = helper_words(c)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    c.need(words.startswith('The tool server stopped while starting'), f'it says so: {words!r}')
    logf = root / 'bin' / f'helper-{c.port}.log'
    text = logf.read_text(encoding='utf-8', errors='replace') if logf.is_file() else ''
    c.need('a stand-in told to fail' in text, f"the server's own words are in {logf.name}")
    c.need(gone_within(server_pids(c), 10), 'the server it started is gone')


def case_helper_slow_start(c):
    home = c.dir / 'a home with spaces ü ñ 東京'
    root = c.fake_root(start_delay=3, child=True, version='w1', folder=str(make_result(c.dir / 'result', 'bridge-helper')), jobs=JOBS)
    w = c.window('--python', sys.executable, '--home', home, exe=root / 'bin' / 'Prometheus.exe', timeout=90)
    rep = c.report()
    h = rep.get('helper') or {}
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode})')
    c.need(h.get('ok') is True and h.get('started_here') is True, f"it started the server and joined it: {h.get('words')!r}")
    starts = app_events(c, 'start')
    c.need(len(starts) == 1, f'one server started ({len(starts)})')
    if starts:
        c.need(starts[0]['home'] == str(home), f"--home reached it whole: {starts[0]['home']!r}")
        c.need(Path(starts[0]['cwd']).resolve() == root.resolve(), "it runs in the repository folder (cwd)")
    log = c.dir / 'app.log'
    answered(c, log, 'w1')
    pids = server_pids(c)
    c.need(len(app_events(c, 'child')) == 1, 'the server started a process of its own (as app.py starts its engine)')
    c.need(gone_within(pids, 10), f'the server, its Python launcher and its child are gone after the window quit ({len(pids)} processes)')


def case_helper_never(c):
    root = c.fake_root(never_listen=True)
    t0 = time.time()
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', timeout=120)
    words = helper_words(c)
    c.need(w.returncode == 0, f'the window quit by itself (exit {w.returncode}, {time.time() - t0:.0f} s)')
    c.need('did not answer within a minute' in words, f'it says so: {words!r}')
    c.need(gone_within(server_pids(c), 10), 'the server it started is gone')


def case_helper_close_while_starting(c, runs=3):
    for i in range(runs):
        root = c.fake_root(start_delay=40, child=True)
        w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', timeout=4)
        starts = app_events(c, 'start')
        pids = [e['pid'] for e in starts] + [e['pid'] for e in app_events(c, 'child')]
        c.need(starts, f'run {i + 1}: the window had started the server when it quit (--timeout 4)')
        c.need(w.returncode == 0, f'run {i + 1}: the window quit cleanly (exit {w.returncode})')
        c.need(gone_within(pids, 10), f'run {i + 1}: the server it was starting is gone ({len(pids)} processes)')
        Path(c.dir / 'app.log').write_text('', encoding='utf-8')
    root = c.fake_root(start_delay=40, child=True)
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', quit=False, wait=False)
    until = time.time() + 30
    while time.time() < until and not app_events(c, 'child'):
        time.sleep(0.1)
    time.sleep(0.5)
    n = close_window(w.pid)
    try:
        w.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass
    pids = [e['pid'] for e in app_events(c, 'start')] + [e['pid'] for e in app_events(c, 'child')]
    c.need(n >= 1 and w.returncode == 0, f'WM_CLOSE while starting: the window closed cleanly (exit {w.returncode})')
    c.need(pids and gone_within(pids, 10), f'WM_CLOSE while starting: the server it was starting is gone ({len(pids)} processes)')


def case_helper_killed(c):
    root = c.fake_root(child=True, version='x1', folder=str(make_result(c.dir / 'result', 'bridge-killed')))
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', quit=False, wait=False)
    log = c.dir / 'app.log'
    until = time.time() + 60
    while time.time() < until and not shown(log, 'x1'):
        time.sleep(0.2)
    c.need(shown(log, 'x1'), 'the window started the server and shows its result')
    pids = [e['pid'] for e in app_events(c, 'start')] + [e['pid'] for e in app_events(c, 'child')] + descendants(w.pid)
    kill(w.pid)
    c.need(gone_within([w.pid], 10), 'the window was killed (TerminateProcess)')
    c.need(gone_within(pids, 10), f'the server it started, and the server\'s child, are gone ({len(set(pids))} processes)')


def case_helper_replaced(c):
    root = c.fake_root(version='p1', folder=str(make_result(c.dir / 'result1', 'bridge-replaced-1')))
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', quit=False, wait=False)
    log = c.dir / 'app.log'
    until = time.time() + 60
    while time.time() < until and not shown(log, 'p1'):
        time.sleep(0.2)
    c.need(shown(log, 'p1'), 'the window started its server and shows its result')
    own = [e['pid'] for e in app_events(c, 'start')] + [p for p in descendants(w.pid)]
    for p in own:
        kill(p)
    c.need(gone_within(own, 10), 'its server was stopped from outside (by process id)')
    time.sleep(2)
    other, olog = c.stand_in('other', version='p2', folder=str(make_result(c.dir / 'result2', 'bridge-replaced-2', part='gamma')),
                             jobs=[dict(call='state', args={})])
    until = time.time() + 60
    while time.time() < until and answer(olog, 1) is None:
        time.sleep(0.2)
    res = (answer(olog, 1) or {}).get('result') or {}
    c.need(res.get('version') == 'p2', f"the window joined the new server and answered its call (version {res.get('version')})")
    close_window(w.pid)
    try:
        w.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass
    c.need(w.returncode == 0, f'the window closed on WM_CLOSE (exit {w.returncode})')
    c.need(alive(other.pid) and port_answers(c.port), 'the server it did not start still runs after it closed')


def case_helper_bad_reply(c):
    root = c.fake_root(child=True, version='b1', folder=str(make_result(c.dir / 'result', 'bridge-bad')), bad=['array'], bad_count=1,
                       jobs=JOBS)
    w = c.window('--python', sys.executable, exe=root / 'bin' / 'Prometheus.exe', timeout=60)
    pids = server_pids(c)
    c.need(w.returncode == 0, f'the window carried on after a [] reply from the server it started (exit {w.returncode})')
    c.need(pids and gone_within(pids, 10), f'the server it started is gone after the window ended ({len(pids)} processes)')
    answered(c, c.dir / 'app.log', 'b1')


CASES = {
    'join': case_join,
    'slow-0.5': lambda c: case_slow(c, 0.5),
    'slow-5': lambda c: case_slow(c, 5),
    'slow-25': lambda c: case_slow(c, 25),
    'restart': case_restart,
    'restart-no-file': lambda c: case_restart(c, no_file=True),
    'malformed-spin': lambda c: case_malformed_spin(c, ['text', 'empty', 'bytes', 'no-version']),
    'malformed-errors': lambda c: case_malformed_spin(c, ['500', 'truncated']),
    'malformed-array': lambda c: case_malformed_kind(c, 'array'),
    'malformed-null': lambda c: case_malformed_kind(c, 'null'),
    'malformed-number-version': lambda c: case_malformed_kind(c, 'number-version'),
    'malformed-bad-job': lambda c: case_malformed_kind(c, 'bad-job'),
    'huge': case_huge,
    'other-404': lambda c: case_other(c, 'other'),
    'other-json': lambda c: case_other(c, 'json'),
    'other-silent': lambda c: case_other(c, 'silent'),
    'fast-close': lambda c: case_fast_close(c, c.args.runs),
    'two-windows': case_two_windows,
    'helper-no-python': case_helper_no_python,
    'helper-missing-python': case_helper_missing_python,
    'helper-fails': case_helper_fails,
    'helper-slow-start': case_helper_slow_start,
    'helper-never': case_helper_never,
    'helper-close-while-starting': case_helper_close_while_starting,
    'helper-killed': case_helper_killed,
    'helper-replaced': case_helper_replaced,
    'helper-bad-reply': case_helper_bad_reply,
}


def main():
    if '--serve' in sys.argv:
        cfg = json.loads(Path(sys.argv[sys.argv.index('--serve') + 1]).read_text(encoding='utf-8'))
        serve(cfg)
        return
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', default=','.join(CASES))
    ap.add_argument('--skip', default='')
    ap.add_argument('--runs', type=int, default=10, help='window runs of fast-close')
    ap.add_argument('--exe', default=str(EXE))
    args = ap.parse_args()
    if args.port == 8765:
        sys.exit("8765 is the owner's own app; pick another port.")
    if port_answers(args.port) or listeners_on(args.port):
        sys.exit(f'Something already listens on port {args.port}; pick a free port.')
    args.exe = str(Path(args.exe).resolve())
    if not Path(args.exe).is_file():
        sys.exit(f'No {args.exe}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = [n for n in args.only.split(',') if n and n not in args.skip.split(',')]
    unknown = [n for n in names if n not in CASES]
    if unknown:
        sys.exit(f'unknown case {unknown}; cases: {", ".join(CASES)}')
    failed = 0
    began = time.time()
    for name in names:
        c = Case(name, args, out)
        t0 = time.time()
        try:
            CASES[name](c)
        except Exception as error:                                     # a crash in a case is a failed fact
            c.need(False, f'the case itself crashed: {type(error).__name__}: {error}')
        finally:
            c.finish()
        bad = [w for w, ok in c.facts if not ok]
        failed += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'}  {name:<28} {len(c.facts) - len(bad)}/{len(c.facts)} facts  {time.time() - t0:5.1f} s", flush=True)
        for w, ok in c.facts:
            print(f"      {'ok ' if ok else 'NO '} {w}")
        for n in c.notes:
            print(f'      note: {n}')
    left = listeners_on(args.port)
    print(f'{len(names) - failed}/{len(names)} cases passed in {time.time() - began:.0f} s; listening on {args.port} at the end: {left or "nothing"}')
    print(f'reports and logs in {out}')
    sys.exit(1 if failed or left else 0)


if __name__ == '__main__':
    main()
