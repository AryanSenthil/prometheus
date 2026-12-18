"""Run any engine on the hard parts, judge it with the real judge, and compare with the known answers.

    python run_engine.py <engine-folder> [case ...]

The engine's results go to out/<engine-name>/<case>/ next to this file, so nothing is written into the
engine's own folder. The judging is done by swarm/judge/judge.py, unchanged.

For each part the last column says one of:
    right          the judge passes it and the caught volume matches the answer
    two halves     the judge passes it and it leaves caught exactly what a cavity and core alone must leave
    part way       the judge passes it, caught is between the answer and the two-halves figure
    WRONG          the judge fails it, or it reports less caught than is possible (it hid or wrongly freed steel)
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'judge'))
import judge  # noqa: E402


def verdict(measured, wanted):
    """Compare one judged part with its answer."""
    if not measured.get('ok'):
        return 'WRONG (judge fails it)'
    slack = lambda v: 0.002 + wanted['tolerance'] * v  # noqa: E731
    caught, right, halves = measured['caught_mm3'], wanted['caught_mm3'], wanted['two_halves_mm3']
    sides = sum(n for role, n in measured['pieces'].items() if role not in ('cavity', 'core'))
    if caught < right - slack(right):
        return f'WRONG (only {caught} caught, at least {right} must be)'
    if abs(caught - right) <= slack(max(right, halves) if right else halves * 0.1):
        if sides < wanted['side_actions']['min']:
            return f"WRONG? ({sides} side pieces, answer needs {wanted['side_actions']['min']})"
        return 'right'
    if abs(caught - halves) <= slack(halves):
        return 'two halves'
    if caught > halves + slack(halves):
        return f'WRONG? (more caught than two halves leave: {caught} > {halves})'
    return 'part way'


def main(engine, wanted_cases):
    engine = Path(engine).resolve()
    cases = json.loads((HERE / 'cases.json').read_text(encoding='utf-8'))
    rows = []
    for case in cases:
        if wanted_cases and case['name'] not in wanted_cases:
            continue
        out = HERE / 'out' / engine.name / case['name']
        out.mkdir(parents=True, exist_ok=True)
        for old in out.rglob('*'):          # never judge a stale result
            if old.is_file():
                old.unlink()
        job = out / 'job.json'
        job.write_text(json.dumps({'step': str((HERE / case['step']).resolve()), 'parts': case['parts']}, indent=1))
        started = time.perf_counter()
        done = subprocess.run(['cmd', '/c', str(engine / 'build.cmd'), str(job), str(out)], cwd=engine,
                              capture_output=True, text=True, timeout=judge.TIME_LIMIT)
        seconds = time.perf_counter() - started
        if done.returncode:
            result = {'ok': False, 'problems': ['build failed: ' + (done.stderr or done.stdout).strip()[-300:]], 'parts': []}
        else:
            result = judge.check(out)
        answers = {a['name']: a for a in case['answer']['parts']}
        print(f"{'PASS' if result['ok'] else 'FAIL'}  {case['name']:<22} {seconds:>6.2f} s")
        for problem in result.get('problems', []):
            print('      -', problem)
        for part in result['parts']:
            wanted = answers[part['name']]
            part['verdict'] = verdict(part, wanted)
            print(f"        {part['name']:<6} pieces {part.get('pieces')}  caught {part.get('caught_mm3')} mm3"
                  f"  (answer {wanted['caught_mm3']}, two halves {wanted['two_halves_mm3']})  -> {part['verdict']}")
            for problem in part.get('problems', []):
                print('          -', problem)
        rows.append(dict(case=case['name'], seconds=round(seconds, 2), **result))
    (HERE / 'out' / engine.name / 'scoreboard.json').write_text(json.dumps(rows, indent=1))
    parts = [p for r in rows for p in r['parts']]
    print(f"\n{sum(r['ok'] for r in rows)}/{len(rows)} cases pass the judge | "
          f"{sum(p['verdict'] == 'right' for p in parts)}/{len(parts)} parts match the answer | "
          f"caught {sum(p.get('caught_mm3', 0) for p in parts):.1f} mm3 | {sum(r['seconds'] for r in rows):.1f} s")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    main(sys.argv[1], set(sys.argv[2:]))
