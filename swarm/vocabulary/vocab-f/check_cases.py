"""Run all nine test cases through the tool server, then have the judge check what the server left on disk.

    python -B check_cases.py [--engine <engine-folder>]

For every case: open the file, set each part's pull, ask what is caught. The session folder is then given
to the judge (swarm/judge/judge.py check). Prints one line per case and writes cases-through-server.json.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from talk import Client

HERE = Path(__file__).resolve().parent
SWARM = HERE.parent.parent
HOME = HERE / 'sessions-check'


def main(options):
    shutil.rmtree(HOME, ignore_errors=True)
    cases = json.loads((SWARM / 'parts' / 'cases.json').read_text(encoding='utf-8'))
    client = Client(['--home', str(HOME), *options])
    rows = []
    for case in cases:
        step = (SWARM / 'parts' / case['step']).resolve()
        opened, open_s, _ = client.call('open_file', path=str(step), names=[p['name'] for p in case['parts']])
        build_s, caught_s, lumps, ways = 0.0, 0.0, 0, {'slider': 0, 'lifter': 0, 'none': 0}
        for part in case['parts']:
            client.call('switch_part', part=part['name'])
            built, seconds, failed = client.call('set_pull', direction=part['pull'])
            build_s += seconds
            answer, seconds, failed = client.call('caught')
            caught_s += seconds
            for lump in answer.get('lumps', []):
                lumps += 1
                frees = lump.get('frees')
                ways[frees[0]['piece'] if isinstance(frees, list) and frees else 'none'] += 1
        folder = Path(opened['session']).parent
        judged = subprocess.run([sys.executable, '-B', str(SWARM / 'judge' / 'judge.py'), 'check', str(folder)],
                                capture_output=True, text=True)
        verdict = json.loads(judged.stdout)
        caught_mm3 = sum(p.get('caught_mm3', 0) for p in verdict['parts'])
        rows.append(dict(case=case['name'], ok=verdict['ok'], caught_mm3=round(caught_mm3, 1), lumps=lumps,
                         open_seconds=round(open_s, 2), build_seconds=round(build_s, 2), caught_seconds=round(caught_s, 2),
                         ways=ways, problems=[x for p in verdict['parts'] for x in p.get('problems', [])]))
        row = rows[-1]
        print(f"{'PASS' if row['ok'] else 'FAIL'}  {row['case']:<13} build {row['build_seconds']:>5.2f} s  caught-answer "
              f"{row['caught_seconds']:>5.2f} s  | {lumps} lumps, {row['caught_mm3']} mm3 | ways out found: {ways}")
        for problem in row['problems']:
            print('      -', problem)
    client.close()
    (HERE / 'cases-through-server.json').write_text(json.dumps(rows, indent=1))
    passed = sum(x['ok'] for x in rows)
    print(f"\n{passed}/{len(rows)} cases pass the judge | total still caught {sum(x['caught_mm3'] for x in rows):.1f} mm3 | "
          f"set_pull (build) {sum(x['build_seconds'] for x in rows):.1f} s in all | caught {sum(x['caught_seconds'] for x in rows):.1f} s in all")


if __name__ == '__main__':
    main(sys.argv[1:])
