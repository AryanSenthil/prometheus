"""Make the five synthetic part families and their cases.json.

    python -B prometheus/tests/parts/make/make_all.py                 all five, into prometheus/tests/parts/families
    python -B prometheus/tests/parts/make/make_all.py front-shell tray  only these (cases.json keeps the others)

Each case carries the engineer's expected pull, every undercut built in (where, which way it escapes, the expected
tool), the triangle count as the app reads the file (prometheus.engine.cad.triangles at 0.02 mm and 0.2 rad, the
same call engine.read makes), the face count, volume and file size. Run from the repository folder.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import importlib  # noqa: E402

FAMILIES = {'front-shell': 'make_front_shell', 'connector-insert': 'make_connector_insert',
            'flip-cap': 'make_flip_cap', 'pump-housing': 'make_pump_housing', 'tray': 'make_tray'}


def triangles(step):
    from prometheus.engine import cad
    shapes = cad.solids_in(step)
    return [int(len(cad.triangles(s, 0.02))) for s in shapes]


def main(names):
    out = HERE.parent / 'families'
    out.mkdir(parents=True, exist_ok=True)
    cases_path = out / 'cases.json'
    cases = {c['name']: c for c in json.loads(cases_path.read_text())} if cases_path.exists() else {}
    for name in names or list(FAMILIES):
        t0 = time.perf_counter()
        case = importlib.import_module(FAMILIES[name]).make(out)
        tri = triangles(out / case['step'])
        case['triangles'] = tri[0]
        case['made_seconds'] = round(time.perf_counter() - t0, 1)
        cases[case['name']] = case
        print(f"{case['name']}: {tri[0]} triangles, {case['faces']} faces, {case['bytes'] / 1e6:.2f} MB, "
              f"{case['mm3']} mm3, {case['made_seconds']} s", flush=True)
    order = [n for n in FAMILIES if n in cases]
    cases_path.write_text(json.dumps([cases[n] for n in order], indent=1) + '\n')


if __name__ == '__main__':
    main(sys.argv[1:])
