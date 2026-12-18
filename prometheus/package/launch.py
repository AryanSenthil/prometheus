"""Start Prometheus with a session open. The start files of the shared folder call this with the folder's own Python.

    python -B prometheus/package/launch.py demo|box|endcap [port] [none]

"none" after the port starts the window with nothing open (the port may be "" for the usual one).

With no port it uses 8765, or the next free port if something else has that one. If this folder's own window is
already running, the session opens in it instead of in a second window. The window starts the tool server itself,
with this Python and the folder `sessions` beside `prometheus`, and stops it when the window closes.
Each run also writes `.mcp.json` in the folder, with this folder's own paths and the port in use, so Claude Code
opened in this folder drives this window.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / 'prometheus' / 'native' / 'build' / 'Prometheus.exe'
HOME = ROOT / 'sessions'
RUNNING = HOME / 'running.json'          # the port and process of the window this file last started
SESSIONS = {'demo': ('the nine-part demo', ROOT / 'prometheus' / 'demo' / 'session.json'),
            'box': ('the box', ROOT / 'prometheus' / 'demo' / 'usecases' / 'box' / 'session.json'),
            'endcap': ('the end cap', ROOT / 'prometheus' / 'demo' / 'usecases' / 'endcap' / 'session.json')}
DEFAULT_PORT = 8765


def say(words):
    print(words, flush=True)


def ask(port, tool=None, body=None, timeout=330):
    path = f'/tool/{tool}' if tool else '/tools'
    data = None if tool is None else json.dumps(body or {}).encode()
    request = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data,
                                     headers={'Content-Type': 'application/json'} if data else {})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read())


def who_has(port):
    """'free', 'prometheus' or 'other'."""
    try:
        answer = ask(port, timeout=5)
        return 'prometheus' if isinstance(answer.get('tools'), list) else 'other'
    except urllib.error.HTTPError:
        return 'other'
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as error:
        reason = getattr(error, 'reason', error)
        if isinstance(reason, ConnectionRefusedError) or 'refused' in str(reason).lower():
            return 'free'
        return 'other'
    except ValueError:
        return 'other'


def image_of(pid):
    """The program file of a running process, or None."""
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))         # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(len(buf))
        return buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else None
    finally:
        k.CloseHandle(h)


def listeners():
    """{port: process id} of every TCP port listening on this computer (IPv4)."""
    iphlp = ctypes.windll.iphlpapi
    size = ctypes.c_ulong(0)
    iphlp.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 3, 0)     # AF_INET, TCP_TABLE_OWNER_PID_LISTENER
    buf = ctypes.create_string_buffer(size.value + 4096)
    size = ctypes.c_ulong(len(buf))
    if iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), False, 2, 3, 0) != 0:
        return {}
    n = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ulong))[0]
    rows = ctypes.cast(ctypes.addressof(buf) + 4, ctypes.POINTER(ctypes.c_ulong * 6))
    out = {}
    for i in range(n):
        state, addr, port, raddr, rport, pid = rows[i]
        out[((port & 0xFF) << 8) | ((port >> 8) & 0xFF)] = pid
    return out


class _Entry(ctypes.Structure):
    _fields_ = [('dwSize', ctypes.c_ulong), ('cntUsage', ctypes.c_ulong), ('th32ProcessID', ctypes.c_ulong),
                ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', ctypes.c_ulong), ('cntThreads', ctypes.c_ulong),
                ('th32ParentProcessID', ctypes.c_ulong), ('pcPriClassBase', ctypes.c_long), ('dwFlags', ctypes.c_ulong),
                ('szExeFile', ctypes.c_wchar * 260)]


def parents():
    """{process id: parent process id} of every running process."""
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snap = k.CreateToolhelp32Snapshot(2, 0)                                # TH32CS_SNAPPROCESS
    out = {}
    if not snap or snap == ctypes.c_void_p(-1).value:
        return out
    try:
        e = _Entry()
        e.dwSize = ctypes.sizeof(_Entry)
        ok = k.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = e.th32ParentProcessID
            ok = k.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(e))
    finally:
        k.CloseHandle(ctypes.c_void_p(snap))
    return out


def same(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def who_holds(port, table, family):
    """Who answers on a port: 'free'; 'window' (this folder's tool server, started by this folder's window);
    'ours' (this folder's tool server with no window of this folder behind it); 'copy' (a Prometheus from somewhere
    else); 'other' (a program that is not Prometheus). The port itself is asked: which process listens on it, and
    whether that is this folder's own Python and window."""
    kind = who_has(port)
    if kind != 'prometheus':
        return kind
    pid = table.get(port)
    if pid is None or not same(image_of(pid), sys.executable):
        return 'copy'
    return 'window' if same(image_of(family.get(pid, 0)), str(EXE)) else 'ours'


def pick_port(asked):
    """The port to use and whether this folder's window is already on it."""
    table, family = listeners(), parents()
    for port in sorted(table):                    # one window per folder: if ours is up anywhere, use it
        if table[port] and same(image_of(table[port]), sys.executable) and \
                same(image_of(family.get(table[port], 0)), str(EXE)) and who_has(port) == 'prometheus':
            return port, True
    first = asked or DEFAULT_PORT
    for port in range(first, first + 40):
        kind = who_holds(port, table, family) if port in table or port == first else 'free'
        if kind in ('free', 'ours'):
            return port, False
        if port == first:
            if kind == 'copy':
                say(f'Another copy of Prometheus is on port {port}, so this one uses the next free port.')
            else:
                say(f'Port {port} is taken by another program, so Prometheus uses the next free port.')
    raise SystemExit(f'No free port from {first} to {first + 39}. Close some programs and try again.')


def write_mcp(port):
    """.mcp.json for Claude Code: this folder's Python and door, on the port the window uses. Only the prometheus
    entry is added or updated; other servers and keys stay (the same code as ./run start in a checkout: tool.py)."""
    sys.path.insert(0, str(ROOT / 'prometheus'))
    from tool import put_mcp_entry
    put_mcp_entry(ROOT / '.mcp.json', dict(command=Path(sys.executable).resolve().as_posix(),
                                           args=['-B', (ROOT / 'prometheus' / 'mcp.py').as_posix(), '--port', str(port)]))


def main(argv):
    which = argv[0] if argv else 'demo'
    if which not in SESSIONS:
        raise SystemExit(f'Say demo, box or endcap, not {which}.')
    title, session = SESSIONS[which]
    try:
        asked = int(argv[1]) if len(argv) > 1 and argv[1].strip() else None
    except ValueError:
        raise SystemExit(f'A port is a number, for example 8781, not {argv[1]}.')
    nothing = len(argv) > 2 and argv[2].strip().lower() == 'none'
    if not EXE.is_file():
        raise SystemExit(f'The window program is missing: {EXE}. Unzip the whole folder again.')
    HOME.mkdir(parents=True, exist_ok=True)

    started = time.time()
    port, running = pick_port(asked)
    if running:
        say(f'Prometheus is already running on port {port}.')
        if which == 'demo':
            # Start Prometheus.bat and ./run start leave what is open alone; the box and the end cap were asked for
            nothing = True
    else:
        say(f'Starting Prometheus on port {port} ...')
        flags = 0x00000008 | 0x00000200                  # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP
        window = subprocess.Popen([str(EXE), '--port', str(port), '--python', sys.executable, '--home', str(HOME)],
                                  cwd=str(ROOT), creationflags=flags, close_fds=True,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        RUNNING.write_text(json.dumps(dict(port=port, pid=window.pid)), encoding='utf-8')
        while who_has(port) != 'prometheus':
            if window.poll() is not None:
                log = EXE.parent / 'prometheus-native.log'
                raise SystemExit(f'The window closed while starting. What it wrote is in {log}.')
            if time.time() - started > 120:
                raise SystemExit(f'The tool server did not answer on port {port} within two minutes. '
                                 f'Its words are in {EXE.parent / f"helper-{port}.log"}.')
            time.sleep(0.3)
    write_mcp(port)
    if nothing and running:
        say('Nothing in it was changed.')
    elif nothing:
        say('Prometheus is open with nothing in it.')
    else:
        say(f'Opening {title} ...')
        answer = ask(port, 'open_file', {'path': str(session)})
        if 'error' in answer:
            raise SystemExit(f'Prometheus could not open {title}: {answer.get("say") or answer["error"]}')
        say(answer.get('say', ''))
    say(f'Ready in {time.time() - started:.0f} seconds. You can close this black window; Prometheus stays open.')
    say('Claude Code opened in this folder drives this window (the "prometheus" tools, port %d).' % port)
    time.sleep(2)


if __name__ == '__main__':
    main(sys.argv[1:])
