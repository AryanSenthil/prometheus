"""Offline exact-engine reproduction for the three synthetic housings and a 0.34 mm graze."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import manifold3d as m
import numpy as np

from prometheus import engine
from prometheus.engine.geometry import Mold, slight, turned, union
from prometheus.engine.worker import Partition, initial, judge_sweep, judged, reach, triangles
from swarm.judge import solids, strict


PARTS = Path(__file__).resolve().parent / 'parts'
PULL = [0, 0, 1]
# The staged legend has directions but no points. Match the named geometry at the original +Z pull.
REFERENCE_TO_EXACT = (1, 2, 3, 4, 6, 5, 9, 7, 8, 10, 11)


def verify(built, step=None, solid=0, decisions=()):
    with tempfile.TemporaryDirectory(prefix='prometheus-graze-') as folder:
        entry = engine.save(built, folder, 'part')
        Path(folder, 'mold.json').write_text(json.dumps(dict(format='prometheus-mold-3', engine='prometheus', parts=[entry])))
        job = dict(step=str(step), parts=[dict(solid=solid, name='part', pull=built['pull'],
                                              decisions=list(decisions))]) if step else None
        verdict = strict.check(folder, job)
    print('strict', verdict, flush=True)
    return verdict['ok']


def housing(name, judge, proposals):
    step = PARTS / (name + '.step')
    start = time.perf_counter()
    shape = engine.read(step)[0]
    read = time.perf_counter() - start
    built = engine.build(shape['tri'], PULL, budget=120, ways=False)
    print(name, len(shape['tri']), 'triangles', len(shape['faces']), 'faces',
          f'read {read:.3f} s, build {built["seconds"]:.3f} s', flush=True)
    for p in built['pieces']:
        print(p['name'], round(solids.from_triangles(p['solid']).volume(), 6),
              f'{len(p["moves"])} moves', p.get('note', ''), flush=True)
    for c in built['caught']:
        print(c['name'], round(c['mm3'], 6), np.round(c['at'], 4).tolist(), c['note'], flush=True)
    verdict = {p['name'] for p in built['pieces'] if p['moves']} == {'cavity', 'core'}
    if judge:
        verdict = verify(built, step) and verdict
    if not proposals:
        return verdict
    legend = json.loads((PARTS / 'sol-housing-lumps.json').read_text())['legend']
    made = wholly = 0
    for brief, index in zip(legend, REFERENCE_TO_EXACT):
        target = built['caught'][index - 1]
        decision = dict(kind=brief['kind'], dir=brief['dir'], at=target['at'])
        replay = engine.build(shape['tri'], PULL, [decision], budget=120, ways=False)
        row = replay['decisions'][0]
        made += row['made']
        wholly += row['made'] and row['left_mm3'] < 0.001
        print(brief['n'], brief['feature'], brief['mm3'], target['name'], round(target['mm3'], 3),
              row['made'], round(row['freed_mm3'], 3), round(row['left_mm3'], 3),
              round(replay['seconds'], 3), row['note'], flush=True)
        if judge and row['made']:
            verdict = verify(replay, step, decisions=[decision]) and verdict
    print(f'{made}/{len(legend)} made, {wholly}/{len(legend)} freed whole', flush=True)
    return verdict and (not judge or made == len(legend))


def graze():
    # A flat overhang on a stem. Put a 0.34 mm tab from the core onto the foot of the cavity.
    part = m.Manifold.cube((10, 10, 4)).translate((0, 0, 6)) + m.Manifold.cube((4, 4, 6)).translate((6, 6, 0))
    halves = Mold.halves

    def with_tab(mold, *args):
        lumps = halves(mold, *args)
        tab = turned(m.Manifold.cube((0.34, 2, 1)).translate((0, 4, 5)), mold.R) ^ mold.core
        mold.core -= tab
        mold.cavity += tab
        return lumps

    checkpoints = []
    with patch.object(Mold, 'halves', with_tab):
        _, result = initial(triangles(part), PULL, float('inf'), lambda _, built, __: checkpoints.append(built))
    assert checkpoints
    for built in checkpoints:
        assert {p['name'] for p in built['pieces']} == {'cavity', 'core'}
    caught = result['caught'][-1]
    cavity = next(p for p in result['pieces'] if p['name'] == 'cavity')
    assert abs(caught['mm3'] - 0.68) < 1e-5
    assert '0.3400 mm' in caught['note'] and '0.3400 mm' in cavity['note']
    print(caught['name'], caught['mm3'], caught['note'], flush=True)
    print(cavity['name'], cavity['note'], flush=True)
    passed = verify(dict(result, seconds=0.0))

    def with_obstruction(mold, *args):
        lumps = with_tab(mold, *args)
        stop = turned(m.Manifold.cube((0.5, 1, 1)).translate((-1.5, 4, 11)), mold.R) ^ mold.cavity
        mold.cavity -= stop
        return lumps + [stop]

    with patch.object(Mold, 'halves', with_obstruction):
        _, result = initial(triangles(part), PULL, float('inf'), lambda *_: None)
    cavity = next(p for p in result['pieces'] if p['name'] == 'cavity')
    assert cavity['proof'] == 'unproved' and not cavity['moves']
    assert len(result['caught']) == 2 and abs(result['caught'][-1]['mm3'] - 0.68) < 1e-5
    print(cavity['name'], cavity['note'], flush=True)

    exported = Partition.exported

    def without_tab_mesh(state, body):
        if abs(body.volume() - 0.68) < 1e-5:
            raise ValueError('Mesh does not close at STL precision.')
        return exported(state, body)

    with patch.object(Mold, 'halves', with_tab), patch.object(Partition, 'exported', without_tab_mesh):
        _, result = initial(triangles(part), PULL, float('inf'), lambda *_: None)
    cavity = next(p for p in result['pieces'] if p['name'] == 'cavity')
    assert cavity['proof'] == 'unproved' and not cavity['moves'] and not result['caught']
    print(cavity['name'], cavity['note'], flush=True)
    return passed


def diagnose(name):
    shape = engine.read(PARTS / (name + '.step'))[0]
    state = Partition(shape['tri'], PULL, float('inf'))
    mold = state.m
    both = mold.shade[-1] ^ mold.shade[1]
    bare = mold.block - (mold.core + both)
    fins = slight(both - mold.part - union(state.lumps))
    part = state.exported(mold.part)[1]
    print(name, 'fin volume', fins.volume(), flush=True)
    for label, cavity in [('with fins', bare + fins), ('bare', bare)]:
        path = judge_sweep(state.obstacle(cavity), PULL, mold.far, boxes=[state.box(part)])
        bits = sorted((b for b in (path ^ part).decompose() if b.volume() > 0), key=lambda b: -b.volume())
        print(label, judged(path, part), 'overlap', sum(b.volume() for b in bits),
              'tiny overlap', sum(b.volume() for b in bits if b.volume() < strict.MIN_SLIVER), flush=True)
        for b in bits[:6]:
            lo, hi = np.array(b.bounding_box()).reshape(2, 3)
            q = (lo + hi) / 2
            near = np.all(shape['tri'].max(1) >= q - 1.1, axis=1) & np.all(shape['tri'].min(1) <= q + 1.1, axis=1)
            distances = []
            for i, face in enumerate(shape['faces']):
                run = slice(face['first'], face['first'] + face['count'])
                if near[run].any():
                    distance = strict.surface_distance(q[None, :], shape['tri'][run])[0]
                    distances.append((round(float(distance), 4), i, face['kind']))
            print(b.volume(), [lo.round(5).tolist(), hi.round(5).tolist()], 'reach into part',
                  reach(b, part, 2.0), 'nearby STEP faces', sorted(distances)[:3], flush=True)
    return True


def tilted(judge):
    folder = PARTS / 'tilted'
    passed = True
    for case in json.loads((folder / 'cases.json').read_text()):
        step = folder / case['step']
        part = case['parts'][0]
        shape = engine.read(step)[part['solid']]
        built = engine.build(shape['tri'], part['pull'], budget=60, ways=False)
        pieces = [p['name'] for p in built['pieces'] if p['moves']]
        print(case['name'], pieces, len(built['caught']), round(built['seconds'], 3), flush=True)
        passed = (not judge or verify(built, step, part['solid'])) and set(pieces) == {'cavity', 'core'} and passed
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('names', choices=('housing', 'housing-big', 'housing-drafted', 'graze', 'tilted'), nargs='+')
    parser.add_argument('--judge', action='store_true')
    parser.add_argument('--proposals', action='store_true')
    parser.add_argument('--diagnose', action='store_true')
    args = parser.parse_args()
    results = []
    for name in args.names:
        if name == 'graze':
            results.append(graze())
        elif name == 'tilted':
            results.append(tilted(args.judge))
        elif args.diagnose:
            results.append(diagnose(name))
        else:
            results.append(housing(name, args.judge, args.proposals and name == 'housing'))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
