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
