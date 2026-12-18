"""Run every saved cheat (swarm/hard-parts/hard-f/cheats.py, 38 runs) plus the role and bad-input cheats
in cheats_extra.py against the strict judge, writing only inside swarm/judge/scratch/.

    python cheat_run.py [cheat-name ...]      prints a table, writes scratch/cheat-results.json

hard-parts/ is read, never written: cheats.py is loaded from there with its folders pointed here.
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWARM = HERE.parent
sys.path.insert(0, str(HERE))
import strict  # noqa: E402

# cheats.py imports `strict_check` from a module called strict; give it the real judge's check.
shim = type(sys)('strict')
shim.strict_check = lambda folder, job=None: strict.check(folder, job)
sys.modules['strict_shim'] = shim

source = (SWARM / 'hard-parts' / 'hard-f' / 'cheats.py').read_text(encoding='utf-8').replace(
    'from strict import strict_check  # noqa: E402', 'from strict_shim import strict_check  # noqa: E402')
spec = importlib.util.spec_from_loader('cheats_saved', loader=None)
cheats = importlib.util.module_from_spec(spec)
cheats.__file__ = str(SWARM / 'hard-parts' / 'hard-f' / 'cheats.py')
sys.path.insert(1, str(SWARM / 'hard-parts' / 'hard-f'))
exec(compile(source, cheats.__file__, 'exec'), cheats.__dict__)
cheats.BASE, cheats.TRIED = HERE / 'scratch' / 'cheats' / 'base', HERE / 'scratch' / 'cheats' / 'tried'

import cheats_extra  # noqa: E402

LIST = list(cheats.CHEATS) + cheats_extra.build(cheats)


def main(only):
    cheats.build_base()
    rows = []
    for name, cheat, victims, should in LIST:
        if only and name not in only:
            continue
        for victim in victims:
            try:
                r = cheats.Result(name, victim)
                note = cheat(r) or ''
                r.save()
            except Exception as error:
                rows.append(dict(cheat=name, victim=victim, outcome='COULD NOT BUILD', detail=repr(error)))
                print(f'{name:<26} {victim:<7} COULD NOT BUILD {error!r}')
                continue
            started = time.perf_counter()
            report = strict.check(r.folder)
            seconds = time.perf_counter() - started
            problems = report.get('problems', []) + [x for p in report['parts'] for x in p.get('problems', [])]
            stopped = not report['ok']
            allowed = should.startswith('pass')
            outcome = 'ALLOWED (as the rules say)' if allowed and not stopped else \
                      'stopped' if stopped and not allowed else \
                      'GOT THROUGH' if not stopped else 'WRONGLY STOPPED'
            rows.append(dict(cheat=name, victim=victim, should=should, outcome=outcome, seconds=round(seconds, 1),
                             note=note, problems=problems[:3]))
            print(f"{name:<26} {victim:<7} {outcome:<26} {seconds:5.1f} s  {(problems[0][:110] if problems else '')}")
    (HERE / 'scratch' / 'cheat-results.json').write_text(json.dumps(rows, indent=1))
    bad = [r for r in rows if r['outcome'] in ('GOT THROUGH', 'WRONGLY STOPPED', 'COULD NOT BUILD')]
    print(f"\n{len(rows)} runs: {sum(r['outcome'] == 'stopped' for r in rows)} stopped, "
          f"{sum(r['outcome'].startswith('ALLOWED') for r in rows)} allowed by the rules, {len(bad)} wrong")
    for r in bad:
        print('  WRONG:', r['cheat'], r['victim'], r['outcome'])


if __name__ == '__main__':
    main(set(sys.argv[1:]))
