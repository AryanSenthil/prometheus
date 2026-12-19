"""Directional sweeps and candidate side actions in the pull frame."""
import time


import manifold3d as m
import numpy as np

from swarm.judge.solids import TAU, from_triangles, thickness
from swarm.judge.strict import FILL_LIMIT
from .directions import candidates, spread
from .sheets import arrays, shells, sweep


TOL = 0.008         # mm, deepest bite this engine accepts from a moving piece (the judge allows 0.02)
TRIES = 6           # directions tried per lump

UP, DOWN = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])


def unit_pull(pull):
    d = np.asarray(pull, float)
    if d.shape != (3,) or not np.isfinite(d).all():
        raise ValueError('The pull needs three finite coordinates.')
    scale = np.abs(d).max()
    if scale == 0:
        raise ValueError('The pull must be nonzero.')
    # Preserve ordinary pull-frame rounding and only scale when the norm could underflow or overflow.
    if scale < 1e-150 or scale > 1e150:
        d = d / scale
    return d / np.linalg.norm(d)


def frame(pull):
    """Rows turn world coordinates into a frame whose Z is the pull."""
    d = unit_pull(pull)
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
    candidates = [(v, build()) for v, a, build in shells(solid) if v > 0 and a > 0 and 2 * v / a >= least]
    if any(c.status() != m.Error.NoError for _, c in candidates):
        candidates = [(c.volume(), c) for c in solid.decompose()]
    # The signed mesh sum can overestimate near-zero shells, especially on tilted parts.
    found = [(v, c) for v, c in candidates if c.volume() > 0 and thickness(c) >= least]
    return [c for _, c in sorted(found, key=lambda vc: -vc[0])]


def slight(dust, limit=TOL):
    """Select possible carriers for dust by mean projected thickness. The opening proof still checks them:
    a narrow projection can cross far into the part, and many thin intersections can add up."""
    keep = []
    if dust.is_empty():
        return dust
    for v, a, build in shells(dust):
        if v <= 0:
            continue
        bit = build()
        polys = bit.project().to_polygons()
        area = bit.project().area()
        rim = sum(float(np.linalg.norm(np.diff(np.vstack([p, p[:1]]), axis=0), axis=1).sum()) for p in polys)
        if rim > 0 and 2 * area / rim <= limit:
            keep.append(bit)
    return union(keep)


def depth(a, b):
    """Deepest overlap between two solids in mm (thickness of the thickest shared lump)."""
    if a.is_empty() or b.is_empty():
        return 0.0
    hit = a ^ b
    if hit.is_empty():
        return 0.0
    return max((2 * v / s for v, s, _ in shells(hit) if v > 0 and s > 0), default=0.0)


def faces_of(solid):
    V, T = arrays(solid)
    P = V[T]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(n, axis=1)
    ok = size > 1e-12
    return P[ok], n[ok] / size[ok, None], size[ok] / 2


def touching(lump, part_faces, mask=False):
    """Normals and areas of the part faces a lump rests against (the part's outward normals). With mask, also
    which of the lump's triangles (faces_of order) lie on the part."""
    P, n, a = faces_of(lump)
    Q, qn, _ = part_faces
    c = P.mean(1)
    lo, hi = P.reshape(-1, 3).min(0) - 1e-3, P.reshape(-1, 3).max(0) + 1e-3
    near = np.all(Q.max(1) >= lo, 1) & np.all(Q.min(1) <= hi, 1)
    Q, qn = Q[near], qn[near]
    if not len(Q) or not len(P):
        return (np.zeros((0, 3)), np.zeros(0)) + ((np.zeros(len(P), bool),) if mask else ())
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
    if not mask:
        # A fin (a skin of steel thinner than FIN, left along a faceted round wall where its facets lean a hair
        # over each other) rests on the wall but does not hold the lump: it is not counted as a contact. Without
        # this a ring's slot lump with fins along the bore read as blocked in every direction.
        on &= ~fins(P, n, c, on, ~on)
    return (-n[on], a[on]) + ((on,) if mask else ())


FIN = 0.01          # mm, steel thinner than this behind a face is a fin, not a body


def fins(P, n, c, which, backs):
    """For the lump triangles marked in `which`: True where the lump's own surface comes back within FIN mm
    straight behind the triangle's middle (another of its triangles facing the other way covers that point).
    Only the triangles marked in `backs` are looked at as the other side (a fin's other side does not rest on
    the part)."""
    out = np.zeros(len(P), bool)
    idx = np.nonzero(which)[0]
    if not len(idx):
        return out
    back = np.nonzero(backs)[0]
    back = back[(n[idx] @ n[back].T < -0.99).any(0)]
    if not len(back):
        return out
    lo, hi = P[back].min(1) - FIN, P[back].max(1) + FIN
    for k in range(0, len(idx), 256):
        I = idx[k:k + 256]
        near = np.all(c[I, None, :] >= lo[None], 2) & np.all(c[I, None, :] <= hi[None], 2)
        near &= (n[I] @ n[back].T) < -0.99
        a, b = np.nonzero(near)
        if not len(a):
            continue
        i, j = I[a], back[b]
        gap = np.einsum('ij,ij->i', c[i] - P[j, 0], n[j])     # how far behind triangle j's plane the middle lies
        ok = (gap <= 1e-9) & (gap >= -FIN)
        q = c[i] - gap[:, None] * n[j]
        v0, v1, v2 = P[j, 1] - P[j, 0], P[j, 2] - P[j, 0], q - P[j, 0]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-300)
        s, t = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        ok &= (s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6)
        out[i[ok]] = True
    return out


def closed_part(tri):
    """A closed, outward-facing input mesh with coordinates that fit in binary STL."""
    tri = np.asarray(tri, dtype=float)
    if tri.ndim != 3 or tri.shape[1:] != (3, 3) or not len(tri) or \
            not np.isfinite(tri).all() or np.abs(tri).max() > np.finfo(np.float32).max:
        raise ValueError('The part needs finite triangles within STL coordinate range.')
    try:
        body = from_triangles(np.round(tri, 9))
    except m.ManifoldError as error:
        raise ValueError('The part is not a closed, outward-facing solid.') from error
    if body.status() != m.Error.NoError or body.volume() <= 0:
        raise ValueError('The part is not a closed, outward-facing solid.')
    return body


class Mold:
    """One part's mold while it is being worked out. Everything is in the pull frame (pull = +Z)."""

    def __init__(self, tri, pull, deadline):
        self.R = frame(pull)
        self.part = closed_part(tri @ self.R.T)
        box = self.part.bounding_box()
        lo, hi = np.array(box[:3]), np.array(box[3:])
        pad = 0.25 * (hi - lo).max()
        self.floor = float(lo[2])
        self.lo, self.hi = lo - pad, hi + pad
        self.block = m.Manifold.cube(tuple(self.hi - self.lo)).translate(tuple(self.lo))
        self.height = float(self.hi[2] - self.lo[2])
        self.far = 4 * float(np.linalg.norm(self.hi - self.lo))
        self.part_faces = faces_of(self.part)
        from .chosen import FaceMap
        self.faces = FaceMap(np.round(tri @ self.R.T, 9))      # shared by every copy of this mold

        self.deadline = deadline

    # ---- 1. the two halves and what is caught between them
    def keep_dust(self, dust):
        """Use the fin-free cavity's remaining dust allowance when cutting a side piece."""
        volume = max(0.0, dust.volume())
        if self.omitted_dust and self.omitted_dust + volume <= self.dust_budget:
            self.omitted_dust += volume
            return m.Manifold()
        return slight(dust)

    def halves(self, sweep_part=sweep):
        reach = 2 * self.height
        above = sweep_part(self.part, UP, reach)         # the part and everything over it
        below = sweep_part(self.part, DOWN, reach)       # the part and everything under it
        both = above ^ below                        # the part and the steel with part above and below
        low = m.Manifold.cube((self.hi[0] - self.lo[0], self.hi[1] - self.lo[1], self.floor - self.lo[2])).translate(tuple(self.lo))
        self.core = ((below ^ self.block) + low) - above
        self.shade = {1: below, -1: above}          # where the part is in the way of leaving up (1) or down (-1)
        self.cavity = self.block - (self.core + both)
        rest = both - self.part
        lumps = lumps_of(rest)
        self.omitted_dust = 0.0
        self.dust_budget = 0.25 * FILL_LIMIT * self.block.volume()
        dust = rest - union(lumps)
        fins = slight(dust)
        self.bare_cavity = self.cavity
        self.fin_dust = dust.volume() if not fins.is_empty() else 0.0
        self.cavity = self.cavity + fins
        return lumps

    # ---- 2. to 6. free the lumps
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

    def straight(self, lump, others):
        """Try the best directions for a lump with one exact sweep each."""
        if 'tests' in lump and lump.get('seen') == others.volume():
            return lump['tests']        # nothing around it has changed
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
        if self.late():
            lump.pop('tests', None)     # cut short by the clock: never reused
        else:
            lump['tests'], lump['seen'] = tests, others.volume()
        return tests

    def partly(self, lump, others):
        """The biggest share of a lump that one straight move can take out."""
        best = None
        for t in self.straight(lump, others):
            # A contact no thicker than the bite this engine accepts cannot stop the move. Sweeping hundreds of
            # such slivers back along the move cost seconds; the share's own path is checked again below.
            stops = [c for c in t['stops'] if thickness(c) > TOL]
            if not stops or self.late():
                continue
            shadow = sweep(union(stops), -t['dir'], self.far)     # everything that would run into a stop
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
                return depth(sweep(solid.translate(tuple(d1 * s)), d2, self.far), near) <= 1e-6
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
            for d2 in (DOWN, UP):
                if not out(reach, d2):
                    continue
                a, b = 0.0, reach
                for _ in range(20):
                    if b - a < 0.005:
                        break
                    mid = (a + b) / 2
                    a, b = (a, mid) if out(mid, d2) else (mid, b)
                step = min(np.ceil(b * 100) / 100, reach)
                if step <= 0 or not (clear(step) and out(step, d2)):
                    step = b
                    if not (clear(step) and out(step, d2)):
                        continue
                return dict(solid=solid, moves=[(d1, float(step)), (d2, self.height)])
        return None

    def stepped_share(self, lump, others, fixed_step=None, halvings=6):
        """A lifter cut out of a lump that cannot move whole: the biggest share that can take a short step
        and then leave along the pull, with the shortest step that frees that much. What is left of the lump is
        tried again afterwards, and by then it has the room this share leaves behind (a core that collapses
        inward works this way).

        The share is found by taking away, not by trial: steel that would run into something during the step,
        steel that would have something over it after the step, and then steel that would run into what stays.
        Steps are tried short to long up to the lump's own depth along the step plus 1 mm (an undercut is never
        deeper than the steel under it); a longer step is kept only if it frees more. The step found is then
        shortened by halving (up to `halvings` times) for as long as it still frees as much.
        """
        solid = lump['solid']
        V = arrays(solid)[0]
        box = solid.bounding_box()
        firsts = []
        for d, _, _ in lump.get('dirs', []):
            if (fixed_step is not None or abs(d[2]) < 0.7) and all(d @ f < 0.5 for f in firsts):
                firsts.append(d)
            if len(firsts) == 3:
                break
        ways = {}
        floor = max(0.02 * solid.volume(), 0.5)

        def share_at(d1, s, near, d2, beat=0.0):
            sign = -1 if d2[2] < 0 else 1
            can_step = solid - sweep(near, -d1, s)
            if can_step.volume() < 0.5:
                return None
            if sign not in ways:
                ways[sign] = self.shade[sign] + sweep(others, -d2, self.far) if not others.is_empty() else self.shade[sign]
            share = self.biggest(can_step - ways[sign].translate(tuple(-d1 * s)))
            for _ in range(4):
                if share is None or share.volume() <= beat:
                    return None         # it can only shrink from here: it cannot beat what is already found
                left = solid - share
                if left.is_empty():
                    break
                less = share - (sweep(left, -d1, s) + sweep(left, -d2, self.far).translate(tuple(-d1 * s)))
                if share.volume() - less.volume() <= 1e-6 * share.volume():
                    break
                share = self.biggest(less)
            if share is None or share.volume() < floor or share.volume() <= beat:
                return None
            stays = near + (solid - share)
            if depth(sweep(share, d1, s), stays) > TOL:
                return None
            if depth(sweep(share.translate(tuple(d1 * s)), d2, self.far), stays) > TOL:
                return None
            return share

        best = None         # (volume, share, d1, step, d2, near, the step tried before it on the ladder)
        for d1 in firsts:
            cap = float(np.ptp(V @ d1)) + 1.0
            lo, hi = np.array(box[:3]) - cap - 1, np.array(box[3:]) + cap + 1
            lo[2], hi[2] = self.lo[2] - 1, self.hi[2] + 1
            near = (self.part ^ m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))) + others
            ladder = (fixed_step,) if fixed_step is not None else (cap / 4, cap / 2, cap)
            below = 0.0
            for s in ladder:
                if self.late() or (best and best[0] > 0.999 * solid.volume()):
                    break
                for d2 in (DOWN, UP):
                    share = share_at(d1, s, near, d2, best[0] * (1 + 1e-3) if best else 0.0)
                    if share is not None:
                        best = (share.volume(), share, d1, s, d2, near, below)
                below = s
        if best is None:
            return None
        volume, share, d1, s, d2, near, below = best
        if fixed_step is None:
            for _ in range(halvings):
                if s - below < max(0.05, 0.05 * s) or self.late():
                    break
                mid = (s + below) / 2
                shorter = share_at(d1, mid, near, d2, volume * (1 - 1e-3) - 1e-9)
                if shorter is not None:
                    share, s = shorter, mid
                else:
                    below = mid
        return dict(solid=share, moves=[(d1, float(s)), (d2, self.height)])

    @staticmethod
    def biggest(solid):
        found = lumps_of(solid, least=0.05)
        return found[0] if found else None
