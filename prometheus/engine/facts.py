"""The measured facts behind a caught lump's demolding score (the formula is in score.py).

Every fact is measured on the lump in the mold as it stands, in the pull frame, with the engine's own exact sweep
(sheets.sweep, exact for the mesh) and the bite the ways are found with (geometry.TOL, 0.008 mm). The ways
themselves are offered with the same sweep (their quick proof); a way taken as a decision is proved again with
the judge's sweep. A fact that cannot be measured in time is left out, never filled in.
"""
import manifold3d as m
import numpy as np

from . import score as formula
from .directions import EPS
from .geometry import DOWN, TOL, UP, depth, faces_of, lumps_of, sweep, touching, union

RUNGS = (2.0, 5.0, 10.0, 15.0, 20.0, 30.0)     # degrees of swing tried, smallest first
AZIMUTHS = 8                                    # ways to tilt the direction, evenly round it
FACING = 25.0                                   # degrees: two faces this close to facing each other make a wall
STROKE_STEPS = 16                               # travels tried, evenly from 0 to the far side of the part


class Late(Exception):
    pass


def _said(R, d):
    x, y, z = R.T @ d + 0.0
    return f'({x:.2f}, {y:.2f}, {z:.2f})'


def _share(f):
    if f >= 0.9995:
        return 'all of it'
    return f'only {round(f * 100)}% of it'


def _round(x, places=1):
    return float(round(float(x), places))


def _tilts(d):
    """AZIMUTHS unit vectors square to d, evenly round it."""
    a = np.eye(3)[np.argmin(np.abs(d))]
    u = np.cross(a, d)
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    k = np.arange(AZIMUTHS) * 2 * np.pi / AZIMUTHS
    return np.cos(k)[:, None] * u + np.sin(k)[:, None] * v


def _local(X, d, part_faces, tilts):
    """For each tilt, the widest swing (degrees) the part faces the steel rests on allow before it would push into
    one of them (exact for those faces; what lies further along is left to the sweeps)."""
    q, a = touching(X, part_faces)
    keep = a > 1e-6
    q = q[keep]
    if not len(q):
        return np.full(len(tilts), 90.0)
    c = np.maximum(q @ d, 0.0) + EPS
    s = tilts @ q.T                                  # (tilts, faces)
    lim = np.where(s < -1e-12, np.degrees(np.arctan2(c[None, :], -s)), 90.0)
    return lim.min(1)


def room(X, d, ok, part_faces, late):
    """How far d can swing and still free X: for each of AZIMUTHS tilts, the largest rung of RUNGS up to which every
    rung passes `ok`. Returns (widest over the tilts, narrowest over the tilts)."""
    tilts = _tilts(d)
    local = _local(X, d, part_faces, tilts)
    best = []
    for t, cap in zip(tilts, local):
        got = 0.0
        for rung in RUNGS:
            if rung > cap + 1e-9:
                break
            if late():
                raise Late
            th = np.radians(rung)
            e = np.cos(th) * d + np.sin(th) * t
            if not ok(e / np.linalg.norm(e)):
                break
            got = rung
        best.append(got)
    return max(best), min(best)


def stroke(mold, X, d, late, known=None):
    """The travel along d before X is clear of the part: the least t for which X moved t along d could leave along
    the pull, one way or the other, without running into the part. Travels are tried from 0 upwards (STROKE_STEPS
    of them up to the far side of the part, or up to a lifter's proved step, `known`), then the first that clears
    is halved down against the last that did not. None if none clears."""
    V = faces_of(X)[0].reshape(-1, 3)
    P = faces_of(mold.part)[0].reshape(-1, 3)
    top = float((P @ d).max() - (V @ d).min()) + 0.01 if known is None else float(known)
    paths = [sweep(X, UP, mold.far), sweep(X, DOWN, mold.far)]
    # only the part within reach of the paths over the whole travel can stop them
    lo, hi = V.min(0), V.max(0)
    lo, hi = np.minimum(lo, lo + d * top) - 1.0, np.maximum(hi, hi + d * top) + 1.0
    lo[2], hi[2] = mold.lo[2] - 1.0, mold.hi[2] + 1.0
    near = mold.part ^ m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))

    def clear(t):
        if late():
            raise Late
        return any(depth(p.translate(tuple(d * t)), near) <= TOL for p in paths)
    if clear(0.0):
        return 0.0
    lo = 0.0
    for k in range(1, STROKE_STEPS + 1):
        hi = top * k / STROKE_STEPS
        if clear(hi):
            break
        lo = hi
    else:
        return None
    while hi - lo > max(0.05, top / 500):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if clear(mid) else (mid, hi)
    return hi


def thinnest(X, part_faces, chunk=96):
    """The steel's thinnest wall between two part faces: from the middle of every triangle of X that lies on the part,
    inward along its normal, to where the ray leaves the steel again, counted only if it leaves through another
    triangle on the part that faces back at it (within FACING degrees): the two sides of a slot, a blade or a bore
    the steel fills. Faces the engine cut against the halves are not part of a wall (where the steel ends there is
    the engine's choice, not the part's), and a ray leaving at a wider angle measures a corner, not a wall.
    Vectorised ray against triangle. None if there is no such wall."""
    P, n, a = faces_of(X)
    on = touching(X, part_faces, mask=True)[2]
    if not on.any():
        return None
    v0, e1, e2 = P[:, 0], P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    scale = np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1)
    origin, ray = P.mean(1), -n
    best = np.inf
    starts = np.nonzero(on)[0]
    for i in range(0, len(starts), chunk):
        rows = starts[i:i + chunk]
        o, r = origin[rows], ray[rows]
        pvec = np.cross(r[:, None, :], e2[None])
        det = np.einsum('tk,rtk->rt', e1, pvec)
        good = np.abs(det) > 1e-9 * scale[None]
        inv = np.where(good, 1.0 / np.where(good, det, 1.0), 0.0)
        tvec = o[:, None, :] - v0[None]
        u = np.einsum('rtk,rtk->rt', tvec, pvec) * inv
        qvec = np.cross(tvec, e1[None])
        v = np.einsum('rk,rtk->rt', r, qvec) * inv
        t = np.einsum('tk,rtk->rt', e2, qvec) * inv
        hit = good & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6)
        hit[np.arange(len(o)), rows] = False
        t = np.where(hit, t, np.inf)
        first = t.argmin(1)
        tt = t[np.arange(len(o)), first]
        # a wall: the face the ray leaves through faces back at the face it started from (within FACING)
        wall = ((n[first] * n[rows]).sum(1) < -np.cos(np.radians(FACING))) & on[first]
        tt = tt[wall & np.isfinite(tt)]
        if len(tt):
            best = min(best, float(tt.min()))
    return best if np.isfinite(best) else None


def measure(state, s, best, late):
    """Facts and the score for lump s. `best` is (way, new state) for the way that frees the most (a slider
    before a lifter), or None when no way was proved. Returns the contract's score record."""
    mold = state.m
    facts, because = {}, []
    try:
        if best is None:
            info = state.lumpinfo.get(s, {})
            skin = s.surface_area()
            if 'touch' not in info or skin <= 0:
                return dict(value=None, band=None, because=[])
            closed = min(1.0, info['touch'] / skin)
            facts['closed'] = closed
            tooling = [t for t in info.get('tests', []) if t['bite'] > TOL and t['into'] != 'the part']
            facts['blocked_by'] = 'tooling' if tooling else 'part'
            if closed >= 0.999:
                because.append(dict(fact='closed', value=_round(closed, 3),
                                    text='The part closes it in on every side, with no opening in any direction.'))
            else:
                because.append(dict(fact='closed', value=_round(closed, 3),
                                    text=f'{round(closed * 100)}% of its skin lies against the part.'))
                if tooling:
                    because.insert(0, dict(fact='blocked_by', value='tooling', text=(
                        f'Along {_said(mold.R, tooling[0]["dir"])} only other tooling is in the way (caught steel '
                        'or a piece that leaves later), not the part.')))
                else:
                    because.insert(0, dict(fact='blocked_by', value='part',
                                           text='Every direction tried runs into the part.'))
            v = formula.value(facts)
            return dict(value=v, band=formula.band(v), because=because)

        way, new = best
        whole = s.volume()
        frees = min(1.0, way['frees_mm3'] / whole) if whole > 0 else 0.0
        facts['frees'] = frees
        kind = way['kind']
        facts['kind'] = kind
        piece = new.sides[-1]
        # the steel that moves: the lump, less what stays caught and less dust the way leaves (as the way does)
        X = union(lumps_of(s ^ piece['solid']))
        if X.is_empty():
            return dict(value=None, band=None, because=[])
        (d, first), rest = piece['moves'][0], piece['moves'][1:]
        d = np.asarray(d, float) / np.linalg.norm(d)
        texts = dict(frees=f'A {kind} frees {_share(frees)}.',
                     kind='It takes one move.' if kind == 'slider' else 'It takes two moves: a step, then the pull.')
        if kind == 'slider':
            others = mold.part + state.obstacles(s, False)

            def ok(e):
                return depth(sweep(X, e, mold.far), others) <= TOL
        else:
            others = mold.part + state.obstacles(s, True)
            d2 = np.asarray(rest[0][0], float)

            def ok(e):
                return (depth(sweep(X, e, first), others) <= TOL and
                        depth(sweep(X.translate(tuple(e * first)), d2, mold.far), others) <= TOL)
        steel = 'the steel it frees' if frees < 0.9995 else 'it'
        what = 'step' if kind == 'lifter' else 'direction'
        if late():
            raise Late
        if ok(d):
            wide, narrow = room(X, d, ok, mold.part_faces, late)
        else:       # it passes the ways' proof (0.01 mm) but not this check (0.008 mm): nothing to spare, no swing
            wide = narrow = None
        facts['room_deg'] = wide or 0.0
        if wide is None:
            texts['room_deg'] = (f'Only this exact {what} works, with almost nothing to spare, as along it {steel} '
                                 'grazes the part or other steel by 0.008 to 0.01 mm.')
        elif wide <= 0:
            texts['room_deg'] = f'Only this exact {what} works; tilted {RUNGS[0]:.0f}° any way, {steel} bites.'
        elif narrow >= wide:
            texts['room_deg'] = f'The {what} can swing {wide:.0f}° any way and still frees {steel}.'
        else:
            texts['room_deg'] = (f'The {what} can swing up to {wide:.0f}° one way and still frees {steel}; '
                                 f'tilted {RUNGS[0]:.0f}° some other ways, it bites.')
        need = stroke(mold, X, d, late, first if kind == 'lifter' else None)
        if need is not None:
            corners = np.array([[x, y, z] for x in (mold.lo[0], mold.hi[0]) for y in (mold.lo[1], mold.hi[1])
                                for z in (mold.lo[2], mold.hi[2])]) @ d
            length = float(np.ptp(corners))
            facts['stroke'] = need / length
            V = faces_of(X)[0].reshape(-1, 3) @ d
            past = float(V.max() + need - corners.max())
            texts['stroke_mm'] = (f'It needs {need:.1f} mm of travel before it is clear of the part, '
                                  f'{round(100 * need / length)}% of the block that way'
                                  + (f'; that runs {past:.1f} mm past the block face.' if past > 0.05 else '.'))
            need = _round(need)
        if late():
            raise Late
        thin = thinnest(X, mold.part_faces)
        if thin is not None:
            facts['thin_mm'] = thin
            texts['thin_mm'] = (f'The steel is {thin:.1f} mm at its thinnest, between part faces that face each other.'
                                if thin >= 0.1 else f'The steel thins to {thin:.2f} mm between part faces that face '
                                'each other.')
        values = dict(frees=_round(frees, 3), kind=kind, room_deg=_round(facts['room_deg']), stroke_mm=need,
                      thin_mm=_round(thin, 2) if thin is not None else None)
        f = formula.factors(facts)
        order = ['frees', 'kind', 'room_deg', 'stroke_mm', 'thin_mm']
        shown = [k for k in order if k in texts and k in f]
        shown.sort(key=lambda k: (f[k], order.index(k)))        # what costs the most first
        because = [dict(fact=k, value=values[k], text=texts[k]) for k in shown]
        v = formula.value(facts)
        return dict(value=v, band=formula.band(v), because=because)
    except Late:
        return dict(value=None, band=None, because=[])


def pending():
    return dict(value=None, band=None, because=[])
