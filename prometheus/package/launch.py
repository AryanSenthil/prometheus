"""Start Prometheus with a session open. The start files of the shared folder call this with the folder's own Python,
and so does ./run start in a checkout, with PROMETHEUS_APP naming the ready-built copy it runs (runtime\\<name>).

    python -B prometheus/package/launch.py demo|box|endcap [port] [none]

"none" after the port starts the window with nothing open (the port may be "" for this copy's own).

The port: this copy's own, in .prometheus-port at the top of the folder (setup writes it; see prometheus/ports.py).
A shared folder's first start, which had no setup, chooses one the same way and writes it down. A port given here
becomes this copy's own: it is written in .prometheus-port, the book and .mcp.json before the window starts, so the
window, both doors and Claude Code all use it; a port another copy wrote down is refused. Every start puts this copy
back in the book under its port, so a copy whose folder moved, or a lost book, is known again.
If another program holds the port, this says which one and what to do, and stops: it never moves to a port that
.mcp.json does not know. If this copy's own tool server holds it, the window joins it. If this folder's own window is
already running, the session opens in it instead of in a second window. The window starts the tool server itself,
with this Python and the folder `sessions` beside `prometheus`, and stops it when the window closes.
Each run also writes `.mcp.json` at the top of the folder, with this copy's paths and the port in use, so Claude
Code opened in this folder drives this window.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]                       # this copy: .prometheus-port and .mcp.json live here
APP = Path(os.environ.get('PROMETHEUS_APP') or ROOT).resolve()   # the app it runs: ROOT itself, or runtime\<name> in a checkout
sys.path.insert(0, str(ROOT / 'prometheus'))
import ports                                                      # noqa: E402
from tool import put_mcp_entry                                    # noqa: E402

EXE = APP / 'prometheus' / 'native' / 'build' / 'Prometheus.exe'
HOME = APP / 'sessions'
RUNNING = HOME / 'running.json'          # the port and process of the window this file last started
SESSIONS = {'demo': ('the nine-part demo', APP / 'prometheus' / 'demo' / 'session.json'),
            'box': ('the box', APP / 'prometheus' / 'demo' / 'usecases' / 'box' / 'session.json'),
            'endcap': ('the end cap', APP / 'prometheus' / 'demo' / 'usecases' / 'endcap' / 'session.json')}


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
    """'free' (nothing answers), 'prometheus' or 'other'."""
    found = ports.answers_tools(port, timeout=5)
    return 'free' if found == 'none' else found


def our_window(table, family):
    """The port of this copy's tool server that runs under this copy's window, or None (one window per folder)."""
    for port, pids in sorted(table.items()):
        for pid in pids:
            if ports.same(ports.app_folder_in(ports.command_line(pid)), APP) and \
                    ports.same(ports.image_of(family.get(pid, 0)), EXE):
                return port
    return None


def pick_port(asked):
    """(port, running): the port to use, and whether this folder's window is already on it. Stops, saying who holds
    the port and what to do, when another program has it."""
    table, family = ports.listeners(), ports.parents()
    own = ports.recorded(ROOT)
    running = our_window(table, family)
    if running:
        if own and own != running:
            # the port file was changed while the window ran: the doors read the file, so they would miss the window
            raise SystemExit(f'This folder\'s window is open on port {running}, but this copy\'s port is {own} '
                             f'({ports.FILE}), so the tools cannot reach it. Close the window, then start again.')
        if asked and asked != running:
            say(f'This folder\'s window is already open on port {running}, not {asked}; it stays there until it is closed.')
        if own is None and not ports.booked_by(running, ROOT):
            ports.remember(ROOT, running)     # the port file was deleted while the window ran: write it back
        else:
            ports.enlist(ROOT, running)
        return running, True
    if asked and asked != own:
        return take(asked, own, table), False
    port = own
    if port is None or ports.booked_by(port, ROOT):
        # the first start of a copy that had no setup (a shared folder), or a folder copied with another's port file
        try:
            port, words = ports.choose(ROOT, APP)
        except ports.PortError as error:
            raise SystemExit(f'Prometheus did not start. {error}')
        say(words)
        table = ports.listeners()
    kind, holder = ports.state(port, APP, table)
    if kind in ('free', 'ours'):
        ports.enlist(ROOT, port)          # a copy whose folder moved, or a lost book: known again from now on
        return port, False
    raise SystemExit(f'Prometheus did not start. {ports.taken_words(port, kind, holder)}')


def take(asked, own, table):
    """A port given on the command line that is not this copy's: it becomes this copy's port, written in
    .prometheus-port, the book and .mcp.json at once, so every door agrees. Refused, with what to do, when another
    copy wrote it down or another program holds it; then nothing changes."""
    keep = (f'start without a port to use this copy\'s own, {own}' if own else
            'start without a port and this copy chooses its own')
    other = ports.booked_by(asked, ROOT)
    if other:
        raise SystemExit(f'Prometheus did not start. Port {asked} is written down by another copy, in {other}; two '
                         f'copies on one port would answer each other\'s tools. Give a port no other copy uses, or {keep}.')
    kind, holder = ports.state(asked, APP, table)
    if kind not in ('free', 'ours'):
        raise SystemExit(f'Prometheus did not start. {ports.taken_words(asked, kind, holder, keep)}')
    ports.remember(ROOT, asked)
    write_mcp(asked)
    was = f' (it was {own})' if own else ''
    say(f'This copy now uses port {asked}{was}: written in {ports.FILE} and .mcp.json. If Claude Code is open in '
        f'this folder, restart it so its tools use port {asked}.')
    return asked


def write_mcp(port):
    """.mcp.json for Claude Code: this copy's Python and door, on the port the window uses. Only the prometheus
    entry is added or updated; other servers and keys stay (the same code as tool.py's)."""
    put_mcp_entry(ROOT / '.mcp.json', dict(command=Path(sys.executable).resolve().as_posix(),
                                           args=['-B', (APP / 'prometheus' / 'mcp.py').as_posix(), '--port', str(port)]))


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
                                  cwd=str(APP), creationflags=flags, close_fds=True,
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
