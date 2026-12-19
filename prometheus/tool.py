"""Door 2: one tool call from the command line. Forwards to the app, and starts the app if it is not running.

    python -B prometheus/tool.py <tool> ['<json arguments>'] [--port 8765]
    python -B prometheus/tool.py <tool> [value] [name=value ...] [--port 8765]
    python -B prometheus/tool.py --list

Prints the app's JSON answer. A picture's image data is left out of the print; the file path is in the answer.
The port can also be set with the environment variable PROMETHEUS_PORT; else it is this copy's own, in the file
.prometheus-port beside the prometheus folder (setup writes it; see ports.py); else the one in the .mcp.json there;
else 8765. When another program holds the port, it says which one and what to do, and asks it nothing.

The second form needs no JSON quoting in any shell: a first value without a name goes to the tool's main argument
(open_file "C:\\My parts\\lid.step"), and name=value gives the others (direction=+Z, direction=0,0,1, step=2).
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))      # ports.py beside this file, also under a Python whose ._pth leaves the script folder out
import ports                       # noqa: E402


GIVEN = None          # '--port' or 'PROMETHEUS_PORT' when the port was given rather than this copy's own


def own_port():
    """This copy's port: .prometheus-port beside the prometheus folder, or, for the ready-built app inside a
    checkout (runtime\\<name>), the checkout's."""
    return ports.recorded(HERE.parent) or ports.recorded(ports.copy_of(HERE.parent))


def port_from(argv):
    global GIVEN
    if '--port' in argv:
        i = argv.index('--port')
        port = int(argv[i + 1])
        del argv[i:i + 2]
        GIVEN = '--port' if port != own_port() else None      # .mcp.json gives this copy's own port as --port
        return port
    if os.environ.get('PROMETHEUS_PORT'):
        port = int(os.environ['PROMETHEUS_PORT'])
        GIVEN = 'PROMETHEUS_PORT' if port != own_port() else None
        return port
    return ports.recorded(HERE.parent) or port_in_mcp_json() or 8765


def again():
    """What to do when the port is taken: for this copy's own port, run setup again; for a port given on the command
    line or in PROMETHEUS_PORT, the copy's own port is fine, so say to leave the given one out."""
    if not GIVEN:
        return ports.AGAIN
    own = own_port()
    if not own:
        return f'give another {GIVEN}'
    how = 'leave out --port' if GIVEN == '--port' else 'unset PROMETHEUS_PORT'
    return f'{how} to use this copy\'s own port, {own}'


def port_in_mcp_json():
    """The port in the .mcp.json beside the prometheus folder, or None."""
    return ports.mcp_port(HERE.parent)


AXES = {'x': [1, 0, 0], 'y': [0, 1, 0], 'z': [0, 0, 1]}
NUMBERS = re.compile(r'\s*\[?\s*-?[\d.]+(?:[eE][-+]?\d+)?(?:\s*[,\s]\s*-?[\d.]+(?:[eE][-+]?\d+)?)+\s*\]?\s*')


def value_from(text, schema):
    """One name=value word as the tool's schema wants it: text for a text argument, else JSON, numbers, an axis."""
    kinds = [schema.get('type')] + [s.get('type') for s in schema.get('anyOf', [])]
    if kinds == ['string'] or (schema.get('type') == 'string'):
        return text
    takes_xyz = any(s.get('type') == 'array' and (s.get('items') or {}).get('type') == 'number' for s in [schema] + schema.get('anyOf', []))
    axis = re.fullmatch(r'\s*([-+]?)([xyzXYZ])\s*', text)
    if takes_xyz and axis:
        return [-v if axis.group(1) == '-' else v for v in AXES[axis.group(2).lower()]]
    try:
        return json.loads(text)
    except ValueError:
        pass
    if NUMBERS.fullmatch(text):
        return [float(x) if ('.' in x or 'e' in x.lower()) else int(x) for x in re.split(r'[,\s]+', text.strip(' []')) if x]
    if 'array' in kinds and ',' in text:
        return [x.strip() for x in text.split(',') if x.strip()]
    return text


def arguments_from(port, tool, words):
    """The tool's arguments from the command line: one JSON object as before, or [value] [name=value ...]."""
    tools = ask(port, '/tools')['tools']
    listed = next((t for t in tools if t['name'] == tool), None)
    if listed is None:
        raise SystemExit(f'There is no tool called {tool}. The tools are: {", ".join(t["name"] for t in tools)}.')
    schema = listed.get('inputSchema') or {}
    props = schema.get('properties') or {}
    main = (schema.get('required') or list(props) or [None])[0]
    takes = f'{tool} takes: {", ".join(props)}.' if props else f'{tool} takes no arguments.'
    if len(words) == 1 and words[0].lstrip().startswith('{'):
        try:
            return json.loads(words[0])
        except ValueError:      # PowerShell 5.1 drops the quotes inside it
            raise SystemExit(f'Those arguments are not valid JSON (PowerShell takes the quotes out of it). Give them as '
                             f'name=value instead, for example: ./run set_pull direction=0,0,1. {takes}')
    free_text = (props.get(main) or {}).get('type') == 'string'      # a text main argument may itself hold "name=..."
    args, loose = {}, []
    for word in words:
        name, sep, value = word.partition('=')
        if sep and name in props:
            if name in args:
                raise SystemExit(f'{name} was given twice. {takes}')
            args[name] = value_from(value, props[name])
        elif sep and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) and not free_text:
            raise SystemExit(f'{tool} has no argument called {name}. {takes}')
        else:
            loose.append(word)
    if loose:
        if main is None:
            raise SystemExit(f'{tool} takes no arguments, but was given: {" ".join(loose)}')
        if main in args:
            raise SystemExit(f'{main} was given twice: once by name and once as the first value. {takes}')
        kind = props.get(main, {})
        if len(loose) > 1 and kind.get('type') != 'string' and not all(re.fullmatch(r'-?[\d.]+(?:[eE][-+]?\d+)?,?', w) for w in loose):
            raise SystemExit(f'Only one value can go without a name ({main}). Give the others as name=value. {takes}')
        args[main] = value_from(' '.join(loose), kind)
    if isinstance(args.get('path'), str) and not os.path.isabs(args['path']) and os.path.exists(args['path']):
        args['path'] = os.path.abspath(args['path'])      # the app wants a full path; this one is from where you are
    return args


def ask(port, path, body=None, timeout=330):
    """GET (body None) or POST JSON to the app. Returns the decoded answer."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data,
                                     headers={'Content-Type': 'application/json'} if data is not None else {})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read())


def listener_command_line(port):
    """The command line of the process listening on the port (Windows), or None when it cannot be read."""
    try:
        pids = ports.listeners().get(port)
        return ports.command_line(pids[0]) if pids else None
    except (OSError, AttributeError, ValueError):
        return None


def own_copy(port):
    """Refuse when the app on the port is not the copy named by PROMETHEUS_APP (set by ./run)."""
    folder = os.environ.get('PROMETHEUS_APP')
    if not folder:
        return
    line = listener_command_line(port)
    if line is None:
        return                                  # cannot tell: let the call go
    want = os.path.normcase(os.path.join(folder, 'prometheus', 'app.py')).replace('/', '\\')
    if want not in os.path.normcase(line).replace('/', '\\'):
        raise SystemExit(f'The Prometheus on port {port} is another copy, not this folder\'s. Start this folder\'s window first: '
                         f'{os.environ.get("PROMETHEUS_NO_START") or "./run start"}')


def ensure_app(port):
    """Make sure the app answers on the port. Start it, detached, if nothing does. When another program holds the
    port, say which one and what to do, and stop: its answers are not the app's. When this folder's own app holds it
    but is slow to answer (busy, or still starting), wait for it rather than call it another copy."""
    found = ports.answers_tools(port, timeout=1.5)
    if found == 'prometheus':
        own_copy(port)
        return
    if found == 'other' or ports.listeners().get(port):
        kind, holder = ports.state(port, os.environ.get('PROMETHEUS_APP') or HERE.parent)
        if ports.own(kind, holder):
            deadline = time.time() + 20
            while time.time() < deadline:
                if ports.answers_tools(port, timeout=3) == 'prometheus':
                    own_copy(port)
                    return
                time.sleep(0.5)
            raise SystemExit(f'This folder\'s Prometheus holds port {port} ({holder["name"]}, process {holder["pid"]}) '
                             f'but did not answer within 20 seconds. Try again in a minute; if it still does not '
                             f'answer, close its window and run {os.environ.get("PROMETHEUS_NO_START") or "./run start"}.')
        if kind != 'free':
            raise SystemExit(ports.taken_words(port, kind, holder, again()))
    if os.environ.get('PROMETHEUS_NO_START'):     # set by run.cmd: the window starts the app, not a tool call
        raise SystemExit(f'Prometheus is not running on port {port}. Start the window first: {os.environ["PROMETHEUS_NO_START"]}')
    log = HERE / 'sessions' / f'app-{port}.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = 0
    if os.name == 'nt':
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    with open(log, 'ab') as out:
        command = [sys.executable, '-B', str(HERE / 'app.py'), '--port', str(port)]
        try:      # leave the caller's job, so the app outlives the door that started it
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, close_fds=True,
                             creationflags=flags | (0x01000000 if os.name == 'nt' else 0))
        except OSError:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, close_fds=True, creationflags=flags)
    deadline = time.time() + 20
    while time.time() < deadline:
        time.sleep(0.2)
        try:
            ask(port, '/tools', timeout=1.5)
            return
        except (urllib.error.URLError, OSError, ValueError):
            pass
    raise SystemExit(f'The app did not start on port {port}; see {log}.')


def put_mcp_entry(target, entry):
    """Add or update the prometheus entry of the .mcp.json at target, keeping every other server and setting there.
    A file that is not valid JSON is copied aside first. One rule for ./run start in a checkout and for the shared
    folder's start files (prometheus/package/launch.py calls this)."""
    target = Path(target)
    doc = {}
    if target.is_file():
        try:
            doc = json.loads(target.read_text(encoding='utf-8'))
            if not isinstance(doc, dict):
                raise ValueError
        except ValueError:
            copy = target.with_name('.mcp.json.broken-' + time.strftime('%Y%m%d-%H%M%S'))
            copy.write_bytes(target.read_bytes())
            print(f'The .mcp.json here was not valid JSON; a copy of it is kept as {copy.name}.')
            doc = {}
    servers = doc.get('mcpServers') if isinstance(doc.get('mcpServers'), dict) else {}
    if servers.get('prometheus') == entry:
        return
    servers['prometheus'] = entry
    doc['mcpServers'] = servers
    target.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')


def take_mcp(source):
    """Put the prometheus entry of another .mcp.json (the copy's own, written by its start file) into the one beside
    the prometheus folder, keeping every other server and setting there. Used by ./run start in a checkout."""
    entry = json.loads(Path(source).read_text(encoding='utf-8'))['mcpServers']['prometheus']
    put_mcp_entry(HERE.parent / '.mcp.json', entry)


def main(argv):
    if argv[:1] == ['--take-mcp'] and len(argv) == 2:
        return take_mcp(argv[1])
    port = port_from(argv)
    if not argv:
        raise SystemExit(__doc__)
    ensure_app(port)
    if argv[0] == '--list':
        for t in ask(port, '/tools')['tools']:
            print(f"{t['name']:12} {t['description']}")
        return
    args = arguments_from(port, argv[0], argv[1:]) if len(argv) > 1 else {}
    answer = ask(port, f'/tool/{argv[0]}', args)
    if 'image' in answer:
        answer['image'] = f"<{len(answer['image'])} characters of JPEG data>"
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(answer, indent=1, ensure_ascii=bool(os.environ.get('PROMETHEUS_ASCII'))))
    if 'error' in answer:
        sys.exit(1)


if __name__ == '__main__':
    main(sys.argv[1:])
