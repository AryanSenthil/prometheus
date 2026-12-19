"""Measure the synthetic part families: the quick mold (cold, a fresh process per part) and the exact engine (one
build per part at the engineer's pull). Results go to prometheus/reports/parts-measured.json (merged by key).

    python -B prometheus/tests/parts/make/measure.py quick [--quick incoming/sol] [names...]
    python -B prometheus/tests/parts/make/measure.py exact [--budget 120] [names...]

--quick names the folder holding Codex Sol's quickmold.py and stepmesh.py (the prototype staged for this round);
when the folder is missing, prometheus.engine.quick is used if it exists. Run from the repository folder.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FAMILIES = HERE.parent / 'families'
OUT = ROOT / 'prometheus' / 'reports' / 'parts-measured.json'


def cases(names):
    found = json.loads((FAMILIES / 'cases.json').read_text())
    return [c for c in found if not names or c['name'] in names]


def same_axis(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return bool(abs(float(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b))) > 0.999)


def merge(section, rows):
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    data.setdefault(section, {}).update(rows)
    OUT.write_text(json.dumps(data, indent=1) + '\n')


def _lumps(found):
    return [dict(name=l['name'], at=[round(v, 2) for v in l['at']], mm3=round(float(l['mm3']), 2),
                 feature=l.get('feature'), action=l['action'].get('kind'),
                 dir=[round(v, 3) for v in l['action'].get('dir') or []] or None) for l in found]


def quick_one(name, folder):
    """In a fresh process: the quick mold's own pull, then the engineer's pull if different."""
    folder = ROOT / folder
    if (folder / 'quickmold.py').exists():
        sys.path.insert(0, str(folder))
        from quickmold import quick
        source = folder.relative_to(ROOT).as_posix() + '/quickmold.py'
    else:
        sys.path.insert(0, str(ROOT))
        from prometheus.engine.quick import quick
        source = 'prometheus.engine.quick'
    case = cases([name])[0]
    step = str(FAMILIES / case['step'])
    pull = case['parts'][0]['pull']
    t0 = time.perf_counter()
    own = quick(step)
    wall = time.perf_counter() - t0
    row = dict(source=source, cold_seconds=round(wall, 2), seconds={k: round(v, 3) for k, v in own['seconds'].items()},
               triangles=own['triangles'], pull=[round(v, 4) for v in own['pull']],
               pull_is_engineers=same_axis(own['pull'], pull),
               pulls=[dict(dir=[round(v, 3) for v in p['dir']], caught_mm3=p.get('caught_mm3'), lumps=p.get('lumps'),
                           note=p.get('note')) for p in own['pulls']],
               engineer_rank=next((i + 1 for i, p in enumerate(own['pulls']) if same_axis(p['dir'], pull)), None),
               lumps=len(own['lumps']), lump_list=_lumps(own['lumps']))
    if not row['pull_is_engineers']:
        t1 = time.perf_counter()
        at = quick(step, pull=pull)
        row['at_engineers_pull'] = dict(seconds=round(time.perf_counter() - t1, 2), lumps=len(at['lumps']),
                                        lump_list=_lumps(at['lumps']))
    print(json.dumps(row, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def run_quick(names, folder):
    rows = {}
    for c in cases(names):
        p = subprocess.run([sys.executable, '-B', str(Path(__file__)), 'quick-one', c['name'], '--quick', folder],
                           capture_output=True, text=True, cwd=ROOT)
        line = [s for s in p.stdout.splitlines() if s.startswith('{')]
        if p.returncode or not line:
            rows[c['name']] = dict(error=(p.stderr or p.stdout)[-600:])
            print(c['name'], 'FAILED', rows[c['name']]['error'], flush=True)
            continue
        r = json.loads(line[-1])
        rows[c['name']] = r
        eng = r.get('at_engineers_pull', {}).get('lumps', r['lumps'] if r['pull_is_engineers'] else None)
        print(f"{c['name']}: {r['triangles']} tri, cold {r['cold_seconds']} s, pull {r['pull']} "
              f"(engineer's: {r['pull_is_engineers']}, rank {r['engineer_rank']}), lumps {r['lumps']}, "
              f"lumps at engineer's pull {eng}, expected {c['expected_lumps']}", flush=True)
    merge('quick', rows)


def run_exact(names, budget):
    sys.path.insert(0, str(ROOT))
    from prometheus import engine
    for c in cases(names):
        step = str(FAMILIES / c['step'])
        pull = c['parts'][0]['pull']
        t0 = time.perf_counter()
        tri = engine.read(step)[0]['tri']
        t1 = time.perf_counter()
        b = engine.build(tri, pull, budget=budget, ways=False)
        t2 = time.perf_counter()
        caught = b.get('caught', [])
        timed_out = any(engine.TIMEOUT in (l.get('note') or '') for l in caught)
        row = dict(budget=budget, read_seconds=round(t1 - t0, 2), build_seconds=round(t2 - t1, 2),
                   triangles=int(len(tri)), pull=pull, timed_out=timed_out, lumps=len(caught),
                   caught_mm3=round(sum(float(l.get('mm3', 0)) for l in caught), 1),
                   lump_list=[dict(name=l.get('name'), at=[round(float(v), 2) for v in l.get('at', [])],
                                   mm3=round(float(l.get('mm3', 0)), 2), note=(l.get('note') or '')[:160])
                              for l in caught])
        merge('exact', {c['name']: row})
        print(f"{c['name']}: read {row['read_seconds']} s, build {row['build_seconds']} s (budget {budget}), "
              f"lumps {row['lumps']}, caught {row['caught_mm3']} mm3, timed out {timed_out}, "
              f"expected {c['expected_lumps']}", flush=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    folder, budget = 'incoming/sol', 120.0
    if '--quick' in args:
        i = args.index('--quick'); folder = args[i + 1]; del args[i:i + 2]
    if '--budget' in args:
        i = args.index('--budget'); budget = float(args[i + 1]); del args[i:i + 2]
    mode, names = args[0], args[1:]
    if mode == 'quick-one':
        quick_one(names[0], folder)
    elif mode == 'quick':
        run_quick(names, folder)
    elif mode == 'exact':
        run_exact(names, budget)
    else:
        raise SystemExit(__doc__)
