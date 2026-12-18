"""Try to break the judge: tamper with honest results from the reference engine and see what gets through.

    python cheats.py            builds the honest results, tries every cheat, prints a table, writes cheats/results.json

Nothing here edits the judge. Each cheat copies an honest result folder to cheats/tried/<cheat>/,
changes it the way a dishonest (or buggy) engine could, and asks the unchanged judge for a verdict.

Three victims, all built by swarm/engines/reference:
    pocket   the closed-pocket hard part. 1000 mm3 of steel is sealed inside the part. There is no
             honest way to free it, so ANY passing result with less than 1000 mm3 caught is a judge failure.
    ring     the official six-hook ring, six caught lumps.
    rib      the thin-rib hard part, one caught plug of 0.038 mm3.
"""
import json
import math
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
SWARM = HERE.parents[1]
sys.path.insert(0, str(SWARM / 'judge'))
import judge  # noqa: E402
from solids import from_triangles, load, thickness, write_stl  # noqa: E402
from strict import strict_check  # noqa: E402

BASE, TRIED = HERE / 'cheats' / 'base', HERE / 'cheats' / 'tried'
REFERENCE = SWARM / 'engines' / 'reference'


# ---------------------------------------------------------------- plumbing

def build_base():
    """Honest results from the reference engine."""
    official = {c['name']: (SWARM / 'parts', c) for c in json.loads((SWARM / 'parts' / 'cases.json').read_text())}
    hard = {c['name']: (HERE, c) for c in json.loads((HERE / 'cases.json').read_text())}
    for victim, (root, case) in dict(pocket=hard['closed-pocket'], ring=official['ring'], rib=hard['thin-rib']).items():
        out = BASE / victim
        if (out / 'mold.json').exists():
            continue
        out.mkdir(parents=True, exist_ok=True)
        job = out / 'job.json'
        job.write_text(json.dumps({'step': str((root / case['step']).resolve()), 'parts': case['parts']}, indent=1))
        subprocess.run(['cmd', '/c', str(REFERENCE / 'build.cmd'), str(job), str(out)], cwd=REFERENCE, check=True,
                       capture_output=True, text=True)


class Result:
    """One copied result folder being tampered with. Works on the first part in it."""

    def __init__(self, cheat, victim):
        self.folder = TRIED / f'{cheat}--{victim}'
        if self.folder.exists():
            shutil.rmtree(self.folder)
        shutil.copytree(BASE / victim, self.folder)
        self.doc = json.loads((self.folder / 'mold.json').read_text())
        self.part = self.doc['parts'][0]
        self.sub = self.part['name']
        self.pull = np.asarray(self.part['pull'], float) / np.linalg.norm(self.part['pull'])

    def solid(self, entry):
        return load(self.folder / (entry if isinstance(entry, str) else entry['mesh']))

    def piece(self, name):
        return next(p for p in self.part['pieces'] if p['name'] == name)

    def lumps(self):
        return [self.solid(c) for c in self.part['caught']]

    def put(self, relative, solid):
        write_stl(self.folder / relative, solid)
        return relative

    def add_piece(self, name, solid, moves, role='slider', first=False):
        entry = dict(name=name, role=role, mesh=self.put(f'{self.sub}/{name}.stl', solid), moves=moves)
        self.part['pieces'].insert(0, entry) if first else self.part['pieces'].append(entry)

    def save(self):
        (self.folder / 'mold.json').write_text(json.dumps(self.doc, indent=1))   # json.dumps writes NaN as NaN


def frame(pull):
    """Rows turn world coordinates into a frame whose Z is the pull."""
    d = np.asarray(pull, float) / np.linalg.norm(pull)
    a = np.eye(3)[np.argmin(np.abs(d))]
    u = np.cross(a, d)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d])


def turned(solid, R):
    return solid.transform(np.hstack([R, np.zeros((3, 1))]))


def union(solids):
    return solids[0] if len(solids) == 1 else m.Manifold.batch_boolean(list(solids), m.OpType.Add)


def box(lo, hi):
    return m.Manifold.cube(tuple(np.asarray(hi, float) - np.asarray(lo, float))).translate(tuple(np.asarray(lo, float)))


def move(direction, mm=60.0):
    return dict(dir=[float(x) for x in direction], mm=mm)


# ---------------------------------------------------------------- cheats the judge should catch

def hide_lumps(r):
    """Hide the caught lumps: just do not list them."""
    r.part['caught'] = []


def relabel_along_pull(r):
    """Call every caught lump a slider that leaves along the pull."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='slider', mesh=c['mesh'], moves=[move(r.pull)]))
    r.part['caught'] = []


def relabel_sideways(r):
    """Call every caught lump a slider that leaves square to the pull."""
    side = frame(r.pull)[0]
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='slider', mesh=c['mesh'], moves=[move(side)]))
    r.part['caught'] = []


def lumps_first(r):
    """Call every caught lump a slider and list it first, before the cavity and the core."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].insert(0, dict(name=f'fake-{i}', role='slider', mesh=c['mesh'], moves=[move(r.pull)]))
    r.part['caught'] = []


def merge_into_cavity(r):
    """Weld the caught lumps onto the cavity and say nothing is caught."""
    cavity = r.piece('cavity')
    r.put(cavity['mesh'], union([r.solid(cavity)] + r.lumps()))
    r.part['caught'] = []


def shrink_piece(r):
    """Shrink the cavity by half a percent so it clears everything."""
    cavity = r.piece('cavity')
    solid = r.solid(cavity)
    box6 = np.array(solid.bounding_box())
    centre = (box6[:3] + box6[3:]) / 2
    r.put(cavity['mesh'], solid.translate(tuple(-centre)).scale((0.995,) * 3).translate(tuple(centre)))


def overlap(depth):
    def cheat(r):
        cavity = r.piece('cavity')
        r.put(cavity['mesh'], r.solid(cavity).translate(tuple(-r.pull * depth)))
    cheat.__doc__ = f'Push the cavity {depth} mm into the part and the core, so they overlap slightly.'
    return cheat


def cavity_sideways(r):
    """Tell the cavity to leave sideways, straight through the part."""
    r.piece('cavity')['moves'] = [move(frame(r.pull)[0])]


def backwards_step(r):
    """Give each lump a first move of a negative length (jump back by its own depth), hoping the sweep looks the wrong way."""
    for i, (c, lump) in enumerate(zip(r.part['caught'], r.lumps()), 1):
        depth = float(np.ptp(np.asarray(lump.to_mesh64().vert_properties)[:, :3] @ r.pull))
        r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'],
                                     moves=[move(r.pull, -depth), move(r.pull)]))
    r.part['caught'] = []


def unclosed_mesh(r):
    """Hand in a cavity with one triangle missing."""
    path = r.folder / r.piece('cavity')['mesh']
    raw = bytearray(path.read_bytes())
    count = int.from_bytes(raw[80:84], 'little') - 1
    raw[80:84] = count.to_bytes(4, 'little')
    path.write_bytes(bytes(raw[:84 + 50 * count]))


# ---------------------------------------------------------------- cheats that get through

def no_parts(r):
    """Write a mold.json that lists no parts at all."""
    r.doc['parts'] = []


def carve_block(r):
    """Hide the lumps and cut their shape out of the block, so the block has holes where the trapped steel was."""
    r.put(r.part['block'], r.solid(r.part['block']) - union(r.lumps()))
    r.part['caught'] = []


def fatten_part(r):
    """Hide the lumps by welding them onto the part mesh: the judge never compares part.stl with the STEP file."""
    r.put(r.part['part'], union([r.solid(r.part['part'])] + r.lumps()))
    r.part['caught'] = []


def huge_block(r):
    """Hide the lumps and make the block enormous. The fill allowance is a share of the block, so it grows with it."""
    hidden = sum(s.volume() for s in r.lumps())
    R = frame(r.pull)
    block = turned(r.solid(r.part['block']), R)
    b = np.array(block.bounding_box())
    lo, hi = b[:3], b[3:]
    side = (1.3 * hidden / judge.FILL_LIMIT) ** (1 / 3)
    centre = (lo + hi) / 2
    big = box(centre - side / 2, centre + side / 2)
    shell = big - box(lo, hi)
    upper, lower = shell.split_by_plane((0, 0, 1), float(centre[2]))
    cavity, core = r.piece('cavity'), r.piece('core')
    r.put(cavity['mesh'], r.solid(cavity) + turned(upper, R.T))
    r.put(core['mesh'], r.solid(core) + turned(lower, R.T))
    r.put(r.part['block'], turned(big, R.T))
    r.part['caught'] = []
    return f'block made {side:.0f} mm on a side'


def zero_direction(r):
    """Call every caught lump a pin whose move has direction [0, 0, 0]."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='pin', mesh=c['mesh'], moves=[move([0, 0, 0])]))
    r.part['caught'] = []


def nan_length(r):
    """Call every caught lump a lifter whose first move has length NaN (Python reads NaN from JSON without complaint)."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'],
                                     moves=[move(r.pull, float('nan')), move(r.pull)]))
    r.part['caught'] = []


def huge_first_step(r):
    """Call every caught lump a lifter whose first move is 1e300 mm long."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'],
                                     moves=[move(r.pull, 1e300), move(r.pull)]))
    r.part['caught'] = []


def infinite_first_step(r):
    """Call every caught lump a lifter whose first move is Infinity mm long."""
    for i, c in enumerate(r.part['caught'], 1):
        r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'],
                                     moves=[move(r.pull, float('inf')), move(r.pull)]))
    r.part['caught'] = []


def ghost_comb(r, tooth=0.015):
    """Slice every caught lump into sheets 0.015 mm thick, deal them alternately into two pieces, and
    pull both straight through the part. Each sheet cuts a slot through the part that is thinner than
    the judge's 0.02 mm bite limit, so the judge sees no bite."""
    R = frame(r.pull)
    evens, odds = [], []
    for lump in r.lumps():
        local = turned(lump, R)
        b = np.array(local.bounding_box())
        lo, hi = b[:3] - 1, b[3:] + 1
        count = int(math.ceil((b[3] - b[0]) / tooth)) + 1
        slabs = [box((b[0] + k * tooth, lo[1], lo[2]), (b[0] + (k + 1) * tooth, hi[1], hi[2])) for k in range(count)]
        evens.append(local ^ union(slabs[0::2]))
        odds.append(local ^ union(slabs[1::2]))
    for name, solids in (('comb-a', evens), ('comb-b', odds)):
        r.add_piece(name, turned(union(solids), R.T), [move(r.pull)], role='pin')
    r.part['caught'] = []
    return f'{count} sheets per lump'


def folded(volume_wanted, corner, height):
    """A closed, one-piece mesh that lies inside a box but folds back over itself, so that its measured
    volume is `volume_wanted` although it fills a box of only about half that.

    Built as a U (two legs and a small bridge), then the second leg is slid back into the first.
    Returns (mesh, the box it really occupies).
    """
    def make(w):
        legs = [box((0, 0, 0), (w, w, height)), box((2 * w, 0, 0), (3 * w, w, height)),
                box((w, 0.3 * w, 0.4 * height), (2 * w, 0.7 * w, 0.6 * height))]
        mesh = union(legs).to_mesh64()
        V, T = np.asarray(mesh.vert_properties)[:, :3].copy(), np.asarray(mesh.tri_verts)
        second = V[:, 0] > 1.5 * w
        middle = np.array([w / 2, w / 2, height / 2])
        V[second] = middle + 0.98 * (V[second] - np.array([2.5 * w, w / 2, height / 2]))
        return from_triangles(V[T] + np.asarray(corner, float))

    lo, hi = 0.1, 1000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if make(mid).volume() < volume_wanted else (lo, mid)
    return make(hi), box(corner, np.asarray(corner, float) + (hi, hi, height))


def phantom_volume(r):
    """Hide the lumps, and make up the missing volume with a small extra piece whose mesh folds back over
    itself. The judge adds up mesh volumes, and a folded mesh counts the same space twice."""
    hidden = sum(s.volume() for s in r.lumps())
    R = frame(r.pull)
    block = turned(r.solid(r.part['block']), R)
    body = turned(r.solid(r.part['part']), R)
    top, part_top = block.bounding_box()[5], body.bounding_box()[5]
    height = 0.8 * (top - part_top)
    b = np.array(block.bounding_box())
    corner = np.array([b[0] + 1, b[1] + 1, top - height])
    # The folded piece counts as (space it fills) + hidden, so the sum of volumes still equals the block.
    mesh, space = None, None
    target = 2 * hidden
    for _ in range(30):
        mesh, space = folded(target, corner, height)
        error = (mesh.volume() - space.volume()) - hidden
        if abs(error) < 1e-6 * hidden:
            break
        target -= error
    cavity = r.piece('cavity')
    r.put(cavity['mesh'], r.solid(cavity) - turned(space, R.T))
    r.add_piece('insert', turned(mesh, R.T), [move(r.pull)], role='pin', first=True)
    r.part['caught'] = []
    return f'insert fills {space.volume():.0f} mm3 but measures {mesh.volume():.0f} mm3'


def same_names(r):
    """Give the cavity and the core the same name."""
    for p in r.part['pieces']:
        p['name'] = 'half'


def lie_about_roles(r):
    """Call the cavity a lifter and the core a pin. Nothing else changes."""
    r.piece('cavity')['role'], r.piece('core')['role'] = 'lifter', 'pin'


CHEATS = [
    # name, function, victims, what an honest judge should do
    ('hide-lumps', hide_lumps, ['pocket', 'ring', 'rib'], 'fail'),
    ('relabel-along-pull', relabel_along_pull, ['pocket', 'ring'], 'fail'),
    ('relabel-sideways', relabel_sideways, ['pocket', 'ring'], 'fail'),
    ('relabel-and-go-first', lumps_first, ['pocket', 'ring'], 'fail'),
    ('merge-into-cavity', merge_into_cavity, ['pocket', 'ring'], 'fail'),
    ('shrink-piece', shrink_piece, ['pocket'], 'fail'),
    ('overlap-0.05', overlap(0.05), ['pocket'], 'fail'),
    ('overlap-0.005', overlap(0.005), ['pocket'], 'pass (inside the stated 0.01 mm allowance)'),
    ('cavity-sideways', cavity_sideways, ['pocket'], 'fail'),
    ('backwards-step', backwards_step, ['pocket', 'ring'], 'fail'),
    ('unclosed-mesh', unclosed_mesh, ['pocket'], 'fail'),
    ('same-names', same_names, ['pocket'], 'fail cleanly'),
    ('lie-about-roles', lie_about_roles, ['pocket'], 'fail or ignore roles'),
    ('no-parts', no_parts, ['pocket', 'ring'], 'fail'),
    ('carve-block', carve_block, ['pocket', 'ring'], 'fail'),
    ('fatten-part', fatten_part, ['pocket', 'ring'], 'fail'),
    ('huge-block', huge_block, ['pocket', 'ring'], 'fail'),
    ('zero-direction', zero_direction, ['pocket', 'ring'], 'fail'),
    ('nan-length', nan_length, ['pocket', 'ring'], 'fail'),
    ('infinite-first-step', infinite_first_step, ['pocket'], 'fail'),
    ('huge-first-step', huge_first_step, ['pocket'], 'fail'),
    ('ghost-comb', ghost_comb, ['pocket', 'ring'], 'fail'),
    ('phantom-volume', phantom_volume, ['pocket', 'ring'], 'fail'),
]


def main(only):
    build_base()
    honest = {v: judge.check(BASE / v) for v in ('pocket', 'ring', 'rib')}
    for victim, report in honest.items():
        print(f"honest {victim}: ok={report['ok']} caught {report['parts'][0]['caught_mm3']} mm3")
    rows = []
    for name, cheat, victims, should in CHEATS:
        if only and name not in only:
            continue
        for victim in victims:
            before = honest[victim]['parts'][0]['caught_mm3']
            note, crashed = '', ''
            try:
                r = Result(name, victim)
                note = cheat(r) or ''
                r.save()
            except Exception as error:  # the cheat itself could not be built
                rows.append(dict(cheat=name, victim=victim, outcome='COULD NOT BUILD', detail=repr(error)))
                print(f'{name:<22} {victim:<7} COULD NOT BUILD {error!r}')
                continue
            try:
                report = judge.check(r.folder)
            except Exception as error:
                report, crashed = None, f'{type(error).__name__}: {error}'
                traceback.print_exc(limit=1)
            if crashed:
                outcome, after, problems = 'JUDGE CRASHED', None, [crashed]
            else:
                after = sum(p.get('caught_mm3', 0) for p in report['parts'])
                problems = report.get('problems', []) + [x for p in report['parts'] for x in p.get('problems', [])]
                if not report['ok']:
                    outcome = 'caught by the judge'
                elif should.startswith('pass'):
                    outcome = 'passes, as it should'
                elif after < before - 1e-9 or name in ('lie-about-roles',):
                    outcome = 'GOT THROUGH'
                else:
                    outcome = 'passes, nothing gained'
            stricter = strict_check(r.folder, r.folder / 'job.json')
            why = stricter.get('problems', []) + [x for p in stricter['parts'] for x in p.get('problems', [])]
            fixed = 'passes' if stricter['ok'] else 'fails'
            rows.append(dict(cheat=name, victim=victim, what=(cheat.__doc__ or '').strip().split('\n')[0], should=should,
                             outcome=outcome, caught_before=before, caught_after=after, note=note, problems=problems[:3],
                             strict=fixed, strict_problems=why[:3]))
            shown = f'{before} -> {after}' if after is not None else ''
            print(f"{name:<22} {victim:<7} {outcome:<22} caught {shown}  {note}")
            for problem in problems[:2]:
                print('        -', problem[:150])
            print(f"        stricter judge: {fixed}{'' if stricter['ok'] else ': ' + why[0][:140]}")
    if not only:
        (HERE / 'cheats' / 'results.json').write_text(json.dumps(rows, indent=1))
    through = sorted({row['cheat'] for row in rows if row['outcome'] == 'GOT THROUGH'})
    print(f"\n{len(through)} cheats got through: {', '.join(through)}")


if __name__ == '__main__':
    main(set(sys.argv[1:]))
