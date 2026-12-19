"""The port of this copy of Prometheus: where it is written down, who holds a port, and choosing one.

A copy's port lives in `.prometheus-port` at the top of the copy, beside `.mcp.json` (both git-ignored). Setup
chooses it once and writes both; the first start of a shared folder, which has no setup run, does the same. Every
start reads it (`./run start`, launch.py, and app.py, tool.py and mcp.py when given no --port); --port on a command
line still wins. A book per user, %LOCALAPPDATA%\\Prometheus\\ports.json, says which copy wrote down which port, so a
second copy on the same PC never takes the first one's port, running or not.

    python -B prometheus/ports.py choose [--root <copy>] [--app <app folder>] [--range 8765-8799] [--again <words>]
    python -B prometheus/ports.py check  [--root <copy>] [--app <app folder>] [--again <words>]
    python -B prometheus/ports.py enlist [--root <copy>]
    python -B prometheus/ports.py who <port>

choose is setup's port step: it keeps the recorded port while it is free or held by this copy's own tool server,
and otherwise takes the first free port of the range that no other copy wrote down (8765 first when it is in the
range), then writes it down. check changes nothing. enlist puts this copy back in the book under the port it has
written down, unless another copy holds that entry (every start does the same, so a copy whose folder moved, or a
lost book, is known again at its next start). Each prints one JSON line: {"ok": ..., "port": ..., "say": ...}.

For tests, two environment variables: PROMETHEUS_PORT_RANGE=8787-8789 (the range to choose from; --range wins) and
PROMETHEUS_PORT_BOOK=<file> (the book, instead of the one in %LOCALAPPDATA%). Standard library only.
"""
import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

FILE = '.prometheus-port'
RANGE = (8765, 8799)
PREFERRED = 8765
AGAIN = 'run setup again in this folder (./setup.bat, or ./setup.sh in Git Bash) to give this copy another port'


class PortError(Exception):
    """A port cannot be used; the message says who holds it and what to do."""


# ---------------------------------------------------------------- where the port is written down

def same(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def text_of(path):
    """A small text file as text, whatever wrote it: UTF-8 with or without a byte-order mark (Notepad, PowerShell 7,
    Out-File -Encoding utf8), or UTF-16 with its mark (Windows PowerShell's `>`)."""
    data = Path(path).read_bytes()
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16')
    return data.decode('utf-8-sig')


def recorded(root):
    """The port in <root>/.prometheus-port, or None. Whitespace around it and a byte-order mark are fine."""
    try:
        port = int(text_of(Path(root) / FILE).split()[0])
        return port if 0 < port < 65536 else None
    except (OSError, ValueError, IndexError):
        return None


def mcp_port(root):
    """The port in <root>/.mcp.json (the prometheus entry's --port), or None."""
    try:
        args = json.loads(text_of(Path(root) / '.mcp.json'))['mcpServers']['prometheus']['args']
        return int(args[args.index('--port') + 1])
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def port_range(text=None):
    """(first, last): from the words '8787-8789', else PROMETHEUS_PORT_RANGE, else 8765 to 8799."""
    text = (text or os.environ.get('PROMETHEUS_PORT_RANGE') or '').strip()
    if not text:
        return RANGE
    m = re.fullmatch(r'(\d+)\s*(?:-\s*(\d+))?', text)
    if not m:
        raise PortError(f'A port range is two numbers with a dash, for example 8787-8789, not "{text}".')
    lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
    if not 1024 <= lo <= hi <= 65535:
        raise PortError(f'The port range {text} must run upwards, within 1024 to 65535.')
    return lo, hi


def book_path():
    if os.environ.get('PROMETHEUS_PORT_BOOK'):
        return Path(os.environ['PROMETHEUS_PORT_BOOK'])
    return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'Prometheus' / 'ports.json'


def read_book():
    """{port: copy folder}. An entry whose folder no longer has that port written down is dropped (a deleted or
    re-set-up copy)."""
    try:
        raw = json.loads(text_of(book_path()))
    except (OSError, ValueError):
        return {}
    out = {}
    for key, folder in (raw.items() if isinstance(raw, dict) else []):
        try:
            port = int(key)
        except ValueError:
            continue
        if isinstance(folder, str) and recorded(folder) == port:
            out[port] = folder
    return out


def booked_by(port, root):
    """The other copy that wrote this port down, or None."""
    folder = read_book().get(port)
    return None if folder is None or same(folder, root) else folder


def write_book(book):
    path = book_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f'.{os.getpid()}.tmp')
    temp.write_text(json.dumps({str(p): f for p, f in sorted(book.items())}, indent=1) + '\n', encoding='utf-8')
    os.replace(temp, path)


def remember(root, port):
    """Write the port into <root>/.prometheus-port and into the book (this copy's earlier entry goes)."""
    root = Path(root).resolve()
    (root / FILE).write_text(f'{port}\n', encoding='utf-8')
    book = {p: f for p, f in read_book().items() if not same(f, root)}
    book[port] = str(root)
    write_book(book)


def enlist(root, port=None):
    """Put this copy in the book under its port (the one written down, unless given), and drop its other entries,
    unless another copy holds that entry. Every start calls this, so a copy whose folder moved, or a lost book, is
    known again at its next start. Returns True when the book has this copy under the port; writes only on a change."""
    root = Path(root).resolve()
    port = port or recorded(root)
    if not port:
        return False
    book = read_book()
    holder = book.get(port)
    if holder is not None and not same(holder, root):
        return False
    if holder is not None and not any(same(f, root) for p, f in book.items() if p != port):
        return True                                      # already known, under this folder name: nothing to write
    book = {p: f for p, f in book.items() if not same(f, root)}
    book[port] = str(root)
    write_book(book)
    return True


# ---------------------------------------------------------------- who holds a port (Windows)

class _Row4(ctypes.Structure):
    _fields_ = [('state', ctypes.c_ulong), ('addr', ctypes.c_ulong), ('port', ctypes.c_ulong),
                ('raddr', ctypes.c_ulong), ('rport', ctypes.c_ulong), ('pid', ctypes.c_ulong)]


class _Row6(ctypes.Structure):
    _fields_ = [('addr', ctypes.c_ubyte * 16), ('scope', ctypes.c_ulong), ('port', ctypes.c_ulong),
                ('raddr', ctypes.c_ubyte * 16), ('rscope', ctypes.c_ulong), ('rport', ctypes.c_ulong),
                ('state', ctypes.c_ulong), ('pid', ctypes.c_ulong)]


def listeners():
    """{port: [process ids]} of every listening TCP socket on this computer, IPv4 and IPv6, any address. (A program
    on 0.0.0.0 does not stop another from binding 127.0.0.1 on Windows, so trying to bind cannot tell.)"""
    if os.name != 'nt':
        return {}
    iphlp = ctypes.windll.iphlpapi
    out = {}
    for family, row in ((2, _Row4), (23, _Row6)):            # AF_INET, AF_INET6; table 3 = OWNER_PID_LISTENER
        for _ in range(3):
            size = ctypes.c_ulong(0)
            iphlp.GetExtendedTcpTable(None, ctypes.byref(size), False, family, 3, 0)
            buf = ctypes.create_string_buffer(size.value + 8192)
            size = ctypes.c_ulong(len(buf))
            if iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), False, family, 3, 0) == 0:
                break
        else:
            continue
        n = ctypes.c_ulong.from_buffer(buf).value
        for r in (row * n).from_buffer(buf, ctypes.sizeof(ctypes.c_ulong)):
            port = socket.ntohs(r.port & 0xFFFF)
            out.setdefault(port, [])
            if r.pid not in out[port]:
                out[port].append(r.pid)
    return out


def _kernel32():
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    return k


def image_of(pid):
    """The program file of a running process, or None."""
    if os.name != 'nt' or not pid:
        return None
    k = _kernel32()
    h = k.OpenProcess(0x1000, False, int(pid))                # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(len(buf))
        return buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else None
    finally:
        k.CloseHandle(h)


def command_line(pid):
    """The command line of a running process, or None when Windows will not say."""
    if os.name != 'nt' or not pid:
        return None
    k, ntdll = _kernel32(), ctypes.windll.ntdll
    ntdll.NtQueryInformationProcess.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
                                                ctypes.POINTER(ctypes.c_ulong)]
    h = k.OpenProcess(0x1000, False, int(pid))
    if not h:
        return None
    try:
        length = ctypes.c_ulong(0)
        ntdll.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(length))          # ProcessCommandLineInformation
        buf = ctypes.create_string_buffer(length.value or 4096)
        if ntdll.NtQueryInformationProcess(h, 60, buf, len(buf), ctypes.byref(length)):
            return None
        chars = ctypes.c_ushort.from_buffer(buf).value // 2
        text_at = ctypes.c_void_p.from_buffer(buf, ctypes.sizeof(ctypes.c_void_p)).value
        return ctypes.wstring_at(text_at, chars) if text_at else None
    except (OSError, ValueError):
        return None
    finally:
        k.CloseHandle(h)


def name_of(pid):
    """The program's file name (python.exe, LogiPluginService.exe), from Windows or else from tasklist."""
    image = image_of(pid)
    if image:
        return os.path.basename(image)
    if pid == 4:
        return 'System'
    try:
        line = subprocess.run(['tasklist', '/FI', f'PID eq {int(pid)}', '/FO', 'CSV', '/NH'], capture_output=True,
                              text=True, timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        m = re.match(r'\s*"([^"]+)"', line or '')
        if m:
            return m.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return 'a program Windows does not name'


def parents():
    """{process id: parent process id} of every running process."""
    if os.name != 'nt':
        return {}

    class Entry(ctypes.Structure):
        _fields_ = [('dwSize', ctypes.c_ulong), ('cntUsage', ctypes.c_ulong), ('th32ProcessID', ctypes.c_ulong),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', ctypes.c_ulong), ('cntThreads', ctypes.c_ulong),
                    ('th32ParentProcessID', ctypes.c_ulong), ('pcPriClassBase', ctypes.c_long), ('dwFlags', ctypes.c_ulong),
                    ('szExeFile', ctypes.c_wchar * 260)]
    k = _kernel32()
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snap = k.CreateToolhelp32Snapshot(2, 0)                                 # TH32CS_SNAPPROCESS
    out = {}
    if not snap or snap == ctypes.c_void_p(-1).value:
        return out
    try:
        e = Entry()
        e.dwSize = ctypes.sizeof(Entry)
        ok = k.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = e.th32ParentProcessID
            ok = k.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(e))
    finally:
        k.CloseHandle(ctypes.c_void_p(snap))
    return out


APP_QUOTED = re.compile(r'"([^"]+?)[\\/]prometheus[\\/]app\.py"', re.IGNORECASE)
APP_BARE = re.compile(r'(?:^|\s)([^\s"]+?)[\\/]prometheus[\\/]app\.py(?=\s|$)', re.IGNORECASE)


def app_folder_in(line):
    """The copy folder of a Prometheus tool server, from its command line (…\\prometheus\\app.py --port N), or None."""
    m = APP_QUOTED.search(line or '') or APP_BARE.search(line or '')
    return m.group(1).strip() if m else None


def answers_tools(port, timeout=3):
    """'prometheus' when a Prometheus tool server answers /tools on the port, 'other' when something else answers,
    'none' when nothing does."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/tools', timeout=timeout) as answer:
            doc = json.loads(answer.read())
        return 'prometheus' if isinstance(doc, dict) and isinstance(doc.get('tools'), list) else 'other'
    except urllib.error.HTTPError:
        return 'other'
    except ValueError:
        return 'other'
    except (urllib.error.URLError, OSError):
        return 'none'


def copy_of(folder):
    """The copy an app folder belongs to: a checkout runs the ready-built app in <checkout>\\runtime\\<name>."""
    folder = Path(folder)
    return folder.parent.parent if folder.parent.name.lower() == 'runtime' else folder


def own(kind, holder):
    """True when the holder is this copy's own Prometheus: its tool server ('ours'), or the other app of the same
    folder (a checkout's prometheus\\app.py and its ready-built app in runtime\\)."""
    return kind == 'ours' or (kind == 'copy' and bool(holder and holder.get('mine')))


def state(port, app=None, table=None):
    """(kind, holder) for a port. kind: 'free'; 'ours' (this copy's own tool server: its command line runs
    <app>/prometheus/app.py); 'copy' (the tool server of another Prometheus copy); 'other' (any other program);
    'reserved' (nothing listens, but Windows refuses the port). holder: {pid, name, line, folder, mine} or None;
    mine is True when the holder is a Prometheus of the same folder as app (a checkout and its runtime\\<name>)."""
    table = listeners() if table is None else table
    pids = [p for p in table.get(port, []) if p != os.getpid()] or table.get(port, [])
    if not pids:
        s = socket.socket()
        try:
            s.bind(('127.0.0.1', port))
            return 'free', None
        except OSError:
            return 'reserved', None
        finally:
            s.close()
    pid = pids[0]
    line = command_line(pid) or ''
    holder = dict(pid=pid, name=name_of(pid), line=line, folder=app_folder_in(line))
    holder['mine'] = bool(app and holder['folder'] and same(copy_of(holder['folder']), copy_of(app)))
    if app and holder['folder'] and same(holder['folder'], app):
        return 'ours', holder
    if holder['folder'] or answers_tools(port) == 'prometheus':
        return 'copy', holder
    return 'other', holder


def taken_words(port, kind, holder, again=AGAIN):
    """Who holds the port, and what to do (with again=None: only who holds it, with no full stop)."""
    if kind == 'reserved':
        who = (f'Port {port} is not free: no program listens on it, but Windows refuses it (Windows keeps some ports '
               f'for itself)')
        return who if again is None else f'{who}. Wait a minute and try again, or {again}.'
    name = f'{holder["name"]} (process {holder["pid"]})'
    if kind == 'ours':
        who = f'Port {port} is held by this copy\'s own Prometheus tool server, {name}'
        return who if again is None else who + '.'
    if kind == 'copy' and holder.get('mine'):
        who = f'Port {port} is held by this folder\'s own Prometheus, run from {holder["folder"]}: {name}'
        return who if again is None else f'{who}. It is running already: use it (./run start joins it), or close its window first.'
    if kind == 'copy':
        where = f', from the copy in {holder["folder"]}' if holder.get('folder') else ''
        who = f'Port {port} is held by another copy of Prometheus: {name}{where}'
        return who if again is None else f'{who}. Close that copy\'s window, or {again}.'
    who = f'Port {port} is held by another program: {name}'
    return who if again is None else f'{who}. Stop that program, or {again}.'


# ---------------------------------------------------------------- choosing

def choose(root, app=None, span=None, again=AGAIN):
    """Setup's port step. Returns (port, words); writes the port down. Keeps the recorded port (or, for a copy set up
    before ports were written down, the one in .mcp.json) while it is free or this copy's own; otherwise takes the
    first free port of the range that no other copy wrote down. Raises PortError when there is none."""
    root = Path(root).resolve()
    app = Path(app).resolve() if app else root
    lo, hi = span or port_range()
    table = listeners()
    book = read_book()
    notes, tried = [], set()

    def other_copy(p):
        folder = book.get(p)
        return None if folder is None or same(folder, root) else folder

    for port, where in ((recorded(root), 'this copy\'s port'), (mcp_port(root), 'the port in .mcp.json')):
        if not port or port in tried:
            continue
        tried.add(port)
        if other_copy(port):
            notes.append(f'{where[0].upper()}{where[1:]}, {port}, is written down by another copy, in {other_copy(port)}.')
            continue
        kind, holder = state(port, app, table)
        if kind in ('free', 'ours'):
            remember(root, port)
            running = ' Its tool server is running on it now.' if kind == 'ours' else ''
            return port, ' '.join(notes + [f'This copy keeps port {port}.{running}'])
        notes.append(f'{where[0].upper()}{where[1:]} cannot be kept: '
                     f'{taken_words(port, kind, holder, again=None)}, so this copy takes another.')
    order = ([PREFERRED] if lo <= PREFERRED <= hi else []) + [p for p in range(lo, hi + 1) if p != PREFERRED]
    for port in order:
        if port in tried or other_copy(port):
            continue
        kind, holder = state(port, app, table)
        if kind in ('free', 'ours'):
            remember(root, port)
            return port, ' '.join(notes + [f'This copy now uses port {port}.'])
    raise PortError(' '.join(notes + [f'No port from {lo} to {hi} is free and unclaimed by another copy. Close some '
                                      f'programs, or give setup another range (-PortRange 8800-8830).']))


def check(root, app=None, again=AGAIN):
    """(ok, port, words), changing nothing: is this copy's port written down, its own, free or this copy's own, and
    the one in .mcp.json?"""
    root = Path(root).resolve()
    app = Path(app).resolve() if app else root
    port = recorded(root)
    if port is None:
        return False, None, f'not chosen yet (no {FILE}); setup chooses one'
    other = booked_by(port, root)
    if other:
        return False, port, f'{port} is written down by another copy too, in {other}; {again}'
    in_mcp = mcp_port(root)
    if in_mcp is not None and in_mcp != port:
        return False, port, f'{port} in {FILE}, but .mcp.json says {in_mcp}; run setup again to set .mcp.json right'
    kind, holder = state(port, app)
    if kind == 'free':
        return True, port, f'{port} ({FILE}), free'
    if kind == 'ours':
        return True, port, f'{port} ({FILE}), in use by this copy\'s own tool server'
    return False, port, taken_words(port, kind, holder, again)


def main(argv):
    def option(name, default=None):
        if name in argv:
            i = argv.index(name)
            value = argv[i + 1] if i + 1 < len(argv) else default
            del argv[i:i + 2]
            return value
        return default

    root = option('--root') or str(Path(__file__).resolve().parents[1])
    app = option('--app') or root
    span = option('--range')
    again = option('--again') or AGAIN
    try:
        if argv[:1] == ['choose']:
            port, words = choose(root, app, port_range(span), again)
            out = dict(ok=True, port=port, say=words)
        elif argv[:1] == ['enlist']:
            port = recorded(root)
            ok = enlist(root, port)
            out = dict(ok=ok, port=port, say=f'This copy is in the book under port {port}.' if ok else
                       'Nothing written down to enlist.' if not port else f'Port {port} is in the book under another copy.')
        elif argv[:1] == ['check']:
            ok, port, words = check(root, app, again)
            out = dict(ok=ok, port=port, say=words)
        elif argv[:1] == ['who'] and len(argv) == 2:
            port = int(argv[1])
            kind, holder = state(port, app)
            out = dict(ok=kind == 'free', port=port, kind=kind, say=f'Port {port} is free.' if kind == 'free'
                       else taken_words(port, kind, holder, again), holder=holder)
        else:
            raise SystemExit(__doc__)
    except PortError as error:
        out = dict(ok=False, port=None, say=str(error))
    except OSError as error:
        out = dict(ok=False, port=None, say=f'The port could not be written down: {error}')
    print(json.dumps(out))
    return 0 if out['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
