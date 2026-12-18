"""The judge. It trusts nothing an engine says about itself: it reads the meshes and measures.

    python judge.py check <result-folder>            judge one result folder, print JSON
    python judge.py run <engine-folder> [case ...]   run an engine on the test cases and print a scoreboard

An engine folder holds build.cmd, called as:  build.cmd <job.json> <out-folder>
See ../CONTRACT.md for the job and result formats.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from solids import bite, clean, load, sweep, thickness  # noqa: E402

HERE = Path(__file__).resolve().parent
CASES = HERE.parent / 'parts' / 'cases.json'
FILL_LIMIT = 1e-5      # share of the block volume that may be unaccounted for
OVERLAP_LIMIT = 0.01   # mm, deepest overlap allowed between two bodies at rest
OPENING_LIMIT = 0.02   # mm, deepest bite allowed while a piece moves out
TIME_LIMIT = 300       # seconds per case


def judge_part(folder, part):
    """Measure one part's mold. Returns numbers and a list of plain-language problems."""
    problems = []
    try:
        body = load(folder / part['part'])
        block = load(folder / part['block'])
        pieces = [(p, clean(load(folder / p['mesh']))) for p in part['pieces']]
        caught = [(c, clean(load(folder / c['mesh']))) for c in part.get('caught', [])]
    except (ValueError, OSError, KeyError) as error:
        return {'ok': False, 'problems': [f'unreadable result: {error}']}

    # 1. Fill: part + pieces + caught lumps = block.
    total = body.volume() + sum(s.volume() for _, s in pieces) + sum(s.volume() for _, s in caught)
    fill = abs(block.volume() - total)
    if fill > FILL_LIMIT * block.volume():
        problems.append(f'fill: {fill:.3f} mm3 of the block is unaccounted for')
    outside = clean((body + _union([s for _, s in pieces] + [s for _, s in caught])) - block)
    if not outside.is_empty() and thickness(outside) > OVERLAP_LIMIT:
        problems.append(f'fill: {outside.volume():.3f} mm3 lies outside the block')

    # 2. Overlap: no two bodies share space.
    bodies = [('part', body)] + [(p['name'], s) for p, s in pieces] + [(c['name'], s) for c, s in caught]
    worst_overlap = 0.0
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            depth, volume = bite(bodies[i][1], bodies[j][1])
            if depth > worst_overlap:
                worst_overlap = depth
            if depth > OVERLAP_LIMIT:
                problems.append(f'overlap: {bodies[i][0]} and {bodies[j][0]} share {volume:.3f} mm3, {depth:.3f} mm deep')

    # 3. Opening: pieces leave in the listed order. Every move is swept as a solid.
    lo, hi = np.array(block.bounding_box()[:3]), np.array(block.bounding_box()[3:])
    far = 4 * float(np.linalg.norm(hi - lo))
    still_here = {p['name']: s for p, s in pieces}
    fixed = [('part', body)] + [(c['name'], s) for c, s in caught]
    worst_bite, moves_checked = 0.0, 0
    for info, solid in pieces:
        if not info.get('moves'):
            problems.append(f"opening: {info['name']} has no moves")
            continue
        del still_here[info['name']]
        obstacles = fixed + list(still_here.items())
        position = np.zeros(3)
        for k, move in enumerate(info['moves']):
            direction = np.asarray(move['dir'], dtype=float)
            direction /= np.linalg.norm(direction)
            last = k == len(info['moves']) - 1
            length = far if last else float(move['mm'])
            path = sweep(solid.translate(tuple(position)), direction, length)
            moves_checked += 1
            for name, obstacle in obstacles:
                depth, volume = bite(path, obstacle)
                worst_bite = max(worst_bite, depth)
                if depth > OPENING_LIMIT:
                    problems.append(f"opening: {info['name']} move {k + 1} bites {name} by {depth:.3f} mm ({volume:.3f} mm3)")
            position = position + direction * float(move['mm'])

    roles = {}
    for info, _ in pieces:
        roles[info['role']] = roles.get(info['role'], 0) + 1
    return {
        'ok': not problems,
        'problems': problems,
        'fill_mm3': round(fill, 4),
        'overlap_mm': round(worst_overlap, 4),
        'bite_mm': round(worst_bite, 4),
        'pieces': roles,
        'caught': len(caught),
        'caught_mm3': round(float(sum(s.volume() for _, s in caught)), 3),
        'part_mm3': round(body.volume(), 3),
        'moves_checked': moves_checked,
    }


def _union(solids):
    import manifold3d as m
    solids = [s for s in solids if not s.is_empty()]
    if not solids:
        return m.Manifold()
    return solids[0] if len(solids) == 1 else m.Manifold.batch_boolean(solids, m.OpType.Add)


def check(folder):
    folder = Path(folder)
    try:
        doc = json.loads((folder / 'mold.json').read_text(encoding='utf-8'))
        parts = doc['parts']
    except (OSError, ValueError, KeyError) as error:
        return {'ok': False, 'problems': [f'no usable mold.json: {error}'], 'parts': []}
    results = [dict(name=p.get('name', '?'), **judge_part(folder, p)) for p in parts]
    return {'ok': all(r['ok'] for r in results), 'parts': results}


def run(engine, wanted):
    engine = Path(engine).resolve()
    cases = json.loads(CASES.read_text(encoding='utf-8'))
    rows = []
    for case in cases:
        if wanted and case['name'] not in wanted:
            continue
        out = engine / 'out' / case['name']
        out.mkdir(parents=True, exist_ok=True)
        job = out / 'job.json'
        job.write_text(json.dumps({'step': str((CASES.parent / case['step']).resolve()), 'parts': case['parts']}, indent=1))
        started = time.perf_counter()
        try:
            done = subprocess.run(['cmd', '/c', str(engine / 'build.cmd'), str(job), str(out)], cwd=engine,
                                  capture_output=True, text=True, timeout=TIME_LIMIT)
            seconds = time.perf_counter() - started
            if done.returncode:
                tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ['']
                result = {'ok': False, 'problems': [f'build failed: {tail[0][:200]}'], 'parts': []}
            else:
                result = check(out)
        except subprocess.TimeoutExpired:
            seconds = TIME_LIMIT
            result = {'ok': False, 'problems': [f'no result within {TIME_LIMIT} s'], 'parts': []}
        rows.append(dict(case=case['name'], seconds=round(seconds, 2), expect=case.get('expect', ''), **result))
        _print_row(rows[-1])
    (engine / 'scoreboard.json').write_text(json.dumps(rows, indent=1))
    passed = sum(r['ok'] for r in rows)
    caught = sum(p.get('caught_mm3', 0) for r in rows for p in r['parts'])
    print(f"\n{passed}/{len(rows)} cases pass | total still caught {caught:.1f} mm3 | total time {sum(r['seconds'] for r in rows):.1f} s")
    return 0 if passed == len(rows) else 1


def _print_row(row):
    print(f"{'PASS' if row['ok'] else 'FAIL'}  {row['case']:<18} {row['seconds']:>6.2f} s", end='')
    for p in row['parts']:
        if 'pieces' in p:
            print(f"  | {p['name']}: {p['pieces']} caught {p['caught']} ({p['caught_mm3']} mm3) "
                  f"fill {p['fill_mm3']} overlap {p['overlap_mm']} bite {p['bite_mm']}", end='')
    print()
    for problem in row.get('problems', []) + [x for p in row['parts'] for x in p.get('problems', [])]:
        print('      -', problem)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'check':
        report = check(sys.argv[2])
        print(json.dumps(report, indent=1))
        sys.exit(0 if report['ok'] else 1)
    if len(sys.argv) >= 3 and sys.argv[1] == 'run':
        sys.exit(run(sys.argv[2], set(sys.argv[3:])))
    print(__doc__)
    sys.exit(2)
