"""The window's life: resize in every way, DPI, off-screen, focus loss mid-drag, long runs, pictures, shutdown, options.

    python -B prometheus/native/tests/life_window.py --port 8815 --out FOLDER [--only resize,focus] [--exe FILE]

Round 4, tester `life`. Each case starts Prometheus.exe on the port, joined to a small stand-in for the tool server
(it answers only what the window asks: GET /tools, GET /bridge/next with jobs handed out on demand, POST /bridge/*,
GET /result/<file>), and drives the window from outside with Win32 calls, as a hand or Windows would. The model
is a synthetic block with a cavity, a core and one caught lump, written into FOLDER as a session (no STEP file, so
the window draws it from triangles). Facts come from the bridge's answers (pictures, the `state` call), the window's
--report, its log lines (by process id) and Windows' own process counters. Exit 0 only when every fact holds.

Cases (default: all):

  resize    sizes 1x1 (Windows' smallest), 100x80, larger than the screen, a storm of 40, maximize, restore,
            minimize (a picture refused at once), the first picture after restore, minimized straight to maximized,
            partly and fully off-screen at negative coordinates, a DPI change (WM_DPICHANGED as Windows sends it)
  focus     a left drag cut off by focus loss (as Alt+Tab does): the view must not keep turning when the mouse then
            moves with no button held; a click still picks after it, and a drag still turns and stops
  minimized 20 s minimized: the window's CPU stays under a quarter of the time; restored, a picture at its size

Every window and server started here is stopped by its process id. Nothing touches any other port.
"""
import argparse
import base64
import ctypes
import json
import math
import os
import random
import socket
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
REPO = NATIVE.parent.parent

user32 = ctypes.WinDLL('user32', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32')
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi')
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # per-monitor aware: sizes are real pixels
LRESULT = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT,
                                       wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = LRESULT
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
user32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4

WM_CLOSE, WM_SIZE, WM_ACTIVATE, WM_SETFOCUS, WM_KILLFOCUS, WM_CANCELMODE = 0x0010, 0x0005, 0x0006, 0x0007, 0x0008, 0x001F
WM_ACTIVATEAPP, WM_NCACTIVATE, WM_DPICHANGED, WM_SYSCOMMAND, WM_KEYDOWN = 0x001C, 0x0086, 0x02E0, 0x0112, 0x0100
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
MK_LBUTTON = 0x0001
SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE, SW_SHOWNOACTIVATE = 3, 6, 9, 4


def lparam(x, y):
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


# ------------------------------------------------------------------------------------------------ the model
def box(lo, hi):
    """A closed box, outward triangles: [[x,y,z]*3, ...], two per face, faces -x +x -y +y -z +z."""
    c = [[(hi if i & 1 else lo)[0], (hi if i & 2 else lo)[1], (hi if i & 4 else lo)[2]] for i in range(8)]
    quads = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def stl(path, tri):
    out = bytearray(b'\0' * 80 + struct.pack('<I', len(tri)))
    for t in tri:
        a, b, c = t
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        k = math.sqrt(sum(x * x for x in n)) or 1
        out += struct.pack('<12fH', *(x / k for x in n), *a, *b, *c, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))


def write_session(folder, session):
    """A session folder the window can draw: a block, its cavity and core, one caught lump. No STEP file."""
    f = folder / session
    stl(f / 'bodies' / 'block-0.stl', box([-40, -25, 0], [40, 25, 30]))
    stl(f / 'm' / 'cavity.stl', box([-50, -35, 30], [50, 35, 45]))
    stl(f / 'm' / 'core.stl', box([-50, -35, -15], [50, 35, 0]))
    stl(f / 'm' / 'caught-1.stl', box([38, -5, 10], [48, 5, 20]))
    mold = dict(format='prometheus-mold-3', engine='prometheus', session=session, file='block.step', current='block',
                said='A synthetic block for the window life test.',
                parts=[dict(name='block', pull=[0, 0, 1], score=dict(value=0.5),
                            pieces=[dict(name='cavity', role='cavity', by='pull', moves=[dict(dir=[0, 0, 1], mm=60)], mesh='m/cavity.stl'),
                                    dict(name='core', role='core', by='pull', moves=[dict(dir=[0, 0, -1], mm=0)], mesh='m/core.stl')],
                            caught=[dict(name='caught-1', note='held across the pull', at=[43, 0, 15], mm3=1000,
                                         mesh='m/caught-1.stl', ways=[])])],
                file_parts=[dict(name='block', mesh='bodies/block-0.stl', built=True, pull=[0, 0, 1],
                                 faces=[[2 * i, 2] for i in range(6)])])
    (f / 'mold.json').write_text(json.dumps(mold, indent=1), encoding='utf-8')
    return f


# ------------------------------------------------------------------------------------------------ the stand-in
class Standin:
    """Answers what the window asks. Jobs are handed out on demand (call); the window's answers come back to it."""

    def __init__(self, port, folder, version, result_delay=0.0):
        self.folder, self.version, self.result_delay = folder, version, result_delay
        self.cond = threading.Condition()
        self.jobs, self.answers, self.n, self.posts, self.shown = [], {}, 0, [], []
        self.result_asks = 0
        self.handed = {}
        me = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'                   # as app.py: the window's posts wait for "100 Continue"

            def log_message(self, *a):
                pass

            def send(self, code, body, kind='application/json'):
                try:
                    self.send_response(code)
                    self.send_header('Content-Type', kind)
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass                                    # the window left while we answered

            def do_GET(self):
                u = urlparse(self.path)
                if u.path == '/tools':
                    return self.send(200, json.dumps(dict(tools=[])).encode())
                if u.path == '/bridge/next':
                    have = parse_qs(u.query).get('have', [''])[0]
                    msg = dict(version=me.version)
                    if have == me.version:
                        with me.cond:
                            if me.cond.wait_for(lambda: me.jobs, timeout=1.0):
                                msg['job'] = me.jobs.pop(0)
                                me.handed[msg['job']['n']] = time.time()
                    return self.send(200, json.dumps(msg).encode())
                if u.path.startswith('/result/'):
                    rel = unquote(u.path[len('/result/'):])
                    if rel == 'mold.json':
                        me.result_asks += 1
                        if me.result_delay:
                            time.sleep(me.result_delay)
                    target = (me.folder / rel).resolve()
                    if me.folder.resolve() in target.parents and target.is_file():
                        return self.send(200, target.read_bytes(), 'application/octet-stream')
                return self.send(404, b'{}')

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                try:
                    body = json.loads(self.rfile.read(n) or b'null')
                except ValueError:
                    body = None
                path = urlparse(self.path).path
                with me.cond:
                    me.posts.append(dict(path=path, at=time.time(), body=body if path != '/bridge/done' or not
                                         (isinstance(body, dict) and isinstance(body.get('result'), str)) else '(picture)'))
                    if path == '/bridge/done' and isinstance(body, dict):
                        if body.get('shown') is not None:
                            me.shown.append(body['shown'])
                        if 'n' in body:
                            me.answers[body['n']] = body
                    me.cond.notify_all()
                self.send(200, b'{}')

        class Server(ThreadingHTTPServer):
            allow_reuse_address = False                     # on Windows reuse would let two servers share the port
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass

        self.server = Server(('127.0.0.1', port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def call(self, name, args=None, wait=20.0):
        """Hand the window a job; (answer or None, seconds)."""
        t0 = time.time()
        with self.cond:
            self.n += 1
            n = self.n
            self.jobs.append(dict(n=n, call=name, args=args or {}))
            self.cond.notify_all()
            got = self.cond.wait_for(lambda: n in self.answers, timeout=wait)
            answer = self.answers.pop(n, None)
            if not got:
                self.jobs = [j for j in self.jobs if j['n'] != n]
        return answer, time.time() - t0

    def wait_shown(self, timeout=60):
        with self.cond:
            return self.cond.wait_for(lambda: self.version in self.shown, timeout=timeout)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def port_taken(port):
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(('127.0.0.1', port)) == 0


# ------------------------------------------------------------------------------------------------ the window
class Window:
    def __init__(self, exe, port, out, name, extra=(), size='1280x720', report=True, home=None):
        self.name, self.out = name, out
        self.report_file = out / f'{name}-report.json'
        self.report_file.unlink(missing_ok=True)
        cmd = [str(exe), '--port', str(port), '--home', str(home or out / 'home')]
        if size:
            cmd += ['--size', size]
        if report:
            cmd += ['--report', str(self.report_file)]
        cmd += [str(a) for a in extra]
        self.stderr_file = out / f'{name}-stderr.txt'
        self.proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=subprocess.DEVNULL, stderr=open(self.stderr_file, 'wb'))
        self.pid = self.proc.pid
        self.started = time.time()
        self.hwnd = None
        self.handle = kernel32.OpenProcess(0x1000 | 0x0400 | 0x0010, False, self.pid)   # limited info, query, vm read

    def find(self, timeout=30):
        until = time.time() + timeout
        while time.time() < until and self.proc.poll() is None:
            found = []

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def each(h, _):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                cls = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(h, cls, 64)
                if pid.value == self.pid and cls.value == 'PrometheusWindow':
                    found.append(h)
                return True
            user32.EnumWindows(each, 0)
            if found:
                self.hwnd = found[0]
                return self.hwnd
            time.sleep(0.1)
        return None

    def inside(self):
        r = wintypes.RECT()
        user32.GetClientRect(self.hwnd, ctypes.byref(r))
        return [r.right, r.bottom]

    def outer(self):
        r = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return [r.left, r.top, r.right, r.bottom]

    def set_inside(self, w, h):
        user32.ShowWindow(self.hwnd, SW_RESTORE)
        wr, cr = wintypes.RECT(), wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(wr))
        user32.GetClientRect(self.hwnd, ctypes.byref(cr))
        user32.SetWindowPos(self.hwnd, None, 0, 0, w + (wr.right - wr.left) - cr.right, h + (wr.bottom - wr.top) - cr.bottom,
                            0x0002 | 0x0004 | 0x0010)        # no move, no z-order, no activate

    def move(self, x, y):
        user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)

    def send(self, msg, wp=0, lp=0, timeout_ms=10000):
        res = ctypes.c_size_t()
        ok = user32.SendMessageTimeoutW(self.hwnd, msg, wp, lp, 0x0002, timeout_ms, ctypes.byref(res))
        return bool(ok)

    def post(self, msg, wp=0, lp=0):
        return bool(user32.PostMessageW(self.hwnd, msg, wp, lp))

    def counters(self):
        """Windows' own counters: GDI and USER objects, kernel handles, private bytes, CPU seconds."""
        h = self.handle
        n = wintypes.DWORD()
        kernel32.GetProcessHandleCount(h, ctypes.byref(n))

        class PMC(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + \
                       [(k, ctypes.c_size_t) for k in ('PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                                                       'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                                                       'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage',
                                                       'PrivateUsage')]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        psapi.GetProcessMemoryInfo(wintypes.HANDLE(h), ctypes.byref(pmc), pmc.cb)
        t = [wintypes.FILETIME() for _ in range(4)]
        kernel32.GetProcessTimes(h, *[ctypes.byref(x) for x in t])
        cpu = sum(((x.dwHighDateTime << 32) | x.dwLowDateTime) for x in t[2:]) / 1e7
        return dict(gdi=user32.GetGuiResources(h, 0), user=user32.GetGuiResources(h, 1), handles=n.value,
                    private_mb=round(pmc.PrivateUsage / 2 ** 20, 1), cpu_s=round(cpu, 2), at=round(time.time() - self.started, 1))

    def close(self, timeout=20):
        """WM_CLOSE, as the title bar's X; then wait. Returns the exit code (None if it had to be killed)."""
        if self.proc.poll() is None and self.hwnd and user32.IsWindow(self.hwnd):
            self.post(WM_CLOSE)
        try:
            return self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.kill()
            return None

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)

    def report(self):
        try:
            return json.loads(self.report_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def log(self):
        """This window's own lines of build\\prometheus-native.log (the log is shared; lines carry the process id)."""
        f = NATIVE / 'build' / 'prometheus-native.log'
        try:
            text = f.read_text(encoding='utf-8', errors='replace')
        except OSError:
            return []
        tag = f'[{self.pid}] '
        return [line.split(tag, 1)[1] for line in text.splitlines() if tag in line]

    def done(self):
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None


# ------------------------------------------------------------------------------------------------ pictures
def jpeg_size(data):
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack('>HH', data[i + 5:i + 9])
            return [w, h]
        i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return None


DARK_PS = r'''
param([string]$list)
Add-Type -AssemblyName System.Drawing
Get-Content $list | ForEach-Object {
  $b = [System.Drawing.Bitmap]::new($_)
  $d = $b.LockBits((New-Object System.Drawing.Rectangle 0, 0, $b.Width, $b.Height), 1, 137224)
  $bytes = New-Object byte[] ($d.Stride * $b.Height)
  [System.Runtime.InteropServices.Marshal]::Copy($d.Scan0, $bytes, 0, $bytes.Length)
  $b.UnlockBits($d)
  $n = 0; $k = 0; $nm = 0; $km = 0
  $step = [Math]::Max(1, [int]($b.Width / 300))
  for ($y = 0; $y -lt $b.Height; $y += $step) { for ($x = 0; $x -lt $b.Width; $x += $step) {
    $i = $y * $d.Stride + $x * 3
    $dark = ($bytes[$i] -lt 40) -and ($bytes[$i+1] -lt 40) -and ($bytes[$i+2] -lt 40)
    $n++; if ($dark) { $k++ }
    if ($x -gt $b.Width/3 -and $x -lt 2*$b.Width/3 -and $y -gt $b.Height/3 -and $y -lt 2*$b.Height/3) { $nm++; if ($dark) { $km++ } }
  } }
  "{0}|{1}|{2}" -f $_, ($k/[Math]::Max(1,$n)), ($km/[Math]::Max(1,$nm))
  $b.Dispose()
}
'''


def dark_shares(files, out):
    """{file: (whole, middle third)}: the share of pixels with all three channels under 40 (System.Drawing)."""
    files = [str(f) for f in files]
    if not files:
        return {}
    ps, lst = out / 'dark.ps1', out / 'dark-list.txt'
    ps.write_text(DARK_PS, encoding='utf-8')
    lst.write_text('\n'.join(files), encoding='utf-8')
    r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(ps), str(lst)],
                       capture_output=True, text=True, timeout=300)
    shares = {}
    for line in r.stdout.splitlines():
        if line.count('|') == 2:
            f, whole, middle = line.strip().rsplit('|', 2)
            shares[f] = (float(whole), float(middle))
    return shares


class Facts:
    def __init__(self, case):
        self.case, self.items = case, []

    def need(self, ok, words):
        self.items.append((words, bool(ok)))
        return bool(ok)

    def bad(self):
        return [w for w, ok in self.items if not ok]


def take_picture(stand, win, name, out, pics, wait=25.0):
    """Ask the window for a picture through the bridge, as the picture tool does; save it; note what came back."""
    inside = win.inside()
    answer, seconds = stand.call('picture', wait=wait)
    rec = dict(name=name, inside=inside, seconds=round(seconds, 2), iconic=bool(user32.IsIconic(win.hwnd)))
    if answer is None:
        rec['answer'] = None
    elif answer.get('error'):
        rec['error'] = answer['error']
    elif isinstance(answer.get('result'), str) and answer['result'].startswith('data:image/jpeg;base64,'):
        data = base64.b64decode(answer['result'].split(',', 1)[1])
        f = out / f'{win.name}-{len(pics):02d}-{name}.jpg'
        f.write_bytes(data)
        rec['file'] = f
        rec['size'] = jpeg_size(data)
    else:
        rec['odd'] = str(answer)[:200]
    pics.append(rec)
    print(f"  picture {name:<22} inside {inside[0]:>5}x{inside[1]:<5} {seconds:6.2f} s  "
          + (f"{rec['size'][0]}x{rec['size'][1]}" if rec.get('size') else rec.get('error') or 'NO ANSWER'), flush=True)
    return rec


def expected_size(inside):
    w, h = inside
    if w > 1100:
        return [1100, max(1, round(h * 1100 / w))]
    return [w, h]


def judge_pictures(facts, pics, out):
    shares = dark_shares([p['file'] for p in pics if p.get('file')], out)
    for p in pics:
        name = p['name']
        if p.get('expect') == 'refused':
            facts.need(p.get('error') and p['seconds'] < 5, f"{name}: refused at once with a reason "
                       f"({p['seconds']} s: {p.get('error') or p.get('size') or 'no answer'})")
            continue
        if not facts.need(p.get('file') and p['seconds'] < 5, f"{name}: a picture came back within 5 s "
                          f"({p['seconds']} s, {p.get('error') or ('ok' if p.get('file') else 'no answer')})"):
            continue
        want = expected_size(p['inside'])
        facts.need(p['size'] and abs(p['size'][0] - want[0]) <= 1 and abs(p['size'][1] - want[1]) <= 1,
                   f"{name}: the picture is the window's inside ({p['size']} for an inside of {p['inside']}, want {want})")
        d = shares.get(str(p['file']))
        p['dark'] = d
        if p.get('check_dark', True) and p['inside'][0] >= 60 and p['inside'][1] >= 60:
            facts.need(d is not None and d[1] <= 0.2, f"{name}: not dark in the middle third "
                       f"({'%.1f%%' % (100 * d[1]) if d else 'not measured'})")


# ------------------------------------------------------------------------------------------------ cases
def start_case(args, out, name, extra=(), size='1280x720', result_delay=0.0, version=None):
    session = f'life-{name}'
    folder = write_session(out / 'home', session)
    stand = Standin(args.port, folder, version or f'{name}-{int(time.time() * 1000)}', result_delay)
    win = Window(args.exe, args.port, out, name, extra, size)
    return stand, win


def end_case(facts, stand, win, close=True):
    code = win.close() if close else win.proc.wait(30)
    facts.need(code == 0, f'the window left with exit code 0 (got {code})')
    lines = win.log()
    crashed = [l for l in lines if l.startswith('crashed') or l.startswith('stopped:')]
    facts.need(not crashed, f'no crash in its log ({crashed[:2]})')
    win.done()
    stand.stop()
    return lines


def case_resize(args, out):
    f = Facts('resize')
    stand, win = start_case(args, out, 'resize')
    pics = []
    try:
        f.need(win.find(), 'the window opened')
        f.need(stand.wait_shown(60), 'the window showed the result')
        time.sleep(1.0)
        take_picture(stand, win, 'start', out, pics)
        for w, h in [(1, 1), (100, 80), (640, 400), (6000, 4000), (1280, 720)]:
            win.set_inside(w, h)
            time.sleep(0.6)
            take_picture(stand, win, f'{w}x{h}', out, pics)
        rnd = random.Random(7)
        for _ in range(40):
            win.set_inside(rnd.choice([1, 50, 120, 400, 900, 1600, 2600, 5000]) + rnd.randint(0, 99),
                           rnd.choice([1, 40, 100, 300, 700, 1200, 1500, 3000]) + rnd.randint(0, 99))
            time.sleep(rnd.choice([0.0, 0.02, 0.05, 0.1]))
        time.sleep(0.6)
        take_picture(stand, win, 'after-storm', out, pics)
        win.set_inside(1280, 720)
        user32.ShowWindow(win.hwnd, SW_MAXIMIZE)
        time.sleep(0.8)
        take_picture(stand, win, 'maximized', out, pics)
        user32.ShowWindow(win.hwnd, SW_RESTORE)
        time.sleep(0.8)
        take_picture(stand, win, 'restored', out, pics)
        user32.ShowWindow(win.hwnd, SW_MINIMIZE)
        time.sleep(0.8)
        take_picture(stand, win, 'minimized', out, pics)['expect'] = 'refused'
        user32.ShowWindow(win.hwnd, SW_RESTORE)
        take_picture(stand, win, 'first-after-restore', out, pics)      # no wait: the first frame after restore
        user32.ShowWindow(win.hwnd, SW_MINIMIZE)
        time.sleep(0.5)
        user32.ShowWindow(win.hwnd, SW_MAXIMIZE)                        # straight from minimized to maximized
        take_picture(stand, win, 'min-to-max', out, pics)
        user32.ShowWindow(win.hwnd, SW_RESTORE)
        time.sleep(0.5)
        # off-screen: partly at negative x, fully off, partly at negative y, back
        x0, y0, _, _ = win.outer()
        for label, (x, y) in [('partly-left', (-700, 100)), ('fully-off', (-6000, -6000)), ('partly-up', (200, -400))]:
            win.move(x, y)
            time.sleep(0.6)
            rec = take_picture(stand, win, label, out, pics)
            rec['check_dark'] = label != 'fully-off' and label != 'partly-left' and label != 'partly-up'
        win.move(max(0, x0), max(0, y0))
        time.sleep(0.6)
        take_picture(stand, win, 'back-on-screen', out, pics)
        # a DPI change as Windows sends it when the window crosses to a 100% screen: WM_DPICHANGED with the
        # suggested rectangle (two thirds of the size), then back to 150%
        dpi = user32.GetDpiForWindow(win.hwnd)
        l, t, r, b = win.outer()
        for label, new, k in [('dpi-96', 96, 96 / dpi), ('dpi-back', dpi, 1.0)]:
            w0, h0 = (r - l), (b - t)
            rect = wintypes.RECT(l, t, l + round(w0 * k), t + round(h0 * k))
            win.send(WM_DPICHANGED, (new << 16) | new, ctypes.addressof(rect))
            time.sleep(0.6)
            take_picture(stand, win, label, out, pics)
        f.need(win.proc.poll() is None, 'the window is still running after all of it')
    finally:
        lines = end_case(f, stand, win)
    judge_pictures(f, pics, out)
    gl = [l for l in lines if l.startswith('opencascade:') or 'drawn again' in l or 'GL error' in l]
    (out / 'resize-gl-lines.txt').write_text('\n'.join(gl), encoding='utf-8')
    (out / 'resize-pictures.json').write_text(json.dumps([{k: (str(v) if isinstance(v, Path) else v) for k, v in p.items()}
                                                          for p in pics], indent=1), encoding='utf-8')
    return f


def away_from_cursor(win):
    """Put the window where the one real cursor is not, so only our made-up mouse messages reach it."""
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    l, t, r, b = win.outer()
    w, h = r - l, b - t
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    x = 0 if pt.x > sw / 2 else max(0, sw - w)
    y = 0 if pt.y > sh / 2 else max(0, sh - h)
    win.move(x, y)
    return [x, y]


def view_of(stand):
    a, _ = stand.call('state', wait=10)
    st = (a or {}).get('result') or {}
    v = st.get('view') or {}
    return dict(yaw=v.get('yaw'), pitch=v.get('pitch'), target=v.get('target'), seq=(st.get('lastClick') or {}).get('seq', 0))


def drag(win, x, y, dx, n=10):
    win.post(WM_MOUSEMOVE, 0, lparam(x, y))
    win.post(WM_LBUTTONDOWN, MK_LBUTTON, lparam(x, y))
    for i in range(1, n + 1):
        win.post(WM_MOUSEMOVE, MK_LBUTTON, lparam(x + i * dx, y))
        time.sleep(0.02)


def hover(win, x, y, dx, n=15):
    for i in range(1, n + 1):
        win.post(WM_MOUSEMOVE, 0, lparam(x + i * dx, y))
        time.sleep(0.02)


def lose_focus(win):
    """What a window gets when Alt+Tab (or a window that pops up) takes the keyboard while a button is held: it
    stops being active and loses the focus; the button is then let go over another window, so no button-up comes."""
    win.send(WM_NCACTIVATE, 0, 0)
    win.send(WM_ACTIVATE, 0, 0)                       # WA_INACTIVE
    win.send(WM_ACTIVATEAPP, 0, 0)
    win.send(WM_KILLFOCUS, 0, 0)


def case_focus(args, out):
    f = Facts('focus')
    stand, win = start_case(args, out, 'focus', size='1000x700')
    try:
        f.need(win.find(), 'the window opened')
        f.need(stand.wait_shown(60), 'the window showed the result')
        away_from_cursor(win)
        time.sleep(1.5)
        cx, cy = 500, 380
        v0 = view_of(stand)
        # a whole drag, let go: then moving with no button turns nothing (the baseline)
        drag(win, cx, cy, 12)
        win.post(WM_LBUTTONUP, 0, lparam(cx + 120, cy))
        time.sleep(0.4)
        v1 = view_of(stand)
        f.need(abs(v1['yaw'] - v0['yaw']) > 0.2, f"a left drag of 120 px turns the view (yaw {v0['yaw']:.3f} to {v1['yaw']:.3f})")
        hover(win, cx + 120, cy, -15)
        time.sleep(0.4)
        v2 = view_of(stand)
        f.need(abs(v2['yaw'] - v1['yaw']) < 1e-6, f"after the button is let go, moving the mouse turns nothing "
               f"(yaw {v1['yaw']:.4f} to {v2['yaw']:.4f})")
        # the same drag cut off by focus loss: the button-up never reaches the window
        drag(win, cx, cy, 12)
        time.sleep(0.3)
        v3 = view_of(stand)
        lose_focus(win)
        time.sleep(0.3)
        hover(win, cx + 120, cy, -15)                 # the hand comes back and moves the mouse, no button held
        time.sleep(0.4)
        v4 = view_of(stand)
        f.need(abs(v4['yaw'] - v3['yaw']) < 1e-6, f"after focus was lost mid-drag, moving the mouse with no button "
               f"held does not turn the view (yaw {v3['yaw']:.4f} to {v4['yaw']:.4f})")
        win.send(WM_SETFOCUS, 0, 0)
        win.send(WM_ACTIVATE, 1, 0)
        # a click (press and let go, no move) on the model still picks
        before = view_of(stand)['seq']
        win.post(WM_MOUSEMOVE, 0, lparam(cx, cy))
        win.post(WM_LBUTTONDOWN, MK_LBUTTON, lparam(cx, cy))
        win.post(WM_LBUTTONUP, 0, lparam(cx, cy))
        time.sleep(0.8)
        after = view_of(stand)['seq']
        f.need(after == before + 1, f'a click after it still picks (click count {before} to {after})')
        # and a drag after it turns and stops as before
        v5 = view_of(stand)
        drag(win, cx, cy, 12)
        win.post(WM_LBUTTONUP, 0, lparam(cx + 120, cy))
        time.sleep(0.4)
        v6 = view_of(stand)
        hover(win, cx + 120, cy, -15)
        time.sleep(0.4)
        v7 = view_of(stand)
        f.need(abs(v6['yaw'] - v5['yaw']) > 0.2 and abs(v7['yaw'] - v6['yaw']) < 1e-6,
               f"a drag after it turns ({v5['yaw']:.3f} to {v6['yaw']:.3f}) and stops when let go ({v7['yaw']:.4f})")
    finally:
        end_case(f, stand, win)
    return f


def case_minimized(args, out):
    """Minimized, the window waits (round 5): over 20 s minimized it uses under a quarter of that in CPU (a loop that
    spins takes a whole core, about 20 s); restored, it draws and answers a picture at the window's size."""
    f = Facts('minimized')
    stand, win = start_case(args, out, 'minimized', size='1000x700')
    pics = []
    try:
        f.need(win.find(), 'the window opened')
        f.need(stand.wait_shown(60), 'the window showed the result')
        time.sleep(1.0)
        user32.ShowWindow(win.hwnd, SW_MINIMIZE)
        time.sleep(1.0)
        f.need(bool(user32.IsIconic(win.hwnd)), 'the window is minimized')
        c0, t0 = win.counters()['cpu_s'], time.time()
        time.sleep(20)
        c1, secs = win.counters()['cpu_s'], time.time() - t0
        f.need(c1 - c0 < secs * 0.25, f'minimized for {secs:.1f} s, the window used {c1 - c0:.2f} s of CPU '
               f'(ceiling a quarter of the time)')
        user32.ShowWindow(win.hwnd, SW_RESTORE)
        time.sleep(0.8)
        rec = take_picture(stand, win, 'restored', out, pics)
        f.need(rec.get('size') == expected_size(win.inside()), f"restored, a picture at the window's size "
               f"({rec.get('size')} for inside {win.inside()})")
    finally:
        end_case(f, stand, win)
    return f


CASES = dict(resize=case_resize, focus=case_focus, minimized=case_minimized)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'life-window'))
    ap.add_argument('--exe', default=str(NATIVE / 'build' / 'Prometheus.exe'))
    ap.add_argument('--only', default='')
    args = ap.parse_args()
    if args.port == 8765:
        sys.exit("8765 is the owner's own app; pick another port.")
    if port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; pick a free port.')
    args.exe = Path(args.exe)
    if not args.exe.is_file():
        sys.exit(f'No {args.exe}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = [n for n in (args.only.split(',') if args.only else list(CASES)) if n]
    failed = 0
    summary = []
    for name in names:
        t0 = time.time()
        print(f'== {name}', flush=True)
        facts = CASES[name](args, out)
        bad = facts.bad()
        failed += bool(bad)
        line = f"{'PASS' if not bad else 'FAIL'}  {name:<9} {len(facts.items) - len(bad)}/{len(facts.items)} facts hold, {time.time() - t0:.0f} s"
        summary.append(line)
        print(line)
        for w, ok in facts.items:
            print(f"      {'ok ' if ok else 'NO '} {w}")
    print('\n'.join(summary))
    print(f'pictures, reports and logs in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
