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

_cache = {}
_stock = {}
_labels = {}         # id(tri) -> (tri, face index of every triangle), for triangles from read()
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
                self.frames.put((head[:1], data))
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
        _idle.insert(0, worker)


@atexit.register
def _stop_all():
    for worker in list(_every):
        worker.stop()


def _part_key(tri, pull):
    import numpy as np
    return hashlib.sha1(np.ascontiguousarray(tri, dtype=np.float64).tobytes()
                        + np.asarray(pull, dtype=np.float64).tobytes()).digest()


def read(step_path):
    _spare()        # a build usually follows a read: have a worker starting meanwhile
    key = hashlib.sha256(Path(step_path).read_bytes()).digest()
    if key in _cache:
        return _cache[key]
    import numpy as np
    store = Path(__file__).with_name('cache') / ('faces-v3-' + key.hex() + '.npz')
    try:
        with np.load(store, allow_pickle=False) as cache:
            names = json.loads(str(cache['names']))
            data = [dict(tri=cache[f'tri_{i}'], faces=faces, name=names[i])
                    for i, faces in enumerate(json.loads(str(cache['faces'])))]
    except (OSError, KeyError, ValueError, EOFError):
        from . import cad
        shapes = cad.solids_in(step_path)
        data = []
        for shape, name in zip(shapes, cad.names(step_path, shapes)):
            counts = []
            tri = cad.triangles(shape, 0.02, counts)
            faces = cad.faces(shape)
            if len(counts) != len(faces) or sum(counts) != len(tri):
                counts = [0] * len(faces)       # never seen; the faces then carry no triangles
            data.append(dict(tri=tri, faces=_face_fields(tri, faces, counts), name=name))
        temp = None
        try:
            store.parent.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=store.parent, delete=False) as out:
                temp = Path(out.name)
                np.savez(out, faces=json.dumps([s['faces'] for s in data]),
                         names=json.dumps([s['name'] for s in data]),
                         **{f'tri_{i}':s['tri'] for i,s in enumerate(data)})
            temp.replace(store)
        except OSError:
            pass
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    from .worker import fallback
    for shape in data:
        tri = shape['tri']
        tri.setflags(write=False)
        _stock[id(tri)] = (tri, fallback(tri, [0,0,1], []))
        labels = np.full(len(tri), -1, dtype=np.int32)
        for i, face in enumerate(shape['faces']):
            labels[face.get('first', 0):face.get('first', 0) + face.get('count', 0)] = i
        meta = [{k: f[k] for k in ('kind', 'point', 'axis', 'radius') if k in f} for f in shape['faces']]
        _labels[id(tri)] = (tri, (labels, meta) if (labels >= 0).any() else None)
    _cache[key] = data
    return data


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
    while True:
        try:
            item = worker.frames.get(timeout=max(0., deadline - time.perf_counter() - 0.07))
        except queue.Empty:
            break
        if item is None:
            if last is None and time.perf_counter() < deadline - .1:
                raise RuntimeError('Geometry worker stopped unexpectedly.')
            break
        kind, data = item
        if kind == b'c':
            last = data
            continue
        _give_back(worker, key)
        if kind == b'e':
            raise pickle.loads(data)
        return pickle.loads(last) if last is not None else None
    worker.stop()
    threading.Thread(target=_spare, daemon=True).start()
    return pickle.loads(last) if last is not None else None


def build(tri, pull, decisions=[], guess=False, budget=8.0, ways=True):
    """Run interruptible native geometry in a worker process. Retain the last proved partition."""
    start = time.perf_counter()
    deadline = start + max(0., float(budget))
    decisions = list(decisions)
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
