"""Round 5, job app: the round 4 leftovers of the tool server (a damaged session.json, the window tools and the tools
lock, wrong-typed arguments, the look words) and the ceiling of the app's own search for ways out.

Every check talks to an app over HTTP on the self-check's spare port with a fresh --home, as the others do, or runs
in this process where nothing needs a running app. Nothing here asserts a time except as a generous ceiling. Details
are kept to plain ASCII so run.py can print them anywhere."""
import base64
import json
import threading
import time
import urllib.request
from pathlib import Path

from harness import BOX, RING, Fail, need, scratch, short


def post(app, name, body):
    """POST a raw body (bytes) to a tool, as any client may send it. Returns (HTTP status, answer)."""
    status, _, data = app.raw('POST', '/tool/' + name, {'Content-Type': 'application/json'}, body)
    return status, json.loads(data)


def refused_with_do(answer, what):
    need('error' in answer and answer.get('do') and isinstance(answer.get('say'), str) and answer['say'],
         f'{what} was not refused with say, error and do: {short(answer)}')
    need(not answer['say'].startswith('Something went wrong'), f'{what} answered "Something went wrong": {short(answer)}')


# ------------------------------------------------------------------ 1. a damaged session.json

def damaged_sessions(ctx):
    """A session.json with a damaged entry is refused with words about the damage, and the session open until then
    stays open as it was (TOOLS.md: a refused session leaves the open one as it was). A session.json with a
    byte-order mark (an old Notepad's save) opens. Old code (test-app1.md D5, D6): a pull direction "up" answered
    "Something went wrong" and left no session usable; [0, 0, 0] or [NaN, 0, 1] were refused but replaced the open
    session with the broken one; [0, 1] "opened"; a list as part or undoes, or a text lump_book entry, answered
    "Those are not the arguments open_file takes"; a byte-order mark was "not a Prometheus session".
    Catches: the open session replaced by a refused one, a refusal without the word damaged, a Python message."""
    app = ctx['app']
    box = app.tool('open_file', {'path': str(BOX)})
    need('error' not in box, f'open_file refused the box: {short(box.get("say"))}')
    good = json.loads(Path(box['session']).read_text(encoding='utf-8'))
    name = good['parts'][0]['name']
    ring = app.tool('open_file', {'path': str(RING)})
    need('error' not in ring, f'open_file refused the ring: {short(ring.get("say"))}')
    folder = scratch('r5-app-sessions-')

    def pull(direction, **extra):
        return dict(dict(id='d1', part=name, kind='pull', dir=direction, time='2026-12-18 23:30'), **extra)
    undo = dict(id='d2', part=name, kind='undo', undoes='d1', time='2026-12-18 23:31')
    damaged = [
        ('direction "up"', [pull('up')], None),
        ('direction [0, 0, 0]', [pull([0, 0, 0])], None),
        ('direction [NaN, 0, 1]', [pull([float('nan'), 0, 1])], None),
        ('direction [0, 1]', [pull([0, 1])], None),
        ('a list as part', [pull([0, 0, 1], part=[name])], None),
        ('a list as undoes', [pull([0, 0, 1]), dict(undo, undoes=['d1'])], None),
        ('a text lump_book entry', [pull([0, 0, 1]), undo], {name: 'caught-1'}),
        ('a slider direction [NaN, 0, 0]', [pull([0, 0, 1]), dict(id='d2', part=name, kind='slider', under='d1', lump='caught-1',
                                                                      at=[0, 0, 0], dir=[float('nan'), 0, 0]),
                                             dict(undo, id='d3', undoes='d1')], None),
    ]
    for k, (what, log, book) in enumerate(damaged):
        doc = dict(good, decisions=log, **({'lump_book': book} if book is not None else {}))
        path = folder / f'damaged-{k}' / 'session.json'
        path.parent.mkdir()
        path.write_text(json.dumps(doc), encoding='utf-8')         # json writes NaN as NaN, as a damaged file may hold it
        answer = app.tool('open_file', {'path': str(path)}, timeout=120)
        refused_with_do(answer, f'a session.json with {what}')
        need('damaged' in answer['error'], f'a session.json with {what} was refused without saying it is damaged: {short(answer["say"])}')
        now = app.tool('decisions')
        need('error' not in now and now.get('session') == ring['session'],
             f'after refusing a session.json with {what} the open session is not the ring as it was: {short(now.get("say"))}')
        status, _, mold = app.raw('GET', '/result/mold.json')
        need(status == 200 and json.loads(mold).get('file') == RING.name, f'after refusing {what} the window is not shown the ring')
    marked = folder / 'bom' / 'session.json'
    marked.parent.mkdir()
    marked.write_bytes(b'\xef\xbb\xbf' + json.dumps(dict(good, decisions=[pull([0, 0, 1]), undo])).encode('utf-8'))
    opened = app.tool('open_file', {'path': str(marked)}, timeout=120)
    need('error' not in opened and opened['say'].startswith('Opened'), f'a session.json with a byte-order mark: {short(opened.get("say"))}')
    rows = app.tool('decisions')
    need(len(rows.get('decisions') or []) == 2, f'the byte-order-marked session did not replay its 2 decisions: {short(rows.get("say"))}')
    return (f'{len(damaged)} damaged session.json files refused as damaged, the ring stayed open each time; '
            'a byte-order-marked one opened with its 2 decisions')


# ------------------------------------------------------------------ 2. the window tools and the tools lock

class StandIn:
    """Stands where the window would, over HTTP as the window does: shows every result it is told of, and answers each
    job `delay` seconds after it first gets it (view with a state, clicked with nothing, picture with a small JPEG)."""

    def __init__(self, port, delay):
        self.base, self.delay, self.running, self.seen = f'http://127.0.0.1:{port}', delay, True, set()
        self.jobs = []
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def send(self, path, body):
        request = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=30) as answer:
            answer.read()

    def loop(self):
        have = ''
        while self.running:
            try:
                with urllib.request.urlopen(f'{self.base}/bridge/next?page=r5-stand-in&have={have}', timeout=40) as answer:
                    got = json.loads(answer.read())
                if got['version'] != have:
                    have = got['version']
                    self.send('/bridge/done', {'shown': have})
            except OSError:
                time.sleep(0.2)
                continue
            job = got.get('job')
            if job and job['n'] not in self.seen:
                self.seen.add(job['n'])
                self.jobs.append(job)
                threading.Timer(self.delay, self.answer, (job,)).start()

    def answer(self, job):
        result = {'view': dict(view={'from': [0, 0, 1]}, text='Timeline at 0.', parts=[]),
                  'picture': 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0 stand-in \xff\xd9').decode()}.get(job['call'])
        try:
            self.send('/bridge/done', {'n': job['n'], 'result': result})
        except OSError:
            pass


def window_waits(ctx):
    """While view, clicked and picture wait for a slow window, every other tool still answers at once, and two
    pictures taken together are two files. Old code (test-app2.md D9): the three held the tools lock for the whole
    wait (picture up to 20 s, view and clicked 10 s), so decisions sent 1 s into a picture took 19 s.
    Catches: the tools lock held while a window is waited for; two pictures written to one file."""
    from checks_r4_app1 import own_app
    app = own_app(ctx)
    window = None
    try:
        opened = app.tool('open_file', {'path': str(BOX)})
        need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
        window = StandIn(app.port, delay=8.0)
        time.sleep(1.0)
        answers = {}

        def ask(name):
            answers[name] = app.call(name, {}, timeout=90)
        waiting = [threading.Thread(target=ask, args=(name,)) for name in ('picture', 'clicked', 'view')]
        for t in waiting:
            t.start()
        time.sleep(1.0)
        rows, seconds = app.call('decisions', timeout=90)
        for t in waiting:
            t.join(90)
        need('error' not in rows, f'decisions while the window was waited for: {short(rows.get("say"))}')
        need(seconds < 4.0, f'decisions took {seconds:.1f} s while picture, clicked and view waited 8 s for the window '
                            '(the tools lock was held)')
        for name in ('picture', 'clicked', 'view'):
            got = answers.get(name, ({}, 0))[0]
            need(got.get('say') and 'error' not in got, f'{name} behind a window answering in 8 s: {short(got)}')
        need(Path(answers['picture'][0]['file']).is_file(), 'the picture was not saved')
        window.delay = 0.5
        pair = []
        both = [threading.Thread(target=lambda: pair.append(app.call('picture', {}, timeout=90)[0])) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join(90)
        files = {p.get('file') for p in pair}
        need(len(pair) == 2 and len(files) == 2 and all(f and Path(f).is_file() for f in files),
             f'two pictures taken together did not give two files: {short([p.get("say") for p in pair])}')
    finally:
        if window:
            window.running = False
        app.cleanup()
    return f'decisions answered in {seconds:.2f} s while picture, clicked and view waited 8 s for the window; two pictures at once, two files'


# ------------------------------------------------------------------ 3. wrong-typed arguments

def box_at_z(app):
    opened = app.tool('open_file', {'path': str(BOX)})
    need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
    pulled = app.tool('set_pull', {'direction': [0, 0, 1]}, timeout=180)
    need('error' not in pulled, f'set_pull +Z on the box: {short(pulled.get("say"))}')
    if pulled.get('build_status') == 'checking':
        app.tool('wait_build', {}, timeout=180)
    lumps = app.tool('caught').get('lumps') or []
    need(lumps, 'the box at +Z has no caught lump to name')
    return lumps[0]['name']


def wrong_numbers(ctx):
    """Numbers of the wrong type are refused with what to send, never "Something went wrong" and never a Python
    message, and nothing is recorded. Old code (test-app2.md D3, test-app1.md 10): faces min_area or limit as text,
    limit NaN or Infinity; a step of NaN; a cut with text coordinates; face "2" written as a superscript; try or keep
    with lump NaN answered "Something went wrong" with a do about undoing (keep with a Python message). Also a lifter
    step_mm, a pin diameter and a point of NaN or Infinity, which were recorded and written into session.json.
    Catches: a refusal an agent cannot act on, a non-finite number written into the decision list."""
    app = ctx['app']
    lump = box_at_z(app)
    before = len(app.rows())
    NaN, Inf = b'NaN', b'Infinity'
    calls = [
        ('faces', b'{"min_area": "abc"}'), ('faces', b'{"limit": "abc"}'), ('faces', b'{"limit": NaN}'),
        ('faces', b'{"limit": Infinity}'), ('faces', b'{"min_area": NaN}'),
        ('free_lump', b'{"lump": "%s", "piece": "slider", "direction": [1, 0, 0], "step": NaN}' % lump.encode()),
        ('free_lump', b'{"lump": "%s", "piece": "slider", "direction": [1, 0, 0], "cut": [{"at": ["a", 0, 0], "normal": [0, 0, 1]}]}' % lump.encode()),
        ('free_lump', b'{"lump": "%s", "piece": "lifter", "direction": [1, 0, 0], "step_mm": NaN}' % lump.encode()),
        ('add_slider', '{"faces": ["\u00b2"], "direction": [1, 0, 0]}'.encode()),
        ('add_slider', b'{"faces": [[NaN, 0, 0]], "direction": [1, 0, 0]}'),
        ('add_pin', b'{"point": [0, 0, NaN], "direction": [0, 0, 1], "diameter_mm": 2}'),
        ('add_pin', b'{"point": [0, 0, 0], "direction": [0, 0, 1], "diameter_mm": Infinity}'),
        ('try', b'{"lump": NaN, "piece": "slider", "direction": [1, 0, 0]}'),
        ('keep', b'{"pieces": NaN}'),
        ('keep', b'{"pieces": [Infinity]}'),
    ]
    for name, body in calls:
        status, answer = post(app, name, body)
        refused_with_do(answer, f'{name} {body.decode()}'.encode('ascii', 'replace').decode())
        need('Error' not in answer['error'] and 'cannot convert' not in answer['error'],
             f'{name} {short(body.decode(), 60)} answered with a Python message: {short(answer["error"])}'.encode('ascii', 'replace').decode())
    rows = app.rows()
    need(len(rows) == before, f'a call with a wrong number was recorded: {short(rows[before:])}')
    return f'{len(calls)} calls with text, NaN or Infinity where a number goes refused with what to send; nothing recorded'


def minus_lump(ctx):
    """A draft lump is named by its number from 1: "-1" is refused as -1 is, never read as lump 1. Old code
    (test-app2.md D5): try {"lump": "-1"} answered for draft lump 1, and keep "-1" would record lump 1's piece.
    Catches: a sign dropped from a lump number."""
    app = ctx['app']
    opened = app.tool('open_file', {'path': str(BOX)})
    need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
    look = app.tool('look', timeout=120)
    need(look.get('draft', {}).get('lumps'), f'the box has no draft lumps: {short(look.get("say"))}')
    for spelled in ('-1', 'lump -1', '- 1'):
        answer = app.tool('try', {'lump': spelled, 'piece': 'slider', 'direction': [1, 0, 0]})
        refused_with_do(answer, f'try with lump "{spelled}"')
        kept = app.tool('keep', {'pieces': spelled})
        refused_with_do(kept, f'keep "{spelled}"')
    need(app.rows() == [], 'keep "-1" recorded something')
    return 'try and keep with draft lump "-1", "lump -1", "- 1" refused; nothing recorded'


def not_objects(ctx):
    """Arguments that are not a JSON object are refused with say, error and do, through HTTP and through MCP; a null
    body is such arguments; a body that is not JSON is a 400 that still starts with say. Old code (test-app2.md D2):
    a null body was HTTP 400 {"error": ...} without say; MCP turned arguments [] into {} and called the tool.
    Catches: a refusal without a do, an answer without say, a tool run with arguments it was not sent."""
    import subprocess
    import sys
    from harness import ROOT
    app = ctx['app']
    for body in (b'[]', b'5', b'"x"', b'null'):
        status, answer = post(app, 'caught', body)
        need(status == 200, f'body {body.decode()}: HTTP {status}')
        refused_with_do(answer, f'body {body.decode()}')
    status, _, data = app.raw('POST', '/tool/caught', {'Content-Type': 'application/json'}, b'{"a": ')
    answer = json.loads(data)
    need(status == 400 and list(answer)[:1] == ['say'] and answer.get('do'), f'a body that is not JSON: HTTP {status} {short(answer)}')
    lines = [dict(jsonrpc='2.0', id=1, method='initialize', params={})]
    lines += [dict(jsonrpc='2.0', id=2 + k, method='tools/call', params=dict(name='decisions', arguments=a)) for k, a in enumerate(([], 5, 'x'))]
    done = subprocess.run([sys.executable, '-B', str(ROOT / 'prometheus' / 'mcp.py'), '--port', str(app.port)],
                          input='\n'.join(json.dumps(x) for x in lines) + '\n', capture_output=True, text=True, encoding='utf-8', timeout=120)
    replies = {m.get('id'): m for m in (json.loads(x) for x in done.stdout.splitlines() if x.strip())}
    for k, a in enumerate(([], 5, 'x')):
        got = (replies.get(2 + k) or {}).get('result') or {}
        need(got.get('isError') is True, f'MCP decisions with arguments {json.dumps(a)} was not refused: {short(got)}')
        refused_with_do(got.get('structuredContent') or {}, f'MCP decisions with arguments {json.dumps(a)}')
    return 'bodies [], 5, "x", null refused with say and do; a broken body is a 400 with say; MCP arguments [], 5, "x" refused with a do'


def comment_surrogate(ctx):
    """A comment whose text or name holds a lone surrogate (a broken letter some clients send) is refused in words,
    and nothing half saved is left. Old code (test-app2.md D6): "Something went wrong in comment." and C-001.md.new
    left in the feedback folder. In this process, against a folder of its own.
    Catches: a half-saved note, a refusal without a do."""
    from checks_harden import app_module
    mod = app_module()
    folder = scratch('r5-app-feedback-') / 'feedback'
    tools = mod.Tools(None, scratch('r5-app-comment-home-'), mod.Bridge(), feedback=folder)
    for args in ({'text': 'lone \ud800 surrogate'}, {'text': 'fine', 'who': 'Ann \udfff'}):
        try:
            tools.run('comment', args)
        except mod.Refusal as refusal:
            need(refusal.do, f'refusing a comment with a lone surrogate says nothing to do')
        except Exception as error:
            need(False, f'a comment with a lone surrogate: {type(error).__name__}')
        else:
            need(False, 'a comment with a lone surrogate was saved')
    left = sorted(p.name for p in folder.iterdir()) if folder.exists() else []
    need(not left, f'a refused comment left {left} in the feedback folder')
    saved = tools.run('comment', {'text': 'after the refusals'})
    need(saved['file'] == 'C-001.md', f'the next comment is {saved["file"]}, not C-001.md')
    return 'comments with a lone surrogate in text or who refused with a do, nothing left behind; the next is C-001.md'


# ------------------------------------------------------------------ 4. view's numbers and look's words

def look_and_view(ctx):
    """view refuses NaN and Infinity in section_depth, section_push and section_turn before the window is asked;
    look says the pictures are still being drawn while they are, and never lists a picture that is not on disk.
    Old code: the NaN went to the window (test-app2.md D4: the real window's parser drops such a job, so the tool
    waited 10 s); look said "The pictures could not be drawn" while they were being drawn (D7, seen with --budget
    0.05 here), and after the PNGs were deleted it still listed four (D8).
    Catches: a non-finite number sent to the window, a failure reported for work still going on, a stale path."""
    from checks_r4_app1 import own_app
    app = own_app(ctx, extra=['--budget', '0.05'])
    window = None
    try:
        opened = app.tool('open_file', {'path': str(BOX)})
        need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
        early = app.tool('look')
        need('could not be drawn' not in early.get('say', ''), f'look while the pictures are drawn: {short(early.get("say"))}')
        until, pics = time.time() + 120, []
        while time.time() < until and len(pics) < 3:
            got = app.tool('look')
            pics = got.get('pictures') or []
            time.sleep(0.5)
        need(len(pics) >= 3 and all(Path(p).is_file() for p in pics), f'look never listed its pictures: {short(got.get("say"))}')
        for p in pics:
            Path(p).unlink()
        gone = app.tool('look')
        listed = gone.get('pictures') or []
        need(all(Path(p).is_file() for p in listed), f'look lists {len(listed)} pictures that are not on disk: {short(gone.get("say"))}')
        need(not gone['say'].startswith(f'Card and {len(pics)} pictures'), f'look after the pictures were deleted: {short(gone.get("say"))}')
        window = StandIn(app.port, delay=0.2)
        time.sleep(1.0)
        for body in (b'{"section_depth": NaN}', b'{"section_push": Infinity}', b'{"section_turn": [NaN, 0]}',
                     b'{"section_depth": -Infinity}'):
            status, answer = post(app, 'view', body)
            refused_with_do(answer, f'view {body.decode()}')
        need(not [j for j in window.jobs if j.get('call') == 'view'], f'view sent the window {short(window.jobs)}')
    finally:
        if window:
            window.running = False
        app.cleanup()
    return (f'look while drawing: "{short(early.get("say"), 70)}"; after deleting {len(pics)} PNGs it lists none that are gone; '
            'view refused 4 non-finite section numbers before asking the window')


# ------------------------------------------------------------------ 5. the app's own search for ways out

def ways_ceiling(ctx):
    """The app's background search for ways out gets its own ceiling (WAYS_CEILING, 60 s or more), not the 8 s
    answer time of a build tool, both for the search of a retained build and for the rebuild with ways when the
    retained one is gone; wait_ways still answers within BUDGET. Old code (ways.md): eng.ways(retained,
    budget=BUDGET), so on a slow machine the search stopped at 8 s and its partial result was kept as final.
    In this process, with a stand-in engine that notes the budgets it is given.
    Catches: the background search cut at the interactive budget again."""
    from checks_harden import app_module
    mod = app_module()
    seen = {}

    class Stop(Exception):
        pass

    class Eng:
        def ways(self, retained, budget=8.0):
            seen['ways'] = budget
            return dict(status='unavailable', ways={})

        def build(self, tri, pull, budget=8.0, **rest):
            seen['build'] = budget
            raise Stop()

    class Holder:
        def get(self):
            return Eng()
    tools = mod.Tools(Holder(), scratch('r5-app-ways-home-'), mod.Bridge())
    b = dict(retained=object(), tri=None, entry=dict(pull=[0, 0, 1]), args=dict(decisions=[], guess=False, budget=mod.BUDGET))
    tools.published_builds = {'part': b}
    try:
        tools.search_ways(None, 'part', b)
    except Stop:
        pass
    ceiling = getattr(mod, 'WAYS_CEILING', None)
    need(seen.get('ways') is not None and seen['ways'] > mod.BUDGET, f'the search of a retained build was given {seen.get("ways")} s, '
                                                                    f'the {mod.BUDGET:g} s answer time')
    need(ceiling is not None and ceiling >= 60 and seen['ways'] == ceiling, f'the search was given {seen.get("ways")} s, not WAYS_CEILING ({ceiling})')
    need(seen.get('build') == ceiling, f'the rebuild with ways was given {seen.get("build")} s, not WAYS_CEILING ({ceiling})')
    need(ceiling <= mod.CEILING, f'WAYS_CEILING {ceiling} s is over the build ceiling {mod.CEILING:g} s')
    return f'the search and the rebuild with ways are given {ceiling:g} s (WAYS_CEILING), not the {mod.BUDGET:g} s answer time'
