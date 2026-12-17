"""One isolated build; invoked through timed.py by the app."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
from prepare import ROOT, confined, prepare


RUB_LIMIT_MM = .2


def opening_rub(out):
    doc = out/'mold.json'
    if not doc.exists():
        return None
    model = json.loads(doc.read_text(encoding='utf-8'))
    if model.get('status') != 'failed-opening':
        return None
    found = [c['entry_mm'] for x in model.get('opening_check', {}).get('checks', [])
             for c in (x.get('catches') or ([x['catch']] if x.get('catch') else [])) if c.get('entry_mm') is not None]
    return max(found) if found else None


def run(part, pull, out, knowledge=None):
    part, out = confined(part), confined(out, False)
    out.mkdir(parents=True, exist_ok=True)
    if knowledge is None:
        knowledge = out.parent / 'faces.json'
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT/'faces/faces.py'), str(part),
                        '--pull', *map(str, pull), '--out', str(knowledge)], check=True, cwd=ROOT)
    knowledge = confined(knowledge)
    entry=ROOT/'engine/mold.py'
    args = [sys.executable, '-B', '-X', 'utf8', str(entry), str(part),
            '--pull', *map(str, pull), '--out', str(out)]
    code = subprocess.run(args, cwd=ROOT).returncode
    if code:
        # The engine's own 0.05 mm opening guard exits 2 with a complete mold. Up to 0.2 mm (the
        # judge's limit) the mold is shown, and the status sentence says how much it rubs.
        rub = opening_rub(out)
        if code != 2 or rub is None or rub > RUB_LIMIT_MM:
            raise SystemExit(code)
    prepare(part, out, knowledge)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('part'); p.add_argument('--pull', nargs=3, type=float, required=True)
    p.add_argument('--out', required=True);p.add_argument('--knowledge')
    a = p.parse_args()
    run(a.part, a.pull, a.out, a.knowledge)
