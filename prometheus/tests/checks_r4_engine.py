"""Offline regression checks for the exact engine."""
import gc
import hashlib
import io
import json
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import manifold3d as m
import numpy as np

from harness import BOX, EXAMPLES, ROOT, Z, box_walls, need

sys.path.insert(0, str(ROOT))
from prometheus import engine
from prometheus.engine import chosen, directions, facts, score, worker
from prometheus.engine.geometry import Mold, faces_of, frame, lumps_of, turned
from swarm.judge import solids, strict

PARTS = Path(__file__).resolve().parent / 'parts'
BUDGET = 120
WAIT = 30


def cube(side=10):
    return worker.triangles(m.Manifold.cube((side,) * 3)).astype(float)


def strict_pass(built, job=None):
    with tempfile.TemporaryDirectory(prefix='prometheus-r4-') as folder:
        entry = engine.save(dict(built, seconds=built.get('seconds', 0)), folder, 'part')
        Path(folder, 'mold.json').write_text(json.dumps(dict(format='prometheus-mold-3', parts=[entry])))
        verdict = strict.check(folder, job)
    problems = verdict.get('problems', []) + [
        problem for part in verdict.get('parts', []) for problem in part.get('problems', [])
    ]
    need(verdict['ok'], f'strict judge refused: {problems}')


def mesh_rejection(_):
    tri = cube()
    degenerate = np.repeat(tri[:1, :1], 3, axis=1)
    malformed = {
        'empty': tri[:0], 'single': tri[:1], 'open': tri[:-1], 'inside out': tri[:, ::-1],
        'zero area': degenerate, 'NaN': tri * np.nan, 'unrepresentable in STL': tri * 1e40,
        'translated past STL precision': tri + 1e8,
    }
    failures = []
    for label, sample in malformed.items():
        try:
            built = engine.build(sample, Z, budget=0)
        except ValueError:
            continue
        except Exception as error:
            failures.append(f'{label} raised {type(error).__name__}')
        else:
            failures.append(f'{label} returned {len(built["part"])} part triangles')
    need(not failures, '; '.join(failures))
    with_duplicate = np.concatenate([tri, degenerate])
    built = engine.build(with_duplicate, Z, ways=False, budget=BUDGET)
    need(len(built['pieces']) == 2 and not built['caught'], 'a repeated vertex in a zero-area face changed the cube')
    strict_pass(built)
    return f'{len(malformed)} invalid meshes refused at 0 s; repeated-vertex cube passes strict'


def pulls_and_scale(_):
    expected = frame([1., -2., 3.])
    for scale in (7., 1e-200, 1e200):
        with np.errstate(divide='raise', invalid='raise', over='raise'):
            need(np.allclose(frame(np.array([1., -2., 3.]) * scale), expected, atol=1e-14),
                 f'pull scaled by {scale:g} changed the frame')
    for bad in ([0, 0, 0], [0, 1, np.nan], [1, 2]):
        try:
            engine.build(cube(), bad, budget=0)
        except ValueError:
            pass
        else:
            need(False, f'invalid pull {bad} accepted on the stock fallback')
    for size in (0.1, 2000.):
        built = engine.build(cube(size), [0., 0., 7.], ways=False, budget=BUDGET)
        need(len(built['pieces']) == 2 and not built['caught'], f'{size:g} mm cube has no clear halves')
        actual = solids.from_triangles(built['part']).volume()
        need(np.isclose(actual, size ** 3, rtol=1e-6, atol=0), f'{size:g} mm cube volume is {actual}')
        strict_pass(built)
    return 'scale-invariant pull to 1e-14; 3 invalid pulls refused; 0.1 and 2000 mm cubes pass strict'


class FramedWorker:
    """A real frame reader and queue with a deterministic producer clock."""

    def __init__(self, frames):
        stream = io.BytesIO()
        for kind, value in frames:
            worker.send_frame(stream, kind, value)
        stream.seek(0)
        self.proc = SimpleNamespace(pid=-1, stdout=stream, wait=lambda _: None)
        self.frames = queue.Queue()
        self.stopped = False

    def fill(self, arrivals):
        with patch.object(engine, 'time', SimpleNamespace(perf_counter=lambda: next(arrivals, 0.0))):
            engine._Worker._read(self)

    def stop(self):
        self.stopped = True


def deadline_edges(_):
    tri = cube()
    for budget in (0, -1, .001):
        decisions = [dict(id='chosen', kind='order', piece='core', step=0), {}]
        with patch.object(engine, '_take', side_effect=AssertionError('worker started for stock fallback')):
            built = engine.build(tri, Z, decisions, budget=budget)
        need(not built['pieces'] and len(built['caught']) == 2, f'{budget:g} s stock decision changed')
        need([d['id'] for d in built['decisions']] == ['chosen', 'd2'], 'timeout loses decision identities')
        need(all(not d['made'] and d['note'] == engine.TIMEOUT for d in built['decisions']), 'timeout row is wrong')
        stock = [solids.from_triangles(c['solid']) for c in built['caught']]
        expected = solids.from_triangles(built['block']).volume() - solids.from_triangles(built['part']).volume()
        need(np.isclose(sum(s.volume() for s in stock), expected, atol=1e-6) and
             (stock[0] ^ stock[1]).volume() < 1e-6, 'stationary stock does not partition the block')
    for budget, ceiling in ((0, 0), (-1, -2), (.001, .001)):
        with patch.object(engine, '_take', side_effect=AssertionError('worker started with no usable ceiling')):
            handle = engine.build(tri, Z, budget=budget, ceiling=ceiling)
        need(isinstance(handle, engine.Running) and handle.done.is_set() and handle.stopped and
             handle.result is None and handle.partial() is None, 'exhausted ceiling must return an empty stopped handle')
    return 'stock at -1, 0 and 0.001 s; short ceilings never launch a worker'


def late_frames(_):
    problems = []
    for background in (False, True):
        for arrival, final_arrival, expected in ((9.9, 9.99, 2), (10., 10.1, 1), (10.1, 10.2, 1),
                                                 (9.9, 10., 2)):
            fake = FramedWorker([(b'c', {'proof': 1}), (b'c', {'proof': 2}), (b'd', None)])
            fake.fill(iter((9., arrival, final_arrival)))
            with patch.object(engine, '_give_back') as give, patch.object(engine, '_spare'), \
                    patch.object(engine, 'time', SimpleNamespace(perf_counter=lambda: 9.)):
                if background:
                    run = engine.Running(fake, b'part', 0, 10., 'token')
                    need(run.wait(WAIT), f'collector did not finish in {WAIT} s')
                    result = run.result
                    if run.partial()['proof'] != expected or ('_ways' in result) != (final_arrival < 10.):
                        problems.append(f'background published late data ({arrival}, {final_arrival})')
                else:
                    result = engine._receive(fake, 10., b'part')
                if result['proof'] != expected or fake.stopped != (final_arrival >= 10.) or give.called == fake.stopped:
                    problems.append(f'{"background" if background else "foreground"} accepted late frame ({arrival}, {final_arrival})')
    need(not problems, '; '.join(problems))
    return '8 receive paths, foreground/background; 10 s deadline excludes frames at and after it'


def cancel_during_finish(_):
    waiting, release = threading.Event(), threading.Event()
    fake = FramedWorker([(b'c', {'proof': 1}), (b'd', None)])
    fake.fill(iter((0., 0.)))
    loads = engine.pickle.loads

    def pause(data):
        waiting.set()
        if not release.wait(WAIT):
            raise TimeoutError('test did not release checkpoint decode')
        return loads(data)

    with patch.object(engine.pickle, 'loads', pause), patch.object(engine, '_give_back') as give, \
            patch.object(engine, '_spare'):
        run = engine.Running(fake, b'part', time.perf_counter(), time.perf_counter() + BUDGET, None)
        try:
            need(waiting.wait(WAIT), f'collector did not reach decode in {WAIT} s')
            need(run.cancel(), 'in-flight cancellation refused')
        finally:
            release.set()
            need(run.wait(WAIT), f'cancelled collector did not finish in {WAIT} s')
        need(not give.called, 'cancelled worker was already returned to the idle pool')
        need(run.result is None and run.error is None and run.cancelled and fake.stopped,
             'cancel exposed a result that finished concurrently')
    return 'cancel during final decode stops the worker and suppresses its result'


def worker_pool(_):
    """Several cold reads can all try to warm up the same idle pool."""
    count = engine.IDLE + 2
    barrier = threading.Barrier(count, timeout=WAIT)
    spawned = []

    def start():
        fake = FramedWorker([])
        fake.alive = lambda: not fake.stopped
        spawned.append(fake)
        barrier.wait()
        return fake

    with patch.object(engine, '_idle', []), patch.object(engine, '_new_worker', start), \
            ThreadPoolExecutor(max_workers=count) as pool:
        list(pool.map(lambda _: engine._spare(), range(count)))
        need(len(engine._idle) == engine.IDLE and sum(w.stopped for w in spawned) == count - engine.IDLE,
             f'{count} simultaneous warmups left {len(engine._idle)} workers idle (limit {engine.IDLE})')
    return f'{count} simultaneous warmups retained {engine.IDLE} workers and stopped the rest'


def faces_cache(_):
    from prometheus.engine import cad

    with tempfile.TemporaryDirectory(prefix='prometheus-r4-cache-') as folder:
        root = Path(folder)
        paths = []
        for source, subdir in ((EXAMPLES / 'lid-45-degrees.step', 'one'), (BOX, 'two')):
            directory = root / subdir
            directory.mkdir()
            path = directory / 'same-name.step'
            path.write_bytes(source.read_bytes())
            paths.append(path)
        with patch.object(engine, '__file__', str(root / '__init__.py')), patch.object(engine, '_cache', {}), \
                patch.object(engine, '_stock', {}), patch.object(engine, '_labels', {}):
            first, second = (engine.read(path)[0] for path in paths)
            store = root / 'cache'
            files = {p: p.read_bytes() for p in store.glob('*.npz')}
            need(len(files) == 2, 'different STEP contents with same basename share a disk entry')
            digest = hashlib.sha256(paths[0].read_bytes()).hexdigest()
            file = next(p for p in files if digest in p.name)
            good, other = files[file], next(data for p, data in files.items() if p != file)
            with patch.object(cad, 'solids_in', side_effect=AssertionError('valid disk hit reparsed STEP')):
                engine._cache.clear()
                need(np.array_equal(engine.read(paths[0])[0]['tri'], first['tri']), 'valid cache changed triangles')
            bad_fields = io.BytesIO()
            np.savez(bad_fields, faces='[]', names='[]', source=digest)
            scenarios = [('zero bytes', b''), ('empty archive', bad_fields.getvalue()),
                         ('foreign archive', other), ('old version only', None), ('truncated ZIP', good[:100])]
            failures = []
            for label, data in scenarios:
                engine._cache.clear()
                if data is None:
                    file.rename(file.with_name('faces-v0-' + file.name))
                else:
                    file.write_bytes(data)
                try:
                    rebuilt = engine.read(paths[0])
                except (OSError, ValueError, zipfile.BadZipFile) as error:
                    failures.append(f'{label} raised {type(error).__name__}')
                    continue
                if len(rebuilt) != 1 or not np.array_equal(rebuilt[0]['tri'], first['tri']) or rebuilt[0]['faces'] != first['faces']:
                    failures.append(f'{label} returned stale or missing solids')
            need(not np.array_equal(first['tri'], second['tri']), 'same-name STEP test inputs unexpectedly match')
            gc.collect()  # also release the ZIP handle left by the pre-fix reader on Windows
            need(not failures, '; '.join(failures))
    return 'warm disk hit plus 5 corrupt, foreign or old cache cases on 2 distinct same-name STEPs'


def build_memo(_):
    shape = engine.read(BOX)[0]
    tri = shape['tri']
    wall = box_walls(shape['faces'])[0]
    decision = dict(kind='slider', faces=[wall], dir=shape['faces'][wall]['normal'])
    pids = set()
    for mesh, made in ((tri.copy(), False), (tri, True), (tri.copy(), False)):
        result = engine.build(mesh, Z, [decision], ways=False, budget=BUDGET)
        need(result['decisions'][0]['made'] == made,
             f'previous request with identical geometry contaminated face-number decision (expected made={made})')
        pids.add(result['_ways'][0])
    need(len(pids) == 1, 'memo test used more than one worker')
    return 'one triangle array, unlabeled/labeled/unlabeled; numeric face decision refused/made/refused'


def chosen_distance(_):
    triangles = np.array([[[0., 0., 0.], [1., 0., 0.], [2., 0., 0.]],
                          [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
    distances = chosen.point_triangle_distance(np.array([.25, .25, .5]), triangles)
    need(np.allclose(distances, [np.sqrt(.3125), .5], atol=1e-12),
         f'collinear face distance {distances[0]:g} should be {np.sqrt(.3125):g} mm')
    return 'collinear triangle uses edge distance; ordinary triangle uses plane distance'


def tilted(_):
    folder = PARTS / 'tilted'
    cases = json.loads((folder / 'cases.json').read_text())
    counts = []
    for case, expected in zip(cases, (3, 10, 2), strict=True):
        step, part = folder / case['step'], case['parts'][0]
        built = engine.build(engine.read(step)[part['solid']]['tri'], part['pull'], ways=False, budget=BUDGET)
        need([p['name'] for p in built['pieces'] if len(p['moves']) == 1] == ['cavity', 'core'],
             f'{case["name"]} lost a half')
        need(len(built['caught']) == expected, f'{case["name"]} changed from {expected} caught lumps')
        strict_pass(built, dict(step=str(step), parts=[dict(part, name='part')]))
        counts.append(expected)
    return f'{len(cases)} strict passes, caught counts {counts}, {BUDGET} s per build'


def worker_exit(_):
    tri = cube()
    stock = worker.fallback(tri, Z, [])
    stock['marker'] = 'proved'
    for outcome in ('exit', 'error', 'kill', 'truncated'):
        with tempfile.TemporaryDirectory(prefix='prometheus-r4-worker-') as folder:
            child = (
                'import sys\n'
                'from pathlib import Path\n'
                'from prometheus.engine.worker import send_frame\n'
                'import pickle\n'
                'out = sys.stdout.buffer\n'
                'mode = sys.argv[1]\n'
                'if mode == "error":\n'
                '    send_frame(out, b"e", RuntimeError("synthetic crash"))\n'
                'if mode in ("kill", "truncated"):\n'
                '    send_frame(out, b"c", pickle.loads(Path(sys.argv[2]).read_bytes()))\n'
                'if mode == "truncated":\n'
                '    out.write(b"c" + (100).to_bytes(8, "little") + b"ab")\n'
                '    out.flush()\n'
                'if mode in ("error", "kill"):\n'
                '    sys.stdin.buffer.read()\n'
            )
            checkpoint = Path(folder, 'checkpoint')
            checkpoint.write_bytes(engine.pickle.dumps(stock))
            proc = subprocess.Popen([sys.executable, '-B', '-c', child, outcome, str(checkpoint)], cwd=ROOT,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            process_worker = engine._Worker.__new__(engine._Worker)
            process_worker.proc, process_worker.frames = proc, queue.Queue()
            reader = threading.Thread(target=process_worker._read, daemon=True)
            reader.start()
            try:
                started = time.perf_counter()
                with patch.object(engine, '_give_back') as give:
                    run = engine.Running(process_worker, b'part', started, started + BUDGET, 'token')
                    if outcome == 'kill':
                        need(run.wait_change(0, WAIT) > 0 and not run.done.is_set(), 'child did not checkpoint before kill')
                        proc.kill()
                    need(run.wait(WAIT), f'{outcome} left caller waiting beyond {WAIT} s')
                    if outcome in ('exit', 'error'):
                        need(run.result is None and isinstance(run.error, RuntimeError), f'{outcome} lost error')
                        if outcome == 'error':
                            need(str(run.error) == 'synthetic crash' and give.called, 'reported error frame was lost')
                    else:
                        need(run.stopped and run.error is None and run.result.get('marker') == 'proved' and
                             '_ways' not in run.result, f'{outcome} lost the last complete checkpoint')
            finally:
                process_worker.stop()
                proc.wait(timeout=WAIT)
                reader.join(WAIT)
                proc.stdout.close()
    output_closed = FramedWorker([])
    output_closed.fill(iter(()))
    try:
        engine._receive(output_closed, time.perf_counter() + WAIT, b'part')
    except RuntimeError:
        need(output_closed.stopped, 'foreground worker was left running after losing its output')
    else:
        need(False, 'lost worker output did not report an error')
    # The next real build has a usable worker.
    need(len(engine.build(tri, Z, ways=False, budget=BUDGET)['pieces']) == 2, 'could not build after failures')
    return '4 real subprocess faults, simulated foreground EOF and a recovery build'


def grazes(_):
    # The reported tolerance is 2V/A for a connected sliver. These boxes bracket it with room for rounding.
    below = m.Manifold.cube((2., 2., .00499))
    above = m.Manifold.cube((2., 2., .0051)).translate((3., 0., 0.))
    thin, thick = (solids.thickness(s) for s in (below, above))
    need(thin < solids.TAU < thick, 'slivers did not bracket the dust limit')
    kept = lumps_of(below + above)
    need(len(kept) == 1 and np.isclose(kept[0].volume(), above.volume()), '0.005 mm dust filter dropped wrong sliver')

    # An overhang plus a tab put on the wrong half. Reverse the opening to repeat on the core.
    body = m.Manifold.cube((10, 10, 4)).translate((0, 0, 6)) + m.Manifold.cube((4, 4, 6)).translate((6, 6, 0))
    halves = Mold.halves
    for width, dust in ((.005, True), (.0052, False)):
        # A long, narrow tab still reaches into the overhang during the cavity's sweep.
        def with_fin(mold, *args):
            lumps = halves(mold, *args)
            tab = turned(m.Manifold.cube((.34, width, 1)).translate((0, 4, 5)), mold.R) ^ mold.core
            need((solids.thickness(tab) < solids.TAU) == dust, 'graze tab does not bracket dust limit')
            mold.core -= tab
            mold.bare_cavity = mold.cavity
            mold.cavity += tab
            mold.fin_dust = tab.volume() if not lumps_of(tab) else 0.
            return lumps

        with patch.object(Mold, 'halves', with_fin):
            _, built = worker.initial(worker.triangles(body), Z, time.perf_counter() + BUDGET, lambda *_: None)
        moving = next(p for p in built['pieces'] if p['name'] == 'cavity')
        need(len(moving['moves']) == 1, f'graze tab of width {width:g} mm stopped the whole cavity')
        if dust:
            need(not built['caught'] and 'slivers thinner than 0.005 mm' in moving.get('note', ''),
                 'sub-threshold grazing dust was not left out and reported')
        else:
            need(len(built['caught']) == 1 and 'grazes' in built['caught'][0]['note'] and
                 'left out' not in moving['note'], 'above-threshold graze was dropped as dust')
        strict_pass(built)

    for pull, target, source in ((Z, 'cavity', 'core'), ([0, 0, -1], 'core', 'cavity')):
        def with_tab(mold, *args):
            lumps = halves(mold, *args)
            other = getattr(mold, source)
            tab = turned(m.Manifold.cube((.34, 2, 1)).translate((0, 4, 5)), mold.R) ^ other
            setattr(mold, source, other - tab)
            setattr(mold, target, getattr(mold, target) + tab)
            return lumps

        checkpoints = []
        with patch.object(Mold, 'halves', with_tab):
            _, built = worker.initial(worker.triangles(body), pull, time.perf_counter() + BUDGET,
                                      lambda _, result, __: checkpoints.append(result))
        need(len(checkpoints) == 1 and len(built['caught']) == 1, f'{target} graze was published before repair')
        caught = built['caught'][0]
        moving = next(p for p in built['pieces'] if p['name'] == target)
        need(abs(caught['mm3'] - .68) < 1e-5 and f'The {target} grazes' in caught['note'] and
             len(moving['moves']) == 1, f'{target} graze was not isolated')
        strict_pass(built)
    from graze import graze
    with redirect_stdout(io.StringIO()):
        need(graze(), 'existing larger graze, stationary half and export refusal regression failed')
    return (f'dust {thin:.6f}/{thick:.6f} mm vs 0.005 mm; 2 narrow grazes straddle dust; '
            'cavity and core each isolate 0.68 mm3; strict pass')


def decision_rebuilds(_):
    shape = engine.read(BOX)[0]
    walls = box_walls(shape['faces'])
    decisions = [dict(id=f'wall-{i}', kind='slider', faces=[wall], dir=shape['faces'][wall]['normal'], step=2,
                      name=f'slider-{name}') for i, (wall, name) in enumerate(zip(walls, (3, 1, 2, 4), strict=True))]
    decisions += [dict(id='order', kind='order', piece='cavity', step=3),
                  dict(id='refused', kind='order', piece='cavity', step=1)]
    expected = [('slider-3', 2), ('slider-1', 2), ('slider-2', 2), ('slider-4', 2), ('cavity', 3), ('core', None)]
    pull = Z
    tri = shape['tri']
    prior = engine.build(tri, pull, decisions[:-1], ways=False, budget=BUDGET)
    incremental = engine.build(tri, pull, decisions, ways=False, budget=BUDGET)
    again = engine.build(tri, pull, decisions, ways=False, budget=BUDGET)
    replay = [p['as_decision'] for p in incremental['pieces'] if 'as_decision' in p]
    # A thread running another build must get its own worker and leave the other result intact.
    barrier = threading.Barrier(2, timeout=WAIT)
    take = engine._take

    def take_together(key):
        taken = take(key)
        barrier.wait()
        return taken

    with patch.object(engine, '_take', take_together), ThreadPoolExecutor(max_workers=2) as pool:
        box = pool.submit(engine.build, tri, pull, replay, ways=False, budget=BUDGET)
        lid = pool.submit(engine.build, cube(12), pull, ways=False, budget=BUDGET)
        rebuilt, other = box.result(), lid.result()
    need(rebuilt['_ways'][0] != other['_ways'][0] and not other['caught'], 'parallel builds shared a worker or memo')
    for result in (prior, incremental, again, rebuilt):
        need([(p['name'], p.get('step')) for p in result['pieces']] == expected, 'names or proof order changed')
        need([c['name'] for c in result['caught']] == [c['name'] for c in prior['caught']], 'caught names shifted')
    need(incremental['decisions'][-1]['id'] == 'refused' and not incremental['decisions'][-1]['made'],
         'failed order decision replaced the proved order or lost its id')
    need(all(d['made'] for d in rebuilt['decisions']), 'a replay decision was refused')
    strict_pass(rebuilt, dict(step=str(BOX), parts=[dict(name='part', solid=0, pull=pull, decisions=replay)]))
    return '4 rebuilds retain 6 ordered pieces; 2 simultaneous workers; replay passes strict'


def deferred_ways(_):
    shape = engine.read(BOX)[0]
    started = time.perf_counter()
    handle = engine.build(shape['tri'], Z, ways=False, budget=0, ceiling=BUDGET)
    need(isinstance(handle, engine.Running), '0 s caller wait did not return a background handle')
    need(handle.wait(BUDGET) and handle.result and not handle.error and not handle.stopped, 'background build failed')
    built = handle.result
    name = built['caught'][0]['name']
    need(all(not c['ways'] and c['score'] == facts.pending() for c in built['caught']), 'deferred build published early ways')
    partial = engine.ways(built, budget=0)
    need(partial['status'] == 'partial' and all(not x for x in partial['ways'].values()) and
         all(x == facts.pending() for x in partial['scores'].values()), '0 s search is not honestly partial')
    clock_started = time.perf_counter()
    searching, release = threading.Event(), threading.Event()
    receive = engine._receive

    def hold_reply(*args):
        searching.set()
        if not release.wait(WAIT):
            raise TimeoutError('test did not release ways reply')
        return receive(*args)

    with patch.object(engine, '_receive', hold_reply), ThreadPoolExecutor(max_workers=1) as pool:
        search = pool.submit(engine.ways, built, lump=name, budget=BUDGET)
        try:
            need(searching.wait(WAIT), f'worker did not take ways request in {WAIT} s')
            need(not search.done(), 'ways search returned before the caller stopped waiting')
        finally:
            release.set()
        final = search.result(BUDGET)
    need(final['status'] == 'complete' and list(final['ways']) == [name] and final['ways'][name],
         'retained lump search did not finish')
    need(0 <= final['scores'][name]['value'] <= 100 and not built['caught'][0]['ways'],
         'score is out of range or ways mutated the original build')
    unavailable = engine.ways(dict(built, _ways=(-1, b'', 'gone')), budget=BUDGET)
    need(unavailable['status'] == 'unavailable', 'lost worker token reported as available')
    try:
        engine.ways(built, lump='absent', budget=0)
    except ValueError:
        pass
    else:
        need(False, 'absent lump name was accepted')
    need(score.part([final['scores'][name], facts.pending()]) == dict(value=None, band=None, of=2),
         'part score guessed a value while a lump was pending')
    for way in final['ways'][name]:
        decision = {k: v for k, v in way.items() if k in ('kind', 'dir', 'step_mm')}
        decision['at'] = built['caught'][0]['at']
        replay = engine.build(shape['tri'], Z, [decision], ways=False, budget=BUDGET)
        need(replay['decisions'][0]['made'] and abs(replay['decisions'][0]['freed_mm3'] - way['frees_mm3']) < .01,
             'deferred way failed to replay to 0.01 mm3')
    return (f'{len(final["ways"][name])} proved ways replayed; search and replay {time.perf_counter() - clock_started:.2f} s '
            f'({BUDGET} s each); handle and search total {time.perf_counter() - started:.2f} s')


def measured_facts(_):
    normals = np.array([(1., 0., 0.), (-1., 0., 0.), (0., 1., 0.), (0., -1., 0.)])
    candidates, blocked, _ = directions.candidates(normals, np.ones(4))
    open_directions = candidates[blocked == 0]
    need(open_directions.shape == (2, 3) and np.allclose(np.abs(open_directions[:, 2]), 1., atol=1e-12),
         'four bore walls should leave only the two axial candidates free')
    steel = m.Manifold.cube((3, 4, 5))
    cheeks = m.Manifold.cube((2, 4, 5)).translate((-2, 0, 0)) + m.Manifold.cube((2, 4, 5)).translate((3, 0, 0))
    wall = facts.thinnest(steel, faces_of(cheeks))
    need(abs(wall - 3.) < 1e-9, f'measured {wall} mm instead of 3 mm between the cheeks')
    value = score.value(dict(frees=.5, kind='lifter', room_deg=0, stroke=1., thin_mm=.9))
    need(value == 28 and score.band(value) == 'hard' and score.value(dict(closed=1.)) == 0,
         'score factors or bands changed')
    return '2 axial directions, 3 mm wall to 1e-9 mm, score 28 hard and sealed score 0'


CHECKS = {
    'engine-r4-mesh': mesh_rejection,
    'engine-r4-scale': pulls_and_scale,
    'engine-r4-budget': deadline_edges,
    'engine-r4-late-frames': late_frames,
    'engine-r4-cancel': cancel_during_finish,
    'engine-r4-worker-pool': worker_pool,
    'engine-r4-faces-cache': faces_cache,
    'engine-r4-memo': build_memo,
    'engine-r4-face-distance': chosen_distance,
    'engine-r4-tilted': tilted,
    'engine-r4-worker-exit': worker_exit,
    'engine-r4-grazes': grazes,
    'engine-r4-rebuild': decision_rebuilds,
    'engine-r4-ways': deferred_ways,
    'engine-r4-facts': measured_facts,
}


def main(names):
    unknown = set(names) - CHECKS.keys()
    if unknown:
        print(f'Unknown checks: {", ".join(sorted(unknown))}')
        return 2
    chosen_checks = names or list(CHECKS)
    passed = 0
    start = time.perf_counter()
    for name in chosen_checks:
        began = time.perf_counter()
        try:
            detail = CHECKS[name](dict(full=True))
        except Exception as error:
            print(f'FAIL  {name:<24} {time.perf_counter() - began:6.2f} s  {type(error).__name__}: {error}', flush=True)
        else:
            passed += 1
            print(f'PASS  {name:<24} {time.perf_counter() - began:6.2f} s  {detail}', flush=True)
    print(f'{passed}/{len(chosen_checks)} exact-engine checks passed in {time.perf_counter() - start:.2f} s')
    return int(passed != len(chosen_checks))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
