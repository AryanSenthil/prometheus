"""free-f1: directions read from the faces a lump touches, sweeps built as whole sheets.

    python engine.py <job.json> <out-folder>

How it works, for each part, with the pull turned straight up:
 1. Sweep the part up and down. Steel with part above and below is caught; it falls apart into lumps.
 2. For each lump, read the part faces it touches. Their normals say exactly which directions it could start
    to move in (directions.py). No rays, no grid of trial angles.
 3. Try the best directions with one exact sweep each. If they all run into something, try the open directions
    furthest from them (a plug along its bore). A lump that gets out in one straight move becomes a slider and
    takes the steel in its way with it, out to the side of the block. It leaves first.
 4. A lump that can start to move but then runs into the part gets a short step followed by a move along the
    pull: a lifter. It leaves after the halves.
 5. If only some of a lump can leave, that share becomes a slider and the rest is tried again from step 3.
 6. If only some of a lump can step and then leave along the pull, that share becomes a lifter and the rest is
    tried again, with the room the share leaves behind (a core that collapses inward).
 7. Sliders that move exactly the same way are joined into one piece when the steel between them can go along.
 8. Whatever is left is listed as caught, with a note saying what blocks it. A part that takes longer than
    BUDGET seconds stops there: lumps not yet worked out are listed as caught and the note says so.
Each test is a whole-solid sweep of the kind the judge uses. Shares and joined sliders are swept again before
they are accepted.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'judge'))
from solids import TAU, from_triangles, thickness, write_stl  # noqa: E402

from directions import candidates, spread  # noqa: E402
from sheets import arrays, sweep  # noqa: E402

ACCURACY = 0.02     # mm, how closely triangles follow curved faces
TOL = 0.008         # mm, deepest bite this engine accepts from a moving piece (the judge allows 0.02)
TRIES = 6           # directions tried per lump
BUDGET = 8.0        # seconds a part may take before the lumps not yet worked out are listed as caught, with a note saying so
ROUNDS = 6          # how many times what is left of a lump may be split again
UP, DOWN = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])


def meshes(step):
    """Triangles of every solid in a STEP file. Remembered by file content, so a second build of the same
    file (a new pull, say) does not load Open CASCADE at all."""
    store = HERE / 'cache' / f'{hashlib.sha1(Path(step).read_bytes()).hexdigest()}-{ACCURACY}.npz'
    if store.exists():
        with np.load(store) as saved:
            return [saved[f's{i}'] for i in range(len(saved.files))]
    import cad
    found = [cad.triangles(shape, ACCURACY) for shape in cad.solids_in(step)]
    try:
        store.parent.mkdir(exist_ok=True)
        np.savez(store, **{f's{i}': t for i, t in enumerate(found)})
    except OSError:
        pass
    return found


def frame(pull):
    """Rows turn world coordinates into a frame whose Z is the pull."""
    d = np.asarray(pull, float)
    d = d / np.linalg.norm(d)
    a = np.eye(3)[np.argmin(np.abs(d))]
    u = np.cross(a, d)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d])


def turned(solid, R):
    return solid.transform(np.hstack([R, np.zeros((3, 1))]))


def union(solids):
    solids = [s for s in solids if not s.is_empty()]
    if not solids:
        return m.Manifold()
    return solids[0] if len(solids) == 1 else m.Manifold.batch_boolean(solids, m.OpType.Add)


def lumps_of(solid, least=TAU):
    """Connected lumps of a solid, biggest first, dust dropped."""
    if solid.is_empty():
        return []
    found = [c for c in solid.decompose() if c.volume() > 0 and thickness(c) >= least]
    return sorted(found, key=lambda c: -c.volume())


def depth(a, b):
    """Deepest overlap between two solids in mm (thickness of the thickest shared lump)."""
    if a.is_empty() or b.is_empty():
        return 0.0
    hit = a ^ b
    if hit.is_empty():
        return 0.0
    return max((thickness(c) for c in hit.decompose() if c.volume() > 0), default=0.0)


def faces_of(solid):
    V, T = arrays(solid)
    P = V[T]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(n, axis=1)
    ok = size > 1e-12
    return P[ok], n[ok] / size[ok, None], size[ok] / 2


def touching(lump, part_faces):
    """Normals and areas of the part faces a lump rests against (the part's outward normals)."""
    P, n, a = faces_of(lump)
    Q, qn, _ = part_faces
    c = P.mean(1)
    lo, hi = P.reshape(-1, 3).min(0) - 1e-3, P.reshape(-1, 3).max(0) + 1e-3
    near = np.all(Q.max(1) >= lo, 1) & np.all(Q.min(1) <= hi, 1)
    Q, qn = Q[near], qn[near]
    if not len(Q) or not len(P):
        return np.zeros((0, 3)), np.zeros(0)
    pair = ((n @ qn.T) < -0.99999) & (np.abs(c @ qn.T - np.einsum('ij,ij->i', Q[:, 0], qn)[None, :]) < 1e-4)
    i, j = np.nonzero(pair)
    v0, v1, v2 = Q[j, 1] - Q[j, 0], Q[j, 2] - Q[j, 0], c[i] - Q[j, 0]
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    inside = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
    on = np.zeros(len(P), bool)
    on[i[inside]] = True
    return -n[on], a[on]


class Mold:
    """One part's mold while it is being worked out. Everything is in the pull frame (pull = +Z)."""

    def __init__(self, tri, pull):
        self.R = frame(pull)
        self.part = from_triangles(np.round(tri @ self.R.T, 9))
        if self.part.status() != m.Error.NoError or self.part.volume() <= 0:
            raise ValueError('the part is not a closed solid')
        box = self.part.bounding_box()
        lo, hi = np.array(box[:3]), np.array(box[3:])
        pad = 0.25 * (hi - lo).max()
        self.floor = float(lo[2])
        self.lo, self.hi = lo - pad, hi + pad
        self.block = m.Manifold.cube(tuple(self.hi - self.lo)).translate(tuple(self.lo))
        self.height = float(self.hi[2] - self.lo[2])
        self.far = 4 * float(np.linalg.norm(self.hi - self.lo))
        self.part_faces = faces_of(self.part)
        self.sliders, self.lifters, self.caught = [], [], []
        self.deadline = time.perf_counter() + BUDGET

    # ---- 1. the two halves and what is caught between them
    def halves(self):
        reach = 2 * self.height
        above = sweep(self.part, UP, reach)         # the part and everything over it
        below = sweep(self.part, DOWN, reach)       # the part and everything under it
        both = above ^ below                        # the part and the steel with part above and below
        low = m.Manifold.cube((self.hi[0] - self.lo[0], self.hi[1] - self.lo[1], self.floor - self.lo[2])).translate(tuple(self.lo))
        self.core = ((below ^ self.block) + low) - above
        self.cavity = self.block - (self.core + both)
        self.shade = {1: below, -1: above}          # where the part is in the way of leaving up (1) or down (-1)
        return lumps_of(both - self.part)

    # ---- 2. to 6. free the lumps
    def free(self, lumps):
        waiting = [dict(solid=s, round=0) for s in lumps]
        while waiting:
            # straight moves first, and again whenever a lump leaving or being split may have cleared the way
            moved = True
            while moved and not self.late():
                moved = False
                for lump in list(waiting):
                    if self.late():
                        break
                    others = union([w['solid'] for w in waiting if w is not lump] + self.staying())
                    whole = [t for t in self.straight(lump, others) if t['bite'] <= TOL]
                    if whole:
                        best = min(whole, key=lambda t: t['room'])
                        self.add_slider(best['path'], best['dir'], lump['solid'], others)
                        waiting.remove(lump)
                        moved = True
            if self.late():
                for lump in waiting:
                    self.caught.append(dict(solid=lump['solid'], note=f'Not worked out: the {BUDGET:.0f} seconds allowed for a part ran out '
                                            'before a way out was found for this lump. It may not be truly caught.'))
                break
            if not waiting:
                break
            lump = waiting.pop(0)
            rest = [w['solid'] for w in waiting] + [c['solid'] for c in self.caught]
            lifter = self.two_steps(lump, union(rest))
            if lifter:
                self.lifters.append(lifter)
                continue
            others = union([w['solid'] for w in waiting] + self.staying())
            share = self.partly(lump, others) if lump['round'] < 3 else None
            if share:
                body = self.add_slider(share['path'], share['dir'], share['freed'], others)
                for left in lumps_of(lump['solid'] - body):
                    waiting.append(dict(solid=left, round=lump['round'] + 1))
                waiting.sort(key=lambda w: -w['solid'].volume())
                continue
            # lifters leave one after another, so only what waits or is caught is in this one's way
            share = self.stepped_share(lump, union(rest)) if lump['round'] < ROUNDS else None
            if share:
                self.lifters.append(dict(solid=share['solid'], moves=share['moves']))
                for left in lumps_of(lump['solid'] - share['solid']):
                    waiting.append(dict(solid=left, round=lump['round'] + 1))
                waiting.sort(key=lambda w: -w['solid'].volume())
                continue
            self.caught.append(dict(solid=lump['solid'], note=self.why(lump)))

    def why(self, lump):
        """A short plain note for a caught lump: what blocks it. Directions are in the STEP file's coordinates."""
        def said(d):
            x, y, z = self.R.T @ d + 0.0
            return f'({x:.2f}, {y:.2f}, {z:.2f})'
        skin, dirs = lump['solid'].surface_area(), lump.get('dirs', [])
        if not dirs:
            return 'Part over it and under it along the pull, and no way out was found.'
        if lump['touch'] >= 0.999 * skin:
            return 'Closed in by the part on every side: there is no opening to leave through.'
        d, blocked, _ = dirs[0]
        if blocked > lump['limit']:
            return (f'Part faces block every direction: the least blocked, {said(d)}, still pushes into '
                    f'{blocked:.0f} mm2 of part face. No share of it could be split off and moved either.')
        t = lump['tests'][0]
        return (f"It can start to move along {said(t['dir'])} but runs into {t['into']} further on. "
                'A short step then the pull, and splitting it, did not free it either.')

    def late(self):
        return time.perf_counter() > self.deadline

    def staying(self):
        """Steel that is still in place when the sliders move: lifters (they leave after the halves) and caught lumps."""
        return [c['solid'] for c in self.caught] + [l['solid'] for l in self.lifters]

    def straight(self, lump, others):
        """Try the best directions for a lump with one exact sweep each."""
        if 'tests' in lump and (lump.get('seen') == others.volume() or all(t['into'] == 'the part' for t in lump['tests'])):
            return lump['tests']        # nothing has changed, or it was the part itself that stopped every try
        n, a = touching(lump['solid'], self.part_faces)
        D, blocked, draft = candidates(n, a, extra=(UP, DOWN))
        limit = 2e-3 * a.sum() if len(a) else 0.0
        lump['open'] = [d for d, b in zip(D, blocked) if b <= limit]
        lump['dirs'] = list(zip(D, blocked, draft))
        lump['touch'], lump['limit'] = (float(a.sum()) if len(a) else 0.0), limit
        tests = []

        def test(d):
            path = sweep(lump['solid'], d, self.far)
            in_part = [c for c in (path ^ self.part).decompose() if c.volume() > 0]
            in_others = [c for c in (path ^ others).decompose() if c.volume() > 0]
            bite_part = max((thickness(c) for c in in_part), default=0.0)
            bite = max([bite_part] + [thickness(c) for c in in_others])
            tests.append(dict(dir=d, path=path, bite=bite, stops=[c for c in in_part + in_others if thickness(c) > 1e-4],
                              into='the part' if bite_part > TOL else 'other steel that is caught or leaves later',
                              room=(path ^ self.block).volume() if bite <= TOL else 0.0))
        for k, d in enumerate(D):
            if len(tests) >= TRIES or (tests and blocked[k] > 0.5 * a.sum()) or (tests and self.late()):
                break
            if any(t['bite'] <= TOL for t in tests) and not any(t['bite'] <= TOL and t['dir'] @ d < -0.999 for t in tests):
                continue        # one way out is known: only its exact opposite is still worth a look
            test(d)
        if tests and lump['open'] and not any(t['bite'] <= TOL for t in tests):
            # the best directions all leave the faces at once and run into something further on:
            # try the open directions furthest from them, where the lump slides along its faces instead
            for d in spread(n, a, [t['dir'] for t in tests], extra=(UP, DOWN)):
                if self.late():
                    break
                test(d)
        lump['tests'], lump['seen'] = tests, others.volume()
        return tests

    def add_slider(self, path, d, lump, others):
        """A slider is the lump plus all the steel in front of it, out to the side of the block. It leaves first."""
        body = (path ^ self.block) - union([self.part, others] + [s['solid'] for s in self.sliders])
        V = arrays(self.part)[0]
        travel = float((V @ d).max() - (arrays(lump)[0] @ d).min()) + 5.0
        self.sliders.append(dict(solid=body, moves=[(d, travel)], lump=lump))
        return body

    def join_sliders(self):
        """Sliders that move exactly the same way become one piece when the steel between them can go along:
        two slivers on either side of a leaning hole become one pin, two wings of a slot one slider."""
        k = 0
        while k < len(self.sliders):
            first = self.sliders[k]
            d = first['moves'][0][0]
            group = [s for s in self.sliders[k:] if s['moves'][0][0] @ d > 1 - 1e-9]
            k += 1
            if len(group) < 2:
                continue
            path = sweep(union([s['lump'] for s in group]).hull(), d, self.far)
            others = [s['solid'] for s in self.sliders if not any(s is g for g in group)]
            stays = union([self.part] + self.staying() + others)
            if depth(path, stays) > TOL:
                continue
            first['solid'] = (path ^ self.block) - stays
            first['moves'] = [(d, max(g['moves'][0][1] for g in group))]
            first['lump'] = union([s['lump'] for s in group])
            self.sliders = [s for s in self.sliders if s is first or not any(s is g for g in group)]

    def partly(self, lump, others):
        """The biggest share of a lump that one straight move can take out."""
        best = None
        for t in self.straight(lump, others):
            if not t['stops'] or self.late():
                continue
            shadow = sweep(union(t['stops']), -t['dir'], self.far)     # everything that would run into a stop
            freed = union(lumps_of(lump['solid'] - shadow, least=0.05))
            if freed.is_empty() or (best and freed.volume() <= best['freed'].volume()):
                continue
            path = sweep(freed, t['dir'], self.far)
            if max(depth(path, self.part), depth(path, others)) > TOL:
                continue
            best = dict(freed=freed, path=path, dir=t['dir'])
        if best and best['freed'].volume() >= max(0.02 * lump['solid'].volume(), 0.5):
            return best
        return None

    def two_steps(self, lump, others):
        """A lifter: a short step in a direction the touched faces allow, then out along the pull."""
        solid = lump['solid']
        V = arrays(solid)[0]
        box = solid.bounding_box()
        for d1 in lump.get('open', [])[:4]:
            if self.late():
                break
            cap = float(np.ptp(V @ d1)) + 1.0                 # an undercut is never deeper than the lump under it
            lo, hi = np.array(box[:3]) - cap - 1, np.array(box[3:]) + cap + 1
            lo[2], hi[2] = self.lo[2] - 1, self.hi[2] + 1
            near = (self.part ^ m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))) + others

            def clear(s):
                return depth(sweep(solid, d1, s), near) <= TOL

            def out(s, d2):
                return depth(sweep(solid.translate(tuple(d1 * s)), d2, self.far), near) <= TOL
            if clear(cap):
                reach = cap
            else:
                a, b = 0.0, cap
                for _ in range(7):
                    mid = (a + b) / 2
                    a, b = (mid, b) if clear(mid) else (a, mid)
                reach = a
            if reach < 0.1:
                continue
            for d2 in (UP, DOWN):
                if not out(reach, d2):
                    continue
                a, b = 0.0, reach
                for _ in range(8):
                    mid = (a + b) / 2
                    a, b = (a, mid) if out(mid, d2) else (mid, b)
                step = min(np.ceil((b + 0.25) * 100) / 100, np.floor(reach * 100) / 100)
                if step <= 0 or not (clear(step) and out(step, d2)):
                    step = b
                    if not (clear(step) and out(step, d2)):
                        continue
                return dict(solid=solid, moves=[(d1, float(step)), (d2, self.height)])
        return None

    def stepped_share(self, lump, others):
        """A lifter cut out of a lump that cannot move whole: the biggest share that can take a short step
        and then leave along the pull. What is left of the lump is tried again afterwards, and by then it has
        the room this share leaves behind (a core that collapses inward works this way).

        The share is found by taking away, not by trial: steel that would run into something during the step,
        steel that would have something over it after the step, and then steel that would run into what stays.
        """
        solid = lump['solid']
        V = arrays(solid)[0]
        box = solid.bounding_box()
        firsts = []
        for d, _, _ in lump.get('dirs', []):
            if abs(d[2]) < 0.7 and all(d @ f < 0.5 for f in firsts):
                firsts.append(d)
            if len(firsts) == 3:
                break
        ways = {}
        best = None
        for d1 in firsts:
            cap = float(np.ptp(V @ d1))
            lo, hi = np.array(box[:3]) - cap - 1, np.array(box[3:]) + cap + 1
            lo[2], hi[2] = self.lo[2] - 1, self.hi[2] + 1
            near = (self.part ^ m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))) + others
            for s in (cap / 2, cap / 4, cap / 8):
                if self.late() or (best and best['solid'].volume() > 0.9 * solid.volume()):
                    break
                can_step = solid - sweep(near, -d1, s)
                if can_step.volume() < 0.5:
                    continue
                for sign, d2 in ((1, UP), (-1, DOWN)):
                    if sign not in ways:
                        ways[sign] = self.shade[sign] + sweep(others, -d2, self.far) if not others.is_empty() else self.shade[sign]
                    share = self.biggest(can_step - ways[sign].translate(tuple(-d1 * s)))
                    for _ in range(4):
                        if share is None or (best and share.volume() <= best['solid'].volume()):
                            share = None
                            break
                        left = solid - share
                        if left.is_empty():
                            break
                        less = share - (sweep(left, -d1, s) + sweep(left, -d2, self.far).translate(tuple(-d1 * s)))
                        if share.volume() - less.volume() <= 1e-6 * share.volume():
                            break
                        share = self.biggest(less)
                    if share is None or share.volume() < max(0.02 * solid.volume(), 0.5):
                        continue
                    stays = near + (solid - share)
                    if depth(sweep(share, d1, s), stays) > TOL:
                        continue
                    if depth(sweep(share.translate(tuple(d1 * s)), d2, self.far), stays) > TOL:
                        continue
                    best = dict(solid=share, moves=[(d1, float(s)), (d2, self.height)])
        return best

    @staticmethod
    def biggest(solid):
        found = lumps_of(solid, least=0.05)
        return found[0] if found else None

    # ---- result
    def result(self):
        gone = union([s['solid'] for s in self.sliders])
        cavity, core = (self.cavity - gone, self.core - gone) if not gone.is_empty() else (self.cavity, self.core)
        back = self.R.T
        # a side piece that travels closer to the pull than to the parting plane is called a pin
        roles = ['pin' if abs(s['moves'][0][0][2]) > 0.7072 else 'slider' for s in self.sliders]
        pieces = [(f'{role}-{roles[:i].count(role) + 1}', role, s) for i, (role, s) in enumerate(zip(roles, self.sliders))]
        pieces += [('cavity', 'cavity', dict(solid=cavity, moves=[(UP, self.height)])),
                   ('core', 'core', dict(solid=core, moves=[(DOWN, self.height)]))]
        pieces += [(f'lifter-{i}', 'lifter', s) for i, s in enumerate(self.lifters, 1)]
        return dict(part=turned(self.part, back), block=turned(self.block, back),
                    pieces=[dict(name=name, role=role, solid=turned(p['solid'], back),
                                 moves=[dict(dir=(back @ d).tolist(), mm=round(float(mm), 3)) for d, mm in p['moves']])
                            for name, role, p in pieces if not p['solid'].is_empty()],
                    caught=[dict(solid=turned(c['solid'], back), note=c['note']) for c in self.caught])


def build_part(tri, pull):
    mold = Mold(tri, pull)
    lumps = mold.halves()
    if lumps:
        mold.free(lumps)
        mold.join_sliders()
    return mold.result()


def main(job_file, out):
    job, out = json.loads(Path(job_file).read_text()), Path(out)
    solids = meshes(job['step'])
    doc = dict(format='prometheus-mold-2', engine='free-f1', parts=[])
    for wanted in job['parts']:
        started = time.perf_counter()
        built = build_part(solids[wanted['solid']], wanted['pull'])
        name = wanted['name']
        folder = out / name
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob('*.stl'):
            old.unlink()
        write_stl(folder / 'part.stl', built['part'])
        write_stl(folder / 'block.stl', built['block'])
        entry = dict(name=name, pull=wanted['pull'], part=f'{name}/part.stl', block=f'{name}/block.stl', pieces=[], caught=[])
        for piece in built['pieces']:
            write_stl(folder / f"{piece['name']}.stl", piece['solid'])
            entry['pieces'].append(dict(name=piece['name'], role=piece['role'], mesh=f"{name}/{piece['name']}.stl", moves=piece['moves']))
        for i, lump in enumerate(built['caught'], 1):
            write_stl(folder / f'caught-{i}.stl', lump['solid'])
            entry['caught'].append(dict(name=f'caught-{i}', mesh=f'{name}/caught-{i}.stl', note=lump['note'],
                                        mm3=round(lump['solid'].volume(), 3)))
        entry['seconds'] = round(time.perf_counter() - started, 3)
        doc['parts'].append(entry)
    (out / 'mold.json').write_text(json.dumps(doc, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
