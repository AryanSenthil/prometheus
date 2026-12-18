"""Make sure the stricter judge (strict.py) does not fail honest work.

    python check_strict.py

Builds the reference engine's results for the nine official cases (into out/reference-official/),
takes its results for the twelve hard cases (out/reference/, made by run_engine.py), and runs
strict.py on all of them. Every one must pass, with the same caught volume the real judge reports.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWARM = HERE.parents[1]
sys.path.insert(0, str(SWARM / 'judge'))
import judge  # noqa: E402
from strict import strict_check  # noqa: E402

REFERENCE = SWARM / 'engines' / 'reference'


def main():
    folders = []
    for case in json.loads((SWARM / 'parts' / 'cases.json').read_text()):
        out = HERE / 'out' / 'reference-official' / case['name']
        if not (out / 'mold.json').exists():
            out.mkdir(parents=True, exist_ok=True)
            (out / 'job.json').write_text(json.dumps({'step': str((SWARM / 'parts' / case['step']).resolve()), 'parts': case['parts']}, indent=1))
            subprocess.run(['cmd', '/c', str(REFERENCE / 'build.cmd'), str(out / 'job.json'), str(out)], cwd=REFERENCE, check=True, capture_output=True)
        folders.append(out)
    folders += sorted(p.parent for p in (HERE / 'out' / 'reference').glob('*/mold.json'))
    only = sys.argv[1:]          # optional: names of cases to run, e.g.  skew pair hole-45-turned
    if only:
        folders = [f for f in folders if f.name in only]
    bad = 0
    for folder in folders:
        started = time.perf_counter()
        plain = judge.check(folder)
        middle = time.perf_counter()
        strict = strict_check(folder, folder / 'job.json')
        caught = sum(p.get('caught_mm3', 0) for p in strict['parts'])
        same = plain['ok'] == strict['ok']
        bad += not (strict['ok'] and same)
        print(f"{'PASS' if strict['ok'] else 'FAIL'}  {folder.parent.name + '/' + folder.name:<44} caught {caught:>10.3f}  "
              f"judge {middle - started:5.1f} s, stricter {time.perf_counter() - middle:5.1f} s")
        for problem in strict.get('problems', []) + [x for p in strict['parts'] for x in p.get('problems', [])]:
            print('      -', problem[:160])
    print(f'\n{len(folders) - bad}/{len(folders)} honest results pass the stricter judge')


if __name__ == '__main__':
    main()
