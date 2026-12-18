"""Checks for the safety review's findings and the frictions found running the owner's cases (job `harden`).
Each was written to fail on the code before the fix; the line in each docstring says how the old code failed it.
Nothing here leaves this computer: network paths name this machine (localhost) and are refused before any lookup, and
the request-path check runs the app's handler in this process with path resolution stubbed out."""
import email.message
import io
import json
import math
import random
import re
import shutil
import socket
import sys
import time
from pathlib import Path

from harness import BOX, EXAMPLES, RING, ROOT, Z, Fail, need, scratch, short
from checks_app import add_walls, piece_names, setup_box

APP_DIR = ROOT / 'prometheus'
STEP_FOLDERS = [EXAMPLES, ROOT / 'swarm' / 'parts', ROOT / 'swarm' / 'hard-parts', APP_DIR / 'demo']


def app_module():
    """The app's own module, imported in this process (it starts nothing on import)."""
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    import app
    return app


def refused(answer, *words):
    text = (answer.get('say') or '') + ' ' + (answer.get('error') or '')
    return 'error' in answer and all(w.lower() in text.lower() for w in words)


# ------------------------------------------------------------------ A1: network and device paths

def network_paths(ctx):
    """open_file and session files never reach a network or device path. Old code: opened \\\\localhost\\C$\\... over
    SMB (or, without the admin share, answered "missing: <full UNC path>"), and answered "There is no file" for NUL."""
    app = ctx['app']
    unc = '\\\\localhost\\' + str(BOX)[0] + '$' + str(BOX)[2:]
    for path in (unc, '//localhost/' + str(BOX)[0] + '$/' + str(BOX)[3:].replace('\\', '/'), '\\\\?\\' + str(BOX), '\\\\.\\NUL', 'NUL',
                 str(BOX.parent / 'COM1.step')):
        answer, seconds = app.call('open_file', {'path': path}, timeout=30)
        need(refused(answer, 'another computer') and answer.get('do'), f'open_file {short(path, 60)} was not refused as a network or device '
                                                                        f'path: {short(answer.get("say"))}')
    folder = scratch('harden-unc-')
    session = dict(format='prometheus-session-2', file=unc, parts=[dict(solid=0, name='skew-sliders')], current='skew-sliders',
                   decisions=[dict(id='d1', part='skew-sliders', kind='pull', dir=Z, time='x')], lump_book={})
    (folder / 'session.json').write_text(json.dumps(session), encoding='utf-8')
    answer = app.tool('open_file', {'path': str(folder / 'session.json')})
    need(refused(answer, 'another computer'), f'a session naming {short(unc, 50)} was not refused: {short(answer.get("say"))}')
    need('localhost' not in json.dumps(answer), 'the refusal repeats the network path from the session file')
    return '6 network and device paths given to open_file and a session file naming \\\\localhost\\C$ are refused before any disk access'


def request_paths(ctx):
    """A request path never becomes a network path before the folder check. Runs the app's own GET handler in this
    process with Path.resolve stubbed: any call on a \\\\ path is a failure, and the stub stops it touching the network.
    Old code: resolve() was called on \\\\localhost\\C$\\WINDOWS\\WIN.INI."""
    app = app_module()
    from pathlib import Path as P
    touched, real = [], P.resolve

    def stub(self, *a, **k):
        if str(self).startswith('\\\\') or str(self).startswith('//'):
            touched.append(str(self))
            raise OSError('network path touched')
        return real(self, *a, **k)

    class Session:
        folder = scratch('harden-req-')
        parts = []

    class Tools:
        session = Session()

    handler = app.make_handler(Tools(), None, 8773)
    paths = ['/%5c%5clocalhost%5cC$%5cWINDOWS%5cWIN.INI', '/result/%5c%5clocalhost%5cC$%5cWINDOWS%5cWIN.INI', '/result//localhost/C$/x',
             '/%5c%5c127.0.0.1%5cshare%5cf.js', '/C:%5cWindows%5cwin.ini']
    codes = []
    P.resolve = stub
    try:
        for path in paths:
            h = handler.__new__(handler)
            h.path, h.command, h.request_version, h.requestline, h.client_address = path, 'GET', 'HTTP/1.1', 'GET ' + path, ('127.0.0.1', 0)
            h.headers = email.message.Message()
            h.headers['Host'] = '127.0.0.1:8773'
            h.wfile = io.BytesIO()
            try:
                h.do_GET()
            except OSError:
                pass
            codes.append(h.wfile.getvalue().split(b' ', 2)[1:2])
    finally:
        P.resolve = real
    need(not touched, f'a request path became a network path the app resolved: {short(touched[:1], 80)}')
    need(all(c == [b'404'] for c in codes), f'request paths answered {codes}, expected 404 each')
    return f'{len(paths)} request paths with \\\\ or : answer 404 and none is resolved'


# ------------------------------------------------------------------ A2: a part too big to mesh

def big_part(ctx):
    """A tiny STEP file of one huge sphere is refused before it is meshed, in a moment, saying how big it is and the
    limit; and no example or test part comes near the limit. Old code: meshed it (R 600 mm: tens of seconds, gigabytes),
    so the call timed out or answered 'Opened'."""
    app, mod = ctx['app'], app_module()
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    folder = scratch('harden-big-')
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeSphere(600.0).Shape(), STEPControl_AsIs)
    step = folder / 'ball.step'
    writer.Write(str(step))
    need(step.stat().st_size < 5000, f'the test sphere file is {step.stat().st_size} bytes, not a tiny file')
    try:
        answer, seconds = app.call('open_file', {'path': str(step)}, timeout=20)
    except (OSError, socket.timeout) as error:
        app.restart()                          # the old app is still meshing: stop it rather than let it eat the machine
        raise Fail(f'open_file on a {step.stat().st_size}-byte sphere of R 600 mm did not answer within 20 s ({type(error).__name__}); app restarted')
    need(refused(answer, '1,200 mm across', 'limit'), f'the R 600 mm sphere was not refused by size: {short(answer.get("say"))}')
    need(seconds < 10, f'refusing the sphere took {seconds:.1f} s')
    worst, count = (0.0, 0.0), 0
    for root in STEP_FOLDERS:
        for path in list(root.rglob('*.step')) + list(root.rglob('*.stp')):
            if 'scratch' in path.parts:
                continue
            side, curved = mod.part_size(path)
            count += 1
            need(side <= mod.MAX_SIDE_MM and curved <= mod.MAX_CURVED_MM2, f'{path.name} ({side:.0f} mm, {curved:.0f} mm²) would be refused')
            worst = (max(worst[0], side), max(worst[1], curved))
    return (f'R 600 mm sphere ({step.stat().st_size} bytes) refused in {seconds:.2f} s; {count} example and test files all inside the '
            f'limit (largest {worst[0]:.0f} mm, {worst[1]:,.0f} mm² curved; limits {mod.MAX_SIDE_MM} mm, {mod.MAX_CURVED_MM2:,} mm²)')


# ------------------------------------------------------------------ A3, A5: hostile session files

def make_session(app, folder, **over):
    """A real session.json from the box at +Z, changed by `over`, written into folder. Returns its path."""
    app.tool('open_file', {'path': str(BOX)})
    app.tool('set_pull', {'direction': Z})
    doc = json.loads(Path(app.tool('decisions')['session']).read_text(encoding='utf-8'))
    doc.update(over)
    path = folder / 'session.json'
    path.write_text(json.dumps(doc), encoding='utf-8')
    return path, doc


def hostile_sessions(ctx):
    """Session files that loop undos, name a solid that is not there, or point at a file that is not STEP are refused
    at open, and leave the open session and the home folder as they were. Old code: opened the undo loop (a later undo
    spun for ever), left a half-made session after IndexError, and handed win.ini-like files to the engine."""
    app = ctx['app']
    folder = scratch('harden-hostile-')
    path, doc = make_session(app, folder)
    pull = doc['decisions'][0]
    loop = [pull, dict(id='d2', part=pull['part'], kind='undo', undoes='d3', time='x'), dict(id='d3', part=pull['part'], kind='undo', undoes='d2', time='x')]
    text = folder / 'notes.txt'
    text.write_text('not a STEP file\n', encoding='utf-8')
    cases = [('undo loop', dict(decisions=loop), 'undoes'), ('solid 99', dict(parts=[dict(doc['parts'][0], solid=99)]), 'solid 99'),
             ('not STEP', dict(file=str(text)), 'not a STEP file')]
    app.tool('open_file', {'path': str(RING)})                    # the session that must stay open
    homes = sorted(p.name for p in app.home.iterdir())
    for label, over, words in cases:
        bad = folder / label.replace(' ', '-')
        bad.mkdir()
        shutil.copy(BOX, bad / BOX.name) if label != 'not STEP' else None
        (bad / 'session.json').write_text(json.dumps(dict(doc, **over)), encoding='utf-8')
        answer, seconds = app.call('open_file', {'path': str(bad / 'session.json')}, timeout=60)
        need(refused(answer, words) and answer.get('do'), f'{label}: not refused ({short(answer.get("say"))})')
        need(seconds < 10, f'{label}: refusing took {seconds:.1f} s')
        still = app.tool('decisions')
        need('six-hook-ring' in still.get('session', ''), f'{label}: the open session changed to {short(still.get("session"), 80)}')
        need(sorted(p.name for p in app.home.iterdir()) == homes, f'{label}: a session folder was left behind')
    # The walk in undo itself, given a looping list directly (open_file no longer lets one in): it must stop.
    mod = app_module()
    import threading
    tools = mod.Tools(None, scratch('harden-undo-'), None)
    s = mod.Session(folder, BOX, [dict(solid=0, name=pull['part'])], [dict(tri=[], faces=[])])
    s.log = [dict(d) for d in loop]
    tools.session = s
    result = []

    def run():
        try:
            tools.undo('d3')
            result.append('answered')
        except mod.Refusal as refusal:
            result.append(refusal.error)
        except Exception as error:
            result.append(f'{type(error).__name__}: {error}')
    walker = threading.Thread(target=run, daemon=True)
    walker.start()
    walker.join(5)
    need(result and 'chain of undos' in result[0], f'undo on a looping chain: {result[0] if result else "still walking after 5 s"}')
    return f'{len(cases)} hostile session files refused at open with a "do"; the open session and the home folder unchanged; undo stops on a loop'


def session_beside(ctx):
    """A session folder copied anywhere opens with the STEP file beside it, even when its saved path names another
    file of that name. Old code: preferred the saved path, so it replayed the decisions on whatever file sat there."""
    app = ctx['app']
    elsewhere, moved = scratch('harden-old-place-'), scratch('harden-moved-')
    shutil.copy(RING, elsewhere / BOX.name)                    # another part under the box's name at the saved path
    path, doc = make_session(app, moved, file=str(elsewhere / BOX.name))
    shutil.copy(BOX, moved / BOX.name)
    answer = app.tool('open_file', {'path': str(path)})
    need('error' not in answer, f'the moved session did not open: {short(answer.get("say"))}')
    need(Path(answer['file']).resolve() == (moved / BOX.name).resolve(), f'the moved session opened {answer["file"]}, not the STEP file beside it')
    return 'a moved session folder replays on the STEP file beside it, not on the saved path'


# ------------------------------------------------------------------ A4: the bridge

def bridge_same_origin(ctx):
    """A page on another localhost port cannot take the bridge: a request a browser marks same-site is refused, a
    same-origin one (the window's own) is served. The window's requests are read from its script: every bridge call
    is a relative /bridge/ address, which a browser sends as same-origin. No browser was run. Old code: served same-site."""
    app = ctx['app']
    foreign = app.raw('GET', '/bridge/next?page=evil&have=', {'Sec-Fetch-Site': 'same-site', 'Sec-Fetch-Mode': 'no-cors'})
    need(foreign[0] == 403, f'/bridge/next marked same-site: HTTP {foreign[0]}, expected 403')
    for spelled in ('/%62ridge/next', '/bridge%2fnext', '/%42ridge/next', '/bridge%2Fnext'):   # the checker's way round
        got = app.raw('GET', spelled + '?page=evil&have=', {'Sec-Fetch-Site': 'same-site', 'Sec-Fetch-Mode': 'no-cors'})
        need(got[0] in (403, 404), f'{spelled} marked same-site: HTTP {got[0]}, expected 403 or 404')
    for path in ('/bridge/done', '/bridge/click', '/bridge/part'):
        got = app.raw('POST', path, {'Content-Type': 'application/json', 'Sec-Fetch-Site': 'same-site'}, b'{}')
        need(got[0] == 403, f'POST {path} marked same-site: HTTP {got[0]}, expected 403')
    own = app.raw('GET', '/bridge/next?page=selfcheck&have=', {'Sec-Fetch-Site': 'same-origin'})
    need(own[0] == 200, f'/bridge/next marked same-origin: HTTP {own[0]}, expected 200')
    calls = []
    for script in (APP_DIR / 'window').rglob('*.js'):
        text = script.read_text(encoding='utf-8')
        calls += re.findall(r"""(?:fetch|post)\(\s*['"]([^'"]*bridge/[^'"]*)['"]""", text)
    need(calls, 'found no bridge calls in the window scripts: the pattern this check reads has changed')
    absolute = [c for c in calls if not c.startswith('/bridge/')]
    need(not absolute, f'a window bridge call is not a same-origin relative address: {absolute[:3]}')
    return f'same-site bridge calls 403, same-origin 200; the window makes {len(calls)} bridge calls, all relative /bridge/ addresses'


# ------------------------------------------------------------------ A5: the smaller ones

def small_doors(ctx):
    """Content-Length -1 is answered at once; the Host must be exactly this app's; errors name a file, not its folders.
    Old code: held the thread until the client hung up, passed 127.0.0.1:<port>@evil and :1, and answered
    'cannot read C:\\...\\folder\\x.step'."""
    app = ctx['app']
    probe = socket.create_connection(('127.0.0.1', app.port), timeout=5)
    try:
        probe.sendall(f'POST /tool/decisions HTTP/1.1\r\nHost: 127.0.0.1:{app.port}\r\nContent-Type: application/json\r\n'
                      f'Content-Length: -1\r\n\r\n{{}}'.encode())
        try:
            status = probe.recv(64).split(b' ')[1]
        except socket.timeout:
            raise Fail('Content-Length -1 got no answer in 5 s (the thread is held)')
    finally:
        probe.close()
    need(status == b'400', f'Content-Length -1 answered {status}')
    for host in (f'127.0.0.1:{app.port}@evil.example', '127.0.0.1:1', f'localhost:{app.port}:1'):
        got = app.raw('GET', '/tools', {'Host': host})
        need(got[0] == 403, f'Host {host}: HTTP {got[0]}, expected 403')
    folder = scratch('harden-private-folder-')
    fake = folder / 'garbled.step'
    fake.write_bytes(b'ISO-10303-21;\nHEADER;\nthis is not a model\n')
    answer = app.tool('open_file', {'path': str(fake)})
    need('error' in answer, 'a garbled STEP file was not refused')
    text = (answer.get('error') or '') + (answer.get('say') or '')
    need(folder.name not in text.replace(str(fake), ''), f'the refusal shows the folder: {short(text, 120)}')
    return 'Content-Length -1 answered 400 at once; 3 crafted Host values 403; errors name the file, not its folder'


# ------------------------------------------------------------------ B: what an agent says

PYTHON_WORDS = ('positional argument', 'Traceback', 'Tools.', 'keyword argument', "object has no attribute")


def speakable(say, names=()):
    """The fault in a first sentence, or None: it must start with a capital, a digit or a name, never with a
    parenthesis, and carry no Python message."""
    first = re.split(r'(?<=[.!?])\s', say.strip(), 1)[0]
    word = re.split(r'[\s:,.]', first, 1)[0]
    if first.startswith('('):
        return 'opens with a parenthesis'
    if '(' in first and re.search(r'\(d\d+\)', first):
        return 'carries a decision id in brackets'
    if first[:1].islower() and word not in names and not re.search(r'[-_\d]', word):
        return 'starts in lower case'
    if any(w in say for w in PYTHON_WORDS):
        return 'carries a Python message'
    return None


def first_sentences(ctx):
    """Every answer in a whole session reads aloud: open, pull, faces, four sliders, a refusal, a step, caught, a way,
    undo, decisions, and every tool called with nothing. Old code: '(Slider from caught-1 going ...)', 'Pull ... (d1).',
    'cavity cannot open ...'."""
    app = ctx['app']
    said = []

    def keep(name, args=None):
        answer = app.tool(name, args or {})
        said.append((name, answer.get('say') or ''))
        return answer
    keep('open_file', {'path': str(BOX)})
    keep('set_pull', {'direction': Z})
    faces = keep('faces', {'min_area': 1500})['faces']
    walls = [f['face'] for f in faces if f['kind'] == 'plane' and abs(f['normal'][2]) < 0.01 and f.get('open_ahead', 0) >= 0.9][:4]
    keep('add_slider', {'faces': [walls[0]], 'direction': [-x for x in next(f['normal'] for f in faces if f['face'] == walls[0])]})
    keep('set_step', {'piece': 'cavity', 'step': 1})
    for w in walls:
        keep('add_slider', {'faces': [w], 'direction': 'face', 'step': 2})
    lumps = keep('caught')['lumps']
    keep('free_lump', {'lump': lumps[0]['name'], 'way': 1})
    keep('free_lump', {'lump': lumps[-1]['name'], 'piece': 'lifter', 'direction': 'pull'})
    keep('undo')
    keep('decisions')
    for tool in app.get('/tools')['tools']:
        if tool['name'] not in ('undo',):
            keep(tool['name'])
    names = {'skew-sliders'}
    bad = [f'{name}: {fault}: {short(say, 70)}' for name, say in said for fault in [speakable(say, names)] if fault or not say]
    need(not bad, f'{len(bad)} of {len(said)} answers do not read aloud: {"; ".join(bad[:2])}')
    return f'{len(said)} answers each open with one plain sentence'


def refused_names(ctx):
    """A refused piece's answer names no piece that does not exist and no id the next decision takes; and a refused
    set_step never says the order was made (the mutation the checker found the suite missed). Old code: 'cavity cannot
    open ... bites slider-4' with slider-4 never made, outcome id d6 reused by the next decision."""
    app = ctx['app']
    walls, _ = setup_box(app)
    stepped = app.tool('set_step', {'piece': 'cavity', 'step': 1})
    need('now opens at step 1' in stepped.get('say', ''), f'a made set_step does not say so: {short(stepped.get("say"))}')
    add_walls(app, walls[:3], step=2)
    pieces = piece_names(app)
    answer = app.tool('add_slider', {'faces': [walls[3]], 'direction': 'face', 'step': 2})   # bites: the cavity leaves first
    need(answer.get('recorded') is False, f'the last wall at step 2 after the cavity at 1 was not refused: {short(answer.get("say"))}')
    need(answer.get('do'), 'the refused piece has no "do"')
    text = json.dumps(answer)
    ghosts = sorted(set(re.findall(r'\b(?:slider|lifter|pin)-\d+\b', text)) - set(pieces))
    need(not ghosts, f'the refusal names {ghosts}, which do not exist (pieces: {pieces})')
    ids = re.findall(r'\bd\d+\b', answer.get('say', '') + json.dumps(answer.get('outcome')))
    undone = app.tool('undo', {'decision': stepped['decision']})          # the next decision after the refusal
    need(undone.get('decision') not in ids, f'the refusal named {undone.get("decision")}, now taken by the next decision')
    add_walls(app, walls[3:4], step=2)                                     # all four walls at step 2 now
    refused_step = app.tool('set_step', {'piece': 'cavity', 'step': 1})
    need(refused_step.get('recorded') is False, f'cavity 1 before four walls at step 2 was accepted: {short(refused_step.get("say"))}')
    need('now opens' not in refused_step.get('say', ''), f'a refused set_step says it was made: {short(refused_step.get("say"))}')
    need(refused_step.get('do'), 'a refused set_step has no "do"')
    return 'refused wall names only existing pieces and no reused id; a made step says so, a refused one does not'


def order_in_answers(ctx):
    """Every build answer and decisions carry the proved order, pieces by step, without the window. Old code: no order
    in any answer; view said the window was not connected."""
    app = ctx['app']
    walls, _ = setup_box(app)
    answers = add_walls(app, walls[:2]) + add_walls(app, walls[2:4], step=2)
    answers.append(app.tool('set_step', {'piece': 'cavity', 'step': 3}))
    for answer in answers:
        pieces = [p['name'] for p in answer.get('pieces', [])]
        listed = [n for g in answer.get('order') or [] for n in g['pieces']]
        need(pieces and listed == pieces, f'a build answer lists the order {listed}, its pieces are {pieces}')
        need(all(n in answer.get('order_words', '') for n in pieces), f'order_words leaves pieces out: {short(answer.get("order_words"))}')
    together = [g for g in answers[-1]['order'] if g['step'] == 2]
    need(together and len(together[0]['pieces']) == 2, f'the two walls at step 2 are not one group: {answers[-1]["order"]}')
    listed = app.tool('decisions')
    need(listed.get('order') == answers[-1]['order'] and 'opens in this order' in listed.get('say', ''),
         f'decisions does not give the order: {short(listed.get("say"))}')
    return f'{len(answers)} build answers and decisions give the order: {short(answers[-1]["order_words"], 110)}'


def direction_words(ctx):
    """Direction words give the direction back: no two directions that differ in a sign read the same, and a slider
    straight out of its face says so. Old code: (0.81, -0.59, 0) and (0.81, 0.59, 0) both read '+X 36°'."""
    app = ctx['app']
    mod = app_module()
    rng = random.Random(7)
    same = []
    for _ in range(400):
        d = [rng.uniform(-1, 1) for _ in range(3)]
        n = math.sqrt(sum(c * c for c in d))
        d = [c / n for c in d]
        k = max(range(3), key=lambda i: abs(d[i]))
        for i in range(3):
            if i != k and math.degrees(math.atan2(abs(d[i]), abs(d[k]))) >= 0.5:
                mirror = list(d)
                mirror[i] = -mirror[i]
                if mod.dir_words(d) == mod.dir_words(mirror):
                    same.append((d, mod.dir_words(d)))
    need(not same, f'{len(same)} mirrored pairs read the same, e.g. {short(same[:1])}')
    need(mod.dir_words([0.809, -0.588, 0]) != mod.dir_words([0.809, 0.588, 0]), 'the use-case pair still reads the same')
    walls, _ = setup_box(app)
    answer = add_walls(app, walls[:1])[0]
    need('straight out of the face' in answer.get('say', ''), f'a slider with direction "face" does not say so: {short(answer.get("say"))}')
    return f'400 random directions: mirrored signs always read differently ({mod.dir_words([0.809, -0.588, 0])} / ' \
           f'{mod.dir_words([0.809, 0.588, 0])}); "face" reads "straight out of the face"'
