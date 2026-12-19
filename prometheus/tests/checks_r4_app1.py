"""Round 4, tester app1: the tool server's own tools (open_file, switch_part, set_pull, keep, undo, decisions), the
session folder (session.json, the decision log, mold.json), replay after a restart, and the HTTP door itself.

Every check talks to an app over HTTP on the self-check's spare port with a fresh --home, as the others do. A check
that needs an app started its own way (another --home, --budget, --ceiling) stops the shared one first and runs its
own on the same port; run.py starts the shared one again for the next check that needs it. Nothing here asserts a
time except as a generous ceiling. Details are kept to plain ASCII so run.py can print them anywhere."""
import json
import shutil
import socket
import time
from pathlib import Path

from harness import BOX, App, Fail, need, scratch, short

ODD = '\u90e8\u54c1 \u03a9'            # CJK and Greek: outside the cp1252 code page that a redirected stdout uses on Windows


def strict_json(data):
    """JSON as a browser or the window's parser reads it: NaN and Infinity are not JSON."""
    def refuse(token):
        raise ValueError(f'{token} is not JSON')
    return json.loads(data, parse_constant=refuse)


def free_port(port, within=20.0):
    """Wait until nothing answers on the port: the venv's python.exe is a launcher, and the interpreter it started
    lets go of the port a moment after the launcher is stopped."""
    until = time.time() + within
    while time.time() < until:
        probe = socket.socket()
        probe.settimeout(0.3)
        busy = probe.connect_ex(('127.0.0.1', port)) == 0
        probe.close()
        if not busy:
            return
        time.sleep(0.2)
    raise Fail(f'port {port} still answers {within:g} s after the app on it was stopped')


def own_app(ctx, extra=(), home=None):
    """Stop the shared app and start one of this check's own on the same port (run.py restarts the shared one later)."""
    shared = ctx['app']
    shared.cleanup()
    free_port(shared.port)
    app = App(shared.port, extra=extra)
    if home is not None:
        app.home = home
        app.start(fresh=False)
    else:
        app.start()
    return app


# ------------------------------------------------------------------ names and folders outside the cp1252 code page

def non_ascii(ctx):
    """The app answers whatever letters a folder, a file or a part name holds. When the window starts the app, its
    output goes to a log file, which Python writes in the computer's code page (cp1252 here); a log line with a letter
    outside it used to raise inside the request, so the caller got no answer at all, and a sessions folder with such a
    letter (a Polish, Turkish, Greek, Russian or Chinese account name) stopped the app at its start.
    Catches: the app not starting with such a --home, open_file of such a file (in a folder with spaces) answering
    nothing, a part named so, a refusal echoing such a name."""
    try:
        return non_ascii_steps(ctx)
    except Fail as fail:                    # the fact in plain ASCII, so any console can print it
        raise Fail(str(fail).encode('ascii', 'backslashreplace').decode())


def non_ascii_steps(ctx):
    home = scratch('app1 home ' + ODD + ' ')
    app = own_app(ctx, home=home)
    try:
        folder = scratch('app1 folder ' + ODD + ' ')
        part = folder / (ODD + ' box.step')
        shutil.copy(BOX, part)
        try:
            opened = app.tool('open_file', {'path': str(part)}, timeout=120)
        except OSError as error:            # RemoteDisconnected, a reset: the app closed the connection without an answer
            need(False, f'open_file on a file named with non-cp1252 letters got no answer ({type(error).__name__})')
        need('error' not in opened and opened['say'].startswith('Opened ' + part.name),
             f'open_file on a file named with non-cp1252 letters: {short(opened.get("say"))}')
        need(Path(opened['session']).is_file() and str(home) in opened['session'], 'the session is not in the --home given')
        named = app.tool('open_file', {'path': str(BOX), 'names': ['Geh\u00e4use ' + ODD]})
        need('error' not in named, 'open_file with a part name outside cp1252 was refused')
        pulled = app.tool('set_pull', {'direction': [0, 0, 1], 'why': 'self-check ' + ODD})
        need('error' not in pulled and ODD in pulled['say'], 'set_pull on a part named outside cp1252 did not answer with its name')
        rows = app.tool('decisions')
        need([r['why'] for r in rows['decisions']] == ['self-check ' + ODD], 'the why outside cp1252 was not kept as given')
        missing = app.tool('switch_part', {'part': ODD})
        need('error' in missing and ODD in missing['say'], 'switch_part to a missing name outside cp1252 was not refused with the name')
        saved = json.loads(Path(rows['session']).read_text(encoding='utf-8'))
        need(saved['parts'][0]['name'] == 'Geh\u00e4use ' + ODD, 'session.json does not keep the part name as given')
    finally:
        app.cleanup()
    return 'app started with a --home outside cp1252; a file, a part name, a why and a refusal outside cp1252 all answered'


# ------------------------------------------------------------------ directions that are not numbers

def post(app, name, body):
    """POST a raw body (bytes) to a tool, as any client may send it. Returns the answer."""
    status, _, data = app.raw('POST', '/tool/' + name, {'Content-Type': 'application/json'}, body)
    need(status == 200, f'{name} with {short(body.decode(), 60)}: HTTP {status}')
    return json.loads(data)


def saved_decisions(app):
    rows = app.tool('decisions')
    saved = Path(rows['session'])
    doc = strict_json(saved.read_bytes()) if saved.is_file() else {'decisions': []}
    return rows['decisions'], doc['decisions']


def odd_directions(ctx):
    """A pull of NaN or infinity is refused, never recorded; a long direction is one direction. Python's JSON reader
    takes NaN, Infinity and 1e999 (a plain JSON number that overflows to infinity), and the old unit() turned them into
    [nan, nan, nan]: set_pull recorded "pull -X" in the decision list, the engine failed on it, and session.json and
    mold.json then held NaN, which is not JSON for the window or a browser. [1e308, 1e308, 0] overflowed to 'no
    length', though a direction may be any length (TOOLS.md, DIRECTION_TEXT).
    Catches: a non-finite direction recorded, a refusal without error and do, NaN in session.json or mold.json, a
    long direction refused or turned into another one."""
    app = ctx['app']
    opened = app.tool('open_file', {'path': str(BOX)})
    need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
    bad = [b'[NaN, 0, 1]', b'[Infinity, 0, 0]', b'[0, -Infinity, 0]', b'[1e999, 0, 0]', b'"1e999, 0, 0"', b'"NaN"',
           b'[0, 0, 0]', b'[true, 0, 1]', b'[1, 2]', b'"up"', b'{}', b'[null, 0, 1]']
    for direction in bad:
        for tool in ('set_pull', 'try'):
            body = b'{"direction": ' + direction + b'}' if tool == 'set_pull' else b'{"pull": ' + direction + b'}'
            answer = post(app, tool, body)
            need('error' in answer and answer.get('do') and answer.get('say'),
                 f'{tool} with {direction.decode()} was not refused with error and do: {short(answer.get("say"))}')
    shown, saved = saved_decisions(app)
    need(shown == [] and saved == [], f'a refused direction was recorded: {short(shown)}')
    status, _, body = app.raw('GET', '/result/mold.json')
    strict_json(body)
    long = app.tool('set_pull', {'direction': [1e308, 1e308, 0], 'why': 'self-check: a long direction'})
    need('error' not in long and long.get('decision'), f'set_pull [1e308, 1e308, 0] was refused: {short(long.get("say"))}')
    need('+X 45\u00b0 toward +Y' in long['say'], f'[1e308, 1e308, 0] is not said as +X 45 deg toward +Y: {short(long["say"])}'.encode('ascii', 'replace').decode())
    shown, saved = saved_decisions(app)
    need(len(saved) == 1 and abs(sum(c * c for c in saved[0]['dir']) - 1) < 1e-6, f'the long direction was not saved as a unit direction: {short(saved)}')
    strict_json(app.raw('GET', '/result/mold.json')[2])
    return f'{len(bad)} directions that are not numbers refused by set_pull and try, nothing recorded, files strict JSON; [1e308, 1e308, 0] recorded as +X 45 deg toward +Y'


# ------------------------------------------------------------------ the HTTP door itself

def http_bodies(ctx):
    """Bodies that are JSON but not an object are refused with error and do (TOOLS.md: a refusal also has error and
    do); a body that is not JSON, or null, is a 400; a huge argument is answered; idle connections that never finish
    their request do not stop the app answering others. Old code: "The arguments must be a JSON object." had no do.
    Catches: a refusal the agent cannot act on, the app held by connections that send nothing, a crash on odd bodies."""
    app = ctx['app']
    J = {'Content-Type': 'application/json'}
    for body in (b'[]', b'0', b'"decisions"', b'true', b'[{}]'):
        answer = post(app, 'decisions', body)
        need('error' in answer and answer.get('do') and answer.get('say'), f'body {body.decode()} refused without a do: {short(answer)}')
    for body in (b'null', b'{', b'{"a": }', b'\xff\xfe', b'NaN'):
        status, _, data = app.raw('POST', '/tool/decisions', J, body)
        need(status == 400 or (status == 200 and 'error' in json.loads(data)), f'body {body!r}: HTTP {status}')
    huge = app.tool('open_file', {'path': 'C:\\' + 'a' * 200_000 + '.step'}, timeout=60)
    need('error' in huge and huge.get('do'), 'a 200,000-letter path was not refused with a do')
    idle = []
    try:
        for _ in range(40):                     # connections that send half a request and wait
            sock = socket.create_connection(('127.0.0.1', app.port), timeout=5)
            sock.sendall(b'POST /tool/decisions HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n{')
            idle.append(sock)
        answer, seconds = app.call('decisions', timeout=30)
        need(answer.get('say'), f'with 40 idle connections open the app did not answer: {short(answer)}')
    finally:
        for sock in idle:
            sock.close()
    answer = app.tool('decisions')
    need(answer.get('say'), 'the app did not answer after the idle connections closed')
    return '5 non-object bodies refused with a do, 5 broken bodies 400 or refused, a 200,000-letter path refused, answered with 40 idle connections open'
