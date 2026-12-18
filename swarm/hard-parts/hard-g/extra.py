"""Follow-up builds that check a finding from run.py (each judged by the strict judge).

    python -B swarm/hard-parts/hard-g/extra.py [name ...]

Results go to out/<case>/x-<name>/ and out/extra.json. Every folder holds job.json, as in run.py.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402

DEC = run.DECISIONS
EXTRA = {
    # lip-box: after the four side lifters, does a plain 2 mm lifter free a straight strip the engine says has no way?
    'lip-strip': ('lip-box', DEC['lip-box']['four side lifters'] + [dict(kind='lifter', at=[46, 2.4, 19.9], dir=[0, 1, 0], step_mm=2)]),
    'lip-strip-auto': ('lip-box', DEC['lip-box']['four side lifters'] + [dict(kind='lifter', at=[46, 2.4, 19.9], dir=[0, 1, 0])]),
    'lip-short-step': ('lip-box', [dict(kind='lifter', at=[2.75, 22.5, 15], dir=[1, 0, 0], step_mm=2)]),
    # groove-cap: a pin that fills the bore exactly, then lifters stepping inward (numbered, and not)
    'cap-bore-pin-lifters': ('groove-cap', [dict(kind='pin', faces=[{'at': [17, 0, 8]}], dir=[0, 0, 1], step=1)]
                             + [dict(d, step=2) for d in DEC['groove-cap']['pin then four lifters'][1:]]),
    'cap-bore-pin-lifters-unnumbered': ('groove-cap', [dict(kind='pin', faces=[{'at': [17, 0, 8]}], dir=[0, 0, 1])]
                                        + [{k: v for k, v in d.items() if k != 'step'} for d in DEC['groove-cap']['pin then four lifters'][1:]]),
    'cap-lifter-stepmm': ('groove-cap', [dict(DEC['groove-cap']['one lifter alone'][0], step_mm=4.5)]),
    # thread-bore: same with a bore-filling pin
    'thread-bore-pin-lifters': ('thread-bore', [dict(kind='pin', faces=[{'at': [11, 0, 5]}], dir=[0, 0, 1], step=1)]
                                + DEC['thread-bore']['pin then two lifters on the lowest groove'][1:]),
    # bayonet: one radial slider alone, and the three again (is the fill failure repeatable?)
    'bayonet-one-radial': ('bayonet-ring', DEC['bayonet-ring']['three radial sliders'][:1]),
    'bayonet-three-again': ('bayonet-ring', DEC['bayonet-ring']['three radial sliders']),
    # angled bosses: bore pins, then the plugs left in the holes freed along their axes
    'bosses-pins-then-plugs': ('angled-bosses', DEC['angled-bosses']['three bore pins']
                               + [dict(kind='slider', at=[40.4, 38.4, 10.0], dir=[0.1, -0.5, 0.86])]),
    # four-hooks: lifters numbered, with the cavity numbered to leave before them
    'hooks-cavity-first': ('four-hooks', [dict(kind='order', piece='cavity', step=1)]
                           + [dict(d, step=2) for d in DEC['four-hooks']['four lifters']]),
}


def main(names):
    from prometheus import engine
    import strict
    out = []
    for name, (case_name, decisions) in EXTRA.items():
        if names and name not in names:
            continue
        case = next(c for c in run.CASES if c['name'] == case_name)
        solids = engine.read(str((HERE / case['step']).resolve()))
        row, _ = run.one_build(engine, strict, case, 'x-' + name, solids, case['parts'][0]['pull'], decisions)
        row['extra'] = name
        out.append(row)
        print(f"{'PASS' if row.get('ok') else 'FAIL'} {name:<34} {row.get('seconds')} s caught {row.get('caught_mm3')} "
              f"{row.get('problems')}", flush=True)
        for d in row.get('made', []):
            print('    ', d.get('made'), d.get('piece'), d.get('freed_mm3'), d.get('note', '')[:220])
    f = HERE / 'out' / 'extra.json'
    old = json.loads(f.read_text()) if f.exists() else []
    old = [r for r in old if r['extra'] not in {r['extra'] for r in out}]
    f.write_text(json.dumps(old + out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
