"""Run the engine on the hard-g parts and judge every result with the strict judge.

    python -B swarm/hard-parts/hard-g/run.py                     every case, four at a time, then summary.json
    python -B swarm/hard-parts/hard-g/run.py <case> [<case> ...] those cases, one after another, in this process
    python -B swarm/hard-parts/hard-g/run.py --one <case> <label> one build again (label as in out/<case>/<label>/)
    python -B swarm/hard-parts/hard-g/run.py --summary           rebuild summary.json from out/*/results.json

For each case (named pull and -odd pull): halves with ways deferred (`fast`), halves with ways (`halves`) and
guess (`guess`); then each caught lump freed alone by its first offered way (`free-<lump>`); and on the named pull
the engineer's decision sets from decisions.json (`dec-<n>`). Every result folder holds job.json, so it can also be
rebuilt from the command line:

    prometheus\\engine\\build.cmd out\\<case>\\<label>\\job.json <new-folder>
    python -B swarm\\judge\\strict.py check <new-folder> out\\<case>\\<label>\\job.json

Builds run in one long-lived process with the engine imported (as the app does); seconds are measured around
engine.build() from outside, and the engine's own figure is kept too.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'swarm' / 'judge'))
PY = sys.executable          # run this file with the project's own Python (.venv), which has the packages

CASES = json.loads((HERE / 'cases.json').read_text())
DECISIONS = json.loads((HERE / 'decisions.json').read_text())


def lump_rows(built_caught):
    return [dict(name=c['name'], mm3=round(float(c.get('mm3', 0)), 2), at=c.get('at'),
                 ways=[{k: (round(v, 3) if isinstance(v, float) else v) for k, v in w.items()} for w in c.get('ways', [])],
                 note=c.get('note', '')) for c in built_caught]


def one_build(engine, strict, case, label, solids, pull, decisions=(), guess=False, ways=True):
    out = HERE / 'out' / case['name'] / label
    out.mkdir(parents=True, exist_ok=True)
    for old in out.rglob('*'):
        if old.is_file():
            old.unlink()
    part = dict(solid=0, name='part', pull=pull)
    if decisions:
        part['decisions'] = list(decisions)
    if guess:
        part['guess'] = True
    if not ways:
        part['ways'] = False
    job = dict(step=str((HERE / case['step']).resolve()), parts=[part])
    (out / 'job.json').write_text(json.dumps(job, indent=1))
    row = dict(case=case['name'], label=label, decisions=list(decisions), guess=guess, ways=ways)
    try:
        t = time.perf_counter()
        built = engine.build(solids[0]['tri'], pull, list(decisions), guess=guess, ways=ways)
        row['seconds'] = round(time.perf_counter() - t, 3)
        row['engine_seconds'] = round(float(built.get('seconds', 0)), 3)
        entry = engine.save(built, out, 'part')
        (out / 'mold.json').write_text(json.dumps(dict(format='prometheus-mold-3', engine='prometheus', parts=[entry]), indent=1))
    except Exception as error:      # a crash is a finding
        row.update(crashed=f'{type(error).__name__}: {error}', ok=False)
        return row, None
    t = time.perf_counter()
    verdict = strict.check(out, job)
    row['judge_seconds'] = round(time.perf_counter() - t, 2)
    p = verdict['parts'][0] if verdict.get('parts') else {}
    row.update(ok=verdict['ok'], problems=verdict.get('problems', []) + p.get('problems', []),
               pieces=[dict(name=x['name'], role=x['role'], moves=x['moves'], by=x.get('by'), step=x.get('step'),
                            forms=x.get('forms')) for x in entry['pieces']],
               caught=lump_rows(built['caught']), caught_mm3=round(sum(float(c.get('mm3', 0)) for c in built['caught']), 2),
               judge_caught_mm3=p.get('caught_mm3'), judge=dict((k, p.get(k)) for k in ('fill_mm3', 'overlap_mm', 'bite_mm', 'pieces')),
               made=[{k: (round(v, 2) if isinstance(v, float) else v) for k, v in d.items()} for d in entry.get('decisions', [])])
    return row, built


def safe(label):
    return re.sub(r'[^a-z0-9.-]+', '-', label.lower()).strip('-')[:60]


def run_case(engine, strict, case):
    solids = engine.read(str((HERE / case['step']).resolve()))
    pull = case['parts'][0]['pull']
    rows = []
    fast, fast_built = one_build(engine, strict, case, 'fast', solids, pull, ways=False)
    if fast_built is not None:
        t = time.perf_counter()
        found = engine.ways(fast_built)
        fast['deferred_ways'] = dict(status=found['status'], seconds=round(time.perf_counter() - t, 3),
                                     counts={k: len(v) for k, v in found['ways'].items()})
    rows.append(fast)
    halves, _ = one_build(engine, strict, case, 'halves', solids, pull)
    rows.append(halves)
    rows.append(one_build(engine, strict, case, 'guess', solids, pull, guess=True)[0])
    for lump in (halves.get('caught') or [])[:8]:
        if lump['ways'] and lump['at']:
            w = lump['ways'][0]
            d = dict(kind=w['kind'], at=lump['at'], dir=w['dir'])
            if w.get('step_mm') is not None:
                d['step_mm'] = w['step_mm']
            r, _ = one_build(engine, strict, case, f"free-{lump['name']}", solids, pull, [d])
            r['offered'] = w
            rows.append(r)
    if not case['name'].endswith('-odd'):
        for i, (name, decisions) in enumerate(DECISIONS.get(case['name'], {}).items()):
            r, _ = one_build(engine, strict, case, f'dec-{i}', solids, pull, decisions)
            r['set'] = name
            rows.append(r)
    folder = HERE / 'out' / case['name']
    (folder / 'results.json').write_text(json.dumps(rows, indent=1))
    for r in rows:
        print(f"{'PASS' if r.get('ok') else 'FAIL'} {r['case']:<22} {r['label']:<16} {r.get('seconds', '-'):>7} s "
              f"caught {r.get('caught_mm3', '-')} ({len(r.get('caught') or [])} lumps) "
              f"{r.get('crashed', '')} {' | '.join(p[:120] for p in r.get('problems') or [])}", flush=True)
    return rows


def summary():
    rows = []
    for case in CASES:
        f = HERE / 'out' / case['name'] / 'results.json'
        if f.exists():
            rows += json.loads(f.read_text())
    (HERE / 'summary.json').write_text(json.dumps(rows, indent=1))
    print(f"{sum(bool(r.get('ok')) for r in rows)}/{len(rows)} results pass the strict judge")


def main(argv):
    if argv[:1] == ['--summary']:
        return summary()
    if argv[:1] == ['--one']:
        from prometheus import engine
        import strict
        case = next(c for c in CASES if c['name'] == argv[1])
        job = json.loads((HERE / 'out' / case['name'] / argv[2] / 'job.json').read_text())
        p = job['parts'][0]
        solids = engine.read(job['step'])
        row, _ = one_build(engine, strict, case, argv[2], solids, p['pull'], p.get('decisions', []),
                           p.get('guess', False), p.get('ways', True))
        print(json.dumps(row, indent=1))
        return
    if argv:
        from prometheus import engine
        import strict
        for name in argv:
            run_case(engine, strict, next(c for c in CASES if c['name'] == name))
        return
    names = [c['name'] for c in CASES]
    groups = [names[i::4] for i in range(4)]
    procs = [subprocess.Popen([PY, '-B', __file__, *g], stdout=open(HERE / f'log-{i}.txt', 'w'), stderr=subprocess.STDOUT)
             for i, g in enumerate(groups)]
    for p in procs:
        p.wait()
    summary()


if __name__ == '__main__':
    main(sys.argv[1:])
