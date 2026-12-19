"""Prometheus: the one long-running program.

    python -B prometheus/app.py [--port N] [--home <folder>] [--feedback <folder>] [--budget s] [--ceiling s]

With no --port: this copy's port from .prometheus-port beside the prometheus folder (setup writes it), else 8765.
It does not start when another program holds the port, and says which. Listens on 127.0.0.1 only.
Holds the session (the file, its parts, the list of decisions, the latest build of each part), keeps the engine
imported so builds stay fast, serves the window from prometheus/window/, and answers tool calls at POST
/tool/<name>. The window talks back through /bridge/*. The two doors (mcp.py, tool.py) forward here.
Testers' comments are saved in feedback/ beside the prometheus folder (--feedback puts them elsewhere, for tests).

A tool never decides. Every pull and every piece comes from a call that carries the engineer's direction.
"""
import base64
import copy
import filecmp
import hashlib
import importlib
import json
import math
import os
import re
import struct
import sys
import threading
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as SearchTimeout
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
BUDGET = 8.0                       # seconds a build tool waits for the exact build before it answers (the answer time)
CEILING = 120.0                    # seconds the exact build may go on in the background after that, before it is stopped
PROGRESS_EVERY = 1.5               # seconds between window updates of a build still checking
QUICK = 'prometheus.engine.quick'  # the quick mold: a draft pull, caught lumps and proposals in about a second, nothing proved
DRAFT_WAIT = 2.0                   # seconds open_file waits for the drafts of the file before it answers
DRAFT_BUDGET = 2.0                 # the quick mold's own time budget for one part
SAME_PULL = math.cos(math.radians(1.0))   # two pulls within 1° are the same pull
NO_WINDOW = 'The window is not connected.'
NO_WINDOW_DO = 'Open the window beside the chat, then ask again. Everything that does not need it still works.'
FEEDBACK = HERE.parent / 'feedback'      # comments: beside the prometheus folder, in a checkout and in a shared copy
COMMENT_MOST = 4000                      # characters in one comment
WINDOW_TOOLS = ('view', 'clicked', 'picture')   # they wait for the window without holding the tools lock, so a silent window holds up no other tool


class Refusal(Exception):
    """A tool could not do what was asked. `do` says what would make it work."""

    def __init__(self, error, do=''):
        super().__init__(error)
        self.error, self.do = error, do


# ---------------------------------------------------------------- small helpers

def r(x, places=3):
    if isinstance(x, (list, tuple)):
        return [r(v, places) for v in x]
    v = round(float(x), places)
    return 0.0 if v == 0 else v


def vol(x):
    return round(float(x), 1 if abs(x) >= 10 else 3)


def vol_words(x):
    """A volume to say: '410,412' above 1,000 mm³, else as vol gives it."""
    return f'{float(x):,.0f}' if abs(x) >= 1000 else str(vol(x))


def plural(n, word, many=None):
    return f'{n} {word if n == 1 else (many or word + "s")}'


def unit(v):
    v = [float(c) for c in v]
    if not all(math.isfinite(c) for c in v):       # NaN or infinite: never recorded, never written into the JSON files
        raise Refusal('A direction given as numbers is three numbers: [x, y, z].', 'Give a direction that points somewhere.')
    big = max((abs(c) for c in v), default=0.0)
    if big > 0:                                     # scaled first, so huge or tiny numbers keep their way
        v = [c / big for c in v]
    n = math.sqrt(sum(c * c for c in v))
    if n < 1e-12:
        raise Refusal('That direction has no length.', 'Give a direction that points somewhere.')
    return [c / n for c in v]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def finite(x):
    """A plain number (not true or false) that is neither NaN nor infinite."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def finite3(v):
    return isinstance(v, (list, tuple)) and len(v) == 3 and all(finite(c) for c in v)


PENDING = dict(value=None, band=None, because=[])     # a demolding score while the ways are still searched


def part_score(lumps):
    """A part's demolding score: its lowest caught lump's value and band (None while any is unknown), and how many."""
    scores = [l.get('score') or PENDING for l in lumps]
    if any(s.get('value') is None for s in scores):
        return dict(value=None, band=None, of=len(scores))
    low = min(scores, key=lambda s: s['value'])
    return dict(value=low['value'], band=low['band'], of=len(scores))


def score_words(name, score):
    """'caught-2 scores 34, hard: a slider frees only 68% of it.' (one sentence), or '' with no score yet."""
    if not score or score.get('value') is None:
        return ''
    why = (score.get('because') or [{}])[0].get('text', '')
    why = why[:1].lower() + why[1:] if why else ''
    return f"{name} scores {score['value']}, {score['band']}" + (f': {why}' if why else '.')


def dir_words(d):
    """A direction as the nearest axis and how far it leans toward each other axis, so two directions that differ
    only in a sign never read the same: '+Z', '+X 36° toward -Y', '+X 26° toward +Y, 29° toward +Z'. Each lean is
    the angle in the plane of the main axis and that other axis, so the words give the direction back."""
    k = max(range(3), key=lambda i: abs(d[i]))
    name = ('+' if d[k] > 0 else '-') + 'XYZ'[k]
    leans = []
    for i in range(3):
        if i != k:
            angle = math.degrees(math.atan2(abs(d[i]), abs(d[k])))
            if angle >= 0.5:
                leans.append(f"{angle:.0f}° toward {'+' if d[i] > 0 else '-'}{'XYZ'[i]}")
    return name if not leans else f'{name} ' + ', '.join(leans)


SOURCE_WORDS = {'face': 'straight out of the face', '-face': 'straight into the face', 'hole': 'along the hole',
                '-hole': 'along the hole, the other way', 'pull': 'with the pull', '-pull': 'against the pull'}


def way_words(d, source=None, pull=None):
    """Where something goes, in the engineer's terms when it follows a face, a hole or the pull, else in axis words."""
    if source in SOURCE_WORDS:
        return SOURCE_WORDS[source]
    if pull is not None:
        along = dot(unit(d), unit(pull))
        if along > 0.99985:                    # within 1°
            return 'with the pull'
        if along < -0.99985:
            return 'against the pull'
    return dir_words(d)


# ---------------------------------------------------------------- paths that come from outside

DEVICE_NAMES = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', *(f'{p}{n}' for p in ('COM', 'LPT') for n in '123456789¹²³')}
NOT_LOCAL = ('That path is on another computer or is a device, and this app only opens files on this computer.',
             'Copy the file to a folder on this computer (a drive letter such as C:), then give that path.')


def is_remote_or_device(text):
    """True for a network path (\\\\host\\share, //host/share), a device or raw path (\\\\.\\, \\\\?\\, \\??\\), a
    reserved device name (NUL, COM1 ...), or a NUL byte. Looks only at the text: nothing on disk is touched."""
    t = str(text).replace('/', '\\')
    if '\0' in t or t.startswith('\\\\') or t.startswith('\\??\\'):
        return True
    last = t.rstrip('\\').rsplit('\\', 1)[-1].rsplit(':', 1)[-1]
    return last.split('.', 1)[0].rstrip(' ').upper() in DEVICE_NAMES


def local_path(text):
    """A path from outside (a tool argument, a session file) as a Path, refused before any disk access if it is a
    network or device path."""
    if not isinstance(text, str) or not text.strip().strip('"'):
        raise Refusal('The path is missing or is not text.', 'Give the full path of a STEP file, or of a session.json saved earlier.')
    text = text.strip().strip('"')
    if is_remote_or_device(text):
        raise Refusal(*NOT_LOCAL)
    return Path(text)


def checked_resolve(path):
    """resolve(), refusing a result that turned into a network path (a link on this computer pointing elsewhere)."""
    out = path.resolve()
    if is_remote_or_device(str(out)):
        raise Refusal(*NOT_LOCAL)
    return out


PATH_TEXT = re.compile(r'(?:[A-Za-z]:[\\/]|\\\\|//)[^\s\'"<>|*?]*')


def bare(text):
    """Error text with every full path cut to its file name: answers name the file, not the folders above it."""
    return PATH_TEXT.sub(lambda m: re.split(r'[\\/]', m.group(0).rstrip('\\/.,;:)'))[-1] or 'a file', str(text))


def is_step(path):
    with open(path, 'rb') as f:
        return b'ISO-10303-21' in f.read(400)


# ---------------------------------------------------------------- a part too big to mesh

MAX_SIDE_MM = 1000            # the largest side of any one solid. The owner's parts are 20-300 mm: this is over 3x that.
MAX_CURVED_MM2 = 2_000_000    # curved face area in the whole file. A 300 mm sphere has 283,000 mm²; the test parts have
                              # at most 49,331 mm² (the 9-part assembly). A sphere of R 395 mm (1,960,000 mm², just under)
                              # read in 9 s with the app under 1 GB; R 1,500 mm took 86 s and 5.4 GB. Meshing grows with
                              # curved area because the engine meshes every curved face to 0.02 mm.
_sizes = {}


def part_size(file):
    """(largest side of any solid in mm, curved face area in mm²) from the STEP geometry, without meshing it. Uses
    Open CASCADE's exact bounds of the surfaces, which are quick (0.01-0.4 s on the example and test files)."""
    key = hashlib.sha256(Path(file).read_bytes()).digest()
    if key not in _sizes:
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepBndLib import BRepBndLib
        from OCP.BRepGProp import BRepGProp
        from OCP.Bnd import Bnd_Box
        from OCP.GProp import GProp_GProps
        from OCP.GeomAbs import GeomAbs_Plane
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        reader = STEPControl_Reader()
        if reader.ReadFile(str(file)) != IFSelect_RetDone:
            return None                         # the engine's own reader says what is wrong
        reader.TransferRoots()
        side, curved = 0.0, 0.0
        solids = TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
        while solids.More():
            box = Bnd_Box()
            BRepBndLib.Add_s(solids.Current(), box, False)
            if not box.IsVoid():
                lo, hi = box.CornerMin(), box.CornerMax()
                side = max(side, hi.X() - lo.X(), hi.Y() - lo.Y(), hi.Z() - lo.Z())
            faces = TopExp_Explorer(solids.Current(), TopAbs_FACE)
            while faces.More():
                face = TopoDS.Face(faces.Current())
                if BRepAdaptor_Surface(face).GetType() != GeomAbs_Plane:
                    props = GProp_GProps()
                    BRepGProp.SurfaceProperties_s(face, props)
                    curved += props.Mass()
                faces.Next()
            solids.Next()
        _sizes[key] = (side, curved)
    return _sizes[key]


def check_size(file):
    size = part_size(file)
    if size is None:
        return
    side, curved = size
    if side > MAX_SIDE_MM or curved > MAX_CURVED_MM2:
        what = (f'The part in {Path(file).name} is {side:,.0f} mm across at its largest' if side > MAX_SIDE_MM
                else f'The part in {Path(file).name} has {curved:,.0f} mm² of curved faces')
        raise Refusal(f'{what}, over the limit of {MAX_SIDE_MM:,} mm across and {MAX_CURVED_MM2:,} mm² of curved faces, '
                      f'so it was not read: meshed to 0.02 mm it would take minutes and gigabytes.',
                      'Check the file is in millimetres and holds only the part (a 20-300 mm part is well inside the limit); '
                      'export the part alone, then open it again.')


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def private(text):
    """Words gathered for a comment, with no folder of this computer in them and no account name: a path keeps only
    its last name ("C:\\a\\b\\part.step" -> "part.step"), and the account name becomes "(account)"."""
    text = str(text)
    def last_name(m):
        path = m.group(0)
        end = len(path.rstrip('\\/.,;:)'))
        return (re.split(r'[\\/]', path[:end])[-1] or '(a folder)') + path[end:].lstrip('\\/')
    text = re.sub(r'(?:[A-Za-z]:[\\/]|\\\\|//)[^\s"\'<>|]*', last_name, text)
    text = re.sub(r'(?<![\w.])/(?:[^\s/"\']+/)+([^\s/"\']+)', r'\1', text)
    for name in {os.environ.get('USERNAME'), os.environ.get('USER'), Path.home().name}:
        if name and len(name) > 1:
            text = re.sub(re.escape(name), '(account)', text, flags=re.I)
    return text


def timeline_words(screen):
    """Where the timeline stands, in words: closed, open, or how far and which step is moving."""
    t = screen.get('opening')
    if not isinstance(t, (int, float)):
        return 'not known'
    steps = [g for g in screen.get('steps') or [] if isinstance(g, dict) and isinstance(g.get('at'), (int, float))]
    if t <= 1e-6:
        return 'closed (at the start)'
    if t >= 1 - 1e-6:
        return 'fully open (at the end)'
    words = f'{round(t * 100)}% open'
    for k, g in enumerate(steps):
        if t <= g['at'] + 1.5e-3:              # 'at' comes rounded to 3 decimals
            label = g.get('label') or g.get('name') or f'step {k + 1}'
            words += f', {label}' + (' (just done)' if abs(t - g['at']) < 1.5e-3 else ' (under way)') + f', move {k + 1} of {len(steps)}'
            break
    return private(words)


def build_words():
    """Which build the app is: the one line of prometheus/VERSION (the same file the window's title reads)."""
    try:
        lines = (HERE / 'VERSION').read_text(encoding='utf-8-sig').strip().splitlines()
        if lines and lines[0].strip():
            return private(lines[0].strip()[:80])
    except OSError:
        pass
    return 'Prometheus, development copy'


def safe_name(name):
    """A part name as a folder may hold it: 'Lid:1' -> 'Lid-1'. People read the name as the file gives it."""
    return re.sub(r'[^A-Za-z0-9_-]+', '-', str(name)).strip('-') or 'part'


def part_names(solids, stem):
    """Names for the parts of a file when the engineer gave none: the name the STEP file carries for each solid
    (`name` from engine.read, when the engine gives one), as written there, else the file name, numbered when
    there are several. Two solids with one name get #1, #2 ... so every name, and its folder form, is different."""
    out, many = [], len(solids) > 1
    for i, solid in enumerate(solids):
        given = solid.get('name') if isinstance(solid, dict) else None
        given = str(given).strip() if given else ''
        out.append(given or (f'{stem}-{i + 1}' if many else stem) or f'part-{i + 1}')
    count, seen = {}, {}
    for n in out:
        count[safe_name(n)] = count.get(safe_name(n), 0) + 1
    for i, name in enumerate(out):
        if count[safe_name(name)] > 1:
            seen[safe_name(name)] = seen.get(safe_name(name), 0) + 1
            out[i] = f'{name} #{seen[safe_name(name)]}'
    return out


def face_words(faces):
    """[0] -> 'face 0'; [0, 7] -> 'faces 0, 7'; a point -> 'the face at (x, y, z)'."""
    nums = [str(f) for f in faces if isinstance(f, int)]
    pts = [f"the face at {r(f['at'], 1)}" for f in faces if isinstance(f, dict)]
    out = ([('face ' if len(nums) == 1 else 'faces ') + ', '.join(nums)] if nums else []) + pts
    return ' and '.join(out) or 'no face'


def open_ahead(tri, run, n, size):
    """Share of a face's area with nothing of the part in front of it along its normal: 1.0 for a clear outer wall,
    a little less for a wall with a boss standing on it, 0 for a face that looks into the part. Rays from each
    triangle's centre, Moller-Trumbore against every triangle of the part."""
    import numpy as np
    own = tri[run]
    if not len(own):
        return None
    c = own.mean(axis=1) + n * (1e-4 * size + 1e-3)
    w = np.linalg.norm(np.cross(own[:, 1] - own[:, 0], own[:, 2] - own[:, 0]), axis=1)
    a, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(n, e2)
    det = (e1 * h).sum(1)
    ok = np.abs(det) > 1e-12
    a, e1, e2, h, det = a[ok], e1[ok], e2[ok], h[ok], det[ok]
    blocked = np.zeros(len(c), bool)
    for k in range(0, len(c), 64):
        sv = c[k:k + 64, None, :] - a[None]
        u = (sv * h[None]).sum(2) / det
        q = np.cross(sv, e1[None])
        v = (q @ n) / det
        t = (q * e2[None]).sum(2) / det
        blocked[k:k + 64] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).any(1)
    return round(float(w[~blocked].sum() / max(w.sum(), 1e-12)), 3)


def mm2(x):
    return f'{float(x):,.0f}'


def write_stl(path, tri):
    """Triangles (n, 3, 3) -> binary STL, for the window to show a part that has no build yet."""
    import numpy as np
    t = np.asarray(tri, dtype=np.float32).reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    rec = np.zeros(len(t), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    rec['n'], rec['v'] = n, t
    Path(path).write_bytes(b'\0' * 80 + struct.pack('<I', len(t)) + rec.tobytes())


def read_stl(path):
    """Binary STL -> (volume, centroid, low corner, high corner)."""
    raw = Path(path).read_bytes()
    count = struct.unpack_from('<I', raw, 80)[0]
    import numpy as np
    rec = np.frombuffer(raw, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]), offset=84, count=count)
    t = rec['v'].astype(np.float64)
    six = np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2]))
    volume = six.sum() / 6
    pts = t.reshape(-1, 3)
    centre = ((t.sum(axis=1) / 4) * six[:, None]).sum(axis=0) / six.sum() if abs(volume) > 1e-9 else pts.mean(axis=0)
    return abs(volume), centre.tolist(), pts.min(axis=0).tolist(), pts.max(axis=0).tolist()


# ---------------------------------------------------------------- the engine, imported once, off the main thread

class Engine:
    def __init__(self, name):
        self.name, self.module, self.error, self.ready = name, None, None, threading.Event()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            started = time.perf_counter()
            self.module = importlib.import_module(self.name)
            # what reads, builds and drafts need (Open CASCADE comes with .cad): loaded now so the first open is quick
            for heavy in ('numpy', 'manifold3d', QUICK, 'scipy.ndimage', self.name + '.cad', self.name + '.worker'):
                try:
                    importlib.import_module(heavy)
                except ImportError:
                    pass
            print(f'engine {self.name} imported in {time.perf_counter() - started:.2f} s', flush=True)
        except Exception as error:                       # reported on the first tool call that needs it
            self.error = f'{type(error).__name__}: {error}'
        self.ready.set()

    def get(self):
        self.ready.wait(120)
        if self.module is None:
            raise Refusal(f'The engine could not be loaded ({bare(self.error)}).', 'Check the engine package, then restart the app.')
        return self.module


# ---------------------------------------------------------------- the bridge to the window

class Bridge:
    """The window waits at /bridge/next. It gets either a call to make, or word that a new result is ready."""

    def __init__(self):
        self.cond = threading.Condition()
        self.jobs, self.answers, self.n = [], {}, 0
        self.version = int(time.time() * 1000)      # a new app never looks like an old result to a waiting window
        self.written = {}
        self.visible = None
        self.polling, self.last_seen, self.page = 0, 0.0, None
        self.shown = []                              # (version, seconds from result written to window showing it)

    def connected(self):
        return self.polling > 0 or time.time() - self.last_seen < 4

    def next(self, have, page=''):
        """Wait for work. Only the newest page gets calls: a reloaded page leaves a dead wait behind."""
        with self.cond:
            if page != self.page:
                self.page = page
                self.visible = None
                self.cond.notify_all()
            self.polling += 1
            self.last_seen = time.time()
            try:
                def ready():
                    return self.jobs and self.page == page and (not self.written or
                           (have == str(self.version) and self.visible == have))
                self.cond.wait_for(lambda: ready() or str(self.version) != have, timeout=20)
                job = self.jobs.pop(0) if ready() else None
                return dict(version=str(self.version), job=job)
            finally:
                self.polling -= 1
                self.last_seen = time.time()

    def published(self):
        with self.cond:
            self.version += 1
            self.written[str(self.version)] = time.perf_counter()
            self.cond.notify_all()

    def call(self, name, args=None, wait=10.0):
        if not self.connected():
            raise Refusal(NO_WINDOW, NO_WINDOW_DO)
        done = threading.Event()
        with self.cond:
            self.n += 1
            n = self.n
            self.answers[n] = [done, None]
            self.jobs.append(dict(n=n, call=name, args=args or {}))
            self.cond.notify_all()
        job = dict(n=n, call=name, args=args or {})
        if not done.wait(min(3.0, wait)):               # lost on the way (a page that just closed)? ask once more
            with self.cond:
                if job not in self.jobs:
                    self.jobs.append(job)
                    self.cond.notify_all()
            done.wait(max(0.0, wait - 3.0))
        if not done.is_set():
            with self.cond:
                self.answers.pop(n, None)
                self.jobs = [j for j in self.jobs if j['n'] != n]
            raise Refusal(f'The window did not answer within {wait:.0f} s.', 'Check the window is still open, then ask again.')
        answer = self.answers.pop(n)[1]
        if answer.get('error'):
            raise Refusal(f"The window could not do that: {answer['error']}", 'Check the window is showing the part, then ask again.')
        return answer.get('result')

    def done(self, body):
        if body.get('shown') is not None:
            with self.cond:
                if str(body['shown']) == str(self.version):
                    self.visible = str(self.version)
                    self.cond.notify_all()
            started = self.written.get(str(body['shown']))
            if started is not None:
                self.shown.append((str(body['shown']), round(time.perf_counter() - started, 3)))
                print(f"window showed result {body['shown']} {self.shown[-1][1]} s after it was written", flush=True)
            return
        slot = self.answers.get(body.get('n'))
        if slot:
            slot[1] = body
            slot[0].set()


def order_of(pieces):
    """The proved opening order of a build, from its pieces in leaving order: pieces with the same step move together.
    -> {'order': [{'step': n or None, 'pieces': [...]}, ...], 'order_words': 'Opens: slider-1, then ...'}"""
    groups = []
    for p in pieces:
        step = p.get('step')
        if groups and step is not None and groups[-1]['step'] == step:
            groups[-1]['pieces'].append(p['name'])
        else:
            groups.append(dict(step=step, pieces=[p['name']]))
    if not groups:
        return {}

    def said(g):
        names = g['pieces']
        text = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1] + ' together'
        return text + (f" (step {g['step']})" if g['step'] is not None else '')
    return dict(order=groups, order_words='Opens: ' + ', then '.join(said(g) for g in groups) + '.')


# ---------------------------------------------------------------- an exact build still going on

def not_worked_out(row):
    """A decision row the engine marked as not worked out yet (its run stopped before it, or has not reached it)."""
    return row.get('made') is False and 'not worked out within the time budget' in (row.get('note') or '')


def checking_status(rec):
    """Where an exact build still running stands, from its last proved checkpoint: the stage, words to say,
    and how many of its decisions are proved so far. Nothing here is a result: no caught steel is read from it."""
    job, decisions, guess = rec['checking'], rec['args']['decisions'], rec['args']['guess']
    of = len(decisions)
    kind = 'piece' if decisions and all(d.get('kind') in ('slider', 'lifter', 'ejector', 'pin') for d in decisions) else 'decision'
    proved = job.partial()
    if proved is None:
        stage, done, words = 'halves', 0, 'the halves are not proved yet'
    else:
        done = min(of, sum(1 for d in proved.get('decisions') or [] if not not_worked_out(d)))
        if done < of:
            stage, words = 'pieces', f"the halves are proved and {done} of {plural(of, kind)} so far"
        elif guess:
            n = sum(1 for q in proved.get('pieces') or [] if q.get('by') == 'guess')
            stage, words = 'guess', ('the halves' + (' and decisions' if of else '') + ' are proved; the guess has found and '
                                     f"proved {plural(n, 'piece')} so far")
        elif of:
            stage, words = 'finishing', 'the halves and decisions are proved; the last proof is finishing'
        else:
            stage, words = 'halves', 'the halves are built; their proof is not finished yet'
    return dict(stage=stage, words=words, done=done, of=of, seconds=round(job.seconds(), 1))


# ---------------------------------------------------------------- the draft: the quick mold's proposal, never a decision

class Draft:
    """One part's draft from the quick mold (`prometheus.engine.quick`), worked out in the background when the file
    opens: a pull, the caught lumps at it with names, a proposed slider or lifter for each, a card of words and four
    pictures. It lives in the session beside the builds and is never in the list of decisions: only set_pull, or keep
    with a draft lump's number, carrying the engineer's word, makes a decision of any of it. Nothing in it is proved."""

    def __init__(self, name):
        self.name = name
        self.done, self.drawn = threading.Event(), threading.Event()     # the result is in; the pictures are drawn
        self.result = self.card = self.error = self.pictures = self.picture_error = self.grid_mm = None
        self.seconds = self.picture_seconds = None
        self.future = None
        self.tried = {}            # try answers kept by their question, so asking again is instant
        self.checked = False       # the exact engine has built the draft's pull at least once

    def stage(self):
        return (self.done.is_set(), self.drawn.is_set())


def kinds_words(names):
    """['snap ledge'] * 8 + ['side hole'] -> '8 snap ledges and a side hole'; generic names are only counted."""
    counts = {}
    for n in names:
        n = re.sub(r'\s+\d+$', '', n)                    # the quick mold's own number: 'snap ledge 4'
        key = 'undercut' if re.search(r'\d', n) else n
        counts[key] = counts.get(key, 0) + 1
    def many(word, k):
        if k == 1:
            return ('an ' if word[:1] in 'aeiou' else 'a ') + word          # 'a USB-like slot', 'an undercut'
        return f"{k} {word}{'es' if word.endswith(('s', 'x', 'ch', 'sh')) else 's'}"
    parts = [many(w, k) for w, k in counts.items()]
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' and ' + parts[-1]


# ---------------------------------------------------------------- the session: one open file

PIECE_KINDS = ('slider', 'lifter', 'ejector', 'pin', 'keep')


class Session:
    def __init__(self, folder, file, parts, solids):
        self.folder, self.file, self.parts, self.solids = Path(folder), Path(file), parts, solids
        self.log, self.current = [], parts[0]['name']
        self.built = {}          # part name -> dict(entry, lumps, seconds, cached)
        self.running = {}        # part name -> its exact build still going on in the background (one per part)
        self.unfinished = {}     # part name -> words: its exact build ended without a proved result (ceiling, failure)
        self.cache = {}          # build key -> mold.json entry (paths inside the session folder)
        self.book = {}           # part name -> steady lump names
        self.drafts = {}         # part name -> Draft (the quick mold's proposal; never in the list of decisions)
        self.draft_written = {}  # part name -> the draft's stage the last mold.json was written with
        self.closed = False      # another file was opened after this one
        self.file_key = hashlib.sha1(self.file.read_bytes()).hexdigest()[:16]

    # ---- the list of decisions

    def record(self, **fields):
        taken = [int(d['id'][1:]) for d in self.log if re.fullmatch(r'd[1-9][0-9]*', str(d.get('id')))]
        entry = dict(id=f'd{max([len(self.log)] + taken) + 1}', **{k: v for k, v in fields.items() if v not in (None, '')}, time=now())
        if entry['kind'] in PIECE_KINDS:
            self.assign_names(entry)
        self.log.append(entry)
        return entry

    def assign_names(self, entry, items=None):
        """Reserve names across the part's history, including pieces an undo can bring back."""
        high = {}
        for d in self.log:
            if d['part'] == entry['part']:
                for item in d.get('items', [d]):
                    match = re.fullmatch(r'(slider|lifter|pin)-([1-9][0-9]*)', item.get('name', ''))
                    if match:
                        prefix, number = match.groups()
                        high[prefix] = max(high.get(prefix, 0), int(number))
        for item in entry.get('items', [entry]) if items is None else items:
            prefix = 'pin' if item['kind'] == 'ejector' else item['kind']
            high[prefix] = high.get(prefix, 0) + 1
            item['name'] = f'{prefix}-{high[prefix]}'

    def fold(self):
        """Read the list from the top: for each part the pull, the piece decisions and the guess in force,
        and for every entry where it stands now."""
        dead, by = set(), {}
        for d in reversed(self.log):
            if d['kind'] == 'undo' and d['id'] not in dead:
                dead.add(d['undoes'])
                by[d['undoes']] = d['id']
        state = {p['name']: dict(pull=None, pieces=[], guess=None) for p in self.parts}
        status = {}
        for d in self.log:
            s = state.get(d['part'])
            if d['id'] in dead:
                status[d['id']] = f"undone by {by[d['id']]}"
            elif d['kind'] == 'undo':
                status[d['id']] = 'in force'
            elif d['kind'] == 'pull':
                if s['pull']:
                    status[s['pull']['id']] = f"replaced by {d['id']}"
                s.update(pull=d, pieces=[], guess=None)
                status[d['id']] = 'in force'
            elif not s['pull'] or s['pull']['id'] != d.get('under'):
                status[d['id']] = f"set aside with {d.get('under')}"
            elif d['kind'] == 'guess':
                s['guess'] = d
                status[d['id']] = 'in force'
            else:
                s['pieces'].append(d)
                status[d['id']] = 'in force'
        for d in self.log:                     # pieces of a replaced pull read as set aside, not in force
            if d['kind'] not in ('pull', 'undo') and status[d['id']] == 'in force':
                s = state[d['part']]
                if d not in s['pieces'] and s['guess'] is not d:
                    status[d['id']] = f"set aside with {d.get('under')}"
        return state, status

    @staticmethod
    def engine_decisions(pieces):
        out = []
        for d in pieces:
            items = d['items'] if d['kind'] == 'keep' else [d]
            for k, item in enumerate(items, 1):
                if item['kind'] == 'order':
                    out.append({k: item[k] for k in ('id', 'kind', 'piece', 'step')})
                    continue
                one = dict(id=d['id'] if d['kind'] != 'keep' else f"{d['id']}-{k}", kind=item['kind'], dir=item['dir'])
                for extra in ('name', 'at', 'faces', 'step_mm', 'diameter_mm', 'step', 'cut'):
                    if item.get(extra) is not None:
                        one[extra] = item[extra]
                out.append(one)
        return out

    @staticmethod
    def words(d):
        k = d['kind']
        if k == 'order':
            return f"open the {d['piece']} of {d['part']} at step {d['step']}"
        if k == 'pull':
            return f"pull {d['part']} {dir_words(d['dir'])}"
        order = (f", in step {d['step']}" if d.get('step') else '') + (f", cut by {plural(len(d['cut']), 'plane')}" if d.get('cut') else '')
        if k == 'slider' and d.get('faces'):
            return f"slider on {face_words(d['faces'])} of {d['part']}, {way_words(d['dir'], d.get('from'))}" + order
        if k == 'pin':
            what = f"filling {face_words(d['faces'])}" if d.get('faces') else f"at {r(d['at'], 2)}, {d.get('diameter_mm')} mm"
            return f"core pin on {d['part']} {what}, {way_words(d['dir'], d.get('from'))}" + order
        if k in ('slider', 'lifter'):
            return (f"{k} from {d['lump']} on {d['part']}, {way_words(d['dir'], d.get('from'))}" + (f", step {d['step_mm']} mm" if d.get('step_mm') else '')
                    + order)
        if k == 'ejector':
            return f"ejector pin on {d['part']} at {r(d['at'], 2)}, {way_words(d['dir'], d.get('from'))}" + (f", {d['diameter_mm']} mm" if d.get('diameter_mm') else '')
        if k == 'guess':
            return f"show what it would take on {d['part']}"
        if k == 'keep':
            return f"keep {', '.join(i['piece'] for i in d['items'])} on {d['part']} as decisions"
        return f"undo {d['undoes']}"

    # ---- building

    def stop(self, name):
        """End the part's exact build running in the background, if any: its worker is stopped by its process."""
        rec = self.running.pop(name, None)
        if rec is not None:
            rec['checking'].cancel()
            self.prune_proved(rec)

    def stop_all(self):
        for name in list(self.running):
            self.stop(name)

    def build(self, eng, name):
        """Build one part from what is in force. Returns its record in self.built, or, when the exact build needs
        longer than BUDGET, its record in self.running (with `checking`: the build going on, up to CEILING).
        Raises Refusal if it cannot."""
        state = self.fold()[0][name]
        self.built.pop(name, None)
        self.unfinished.pop(name, None)
        self.stop(name)                            # one exact build per part: a new decision ends the running one
        if not state['pull']:
            raise Refusal(f'{name} has no pull.', 'Ask the engineer which way it pulls, then call set_pull.')
        part = next(p for p in self.parts if p['name'] == name)
        decisions = self.engine_decisions(state['pieces'])
        guess = state['guess'] is not None
        key = hashlib.sha1(json.dumps([self.file_key, part['solid'], state['pull']['dir'], decisions, guess],
                                      sort_keys=True).encode()).hexdigest()[:12]
        started = time.perf_counter()
        cached = key in self.cache
        built = None
        tri = self.solids[part['solid']]['tri']
        args = dict(decisions=decisions, guess=guess, budget=BUDGET)
        if not cached:
            try:
                built = eng.build(tri, state['pull']['dir'], **args, ways=False, ceiling=CEILING)
                if not isinstance(built, dict):    # still going: it carries on in the background
                    if built.done.is_set():
                        raise Refusal(f'The engine gave no proved result for {name}.', 'Undo the last decision, or try another.')
                    self.running[name] = dict(checking=built, name=name, key=key, args=args, tri=tri, started=started,
                                              pull_id=state['pull']['id'], pull=state['pull']['dir'],
                                              landed=threading.Event(), status=None)
                    return self.running[name]
                self.store(eng, name, key, built)
            except Refusal:
                raise
            except Exception as error:
                raise Refusal(f'The engine failed on {name}: {type(error).__name__}: {bare(error)[:200]}',
                              'Undo the last decision, or try another.')
        return self.made(name, key, state['pull']['id'], cached, started, built, args, tri)

    def store(self, eng, name, key, built):
        """Save a finished build's meshes in the session folder and keep its entry under its key."""
        entry = eng.save(built, self.folder / 'builds' / key, safe_name(name))
        prefix = f'builds/{key}/'
        entry['part'], entry['block'] = prefix + entry['part'], prefix + entry['block']
        for body in entry.get('pieces', []) + entry.get('caught', []):
            body['mesh'] = prefix + body['mesh']
        self.cache[key] = entry

    def made(self, name, key, pull_id, cached, started, built, args, tri, seconds=None):
        """The part's record in self.built, from the entry kept under its key."""
        entry = copy.deepcopy(self.cache[key])
        entry['name'] = name                       # the folder holds the safe form; people read the file's own name
        entry.setdefault('caught', [])
        entry.setdefault('decisions', [])
        lumps = self.name_lumps(name, pull_id, entry)
        entry.setdefault('ways_status', 'pending' if lumps else 'complete')
        seconds = round(time.perf_counter() - started, 2) if seconds is None else seconds
        self.built[name] = dict(entry=entry, lumps=lumps, cached=cached, seconds=seconds,
                                retained=built if entry['ways_status'] == 'pending' else None,
                                args=args, tri=tri, key=key)
        return self.built[name]

    def name_lumps(self, name, pull_id, entry):
        """Engines number caught lumps afresh on every build. A name that jumped from one lump to another would make
        the agent free the wrong one, so a name follows its lump, matched by where it is. A new pull starts again."""
        book = self.book.get(name)
        if not book or book['pull'] != pull_id:
            book = self.book[name] = dict(pull=pull_id, next=1, known={})
        lumps, unused = {}, dict(book['known'])
        for c in entry['caught']:
            volume, centre, lo, hi = read_stl(self.folder / c['mesh'])
            limit = max(0.5, 0.25 * math.dist(lo, hi))
            near = min(unused, key=lambda k: math.dist(unused[k], centre), default=None)
            if near is not None and math.dist(unused[near], centre) <= limit:
                label = near
                del unused[near]
            else:
                label, book['next'] = f"caught-{book['next']}", book['next'] + 1
            c['engine_name'], c['name'] = c.get('name'), label
            book['known'][label] = centre
            lumps[label] = dict(c, mm3=c.get('mm3', volume), point=c.get('at') or centre, centre=centre)
        return lumps

    def checking_field(self, name):
        """For the window: what the part's exact build is doing while it has no result ({} when it has one), with
        the pieces of its last proved checkpoint (`proved`) when there is one."""
        if name in self.running:
            rec = self.running[name]
            try:
                proved = self.proved_pieces(rec, rec['checking'].partial())
            except Exception as error:      # the window then shows the part alone, as before
                print(f'the proved pieces of {name} could not be saved: {type(error).__name__}: {bare(error)[:160]}', flush=True)
                proved = {}
            return dict(checking=dict(checking_status(rec), **proved))
        if name in self.unfinished:
            return dict(checking=dict(self.unfinished[name]))
        return {}

    def proved_pieces(self, rec, checkpoint):
        """{'proved': {'pieces': [...]}} for the window: the halves and pieces of a proved checkpoint of a build that
        has not finished (still checking, or stopped at the ceiling), saved once per checkpoint under a folder name of
        their own (the window never fetches a mesh address twice). Its caught steel is never saved nor published:
        red means caught, and nothing of an unfinished build is drawn as caught. {} without a checkpoint."""
        if not checkpoint or not checkpoint.get('pieces'):
            return {}
        saved = rec.get('proved')
        if saved is None or saved[0] is not checkpoint:
            folder = f"builds/{rec['key']}/proved-{uuid.uuid4().hex[:10]}"
            (self.folder / folder).mkdir(parents=True, exist_ok=True)
            pieces = []
            for n, item in enumerate(checkpoint['pieces']):
                info = {k: v for k, v in item.items() if k != 'solid'}
                info['mesh'] = f'{folder}/{n}-{safe_name(str(item.get("name") or "piece"))}.stl'
                write_stl(self.folder / info['mesh'], item['solid'])
                pieces.append(info)
            saved = rec['proved'] = (checkpoint, dict(proved=dict(pieces=pieces)))
            rec.setdefault('proved_folders', []).append(folder)
            self.prune_proved(rec, keep=rec['proved_folders'][-2:])   # the newest, and the one the window may still read
        return saved[1]

    def prune_proved(self, rec, keep=()):
        """Removes a build's proved-checkpoint folders except those in keep: each holds a copy of the proved pieces'
        meshes (about 2.6 MB a checkpoint on the big housing), so none is left behind once a newer one is written,
        the build lands or is stopped, or a new decision replaces it."""
        import shutil
        folders = rec.get('proved_folders') or []
        for folder in folders:
            if folder not in keep:
                shutil.rmtree(self.folder / folder, ignore_errors=True)
        rec['proved_folders'] = [f for f in folders if f in keep]

    def draft_status(self, name, state=None):
        """'draft': only the quick mold has looked at the draft's pull; 'checked': the exact engine has built that pull,
        so its caught lumps replace the draft's; 'stale': the engineer chose another pull. None while there is no draft."""
        d = self.drafts.get(name)
        if d is None or d.result is None:
            return None
        pull = (state or self.fold()[0])[name]['pull']
        if pull is None:
            return 'draft'
        if dot(unit(pull['dir']), unit(d.result['pull'])) < SAME_PULL:
            return 'stale'
        if name in self.built:          # once the exact engine has built this pull the draft stays checked, also while
            d.checked = True            # a later decision's build is still checking (nothing is drawn as caught then)
        return 'checked' if d.checked else 'draft'

    def draft_block(self, name, state=None, meshes=True):
        """The part's draft as the window reads it (CONTRACT.md section 2); without meshes for the agent. `n` is the
        balloon number, the same in the card, the pictures and the window."""
        status = self.draft_status(name, state)
        if status is None:
            return None
        d = self.drafts[name]
        res = d.result
        lumps = []
        for n, l in enumerate(res['lumps'], 1):
            a = l.get('action') or {}
            kind = a.get('kind') or 'none'
            row = dict(n=n, name=l.get('name') or f'lump {n}', feature=l.get('feature'), at=r(l['at'], 2), mm3=vol(l['mm3']))
            if meshes and l.get('mesh'):
                row['mesh'] = l['mesh']
            row['action'] = dict(kind=kind, dir=r(a.get('dir') or [0, 0, 0], 4), frees=round(float(a.get('frees') or 0), 2),
                                 **({'words': dir_words(a['dir'])} if kind != 'none' and any(abs(float(c)) > 1e-9 for c in a.get('dir') or []) else {}))
            lumps.append(row)
        block = dict(status=status, pull=r(res['pull'], 4), pull_words=dir_words(res['pull']),
                     pulls=[dict(dir=r(p['dir'], 4), words=dir_words(p['dir']), caught_mm3=vol(p.get('caught_mm3') or 0),
                                 lumps=p.get('lumps'), note=p.get('note', '')) for p in res.get('pulls') or []],
                     grid_mm=round(float(d.grid_mm), 3), lumps=lumps)
        if d.pictures:
            block['pictures'] = [Path(f).resolve().relative_to(self.folder.resolve()).as_posix() for f in d.pictures['paths']]
        return block

    def draft_field(self, name, state):
        block = self.draft_block(name, state)
        return dict(draft=block) if block else {}

    def write_bodies(self):
        """Every part of the file as an STL, so the window can show the parts that have no build yet."""
        (self.folder / 'bodies').mkdir(exist_ok=True)
        for p in self.parts:
            path = self.folder / 'bodies' / f"{self.file_key}-{p['solid']}.stl"
            if not path.exists():
                write_stl(path, self.solids[p['solid']]['tri'])

    def write(self, said):
        """The result folder the window shows: one mold.json with every part that has a build, and the last sentence.
        `file_parts` lists every part in the file, in file order, built or not, for the components bar."""
        self.said = said
        state = self.fold()[0]
        doc = dict(format='prometheus-mold-3', engine='prometheus', session=self.folder.name, file=self.file.name, current=self.current, said=said,
                   parts=[self.built[p['name']]['entry'] for p in self.parts if p['name'] in self.built],
                   file_parts=[dict(name=p['name'], mesh=f"bodies/{self.file_key}-{p['solid']}.stl", built=p['name'] in self.built,
                                    pull=state[p['name']]['pull']['dir'] if state[p['name']]['pull'] else None,
                                    faces=[[f['first'], f['count']] for f in self.solids[p['solid']].get('faces') or []
                                           if 'first' in f and 'count' in f],
                                    **self.checking_field(p['name']), **self.draft_field(p['name'], state))
                               for p in self.parts])
        self.draft_written = {name: d.stage() for name, d in self.drafts.items()}
        encoded = json.dumps(doc, indent=1).encode('utf-8')
        temp = self.folder / 'mold.json.new'
        temp.write_bytes(encoded)
        temp.replace(self.folder / 'mold.json')
        self.mold_json = encoded
        temp = self.folder / 'session.json.new'
        temp.write_text(json.dumps(dict(
            format='prometheus-session-2', file=str(self.file), parts=self.parts, current=self.current, decisions=self.log,
            lump_book=self.book),
            indent=1), encoding='utf-8')
        temp.replace(self.folder / 'session.json')


# ---------------------------------------------------------------- the tools

class Tools:
    def __init__(self, engine, home, bridge, feedback=None):
        self.engine, self.home, self.bridge, self.session = engine, Path(home).resolve(), bridge, None
        self.feedback = Path(feedback) if feedback else FEEDBACK
        self.lock = threading.RLock()
        self.comment_lock = threading.Lock()
        self.searches = ThreadPoolExecutor(max_workers=2, thread_name_prefix='ways')
        self.published_builds = {}
        self.spoken = {}             # decision id -> the words its direction was said in (not saved)
        self.after = {}              # thread -> what to start once that thread's answer has been sent (see answered)

    def then(self, job):
        """Start `job` once the answer of the call this thread is serving has been sent (answered), not before."""
        self.after.setdefault(threading.get_ident(), []).append(job)

    def answered(self):
        """Called by the HTTP handler after it has sent an answer: start what that call left for later."""
        for job in self.after.pop(threading.get_ident(), []):
            threading.Thread(target=job, daemon=True).start()

    def run(self, name, args):
        if name not in TOOL_NAMES:
            raise Refusal(f'There is no tool called "{name}".', 'Tools: ' + ', '.join(sorted(TOOL_NAMES)) + '.')
        if not isinstance(args, dict):
            raise Refusal('The arguments must be a JSON object.', send_hint(name))
        allowed = TOOL_ARGS[name]
        wrong = [k for k in args if k not in allowed]
        if wrong:
            raise Refusal(f"The call to {name} has {', '.join(wrong)}, which it does not take.", send_hint(name))
        missing = [k for k in TOOL_REQUIRED[name] if k not in args]
        if missing:
            raise Refusal(f"The call to {name} needs {' and '.join(missing)}.", send_hint(name))
        if name == 'comment':           # never waits for a build: a comment only reads what is on screen
            return self.comment(**args)
        if name in ('wait_build', 'look', 'try', *WINDOW_TOOLS):   # these wait (for a build, a draft, the window) without holding the session
            try:
                return getattr(self, 'try_' if name == 'try' else name)(**args)
            except Refusal as refusal:
                if not refusal.do:
                    refusal.do = send_hint(name)
                raise
        with self.lock:
            try:
                return getattr(self, name)(**args)
            except Refusal as refusal:
                if not refusal.do:
                    refusal.do = send_hint(name)
                raise

    # ---- what every tool needs

    def need_session(self):
        if not self.session:
            raise Refusal('No file is open.', 'Call open_file with the path of a STEP file.')
        return self.session

    def need_build(self, checking_ok=False):
        """The current part's finished build. While its exact build is still checking, a tool that needs the result
        is refused with where it stands; one that only adds a decision (checking_ok) gets (session, None)."""
        s = self.need_session()
        if s.current in s.running:
            if checking_ok:
                return s, None
            words = checking_status(s.running[s.current])['words']
            raise Refusal(f'{s.current} is still being checked: {words}. Nothing is shown as caught until it is done.',
                          f'Call wait_build to wait for the exact result (up to {CEILING:g} s), then ask again.')
        if s.current in s.unfinished:
            raise Refusal(f"{s.current} has no proved build: {s.unfinished[s.current]['words']}.",
                          'Undo the last decision, or try another way.')
        if s.current not in s.built:
            if not s.fold()[0][s.current]['pull']:
                raise Refusal(f'{s.current} has no pull yet, so nothing is built.', 'Ask the engineer which way it pulls, then call set_pull.')
            raise Refusal(f'{s.current} did not build.', 'Undo the last decision or set the pull again.')
        return s, s.built[s.current]

    def pull_of(self, s):
        pull = s.fold()[0][s.current]['pull']
        if not pull:
            raise Refusal(f'{s.current} has no pull yet.', 'Set the pull first.')
        return pull

    def direction(self, spec):
        """A direction as a tool takes it -> (unit vector, where it came from)."""
        s = self.need_session()
        if isinstance(spec, str) and re.fullmatch(r'\s*\[?\s*[-+\d.eE]+(\s*[, ]\s*[-+\d.eE]+){2}\s*\]?\s*', spec):
            try:
                spec = [float(x) for x in re.split(r'[,\s]+', spec.strip(' []'))]
            except ValueError:
                pass
        if isinstance(spec, (list, tuple)):
            if len(spec) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in spec):
                raise Refusal('A direction given as numbers is three numbers: [x, y, z].')
            return unit(spec), 'numbers'
        how = 'Use [x, y, z], or one of "view", "face", "hole", "pull", with "-" in front to reverse it.'
        if not isinstance(spec, str):
            raise Refusal('That is not a direction.', how)
        word = spec.strip().lower()
        flip = word.startswith('-')
        word = word.lstrip('+-')
        if word == 'pull':
            d = self.pull_of(s)['dir']
        elif word == 'view':
            d = self.bridge.call('state')['view']['from']
        elif word in ('face', 'hole'):
            click = self.bridge.call('clicked')
            if not click:
                raise Refusal('No face has been clicked yet.', 'Ask the engineer to click the face in the window.')
            d = click['normal']
            if word == 'hole':
                face = self.face_at(s, click)
                if not face or face['kind'] not in ('cylinder', 'cone') or not face.get('axis'):
                    raise Refusal('The clicked face is not a round hole or boss, or the engine gave no face list for this file.',
                                  'Ask the engineer to click the wall of the hole, or give the axis as numbers.')
                d = unit(face['axis'])
                toward = self.bridge.call('state')['view']['from']
                if dot(d, toward) < 0:
                    d = [-c for c in d]
        else:
            raise Refusal(f'Unknown direction "{spec}".', how)
        d = unit(d)
        return ([-c for c in d] if flip else d), ('-' if flip else '') + word

    def point(self, spec):
        if isinstance(spec, (list, tuple)) and len(spec) == 3 and all(isinstance(x, (int, float)) for x in spec):
            if not finite3(spec):
                raise Refusal('A point is three numbers in millimetres, none of them NaN or infinite.', 'Use [x, y, z] in millimetres.')
            return [float(x) for x in spec]
        if isinstance(spec, str) and spec.strip().lower() == 'clicked':
            click = self.bridge.call('clicked')
            if not click:
                raise Refusal('Nothing has been clicked yet.', 'Ask the engineer to click the spot in the window.')
            return click['point']
        s = self.session
        if isinstance(spec, str) and s and s.current in s.built and spec in s.built[s.current]['lumps']:
            return s.built[s.current]['lumps'][spec]['point']
        raise Refusal('That is not a point.', 'Use [x, y, z] in millimetres, "clicked", or the name of a caught lump.')

    # ---- faces of the current part, as read() numbers them

    def face_table(self, s, name=None):
        """Per face of a part: kind, area, normal (one way it looks, or None for a face that looks all round),
        centre, and whether it is outermost along its normal. Worked out once per part."""
        import numpy as np
        name = name or s.current
        cache = s.__dict__.setdefault('faces_cache', {})
        if name in cache:
            return cache[name]
        part = next(p for p in s.parts if p['name'] == name)
        solid = s.solids[part['solid']]
        faces = solid.get('faces') or []
        tri = np.asarray(solid['tri'], dtype=float).reshape(-1, 3, 3)
        cr = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        pts = tri.reshape(-1, 3)
        size = float(np.linalg.norm(pts.max(0) - pts.min(0))) or 1.0
        rows = []
        for i, f in enumerate(faces):
            run = slice(f.get('first', 0), f.get('first', 0) + f.get('count', 0))
            n = f.get('normal')
            if not n and f.get('count'):
                v = cr[run].sum(0) / 2
                area = float(np.linalg.norm(cr[run], axis=1).sum() / 2) or 1.0
                n = (v / np.linalg.norm(v)).tolist() if np.linalg.norm(v) > 0.3 * area else None
            out = ahead = None
            if n and f.get('count'):
                nn = np.asarray(n, float)
                out = bool((tri[run].reshape(-1, 3) @ nn).max() >= (pts @ nn).max() - max(0.01, 1e-4 * size))
                ahead = open_ahead(tri, run, nn, size)
            rows.append(dict(face=i, kind=f.get('kind'), area=float(f.get('area') or 0), normal=n, centre=f.get('centre') or f.get('point'),
                             outermost=out, open_ahead=ahead, first=f.get('first'), count=f.get('count'), axis=f.get('axis'), radius=f.get('radius')))
        cache[name] = rows
        return rows

    def face_of_tri(self, s, part, tri):
        if tri is None or tri < 0 or part not in {p['name'] for p in s.parts}:
            return None
        for f in self.face_table(s, part):
            if f['first'] is not None and f['first'] <= tri < f['first'] + (f['count'] or 0):
                return f['face']
        return None

    def marked(self, s):
        """The faces the engineer has marked on the current part (Shift+click adds), as face numbers, or points
        when the engine gave no face list."""
        click = self.bridge.call('clicked') or {}
        marks = click.get('marks') or ([click] if click.get('kind') == 'part' else [])
        marks = [m for m in marks if (m.get('part') or click.get('part')) == s.current]
        out = []
        for m in marks:
            f = self.face_of_tri(s, s.current, m.get('tri'))
            item = f if f is not None else dict(at=r(m['point'], 4))
            if item not in out:
                out.append(item)
        if not out:
            raise Refusal(f'No face of {s.current} is marked.', 'Ask the engineer to click the face in the window (Shift+click adds more), '
                          'or give face numbers from the faces tool.')
        return out

    def chosen_faces(self, s, faces):
        n = len(self.face_table(s))
        if isinstance(faces, str) and faces.strip().lower() == 'clicked':
            return self.marked(s)
        if isinstance(faces, (int, float)) and not isinstance(faces, bool):
            faces = [faces]
        if not isinstance(faces, list) or not faces:
            raise Refusal('faces is "clicked", or a list of face numbers or [x, y, z] points.', 'Call faces to see the numbers.')
        if len(faces) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in faces) and any(isinstance(x, float) for x in faces):
            faces = [faces]                       # one point given bare
        out = []
        for f in faces:
            if isinstance(f, str) and f.strip().isdecimal():     # not isdigit: a superscript 2 is a digit int() refuses
                f = int(f)
            if isinstance(f, bool):
                raise Refusal('A face is a number or a point.')
            if isinstance(f, int):
                if not 0 <= f < n:
                    raise Refusal(f'{s.current} has faces 0 to {n - 1}; there is no face {f}.', 'Call faces to see them.')
                item = f
            elif finite3(f):
                item = dict(at=[float(x) for x in f])
            elif isinstance(f, dict) and finite3(f.get('at')):
                item = dict(at=[float(x) for x in f['at']])
            else:
                raise Refusal('A face is a number from the faces tool, or an [x, y, z] point on it.')
            if item not in out:
                out.append(item)
        return out

    def face_direction(self, s, chosen, direction):
        """"face" (or "-face") means straight out of the chosen faces: the area-weighted way they look."""
        word = direction.strip().lower() if isinstance(direction, str) else None
        if word in ('face', '-face', '+face') and any(isinstance(f, int) for f in chosen):
            table = self.face_table(s)
            total, v = 0.0, [0.0, 0.0, 0.0]
            for f in chosen:
                if isinstance(f, int):
                    row = table[f]
                    if not row['normal']:
                        raise Refusal(f"Face {f} is {row['kind']} and looks all round, so it has no one way out.",
                                      'Give the direction as numbers.')
                    total += row['area']
                    v = [a + row['area'] * c for a, c in zip(v, row['normal'])]
            length = math.sqrt(sum(c * c for c in v))
            if length < 0.85 * total:
                raise Refusal('Those faces look different ways, so there is no one way straight out of them.',
                              'Make one slider per face, or give the direction as numbers.')
            d = [c / length for c in v]
            return ([-c for c in d] if word.startswith('-') else d), 'face'
        return self.direction(direction)

    @staticmethod
    def check_step(step):
        if step is None:
            return None
        if not finite(step) or step != int(step) or step < 1:
            raise Refusal('step is a whole number from 1: pieces with the same step move together, lower steps first.')
        return int(step)

    @staticmethod
    def check_cut(cut):
        if cut is None:
            return None
        if isinstance(cut, dict):
            cut = [cut]
        out = []
        for c in cut if isinstance(cut, list) else [None]:
            ok = isinstance(c, dict) and all(finite3(c.get(k)) for k in ('at', 'normal'))
            if not ok:
                raise Refusal('cut is a list of planes, each {"at": [x, y, z], "normal": [x, y, z]}; only steel on the side the normal '
                              'points to is used.')
            out.append(dict(at=[float(x) for x in c['at']], normal=unit(c['normal'])))
        return out

    def formed_words(self, b, entry, d):
        """What a chosen slider or a pin forms, said first: the whole face, or how much of it and why not the rest."""
        name = d.get('piece') or 'the piece'
        piece = next((p for p in b['entry']['pieces'] if p['name'] == name), {})
        move = piece['moves'][0]['dir'] if piece.get('moves') else entry['dir']
        goes = (self.spoken.get(entry['id']) or way_words(entry['dir'], entry.get('from'), self.pull_of(self.session)['dir'])
                if dot(unit(move), unit(entry['dir'])) > 0.99985 else dir_words(move))
        when = f"in step {piece['step']}" if piece.get('step') else 'before the cavity and core'
        formed, asked = d.get('formed_mm2'), d.get('asked_mm2')
        note = (d.get('note') or '').strip()
        rest = note.split('. ', 1)[1].strip() if '. ' in note else ''
        held = float(d.get('held_mm3') or 0)
        if entry['kind'] == 'pin':
            size = f", {entry['diameter_mm']} mm across," if entry.get('diameter_mm') else ''
            out = f"{name.capitalize()}{size} forms {mm2(formed or 0)} mm² of the part and leaves {goes} {when}."
        elif formed is not None and asked and formed >= asked - max(1.0, 0.002 * asked):
            what = 'the whole face' if len(entry.get('faces') or []) == 1 else 'all the faces'
            out = f"{name.capitalize()} forms {what}, {mm2(formed)} mm², and leaves {goes} {when}."
        elif formed is not None and asked:
            out = f"{name.capitalize()} forms {mm2(formed)} of {mm2(asked)} mm² and leaves {goes} {when}." + (f" {rest}" if rest else '')
        else:
            out = f"Made {name}, leaving {goes} {when}." + (f" {note}" if note else '')
        if held > 0.05 and 'stays' not in out:
            out += f" {vol(held)} mm³ on those faces cannot leave and stays with the halves."
        return out

    @staticmethod
    def face_at(s, click):
        """The engine's face under a clicked point of the part, if the engine listed faces."""
        if click.get('kind') != 'part':
            return None
        part = next((p for p in s.parts if p['name'] == click.get('part')), None)
        faces = s.solids[part['solid']].get('faces') or [] if part else []
        p, n, best = click['point'], click['normal'], None
        for f in faces:
            if not f.get('point'):
                continue
            v = [x - y for x, y in zip(p, f['point'])]
            if f.get('kind') == 'plane':                  # the click's own normal is the plane's
                miss = abs(dot(v, n)) + 0.01
            elif f.get('kind') in ('cylinder', 'cone') and f.get('axis') and f.get('radius'):
                a = unit(f['axis'])
                if abs(dot(n, a)) > (0.3 if f['kind'] == 'cylinder' else 0.9):
                    continue
                along = dot(v, a)
                off = math.dist(v, [c * along for c in a])
                if f['kind'] == 'cylinder':
                    miss = abs(off - f['radius'])
                else:                                     # no cone angle is given: a near miss at best
                    miss = 0.25 if off < 2 * f['radius'] else 1.0
            else:
                continue
            if miss < 0.3 and (best is None or miss < best[0]):
                best = (miss, f)
        return best[1] if best else None

    # ---- building and telling

    def publish(self, s, said, written=False):
        if not written:
            s.write(said)
        self.published_builds = dict(s.built)
        self.bridge.published()
        for name, b in s.built.items():
            if b['entry']['ways_status'] == 'pending' and 'search' not in b:
                future = self.searches.submit(self.search_ways, s, name, b)
                b['search'] = future
                future.add_done_callback(lambda f, n=name, record=b: self.finish_ways(s, n, record, f))

    def search_ways(self, s, name, b):
        def current():
            return self.published_builds.get(name) is b
        if not current():
            return None
        eng = self.engine.get()
        retained = b.pop('retained', None)
        if retained is not None:
            answer = eng.ways(retained, budget=BUDGET)
            if answer['status'] != 'unavailable':
                return answer
        if not current():
            return None
        # The worker may have evicted this build. Prove once with ways enabled.
        # Only attach offers if the full rebuild reproduced the same moving and stationary steel.
        full = eng.build(b['tri'], b['entry']['pull'], **b['args'], ways=True)
        with tempfile.TemporaryDirectory(dir=s.folder) as temp:
            fresh = eng.save(full, temp, safe_name(name))
            old = s.cache[b['key']]
            for group in ('pieces', 'caught'):
                if len(old[group]) != len(fresh[group]):
                    return dict(status='unavailable', ways={})
                for a, c in zip(old[group], fresh[group]):
                    if (a['name'] != c['name'] or a.get('moves') != c.get('moves') or a.get('step') != c.get('step')
                            or not filecmp.cmp(s.folder / a['mesh'], Path(temp) / c['mesh'], shallow=False)):
                        return dict(status='unavailable', ways={})
            rows = fresh['caught']
            partial = any('time' in c.get('note', '').lower() and not c['ways'] for c in rows)
            return dict(status='partial' if partial else 'complete', ways={c['name']: c['ways'] for c in rows},
                        scores={c['name']: c.get('score') or PENDING for c in rows})

    def finish_ways(self, s, name, b, future):
        with self.lock:
            if self.session is not s or s.built.get(name) is not b or b['entry']['ways_status'] != 'pending':
                return
            try:
                answer = future.result()
            except Exception as exc:
                print(f'Ways search failed: {exc}', flush=True)
                answer = None
            answer = answer or dict(status='unavailable', ways={})
            status = answer['status']
            entry = b['entry']
            entry['ways_status'] = status
            cached = s.cache[b['key']]
            scores = answer.get('scores') or {}
            for c, raw in zip(entry['caught'], cached['caught']):
                offers = answer['ways'].get(c['engine_name'], [])
                c['ways'] = b['lumps'][c['name']]['ways'] = offers
                c['score'] = b['lumps'][c['name']]['score'] = scores.get(c['engine_name']) or PENDING
                if status == 'complete':
                    raw['ways'], raw['score'] = offers, c['score']
            if entry['caught']:
                entry['score'] = part_score(entry['caught'])
            if status == 'complete':
                cached['ways_status'] = status
                if entry['caught']:
                    cached['score'] = entry['score']
            s.write(s.said)
            self.bridge.published()

    def wait_ways(self, s, b):
        if b['entry']['ways_status'] == 'pending':
            future = b['search']
            try:
                future.result(timeout=BUDGET)
            except SearchTimeout:
                if not future.done():
                    return 'pending'
            except Exception:
                pass  # finish_ways records the failure for both the tool and the window
            self.finish_ways(s, b['entry']['name'], b, future)
        return b['entry']['ways_status']

    # ---- an exact build that needs longer than BUDGET goes on in the background, up to CEILING

    def checking_answer(self, s, entry, lead, rec, after=None):
        """The answer to a decision whose exact build is still going on. The entry stays recorded (the engineer
        gave it); its outcome is told when the build lands. Nothing caught is shown or said meanwhile."""
        rec.update(entry=entry, lead=lead, after=after)
        entry['result'] = dict(built=None, checking=True)
        status = checking_status(rec)
        say = (f"{lead} Still checking after {BUDGET:g} s: {status['words']}. The exact build goes on in the background "
               f"(up to {CEILING:g} s) and the window shows it when it is done; nothing is shown as caught until then.")
        self.publish(s, say)
        self.follow(s, rec['name'], rec)
        return self.answer(say, decision=entry['id'], part=rec['name'], build_status='checking', checking=status,
                           do=f'Call wait_build to wait for the exact result (up to {CEILING:g} s), or carry on talking it over.')

    def follow(self, s, name, rec):
        threading.Thread(target=self.watch, args=(s, name, rec), daemon=True, name=f'build-{name}').start()

    def watch(self, s, name, rec):
        """While a part's exact build goes on: tell the window where it stands (at most every PROGRESS_EVERY s, and
        only when the words change), then swap its result in when it lands."""
        job, seen, said = rec['checking'], -1, None
        while not job.done.is_set():
            version = job.wait_change(seen, timeout=10)
            if job.done.is_set() or version == seen:
                continue
            seen = version
            words = checking_status(rec)['words']
            if words != said:
                with self.lock:
                    if self.session is not s or s.running.get(name) is not rec:
                        return
                    s.write(getattr(s, 'said', ''))
                    self.bridge.published()
                said = words
            job.wait(PROGRESS_EVERY)
        with self.lock:
            self.land(s, name, rec)

    def land(self, s, name, rec):
        """Swap a finished exact build in: save it, name its lumps, tell the decision's outcome, show it and start the
        search for ways out. A build ended without a proved result shows nothing as caught and says so. Called with
        the lock held; a build already landed, ended by a newer decision, or of a closed file is left alone."""
        if self.session is not s or s.running.get(name) is not rec or not rec['checking'].done.is_set():
            return
        job = rec['checking']
        del s.running[name]
        entry, lead = rec.get('entry'), rec.get('lead') or ''
        seconds = round(job.seconds(), 1)
        if job.cancelled:
            s.prune_proved(rec)
            rec['landed'].set()
            return
        problem = None
        if job.error is not None:
            problem = f'the engine failed after {seconds:g} s ({type(job.error).__name__}: {bare(job.error)[:160]})'
        elif job.result is None:
            problem = f'the halves were not proved within the {CEILING:g} s ceiling'
        elif job.stopped:
            status = checking_status(rec)
            problem = f"the exact build stopped at the {CEILING:g} s ceiling before it finished: {status['words']}"
        if problem is None:
            try:
                eng = self.engine.get()
                s.store(eng, name, rec['key'], job.result)
                b = s.made(name, rec['key'], rec['pull_id'], False, rec['started'], job.result, rec['args'], rec['tri'],
                           seconds=seconds)
            except Exception as error:
                problem = f'its result could not be saved ({type(error).__name__}: {bare(error)[:160]})'
        if problem is None:
            s.prune_proved(rec)                      # the landed build replaces every proved checkpoint
        if problem is not None:
            s.unfinished[name] = dict(stage='stopped', words=problem, seconds=seconds)
            if job.stopped and job.error is None:    # the window keeps the last proved pieces, never its caught steel
                try:
                    s.unfinished[name].update(s.proved_pieces(rec, job.result))
                except Exception as error:
                    print(f'the last proved pieces of {name} could not be saved: {type(error).__name__}: {bare(error)[:160]}', flush=True)
            s.prune_proved(rec, keep=(rec.get('proved_folders') or [])[-1:])   # only the last proved state stays
            say = f"The exact build of {name} has no proved result: {problem}. Nothing is shown as caught."
            if entry is not None:
                entry['result'] = dict(built=False, problem=problem)
            rec['answer'] = self.answer(say, part=name, built=False, problem=problem, build_status='ended',
                                        **({'decision': entry['id']} if entry else {}),
                                        do=(f"Undo {entry['id']} to go back to the last build, or try another way." if entry
                                            else 'Undo the last decision, or try another way.'))
            s.write(say)
            self.bridge.published()
            rec['landed'].set()
            return
        if entry is not None:
            out, say, reports = self.told(s, entry, lead, b, rec.get('after'))
            refused = (entry['kind'] in (*PIECE_KINDS, 'order') and reports and len(reports) == len(entry.get('items', [entry]))
                       and all(d.get('made') is False for d in reports))
            if refused:      # it stays in the list (the engineer gave it), with the engine's word on it
                entry['result'].update(made=0, of=len(reports))
                say += f" Nothing was made by {entry['id']}; undo {entry['id']} to take it off the list."
            say = f"The exact build of {name} is done after {seconds:g} s. " + say
        else:
            out = self.summary(s, b)
            say = f"The exact build of {name} is done after {seconds:g} s. {self.caught_words(b)}"
        rec['answer'] = self.answer(say, build_status='done', **out)
        self.publish(s, say)
        rec['landed'].set()

    def checking_reply(self, s, name, rec, lead=''):
        """A tool's answer while the part's exact build is still going on: where it stands, never stale results."""
        status = checking_status(rec)
        say = (lead + f"{name} is still being checked: {status['words']}. Nothing is shown as caught until the exact build "
               "is done.").strip()
        return self.answer(say, part=name, build_status='checking', checking=status,
                           do=f'Call wait_build to wait for the exact result (up to {CEILING:g} s).')

    def wait_build(self, seconds=None):
        """Wait up to `seconds` for the current part's exact build, then answer with its result or where it stands."""
        if seconds is not None and (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds < 0):
            raise Refusal('seconds is a number of seconds to wait, from 0.', f'Leave it out to wait up to {CEILING:g} s.')
        limit = CEILING if seconds is None else min(float(seconds), CEILING)
        started = time.perf_counter()
        with self.lock:
            s = self.need_session()
            name = s.current
            rec = s.running.get(name)
        if rec is not None:
            rec['checking'].wait(limit)
        with self.lock:
            if self.session is not s:
                raise Refusal('Another file was opened while waiting.', 'Ask about the part in the file now open.')
            if rec is not None:
                if s.running.get(name) is rec:
                    self.land(s, name, rec)          # if it ended while waiting; nothing happens if it is still going
                waited = round(time.perf_counter() - started, 1)
                if rec['landed'].is_set() and 'answer' in rec:
                    return dict(rec['answer'], waited_s=waited)
                if s.running.get(name) is rec:
                    return dict(self.checking_reply(s, name, rec, f'Waited {waited:g} s. '), waited_s=waited)
                if name in s.running:              # a newer decision replaced it while waiting
                    return dict(self.checking_reply(s, name, s.running[name], f'A newer decision on {name} started a new build. '),
                                waited_s=waited)
            if name in s.running:
                return self.checking_reply(s, name, s.running[name])
            if name in s.unfinished:            # its exact build ended without a proved result: an answer, not a refusal
                words = s.unfinished[name]['words']
                return self.answer(f'The exact build of {name} has no proved result: {words}. Nothing is shown as caught.',
                                   part=name, built=False, problem=words, build_status='ended',
                                   do='Undo the last decision to go back to the last build, or try another way.')
            s, b = self.need_build()
            return self.answer(f"{name} is built: {self.caught_words(b)}", build_status='done', **self.summary(s, b))

    def caught_words(self, b):
        n = len(b['lumps'])
        if not n:
            return 'Nothing caught.'
        total = sum(l['mm3'] for l in b['lumps'].values())
        return f"{plural(n, 'lump')} caught, {vol(total)} mm³."

    def took(self, b):
        return 'Reused an earlier build.' if b['cached'] else f"Built in {b['seconds']} s."

    def rebuild(self, s, name):
        """Build a part and return (record, None) or (None, refusal text)."""
        try:
            return s.build(self.engine.get(), name), None
        except Refusal as refusal:
            return None, refusal.error

    def summary(self, s, b):
        e = b['entry']
        return dict(part=e['name'], pull=r(e['pull'], 4), pull_words=dir_words(e['pull']),
                    pieces=[dict(name=p['name'], role=p['role'], goes=' then '.join(dir_words(m['dir']) for m in p['moves']), by=p.get('by', 'pull'),
                                 **{k: p[k] for k in ('step', 'forms', 'note', 'proof') if p.get(k) is not None})
                            for p in e['pieces']],
                    caught=[dict(name=k, mm3=vol(v['mm3'])) for k, v in b['lumps'].items()],
                    caught_mm3=vol(sum(v['mm3'] for v in b['lumps'].values())), seconds=b['seconds'],
                    **order_of(e['pieces']), **({'reused': True} if b['cached'] else {}))

    def answer(self, say, **rest):
        return dict(say=say, **rest)

    # ---- the tools themselves

    def open_file(self, path, names=None):
        source = local_path(path)                 # a network or device path is refused before the disk is touched
        if not source.is_file():
            raise Refusal(f'There is no file at {path}.', 'Give the full path of a STEP file, or of a session.json saved earlier.')
        source = checked_resolve(source)
        log = []
        doc = {}
        if source.suffix.lower() == '.json':
            try:
                doc = json.loads(source.read_text(encoding='utf-8-sig'))     # an old Notepad's save starts with a byte-order mark
            except (ValueError, UnicodeDecodeError):
                doc = {}
            if not isinstance(doc, dict) or doc.get('format') != 'prometheus-session-2':
                raise Refusal('That JSON file is not a Prometheus session.', 'Give a session.json saved by this app, or a STEP file.')
            parts, log = self.check_session(doc)
            file = self.session_step(source, doc['file'])
        else:
            file, parts = source, None
        if not is_step(file):
            raise Refusal(f'That file, {file.name}, is not a STEP file.', 'Export the part as STEP (.step or .stp).')
        started = time.perf_counter()
        try:
            check_size(file)                      # before the engine meshes it: a tiny file can hold a huge curved face
            eng = self.engine.get()
            # the solids, names, triangles and faces now; the stock fallback and the faces cache file once answered
            solids = eng.read(str(file), later=True) if getattr(eng, 'finish', None) else eng.read(str(file))
            if getattr(eng, 'finish', None):
                self.then(lambda: self.finish_read(eng, file, solids))
        except Refusal:
            raise
        except Exception as error:
            raise Refusal(f'The engine could not read {file.name}: {type(error).__name__}: '
                          f'{bare(str(error).replace(str(file), file.name))[:200]}',
                          'Export it again as a STEP file with solid bodies.')
        if not solids:
            raise Refusal('There are no solid bodies in that file.', 'Export the part as a solid, not as surfaces.')
        stem = re.sub(r'[^A-Za-z0-9_-]+', '-', file.stem).strip('-') or 'file'
        if parts is None:
            if names is not None:
                clean = [str(n).strip() for n in names] if isinstance(names, list) else []
                if len(clean) != len(solids) or len({safe_name(n) for n in clean}) != len(clean) or not all(clean):
                    raise Refusal(f"The file has {plural(len(solids), 'part')}; give that many names, all different.",
                                  f"Send names as a list of {len(solids)} different names in file order, or leave names out.")
            else:
                clean = part_names(solids, stem)
            parts = [dict(solid=i, name=n) for i, n in enumerate(clean)]
        bad = [p['name'] for p in parts if not 0 <= p['solid'] < len(solids)]
        if bad:
            raise Refusal(f"The session names solid {', '.join(str(p['solid']) for p in parts if p['name'] in bad)} for "
                          f"{', '.join(bad)}, but {file.name} has {plural(len(solids), 'solid')}.",
                          'Open the STEP file itself to start again, or put the STEP file the session was made with next to session.json.')
        n = 1
        while (self.home / f'{stem}-{n}').exists():
            n += 1
        folder = self.home / f'{stem}-{n}'
        folder.mkdir(parents=True)
        self.opening = []                         # the session this call starts, once its drafts are running
        try:
            return self.open_session(folder, file, parts, solids, log, doc, started)
        except BaseException:
            for s in self.opening:            # its drafts and builds stop and write nothing more
                if s is self.session:
                    continue
                s.closed = True
                s.stop_all()
                s.drafting.shutdown(wait=False, cancel_futures=True)
            if self.session is None or self.session.folder != folder:    # nothing half-made is left behind
                import shutil
                shutil.rmtree(folder, ignore_errors=True)
            raise

    @staticmethod
    def finish_read(eng, file, solids):
        """After open_file has answered: what the exact read left for later (engine.finish). Nothing a tool or the
        window reads waits for it: a build without a ceiling makes its own stock if this has not yet."""
        try:
            seconds = eng.finish(solids)
            print(f'exact read of {file.name} finished after the answer: stock and faces cache in {seconds:.2f} s', flush=True)
        except Exception as error:
            print(f'exact read of {file.name}: finishing failed after the answer: {type(error).__name__}: {bare(str(error))[:200]}', flush=True)

    @staticmethod
    def check_session(doc):
        """The parts and decisions of a session.json, refused if they cannot be replayed safely. Every undo must
        take back an entry above it, so no chain of undos can loop."""
        damaged = 'Open the STEP file itself to start again, or use a session.json saved by this app.'
        parts, log = doc.get('parts'), doc.get('decisions')
        if not isinstance(doc.get('file'), str) or not isinstance(parts, list) or not parts or not isinstance(log, list):
            raise Refusal('That session.json is missing its file, its parts or its list of decisions.', damaged)
        if not all(isinstance(p, dict) and type(p.get('solid')) is int and isinstance(p.get('name'), str) and p['name'] for p in parts) \
                or len({p['name'] for p in parts}) != len(parts):
            raise Refusal('The parts in that session.json are damaged: each needs a solid number and its own name.', damaged)
        names, seen = {p['name'] for p in parts}, set()
        for d in log:
            if not (isinstance(d, dict) and isinstance(d.get('id'), str) and d.get('kind') in (*PIECE_KINDS, 'pull', 'guess', 'order', 'undo')
                    and isinstance(d.get('part'), str) and d['part'] in names and d['id'] not in seen):
                raise Refusal(f"The list of decisions in that session.json is damaged at {str(d.get('id') if isinstance(d, dict) else d)[:20]}.",
                              damaged)
            if d['kind'] == 'undo' and (not isinstance(d.get('undoes'), str) or d['undoes'] not in seen):
                raise Refusal(f"The list of decisions in that session.json is damaged: {d['id'][:20]} undoes "
                              f"{str(d.get('undoes'))[:20]}, which is not above it.", damaged)
            problem = Tools.entry_problem(d)
            if problem:
                raise Refusal(f"The list of decisions in that session.json is damaged at {d['id'][:20]}: {problem}.", damaged)
            seen.add(d['id'])
        book = doc.get('lump_book')
        for name, known in (book.items() if isinstance(book, dict) else []):
            if not (isinstance(known, dict) and isinstance(known.get('pull'), str) and type(known.get('next')) is int
                    and known['next'] >= 1 and isinstance(known.get('known'), dict)
                    and all(isinstance(k, str) and finite3(v) for k, v in known['known'].items())):
                raise Refusal(f'The lump names in that session.json are damaged at {str(name)[:20]}.', damaged)
        return parts, log

    @staticmethod
    def entry_problem(d):
        """What is damaged in one saved decision, in words, or None: every direction three finite numbers with a length,
        every point three finite numbers, a step a whole number, and the entry readable as words."""
        items = d.get('items') if d['kind'] == 'keep' else [d]
        if not isinstance(items, list) or not items:
            return 'its kept pieces are not a list'
        for item in items:
            if not isinstance(item, dict):
                return 'a kept piece is not a decision'
            kind = item.get('kind') if d['kind'] == 'keep' else d['kind']
            if d['kind'] == 'keep' and kind not in ('slider', 'lifter', 'ejector', 'pin', 'order'):
                return 'a kept piece is not a slider, lifter or pin'
            if kind in ('pull', 'slider', 'lifter', 'ejector', 'pin') and not (finite3(item.get('dir')) and any(item['dir'])):
                return 'its direction is not three numbers with a length'
            if item.get('at') is not None and not finite3(item['at']):
                return 'its point is not three numbers'
            if item.get('step') is not None and (type(item['step']) is not int or item['step'] < 0):
                return 'its step is not a whole number'
            if item.get('diameter_mm') is not None and not (finite(item['diameter_mm']) and item['diameter_mm'] > 0):
                return 'its diameter is not a number above 0'
            cut = item.get('cut')
            if cut is not None and not (isinstance(cut, list) and all(isinstance(c, dict) and finite3(c.get('at')) and finite3(c.get('normal'))
                                                                      and any(c['normal']) for c in cut)):
                return 'its cut is not a list of planes'
            faces = item.get('faces')
            if faces is not None and not (isinstance(faces, list) and all((type(f) is int and f >= 0) or (isinstance(f, dict) and finite3(f.get('at')))
                                                                          for f in faces)):
                return 'its faces are not face numbers or points'
        try:
            Session.words(d)
        except Exception:
            return 'it cannot be read'
        return None

    @staticmethod
    def session_step(source, stored):
        """The STEP file a session replays on: the one of that name next to session.json first (so a session folder
        copied anywhere opens), else the path it was saved with. Network and device paths are never touched."""
        from pathlib import PureWindowsPath
        name = PureWindowsPath(stored).name
        beside = source.parent / name if name and not is_remote_or_device(name) else None
        if beside is not None and beside.is_file():
            return checked_resolve(beside)
        if not is_remote_or_device(stored):
            file = Path(stored)
            if file.is_absolute() and file.is_file():
                return checked_resolve(file)
        raise Refusal(f"The session's STEP file, {name or 'its file'}, is not next to session.json"
                      + (' and its saved path is on another computer.' if is_remote_or_device(stored) else ' or at its saved path.'),
                      'Put the STEP file next to session.json and open it again.')

    def open_session(self, folder, file, parts, solids, log, doc, started):
        s = Session(folder, file, parts, solids)
        s.log = log
        book = doc.get('lump_book', {})
        s.book = book if isinstance(book, dict) else {}
        if doc.get('current') in {p['name'] for p in parts}:
            s.current = doc['current']
        s.write_bodies()
        self.start_drafts(s)                    # the quick mold, every part, in the background from now
        drafting = time.perf_counter()
        read_s = round(time.perf_counter() - started, 2)
        say = first = f"Opened {file.name}: {plural(len(parts), 'part')}, read in {read_s} s. "
        if log:
            state = s.fold()[0]
            built = [p['name'] for p in parts if state[p['name']]['pull'] and self.rebuild(s, p['name'])[0]]
            checking = [name for name in built if name in s.running]
            built = [name for name in built if name not in s.running]
            # Adopt the actual names of live pieces in sessions written before names were recorded.
            for part in built:
                live = {p.get('by'): p['name'] for p in s.built[part]['entry']['pieces']}
                for d in state[part]['pieces']:
                    for i, item in enumerate(d.get('items', [d]), 1):
                        by = f"{d['id']}-{i}" if d['kind'] == 'keep' else d['id']
                        if by in live and item['kind'] in PIECE_KINDS:
                            name = live[by]
                            if re.fullmatch(r'(slider|lifter|pin)-[1-9][0-9]*', name):
                                item.setdefault('name', name)
            for d in s.log:
                missing = [item for item in d.get('items', [d]) if item['kind'] in ('slider', 'lifter', 'pin')
                           and 'name' not in item]
                if missing:
                    s.assign_names(d, missing)
            say += f"{plural(len(log), 'decision')} replayed from the saved session; {plural(len(built), 'part')} built."
            if checking:
                say += (f" Still checking {', '.join(checking)}: the exact build goes on in the background and the window shows it when "
                        "it is done.")
        else:
            say += 'No pull is set yet, so nothing is built.'
        self.wait_drafts(s, drafting + DRAFT_WAIT)
        words = self.draft_words(s, s.current)
        say = first + (words + ' ' if words else '') + say[len(first):]
        s.write(say)                            # anything wrong in the new session fails here, while the open one is untouched
        old, self.session = self.session, s
        if old is not None and old is not s:    # the file open until now: its builds end, its drafts are dropped
            old.stop_all()
            old.closed = True
            if getattr(old, 'drafting', None):
                old.drafting.shutdown(wait=False, cancel_futures=True)
        self.publish(s, say, written=True)
        for name, rec in list(s.running.items()):
            self.follow(s, name, rec)
        state = s.fold()[0]
        d = s.drafts.get(s.current)
        coming = [p['name'] for p in parts if not s.drafts[p['name']].done.is_set()]
        return self.answer(say, file=str(file), parts=[dict(name=p['name'], solid=p['solid'],
                           pull=state[p['name']]['pull']['dir'] if state[p['name']]['pull'] else None,
                           draft=s.draft_block(p['name'], state, meshes=False)) for p in parts],
                           current=s.current, **({'card': d.card} if d is not None and d.card else {}),
                           **({'drafts_coming': coming} if coming else {}),
                           draft_s=round(time.perf_counter() - drafting, 2), session=str(folder / 'session.json'))

    # ---- the draft: the quick mold for every part, in the background from the moment a file opens

    def start_drafts(self, s):
        """Work out every part's draft on the session's own two threads, the current part first."""
        s.drafting = ThreadPoolExecutor(max_workers=2, thread_name_prefix='draft')
        self.opening = [s]                       # until open_file has answered; see open_file's cleanup
        for p in sorted(s.parts, key=lambda p: p['name'] != s.current):
            d = s.drafts[p['name']] = Draft(p['name'])
            d.future = s.drafting.submit(self.draft_job, s, d)

    def draft_job(self, s, d):
        """One part's draft: the quick mold from the triangles already read, its lump meshes in builds/<key>/, the
        card, then the four pictures in look/<part>/. Holds no lock; the window is told when each stage is in."""
        import numpy as np
        part = next(p for p in s.parts if p['name'] == d.name)
        solid = s.solids[part['solid']]
        tri = np.asarray(solid['tri'], dtype=float).reshape(-1, 3, 3)
        started, q = time.perf_counter(), None
        try:
            q = importlib.import_module(QUICK)
            res = q.from_triangles(tri, budget=DRAFT_BUDGET, faces=solid.get('faces') or None)
            pts = tri.reshape(-1, 3)
            size = (pts.max(0) - pts.min(0)).tolist()
            key = hashlib.sha1(json.dumps([s.file_key, part['solid'], 'draft', r(res['pull'], 6)]).encode()).hexdigest()[:12]
            if s.closed:
                raise RuntimeError('another file was opened first')
            q.write_meshes(res, s.folder / 'builds' / key, prefix='draft')
            for lump in res['lumps']:
                if lump.get('mesh'):
                    lump['mesh'] = f"builds/{key}/{lump['mesh']}"
            span = max(size)              # quickmold's own grid when the module does not say it
            d.grid_mm = float(res.get('grid_mm') or max(0.13, span / (235 if span > 90 else 130)))
            d.card = q.card(res, d.name, size)
            if s.closed:
                raise RuntimeError('another file was opened first')
            d.result = res
        except Exception as error:
            d.error = bare(f'{type(error).__name__}: {error}')[:200]
        d.seconds = round(time.perf_counter() - started, 2)
        d.done.set()
        self.draft_landed(s)
        if d.result is not None and not s.closed:
            started = time.perf_counter()
            try:
                d.pictures = q.pictures.draw(tri, d.result['pull'], d.result['lumps'], s.folder / 'look' / safe_name(d.name))
            except Exception as error:
                d.picture_error = bare(f'{type(error).__name__}: {error}')[:200]
            d.picture_seconds = round(time.perf_counter() - started, 2)
        d.drawn.set()
        self.draft_landed(s)
        print(f'draft of {d.name}: {d.seconds} s, pictures {d.picture_seconds} s' + (f', {d.error}' if d.error else ''), flush=True)

    def draft_landed(self, s):
        threading.Thread(target=self.show_draft, args=(s,), daemon=True).start()

    def show_draft(self, s):
        """Write the result again when a draft or its pictures came in after the last write, so the window shows it."""
        with self.lock:
            if self.session is not s or s.closed or {n: d.stage() for n, d in s.drafts.items()} == s.draft_written:
                return
            s.write(getattr(s, 'said', ''))
            self.bridge.published()

    @staticmethod
    def wait_drafts(s, until):
        for d in s.drafts.values():
            d.done.wait(max(0.0, until - time.perf_counter()))

    def draft_words(self, s, name):
        """One sentence on a part's draft, said as a draft: what the quick mold found at its best pull."""
        d = s.drafts.get(name)
        if d is None:
            return ''
        if not d.done.is_set():
            return f'The draft of {name} is still being worked out; look gives it when it is ready.'
        if d.result is None:
            return f'The quick mold could not make a draft of {name} ({d.error}).'
        lumps, words = d.result['lumps'], dir_words(d.result['pull'])
        if not lumps:
            return f'Draft, not proved: at pull {words} nothing is caught on {name}.'
        return (f"Draft, not proved: at pull {words} the quick mold finds {plural(len(lumps), 'caught lump')} on {name} "
                f"({kinds_words([l.get('name') or 'lump' for l in lumps])}); look gives the card and pictures.")

    def draft_note(self, s):
        """Words added to an answer about the window while the current part has only its draft. They do not say the
        window draws it: the native window does (job quick-window), the web window does not."""
        if s.draft_status(s.current) != 'draft':
            return ''
        d = s.drafts[s.current]
        return (f" The draft of {s.current}, not proved, has {plural(len(d.result['lumps']), 'lump')} at pull "
                f"{dir_words(d.result['pull'])}; look gives the card and numbered pictures.")

    @staticmethod
    def part_name(s, part):
        names = [p['name'] for p in s.parts]
        if part not in names:                       # 'Lid-1' finds 'Lid:1': either form is accepted
            part = next((n for n in names if safe_name(n).lower() == safe_name(part).lower()), part)
        if part not in names:
            raise Refusal(f'There is no part called "{part}".', 'Parts in this file: ' + ', '.join(names) + '.')
        return part

    def ready_draft(self, s, name, wait=None, pictures=False):
        """The part's draft once it is in, waiting up to `wait` s (BUDGET) without holding the session."""
        d = s.drafts.get(name)
        if d is None:
            raise Refusal(f'There is no draft of {name}.', 'Open the file again: every part gets a draft when it opens.')
        wait = BUDGET if wait is None else wait
        until = time.perf_counter() + wait
        d.done.wait(max(0.0, until - time.perf_counter()))
        if pictures and d.result is not None:
            d.drawn.wait(max(0.0, until - time.perf_counter()))
        if self.session is not s:
            raise Refusal('Another file was opened meanwhile.', 'Ask again about the file open now.')
        if not d.done.is_set():
            raise Refusal(f'The draft of {name} is still being worked out after {wait:g} s.', 'Ask again in a few seconds.')
        if d.result is None:
            raise Refusal(f'The quick mold could not make a draft of {name}: {d.error}.',
                          'Ask the engineer which way it pulls, set_pull, then caught gives the exact result.')
        return d

    @staticmethod
    def draft_numbers(d, spec):
        """Draft lumps named by number (3, "3", "draft 3", "lump 3") or by name ("side window", when only one has it),
        as balloon numbers; None when `spec` names no draft lump (it may be a guessed piece)."""
        lumps = d.result['lumps'] if d is not None and d.result is not None else []
        out = []
        for one in (spec if isinstance(spec, list) else [spec]):
            n = None
            if isinstance(one, bool):
                return None
            if isinstance(one, int):
                n = one
            elif isinstance(one, float):
                if not (math.isfinite(one) and one == int(one)):
                    raise Refusal(f'{one} is not a draft lump: a lump is its whole number from the card, or its name.',
                                  'Call look for the numbers.')
                n = int(one)
            elif isinstance(one, str):
                m = re.fullmatch(r'\s*(?:draft\s*lump|draft|lump|balloon|no\.?|#)?\s*(-?)\s*(\d+)\s*', one, re.I)
                if m:                               # "-1" is -1, refused below as the number -1 is, never lump 1
                    n = -int(m.group(2)) if m.group(1) else int(m.group(2))
                else:
                    same = [k for k, l in enumerate(lumps, 1) if (l.get('name') or '').lower() == one.strip().lower()]
                    if len(same) > 1:
                        raise Refusal(f"{len(same)} draft lumps are called {one.strip()}: numbers {', '.join(map(str, same))}.",
                                      'Give the number of the one meant, as the card and the pictures show it.')
                    n = same[0] if same else None
            if n is None:
                return None
            if d is None or d.result is None:
                raise Refusal('There is no draft to take that lump from yet.', 'Call look first.')
            if not 1 <= n <= len(lumps):
                raise Refusal(f"The draft of {d.name} has {plural(len(lumps), 'lump')}" + (f', 1 to {len(lumps)}' if lumps else '')
                              + f'; there is no lump {n}.', 'Call look for the numbers.')
            if n not in out:
                out.append(n)
        return out

    def look(self, part=None):
        """The card, the draft and the pictures of a part (the current one by default). Records nothing."""
        with self.lock:
            s = self.need_session()
            name = s.current if part is None else self.part_name(s, part)
        d = self.ready_draft(s, name, pictures=True)
        with self.lock:
            if self.session is not s:
                raise Refusal('Another file was opened meanwhile.', 'Call look again for the file open now.')
            state = s.fold()[0]
            block = s.draft_block(name, state, meshes=False)
            drawn = [str(Path(f).resolve()) for f in (d.pictures or {}).get('paths', [])]
            pics = [f for f in drawn if Path(f).is_file()]      # never a picture that is no longer on disk
            n = len(block['lumps'])
            lead = f"Card and {plural(len(pics), 'picture')} of {name}"
            if block['status'] == 'draft':
                say = (f"{lead}: a draft, not proved, at pull {block['pull_words']} with {plural(n, 'caught lump')}; "
                       'the balloon numbers match the card.')
            elif block['status'] == 'checked':
                say = (f"{lead}: the exact engine has built the draft's pull, {block['pull_words']}, so caught says what is proved; "
                       'the draft is shown as it was.')
            else:
                say = (f"{lead}: a draft for pull {block['pull_words']}, but the pull in force is "
                       f"{dir_words(state[name]['pull']['dir'])}, so its lumps do not apply now.")
            if not pics and not d.drawn.is_set():
                say += ' The pictures are still being drawn; call look again in a few seconds.'
            elif not pics and drawn:
                say += ' The pictures are no longer on disk; open the file again to draw them again.'
            elif not pics:
                say += ' The pictures could not be drawn' + (f': {d.picture_error}.' if d.picture_error else '.')
            return self.answer(say, part=name, status=block['status'], card=d.card, draft=block, pictures=pics,
                               legend=(d.pictures or {}).get('legend', []), seconds=dict(draft=d.seconds, pictures=d.picture_seconds))

    def try_(self, pull=None, action=None, lump=None, piece=None, direction=None):
        """What a pull, or one slider or lifter for one draft lump, would catch and free, from the quick mold. Records
        nothing and changes nothing on screen."""
        import numpy as np
        flat = lump is not None or piece is not None or direction is not None
        if sum(x for x in (pull is not None, action is not None, flat)) != 1:
            raise Refusal('Give one thing to try: pull (a direction), or a draft lump with a piece and a direction.',
                          'For example pull [1, 0, 0]; or lump 3, piece "slider", direction [0, -1, 0]; or action '
                          '{"kind": "slider", "lump": 3, "dir": [0, -1, 0]}.')
        with self.lock:
            s = self.need_session()
            name = s.current
            part = next(p for p in s.parts if p['name'] == name)
            solid = s.solids[part['solid']]
            if pull is not None:
                d_pull = self.direction(pull)[0]
            else:
                if action is not None:
                    if not isinstance(action, dict) or set(action) - {'kind', 'lump', 'dir'}:
                        raise Refusal('action is {"kind": "slider" or "lifter", "lump": a draft lump number, "dir": a direction}.')
                    piece, lump, direction = action.get('kind'), action.get('lump'), action.get('dir')
                if piece not in ('slider', 'lifter'):
                    raise Refusal('The piece to try is "slider" or "lifter".', 'Give piece (or action.kind) as slider or lifter.')
                if lump is None or direction is None:
                    raise Refusal('A move to try needs the draft lump (its number from the card) and a direction.')
                d_move = self.direction(direction)[0]
        d = self.ready_draft(s, name)
        tri = np.asarray(solid['tri'], dtype=float).reshape(-1, 3, 3)
        started = time.perf_counter()
        best = d.result
        if pull is not None:
            key = ('pull',) + tuple(r(d_pull, 4))
            if key not in d.tried:
                q = importlib.import_module(QUICK)
                d.tried[key] = q.from_triangles(tri, pull=d_pull, budget=DRAFT_BUDGET, faces=solid.get('faces') or None)
            res = d.tried[key]
            lumps = [dict(n=n, name=l.get('name'), feature=l.get('feature'), at=r(l['at'], 2), mm3=vol(l['mm3']),
                          action=dict(kind=(l.get('action') or {}).get('kind', 'none'), dir=r((l.get('action') or {}).get('dir') or [0, 0, 0], 4),
                                      frees=round(float((l.get('action') or {}).get('frees') or 0), 2)))
                     for n, l in enumerate(res['lumps'], 1)]
            total = sum(l['mm3'] for l in res['lumps'])
            way = [l for l in lumps if l['action']['kind'] != 'none']
            rank = next((k for k, p in enumerate(best.get('pulls') or [], 1) if dot(unit(p['dir']), d_pull) >= SAME_PULL), None)
            here = (f"At pull {dir_words(d_pull)} the quick mold finds "
                    + (f"{plural(len(lumps), 'caught lump')}, {vol_words(total)} mm³ ({kinds_words([l['name'] or 'lump' for l in lumps])}), "
                       f"{len(way)} with a proposed slider or lifter" if lumps else 'nothing caught'))
            there = sum(l['mm3'] for l in best['lumps'])
            say = (here + f"; the draft's pull {dir_words(best['pull'])} catches {plural(len(best['lumps']), 'lump')}, {vol_words(there)} mm³. "
                   'Not proved, and nothing was recorded.')
            return self.answer(say, part=name, pull=r(d_pull, 4), pull_words=dir_words(d_pull), caught_mm3=vol(total), lumps=lumps,
                               rank=rank, draft_pull=r(best['pull'], 4), draft_caught_mm3=vol(there), approximate=True,
                               recorded=False, seconds=round(time.perf_counter() - started, 2))
        numbers = self.draft_numbers(d, lump)
        if not numbers or len(numbers) != 1:
            raise Refusal(f'"{lump}" is not one lump of the draft of {name}.', 'Give one draft lump by its number from the card.')
        n = numbers[0]
        one = best['lumps'][n - 1]
        from prometheus import trial
        key = ('move', n, piece) + tuple(r(d_move, 4))
        if key not in d.tried:
            d.tried[key] = trial.move(tri, best['pull'], one['at'], piece, d_move, float(d.grid_mm), d.tried.setdefault('grids', {}))
        m = d.tried[key]
        mm3 = float(one['mm3'])
        frees = float(m['frees'])
        lname = one.get('name') or f'lump {n}'
        said = f"A {piece} for draft lump {n} ({lname}) going {dir_words(d_move)} would free about {round(100 * frees)}% of its {vol_words(mm3)} mm³"
        if piece == 'lifter' and m.get('step_mm'):
            said += f" after a {m['step_mm']} mm step"
        said += ('' if frees >= 0.9 else f"; about {vol_words((1 - frees) * mm3)} mm³ would stay caught")
        own = one.get('action') or {}
        if own.get('kind') in ('slider', 'lifter'):
            said += (f". The draft proposed a {own['kind']} going {dir_words(own['dir'])}, freeing about "
                     f"{round(100 * float(own.get('frees') or 0))}%")
        said += f", at the draft's pull {dir_words(best['pull'])}. Not proved, and nothing was recorded."
        return self.answer(said, part=name, lump=dict(n=n, name=lname, feature=one.get('feature'), mm3=vol(mm3)),
                           piece=piece, dir=r(d_move, 4), frees=round(frees, 2), freed_mm3=vol(frees * mm3),
                           caught_mm3=vol((1 - frees) * mm3), **({'step_mm': m['step_mm']} if m.get('step_mm') else {}),
                           draft_proposal=dict(kind=own.get('kind', 'none'), dir=r(own.get('dir') or [0, 0, 0], 4),
                                               frees=round(float(own.get('frees') or 0), 2)),
                           pull=r(best['pull'], 4), grid_mm=round(float(m['pitch']), 3), approximate=True, recorded=False,
                           seconds=round(time.perf_counter() - started, 2), **({'note': m['note']} if m.get('note') else {}))

    def keep_draft(self, s, numbers, why=None):
        """Record the slider or lifter the draft proposed for each of its lumps `numbers` as decisions, and build. Only
        with the engineer's word, and only under the draft's own pull: the draft never sets a pull itself."""
        d = s.drafts.get(s.current)
        if d is None or d.result is None:
            raise Refusal(f'There is no draft of {s.current} yet.', 'Call look, then keep the lump by its number.')
        res = d.result
        pull = s.fold()[0][s.current]['pull']
        first = res['lumps'][numbers[0] - 1]
        kind = (first.get('action') or {}).get('kind', 'none')
        if pull is None:
            raise Refusal(f"Draft lump {numbers[0]} is a {kind} for the draft's pull, {dir_words(res['pull'])}, and {s.current} has no pull yet.",
                          f"If the engineer agrees with that pull, call set_pull with {r(res['pull'], 4)} first, then keep the lump.")
        if dot(unit(pull['dir']), unit(res['pull'])) < SAME_PULL:
            raise Refusal(f"The draft is for pull {dir_words(res['pull'])}, but the pull in force on {s.current} is "
                          f"{dir_words(pull['dir'])}, so its lumps do not apply.",
                          'Call caught for what is caught at this pull, and free_lump for the one the engineer chooses.')
        items = []
        for n in numbers:
            lump = res['lumps'][n - 1]
            act = lump.get('action') or {}
            dec = lump.get('as_decision') or {}
            if act.get('kind') not in ('slider', 'lifter') or not any(abs(float(c)) > 1e-9 for c in act.get('dir') or []):
                raise Refusal(f"Draft lump {n} ({lump.get('name')}) has no proposed slider or lifter, so there is nothing to keep.",
                              'Choose a piece and a direction with the engineer (try helps), then use free_lump or add_slider.')
            items.append(dict(kind=act['kind'], dir=r(unit(dec.get('dir') or act['dir']), 6), at=r(dec.get('at') or lump['at'], 4),
                              piece=f"draft lump {n} ({lump.get('name') or 'lump'})"))
        entry = s.record(part=s.current, kind='keep', under=pull['id'], items=items, why=why, **{'from': 'draft'})
        what = ', '.join(f"{i['piece']} as a {i['kind']} going {dir_words(i['dir'])}" for i in items)

        def tell(b, out, say):
            reports = out.get('outcome') or []
            made = [x for x in reports if x.get('made')]
            told = []
            for x in reports:
                name = (x.get('piece') or 'the piece')
                freed, left = vol(x.get('freed_mm3') or 0), vol(x.get('left_mm3') or 0)
                if not x.get('made'):
                    told.append(f"Not made: {(x.get('note') or 'the engine gave no reason').strip()}")
                elif left > 0.05:
                    told.append(f"{name.capitalize()} frees only {freed} of {vol(freed + left)} mm³; {left} mm³ is still caught")
                else:
                    told.append(f"Made {name}, which frees all {freed} mm³")
            head = '. '.join(told) + '.' if told else f"{len(made)} of {plural(len(items), 'draft proposal')} made."
            return f"{head} {lead} {self.took(b)} {self.caught_words(b)}"
        lead = f"Kept {what}, recorded as {entry['id']}."
        return self.decide(s, entry, lead, after=tell)

    def draft_reply(self, s, name):
        """caught before any pull: nothing is proved, and the draft says what the quick mold sees."""
        d = s.drafts.get(name)
        if d is not None and d.result is not None:
            lumps = d.result['lumps']
            say = (f"Nothing is proved yet on {name}: it has no pull, so nothing is built. The draft lists "
                   f"{plural(len(lumps), 'lump')} at pull {dir_words(d.result['pull'])}, not proved; look gives the card and pictures.")
            more = dict(draft_lumps=len(lumps), draft_pull=r(d.result['pull'], 4))
        elif d is not None and not d.done.is_set():
            say, more = f'Nothing is proved yet on {name}: it has no pull, so nothing is built. The draft is still being worked out; look gives it.', {}
        else:
            say, more = f'Nothing is proved yet on {name}: it has no pull, so nothing is built.', {}
        return self.answer(say, part=name, lumps=[], proved=False, **more,
                           do='Ask the engineer which way it pulls, then call set_pull; caught then lists what is proved.')

    def switch_part(self, part):
        s = self.need_session()
        names = [p['name'] for p in s.parts]
        if part not in names:                       # 'Lid-1' finds 'Lid:1': either form is accepted
            part = next((n for n in names if safe_name(n).lower() == safe_name(part).lower()), part)
        if part not in names:
            raise Refusal(f'There is no part called "{part}".', 'Parts in this file: ' + ', '.join(names) + '.')
        s.current = part
        b = s.built.get(part)
        pull = s.fold()[0][part]['pull']
        if part in s.running:
            say = f"Now on {part}, pull {dir_words(pull['dir'])}; it is still being checked: {checking_status(s.running[part])['words']}."
            self.publish(s, say)
            return self.answer(say, part=part, pull=pull['dir'], build_status='checking', checking=checking_status(s.running[part]))
        if part in s.unfinished:
            say = f"Now on {part}, pull {dir_words(pull['dir'])}; it has no proved build: {s.unfinished[part]['words']}."
            self.publish(s, say)
            return self.answer(say, part=part, pull=pull['dir'], build_status='ended')
        if b:
            say = f"Now on {part}, pull {dir_words(b['entry']['pull'])}. {self.caught_words(b)}"
        else:
            say = f"Now on {part}. " + ('It did not build.' if pull else 'No pull set yet. ' + self.draft_words(s, part)).strip()
        self.publish(s, say)
        return self.answer(say, **(self.summary(s, b) if b else dict(part=part, pull=pull['dir'] if pull else None)))

    def decide(self, s, entry, lead, after=None):
        """Build the part the new entry belongs to, and say what came of it. `after` may reword the answer first."""
        part = entry['part']
        previous = s.built.get(part)
        previous_book = copy.deepcopy(s.book.get(part))
        b, problem = self.rebuild(s, entry['part'])
        if b and 'checking' in b:
            return self.checking_answer(s, entry, lead, b, after)
        if not b:
            entry['result'] = dict(built=False, problem=problem)
            say = f'{lead} Nothing is built: {problem}'
            self.publish(s, say)
            return self.answer(say, decision=entry['id'], built=False, problem=problem,
                               do=f"Undo {entry['id']} to go back to the last build, or try another way.")
        out, say, reports = self.told(s, entry, lead, b, after)
        if (entry['kind'] in (*PIECE_KINDS, 'order') and reports
                and len(reports) == len(entry.get('items', [entry]))
                and all(d.get('made') is False for d in reports)):
            s.log.pop()
            if previous_book is None:
                s.book.pop(part, None)
            else:
                s.book[part] = previous_book
            if previous is None:
                s.built.pop(part, None)
            else:
                s.built[part] = previous
            # The refused entry's id and piece names are given back, so no answer names a piece that was never made
            # or an id the next decision takes.
            existing = {p['name'] for p in (previous['entry']['pieces'] if previous else [])}
            own = {i['name']: i['kind'] for i in entry.get('items', [entry]) if i.get('name') and i['name'] not in existing}

            def clean(text):
                for name, kind in own.items():
                    kind = 'ejector pin' if kind == 'ejector' else 'core pin' if kind == 'pin' else kind
                    text = re.sub(rf'\b{re.escape(name)}\b', f'the {kind} you asked for', text)
                text = re.sub(r'\bmm3\b', 'mm³', text.strip())
                return text[:1].upper() + text[1:]
            reports = [dict({k: v for k, v in d.items() if k not in ('id', 'piece')}, note=clean(d.get('note') or '')) for d in reports]
            if entry['kind'] != 'order':
                say = ' '.join(dict.fromkeys(d['note'] or 'The engine refused this piece.' for d in reports))
            say = clean(say) + ' Nothing changed.'
            self.publish(s, say)
            do = ('Nothing was recorded. Try another step, or change the steps of the pieces in its way.' if entry['kind'] == 'order'
                  else 'Nothing was recorded. Try another direction, step or face, or ask the engineer what to change.')
            return self.answer(say, recorded=False, do=do, outcome=reports, **(self.summary(s, previous) if previous else {}))
        self.publish(s, say)
        return self.answer(say, **out)

    def told(self, s, entry, lead, b, after=None):
        """What came of a finished build for the entry that asked for it: (answer fields, the sentence, the engine's
        reports on the entry). Records the outcome in the entry."""
        out = dict(decision=entry['id'], **self.summary(s, b))
        entry['result'] = dict(built=True, caught=len(b['lumps']), caught_mm3=out['caught_mm3'])
        say = f"{lead} {self.took(b)} {self.caught_words(b)}"
        reports = [d for d in b['entry']['decisions'] if d.get('id') == entry['id'] or str(d.get('id', '')).startswith(entry['id'] + '-')]
        if entry['kind'] in PIECE_KINDS:
            out['outcome'] = reports
            made = [d for d in reports if d.get('made')]
            entry['result'].update(made=len(made), of=len(reports))
            if entry['kind'] == 'keep':
                say = f"{len(made)} of {plural(len(reports), 'guessed piece')} made. {lead} {self.took(b)} {self.caught_words(b)}"
            elif not reports:
                say = f"{lead} The engine did not report on it, so treat it as not made. {self.took(b)} {self.caught_words(b)}"
            elif made:
                d = made[0]
                name = (d.get('piece') or 'the piece').capitalize()
                freed, left = vol(d.get('freed_mm3') or 0), vol(d.get('left_mm3') or 0)
                note = (d.get('note') or '').strip()
                if 'clears' in note.lower():         # a note about the share that did leave says nothing about the rest
                    note = ''
                if re.search(r'only a share', note, re.I):    # the share is said first, in one unit: not twice
                    note = ''
                if entry['kind'] == 'ejector':
                    say = f"Made {name.lower()}. {lead} {self.took(b)} {self.caught_words(b)}"
                elif entry['kind'] == 'pin' or entry.get('faces'):
                    say = f"{self.formed_words(b, entry, d)} {lead} {self.took(b)} {self.caught_words(b)}"
                elif left > 0.05:                    # only a share: say that first
                    say = (f"{name} frees only {freed} of {vol(freed + left)} mm³ this way; {left} mm³ is still caught."
                           + (f" {note}" if note else '') + f" {lead} {self.took(b)} {self.caught_words(b)}")
                else:
                    say = f"Made {name.lower()}, which frees all {freed} mm³. {lead} {self.took(b)} {self.caught_words(b)}"
            else:
                say = f"Not made: {reports[0].get('note') or 'the engine gave no reason.'} {lead} {self.caught_words(b)}"
            for d in reports:
                for k in ('freed_mm3', 'left_mm3'):
                    if isinstance(d.get(k), (int, float)):
                        d[k] = vol(d[k])
        guessed = [p['name'] for p in b['entry']['pieces'] if p.get('by') == 'guess']
        if guessed and entry['kind'] != 'guess':
            say += f" The engine also proposed {plural(len(guessed), 'piece')} of its own; they are shown as proposals."
        if after:
            say = after(b, out, say)
        return out, say, reports

    def set_step(self, piece, step, why=None):
        if piece not in ('cavity', 'core'):
            raise Refusal('Only the cavity and core can be reordered here.', 'Add the side piece with its step.')
        if type(step) is not int or step < 0:
            raise Refusal('Give a whole-number step of zero or more.')
        s = self.need_session()
        entry = s.record(part=s.current, kind='order', under=self.pull_of(s)['id'], piece=piece, step=step, why=why)

        def tell(b, out, say):
            reports = [d for d in b['entry']['decisions'] if d['id'] == entry['id']]
            out['outcome'] = reports
            if not reports:
                return f'The engine did not confirm step {step} for the {piece}.'
            verdict = reports[0]
            entry['result'].update(made=verdict['made'], note=verdict.get('note'))
            if verdict['made']:
                pieces = b['entry']['pieces']
                idx = next(i for i, p in enumerate(pieces) if p['role'] == piece)
                later = next((p['name'] for p in pieces[idx + 1:] if p.get('step') != step), None)
                when = f', before {later}' if later else ''
                return f'The {piece} now opens at step {step}{when}.'
            half = next((p for p in b['entry']['pieces'] if p['role'] == piece), {})
            previous = half.get('step')
            kept = f'It still opens at step {previous}.' if previous is not None else 'It keeps its unnumbered place.'
            return f"{verdict['note']} {kept}"
        return self.decide(s, entry, f'Step {step} requested for the {piece}.', after=tell)

    def set_pull(self, direction, why=None):
        s = self.need_session()
        d, source = self.direction(direction)
        aside = [x['id'] for x in s.fold()[0][s.current]['pieces']]
        entry = s.record(part=s.current, kind='pull', dir=d, **{'from': source}, why=why)
        answer = self.decide(s, entry, f'Pull for {s.current} set to {dir_words(d)}, recorded as {entry["id"]}.')
        if aside:
            answer['set_aside'] = aside
            answer['say'] += f" {plural(len(aside), 'decision')} made under the old pull set aside; undo {entry['id']} to bring them back."
        return answer

    def caught(self, lump=None):
        s = self.need_session()
        if s.current in s.running:
            return self.checking_reply(s, s.current, s.running[s.current])
        if s.current not in s.built and not s.fold()[0][s.current]['pull']:
            return self.draft_reply(s, s.current)
        s, b = self.need_build()
        lumps = b['lumps']
        if lump is not None and lump not in lumps:
            raise Refusal(f'There is no caught lump called "{lump}" on {s.current}.', 'Caught now: ' + (', '.join(lumps) or 'nothing') + '.')
        names = [lump] if lump else list(lumps)
        status = self.wait_ways(s, b)
        rows = []
        for k in names:
            c = lumps[k]
            ways = [dict(way=i, kind=w.get('kind'), dir=r(w['dir'], 4), goes=dir_words(w['dir']),
                         **{f: (vol(w[f]) if f == 'frees_mm3' else w[f]) for f in ('step_mm', 'leaves_with', 'frees_mm3', 'whole') if f in w})
                    for i, w in enumerate([w for w in (c.get('ways') or []) if w.get('dir')], 1)]
            rows.append(dict(name=k, mm3=vol(c['mm3']), at=r(c['point'], 2), score=c.get('score') or PENDING,
                             note=c.get('note', ''), ways=ways))
        # the hardest first: the lowest demolding score leads; lumps still being scored come last
        rows.sort(key=lambda c: (c['score'].get('value') is None, c['score'].get('value') or 0))
        lead = score_words(rows[0]['name'], rows[0]['score']) + ' ' if rows else ''
        if not names:
            say = f'Nothing is caught on {s.current}.'
        elif lump:
            c = rows[0]
            if c['ways']:
                w = c['ways'][0]
                say = (lead + f"{lump} is {c['mm3']} mm³. Best proved way out: {w['kind']} {w['goes']}"
                       + (f", step {w['step_mm']} mm" if w.get('step_mm') else '') + (', frees all of it.' if w.get('whole') else '.')
                       + (f" {plural(len(c['ways']) - 1, 'other way')} listed." if len(c['ways']) > 1 else ''))
            else:
                say = (lead + f"{lump} is {c['mm3']} mm³ with no proved way out. {c['note']}").strip()
        else:
            free = sum(1 for c in rows if c['ways'])
            say = lead + f"{self.caught_words(b)[:-1]} on {s.current}. {free} of {len(rows)} have a proved way out."
        if status != 'complete':
            say = 'The ways out are not all known yet. Only the proved ways are listed.'
        return self.answer(say, part=s.current, pull=r(b['entry']['pull'], 4), lumps=rows, ways_status=status,
                           **({'score': b['entry']['score']} if b['entry'].get('score') else {}))

    def free_lump(self, lump, piece=None, direction=None, way=None, step_mm=None, step=None, cut=None, why=None):
        s, b = self.need_build()
        if lump not in b['lumps']:
            raise Refusal(f'There is no caught lump called "{lump}" on {s.current}.', 'Caught now: ' + (', '.join(b['lumps']) or 'nothing') + '.')
        if way is not None:                           # the engineer picked one of the ways caught listed
            status = self.wait_ways(s, b)
            ways = [w for w in (b['lumps'][lump].get('ways') or []) if w.get('dir')]
            if status != 'complete' and type(way) is int and way > len(ways):
                raise Refusal(f'Way {way} for {lump} is not known yet.', 'Call caught for the proved ways, or give a piece and direction.')
            if isinstance(way, bool) or not isinstance(way, int) or not 1 <= way <= len(ways):
                raise Refusal(f"{lump} has {plural(len(ways), 'proved way')} out, so way must be "
                              + (f"1 to {len(ways)}." if ways else 'left out.'), 'Call caught to see them, or give a piece and a direction.')
            w = ways[way - 1]
            if piece is not None and piece != w.get('kind'):
                raise Refusal(f"Way {way} for {lump} is a {w.get('kind')}, not a {piece}.", 'Leave piece out, or pick another way.')
            if direction is not None:
                raise Refusal('Give either way or direction, not both.')
            piece, direction = w.get('kind'), list(w['dir'])
            if piece == 'lifter' and step_mm is None and w.get('step_mm'):
                step_mm = w['step_mm']
        if piece not in ('slider', 'lifter'):
            raise Refusal('piece must be "slider" or "lifter".', 'For an ejector pin use add_pin.')
        if direction is None:
            raise Refusal('Which way should it go?', 'Give a direction, or way: 1, 2 or 3 from the caught list.')
        if step_mm is not None and (piece != 'lifter' or not finite(step_mm) or step_mm <= 0):
            raise Refusal('step_mm is for a lifter and is a number above zero.')
        d, source = self.direction(direction)
        if way is not None:
            source = f'way {way}'
        step, cut = self.check_step(step), self.check_cut(cut)
        entry = s.record(part=s.current, kind=piece, under=self.pull_of(s)['id'], lump=lump, at=r(b['lumps'][lump]['point'], 4),
                         dir=d, step_mm=step_mm, step=step, cut=cut, **{'from': source}, why=why)
        return self.decide(s, entry, f"{piece.capitalize()} from {lump} going {way_words(d, source, self.pull_of(s)['dir'])}, "
                                     f"recorded as {entry['id']}.")

    def add_pin(self, point, direction, diameter_mm=None, why=None, step=None):
        s = self.need_session()
        pull = self.pull_of(s)
        if not (finite(diameter_mm) and diameter_mm > 0):
            raise Refusal('A pin needs a diameter: diameter_mm, a number above zero.', 'Ask the engineer how big the pin is.')
        at = self.point(point)
        d, source = self.direction(direction)
        entry = s.record(part=s.current, kind='ejector', under=pull['id'], at=r(at, 4), dir=d, diameter_mm=diameter_mm,
                         step=self.check_step(step), **{'from': source}, why=why)
        return self.decide(s, entry, f"Ejector pin at {r(at, 1)} pushing {way_words(d, source, pull['dir'])}, recorded as {entry['id']}.")

    def add_slider(self, faces, direction, step=None, cut=None, why=None):
        """A slider the engineer chooses for faces of the part, not for a caught lump: it forms those faces and leaves
        along the direction, so they need no draft."""
        s, b = self.need_build(checking_ok=True)
        pull = self.pull_of(s)
        chosen = self.chosen_faces(s, faces)
        d, source = self.face_direction(s, chosen, direction)
        step, cut = self.check_step(step), self.check_cut(cut)
        goes = way_words(d, source, pull['dir'])
        if source == 'numbers':                    # numbers that are the faces' own normal read as that
            try:
                if dot(self.face_direction(s, chosen, 'face')[0], d) > 0.99985:
                    goes = SOURCE_WORDS['face']
            except Refusal:
                pass
        entry = s.record(part=s.current, kind='slider', under=pull['id'], faces=chosen, dir=r(d, 6), step=step, cut=cut,
                         **{'from': source}, why=why)
        self.spoken[entry['id']] = goes
        return self.decide(s, entry, f"Slider on {face_words(chosen)} going {goes}, recorded as {entry['id']}.")

    def add_core_pin(self, bore=None, at=None, diameter_mm=None, direction=None, step=None, why=None):
        """A core pin the engineer places: filling a bore exactly, or round, diameter_mm across, on an axis through `at`."""
        s, b = self.need_build(checking_ok=True)
        pull = self.pull_of(s)
        if (bore is None) == (at is None):
            raise Refusal('Give one of bore (the hole the pin fills) or at with diameter_mm.')
        if direction is None:
            raise Refusal('Which way does the pin leave?', 'Give a direction: numbers, "hole" (along the bore, on the pull side), '
                          '"-hole", or "pull".')
        fields = {}
        if bore is not None:
            face = self.chosen_faces(s, bore)[:1]
            if not isinstance(face[0], int):
                raise Refusal('The bore must be a face the engine knows, by number.', 'Call faces, or click the wall of the hole.')
            row = self.face_table(s)[face[0]]
            fields['faces'] = face
            word = direction.strip().lower() if isinstance(direction, str) else None
            if word in ('hole', '-hole', '+hole'):
                if not row.get('axis'):
                    raise Refusal(f"Face {face[0]} is {row['kind']}, not a round bore, so it has no axis.", 'Give the direction as numbers.')
                a = unit(row['axis'])
                a = a if dot(a, pull['dir']) >= 0 else [-c for c in a]
                d, source = ([-c for c in a] if word.startswith('-') else a), word
            else:
                d, source = self.direction(direction)
            lead = f"Core pin filling face {face[0]}, leaving {way_words(d, source, pull['dir'])}, recorded as"
        else:
            if not (finite(diameter_mm) and diameter_mm > 0):
                raise Refusal('A pin placed by a point needs diameter_mm, a number above zero.', 'Ask the engineer how big it is.')
            fields['at'], fields['diameter_mm'] = r(self.point(at), 4), diameter_mm
            d, source = self.direction(direction)
            lead = f"Core pin {diameter_mm} mm at {r(fields['at'], 1)}, leaving {way_words(d, source, pull['dir'])}, recorded as"
        entry = s.record(part=s.current, kind='pin', under=pull['id'], dir=r(d, 6), step=self.check_step(step),
                         **fields, **{'from': source}, why=why)
        return self.decide(s, entry, f"{lead} {entry['id']}.")

    def faces(self, facing=None, min_area=None, limit=40):
        """The current part's faces, for choosing a chosen slider or a pin by number."""
        s = self.need_session()
        rows = self.face_table(s)
        if not rows:
            raise Refusal('The engine gave no face list for this file.', 'Ask the engineer to click the faces instead.')
        if min_area is not None and not finite(min_area):
            raise Refusal('min_area is a number of square millimetres.', 'Send min_area as a number, such as 100, or leave it out.')
        if limit is not None and not finite(limit):
            raise Refusal('limit is how many faces to list, a whole number from 1 to 200.', 'Send limit as a number, such as 40, or leave it out.')
        want = None
        if facing is not None:
            want = self.direction(facing)[0]
        pick = []
        for f in rows:
            if min_area is not None and f['area'] < float(min_area):
                continue
            if want is not None and not (f['normal'] and dot(f['normal'], want) >= math.cos(math.radians(30))):
                continue
            row = dict(face=f['face'], kind=f['kind'], area_mm2=round(f['area'], 1),
                       looks=dir_words(f['normal']) if f['normal'] else 'all round', normal=r(f['normal'], 3) if f['normal'] else None,
                       centre=r(f['centre'], 1) if f['centre'] else None, outermost=f['outermost'], open_ahead=f['open_ahead'])
            if f.get('radius'):
                row.update(radius=r(f['radius'], 2), axis=dir_words(f['axis']) if f.get('axis') else None)
            pick.append(row)
        total = len(pick)
        limit = max(1, min(int(limit or 40), 200))
        if total > limit:
            pick = sorted(sorted(pick, key=lambda x: -x['area_mm2'])[:limit], key=lambda x: x['face'])
        outer = [x['face'] for x in pick if x['kind'] == 'plane' and (x['open_ahead'] or 0) >= 0.9 and x['area_mm2'] >= 0.02 * max(y['area_mm2'] for y in pick)]
        say = (f"{s.current}: {plural(total, 'face')}" + (f' looking {dir_words(want)}' if want is not None else '')
               + (f" of at least {min_area} mm²" if min_area is not None else '') + '.'
               + (f" Showing the {limit} largest." if total > limit else '')
               + (f" Large flat faces with at least 90% of them open ahead (outer walls, top, bottom): {', '.join(map(str, outer))}." if outer else ''))
        return self.answer(say, part=s.current, faces=pick, shown=len(pick), of=total)

    def guess(self, why=None):
        s = self.need_session()
        state = s.fold()[0][s.current]
        pull = self.pull_of(s)
        if state['guess']:
            raise Refusal(f"A guess is already shown on {s.current} ({state['guess']['id']}).",
                          'Use keep to make its pieces decisions, or undo it.')
        entry = s.record(part=s.current, kind='guess', under=pull['id'], why=why)

        def tell(b, out, say):
            guessed = [p for p in b['entry']['pieces'] if p.get('by') == 'guess']
            out['guessed'] = [dict(name=p['name'], role=p['role'], goes=dir_words(p['moves'][0]['dir']),
                                   as_decision=p.get('as_decision')) for p in guessed]
            return (f"The engine proposes {plural(len(guessed), 'piece')}"
                    + (': ' + ', '.join(f"{p['name']} {dir_words(p['moves'][0]['dir'])}" for p in guessed[:6]) if guessed else '')
                    + f". {self.took(b)} {self.caught_words(b)} Say keep to make them decisions, or undo to take the guess back.")
        return self.decide(s, entry, 'Guess recorded.', after=tell)

    def keep(self, pieces='all', why=None):
        s = self.need_session()
        guessed_names = set()
        if s.current in s.built:
            guessed_names = {p['name'] for p in s.built[s.current]['entry']['pieces'] if p.get('by') == 'guess'}
        if pieces not in ('all', ['all'], None) and not (isinstance(pieces, str) and pieces in guessed_names):
            numbers = self.draft_numbers(s.drafts.get(s.current), pieces)
            if numbers:
                return self.keep_draft(s, numbers, why)
        s, b = self.need_build()
        guessed = {p['name']: p for p in b['entry']['pieces'] if p.get('by') == 'guess'}
        if not guessed:
            raise Refusal(f'No guessed pieces are shown on {s.current}.', 'Call guess first to see what the engine would do.')
        names = list(guessed) if pieces in ('all', ['all'], None) else ([pieces] if isinstance(pieces, str) else list(pieces))
        unknown = [n for n in names if n not in guessed]
        if unknown:
            raise Refusal(f"Not a guessed piece: {', '.join(unknown)}.", 'Guessed now: ' + ', '.join(guessed) + '.')
        missing = [n for n in names if not ((guessed[n].get('as_decision') or {}).get('at') or (guessed[n].get('as_decision') or {}).get('faces'))]
        if missing:
            raise Refusal(f"The engine gave no decision for {', '.join(missing)}, so it cannot be kept.",
                          'Make the piece yourself with free_lump, using the direction it moves.')
        items = [dict(guessed[n]['as_decision'], piece=n) for n in names]
        entry = s.record(part=s.current, kind='keep', under=self.pull_of(s)['id'], items=items, why=why)
        return self.decide(s, entry, f"Keeping {plural(len(items), 'guessed piece')} as decisions ({entry['id']}).")

    def undo(self, decision=None):
        s = self.need_session()
        _, status = s.fold()
        by_id = {d['id']: d for d in s.log}
        if decision is None:
            target = next((d for d in reversed(s.log) if d['kind'] != 'undo' and not status[d['id']].startswith('undone')), None)
            if not target:
                raise Refusal('There is nothing to undo.', 'Nothing has been decided yet; set a pull or add a piece first.')
        else:
            target = by_id.get(decision)
            if not target:
                raise Refusal(f'There is no decision called "{decision}".', 'Call decisions to see the list.')
            if status[target['id']].startswith('undone'):
                raise Refusal(f"{decision} is already {status[target['id']]}.", f"To bring it back, undo {status[target['id']].split()[-1]}.")
        root, links, seen = target, 1, {target['id']}
        while root['kind'] == 'undo':              # open_file refuses loops; this walk also stops on one
            nxt = by_id.get(root.get('undoes'))
            if nxt is None or nxt['id'] in seen:
                raise Refusal(f"{target['id']} is part of a chain of undos that never reaches a decision, so it cannot be undone.",
                              'Undo a pull or a piece instead, or open the STEP file again to start a clean list.')
            seen.add(nxt['id'])
            root, links = nxt, links + 1
        entry = s.record(part=root['part'], kind='undo', undoes=target['id'])
        if s.current != root['part']:
            s.current = root['part']
        lead = f"{'Undone' if links % 2 else 'Brought back'} {root['id']}: {s.words(root)}."
        if not s.fold()[0][root['part']]['pull']:
            s.built.pop(root['part'], None)
            s.unfinished.pop(root['part'], None)
            s.stop(root['part'])
            say = f'{lead} {root["part"]} has no pull now, so nothing is built.'
            self.publish(s, say)
            answer = self.answer(say, decision=entry['id'])
        else:
            answer = self.decide(s, entry, lead)
        state = s.fold()[0][root['part']]
        answer['in_force'] = [d['id'] for d in [state['pull'], state['guess']] + state['pieces'] if d]
        return answer

    def decisions(self):
        s = self.need_session()
        _, status = s.fold()
        rows = []
        for d in s.log:
            row = dict(id=d['id'], decision=s.words(d), now=status[d['id']])
            for k in ('why', 'result'):
                if d.get(k):
                    row[k] = d[k]
            rows.append(row)
        live = sum(1 for d in s.log if d['kind'] != 'undo' and status[d['id']] == 'in force')
        built = s.built.get(s.current)
        order = order_of(built['entry']['pieces']) if built else {}
        say = f"{plural(len(s.log), 'entry', 'entries')} in the list, {plural(live, 'decision')} in force."
        if order:
            say += f" {s.current} opens in this order: {order['order_words'][len('Opens: '):]}"
        checking = {name: checking_status(rec) for name, rec in s.running.items()}
        for name, status in checking.items():
            say += f" {name} is still being checked: {status['words']}."
        return self.answer(say, decisions=rows, current=s.current, session=str(s.folder / 'session.json'), **order,
                           orders={name: order_of(x['entry']['pieces']) for name, x in s.built.items()},
                           **({'checking': checking} if checking else {}))

    # ---- the window

    def view(self, opening=None, look_from=None, section=None, section_through=None, highlight=None, show=None, hide=None,
             section_turn=None, section_push=None, section_flip=None, show_way=None, ways=None, issues=None, labels=None,
             section_on=None, section_depth=None):
        with self.lock:
            s = self.need_session()
        if not self.bridge.connected():
            raise Refusal(NO_WINDOW, NO_WINDOW_DO)
        args = {}

        def lump_name(n):                  # "issue 2" is caught-2, wherever view takes a name
            m = re.fullmatch(r'\s*issue\s*#?\s*(\d+)\s*', n, re.I) if isinstance(n, str) else None
            return f'caught-{m.group(1)}' if m else n
        for key, names in (('show', show), ('hide', hide)):
            if names is not None:
                names = [names] if isinstance(names, str) else names
                if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                    raise Refusal(f'{key} is a name, a list of names, or "all".')
                args[key] = [lump_name(n) for n in names]
        for key, on in (('ways', ways), ('issues', issues), ('labels', labels)):
            if on is not None:
                if not isinstance(on, bool):
                    raise Refusal(f'{key} is true or false.')
                args[key] = on
        if show_way is not None:
            if isinstance(show_way, str) and show_way.strip().lower() == 'off':
                args['show_way'] = None
            elif isinstance(show_way, dict) and isinstance(show_way.get('issue', show_way.get('lump')), (str, int)) \
                    and not isinstance(show_way.get('issue', show_way.get('lump')), bool):
                who = show_way.get('issue', show_way.get('lump'))
                way = show_way.get('way', 1)
                if isinstance(way, bool) or not isinstance(way, int) or way < 1:
                    raise Refusal('show_way.way is a way number: 1, 2 or 3.')
                args['show_way'] = dict(issue=who if isinstance(who, int) else lump_name(who), way=way, hold=bool(show_way.get('hold', False)))
            else:
                raise Refusal('show_way is {"issue": 2, "way": 1} (add "hold": true to keep it playing), or "off".')
        if opening is not None:
            if isinstance(opening, bool) or not (isinstance(opening, str) or (isinstance(opening, (int, float)) and 0 <= opening <= 1)):
                raise Refusal('opening is a number from 0 (closed) to 1 (fully open), or the name of a piece.')
            args['opening'] = opening
        if look_from is not None:
            args['look_from'] = look_from if look_from in ('home', 'fit') else self.direction(look_from)[0]
        if section is not None and section_on is not None:
            raise Refusal('Give section or section_on, not both.', 'section_on lays the cut on a face; section gives it a direction.')
        if section is not None:
            word = section.strip().lower() if isinstance(section, str) else None
            if word == 'off':
                args['section'] = None
            elif word in ('across', '+across', '-across', 'face', '+face', '-face'):
                # kept as words: the window takes "across" as across the pull, and "face" as parallel to the last click
                args['section'] = dict(normal=word, point=self.point(lump_name(section_through)) if section_through is not None else None)
            else:
                args['section'] = dict(normal=self.direction(section)[0],
                                       point=self.point(lump_name(section_through)) if section_through is not None else None)
        if section_on is not None:
            # the cut lies on a face, the way he cuts by hand: the face clicked last, or a body's face nearest a point
            if isinstance(section_on, str) and section_on.strip().lower() == 'clicked':
                args['section'] = dict(face='clicked')
            elif isinstance(section_on, dict) and isinstance(section_on.get('name'), str) and section_on.get('near') is not None:
                args['section'] = dict(face=dict(name=lump_name(section_on['name']), near=self.point(lump_name(section_on['near']))))
            else:
                raise Refusal('section_on is "clicked", or {"name": a body, "near": a point}.',
                              'For example {"name": "slider-1", "near": [10, 0, 5]}; near may also be "clicked" or a caught lump name.')
        if section_turn is not None or section_push is not None or section_flip is not None or section_depth is not None:
            sec = args.get('section') or {}
            if section_depth is not None:
                if not finite(section_depth):
                    raise Refusal('section_depth is a number of millimetres: how far the cut is from where it was laid (into the material for a face cut).')
                sec['depth'] = float(section_depth)
            if section_turn is not None:
                if not (isinstance(section_turn, list) and len(section_turn) == 2 and all(finite(x) for x in section_turn)):
                    raise Refusal('section_turn is two numbers in degrees: [about the screen\'s right axis, about its up axis].')
                sec['turn'] = [float(x) for x in section_turn]
            if section_push is not None:
                if not finite(section_push):
                    raise Refusal('section_push is a number of millimetres added to section_depth: into the material for a face cut, along the normal for the others.')
                sec['push'] = float(section_push)
            if section_flip is not None:
                if not isinstance(section_flip, bool):
                    raise Refusal('section_flip is true or false.')
                sec['flip'] = section_flip
            args['section'] = sec
        if highlight is not None:
            args['highlight'] = None if str(highlight).lower() == 'none' else lump_name(highlight)
        st = self.bridge.call('view', args)
        if st.get('error'):
            raise Refusal(st['error'], st.get('do', ''))
        shown = next((p for p in st.get('parts', []) if p.get('name') == st.get('part')), {})
        out = dict(part=st.get('part'), opening=st.get('opening'), steps=st.get('steps'), look_from=st['view']['from'],
                   pieces=[dict(name=q['name'], out=q.get('out'), offset=q.get('offset')) for q in shown.get('pieces', [])],
                   section=st.get('section'), highlighted=st.get('highlighted'), hidden=st.get('hidden', []),
                   switches=st.get('switches'), showing_way=st.get('show_way'))
        say = st.get('text') or f"Timeline at {r(st.get('opening', 0), 2)}."
        with self.lock:
            if self.session is not s:
                raise Refusal('Another file was opened while the window was asked.', 'Ask again about the file open now.')
            return self.answer(say + self.still_checking(s) + self.stopped_note(s) + self.draft_note(s), **out, **self.checking_fields(s))

    @staticmethod
    def stopped_note(s):
        """Words added to view's answer when the current part's build stopped at the ceiling and its last proved pieces
        are drawn: the window's words then speak of the opening, so the stop is said here, as switch_part says it."""
        u = s.unfinished.get(s.current)
        return f" {s.current} has no proved build: {u['words']}; nothing is shown as caught." if u and u.get('proved') else ''

    @staticmethod
    def still_checking(s):
        """Words added to an answer about the window while the current part's exact build is still going on."""
        rec = s.running.get(s.current)
        return f" {s.current} is still being checked: {checking_status(rec)['words']}; nothing is shown as caught yet." if rec else ''

    @staticmethod
    def checking_fields(s):
        rec = s.running.get(s.current)
        return dict(build_status='checking', checking=checking_status(rec)) if rec else {}

    def clicked(self):
        with self.lock:
            s = self.need_session()
        click = self.bridge.call('clicked')
        with self.lock:
            if self.session is not s:
                raise Refusal('Another file was opened while the window was asked.', 'Ask again about the file open now.')
            if not click:
                return self.answer('Nothing has been clicked yet.', clicked=None)
            out = dict(part=click.get('part'), kind=click.get('kind'), name=click.get('name'), point=r(click['point'], 3),
                       normal=r(click['normal'], 4), facing=dir_words(click['normal']), on_cut=click.get('onCut', False))
            if click.get('kind') == 'part':
                number = self.face_of_tri(s, click.get('part'), click.get('tri'))
                if number is not None:
                    out['face_number'] = number
                marks = [self.face_of_tri(s, click.get('part'), m.get('tri')) for m in click.get('marks') or []]
                out['marked'] = [m for m in marks if m is not None]
                face = self.face_at(s, click)
                words = 'a face'
                if face:
                    out['face'] = {k: (r(v, 3) if isinstance(v, (list, float)) else v) for k, v in face.items()}
                    if face['kind'] == 'plane':
                        words = 'a flat face'
                    elif face['kind'] in ('cylinder', 'cone'):
                        words = f"a round face, radius {r(face.get('radius', 0), 2)} mm, axis {dir_words(face['axis'])}"
                say = (f"You clicked {words}" + (f" (face {number})" if number is not None else '') + f" of {click.get('part')}, "
                       f"facing {out['facing']}, at {r(click['point'], 1)}."
                       + (f" Marked: faces {', '.join(map(str, out['marked']))}." if len(out['marked']) > 1 else ''))
            elif click.get('kind') == 'caught':
                say = f"You clicked {click.get('name')}, a caught lump."
            else:
                say = f"You clicked {click.get('name')}, at {r(click['point'], 1)}."
            return self.answer(say, **out)

    def picture(self):
        with self.lock:
            s = self.need_session()
        data = self.bridge.call('picture', wait=20)
        if not (isinstance(data, str) and data.startswith('data:image/jpeg;base64,')):
            raise Refusal('The window did not return a picture.', 'Make sure the window is showing, then ask again.')
        with self.lock:                          # one picture numbered and written at a time
            if self.session is not s:
                raise Refusal('Another file was opened while the window was asked.', 'Ask again about the file open now.')
            (s.folder / 'pictures').mkdir(exist_ok=True)
            path = s.folder / 'pictures' / f"picture-{len(list((s.folder / 'pictures').glob('*.jpg'))) + 1}.jpg"
            raw = data.split(',', 1)[1]
            path.write_bytes(base64.b64decode(raw))
            return self.answer(f'Picture taken and saved as {path.name}.' + self.still_checking(s) + self.draft_note(s), file=str(path), image=raw,
                               kb=round(len(raw) * 3 / 4 / 1024), **self.checking_fields(s))

    def comment(self, text, who=None):
        """A tester's comment, saved as feedback/C-NNN.md beside the prometheus folder, with a picture of the window
        (C-NNN.jpg) when one is connected. Nothing is sent anywhere: the tester sends the folder by hand."""
        if not isinstance(text, str) or not text.strip():
            raise Refusal('The comment is empty.', 'Send text: the comment in your own words, what you did and what you saw.')
        text = text.strip().replace('\r\n', '\n').replace('\r', '\n')
        if len(text) > COMMENT_MOST:
            raise Refusal(f'The comment is {len(text):,} characters long; one comment holds at most {COMMENT_MOST:,}.',
                          'Split it into two comments, one thing each, or shorten it.')
        if who is not None and not isinstance(who, str):
            raise Refusal('who is a name in words.', 'Send who as the name the person typed, or leave it out.')
        who = ' '.join((who or '').split())
        if len(who) > 80:
            raise Refusal(f'The name is {len(who)} characters long; at most 80.', 'Send a shorter name, or leave who out.')
        for words in (text, who):                # half of a letter pair cannot be written to the note: refused before anything is
            try:
                words.encode('utf-8')
            except UnicodeEncodeError:
                raise Refusal('The comment holds a broken letter (half of a letter pair), so it cannot be saved.',
                              'Send it again with that letter or emoji typed again.') from None
        screen, picture, why_none = None, None, 'no window is connected'
        if self.bridge.connected():
            try:
                screen = self.bridge.call('state', wait=8)
            except Refusal:
                screen = None
            try:
                data = self.bridge.call('picture', wait=20)
                if isinstance(data, str) and data.startswith('data:image/jpeg;base64,'):
                    picture = base64.b64decode(data.split(',', 1)[1])
                else:
                    why_none = 'the window did not return one'
            except Refusal:
                why_none = 'the window did not return one in time'
            except ValueError:
                why_none = 'the window returned a broken one'
        with self.comment_lock:
            folder = self.feedback
            body = None
            try:
                folder.mkdir(parents=True, exist_ok=True)
                number, note, jpg = self.next_comment(folder)
                body = self.comment_note(number, text, who, screen, jpg.name if picture else None, why_none)
                if picture:
                    jpg.write_bytes(picture)
                temp = folder / (note.name + '.new')
                temp.write_text(body, encoding='utf-8')
                temp.replace(note)
                (folder / '.last-number').write_text(str(number), encoding='utf-8')
            except OSError:
                if body is not None:               # nothing half saved: no picture without its note
                    for f in (jpg, folder / (note.name + '.new')):
                        try:
                            if f.exists() and not note.exists():
                                f.unlink()
                        except OSError:
                            pass
                raise Refusal('The comment was not saved: the feedback folder could not be written.',
                              'Free some disk space, or put the Prometheus folder somewhere you can write to (your Documents '
                              'folder, for example), then save again. Your words are not lost: they are still in the chat.')
        say = f'Comment {number} saved with a picture.' if picture else f'Comment {number} saved, without a picture: {why_none}.'
        return self.answer(say, number=number, file=note.name, picture=jpg.name if picture else None, folder=folder.name)

    @staticmethod
    def next_comment(folder):
        """The next free number: above every C-NNN file there and above the last number given, so none is reused."""
        taken = [int(m.group(1)) for f in folder.iterdir() if (m := re.fullmatch(r'C-(\d+)\.(md|jpg)', f.name, re.I))]
        try:
            taken.append(int((folder / '.last-number').read_text(encoding='utf-8').strip()))
        except (OSError, ValueError):
            pass
        number = max(taken, default=0) + 1
        while (folder / f'C-{number:03d}.md').exists() or (folder / f'C-{number:03d}.jpg').exists():
            number += 1
        return number, folder / f'C-{number:03d}.md', folder / f'C-{number:03d}.jpg'

    def comment_note(self, number, text, who, screen, picture, why_none):
        s = self.session
        lines = [f'# C-{number:03d}', '', f"- **When:** {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
        if who:
            lines.append(f'- **Who:** {who}')
        # the person's words exactly as typed, every line indented four spaces: a block that cannot pass for the note's
        # own headings or lines (take the four spaces off and it is their text, character for character)
        quoted = ['    ' + line for line in text.split('\n')]
        lines += [f"- **Picture:** {picture or 'none, ' + why_none}", '', '## Comment', '',
                  '(exactly as typed; each line indented by four spaces)', ''] + quoted + ['', '## On screen when it was made', '']
        on = []
        if s:
            on.append(('STEP file', s.file.name))
        part = (screen or {}).get('part') or (s.current if s else None)
        if part:
            pull = None
            if s and part in {p['name'] for p in s.parts}:
                try:
                    pull = (s.fold()[0].get(part) or {}).get('pull')
                except Exception:             # a build changing the list right now: the pull is left out
                    pull = None
            on.append(('Part', part + (f", pull {dir_words(pull['dir'])}" if pull and pull.get('dir') else ', no pull yet')))
        if screen:
            window = screen.get('window') == 'native' and 'the app window' or 'the browser window'
            on.append(('Timeline', timeline_words(screen)))
            sw = screen.get('switches') or {}
            if sw:
                on.append(('Switches', ', '.join(f"{w} {'on' if sw.get(k) else 'off'}" for k, w in
                                                 (('labels', 'Labels'), ('issues', 'Issues'), ('ways', 'Ways'), ('all_parts', 'All parts')) if k in sw)))
            cut = screen.get('section') or {}
            on.append(('Cut', ('on, ' + private(str(cut.get('words') or 'laid by hand'))) if cut.get('on') else
                       'choosing a face' if cut.get('picking') else 'off'))
            on.append(('Picked out', private(str(screen.get('highlighted'))) if screen.get('highlighted') else 'nothing'))
            hidden = [private(str(h)).split('/')[-1] for h in screen.get('hidden') or []]
            if hidden:
                on.append(('Hidden', ', '.join(hidden)))
            if screen.get('show_way'):
                on.append(('Way being shown', private(json.dumps(screen['show_way']))))
            on.append(('Window', window))
        else:
            on.append(('Window', 'none connected, so nothing more of the screen is known'))
        said = (screen or {}).get('text') or (getattr(s, 'said', '') if s else '')
        on.append(('The app last said', private(said) if said else 'nothing yet'))
        on.append(('Build', build_words()))
        lines += [f'- **{k}:** {private(v)}' for k, v in on]
        return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- the tool list, as MCP sends it

WORDS = ['view', 'face', 'hole', 'pull', '-view', '-face', '-hole', '-pull']
XYZ = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}
DIRECTION_TEXT = ('[x, y, z] in the file\'s own axes (any length), or "view" (from the part toward the eye, as the window is turned now), '
                  '"face" (straight out of the face last clicked), "hole" (along the round hole or boss last clicked, toward the eye), '
                  '"pull" (the current part\'s pull). Put "-" in front of a word to reverse it.')
DIRECTION = {'description': 'A direction: ' + DIRECTION_TEXT, 'anyOf': [XYZ, {'type': 'string', 'enum': WORDS}]}
POINT = {'description': 'A point: [x, y, z] in mm in the file\'s axes, "clicked" (where the engineer last clicked), or a caught lump\'s name.',
         'anyOf': [XYZ, {'type': 'string'}]}
WHY = {'type': 'string', 'description': "The engineer's reason, in their words. Kept in the list of decisions."}
STEP = {'type': 'integer', 'minimum': 1, 'description': 'Optional order: pieces with a step leave after unnumbered sliders and pins, lower '
                                                        'steps first; pieces with the same step move together. Only as the engineer says.'}
CUT = {'type': 'array', 'description': 'Optional: planes that keep only the steel on the side each normal points to, e.g. to give a '
                                       'segment parallel sides or split one round face between sliders.',
       'items': {'type': 'object', 'properties': {'at': XYZ, 'normal': XYZ}, 'required': ['at', 'normal']}}


def tool(name, description, properties=None, required=()):
    return dict(name=name, description=description,
                inputSchema=dict(type='object', properties=properties or {}, required=list(required), additionalProperties=False))


TOOLS = [
    tool('set_step', 'Set the opening step of a mold half and prove the order.',
         {'piece': {'type': 'string', 'enum': ['cavity', 'core']}, 'step': {'type': 'integer', 'minimum': 0},
          'why': WHY}, ['piece', 'step']),
    tool('open_file', 'Open a STEP file and list its parts, or open a session.json saved earlier to replay its decisions. Starts a new session.',
         {'path': {'type': 'string', 'description': 'Full path of a .step/.stp file, or of a saved session.json.'},
          'names': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Optional names for the parts, in file order, if the engineer gave some.'}},
         ['path']),
    tool('look', 'The part card and four numbered pictures of a part, drawn without the window: what the part is and its size, '
                 'the pulls the quick mold ranked best first with what each catches, and every caught lump of its draft with its '
                 'number, name, size and proposed slider or lifter. The balloon numbers are the same in the card, the pictures and '
                 'the window. pictures are PNG files to read. The draft is a quick voxel estimate: nothing in it is proved and '
                 'nothing is recorded. status says whether it is still a draft, checked (the exact engine has built its pull: '
                 'caught then says what is proved) or stale (another pull is in force).',
         {'part': {'type': 'string', 'description': 'Optional: a part name, as open_file listed it. Default: the current part.'}}),
    tool('try', 'What a pull, or one slider or lifter for one draft lump, would catch and free, from the quick mold in about a '
                'second. Records nothing and changes nothing on screen: use it to weigh options before proposing them. Approximate; '
                'only set_pull, free_lump and keep build and prove. Give pull, or lump with piece and direction, or action.',
         {'pull': {'description': 'A pull to try: ' + DIRECTION_TEXT, 'anyOf': [XYZ, {'type': 'string'}]},
          'lump': {'description': 'A draft lump to free: its number from the card (or its name, when only one lump has it).',
                   'anyOf': [{'type': 'integer'}, {'type': 'string'}]},
          'piece': {'type': 'string', 'enum': ['slider', 'lifter'], 'description': 'With lump: the piece to try.'},
          'direction': {'description': 'With lump: where the slider goes, or the lifter\'s short step. ' + DIRECTION_TEXT,
                        'anyOf': [XYZ, {'type': 'string'}]},
          'action': {'type': 'object', 'description': 'The same as lump, piece and direction in one: {"kind": "slider" or "lifter", '
                                                      '"lump": a draft lump number, "dir": a direction}.',
                     'properties': {'kind': {'type': 'string', 'enum': ['slider', 'lifter']},
                                    'lump': {'anyOf': [{'type': 'integer'}, {'type': 'string'}]},
                                    'dir': {'anyOf': [XYZ, {'type': 'string'}]}}}}),
    tool('switch_part', 'Make another part of the file the current one. Every other tool works on the current part.',
         {'part': {'type': 'string', 'description': 'The part name, as open_file listed it.'}}, ['part']),
    tool('set_pull', 'Record the way the current part pulls (the way the cavity half leaves) and build the two halves. Says what is caught. '
                     'Only with a direction the engineer chose. Piece decisions made under the old pull are set aside.',
         {'direction': DIRECTION, 'why': WHY}, ['direction']),
    tool('caught', 'What steel is caught on the current part, hardest first: each lump with its demolding score (0-100 with its band, '
                   'plain, moderate, hard or revise, and the measured facts it is made from), its size, a point inside it, the engine\'s '
                   'note, and the ways out the engine has proved (best first). The score is a measure, not a choice: say it, then ask.',
         {'lump': {'type': 'string', 'description': 'Optional: one lump name, to ask about that lump only.'}}),
    tool('wait_build', 'Wait for the current part\'s exact build when a tool said it is still checking (a big part can need longer than '
                       f'the {BUDGET:g} s a tool waits; the build goes on in the background for up to {CEILING:g} s). Returns the result as '
                       'the tool that started it would have told it (what is caught, what was made), or where it stands if it is still '
                       'going. Nothing is shown as caught before the exact build is done.',
         {'seconds': {'type': 'number', 'minimum': 0, 'description': f'Optional: the most seconds to wait (default and most {CEILING:g}).'}}),
    tool('free_lump', 'Record the engineer\'s decision to make a slider or a lifter from a caught lump, and build. A slider leaves in one '
                      'straight move along the direction. A lifter takes a short step along the direction, then leaves along the pull. '
                      'Says whether the piece was made, how much it freed, what is left, and what stopped it.',
         {'lump': {'type': 'string', 'description': 'The lump name, as caught listed it.'},
          'piece': {'type': 'string', 'enum': ['slider', 'lifter']}, 'direction': DIRECTION,
          'way': {'type': 'integer', 'minimum': 1, 'maximum': 3,
                  'description': 'Instead of piece and direction: the number of the way out the engineer chose from the caught list (1 is the first listed).'},
          'step_mm': {'type': 'number', 'description': 'Lifter only, optional: the length of the short step. Leave it out unless the engineer gave one.'},
          'step': STEP, 'cut': CUT, 'why': WHY}, ['lump']),
    tool('add_slider', 'Record a slider the engineer chooses for faces of the part (not for a caught lump), and build. It forms those faces '
                       'and leaves along the direction, so they need no draft, for example one slider per outer wall of a box. '
                       'Says how much of the faces it forms, when it leaves, and what stops the rest.',
         {'faces': {'description': '"clicked" (every face the engineer has marked in the window; Shift+click adds), or a list of face '
                                   'numbers from the faces tool, or [x, y, z] points on faces.',
                    'anyOf': [{'type': 'string'}, {'type': 'integer'},
                              {'type': 'array', 'items': {'anyOf': [{'type': 'integer'}, XYZ]}}]},
          'direction': {'description': 'Where the slider goes: "face" (straight out of the chosen faces), or ' + DIRECTION_TEXT,
                        'anyOf': [XYZ, {'type': 'string'}]},
          'step': STEP, 'cut': CUT, 'why': WHY}, ['faces', 'direction']),
    tool('add_core_pin', 'Record a core pin the engineer places, and build: one that fills a bore exactly, or a round pin diameter_mm '
                         'across on an axis through a point. It leaves along the direction. (An ejector pin is add_pin.)',
         {'bore': {'description': 'The bore it fills: "clicked" (the marked face) or a face number.', 'anyOf': [{'type': 'string'}, {'type': 'integer'}]},
          'at': POINT, 'diameter_mm': {'type': 'number', 'description': 'With at: the pin diameter in mm, as the engineer gives it.'},
          'direction': {'description': 'Where the pin leaves: "hole" (along the bore, on the pull side), "-hole", or ' + DIRECTION_TEXT,
                        'anyOf': [XYZ, {'type': 'string'}]},
          'step': STEP, 'why': WHY}, ['direction']),
    tool('faces', 'The current part\'s faces, to choose from: number, kind, area, which way it looks (words and numbers), centre, and '
                  'outermost (no other face of the part lies further out along its normal) and open_ahead (the share of the face with nothing of the part in front of it: about 1 for an outer wall, a little less with a boss on it). Use it to find, say, the four outer walls.',
         {'facing': {'description': 'Optional: only faces looking within 30° of this direction. ' + DIRECTION_TEXT, 'anyOf': [XYZ, {'type': 'string'}]},
          'min_area': {'type': 'number', 'description': 'Optional: only faces of at least this many mm².'},
          'limit': {'type': 'integer', 'description': 'Most faces to list (default 40, the largest first when cut).'}}),
    tool('add_pin', 'Record an ejector pin touching the part at a point, running in a direction away from the part, and build.',
         {'point': POINT, 'direction': DIRECTION,
          'diameter_mm': {'type': 'number', 'description': 'Pin diameter in mm, as the engineer gives it. Ask if he has not said.'}, 'step': STEP, 'why': WHY},
         ['point', 'direction', 'diameter_mm']),
    tool('guess', '"Show me what it would take": build with the engine\'s own choice of pieces for everything still caught. '
                  'Guessed pieces are shown as proposals. One entry in the list; undo takes it back.', {'why': WHY}),
    tool('keep', 'Turn guessed pieces into ordinary decisions, exactly as the engine proposed them, and build. Or, with draft lump '
                 'numbers from the card, record the slider or lifter the draft proposed for each as a decision, and build: only when '
                 'the engineer agrees, and only under the draft\'s own pull (set it first with set_pull if the engineer agrees with it).',
         {'pieces': {'description': 'Guessed piece names, or "all"; or draft lump numbers from the card (3, or [3, 5]).',
                     'anyOf': [{'type': 'string'}, {'type': 'integer'},
                               {'type': 'array', 'items': {'anyOf': [{'type': 'string'}, {'type': 'integer'}]}}]},
          'why': WHY}),
    tool('undo', 'Take back one entry and build again. With no id: the latest one not yet undone. Nothing is deleted: the undo joins '
                 'the list, and undoing the undo brings it back.',
         {'decision': {'type': 'string', 'description': 'Optional id from the list, such as "d3".'}}),
    tool('decisions', 'The list of decisions so far, for every part: what each was, why, what it led to, and whether it is still in force.'),
    tool('view', 'Change what the window shows, or with no arguments read it. Only what you name changes. The timeline stays where it was '
                 'put unless you give opening.',
         {'opening': {'description': 'Timeline: 0 closed, 1 fully open, or a piece name (the moment it has just left).',
                      'anyOf': [{'type': 'number', 'minimum': 0, 'maximum': 1}, {'type': 'string'}]},
          'look_from': {'description': 'Where the eye sits, as a direction from the part toward the eye, or "home" or "fit". ' + DIRECTION_TEXT,
                        'anyOf': [XYZ, {'type': 'string'}]},
          'section': {'description': 'Cut a section: the direction the cut face looks toward (steel on that side is hidden), or "off". '
                                     + DIRECTION_TEXT, 'anyOf': [XYZ, {'type': 'string'}]},
          'section_through': {'description': 'Where the cut passes: [x, y, z], "clicked", or a caught lump name ("caught-2" or "issue 2"). Default: the middle of the part.',
                              'anyOf': POINT['anyOf']},
          'section_turn': {'description': 'Turn the cut from where it is: [degrees about the screen\'s right axis, degrees about its up axis]. '
                                          'section may also be "across" (across the pull) or "face" (parallel to the face clicked last).',
                           'type': 'array', 'items': {'type': 'number'}, 'minItems': 2, 'maxItems': 2},
          'section_push': {'description': 'Push the cut this many mm along its normal, from where it is.', 'type': 'number'},
          'section_flip': {'description': 'true: keep the other side of the cut.', 'type': 'boolean'},
          'section_on': {'description': 'Lay the cut on a face, through a point of it, looking into the material: "clicked" (the face clicked last) '
                                        'or {"name": a piece, lump or the part, "near": a point}: the face of that body nearest the point. On a curved face '
                                        'the cut touches it at that point. Combine with section_push, section_turn, section_flip.',
                         'anyOf': [{'type': 'string'}, {'type': 'object', 'properties': {'name': {'type': 'string'}, 'near': POINT}}]},
          'section_depth': {'description': 'Set how far the cut is from where it was laid, in mm: into the material for a face cut, '
                                           'along its normal for the others.', 'type': 'number'},
          'show_way': {'description': 'Play one proved way out on the model while you talk it over, whatever the Ways switch says: '
                                      '{"issue": 2 or "caught-2", "way": 1}; add "hold": true to keep it playing; "off" stops it.',
                       'anyOf': [{'type': 'object', 'properties': {'issue': {'anyOf': [{'type': 'integer'}, {'type': 'string'}]},
                                                                   'way': {'type': 'integer', 'minimum': 1},
                                                                   'hold': {'type': 'boolean'}}}, {'type': 'string'}]},
          'ways': {'description': 'The Ways switch: true shows the engine\'s proved ways out (chips, arrows, preview); false (his default) '
                                  'shows none, as the way out is talked over.', 'type': 'boolean'},
          'issues': {'description': 'The Issues switch: caught steel on the model (pins, stripes, what holds it) and the issue list.', 'type': 'boolean'},
          'labels': {'description': 'The Labels switch: name tags on the pieces.', 'type': 'boolean'},
          'highlight': {'description': 'A piece or lump name to pick out ("issue 2" works too), or "none".', 'type': 'string'},
          'show': {'description': 'Show again what was hidden: piece or lump names of the current part, or "all".',
                   'anyOf': [{'type': 'string'}, {'type': 'array', 'items': {'type': 'string'}}]},
          'hide': {'description': 'Hide pieces or caught lumps of the current part, by name, as the eye in the parts bar does, or "all" '
                                  '(leaves the bare part). Only what is shown changes. The window shows one part at a time: '
                                  'use switch_part for another.',
                   'anyOf': [{'type': 'string'}, {'type': 'array', 'items': {'type': 'string'}}]}}),
    tool('clicked', 'The face the engineer last clicked in the window: which part or piece, the point, which way the face looks, '
                    'and the kind of face (flat, round with radius and axis) when the engine knows it.'),
    tool('picture', 'Take a picture of the window as it is now. Returns the image and the file it was saved to.'),
    tool('comment', 'When the person says "add a comment" (or asks to leave feedback), call this with their own words. Save the person\'s '
                    'words unchanged: do not summarise, correct or improve them, and add nothing of your own. Give who only if they gave a name. '
                    'Saved as feedback/C-NNN.md beside the prometheus folder, with a picture of the window (C-NNN.jpg) when one is connected '
                    'and a note of what was on screen (file name, part, timeline, switches, cut, what is picked out, the app\'s last words, '
                    'the build). Nothing is sent anywhere.',
         {'text': {'type': 'string', 'description': 'The comment, exactly as the person said or typed it (at most 4,000 characters).'},
          'who': {'type': 'string', 'description': 'Optional: the name the person gave, exactly as they gave it. Leave it out if they gave none.'}},
         ['text']),
]
TOOL_NAMES = {t['name'] for t in TOOLS}
TOOL_ARGS = {t['name']: list(t['inputSchema']['properties']) for t in TOOLS}
TOOL_REQUIRED = {t['name']: list(t['inputSchema']['required']) for t in TOOLS}
TOOL_REQUIRED['add_core_pin'] = []         # its own refusals say which of bore or at is missing
ARG_WORDS = {
    'path': 'path (the full path of a STEP file or of a saved session.json)', 'names': 'names (a list of part names in file order)',
    'part': 'part (a part name as open_file listed it)', 'direction': 'direction ([x, y, z], or "view", "face", "hole" or "pull")',
    'why': "why (the engineer's reason)", 'lump': 'lump (a caught lump name such as "caught-1")',
    'way': 'way (1, 2 or 3 from the caught list)', 'step_mm': 'step_mm (a lifter step in mm)',
    'step': 'step (a whole number from 1)', 'cut': 'cut (planes, each {"at": [x, y, z], "normal": [x, y, z]})',
    'faces': 'faces ("clicked", or face numbers from the faces tool)', 'bore': 'bore (a face number, or "clicked")',
    'at': 'at ([x, y, z] in mm)', 'diameter_mm': 'diameter_mm (a number of mm)', 'point': 'point ([x, y, z], "clicked" or a lump name)',
    'facing': 'facing (a direction)', 'min_area': 'min_area (mm²)', 'limit': 'limit (how many faces)',
    'pieces': 'pieces (guessed piece names, or "all", or draft lump numbers from the card)', 'decision': 'decision (an id such as "d3")',
    'pull': 'pull (a direction to try)', 'action': 'action ({"kind": "slider" or "lifter", "lump": a draft lump number, "dir": a direction})',
    'text': 'text (the comment, in the person\'s own words)', 'who': 'who (the name the person gave)',
    'seconds': 'seconds (the most seconds to wait)',
}
ARG_FOR = {('set_step', 'piece'): 'piece ("cavity" or "core")', ('set_step', 'step'): 'step (a whole number from 0)',
           ('free_lump', 'piece'): 'piece ("slider" or "lifter")', ('add_core_pin', 'direction'): 'direction ("hole", "-hole", "pull" or [x, y, z])',
           ('add_slider', 'direction'): 'direction ("face" for straight out of the faces, or [x, y, z])',
           ('look', 'part'): 'part (a part name as open_file listed it; default the current one)'}
SEND_EXTRA = {'free_lump': 'Send lump (a caught lump name such as "caught-1") and way (1, 2 or 3 from the caught list), or lump with '
                          'piece ("slider" or "lifter") and direction ([x, y, z], or "view", "face", "hole" or "pull"). '
                          'Optional: step_mm, step, cut, why.',
              'try': 'Send pull (a direction to try, such as [1, 0, 0]), or lump (a draft lump number from the card) with piece '
                     '("slider" or "lifter") and direction, or action {"kind": "slider", "lump": 3, "dir": [0, -1, 0]}.',
              'add_core_pin': 'Send bore (a face number, or "clicked"), or at ([x, y, z] in mm) with diameter_mm; and direction '
                              '("hole", "-hole", "pull" or [x, y, z]). Optional: step, why.'}


def send_hint(name):
    """What to send to a tool, in words: its required arguments, then the optional ones."""
    def words(arg):
        return ARG_FOR.get((name, arg)) or ARG_WORDS.get(arg, arg)
    required = [words(a) for a in TOOL_REQUIRED.get(name, [])]
    optional = [a for a in TOOL_ARGS.get(name, []) if a not in TOOL_REQUIRED.get(name, [])]
    if name in SEND_EXTRA:
        return SEND_EXTRA[name]
    if not required and not optional:
        return f'{name} takes nothing; call it with {{}}.'
    text = ('Send ' + ' and '.join(required) + '.') if required else f'{name} needs nothing.'
    if optional:
        text += ' Optional: ' + ', '.join(a for a in optional) + '.'
    return text
INSTRUCTIONS = ('Prometheus turns a plastic part into an injection-mold concept and shows what is caught. Look before you speak: '
                'open_file answers with each part\'s draft mold and the current part\'s card, and look gives the card again with '
                'numbered pictures; read them. In your first answer say what the part is in two sentences, propose a pull and the '
                'sliders, lifters or pins it needs, with your reasons and the alternative you weighed, then ask. When two options '
                'are close, try each first: try answers in about a second and records nothing. The engineer decides: record a pull '
                'or a piece only when they have agreed to it. A draft is not proved until the exact build has checked it. Use guess '
                'only when they ask what it would take. Every answer starts with "say": one sentence to read aloud.')


# ---------------------------------------------------------------- the web server

KINDS = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.json': 'application/json', '.stl': 'application/octet-stream', '.png': 'image/png', '.svg': 'image/svg+xml'}


def make_handler(tools, bridge, port):
    window = (HERE / 'window').resolve()
    own = {f'http://127.0.0.1:{port}', f'http://localhost:{port}'}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json', cache='no-store'):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', cache)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)

        def safe(self):
            """Only this machine's own pages may talk to the app: refuse other hosts and other sites."""
            if not re.fullmatch(rf'(127\.0\.0\.1|localhost)(:{port})?', self.headers.get('Host') or ''):
                self.send(403, {'error': 'Host not allowed.'})
                return False
            origin = self.headers.get('Origin')
            if origin is not None and origin not in own:
                self.send(403, {'error': 'Origin not allowed.'})
                return False
            if self.headers.get('Sec-Fetch-Site') == 'cross-site':
                self.send(403, {'error': 'Cross-site request refused.'})
                return False
            # The bridge belongs to the window, which this app serves: a browser marks its calls same-origin. A page on
            # another localhost port is only same-site, and must not take the bridge from the window. The address is
            # read the way the handlers read it (percent signs undone), so /%62ridge/next is the bridge too.
            if unquote(urlsplit(self.path).path).lower().startswith('/bridge') and self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin':
                self.send(403, {'error': 'The bridge is for the window this app serves.'})
                return False
            return True

        def do_OPTIONS(self):
            self.send(405, {'error': 'Not allowed.'})

        def do_GET(self):
            if not self.safe():
                return
            url = urlsplit(self.path)
            path = unquote(url.path)
            if '\\' in path or ':' in path or '//' in path or '\0' in path:    # never let a request name a network path
                return self.send(404, {'error': 'Not found.'})
            if path == '/bridge/next':
                query = parse_qs(url.query)
                return self.send(200, bridge.next(query.get('have', [''])[0], query.get('page', [''])[0]))
            if path == '/tools':
                return self.send(200, dict(tools=TOOLS, instructions=INSTRUCTIONS))
            if path.startswith('/result/'):
                s = tools.session
                if not s:
                    return self.send(404, {'error': 'No file is open.'})
                if path == '/result/mold.json' and hasattr(s, 'mold_json'):
                    return self.send(200, s.mold_json)
                root = s.folder.resolve()
                target = (root / path[len('/result/'):]).resolve()
                if root in target.parents and target.is_file():
                    cache = 'no-store' if target.name == 'mold.json' else 'private, max-age=86400, immutable'
                    return self.send(200, target.read_bytes(), KINDS.get(target.suffix, 'application/octet-stream'), cache)
                return self.send(404, {'error': 'Not found.'})
            target = (window / (path.lstrip('/') or 'index.html')).resolve()
            if (target == window or window in target.parents) and target.is_dir():
                target = target / 'index.html'
            if window in target.parents and target.is_file():
                return self.send(200, target.read_bytes(), KINDS.get(target.suffix, 'application/octet-stream'), 'no-cache')
            self.send(404, {'error': 'Not found.'})

        def do_POST(self):
            if not self.safe():
                return
            if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
                return self.send(415, {'error': 'Send JSON (Content-Type: application/json).'})
            path = urlsplit(self.path).path
            unread = object()                   # a body that is not JSON; null is JSON, and a tool refuses it in words
            try:
                size = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(size) or b'{}') if 0 <= size < 64_000_000 else unread
            except ValueError:
                body = unread
            if body is unread:
                if path.startswith('/tool/'):   # every tool answer starts with say, this one too
                    return self.send(400, dict(say='The body is not JSON. Send the arguments as a JSON object, such as {}.',
                                               error='The body is not JSON.', do='Send the arguments as a JSON object, such as {}.'))
                return self.send(400, {'error': 'The body is not JSON.'})
            if path == '/bridge/done' or path == '/bridge/click':
                bridge.last_seen = time.time()
                if isinstance(body, dict) and path == '/bridge/done':
                    bridge.done(body)
                return self.send(200, {})
            if path == '/bridge/part':
                # the engineer picked a part in the window (bar, switcher or a click on it): the tools follow,
                # so the agent and the window always mean the same part. Nothing is built or written.
                bridge.last_seen = time.time()
                s = tools.session
                if s and isinstance(body, dict) and body.get('part') in {p['name'] for p in s.parts}:
                    s.current = body['part']
                    if tools.lock.acquire(blocking=False):   # a build in progress writes `current` itself when it ends
                        try:
                            s.write(getattr(s, 'said', ''))      # so a reloaded window opens on the same part
                        finally:
                            tools.lock.release()
                    return self.send(200, dict(current=s.current))
                return self.send(404, {'error': 'No such part.'})
            if path.startswith('/tool/'):
                name = path[len('/tool/'):]
                started = time.perf_counter()
                try:
                    answer = tools.run(name, body)
                except Refusal as refusal:
                    answer = dict(say=(refusal.error + (' ' + refusal.do if refusal.do else '')).strip(), error=refusal.error,
                                  **({'do': refusal.do} if refusal.do else {}))
                except TypeError:
                    hint = send_hint(name) if name in TOOL_NAMES else 'Call GET /tools for the list.'
                    answer = dict(say=f'Those are not the arguments {name} takes. {hint}', error=f'Wrong arguments for {name}.', do=hint)
                except Exception as error:          # one bad call must not end the session
                    answer = dict(say=f'Something went wrong in {name}.', error=bare(f'{type(error).__name__}: {error}')[:300],
                                  do='Call decisions to see where the list stands, then try again or undo the last decision.')
                say = answer.get('say')
                if isinstance(say, str):              # the first word of a spoken sentence is a capital, unless it is a name
                    first = re.split(r'[\s:,.]', say, 1)[0]
                    names = {p['name'] for p in tools.session.parts} if tools.session else set()
                    if first.isalpha() and first not in names:
                        answer['say'] = say[:1].upper() + say[1:]
                answer['call_s'] = round(time.perf_counter() - started, 3)
                print(f"{name} {json.dumps(body)[:160]} -> {answer['call_s']} s: {answer['say'][:160]}", flush=True)
                try:
                    return self.send(200, answer)
                finally:
                    after = getattr(tools, 'answered', None)
                    if after:                            # what the call left for once it has answered (open_file's read)
                        after()
            self.send(404, {'error': 'Not found.'})

    return Handler


def main(argv):
    global BUDGET, CEILING
    if sys.stdout is not None and hasattr(sys.stdout, 'reconfigure'):
        # started by the window, the log is a file in the computer's code page (cp1252): a letter it lacks (a part or
        # folder name in Polish, Greek, Chinese...) is written escaped, never raised, so a log line cannot stop a reply
        sys.stdout.reconfigure(errors='backslashreplace')
    from prometheus import ports
    # with no --port: this copy's own port (.prometheus-port, written by setup), else 8765 (the owner's own copy)
    options = dict(port=str(ports.recorded(HERE.parent) or 8765), home=str(HERE / 'sessions'), engine='prometheus.engine',
                   feedback=str(FEEDBACK), budget=str(BUDGET), ceiling=str(CEILING))
    for flag in ('--port', '--home', '--engine', '--feedback', '--budget', '--ceiling'):
        if flag in argv:
            options[flag[2:]] = argv[argv.index(flag) + 1]
    port = int(options['port'])
    BUDGET, CEILING = float(options['budget']), float(options['ceiling'])     # for tests; the defaults are the app's
    try:
        kind, holder = ports.state(port, HERE.parent)
    except (OSError, ValueError, AttributeError):
        kind, holder = 'free', None                  # cannot tell: binding says the rest
    if kind != 'free':
        # never share a port: a program on 0.0.0.0 does not stop this one binding 127.0.0.1, and the tools would
        # then reach whichever answers
        own = ports.recorded(HERE.parent)
        if '--port' in argv and port != own:     # a port given here: this copy's own is fine, so no "run setup again"
            again = f'leave out --port to use this copy\'s own port, {own}' if own else 'give another --port'
        else:
            again = ports.AGAIN
        words = (f'This copy\'s tool server is already running on port {port} ({holder["name"]}, process {holder["pid"]}).'
                 if kind == 'ours' else ports.taken_words(port, kind, holder, again))
        print(f'Prometheus did not start: {words}', flush=True)
        sys.exit(2)
    engine = Engine(options['engine'])
    bridge = Bridge()
    tools = Tools(engine, options['home'], bridge, options['feedback'])
    Path(options['home']).mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(tools, bridge, port))
    server.daemon_threads = True
    print(f'Prometheus at http://127.0.0.1:{port}/  (sessions in {options["home"]})', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main(sys.argv[1:])
