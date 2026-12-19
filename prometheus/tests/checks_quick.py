"""Quick-mold checks (prometheus/engine/quick): the head-to-head judge's pull and caught checks on the test parts,
the cold time on the housing, the lump meshes and the card, and the pictures.

The scoring is the judge's own (judge_quick.py, the quick-mold head-to-head of 18 December 2026), on the same
cases: the official nine and the hard parts under swarm/, and the tilted copies under parts/quick/tilted/. The
floors are Codex Sol's prototype's scores there, which the module must not fall below:

    pull:   the engineer's pull axis in the top three on 44 of 44, first on 42
    caught: total within 30 % on 65 of 67, count within one on 67 of 67, big lumps found 125 of 138

The caught check compares with the exact engine's lumps. `quick` reads them from parts/quick/exact.json (written
by the exact engine with `--reference` below); `full` builds them again with the exact engine and fails if the
stored file no longer matches, so a changed engine cannot leave a stale reference behind.

    python -B prometheus/tests/checks_quick.py --reference      rebuild parts/quick/exact.json (about a minute)
"""
import json
import math
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import Fail, need, scratch  # noqa: E402

PARTS = HERE / 'parts' / 'quick'
REFERENCE = PARTS / 'exact.json'
CASEFILES = [ROOT / 'swarm' / 'hard-parts' / 'hard-g' / 'cases.json', ROOT / 'swarm' / 'parts' / 'cases.json',
             ROOT / 'swarm' / 'hard-parts' / 'hard-f' / 'cases.json', PARTS / 'tilted' / 'cases.json']
HOUSING = PARTS / 'housing.step'
FLOORS = dict(top3=44, top1=42, volume=65, count=67, big=125)
COLD_LIMIT = 2.0        # seconds, the draft with its STEP read, fresh process: what open_file waits for
WORKERS = 6


def cases():
    """The judge's cases: name, step, solid, pull, engineer (scored for the pull), tilted."""
    out = []
    for f in CASEFILES:
        for c in json.loads(f.read_text(encoding='utf-8')):
            for p in c['parts']:
                out.append(dict(name=c['name'] + (f"#{p['solid']}" if len(c['parts']) > 1 else ''),
                                step=str((f.parent / c['step']).resolve()), solid=p['solid'], pull=p['pull'],
                                engineer=('hard-f' not in str(f)) and not c['name'].endswith('-odd'),
                                tilted=c['name'].endswith('-tilted')))
    return out


def _angle(a, b):
    a, b = [[v / math.sqrt(sum(w * w for w in x)) for v in x] for x in (a, b)]
    return math.degrees(math.acos(min(1.0, abs(sum(p * q for p, q in zip(a, b))))))


# ---------------------------------------------------------------------------------------------------------------
# Work done in worker processes (cases are independent; six processes keep the quick run short).

def _work(kind, rows):
    out = []
    if kind == 'exact':
        from prometheus import engine
    else:
        from prometheus.engine.quick import quick
    for c in rows:
        try:
            if kind == 'pull':
                r = quick(c['step'], solid=c['solid'], pull=None, budget=2.0)
                out.append(dict(name=c['name'], pull=r['pull'], dirs=[p['dir'] for p in r['pulls']]))
            elif kind == 'caught':
                r = quick(c['step'], solid=c['solid'], pull=c['pull'], budget=2.0)
                out.append(dict(name=c['name'], lumps=[(l['mm3'], l['at']) for l in r['lumps']]))
            else:
                tri = engine.read(c['step'])[c['solid']]['tri']
                built = engine.build(tri, c['pull'], budget=30.0, ways=False)
                out.append(dict(name=c['name'], lumps=[(round(e['mm3'], 2), [round(v, 4) for v in e['at']])
                                                       for e in built['caught']]))
        except Exception as error:      # a crash is a result, as in the judge
            out.append(dict(name=c['name'], error=f'{type(error).__name__}: {error}'[:300]))
    return out


def _parallel(kind, rows):
    """Run `kind` on the rows in WORKERS fresh processes; one dict per row, by name."""
    folder = Path(tempfile.mkdtemp(prefix='quick-check-'))
    chunks = [rows[i::WORKERS] for i in range(WORKERS) if rows[i::WORKERS]]

    def one(i):
        job = folder / f'{kind}-{i}.json'
        job.write_text(json.dumps(chunks[i]), encoding='utf-8')
        done = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--worker', kind, str(job)],
                              capture_output=True, text=True, cwd=str(ROOT), timeout=900)
        try:
            return json.loads(done.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            raise Fail(f'a {kind} worker gave no answer: {(done.stderr or done.stdout)[-300:]}')

    with ThreadPoolExecutor(len(chunks)) as pool:
        answers = [row for part in pool.map(one, range(len(chunks))) for row in part]
    for job in folder.iterdir():
        job.unlink()
    folder.rmdir()
    return {row['name']: row for row in answers}


# ---------------------------------------------------------------------------------------------------------------
# The checks.

def pull(ctx):
    rows = [c for c in cases() if c['engineer']]
    seen, unique = set(), []
    for c in rows:                      # one per part and solid, as the judge does
        if (c['step'], c['solid']) not in seen:
            seen.add((c['step'], c['solid']))
            unique.append(c)
    got = _parallel('pull', unique)
    top1 = top3 = 0
    missed = []
    for c in unique:
        r = got[c['name']]
        need('error' not in r, f"{c['name']}: the quick mold crashed: {r.get('error')}")
        angles = [_angle(d, c['pull']) for d in r['dirs']] or [_angle(r['pull'], c['pull'])]
        top1 += _angle(r['pull'], c['pull']) < 5
        if any(a < 5 for a in angles[:3]):
            top3 += 1
        else:
            missed.append(c['name'])
    need(top3 >= FLOORS['top3'] and top1 >= FLOORS['top1'],
         f'engineer\'s pull in the top three on {top3} of {len(unique)} (floor {FLOORS["top3"]}), first on {top1} '
         f'(floor {FLOORS["top1"]}); missed: {", ".join(missed) or "none"}')
    return f'engineer\'s pull first on {top1} of {len(unique)}, in the top three on {top3} (floors {FLOORS["top1"]}, {FLOORS["top3"]})'


def _score(c, quick_row, exact_lumps):
    q = [(float(v), [float(x) for x in a]) for v, a in quick_row['lumps']]
    ex = [(float(v), [float(x) for x in a]) for v, a in exact_lumps]
    total, qt = sum(v for v, _ in ex), sum(v for v, _ in q)
    big = [(v, a) for v, a in ex if v > 0.05 * total]
    found = sum(1 for v, a in big
                if any(math.dist(a, qa) <= max(2.0, v ** (1 / 3)) for _, qa in q))
    return dict(volume=(total == 0 and qt < 1.0) or (total > 0 and abs(qt - total) <= 0.3 * total),
                count=abs(len(q) - len(ex)) <= 1, big=found, big_total=len(big))


def caught(ctx):
    rows = cases()
    stored = json.loads(REFERENCE.read_text(encoding='utf-8'))
    source = 'exact.json'
    if ctx.get('full'):
        live = _parallel('exact', rows)
        stale = [c['name'] for c in rows
                 if ('error' in live[c['name']]) != (stored[c['name']].get('error') is not None)
                 or ('error' not in live[c['name']] and not _same_lumps(live[c['name']]['lumps'], stored[c['name']]['lumps']))]
        need(not stale, f'exact.json no longer matches the exact engine on {", ".join(stale[:5])}; '
                        'rebuild it with python -B prometheus/tests/checks_quick.py --reference')
        source = 'the exact engine, rebuilt now, and exact.json agrees'
    got = _parallel('caught', rows)
    tally = dict(volume=0, count=0, big=0, big_total=0, scored=0)
    misses = []
    for c in rows:
        r = got[c['name']]
        need('error' not in r, f"{c['name']}: the quick mold crashed: {r.get('error')}")
        ref = stored[c['name']]
        if ref.get('error'):
            continue                    # the exact engine cannot build it; the judge does not score it either
        s = _score(c, r, ref['lumps'])
        tally['scored'] += 1
        for k in ('volume', 'count', 'big', 'big_total'):
            tally[k] += s[k]
        if not (s['volume'] and s['count']):
            misses.append(c['name'])
    n = tally['scored']
    need(tally['volume'] >= FLOORS['volume'] and tally['count'] >= FLOORS['count'] and tally['big'] >= FLOORS['big'],
         f"caught volume right on {tally['volume']} of {n} (floor {FLOORS['volume']}), count on {tally['count']} "
         f"(floor {FLOORS['count']}), big lumps {tally['big']} of {tally['big_total']} (floor {FLOORS['big']}); "
         f"off: {', '.join(misses[:6])}")
    return (f"against {source}: volume right on {tally['volume']} of {n}, count on {tally['count']}, "
            f"big lumps found {tally['big']} of {tally['big_total']} (floors {FLOORS['volume']}, {FLOORS['count']}, {FLOORS['big']})")


def _same_lumps(a, b):
    if len(a) != len(b):
        return False
    return abs(sum(v for v, _ in a) - sum(v for v, _ in b)) <= 1.0


def cold(ctx):
    """The draft on the housing in a fresh process, its STEP read included: what open_file waits for. The import
    (numpy and the engine package, which the app has loaded long before) is timed and reported beside it."""
    code = ('import time; t0 = time.perf_counter(); from prometheus.engine.quick import quick; '
            't1 = time.perf_counter(); r = quick(%r); t2 = time.perf_counter(); '
            'print(t1 - t0, t2 - t1, len(r["lumps"]), r["pull"])' % str(HOUSING))
    runs = []
    for _ in range(3):                  # best of three fresh processes: one cold run is noisy on a busy machine
        try:
            done = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True,
                                  cwd=str(ROOT), timeout=120)
        except subprocess.TimeoutExpired:
            raise Fail('a fresh process importing the module and drafting the housing did not finish in 120 s '
                       '(it takes about 1.5 s alone: is the machine out of memory or busy?)')
        need(done.returncode == 0, f'the cold run failed: {done.stderr[-300:]}')
        imp, draft, lumps, _ = done.stdout.split(maxsplit=3)
        runs.append((float(draft), float(imp), int(lumps)))
    draft, imp, lumps = min(runs)
    need(lumps == 11, f'the housing gave {lumps} lumps, not 11')
    need(draft < COLD_LIMIT, f'housing draft, cold read included, {draft:.2f} s in the best of 3 fresh processes, '
                             f'over the {COLD_LIMIT} s open_file waits (import {imp:.2f} s besides)')
    return (f'housing, best of 3 fresh processes: draft {draft:.2f} s with its STEP read (limit {COLD_LIMIT} s), '
            f'11 lumps; import {imp:.2f} s besides, which the app pays once at start')


def stl_facts(path):
    """(triangles, closed, volume in mm3) of a binary STL; raises Fail when the file is not a valid binary STL."""
    import numpy as np
    data = Path(path).read_bytes()
    need(len(data) >= 84, f'{Path(path).name} is shorter than an STL header')
    n = int.from_bytes(data[80:84], 'little')
    need(len(data) == 84 + 50 * n, f'{Path(path).name}: {len(data)} bytes for {n} triangles')
    record = np.frombuffer(data, dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')], count=n, offset=84)
    tri = record['v'].astype(float)
    need(np.all(np.isfinite(tri)), f'{Path(path).name} has coordinates that are not numbers')
    twice = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    need(np.all(np.linalg.norm(twice, axis=1) > 1e-9), f'{Path(path).name} has a degenerate triangle')
    _, ids = np.unique(np.round(tri.reshape(-1, 3), 4), axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3).astype(np.int64)
    m = int(ids.max()) + 1
    forward = np.sort(np.concatenate([ids[:, i] * m + ids[:, (i + 1) % 3] for i in range(3)]))
    backward = np.sort(np.concatenate([ids[:, (i + 1) % 3] * m + ids[:, i] for i in range(3)]))
    closed = bool(np.array_equal(forward, backward))
    volume = float(np.einsum('ij,ij->i', tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6)
    return n, closed, volume


def meshes_and_card(ctx):
    import numpy as np
    from prometheus.engine.quick import card, quick, write_meshes
    r = quick(str(HOUSING))
    json.dumps(r)                       # what the app sends on must be plain JSON
    for key in ('pull', 'pulls', 'lumps', 'seconds', 'triangles', 'approximate'):
        need(key in r, f'the result has no {key}')
    need(r['approximate'] is True, 'the result is not marked approximate')
    for p in r['pulls']:
        need(all(k in p for k in ('dir', 'caught_mm3', 'lumps', 'note')), f'a ranked pull lacks a field: {p}')
    for lump in r['lumps']:
        need(all(k in lump for k in ('name', 'at', 'mm3', 'feature', 'action', 'as_decision', 'n')),
             f'a lump lacks a field: {sorted(lump)}')
        need(all(k in lump['action'] for k in ('kind', 'dir', 'frees')), f"a lump's action lacks a field")
    names = [lump['name'] for lump in r['lumps']]
    need(all(n and not n[-1].isdigit() for n in names), f'a lump name carries a number (n is its number): {names}')
    need([lump['n'] for lump in r['lumps']] == list(range(1, len(names) + 1)),
         f"the lumps are not numbered 1 to {len(names)} in list order: {[lump['n'] for lump in r['lumps']]}")
    folder = scratch('quick-meshes-')
    write_meshes(r, folder)
    worst = 0.0
    for i, lump in enumerate(r['lumps']):
        need(lump.get('mesh') == f'draft-{i + 1}.stl', f"lump {i + 1}'s mesh is {lump.get('mesh')}")
        n, closed, volume = stl_facts(folder / lump['mesh'])
        need(closed, f"{lump['mesh']} is not closed")
        worst = max(worst, abs(volume - lump['mm3']) / lump['mm3'])
    need(worst < 0.005, f'a lump mesh encloses a volume {worst:.1%} away from its mm3')
    text = card(r, 'housing.step', None)
    lines = text.splitlines()
    need(len(lines) <= 40 and max(map(len, lines)) <= 220, f'the card is {len(lines)} lines, widest {max(map(len, lines))}')
    need(lines[-1].startswith('This is a draft from a grid of about') and lines[-1].endswith('nothing here is proved.'),
         f'the card does not end with the draft line: {lines[-1]}')
    for lump in r['lumps']:
        need(any(line.lstrip().startswith(f"{lump['n']}. ") for line in lines), f"the card has no line {lump['n']}")
    for word in ('snap ledge', 'side hole', 'side window', 'USB-like side slot'):
        need(word in text, f'the card does not name the {word}')
    detail = (f"housing: {len(r['lumps'])} closed STLs, volumes within {worst:.2%} of mm3; card {len(lines)} lines "
              f"names the snap ledges, side holes, window and slot")
    if ctx.get('full'):
        from prometheus import engine
        shape = engine.read(str(HOUSING))[0]
        from prometheus.engine.quick import from_triangles
        t = time.perf_counter()
        quick_from = from_triangles(shape['tri'], faces=shape['faces'])
        t_r = time.perf_counter() - t
        need(np.allclose(quick_from['pull'], r['pull'], atol=1e-6) and len(quick_from['lumps']) == len(r['lumps']),
             f"from_triangles gave pull {quick_from['pull']} and {len(quick_from['lumps'])} lumps")
        need([l['name'] for l in quick_from['lumps']] == names, 'from_triangles names the lumps differently')
        detail += f"; from_triangles on engine.read's triangles agrees ({t_r:.2f} s)"
    return detail


def pictures(ctx):
    import numpy as np
    import checks_quick_pictures as cp
    with np.load(cp.FIXTURE, allow_pickle=False) as data:
        tri, pull_, lumps = data['triangles'], data['pull'], json.loads(str(data['lumps']))
    result = cp.check(tri, pull_, lumps, scratch('quick-pictures-'))
    return f"four views of the housing fixture drawn and checked in {result['draw_s']:.2f} s (limit 3 s)"


def write_reference():
    rows = cases()
    live = _parallel('exact', rows)
    stored = {c['name']: dict(step=str(Path(c['step']).relative_to(ROOT)).replace('\\', '/'), solid=c['solid'],
                              pull=c['pull'], lumps=live[c['name']].get('lumps', []),
                              error=live[c['name']].get('error')) for c in rows}
    REFERENCE.write_text(json.dumps(stored, indent=1), encoding='utf-8', newline='\n')
    failed = [k for k, v in stored.items() if v['error']]
    print(f'{len(stored)} cases written to {REFERENCE.relative_to(ROOT)}; the exact engine failed on {failed}')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        print(json.dumps(_work(sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')))))
    elif sys.argv[1:2] == ['--reference']:
        write_reference()
    else:
        print(__doc__)
