"""The Prometheus STEP, mold construction and binary STL interface.

Builds run in a separate worker process (worker.py) so the budget is a hard ceiling: at the deadline the
worker is stopped and the last proved result it sent is used. The worker stays alive between builds and
remembers the proved state after each decision, so a build that adds a decision to the last one only does
the new work. A stopped worker is replaced in the background. Builds from several threads each get their
own worker.
"""
import atexit
import hashlib
import json
import pickle
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from zipfile import BadZipFile

_cache = {}
_stock = {}
_labels = {}         # id(tri) -> (tri, face index of every triangle), for triangles from read()
_unsaved = {}        # id(data) -> (data, key, cache file): solids read with later=True whose cache file finish() writes
_finishing = threading.Lock()
_ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = 'This steel was not worked out within the time budget.'
IDLE = 2                # workers kept waiting between builds


class _Worker:
    """One long-lived geometry process and a thread that collects its framed answers."""

    def __init__(self):
        self.proc = subprocess.Popen([sys.executable, '-B', '-m', 'prometheus.engine.worker'], cwd=_ROOT,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.frames = queue.Queue()
        self.parts = set()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        out = self.proc.stdout
        try:
            while True:
                head = out.read(9)
                if len(head) < 9:
                    break
                size, = struct.unpack('<Q', head[1:])
                data = out.read(size)
                if len(data) < size:
                    break
                self.frames.put((head[:1], data, time.perf_counter()))
        except (OSError, ValueError):
            pass
        self.frames.put(None)
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            pass

    def send(self, request):
        """Written from a thread: a worker still starting up must not hold the caller past its deadline."""
        data = pickle.dumps(request, protocol=5)

        def write():
            try:
                self.proc.stdin.write(struct.pack('<Q', len(data)) + data)
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass
        threading.Thread(target=write, daemon=True).start()

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        try:
            self.proc.kill()
        except OSError:
            pass
        try:
            self.proc.stdin.close()
        except (OSError, ValueError):
            pass


_lock = threading.Lock()
_idle = []
_every = []


def _new_worker():
    worker = _Worker()
    with _lock:
        _every[:] = [w for w in _every if w.alive()] + [worker]
    return worker


def _take(key):
    with _lock:
        _idle[:] = [w for w in _idle if w.alive()]
        for worker in reversed(_idle):
            if key in worker.parts:
                _idle.remove(worker)
                return worker
        if _idle:
            return _idle.pop()
    return _new_worker()


def _give_back(worker, key):
    worker.parts.add(key)
    with _lock:
        if len(_idle) < IDLE:
            _idle.append(worker)
            return
    worker.stop()


def _spare():
    """Start a worker in the background if none is waiting, so the next build does not pay for start-up."""
    with _lock:
        if any(w.alive() for w in _idle):
            return
    worker = _new_worker()
    with _lock:
        _idle[:] = [w for w in _idle if w.alive()]
        if len(_idle) < IDLE:
            _idle.insert(0, worker)
            return
    worker.stop()


@atexit.register
def _stop_all():
    for worker in list(_every):
        worker.stop()


def _part_key(tri, pull):
    import numpy as np
    return hashlib.sha1(np.ascontiguousarray(tri, dtype=np.float64).tobytes()
                        + np.asarray(pull, dtype=np.float64).tobytes()).digest()


def read(step_path, later=False):
    """The solids of a STEP file, in file order: per solid `tri` (n, 3, 3) at 0.02 mm, `faces` and `name`. Kept by
    the file's bytes in memory and in the faces cache (cache/faces-v4-<sha256>.npz); a new file is parsed once.

    With later=True two things a first answer does not need are left for `finish(data)`: the stock fallback of each
    solid (only a build without a ceiling uses it, and makes it itself when it is not made yet) and the faces cache
    file. The app's open_file reads this way and calls finish once it has answered."""
    _spare()        # a build usually follows a read: have a worker starting meanwhile
    key = hashlib.sha256(Path(step_path).read_bytes()).digest()
    if key in _cache:
        data = _cache[key]
        if not later:
            finish(data)
        return data
    import numpy as np
    store = Path(__file__).with_name('cache') / ('faces-v4-' + key.hex() + '.npz')
    try:
        with store.open('rb') as stream, np.load(stream, allow_pickle=False) as cache:
            names = json.loads(str(cache['names']))
            faces_by_solid = json.loads(str(cache['faces']))
            if str(cache['source']) != key.hex() or not isinstance(names, list) or \
                    not isinstance(faces_by_solid, list) or not names or len(names) != len(faces_by_solid):
                raise ValueError('Invalid STEP cache index')
            data = []
            for i, (name, faces) in enumerate(zip(names, faces_by_solid)):
                tri = cache[f'tri_{i}']
                if tri.ndim != 3 or tri.shape[1:] != (3, 3) or not len(tri) or tri.dtype.kind != 'f' or \
                        not np.isfinite(tri).all() or not isinstance(faces, list) or not faces:
                    raise ValueError('Invalid STEP cache solid')
                next_face = 0
                for face in faces:
                    if not isinstance(face, dict) or type(face.get('first')) is not int or \
                            type(face.get('count')) is not int or face['first'] != next_face or face['count'] < 0:
                        raise ValueError('Invalid STEP cache face')
                    next_face += face['count']
                if next_face not in (0, len(tri)):
                    raise ValueError('Invalid STEP cache face ranges')
                data.append(dict(tri=tri, faces=faces, name=name))
    except (OSError, KeyError, ValueError, EOFError, BadZipFile):
        from . import cad
        shapes, names = cad.read(step_path)          # the solids and their names from one parse of the file
        data = []
        for shape, name in zip(shapes, names):
            counts = []
            tri = cad.triangles(shape, 0.02, counts)
            faces = cad.faces(shape)
            if len(counts) != len(faces) or sum(counts) != len(tri):
                counts = [0] * len(faces)       # never seen; the faces then carry no triangles
            data.append(dict(tri=tri, faces=_face_fields(tri, faces, counts), name=name))
        _unsaved[id(data)] = (data, key, store)
    for shape in data:
        tri = shape['tri']
        tri.setflags(write=False)
        labels = np.full(len(tri), -1, dtype=np.int32)
        for i, face in enumerate(shape['faces']):
            labels[face.get('first', 0):face.get('first', 0) + face.get('count', 0)] = i
        meta = [{k: f[k] for k in ('kind', 'point', 'axis', 'radius') if k in f} for f in shape['faces']]
        _labels[id(tri)] = (tri, (labels, meta) if (labels >= 0).any() else None)
    _cache[key] = data
    if not later:
        finish(data)
    return data


def finish(data):
    """What read(..., later=True) left: the faces cache file, if this read made the solids, and the stock fallback of
    every solid. Safe to call more than once and from any thread; returns the seconds it took."""
    started = time.perf_counter()
    with _finishing:
        saving = _unsaved.pop(id(data), None)
        if saving is not None and saving[0] is data:
            _save(*saving)
        from .worker import fallback
        for shape in data:
            tri = shape['tri']
            if id(tri) not in _stock or _stock[id(tri)][0] is not tri:
                _stock[id(tri)] = (tri, fallback(tri, [0,0,1], []))
    return time.perf_counter() - started


def _save(data, key, store):
    import numpy as np
    temp = None
    try:
        store.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=store.parent, delete=False) as out:
            temp = Path(out.name)
            np.savez(out, source=key.hex(), faces=json.dumps([s['faces'] for s in data]),
                     names=json.dumps([s['name'] for s in data]),
                     **{f'tri_{i}':s['tri'] for i,s in enumerate(data)})
        temp.replace(store)
    except OSError:
        pass
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def _face_fields(tri, faces, counts):
    """Each face gains `first` and `count` (its run of triangles in `tri`), `centre` (a point on the face: the
    middle of its triangle nearest the face's centre of area) and, for planes, `normal` (outward)."""
    import numpy as np
    first = 0
    out = []
    for face, count in zip(faces, counts):
        face = dict(face, first=int(first), count=int(count))
        T = np.asarray(tri[first:first + count], float)
        first += count
        if len(T):
            n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            a = np.linalg.norm(n, axis=1) / 2
            c = T.mean(1)
            mid = (c * a[:, None]).sum(0) / max(a.sum(), 1e-300)
            face['centre'] = c[int(np.argmin(np.linalg.norm(c - mid, axis=1)))].tolist()
            if face['kind'] == 'plane':
                s = n.sum(0)
                face['normal'] = (s / max(np.linalg.norm(s), 1e-300)).tolist()
        else:
            face['centre'] = list(face['point'])
        out.append(face)
    return out


def _receive(worker, deadline, key):
    """Release a finished worker, or stop it and use its last complete frame."""
    last = None
    unexpected = False
    while True:
        try:
            item = worker.frames.get(timeout=max(0., deadline - time.perf_counter() - 0.07))
        except queue.Empty:
            break
        if item is None:
            unexpected = last is None and time.perf_counter() < deadline - .1
            break
        kind, data, arrived = item
        if arrived >= deadline:
            break
        if kind == b'c':
            last = data
            continue
        _give_back(worker, key)
        if kind == b'e':
            raise pickle.loads(data)
        return pickle.loads(last) if last is not None else None
    worker.stop()
    threading.Thread(target=_spare, daemon=True).start()
    if unexpected:
        raise RuntimeError('Geometry worker stopped unexpectedly.')
    return pickle.loads(last) if last is not None else None


class Running:
    """An exact build that goes on in its worker after the caller's answer time, up to a long ceiling.

    A thread collects the worker's frames as they come. `partial()` is the last proved checkpoint so far (None
    until the halves are proved); once `done` is set, `result` is the final result, or None when nothing was
    proved in time. `stopped` says the ceiling ended it before its last frame (then `result` is the last proved
    checkpoint, with the unfinished decisions marked as not worked out). `cancel()` stops the worker by its
    process. The stock fallback is never made here: a caller that gets None shows nothing as caught."""

    def __init__(self, worker, key, start, deadline, token):
        self.worker, self.key, self.start, self.deadline, self.token = worker, key, start, deadline, token
        self.pid = worker.proc.pid if worker is not None else None
        self.done = threading.Event()
        self.cond = threading.Condition()
        self.version = 0                 # goes up with every proved checkpoint and once at the end
        self.result = self.error = None
        self.stopped = self.cancelled = False
        self.ended = None                # perf_counter when it ended
        self._last = None                # the last checkpoint as the worker sent it (pickled)
        self._partial = (None, None)
        if worker is None:
            self.stopped, self.ended, self.version = True, time.perf_counter(), 1
            self.done.set()
        else:
            threading.Thread(target=self._collect, daemon=True).start()

    def _collect(self):
        worker, last = self.worker, None
        result = error = None
        stopped = False
        finished = False
        while True:
            try:
                item = worker.frames.get(timeout=max(0., self.deadline - time.perf_counter() - 0.07))
            except queue.Empty:
                stopped = True           # the ceiling: stop it and keep what was proved
                break
            if item is None:             # the process ended: stopped by cancel(), or it failed
                if not self.cancelled:
                    if last is None:
                        error = RuntimeError('Geometry worker stopped unexpectedly.')
                    stopped = True
                break
            kind, data, arrived = item
            if arrived >= self.deadline:
                stopped = True
                break
            if kind == b'c':
                last = data
                with self.cond:
                    self._last = data
                    self.version += 1
                    self.cond.notify_all()
                continue
            finished = True
            if kind == b'e':
                error = pickle.loads(data)
            break
        if stopped or self.cancelled:
            worker.stop()
            threading.Thread(target=_spare, daemon=True).start()
        if error is None and not self.cancelled and last is not None:
            result = pickle.loads(last)
            if self.token and not stopped:
                result['_ways'] = self.pid, self.key, self.token
            result['seconds'] = time.perf_counter() - self.start
        with self.cond:
            if self.cancelled:
                result = error = None
            elif finished:
                _give_back(worker, self.key)
            self.result, self.error, self.stopped = result, error, stopped and not self.cancelled
            self.ended = time.perf_counter()
            self.version += 1
            self.done.set()
            self.cond.notify_all()

    def partial(self):
        """The last proved checkpoint so far, or None."""
        with self.cond:
            version, data = self.version, self._last
            if self._partial[0] == version:
                return self._partial[1]
        value = pickle.loads(data) if data is not None else None
        with self.cond:
            self._partial = (version, value)
        return value

    def wait(self, timeout=None):
        return self.done.wait(timeout)

    def wait_change(self, seen, timeout):
        """Wait until a checkpoint newer than `seen` arrives or the build ends; returns the newest version."""
        with self.cond:
            self.cond.wait_for(lambda: self.version != seen or self.done.is_set(), timeout=timeout)
            return self.version

    def seconds(self):
        return (self.ended or time.perf_counter()) - self.start

    def cancel(self):
        with self.cond:
            if self.done.is_set():
                return False
            self.cancelled = True
        self.worker.stop()
        return True


def build(tri, pull, decisions=[], guess=False, budget=8.0, ways=True, ceiling=None):
    """Run interruptible native geometry in a worker process. Retain the last proved partition.

    Without `ceiling` the budget is the worker's hard deadline, and a build that runs out of it gives its last
    proved checkpoint or, failing that, the stock block (what the engine's own command line and the judge use).
    With `ceiling`, the worker's deadline is the ceiling and the caller waits only `budget` seconds: a build done by
    then is returned as usual; one that is not is returned as a `Running` handle that goes on in the background."""
    start = time.perf_counter()
    decisions = list(decisions)
    from .geometry import unit_pull
    unit_pull(pull)
    if ceiling is not None:
        deadline = start + max(float(budget), float(ceiling))
        if deadline - time.perf_counter() <= .07:
            return Running(None, None, start, deadline, None)
        key = _part_key(tri, pull)
        worker = _take(key)
        known = _labels.get(id(tri))
        labels = known[1] if known and known[0] is tri else None
        token = None if ways else uuid.uuid4().hex
        worker.send((tri, pull, decisions, guess, deadline - time.perf_counter() - 0.03, labels, ways, token))
        running = Running(worker, key, start, deadline, token)
        if not running.wait(max(0., start + float(budget) - time.perf_counter())):
            return running
        if running.error is not None:
            raise running.error
        return running.result if running.result is not None else running
    deadline = start + max(0., float(budget))
    from .worker import fallback, ident, rejected
    if id(tri) in _stock:
        stock = _stock[id(tri)][1]
    else:
        stock = fallback(tri, pull, [])
    result = None
    if deadline - time.perf_counter() > 0.3:
        key = _part_key(tri, pull)
        worker = _take(key)
        known = _labels.get(id(tri))
        labels = known[1] if known and known[0] is tri else None
        token = None if ways else uuid.uuid4().hex
        worker.send((tri, pull, decisions, guess, deadline - time.perf_counter() - 0.03, labels, ways, token))
        result = _receive(worker, deadline, key)
        if token and result is not None:
            result['_ways'] = worker.proc.pid, key, token
    if result is None:
        result = dict(stock, pull=[float(x) for x in pull], decisions=[rejected(d,TIMEOUT,by=ident(d,i)) for i,d in enumerate(decisions)])
    result['seconds'] = time.perf_counter() - start
    return result


def ways(built, lump=None, budget=8.0):
    """Search a retained ways=False build. Return status, {caught name: [ways]} and {caught name: demolding score}
    (score.py; a lump not searched in time has value None)."""
    deadline = time.perf_counter() + max(0., float(budget))
    names = {c['name']: [] for c in built['caught'] if lump is None or c['name'] == lump}
    if lump is not None and not names:
        raise ValueError('The requested lump is absent from this build.')
    unknown = {n: dict(value=None, band=None, because=[]) for n in names}
    if not names:
        return dict(status='complete', ways={}, scores={})
    if '_ways' not in built:
        return dict(status='unavailable', ways=names, scores=unknown)
    pid, key, token = built['_ways']
    while time.perf_counter() < deadline - .07:
        with _lock:
            worker = next((w for w in _every if w.proc.pid == pid and w.alive()), None)
            if worker is None:
                return dict(status='unavailable', ways=names, scores=unknown)
            if worker in _idle:
                _idle.remove(worker)
                break
        time.sleep(.005)
    else:
        return dict(status='partial', ways=names, scores=unknown)
    worker.send(dict(token=token, lump=lump, seconds=deadline - time.perf_counter() - .07))
    result = _receive(worker, deadline, key)
    if result is None:
        return dict(status='partial', ways=names, scores=unknown)
    return dict(status=result['status'], ways={**names, **result['ways']},
                scores={**unknown, **result.get('scores', {})})


def save(built, folder, name):
    if not name or Path(name).name != name or name in ('.', '..'):
        raise ValueError('Part output needs a single directory name.')
    out = Path(folder) / name
    out.mkdir(parents=True, exist_ok=True)
    import numpy as np
    def mesh(label, triangles):
        records = np.zeros(len(triangles), dtype=[('normal','<f4',3), ('vertices','<f4',(3,3)), ('attribute','<u2')])
        normals = np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]).astype(float)
        records['normal'] = normals / np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-300)
        records['vertices'] = triangles
        with (out / (label+'.stl')).open('wb') as file:
            file.write(b'prometheus'.ljust(80,b'\0') + struct.pack('<I',len(records)))
            file.write(records.tobytes())
        return f'{name}/{label}.stl'
    entry = dict(name=name, pull=built['pull'], seconds=built['seconds'], decisions=built['decisions'])
    for label in ('part', 'block'):
        entry[label] = mesh(label, built[label])
    for group in ('pieces', 'caught'):
        entry[group] = []
        for item in built[group]:
            info = {k:v for k,v in item.items() if k != 'solid'}
            info['mesh'] = mesh(info['name'], item['solid'])
            entry[group].append(info)
    if entry['caught']:
        from .score import part
        entry['score'] = part([c.get('score') or {} for c in entry['caught']])
    return entry
