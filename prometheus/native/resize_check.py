"""Does the window keep drawing its view through resizes, and answer pictures? (tester comment C-005)

    python -B prometheus/native/resize_check.py --port 8809 [--exe FILE] [--out DIR] [--part FILE]
                                                [--steps a,b,...] [--start WxH] [--keep]
                                                [--window-test KEY=VALUE]  (passed to the window as --test)

Starts a test tool server on the port (its sessions and feedback inside the out folder, never the real ones), starts
the window joined to it, opens the part (default: the end cap demo) and sets the pull +Z in that test session, then
for each step changes the window as a hand would and asks the picture tool:

  WxH       the inside to that size, through SetWindowPos
  storm     30 random sizes from 400 x 300 to 2400 x 1300, 20 to 300 ms apart (a fixed seed)
  drag      Windows' own sizing loop, as when a hand holds the border (started by keyboard: the window menu's Size,
            then arrow keys, then Enter): the inside grows by about 336 px each way. A picture is asked and the
            screen captured while the border is still held; then a picture after it is let go.
  max, restore, min

Every picture is saved in the out folder and its dark share measured: the share of pixels with all three channels
under 40. The view's background is light grey, so a dark share over 20% in the picture's middle third means the
view went black. Exit 0 when every picture came back within 5 s and none is dark, and a picture asked while
minimized was answered at once (the window says it is minimized) rather than after the tool server's 20 s.
The measuring uses Windows' System.Drawing through PowerShell (Windows only, nothing installed).
The window's real cursor is not moved by this script; the keyboard sizing loop moves it to the window's corner
while it runs, as Windows does for a keyboard resize.
"""
import base64, ctypes, json, os, random, struct, subprocess, sys, threading, time, urllib.request
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


port = int(arg('--port', '0'))
if not port or port == 8765:
    raise SystemExit('Give a test port with --port (not 8765, the owner\'s app).')
exe = Path(arg('--exe', str(HERE / 'build' / 'Prometheus.exe')))
out = Path(arg('--out', str(HERE / 'build' / f'resize-check-{port}')))
part = Path(arg('--part', str(ROOT / 'prometheus' / 'demo' / 'usecases' / 'endcap' / 'endcap.step')))
start_w, start_h = (int(v) for v in arg('--start', '1280x720').split('x'))
order = arg('--steps', 'storm,drag,max,restore,min,restore,drag,700x420,1280x720').split(',')
out.mkdir(parents=True, exist_ok=True)

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))     # per-monitor aware: sizes are real pixels


def ask(path, body=None, timeout=60):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data,
                                 headers={'Content-Type': 'application/json'} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as a:
        return json.loads(a.read())


log = {'exe': str(exe), 'part': part.name, 'steps': []}
server = subprocess.Popen([sys.executable, '-B', str(ROOT / 'prometheus' / 'app.py'), '--port', str(port),
                           '--home', str(out / 'home'), '--feedback', str(out / 'feedback')], cwd=str(ROOT),
                          stdout=open(out / 'server.log', 'w'), stderr=subprocess.STDOUT, creationflags=0x08000000)
for _ in range(100):
    try:
        ask('/tools', timeout=1)
        break
    except OSError:
        time.sleep(0.3)
tests = [w for i, a in enumerate(sys.argv) if a == '--window-test' for w in ('--test', sys.argv[i + 1])]
window = subprocess.Popen([str(exe), '--port', str(port), '--size', f'{start_w}x{start_h}',
                           '--report', str(out / 'window-report.json')] + tests, cwd=str(ROOT))
hwnd = None
for _ in range(100):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        if pid.value == window.pid and cls.value == 'PrometheusWindow':
            found.append(h)
        return True
    user32.EnumWindows(each, 0)
    if found:
        hwnd = found[0]
        break
    time.sleep(0.2)


def inside():
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    return [r.right, r.bottom]


def set_inside(w, h):
    user32.ShowWindow(hwnd, 9)
    wr, cr = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(wr))
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    user32.SetWindowPos(hwnd, None, 0, 0, w + (wr.right - wr.left) - cr.right, h + (wr.bottom - wr.top) - cr.bottom,
                        0x0002 | 0x0004 | 0x0010)


def picture(name):
    rec = {'name': name, 'inside': inside()}
    t = time.time()
    try:
        a = ask('/tool/picture', {}, timeout=40)
        if a.get('image'):
            f = out / f"{len(log['steps']):02d}-{name}.jpg"
            f.write_bytes(base64.b64decode(a['image']))
            rec['file'] = f.name
        else:
            rec['say'] = a.get('say')
    except OSError as e:
        rec['error'] = repr(e)[:200]
    rec['seconds'] = round(time.time() - t, 2)
    return rec


def screen(name):
    """What the screen shows over the window's inside (as a person sees it), as a BMP."""
    w, h = inside()
    if w <= 0 or h <= 0:
        return None
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    sdc = user32.GetDC(None)
    mdc = gdi32.CreateCompatibleDC(sdc)
    bmp = gdi32.CreateCompatibleBitmap(sdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    gdi32.BitBlt(mdc, 0, 0, w, h, sdc, pt.x, pt.y, 0x00CC0020)
    head = struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(((w * 3 + 3) & ~3) * h)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.create_string_buffer(head, 44), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(None, sdc)
    f = out / f"{len(log['steps']):02d}-{name}-screen.bmp"
    f.write_bytes(b'BM' + struct.pack('<IHHI', 54 + len(buf.raw), 0, 0, 54) + head + buf.raw)
    return f.name


def drag():
    user32.SetForegroundWindow(hwnd)
    user32.PostMessageW(hwnd, 0x0112, 0xF000, 0)                 # WM_SYSCOMMAND, SC_SIZE
    time.sleep(0.4)
    for k in (0x27, 0x28):                                        # right, down: the bottom right corner
        user32.PostMessageW(hwnd, 0x0100, k, 0)
        time.sleep(0.1)
    for _ in range(20):
        user32.PostMessageW(hwnd, 0x0100, 0x27, 0)
        user32.PostMessageW(hwnd, 0x0100, 0x28, 0)
        time.sleep(0.04)
    time.sleep(0.5)
    held = {}
    th = threading.Thread(target=lambda: held.update(picture('held')))
    th.start()
    time.sleep(1.5)
    shot = screen('held')
    th.join(timeout=3.5)
    answered_while_held = not th.is_alive()
    user32.PostMessageW(hwnd, 0x0100, 0x0D, 0)                    # Enter: let go
    th.join(timeout=40)
    held.update({'answered_while_held': answered_while_held, 'screen': shot})
    log['steps'].append(held)
    print(json.dumps(held), flush=True)


def storm():
    rnd = random.Random(5)
    for _ in range(30):
        set_inside(rnd.randint(400, 2400), rnd.randint(300, 1300))
        time.sleep(rnd.choice([0.02, 0.05, 0.1, 0.3]))


time.sleep(3)
a = ask('/tool/open_file', {'path': str(part)}, timeout=300)
log['open_file'] = a.get('say')
a = ask('/tool/set_pull', {'direction': [0, 0, 1]}, timeout=300)
log['set_pull'] = a.get('say')
print(log['open_file'], '/', log['set_pull'], flush=True)
time.sleep(5)
rec = picture('start')
log['steps'].append(rec)
print(json.dumps(rec), flush=True)
for step in order:
    if step == 'drag':
        drag()
    elif step == 'storm':
        storm()
    elif step == 'max':
        user32.ShowWindow(hwnd, 3)
    elif step == 'restore':
        user32.ShowWindow(hwnd, 9)
    elif step == 'min':
        user32.ShowWindow(hwnd, 6)
    else:
        set_inside(*(int(v) for v in step.split('x')))
    time.sleep(1.5)
    rec = picture(step)
    rec['screen'] = screen(step) if step != 'min' else None
    log['steps'].append(rec)
    print(json.dumps(rec), flush=True)

log['window_alive'] = window.poll() is None
if '--keep' not in sys.argv:
    user32.PostMessageW(hwnd, 0x0010, 0, 0)
    try:
        window.wait(15)
    except subprocess.TimeoutExpired:
        window.kill()
    server.terminate()

# the dark share of every picture and screen capture
PS = r'''
param([string]$dir)
Add-Type -AssemblyName System.Drawing
Get-ChildItem (Join-Path $dir "*") -Include *.jpg,*.bmp | ForEach-Object {
  $b = [System.Drawing.Bitmap]::new($_.FullName)
  $d = $b.LockBits((New-Object System.Drawing.Rectangle 0, 0, $b.Width, $b.Height), 1, 137224)
  $bytes = New-Object byte[] ($d.Stride * $b.Height)
  [System.Runtime.InteropServices.Marshal]::Copy($d.Scan0, $bytes, 0, $bytes.Length)
  $b.UnlockBits($d)
  $n = 0; $k = 0; $nm = 0; $km = 0
  for ($y = 0; $y -lt $b.Height; $y += 3) { for ($x = 0; $x -lt $b.Width; $x += 3) {
    $i = $y * $d.Stride + $x * 3
    $dark = ($bytes[$i] -lt 40) -and ($bytes[$i+1] -lt 40) -and ($bytes[$i+2] -lt 40)
    $n++; if ($dark) { $k++ }
    if ($x -gt $b.Width/3 -and $x -lt 2*$b.Width/3 -and $y -gt $b.Height/3 -and $y -lt 2*$b.Height/3) { $nm++; if ($dark) { $km++ } }
  } }
  "{0}|{1}|{2}" -f $_.Name, ($k/$n), ($km/[Math]::Max(1,$nm))
  $b.Dispose()
}
'''
ps = out / 'dark.ps1'
ps.write_text(PS, encoding='utf-8')
dark = {}
lines = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(ps), str(out)],
                       capture_output=True, text=True).stdout.split('\n')
for line in lines:
    if line.count('|') == 2:
        name, whole, middle = line.strip().split('|')
        dark[name] = (float(whole), float(middle))
bad = []
for rec in log['steps']:
    for key in ('file', 'screen'):
        if rec.get(key) in dark:
            rec[key + '_dark'] = [round(v, 4) for v in dark[rec[key]]]
            if dark[rec[key]][1] > 0.2:
                bad.append(f"{rec[key]} is {dark[rec[key]][1]:.0%} dark in its middle")
    if rec['name'] == 'min':
        if rec['seconds'] > 5:
            bad.append(f"the picture while minimized took {rec['seconds']} s")
    elif not rec.get('file'):
        bad.append(f"no picture at step {rec['name']}: {rec.get('say') or rec.get('error')}")
    elif rec['seconds'] > 5:
        bad.append(f"the picture at step {rec['name']} took {rec['seconds']} s")
    if rec['name'] == 'held' and not rec.get('answered_while_held'):
        bad.append('the picture asked while the border was held waited until it was let go')
log['problems'] = bad
(out / 'run.json').write_text(json.dumps(log, indent=1), encoding='utf-8')
print()
for rec in log['steps']:
    d = rec.get('file_dark')
    print(f"{rec['name']:<10} inside {rec['inside'][0]:>4}x{rec['inside'][1]:<4}  picture {rec['seconds']:>5.2f} s  "
          + (f"dark {d[0]:6.1%} (middle {d[1]:6.1%})" if d else (rec.get('say') or rec.get('error') or '')[:90]))
print('\n' + ('PASS: every picture came back and none is dark.' if not bad else 'FAIL:\n  ' + '\n  '.join(bad)))
print(f'Pictures and run.json in {out}')
sys.exit(1 if bad else 0)
