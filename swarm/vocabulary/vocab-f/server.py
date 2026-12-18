"""Prometheus tool server. Standard library only. Speaks the Model Context Protocol over standard input and output.

    python -B server.py [--engine <engine-folder>] [--home <folder-for-sessions>] [--window-port <port>]

The agent calls twelve tools (see TOOLS.md). The server holds the session: which file is open, the list of
decisions, and the latest build of each part. It builds by calling the engine's build.cmd and reads the
answer from the result folder. It never decides anything: every pull and every piece comes from a tool call.
"""
import base64
import hashlib
import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import geometry as g

HERE = Path(__file__).resolve().parent
BUILD_LIMIT = 300   # seconds, the same limit the judge uses
NO_WINDOW = 'Window not connected.'
NO_WINDOW_DO = 'Open the window, then ask again. Everything that does not need the window still works.'


class Refusal(Exception):
    """A tool could not do what was asked. `do` says what would make it work."""

    def __init__(self, error, do=''):
        super().__init__(error)
        self.error, self.do = error, do


def r(x, places=4):
    """Round numbers, lists and tuples for an answer."""
    if isinstance(x, (list, tuple)):
        return [r(v, places) for v in x]
    v = round(float(x), places)
    return 0.0 if v == 0 else v


def mm3(x):
    """A volume for an answer: one decimal, or three when it is tiny."""
    return r(x, 1 if abs(x) >= 10 else 3)


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def plural(n, word):
    return f'{n} {word}' + ('' if n == 1 else 's')


# ---------------------------------------------------------------- the window

class Window:
    """The link to the window. The page loads /bridge.js, which asks for work and calls window.prometheus."""

    def __init__(self):
        self.jobs, self.answers, self.last_seen, self.count = queue.Queue(), {}, 0.0, 0
        self.lock, self.session = threading.Lock(), None

    def connected(self):
        return time.time() - self.last_seen < 35

    def call(self, name, *args, wait=10):
        if not self.connected():
            raise Refusal(NO_WINDOW, NO_WINDOW_DO)
        with self.lock:
            self.count += 1
            n = self.count
        done = threading.Event()
        self.answers[n] = [done, None]
        self.jobs.put(dict(n=n, call=name, args=list(args)))
        if not done.wait(wait):
            self.answers.pop(n, None)
            raise Refusal(f'The window did not answer "{name}" within {wait} s.', 'Check the window is still open.')
        answer = self.answers.pop(n)[1]
        if answer.get('error'):
            raise Refusal(f"The window could not do \"{name}\": {answer['error']}")
        return answer.get('result')

    def serve(self, port):
        window = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, code, body, kind='application/json'):
                self.send_response(code)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.send(204, b'')

            def do_GET(self):
                path = self.path.split('?')[0]
                if path == '/bridge/next':
                    window.last_seen = time.time()
                    try:
                        job = window.jobs.get(timeout=20)
                    except queue.Empty:
                        job = None
                    window.last_seen = time.time()
                    return self.send(200, json.dumps(job).encode())
                if path == '/bridge.js':
                    return self.send(200, (HERE / 'bridge.js').read_bytes(), 'text/javascript')
                if path.startswith('/result/') and window.session:
                    root = window.session.folder.resolve()
                    target = (root / path[len('/result/'):]).resolve()
                    if root in target.parents and target.is_file():
                        kind = 'application/json' if target.suffix == '.json' else 'application/octet-stream'
                        return self.send(200, target.read_bytes(), kind)
                self.send(404, b'{}')

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
                window.last_seen = time.time()
                if self.path == '/bridge/done' and body.get('n') in window.answers:
                    slot = window.answers[body['n']]
                    slot[1] = body
                    slot[0].set()
                self.send(200, b'{}')

        server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()


# ---------------------------------------------------------------- the session

class Session:
    """One open file: its parts, the list of decisions, and the latest build of each part."""

    def __init__(self, folder, file, parts, engine):
        self.folder, self.file, self.parts, self.engine = Path(folder), Path(file), parts, Path(engine)
        self.log, self.current, self.replayed_from = [], parts[0]['name'], None
        self.built = {}        # part name -> the latest build: mold.json entry, measured lumps, seconds, ...
        self.names = {}        # part name -> the book that keeps lump names steady from build to build
        self.part_faces = {}   # part name -> the part's triangles, read once per build

    # ---- the list of decisions

    def save(self):
        doc = dict(format='prometheus-session-1', file=str(self.file), parts=self.parts, current=self.current,
                   decisions=self.log)
        if self.replayed_from:
            doc['replayed_from'] = self.replayed_from
        (self.folder / 'session.json').write_text(json.dumps(doc, indent=1), encoding='utf-8')
        (self.folder / 'decisions.md').write_text(self.as_text(), encoding='utf-8')

    def fold(self):
        """Read the list from the top. Returns (state, status): for each part the pull and the pieces in
        force, and for every entry one phrase saying where it stands now."""
        dead, by = set(), {}
        for d in reversed(self.log):
            if d['kind'] == 'undo' and d['id'] not in dead:
                dead.add(d['undoes'])
                by[d['undoes']] = d['id']
        state = {p['name']: dict(pull=None, pieces=[]) for p in self.parts}
        status = {}
        for d in self.log:
            if d['id'] in dead:
                status[d['id']] = f"undone by {by[d['id']]}"
            elif d['kind'] == 'undo':
                status[d['id']] = 'in force'
            elif d['kind'] == 'pull':
                s = state[d['part']]
                if s['pull']:
                    status[s['pull']['id']] = f"replaced by {d['id']}"
                s['pull'] = d
                status[d['id']] = 'in force'
            else:
                state[d['part']]['pieces'].append(d)
                status[d['id']] = 'in force'
        for d in self.log:                              # a piece belongs to the pull it was decided under
            if d['kind'] in ('slider', 'lifter', 'pin') and status[d['id']] == 'in force':
                s = state[d['part']]
                if not s['pull'] or s['pull']['id'] != d['under']:
                    status[d['id']] = f"set aside with {d['under']}"
                    s['pieces'] = [p for p in s['pieces'] if p['id'] != d['id']]
        return state, status

    def record(self, **decision):
        entry = dict(id=f'd{len(self.log) + 1}', **{k: v for k, v in decision.items() if v not in (None, '')}, time=now())
        self.log.append(entry)
        return entry

    @staticmethod
    def words(d):
        if d['kind'] == 'pull':
            return f"pull {d['part']} along {r(d['dir'], 3)}" + (f" (from the {d['from'].lstrip('-')})" if d.get('from') != 'numbers' else '')
        if d['kind'] in ('slider', 'lifter'):
            verb = 'sliding' if d['kind'] == 'slider' else 'stepping'
            return f"{d['kind']} from {d['lump']} on {d['part']}, {verb} along {r(d['dir'], 3)}"
        if d['kind'] == 'pin':
            size = f", {d['diameter_mm']} mm" if d.get('diameter_mm') else ''
            return f"ejector pin on {d['part']} at {r(d['point'], 2)} along {r(d['dir'], 3)}{size}"
        return f"undo {d['undoes']}"

    @staticmethod
    def outcome(d):
        o = d.get('result')
        if not o:
            return ''
        if not o.get('built'):
            return 'not built: ' + o.get('problem', '')
        text = f"{o['caught']} caught, {o['caught_mm3']} mm3"
        if o.get('piece_made') is False:
            text += '; the engine made no piece for it'
        return text

    def as_text(self):
        _, status = self.fold()
        lines = [f'# Decisions for {self.file.name}', '', f'File: `{self.file}`', '',
                 '| id | decision | why | result when made | now |', '|---|---|---|---|---|']
        for d in self.log:
            lines.append(f"| {d['id']} | {self.words(d)} | {d.get('why', '')} | {self.outcome(d)} | {status[d['id']]} |")
        lines += ['', 'To replay: give `session.json` from this folder to the `open_file` tool, then call `build`.', '']
        return '\n'.join(lines)

    # ---- building

    def job_part(self, name, state):
        """What the engine is asked for one part: the contract's fields, plus the piece decisions in force."""
        part = next(p for p in self.parts if p['name'] == name)
        s = state[name]
        requests = []
        for d in s['pieces']:
            one = dict(id=d['id'], kind=d['kind'], at=d['at'] if d['kind'] != 'pin' else d['point'], dir=d['dir'])
            if d.get('diameter_mm'):
                one['diameter_mm'] = d['diameter_mm']
            requests.append(one)
        job = dict(solid=part['solid'], name=name, pull=s['pull']['dir'])
        if requests:
            job['decisions'] = requests
        return job

    def build(self, name, state=None):
        """Build one part from the decisions in force. Returns the summary. Raises Refusal if it cannot."""
        state = state or self.fold()[0]
        self.built.pop(name, None)
        self.part_faces.pop(name, None)
        if not state[name]['pull']:
            self.write_mold()
            raise Refusal(f'{name} has no pull.', 'Ask the engineer which way it pulls, then call set_pull.')
        job_part = self.job_part(name, state)
        info = self.file.stat()
        key = hashlib.sha1(json.dumps([str(self.file), info.st_size, info.st_mtime_ns, str(self.engine), job_part],
                                      sort_keys=True).encode()).hexdigest()[:12]
        out = self.folder / 'builds' / key
        cached = (out / 'mold.json').exists()
        seconds = 0.0
        if not cached:
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True)
            (out / 'job.json').write_text(json.dumps(dict(step=str(self.file), parts=[job_part]), indent=1))
            started = time.perf_counter()
            try:
                done = subprocess.run(['cmd', '/c', str(self.engine / 'build.cmd'), str(out / 'job.json'), str(out)],
                                      cwd=self.engine, capture_output=True, text=True, timeout=BUILD_LIMIT,
                                      stdin=subprocess.DEVNULL)
                problem = ((done.stderr or done.stdout).strip().splitlines()[-1:] or ['no message']) if done.returncode else None
            except subprocess.TimeoutExpired:
                problem = [f'no result within {BUILD_LIMIT} s']
            except OSError as error:
                problem = [str(error)]
            seconds = time.perf_counter() - started
            if problem is None and not (out / 'mold.json').exists():
                problem = ['the engine wrote no mold.json']
            if problem is not None:
                shutil.rmtree(out, ignore_errors=True)
                self.write_mold()
                raise Refusal(f'The engine failed on {name}: {problem[0][:200]}',
                              'Nothing is shown for this part until a build succeeds. Undo the last decision, or try another.')
        doc = json.loads((out / 'mold.json').read_text(encoding='utf-8'))
        entry = next((p for p in doc['parts'] if p.get('name') == name), doc['parts'][0])
        prefix = f'builds/{key}/'
        entry['part'], entry['block'] = prefix + entry['part'], prefix + entry['block']
        entry.setdefault('caught', [])
        for body in entry['pieces'] + entry['caught']:
            body['mesh'] = prefix + body['mesh']
        lumps = self.name_lumps(name, state[name]['pull']['id'], entry)
        self.built[name] = dict(entry=entry, lumps=lumps, seconds=round(seconds, 2), cached=cached,
                                engine=doc.get('engine', self.engine.name), ways={})
        self.write_mold()
        return self.summary(name)

    def name_lumps(self, name, pull_id, entry):
        """Measure the caught lumps and give each the name it had in the last build, if it is the same lump.

        Engines number lumps afresh on every build. A name that moved from one lump to another between
        two builds would make the agent free the wrong one, so a name follows its lump, matched by position.
        A new pull starts the names again from caught-1.
        """
        book = self.names.get(name)
        if not book or book['pull_id'] != pull_id:
            book = self.names[name] = dict(pull_id=pull_id, next=1, known={})
        lumps, unused = {}, dict(book['known'])
        for c in entry['caught']:
            vol, centre, box = g.measure(g.read_stl(self.folder / c['mesh']))
            limit = max(0.5, 0.25 * g.length(g.sub(box[1], box[0])))
            near = min(unused, key=lambda k: g.length(g.sub(unused[k], centre)), default=None)
            if near is not None and g.length(g.sub(unused[near], centre)) <= limit:
                label = near
                del unused[near]
            else:
                label, book['next'] = f"caught-{book['next']}", book['next'] + 1
            c['name'] = label
            book['known'][label] = centre
            lumps[label] = dict(mm3=vol, centre=centre, box=box, mesh=c['mesh'], note=c.get('note', ''))
        return lumps

    def write_mold(self):
        """The result folder the window shows: one mold.json holding every part that has a current build."""
        doc = dict(format='prometheus-mold-2', engine=self.engine.name,
                   parts=[self.built[p['name']]['entry'] for p in self.parts if p['name'] in self.built])
        temp = self.folder / 'mold.json.new'
        temp.write_text(json.dumps(doc, indent=1), encoding='utf-8')
        temp.replace(self.folder / 'mold.json')

    def summary(self, name):
        b = self.built[name]
        e = b['entry']
        total = sum(l['mm3'] for l in b['lumps'].values())
        return dict(part=name, pull=r(e['pull']),
                    pieces=[dict(name=p['name'], role=p['role'], dir=r(p['moves'][-1]['dir'])) for p in e['pieces']],
                    caught=[dict(name=k, mm3=mm3(v['mm3'])) for k, v in b['lumps'].items()],
                    caught_mm3=mm3(total), engine=b['engine'],
                    seconds=b['seconds'], **({'from_cache': True} if b['cached'] else {}))

    # ---- reading a build

    def faces_of(self, name):
        if name not in self.part_faces:
            tris = g.read_stl(self.folder / self.built[name]['entry']['part'])
            self.part_faces[name] = (tris, g.faces(tris))
        return self.part_faces[name]

    def lump_report(self, name, label):
        b = self.built[name]
        lump = b['lumps'][label]
        if label not in b['ways']:
            pull = g.unit(b['entry']['pull'])
            part = self.faces_of(name)[1]
            mine = g.faces(g.read_stl(self.folder / lump['mesh']))
            touch = g.touching(mine, part, lump['box'])
            if touch is None:
                b['ways'][label] = None
            else:
                held = dict(touches_part_mm2=r(sum(f.area for f in touch), 1),
                            part_over_it_mm2=r(sum(f.area for f in touch if g.dot(f.n, pull) > 0.05), 1),
                            part_under_it_mm2=r(sum(f.area for f in touch if g.dot(f.n, pull) < -0.05), 1))
                if touch:
                    big = max(touch, key=lambda f: f.area)
                    held['largest_face'] = dict(point=r(big.mid, 3), looks_toward=r(g.mul(big.n, -1.0)))
                ways = g.ways_out(mine, part, touch, pull)
                for w in ways:
                    w['dir'] = r(w['dir'])
                b['ways'][label] = dict(held=held, frees=ways)
        out = dict(name=label, mm3=mm3(lump['mm3']), centre=r(lump['centre'], 2),
                   size=r(g.sub(lump['box'][1], lump['box'][0]), 2))
        if b['ways'][label] is None:
            out['frees'] = 'too detailed to work out here'
        else:
            out.update(b['ways'][label])
        if lump['note']:
            out['engine_note'] = lump['note']
        return out


# ---------------------------------------------------------------- the tools

class Tools:
    def __init__(self, engine, home, window):
        self.engine, self.home, self.window, self.session = Path(engine).resolve(), Path(home).resolve(), window, None
        self.pictures = 0

    def need_session(self):
        if not self.session:
            raise Refusal('No file is open.', 'Call open_file with the path of a STEP file.')
        return self.session

    def need_build(self):
        s = self.need_session()
        if s.current not in s.built:
            if not s.fold()[0][s.current]['pull']:
                raise Refusal(f'{s.current} has no pull yet, so nothing is built.',
                              'Ask the engineer which way it pulls, then call set_pull.')
            raise Refusal(f'{s.current} is not built.', 'Call build.')
        return s, s.built[s.current]

    # ---- directions and points, as every tool accepts them

    def direction(self, spec):
        """A direction as given to a tool -> (unit vector, where it came from)."""
        s = self.need_session()
        if isinstance(spec, str) and re.fullmatch(r'\s*\[?\s*[\d.eE+-]+(\s*[, ]\s*[\d.eE+-]+){2}\s*\]?\s*', spec):
            try:
                spec = [float(x) for x in re.split(r'[,\s]+', spec.strip(' []'))]
            except ValueError:
                pass
        if isinstance(spec, (list, tuple)):
            if len(spec) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in spec):
                raise Refusal('A direction given as numbers is three numbers: [x, y, z].')
            try:
                return r(g.unit(tuple(float(x) for x in spec)), 12), 'numbers'
            except ValueError:
                raise Refusal('The direction [0, 0, 0] has no length.', 'Give a direction that points somewhere.')
        how = 'Use [x, y, z] or one of "view", "face", "hole", "pull", with "-" in front to reverse it.'
        if not isinstance(spec, str):
            raise Refusal('That is not a direction.', how)
        word = spec.strip().lower()
        flip = word.startswith('-')
        word = word.lstrip('+-')
        if word == 'pull':
            pull = s.fold()[0][s.current]['pull']
            if not pull:
                raise Refusal(f'{s.current} has no pull yet.', 'Set the pull first, or give the direction as numbers.')
            d = tuple(pull['dir'])
        elif word == 'view':
            d = tuple(self.window.call('state')['look_from'])
        elif word in ('face', 'hole'):
            click = self.window.call('clicked')
            if not click:
                raise Refusal('No face has been clicked yet.', 'Ask the engineer to click the face in the window.')
            d = tuple(click['normal'])
            if word == 'hole':
                if s.current not in s.built:
                    raise Refusal('Finding a hole needs the part mesh, which exists only after a first build.',
                                  'Set a pull as numbers or from the view first, or give the axis as numbers.')
                toward = tuple(self.window.call('state')['look_from'])
                d = g.hole_axis(s.faces_of(s.current)[0], tuple(click['point']), toward)
                if d is None:
                    raise Refusal('The clicked face is not a round hole or boss: no axis found.',
                                  'Ask the engineer to click the wall of the hole, or give the axis as numbers.')
        else:
            raise Refusal(f'Unknown direction "{spec}".', how)
        d = g.unit(d)
        return r(g.mul(d, -1.0) if flip else d, 12), ('-' if flip else '') + word

    def point(self, spec):
        if isinstance(spec, (list, tuple)) and len(spec) == 3 and all(isinstance(x, (int, float)) for x in spec):
            return r(spec, 4)
        if isinstance(spec, str) and spec.strip().lower() == 'clicked':
            click = self.window.call('clicked')
            if not click:
                raise Refusal('No face has been clicked yet.', 'Ask the engineer to click the spot in the window.')
            return r(click['point'], 4)
        if isinstance(spec, str) and self.session and self.session.current in self.session.built:
            b = self.session.built[self.session.current]
            if spec in b['lumps']:
                return r(b['lumps'][spec]['centre'], 4)
        raise Refusal('That is not a point.', 'Use [x, y, z] in millimetres, "clicked", or the name of a caught lump.')

    # ---- deciding and building

    def decide(self, s, entry, lead):
        """Save a new entry, build its part, note the outcome on the entry, and answer."""
        answer = dict(decision=entry['id'])
        try:
            answer.update(s.build(entry['part']))
            made = None
            if entry['kind'] in ('slider', 'lifter', 'pin'):
                made = any(p.get('decision') == entry['id'] for p in s.built[entry['part']]['entry']['pieces'])
                answer['piece_made'] = made
            entry['result'] = dict(built=True, caught=len(answer['caught']), caught_mm3=answer['caught_mm3'],
                                   engine=answer['engine'], seconds=answer['seconds'],
                                   **({} if made is None else {'piece_made': made}))
            if made is False:
                say = (f"{lead} The engine \"{answer['engine']}\" made no piece for it, so the mold is unchanged. "
                       f'{self.count_words(answer)}')
            else:
                say = f'{lead} {self.count_words(answer)}'
        except Refusal as refusal:
            entry['result'] = dict(built=False, problem=refusal.error)
            answer.update(part=entry['part'], built=False, problem=refusal.error)
            say = f'{lead} Nothing is built: {refusal.error}'
        s.save()
        self.show(s)
        return dict(say=say, **answer)

    @staticmethod
    def count_words(summary):
        n = len(summary['caught'])
        took = 'Reused an earlier build.' if summary.get('from_cache') else f"Built in {summary['seconds']} s."
        if not n:
            return f'{took} Nothing caught.'
        return f"{took} {plural(n, 'lump')} caught, {summary['caught_mm3']} mm3."

    def show(self, s):
        """Tell the window, if there is one, to show the newest result. The window keeps its timeline where it is."""
        self.window.session = s
        if self.window.connected():
            try:
                self.window.call('load', '/result', wait=5)
                self.window.call('part', s.current, wait=5)
            except Refusal:
                pass

    def open_file(self, path, names=None):
        source = Path(path)
        if not source.is_file():
            raise Refusal(f'No file at {path}.', 'Give the full path of a STEP file or of a saved session.json.')
        log, replayed = [], None
        if source.suffix.lower() == '.json':
            try:
                doc = json.loads(source.read_text(encoding='utf-8'))
            except ValueError:
                doc = {}
            if doc.get('format') != 'prometheus-session-1':
                raise Refusal('That JSON file is not a Prometheus session.')
            file, parts, log, replayed = Path(doc['file']), doc['parts'], doc['decisions'], str(source.resolve())
            if not file.is_file():
                file = source.parent / file.name
            if not file.is_file():
                raise Refusal(f"The session's STEP file is missing: {doc['file']}.",
                              'Put the STEP file next to session.json and open the session again.')
        else:
            file = source.resolve()
            text = file.read_text(encoding='latin-1')
            if 'ISO-10303-21' not in text[:200]:
                raise Refusal('That is not a STEP file.', 'Export the part as STEP (.step or .stp).')
            found = re.findall(r"\b(?:MANIFOLD_SOLID_BREP|BREP_WITH_VOIDS)\s*\(\s*'([^']*)'", text)
            if not found:
                raise Refusal('No solid bodies in that file.', 'Export the part as a solid, not as surfaces.')
            if names is not None:
                clean = [re.sub(r'[^A-Za-z0-9_-]+', '-', str(n)).strip('-') for n in names]
                if len(clean) != len(found) or len(set(clean)) != len(clean) or not all(clean):
                    raise Refusal(f"The file has {plural(len(found), 'part')}; names must be that many, all different.")
            elif len(found) == 1:
                clean = [re.sub(r'[^A-Za-z0-9_-]+', '-', file.stem).strip('-') or 'part-1']
            else:
                clean = [f'part-{i + 1}' for i in range(len(found))]
            parts = [dict(solid=i, name=n) for i, n in enumerate(clean)]
        stem = re.sub(r'[^A-Za-z0-9_-]+', '-', file.stem).strip('-') or 'file'
        n = 1
        while (self.home / f'{stem}-{n}').exists():
            n += 1
        folder = self.home / f'{stem}-{n}'
        folder.mkdir(parents=True)
        s = self.session = Session(folder, file, parts, self.engine)
        s.log, s.replayed_from = log, replayed
        s.save()
        s.write_mold()
        self.window.session = s
        state, _ = s.fold()
        listed = [dict(name=p['name'], solid=p['solid'],
                       pull=state[p['name']]['pull']['dir'] if state[p['name']]['pull'] else None) for p in parts]
        say = f"Opened {file.name}: {plural(len(parts), 'part')}. "
        if log:
            say += f"{plural(len(log), 'entry').replace('entrys', 'entries')} loaded from the saved session. Nothing is built yet: call build."
        else:
            say += 'No pull is set, so nothing is built yet.'
        return dict(say=say, file=str(file), parts=listed, current=s.current, session=str(folder / 'session.json'))

    def switch_part(self, part):
        s = self.need_session()
        names = [p['name'] for p in s.parts]
        if part not in names:
            raise Refusal(f'No part called "{part}".', 'Parts in this file: ' + ', '.join(names) + '.')
        s.current = part
        s.save()
        pull = s.fold()[0][part]['pull']
        answer = dict(part=part, pull=pull['dir'] if pull else None)
        if part in s.built:
            answer.update(s.summary(part))
            answer.pop('from_cache', None)
            say = (f"Now on {part}. {plural(len(answer['caught']), 'lump')} caught, {answer['caught_mm3']} mm3."
                   if answer['caught'] else f'Now on {part}. Nothing caught.')
        else:
            say = f"Now on {part}. {'Not built yet: call build.' if pull else 'No pull set.'}"
        if self.window.connected():
            try:
                self.window.call('part', part, wait=5)
            except Refusal:
                pass
        return dict(say=say, **answer)

    def set_pull(self, direction, why=None):
        s = self.need_session()
        d, source = self.direction(direction)
        aside = [p['id'] for p in s.fold()[0][s.current]['pieces']]
        entry = s.record(part=s.current, kind='pull', dir=d, **{'from': source}, why=why)
        answer = self.decide(s, entry, f'Pull set for {s.current}.')
        if aside:
            answer['set_aside'] = aside
            answer['say'] += (f" {plural(len(aside), 'piece decision')} made under the old pull set aside "
                              f"({', '.join(aside)}); undo {entry['id']} to bring them back.")
        return answer

    def build(self):
        s = self.need_session()
        state, _ = s.fold()
        rows, skipped, total_seconds = [], [], 0.0
        for p in s.parts:
            name = p['name']
            if not state[name]['pull']:
                skipped.append(name)
                continue
            try:
                row = s.build(name, state)
                total_seconds += row['seconds']
                recorded = next((d['result'] for d in reversed([state[name]['pull']] + state[name]['pieces'])
                                 if d.get('result', {}).get('built')), None)
                if s.replayed_from and recorded:
                    same = recorded['caught'] == len(row['caught']) and abs(recorded['caught_mm3'] - row['caught_mm3']) <= 0.2
                    row['matches_record'] = same
                    if not same:
                        row['record'] = dict(caught=recorded['caught'], caught_mm3=recorded['caught_mm3'], engine=recorded['engine'])
            except Refusal as refusal:
                row = dict(part=name, built=False, problem=refusal.error)
            rows.append(row)
        self.show(s)
        if not rows:
            raise Refusal('No part has a pull yet, so there is nothing to build.',
                          'Ask the engineer which way the part pulls, then call set_pull.')
        ok = [x for x in rows if 'caught' in x]
        say = (f"Built {len(ok)} of {plural(len(rows), 'part')} in {round(total_seconds, 2)} s. "
               + ' '.join(f"{x['part']}: {len(x['caught'])} caught, {x['caught_mm3']} mm3." for x in ok))
        if any(x.get('matches_record') is False for x in rows):
            say += ' This differs from the saved record.'
        elif s.replayed_from and ok and all(x.get('matches_record') for x in ok):
            say += ' Same as the saved record.'
        if skipped:
            say += f" No pull yet: {', '.join(skipped)}."
        return dict(say=say, parts=rows)

    def caught(self, lump=None):
        s, b = self.need_build()
        if lump is not None and lump not in b['lumps']:
            raise Refusal(f'No caught lump called "{lump}" on {s.current}.',
                          'Caught now: ' + (', '.join(b['lumps']) or 'nothing') + '.')
        labels = [lump] if lump else list(b['lumps'])
        shown = labels[:12]
        lumps = [s.lump_report(s.current, k) for k in shown]
        total = sum(b['lumps'][k]['mm3'] for k in labels)
        if not labels:
            return dict(say=f'Nothing is caught on {s.current}.', part=s.current, pull=r(b['entry']['pull']), lumps=[])
        first = [l['frees'][0]['piece'] if isinstance(l.get('frees'), list) and l['frees'] else None for l in lumps]
        say = (f"{plural(len(labels), 'lump')} caught on {s.current}, {mm3(total)} mm3. "
               f"{first.count('slider')} look free in one straight move, {first.count('lifter')} after a short step, "
               f'{first.count(None)} with no way out found.')
        if len(labels) > len(shown):
            say += f' Only the first {len(shown)} are listed; ask for the others by name.'
        return dict(say=say, part=s.current, pull=r(b['entry']['pull']), lumps=lumps,
                    note='Ways out are sampled against the part only. A build is the proof.')

    def free_lump(self, lump, piece, direction, why=None):
        s, b = self.need_build()
        if piece not in ('slider', 'lifter'):
            raise Refusal('piece must be "slider" or "lifter".')
        if lump not in b['lumps']:
            raise Refusal(f'No caught lump called "{lump}" on {s.current}.',
                          'Caught now: ' + (', '.join(b['lumps']) or 'nothing') + '.')
        d, source = self.direction(direction)
        entry = s.record(part=s.current, kind=piece, under=s.fold()[0][s.current]['pull']['id'], lump=lump,
                         at=r(b['lumps'][lump]['centre'], 4), dir=d, **{'from': source}, why=why)
        return self.decide(s, entry, f"Recorded {entry['id']}: {piece} from {lump} along {r(d, 3)}.")

    def add_pin(self, point, direction, diameter_mm=None, why=None):
        s = self.need_session()
        pull = s.fold()[0][s.current]['pull']
        if not pull:
            raise Refusal(f'{s.current} has no pull yet.', 'Set the pull before adding pins.')
        if diameter_mm is not None and not (isinstance(diameter_mm, (int, float)) and diameter_mm > 0):
            raise Refusal('diameter_mm must be a number above zero.')
        at = self.point(point)
        d, source = self.direction(direction)
        entry = s.record(part=s.current, kind='pin', under=pull['id'], point=at, dir=d, diameter_mm=diameter_mm,
                         **{'from': source}, why=why)
        return self.decide(s, entry, f"Recorded {entry['id']}: ejector pin at {r(at, 2)} along {r(d, 3)}.")

    def undo(self, decision=None):
        s = self.need_session()
        _, status = s.fold()
        by_id = {d['id']: d for d in s.log}
        if decision is None:
            target = next((d for d in reversed(s.log) if d['kind'] != 'undo' and not status[d['id']].startswith('undone')), None)
            if not target:
                raise Refusal('There is nothing to undo.')
        else:
            target = by_id.get(decision)
            if not target:
                raise Refusal(f'No decision called "{decision}".', 'Call decisions to see the list.')
            if status[target['id']].startswith('undone'):
                raise Refusal(f"{decision} is already {status[target['id']]}.",
                              f"To bring it back, undo {status[target['id']].split()[-1]}.")
        root, links = target, 1
        while root['kind'] == 'undo':
            root, links = by_id[root['undoes']], links + 1
        entry = s.record(part=root['part'], kind='undo', undoes=target['id'])
        back = 'Undone' if links % 2 else 'Brought back'
        answer = self.decide(s, entry, f"{back}: {s.words(root)} ({root['id']}).")
        state, _ = s.fold()
        answer['in_force'] = [d['id'] for d in [state[root['part']]['pull']] + state[root['part']]['pieces'] if d]
        return answer

    def decisions(self):
        s = self.need_session()
        _, status = s.fold()
        rows = []
        for d in s.log:
            row = dict(id=d['id'], decision=s.words(d), now=status[d['id']])
            if d.get('why'):
                row['why'] = d['why']
            if s.outcome(d):
                row['result'] = s.outcome(d)
            rows.append(row)
        live = sum(1 for d in s.log if d['kind'] != 'undo' and status[d['id']] == 'in force')
        entries = f"{len(s.log)} entr{'y' if len(s.log) == 1 else 'ies'}"
        return dict(say=f"{entries} in the list, {plural(live, 'decision')} in force.",
                    decisions=rows, current=s.current,
                    session=str(s.folder / 'session.json'), readable=str(s.folder / 'decisions.md'))

    # ---- the window

    def steps(self, s):
        """Where each piece has just left, on the timeline from 0 (closed) to 1 (open): equal shares, in leaving order."""
        pieces = s.built[s.current]['entry']['pieces'] if s.current in s.built else []
        return [dict(piece=p['name'], left_at=r((i + 1) / len(pieces), 3)) for i, p in enumerate(pieces)]

    def view(self, opening=None, look_from=None, section=None, section_through=None, highlight=None):
        s = self.need_session()
        if not self.window.connected():
            raise Refusal(NO_WINDOW, NO_WINDOW_DO)
        steps = self.steps(s)
        if opening is not None:
            if isinstance(opening, str):
                mark = next((x['left_at'] for x in steps if x['piece'] == opening), None)
                if mark is None:
                    raise Refusal(f'No piece called "{opening}" on the timeline.',
                                  'Pieces, in leaving order: ' + (', '.join(x['piece'] for x in steps) or 'none') + '.')
                opening = mark
            if isinstance(opening, bool) or not (isinstance(opening, (int, float)) and 0 <= opening <= 1):
                raise Refusal('opening is a number from 0 (closed) to 1 (fully open), or the name of a piece.')
            self.window.call('opening', float(opening))
        if look_from is not None:
            self.window.call('look', self.direction(look_from)[0])
        if section is not None:
            if isinstance(section, str) and section.strip().lower() == 'off':
                self.window.call('section', None)
            else:
                normal = self.direction(section)[0]
                if section_through is not None:
                    through = self.point(section_through)
                elif s.current in s.built:
                    lo, hi = g.measure(s.faces_of(s.current)[0])[2]
                    through = r([(a + b) / 2 for a, b in zip(lo, hi)], 3)
                else:
                    raise Refusal(f'{s.current} is not built, so there is nothing to cut.')
                self.window.call('section', dict(point=through, normal=normal))
        if highlight is not None:
            if isinstance(highlight, str) and highlight.strip().lower() == 'none':
                self.window.call('highlight', None)
            elif isinstance(highlight, str) and highlight.strip().lower() != 'clicked':
                self.window.call('highlight', dict(piece=highlight))
            else:
                self.window.call('highlight', dict(point=self.point(highlight)))
        state = self.window.call('state') or {}
        at = state.get('opening', 0)
        left = [x['piece'] for x in steps if x['left_at'] <= at + 1e-9]
        where = ', '.join(left) + ' out' if left else 'mold closed' if at == 0 else 'first piece moving'
        return dict(say=f'Timeline at {r(at, 3)}: {where}.', part=s.current, opening=at, steps=steps,
                    look_from=state.get('look_from'), section=state.get('section'), highlight=state.get('highlight'))

    def clicked(self):
        self.need_session()
        click = self.window.call('clicked')
        if not click:
            return dict(say='Nothing has been clicked yet.', clicked=None)
        return dict(say=f"Last click: a face of {click.get('part')} at {r(click['point'], 3)}, looking toward {r(click['normal'])}.",
                    part=click.get('part'), point=r(click['point'], 3), looks_toward=r(click['normal']))

    def picture(self):
        s = self.need_session()
        data = self.window.call('picture', wait=20)
        if not (isinstance(data, str) and data.startswith('data:image/png;base64,')):
            raise Refusal('The window did not return a picture.')
        self.pictures += 1
        (s.folder / 'pictures').mkdir(exist_ok=True)
        path = s.folder / 'pictures' / f'picture-{self.pictures}.png'
        raw = data.split(',', 1)[1]
        path.write_bytes(base64.b64decode(raw))
        return dict(say=f'Picture saved: {path.name}.', file=str(path), _image=raw)


# ---------------------------------------------------------------- the tool list, as the protocol sends it

WORDS = ['view', 'face', 'hole', 'pull', '-view', '-face', '-hole', '-pull']
XYZ = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}
DIRECTION_TEXT = ('[x, y, z] in the file\'s own axes (any length), or "view" (from the part toward the eye, as the window is '
                  'turned now), "face" (straight out of the face last clicked), "hole" (along the hole or round boss last '
                  'clicked, toward the eye), "pull" (the current part\'s pull). Put "-" in front of a word to reverse it.')
DIRECTION = {'description': 'A direction: ' + DIRECTION_TEXT, 'anyOf': [XYZ, {'type': 'string', 'enum': WORDS}]}
POINT = {'description': 'A point: [x, y, z] in millimetres in the file\'s own axes, or "clicked" (where the engineer last clicked).',
         'anyOf': [XYZ, {'type': 'string'}]}
WHY = {'type': 'string', 'description': "The engineer's reason, in their words. Shown in the list of decisions."}


def tool(name, description, properties=None, required=()):
    return dict(name=name, description=description,
                inputSchema=dict(type='object', properties=properties or {}, required=list(required), additionalProperties=False))


TOOLS = [
    tool('open_file', 'Open a STEP file and list its parts, or open a saved session.json to replay it. Starts a new session. Builds nothing.',
         {'path': {'type': 'string', 'description': 'Full path of a .step/.stp file, or of a session.json saved by an earlier session.'},
          'names': {'type': 'array', 'items': {'type': 'string'},
                    'description': 'Optional names for the parts, in file order, if the engineer gave some.'}}, ['path']),
    tool('switch_part', 'Make another part of the file the current part. Every other tool works on the current part. The window moves to it.',
         {'part': {'type': 'string', 'description': 'The part name, as open_file listed it.'}}, ['part']),
    tool('set_pull', 'Record the direction the current part pulls (the way its cavity half leaves) and build. '
                     'Call it only with a direction the engineer chose. Pieces decided under the old pull are set aside.',
         {'direction': DIRECTION, 'why': WHY}, ['direction']),
    tool('build', 'Build every part that has a pull, from the decisions in force. Needed after opening a saved session; '
                  'the deciding tools build by themselves.'),
    tool('caught', 'What steel is caught on the current part: each lump, where it is, where the part holds it, and which moves look free for it.',
         {'lump': {'type': 'string', 'description': 'Optional: one lump name, to ask about that lump only.'}}),
    tool('free_lump', 'Record the engineer\'s decision to make a slider or a lifter from a caught lump, and build. '
                      'For a slider the direction is the way it slides out. For a lifter it is the short first step that lets go of the part.',
         {'lump': {'type': 'string', 'description': 'The lump name, as caught listed it.'},
          'piece': {'type': 'string', 'enum': ['slider', 'lifter']},
          'direction': DIRECTION, 'why': WHY}, ['lump', 'piece', 'direction']),
    tool('add_pin', 'Record an ejector pin on the current part at a point, pushing in a direction, and build.',
         {'point': POINT, 'direction': DIRECTION,
          'diameter_mm': {'type': 'number', 'description': 'Optional pin diameter. Leave it out unless the engineer gave one.'},
          'why': WHY}, ['point', 'direction']),
    tool('undo', 'Take back one decision and build again. With no id: the latest decision not yet undone. '
                 'Nothing is deleted: the undo joins the list, and undoing the undo brings the decision back.',
         {'decision': {'type': 'string', 'description': 'Optional id from the list, such as "d3".'}}),
    tool('decisions', 'The list of decisions made so far, for every part, with what each one led to and whether it is still in force.'),
    tool('view', 'Change what the window shows, or with no arguments read it. Only what you name changes: the timeline stays where it was put.',
         {'opening': {'description': 'Timeline position: 0 is closed, 1 is fully open. Or a piece name: the moment that piece has just left.',
                      'anyOf': [{'type': 'number', 'minimum': 0, 'maximum': 1}, {'type': 'string'}]},
          'look_from': {'description': 'Where the eye sits, as a direction from the part toward the eye: ' + DIRECTION_TEXT,
                        'anyOf': DIRECTION['anyOf']},
          'section': {'description': 'Cut a section. The direction the cut face looks toward; steel on that side of the cut is hidden. '
                                     '"off" removes the cut. ' + DIRECTION_TEXT,
                      'anyOf': [XYZ, {'type': 'string', 'enum': WORDS + ['off']}]},
          'section_through': {'description': 'Where the cut passes: [x, y, z], "clicked", or a caught lump\'s name. Default: the middle of the part.',
                              'anyOf': POINT['anyOf']},
          'highlight': {'description': 'A piece or lump name, "clicked" for the face last clicked, [x, y, z] for the face at that point, or "none".',
                        'anyOf': [{'type': 'string'}, XYZ]}}),
    tool('clicked', 'The face the engineer last clicked in the window: which part, the point, and which way the face looks there.'),
    tool('picture', 'Take a picture of the window as it is now. Returns the image and the file it was saved to.'),
]

INSTRUCTIONS = ('Prometheus turns a pull direction into a tooling concept and shows what is caught. Decisions belong to the '
                'engineer: never choose a pull, a slider, a lifter or a pin yourself. Report what is caught and which moves '
                'look free, and ask. Every answer starts with "say": one sentence that is safe to read out.')


def serve(tools):
    names = {t['name'] for t in TOOLS}

    def reply(message_id, result=None, error=None):
        out = dict(jsonrpc='2.0', id=message_id)
        out.update(dict(error=error) if error else dict(result=result))
        sys.stdout.write(json.dumps(out) + '\n')
        sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply(None, error=dict(code=-32700, message='not JSON'))
            continue
        method, message_id, params = message.get('method'), message.get('id'), message.get('params') or {}
        if message_id is None:
            continue                                    # a notification: nothing to answer
        if method == 'initialize':
            reply(message_id, dict(protocolVersion=params.get('protocolVersion', '2025-06-18'),
                                   capabilities=dict(tools={}), instructions=INSTRUCTIONS,
                                   serverInfo=dict(name='prometheus', version='0.1')))
        elif method == 'ping':
            reply(message_id, {})
        elif method == 'tools/list':
            reply(message_id, dict(tools=TOOLS))
        elif method == 'tools/call':
            name, arguments = params.get('name'), params.get('arguments') or {}
            if name not in names:
                reply(message_id, error=dict(code=-32602, message=f'unknown tool: {name}'))
                continue
            try:
                answer, failed = getattr(tools, name)(**arguments), False
            except Refusal as refusal:
                answer, failed = dict(error=refusal.error, **({'do': refusal.do} if refusal.do else {})), True
            except TypeError as error:
                answer, failed = dict(error=f'Wrong arguments for {name}: {error}'), True
            except Exception as error:                  # one bad call must not end the session
                answer, failed = dict(error=f'{type(error).__name__}: {error}'), True
            image = answer.pop('_image', None)
            content = [dict(type='text', text=json.dumps(answer))]
            if image:
                content.append(dict(type='image', data=image, mimeType='image/png'))
            reply(message_id, dict(content=content, structuredContent=answer, isError=failed))
        else:
            reply(message_id, error=dict(code=-32601, message=f'unknown method: {method}'))


def main(argv):
    options = dict(engine=HERE.parent.parent / 'engines' / 'reference', home=HERE / 'sessions', window_port=None)
    for flag, key in (('--engine', 'engine'), ('--home', 'home'), ('--window-port', 'window_port')):
        if flag in argv:
            options[key] = argv[argv.index(flag) + 1]
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    window = Window()
    if options['window_port']:
        window.serve(int(options['window_port']))
    serve(Tools(options['engine'], options['home'], window))


if __name__ == '__main__':
    main(sys.argv[1:])
