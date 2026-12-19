"""Transactional tooling decisions and opening proof in the exported coordinate system.

Run as `python -m prometheus.engine.worker`, this is a long-lived process that serves one build at a time:
it reads a request from standard input and writes framed results to standard output (see serve()).
"""
import hashlib
import json
import os
import pickle
import re
import struct
import sys
import time
from collections import OrderedDict
from copy import copy

import manifold3d as m
import numpy as np

from swarm.judge import solids, strict
from . import TIMEOUT
UNWORKED = 'Its ways out were not worked out within the time box for this build.'
WAYS_BOX = 1.6      # seconds from the start of a build after which no more ways out are looked for (guess off)
SIMPLIFY = 1e-6     # mm, how far merging flat triangles before saving may move a surface
PROOF_EVERY = 1.5   # seconds between full proofs while guessing
SCORE_MARGIN = 0.5  # seconds kept free before the deadline when measuring the demolding score
from .chosen import column, contact
from . import facts
from .geometry import Mold, DOWN, UP, TOL, arrays, closed_part, depth, faces_of, frame, lumps_of, sweep, turned, union


def planes(cut, R):
    """A decision's `cut`: [{"at": [x, y, z], "normal": [x, y, z]}, ...] as (point, unit normal) in the pull frame."""
    if isinstance(cut, (str, bytes, dict)) or not hasattr(cut, '__iter__'):
        raise ValueError('A cut is a list of planes, each {"at": [x, y, z], "normal": [x, y, z]}.')
    out = []
    for c in cut:
        q, n = np.asarray(c['at'], float), np.asarray(c['normal'], float)
        if q.shape != (3,) or n.shape != (3,) or not np.all(np.isfinite(q)) or not np.all(np.isfinite(n)) \
                or np.linalg.norm(n) == 0:
            raise ValueError('Each plane of a cut needs a point "at" and a nonzero "normal".')
        out.append((R @ q, R @ (n / np.linalg.norm(n))))
    return out


def step_of(decision):
    """The order number the engineer gave a decision, or None."""
    step = decision.get('step') if isinstance(decision, dict) else None
    if step is None:
        return None
    if isinstance(step, bool) or not isinstance(step, (int, float)) or not float(step).is_integer() or step < 0:
        raise ValueError('A step is a whole number, 0 or more.')
    return int(step)


def judge_prisms(solid, direction, length, boxes):
    """The triangles of the judge's sweep (swarm/judge/solids.py: the solid plus one prism per triangle facing
    the motion), and which of them have a prism whose bounding box reaches one of `boxes`. A prism that reaches
    none of them cannot touch the obstacles inside them, so every bite against those obstacles is the same as
    with the judge's full sweep; leaving the others out only saves time."""
    e = np.asarray(direction, dtype=np.float64)
    e = e / np.linalg.norm(e)
    V, T = solids.arrays(solid)
    P = V[T]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(n, axis=1)
    front = (n @ e) > 1e-9 * np.maximum(size, 1e-300)
    P = P[front]
    if len(P) and len(boxes):
        lo, hi = P.min(1), P.max(1)
        lo, hi = np.minimum(lo, lo + e * length), np.maximum(hi, hi + e * length)
        blo = np.array([b[0] for b in boxes]) - 1e-6
        bhi = np.array([b[1] for b in boxes]) + 1e-6
        reach = np.all(lo[:, None, :] <= bhi[None], axis=2) & np.all(hi[:, None, :] >= blo[None], axis=2)
        return P, reach.any(1)
    return P, np.zeros(len(P), bool)


def judge_sweep(solid, direction, length, boxes=None, P=None, alone=False):
    """The judge's sweep built from the prisms judge_prisms() keeps (or from the triangles P given); with
    `alone`, the prisms without the solid itself."""
    e = np.asarray(direction, dtype=np.float64)
    e = e / np.linalg.norm(e)
    if P is None:
        P, need = judge_prisms(solid, direction, length, boxes)
        P = P[need]
    prisms = [m.Manifold.hull_points(np.concatenate([p, p + e * length])) for p in P]
    prisms = [p for p in prisms if not p.is_empty()]
    if alone:
        return m.Manifold.batch_boolean(prisms, m.OpType.Add) if prisms else m.Manifold()
    return m.Manifold.batch_boolean([solid] + prisms, m.OpType.Add)


def reach(hit, body, cap):
    """strict._reach(hit, body, cap) (the same points, the same distances, capped at `cap`), with the body's
    triangles clipped to the box of each run of 64 points instead of the box of all of them."""
    V, T = solids.arrays(hit)
    P = V[T]
    points = np.concatenate([P.mean(axis=1), (P[:, 0] + P[:, 1]) / 2, (P[:, 1] + P[:, 2]) / 2, (P[:, 2] + P[:, 0]) / 2])
    if len(points) > 1500:
        points = np.concatenate([V[:1500], points[np.random.default_rng(0).choice(len(points), 1500, replace=False)]])
    OV, OT = solids.arrays(body)
    tri = OV[OT]
    tlo, thi = tri.min(axis=1), tri.max(axis=1)
    lo, hi = points.min(axis=0) - cap, points.max(axis=0) + cap
    keep = np.all(thi >= lo, axis=1) & np.all(tlo <= hi, axis=1)
    tri, tlo, thi = tri[keep], tlo[keep], thi[keep]
    if not len(tri):
        return cap
    points = points[np.lexsort(points.T[::-1])]
    worst = 0.0
    for start in range(0, len(points), 64):
        p = points[start:start + 64]
        lo, hi = p.min(axis=0) - cap, p.max(axis=0) + cap
        near = np.all(thi >= lo, axis=1) & np.all(tlo <= hi, axis=1)
        if not near.any():
            return cap
        worst = max(worst, float(strict.surface_distance(p, tri[near]).max()))
        if worst >= cap:
            return cap
    return min(cap, worst)


def judged(path, obstacle):
    """How deep a swept path bites an obstacle by the strict judge's own measure (swarm/judge/strict.py): the
    thickness of the worst overlap lump, or how far an overlap lump reaches inside either body, whichever is more."""
    ba, bb = path.bounding_box(), obstacle.bounding_box()
    if any(ba[i] > bb[i + 3] + 1e-3 or bb[i] > ba[i + 3] + 1e-3 for i in range(3)):
        return 0.0
    hit = path ^ obstacle
    if hit.is_empty():
        return 0.0
    lumps = [c for c in hit.decompose() if c.volume() > 0]
    depth = max((solids.thickness(c) for c in lumps), default=0.0)
    if depth > strict.OPENING_LIMIT:
        return depth
    if sum(c.volume() for c in lumps if c.volume() < strict.MIN_SLIVER) > strict.SLIVER_TOTAL:
        return 1.0
    # the judge measures the reach up to 1 mm; whether it passes 0.02 mm is decided the same with a smaller cap,
    # which keeps the triangles it measures against to those near the overlap
    cap = 1.25 * strict.OPENING_LIMIT
    deep = 0.0
    for c in lumps:
        if c.volume() >= strict.MIN_SLIVER:
            deep = max(deep, reach(c, obstacle, cap))
            if deep <= strict.OPENING_LIMIT:
                deep = max(deep, reach(c, path, cap))
            if deep > strict.OPENING_LIMIT:
                break
    return max(depth, deep)


def triangles(body):
    v, t = arrays(body)
    if not np.isfinite(v).all() or np.abs(v).max(initial=0.) > np.finfo(np.float32).max:
        raise ValueError('Mesh coordinates exceed STL range.')
    rounded = v.astype('<f4')
    if np.any(np.abs(v - rounded) > strict.PART_LIMIT):
        raise ValueError(f'Mesh coordinates lose more than {strict.PART_LIMIT:g} mm at STL precision.')
    return rounded[t]


CHORD = 0.05        # mm, the shortest chord point_in() takes: a thinner one runs through a fin, not the body


def point_in(body):
    """A point inside the steel: the midpoint of the interior chord behind one of its biggest faces, the chord
    running straight in from the face to the first place it leaves the steel. Faces whose chord is shorter than
    CHORD are skipped while a longer one exists: they belong to fins along a faceted wall (micrometres thick,
    sometimes joined to a lump), and a point there would mark the wall, not the lump."""
    faces, normals, areas = faces_of(body)
    length = np.linalg.norm(np.ptp(faces.reshape(-1, 3), axis=0)) * 2
    thin = None
    for i in np.argsort(-areas)[:200]:
        p = faces[i].mean(0)
        hits = sorted(body.ray_cast(p, p - normals[i] * length),
                      key=lambda h: float(np.linalg.norm(np.array(h.position) - p)))
        for hit in hits:
            q = np.array(hit.position)
            if np.linalg.norm(q-p) > 1e-9 and np.dot(hit.normal, normals[i]) < 0:
                if np.linalg.norm(q - p) >= CHORD:
                    return (p + q) / 2
                if thin is None:
                    thin = (p + q) / 2
                break
    if thin is not None:
        return thin
    raise ValueError('Could not locate an interior point in the caught steel.')


def settle(mold, rests, kept, body=None):
    """Apply the mold's dust allowance to a decision's remainder and carry eligible excess with a half.
    `rests` is what is left of the lumps and `kept` is the set of lumps made from it."""
    dust = union(rests) - union(list(kept) + ([body] if body is not None else []))
    if dust.is_empty() or dust.volume() <= 1e-9:
        return
    dust = mold.keep_dust(dust)
    if dust.is_empty():
        return
    for name in ('cavity', 'core'):
        half = getattr(mold, name)
        if not half.is_empty():
            setattr(mold, name, half + dust)
            return


def ident(d, i):
    """The id of the i-th decision (0-based): its own `id`, or d1, d2, ... by position."""
    own = d.get('id') if isinstance(d, dict) else None
    return own if own is not None else f'd{i + 1}'


def rejected(d, reason, left=0., by=None):
    """The row of a decision that was not made. It carries the decision's id (`by`, or its own `id`)."""
    own = d.get('id') if isinstance(d, dict) else None
    return dict(id=by if by is not None and by != 'guess' else own, made=False, piece=None,
                freed_mm3=0., left_mm3=left, note=reason)


def fallback(tri, pull, decisions):
    """Two stationary pieces of stock surrounding the original part."""
    body = closed_part(tri)
    part_mesh = triangles(body)
    lo, hi = np.asarray(body.bounding_box()).reshape(2, 3)
    pad = max(hi-lo)*.25
    lo, hi = lo-pad, hi+pad
    box = m.Manifold.cube(hi-lo).translate(lo)
    lower = m.Manifold.cube((hi-lo)*[1,1,.5]).translate(lo)
    caught = []
    for s in (lower-body, (box-lower)-body):
        caught.append(dict(name=f'caught-{len(caught)+1}', solid=triangles(s), at=point_in(s).tolist(),
                           ways=[], note=TIMEOUT, mm3=s.volume(), score=facts.pending()))
    return dict(part=part_mesh, block=triangles(box), pull=np.asarray(pull,float).tolist(), caught=caught,
                pieces=[], decisions=[rejected(d, TIMEOUT, by=ident(d, i)) for i, d in enumerate(decisions)])


class Partition:
    def __init__(self, tri, pull, deadline):
        self.m = Mold(tri, pull, deadline)
        self.lumps = self.m.halves()
        self.sides = []
        self.half_steps = {}
        self.pair_proofs = {}
        self.pull = np.asarray(pull,float).tolist()
        self.rows = []
        self.proofs = {}
        self.meshes = {}
        self.cleaned = {}
        self.bites = {}
        self.notes = {}
        self.half_notes = {}
        self.boxes = {}
        self.lumpinfo = {}
        self.failed_halves = set()

    def exported(self, body):
        """The float32 triangles written to the STL file and the solid the judge will read back from them.
        Steel is first tidied: triangles that lie in one plane are merged (simplify within 1e-6 mm), which
        removes most needle-thin slivers the cutting leaves on flat faces and makes every later sweep cheaper.
        The part and the block are written as they are."""
        if body not in self.meshes:
            out = turned(body, self.m.R.T)
            tidy = body is not self.m.part and body is not self.m.block
            for attempt in ((out.as_original().simplify(SIMPLIFY), out) if tidy else (out,)):
                mesh = triangles(attempt)
                exact = solids.from_triangles(mesh)
                if exact.status() == m.Error.NoError and exact.volume() > 0:
                    break
            else:
                raise ValueError('Mesh does not close at STL precision.')
            self.meshes[body] = mesh, exact
        return self.meshes[body]

    def obstacle(self, body):
        if body not in self.cleaned:
            self.cleaned[body] = solids.clean(self.exported(body)[1])
        return self.cleaned[body]

    def box(self, body):
        if body not in self.boxes:
            b = np.asarray(body.bounding_box(), float)
            self.boxes[body] = b[:3], b[3:]
        return self.boxes[body]

    def snapshot(self, ways=None, quick=False, near=None, half_hits=None):
        """Sweep the same float32 meshes and move lengths the judge reads. A rejected piece stays in place.
        With `quick` (the name of a new piece) and `near` (a box (lo, hi) around the steel that piece changed), the
        cavity and core are also proved where they changed: with the judge's own prisms of their triangles in
        that box and the judge's measure, so an offer is never refused when it is taken. If supplied, `half_hits`
        records rejected half sweeps against the part for geometric recovery."""
        mold = self.m
        if self.failed_halves:
            quick = False       # a failed half stays in place and can obstruct later pieces
        # Unnumbered sliders, pins and ejectors leave before numbered pieces, including numbered halves.
        # Unnumbered halves and then unnumbered lifters follow.
        front = [s for s in self.sides if s['role'] != 'lifter' and s.get('step') is None]
        numbered = [s for s in self.sides if s.get('step') is not None]
        back = [s for s in self.sides if s['role'] == 'lifter' and s.get('step') is None]
        halves = [dict(name=n, role=n, by='pull', solid=s, moves=[(d, mold.height)])
                  for n,s,d in [('cavity', mold.cavity, UP), ('core', mold.core, DOWN)]
                  if not s.is_empty()]
        for half in halves:
            name = half['name']
            if name in self.half_steps:
                half['step'] = self.half_steps[name]
                half['as_decision'] = dict(kind='order', piece=name, step=half['step'])
                numbered.append(half)
        numbered.sort(key=lambda p: p['step'])
        ordered = front + numbered + [p for p in halves if 'step' not in p] + back
        part_mesh, part = self.exported(mold.part)
        block_mesh, block = self.exported(mold.block)
        far = 4*np.linalg.norm(np.diff(np.asarray(block.bounding_box()).reshape(2, 3), axis=0))
        fixed = [('part',part)]
        near_key = tuple(np.r_[near[0], near[1]]) if near is not None else None
        caught, pieces = [], []
        def stationary(s, note, options):
            mesh, exact = self.exported(s)
            name = f'caught-{len(caught)+1}'
            caught.append(dict(name=name, solid=mesh, note=note, ways=options, at=(mold.R.T@point_in(s)).tolist(),
                               mm3=exact.volume(), score=facts.pending()))
            fixed.append((name, self.obstacle(s)))
        for s in self.lumps:
            stationary(s, self.notes.get(s, 'Part faces above and below hold this steel along the pull.'),
                       (ways or {}).get(s, []))
        waiting = [(p['name'],self.obstacle(p['solid'])) for p in ordered]
        failures = {}
        # A quick proof is for ways out, which are offers, never pieces: taking one as a decision proves every
        # piece again in full. It sweeps only the new piece (named in `quick`), with the engine's own sheets,
        # exact for the mesh like the judge's prisms but far cheaper, and allows half the judge's bite. The
        # pieces already proved keep their proof: cutting the new piece out of the halves only takes steel
        # away from them, and the steel it takes was steel they were already proved to clear.
        sweeper, limit = (sweep, .01) if quick else (solids.sweep, .02)
        for p in ordered:
            _, exact = waiting.pop(0)
            local = bool(quick) and near is not None and p['name'] in ('cavity', 'core')
            if quick and p['name'] != quick and not local:
                continue
            position = np.zeros(3)
            moves = []
            reason = None
            for i,(d,mm) in enumerate(p['moves']):
                direction = mold.R.T@d
                moves.append(dict(dir=direction.tolist(), mm=float(mm)))
                direction /= np.linalg.norm(direction)
                length = far if i+1 == len(p['moves']) else mm
                # Where the path can reach at most: the box around the start and end places of the piece.
                # Steel outside that box cannot be bitten, so it is not swept against (the judge would find 0).
                lo, hi = self.box(exact)
                lo, hi = lo + position, hi + position
                reach = np.minimum(lo, lo + direction*length), np.maximum(hi, hi + direction*length)
                close = []
                for label, obstacle in fixed + waiting:
                    olo, ohi = self.box(obstacle)
                    if np.any(olo > reach[1] + 1e-6) or np.any(ohi < reach[0] - 1e-6):
                        continue
                    close.append((label, obstacle))
                boxes = tuple(sorted({tuple(np.r_[self.box(o)[0], self.box(o)[1]]) for _, o in close}))
                key = (p['solid'], tuple(position), tuple(direction), length, quick, local and near_key)
                path = None
                for label, obstacle in close:
                    if path is None:
                        moved = exact.translate(tuple(position))
                        if local:
                            # the judge's prisms of the half's triangles in the changed box, and nothing else:
                            # the rest of the half was proved before and only lost steel
                            if key not in self.proofs:
                                P, need = judge_prisms(moved, direction, length, [(b[:3], b[3:]) for b in boxes])
                                inside = np.all(P.max(1) >= near[0] - .05, 1) & np.all(P.min(1) <= near[1] + .05, 1)
                                self.proofs[key] = judge_sweep(moved, direction, length, P=P[need & inside],
                                                               alone=True)
                            path = self.proofs[key]
                            if path.is_empty():
                                break
                        elif quick:
                            if key not in self.proofs:
                                self.proofs[key] = sweeper(moved, direction, length)
                            path = self.proofs[key]
                        else:
                            # The judge's prisms that reach these obstacles. A sweep made earlier from a superset
                            # of them is still made only of the judge's own prisms, so it bites exactly where
                            # the judge's would: it is used again instead of sweeping anew.
                            P, need = judge_prisms(moved, direction, length, [(b[:3], b[3:]) for b in boxes])
                            made = self.proofs.setdefault(key, [])
                            path = next((q for have, q in made if np.all(have[need])), None)
                            if path is None:
                                path = judge_sweep(moved, direction, length, P=P[need])
                                made.append((need, path))
                    pair = (path, obstacle)
                    if pair not in self.bites:
                        self.bites[pair] = solids.bite(path, obstacle)[0] if quick and not local else \
                            judged(path, obstacle)
                    amount = self.bites[pair]
                    if amount > (.02 if local else limit):
                        reason = f'Move {i+1} bites {label} by {amount:.4f} mm.'
                        if half_hits is not None and label == 'part' and p['role'] in ('cavity', 'core'):
                            half_hits[p['name']] = (path, obstacle, d, length)
                        break
                if reason:
                    break
                position += direction*mm
            graze = self.half_notes.get(p['name'])
            if reason:
                failures[p['name']] = reason
                if quick and local:
                    continue
                if graze is None:
                    stationary(p['solid'],reason,[])
                    continue
                fixed.append((p['name'], exact))
                moves = []
            info = {k:v for k,v in p.items() if k not in ('solid','moves')}
            if graze is not None:
                if reason:
                    info.update(proof='unproved', note=f'{graze} The rest of the half is unproved. {reason}')
                else:
                    info['note'] = graze + ' The rest of the half clears in the current partition.'
            if p['role'] == 'cavity' and getattr(mold, 'omitted_dust', 0) > 0:
                left = (f'{mold.omitted_dust:.4f} mm3 of mesh slivers thinner than {solids.TAU:g} mm '
                        'are left out of the mold.')
                info['note'] = f"{info['note']} {left}" if info.get('note') else left
            pieces.append(dict(**info, solid=self.exported(p['solid'])[0], moves=moves))
        if not quick:
            failures.update(self.together(numbered, failures, far))
        return dict(part=part_mesh,block=block_mesh,pull=self.pull,pieces=pieces,caught=caught,
                    decisions=self.rows.copy()), failures

    def isolate_graze(self, name, witness):
        """Trace the swept overlap to its original steel and prove the replacement partition in STL coordinates."""
        path, part, direction, length = witness
        hit = path ^ part
        if hit.is_empty():
            return None
        bits = [s for s in hit.decompose() if s.volume() > 0]
        dust = [s for s in bits if s.volume() < strict.MIN_SLIVER]
        dust_volume = sum(s.volume() for s in dust)
        blocking = []
        deepest = 0.0
        cap = 1.0
        for s in bits:
            bite = solids.thickness(s)
            if s.volume() >= strict.MIN_SLIVER:
                bite = max(bite, reach(s, part, cap), reach(s, path, cap))
            if bite > strict.OPENING_LIMIT:
                blocking.append(s)
                deepest = max(deepest, bite)
            elif dust_volume > strict.SLIVER_TOTAL and s.volume() < strict.MIN_SLIVER:
                blocking.append(s)
        if not blocking:
            return None
        mold = self.m
        half = getattr(mold, name)
        source = half ^ sweep(turned(union(blocking), mold.R), -direction, length)
        # A localized graze can hold a small fraction of a half.
        if not 0 < source.volume() <= 0.01 * half.volume():
            return None
        if deepest > strict.OPENING_LIMIT:
            amount = f'{deepest:.4f} mm' if deepest < cap else f'at least {cap:g} mm'
            origin = f'The {name} grazes the part by {amount} here.'
        else:
            origin = f'The {name} grazes the part here in many thin slivers ({dust_volume:.4f} mm3 swept overlap).'
        new = copy(self)
        new.m = copy(mold)
        setattr(new.m, name, half - source)
        new.lumps = self.lumps + [source]
        new.notes = dict(self.notes)
        new.notes[source] = origin
        new.half_notes = dict(self.half_notes)
        new.half_notes[name] = origin
        try:
            result, failures = new.snapshot()
        except (ValueError, m.ManifoldError):
            new = copy(self)
            new.half_notes = dict(self.half_notes)
            new.half_notes[name] = origin + ' The split could not be exported as closed steel.'
            result, failures = new.snapshot()
        return new, result, failures

    def together(self, numbered, failures, far):
        """Pieces with the same step move at the same time: each of their moves starts and ends together, the
        last one running on far beyond the block. The proof in leaving order has already cleared each one
        against the steel that stays; here every pair is swept along its relative motion, phase by phase, with
        the judge's sweep and bite."""
        found = {}
        groups = {}
        for p in numbered:
            if p['name'] not in failures:
                groups.setdefault(p['step'], []).append(p)
        for step, group in groups.items():
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    if b['name'] in found:
                        continue
                    offset = np.zeros(3)
                    A, B = self.obstacle(a['solid']), self.obstacle(b['solid'])
                    for k in range(max(len(a['moves']), len(b['moves']))):
                        def motion(p):
                            if k >= len(p['moves']):
                                return np.zeros(3)
                            d, mm = p['moves'][k]
                            d = self.m.R.T @ np.asarray(d, float)
                            return d / np.linalg.norm(d) * (far if k + 1 == len(p['moves']) else mm)
                        rel = motion(a) - motion(b)
                        size = float(np.linalg.norm(rel))
                        if size > 1e-9:
                            key = A, B, tuple(offset), tuple(rel)
                            if key not in self.pair_proofs:
                                path = solids.sweep(A.translate(tuple(offset)), rel / size, size)
                                self.pair_proofs[key] = judged(path, B)
                            amount = self.pair_proofs[key]
                            if amount > .02:
                                found[b['name']] = (f'Moving together with {a["name"]} in step {step}, the two run '
                                                    f'into each other by {amount:.3f} mm during move {k + 1}.')
                                break
                        offset = offset + rel
        return found

    def cannot_open(self, failures, name, kind):
        """Raise for the first piece the new one stops from leaving, in words that never name the new piece as if
        it had been made."""
        for label, reason in failures.items():
            if label in self.failed_halves:
                continue
            reason = re.sub(rf'\b{re.escape(name)}\b', f'the {kind} asked for', reason)
            if label == name:
                raise ValueError(f'The {kind} asked for cannot leave: {reason[0].lower() + reason[1:]}')
            raise ValueError(f'With the {kind} asked for in place, {label} cannot leave: '
                             f'{reason[0].lower() + reason[1:]}')

    def select(self, p):
        nearest, distance = None, 2.0000001
        probe = m.Manifold.cube((1e-7,)*3, True).translate(p)
        for s in self.lumps:
            hits = s.ray_cast(p, p + np.array([.35,.63,.69])*self.m.far*2)
            if hits and np.dot(hits[0].normal,[.35,.63,.69]) > 0:
                return s
            gap = s.min_gap(probe, 2.01)
            if gap < distance:
                nearest, distance = s, gap
        return nearest

    def obstacles(self, selected, lifter, step=None):
        """A numbered lifter must clear every half still present. A slider can carve a path through a half."""
        stays = [s for s in self.lumps if s is not selected] + [self.later(step, lifter)]
        if lifter and step is not None:
            stays += [getattr(self.m, name) for name in ('cavity', 'core')
                      if name not in self.half_steps or self.half_steps[name] >= step]
        return union(stays)

    def fresh(self, prefix):
        names = {p['name'] for p in self.sides}
        n = 1
        while f'{prefix}-{n}' in names:
            n += 1
        return f'{prefix}-{n}'

    def proposal(self, kind, s, p, d, decision, explain=True):
        mold = self.m
        others = self.obstacles(s, kind=='lifter', step_of(decision))
        if kind == 'ejector':
            diameter = float(decision['diameter_mm'])
            if not np.isfinite(diameter) or diameter <= 0:
                raise ValueError('Pin diameter must be positive.')
            if mold.part.min_gap(m.Manifold.cube((1e-6,)*3, True).translate(p), .1) > .02:
                raise ValueError('The pin tip does not touch the part.')
            pin = turned(m.Manifold.cylinder(mold.far, diameter/2, diameter/2, 48), frame(d).T).translate(p)
            body = pin ^ mold.block
            if depth(body, mold.part) > 1e-6:
                raise ValueError('The pin crosses the part on its way to the block face.')
            if depth(body, union([v['solid'] for v in self.sides])) > 1e-6:
                raise ValueError('A side piece already occupies the pin shaft.')
            return body, [(d,mold.far/4)], None
        if kind == 'slider':
            path = sweep(s,d,mold.far)
            stops = union([path ^ mold.part, path ^ others])
            freed = s
            in_part = depth(path,mold.part)>TOL
            if in_part or depth(path,others)>TOL:
                freed = union(lumps_of(s-sweep(stops,-d,mold.far)))
                if freed.is_empty():
                    raise ValueError(self.slider_refusal(s, d, decision) if explain else
                                     f'Along {self.said(d)} none of this lump has a clear run out.')
                path = sweep(freed,d,mold.far)
            body = (path ^ mold.block) - union([mold.part,others]+[v['solid'] for v in self.sides])
            return body, [(d,mold.far/4)], freed
        if kind != 'lifter':
            raise ValueError('Unknown side action.')
        lump = dict(solid=s, open=[d], dirs=[(d,0,0)])
        step = decision.get('step_mm')
        lift = None
        if step is None:
            lift = mold.two_steps(lump, others)
        else:
            step = float(step)
            if not np.isfinite(step) or step <= 0:
                raise ValueError('The lifter step must be positive.')
            stays = mold.part + others
            if depth(sweep(s,d,step),stays)<=TOL:
                for leave in (DOWN, UP):
                    if depth(sweep(s.translate(d*step),leave,mold.far),stays)<=TOL:
                        lift = dict(solid=s, moves=[(d,step),(leave,mold.height)])
                        break
        if lift is None:
            lift = mold.stepped_share(lump,others,step)
        if not lift:
            raise ValueError(self.lifter_refusal(s, d, decision) if explain else
                             f'No lifter, whole or a share, steps clear along {self.said(d)} and then leaves along '
                             'the pull.')
        return lift['solid'],lift['moves'],lift['solid']

    def order(self, decision, by):
        try:
            name, step = decision.get('piece'), step_of(decision)
            if name not in ('cavity', 'core') or step is None:
                raise ValueError('Give the cavity or core a whole-number step.')
            if getattr(self.m, name).is_empty():
                raise ValueError(f'There is no moving {name} to order.')
            new = copy(self)
            new.half_steps = dict(self.half_steps, **{name: step})
            snap, failures = new.snapshot()
            if failures:
                piece, reason = next(iter(failures.items()))
                steps = {p['name']: p.get('step') for p in self.sides}
                steps.update(new.half_steps)
                when = steps.get(piece)
                when = f'in step {when}' if when is not None else 'during its unnumbered move'
                raise ValueError(f'With {name} at step {step}, {piece} cannot leave {when}. {reason}')
            note = f'The {name} clears the remaining steel at step {step}.'
            riders = [p['name'] for p in self.sides if p.get('leaves_with') == name
                      and (p.get('step') is None or p['step'] > step)]
            if riders:
                note += (f' The following lifters stay in place until their own steps and then withdraw '
                         f'along the {name} direction: {", ".join(riders)}.')
            return new, dict(id=by, made=True, piece=name, freed_mm3=0., left_mm3=0., note=note), snap
        except (TypeError, ValueError, OverflowError, RuntimeError) as error:
            return None, rejected(decision, str(error), by=by), None

    def attempt(self, decision, by, selected=None, quick=False):
        if isinstance(decision, dict) and 'name' in decision:
            kind = decision.get('kind')
            prefix = 'pin' if kind == 'ejector' else kind
            name = decision['name']
            if prefix not in ('slider', 'lifter', 'pin'):
                return None, rejected(decision, 'Only side pieces can be named.', by=by), None
            if not isinstance(name, str) or not re.fullmatch(prefix + r'-[1-9][0-9]*', name):
                return None, rejected(decision, f'Use {prefix}-N with a whole number N starting at 1.', by=by), None
            if any(p['name'] == name for p in self.sides):
                return None, rejected(decision, f'Another piece already holds the name {name}.', by=by), None
        if isinstance(decision, dict) and decision.get('kind') == 'order':
            return self.order(decision, by)
        if isinstance(decision, dict) and (decision.get('kind') == 'slider' and 'faces' in decision
                                           or decision.get('kind') == 'pin'):
            return self.attempt_chosen(decision, by)
        vol = 0.
        try:
            def vector(key):
                v = np.asarray(decision[key],float)
                if v.shape != (3,) or not np.all(np.isfinite(v)):
                    raise ValueError('Position and direction need three finite coordinates.')
                return self.m.R@v
            p, d = vector('at'), vector('dir')
            length = np.linalg.norm(d)
            if not np.isfinite(length) or length == 0:
                raise ValueError('A finite, nonzero direction is needed to move steel.')
            d /= length
            kind = decision['kind']
            s = selected
            if kind != 'ejector' and s is None:
                s = self.select(p)
                if s is None:
                    raise ValueError('There is no caught steel within 2 mm of this point.')
                if decision.get('cut') is not None and kind != 'ejector':
                    # The engineer bounds the piece by planes (a segment of a collapsing core, say): only the
                    # lump's steel on the side each normal points to is used; the rest stays caught.
                    piece = s
                    for q, n in planes(decision['cut'], self.m.R):
                        piece = piece.trim_by_plane(tuple(n), float(n @ q))
                    found = lumps_of(piece)
                    if not found:
                        raise ValueError('The cut leaves none of the caught steel at this point.')
                    piece = found[0]
                    rest = lumps_of(s - piece)
                    split = copy(self)
                    split.m = copy(self.m)
                    settle(split.m, [s - piece], rest)
                    split.lumps = sorted([v for v in self.lumps if v is not s] + [piece] + rest,
                                         key=lambda l: -l.volume())
                    return split.attempt(decision, by, piece, quick)
            vol = s.volume() if s is not None else 0.
            body, moves, freed = self.proposal(kind,s,p,d,decision,explain=by != 'guess')
            new = copy(self)
            new.m = copy(self.m)
            if kind != 'lifter':
                new.m.core, new.m.cavity = self.m.core-body, self.m.cavity-body
            if kind == 'ejector':
                affected = [v for v in self.lumps if (v ^ body).volume() > 1e-8]
                vol = sum(v.volume() for v in affected)
                left = [rem for v in affected for rem in lumps_of(v-body)]
            else:
                affected = [s]
                left = lumps_of(s-freed) if freed is not s else []
            new.lumps = sorted([v for v in self.lumps if v not in affected]+left,key=lambda l:-l.volume())
            if kind == 'ejector':
                settle(new.m, [v - body for v in affected], left, body)
            elif freed is not s:
                settle(new.m, [s - freed], left, body)
            name = decision['name'] if 'name' in decision else self.fresh(kind)
            step = step_of(decision)
            replay = dict(kind=kind, at=np.asarray(decision['at'],float).tolist(),
                          dir=np.asarray(decision['dir'],float).tolist())
            if decision.get('cut') is not None and kind != 'ejector':
                replay['cut'] = [dict(at=np.asarray(c['at'], float).tolist(), normal=np.asarray(c['normal'], float).tolist())
                                 for c in decision['cut']]
            info = dict(name=name, role=kind, by=by, as_decision=replay,solid=body,moves=moves)
            if 'name' in decision:
                replay['name'] = name
            if kind=='ejector':
                replay['diameter_mm'] = float(decision['diameter_mm'])
            if kind=='lifter':
                replay['step_mm'] = moves[0][1]
                info['leaves_with'] = 'core' if moves[1][0][2]<0 else 'cavity'
            if step is not None:
                replay['step'] = info['step'] = step
            new.sides = self.sides+[info]
            changed = None
            if quick:
                # where the cavity and core changed: the piece cut out of them, and the lump it came from
                bb = np.array([np.asarray(x.bounding_box(), float) for x in (body, s) if x is not None and not x.is_empty()])
                lo, hi = bb[:, :3].min(0), bb[:, 3:].max(0)
                changed = (self.m.R.T @ np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                                                  for z in (lo[2], hi[2])]).T).T
                changed = changed.min(0), changed.max(0)
            snap, failures = new.snapshot(quick=name if quick else False, near=changed)
            self.cannot_open(failures, name, kind)
            new.failed_halves = set(failures)
            remainder = sum(l.volume() for l in left)
            note = 'The whole lump leaves this way: its path clears the part and the steel still in place.'
            if kind == 'ejector':
                note = 'The pin leaves cleanly along its own axis.'
                if remainder > 1e-8:
                    note += (f' It passes through caught steel; {remainder:.0f} mm3 of that steel stays caught '
                             'around the pin.')
            elif remainder > 1e-8 and not quick and by != 'guess':     # a guessed piece's row is never shown
                note = self.share_note(kind, s, union(left), d, moves, vol, remainder, step)
            if kind == 'lifter' and not quick and by != 'guess':
                (d1, mm), (d2, _) = moves
                how = ('the step asked for' if decision.get('step_mm') is not None else
                       'the shortest step found that frees this much')
                note += (f' The lifter steps {mm:.2f} mm along {self.said(d1)} ({how}), then leaves along the pull '
                         f'with the {"core" if d2[2] < 0 else "cavity"}.')
            row = dict(id=by,made=True,piece=name,freed_mm3=vol-remainder,left_mm3=remainder,note=note)
            return new,row,snap
        except (ValueError,TypeError,KeyError,OverflowError,RuntimeError) as error:
            return None,rejected(decision,str(error),vol,by=by),None

    def chosen_faces(self, faces):
        """Face indices for a chosen slider's `faces`: indices into read()'s faces, or {"at": point} (the face
        nearest the point, within 0.5 mm)."""
        fm = self.m.faces
        if isinstance(faces, (str, bytes, dict)) or not hasattr(faces, '__iter__'):
            raise ValueError('A chosen slider needs a list of faces.')
        ids = []
        count = fm.count
        for f in faces:
            if isinstance(f, dict):
                v = np.asarray(f.get('at'), float)
                if v.shape != (3,) or not np.all(np.isfinite(v)):
                    raise ValueError('A face given by a point needs three finite coordinates in "at".')
                face = fm.nearest(self.m.R @ v)
                if face is None:
                    raise ValueError(f'No face of the part lies within 0.5 mm of the point {self.said(self.m.R @ v)}.')
            else:
                if isinstance(f, bool) or not isinstance(f, (int, np.integer)) and not (
                        isinstance(f, float) and f.is_integer()):
                    raise ValueError('A face is an index into the faces of the part, or {"at": [x, y, z]}.')
                face = int(f)
                if not fm.from_read:
                    raise ValueError('Faces can be given by number only for triangles that came from read(); '
                                     'give a point on the face instead.')
                if face < 0 or face >= count or not (fm.labels == face).any():
                    raise ValueError(f'The part has no face {face} with triangles (it has {count} faces).')
            if face not in ids:
                ids.append(face)
        if not ids:
            raise ValueError('A chosen slider needs at least one face.')
        return ids

    def attempt_chosen(self, decision, by):
        """A slider on faces the engineer chose, or a pin the engineer placed: the steel of the cavity and the
        core inside an outline (the chosen faces seen along the move, or the pin's circle), from the part out to
        the block. Steel in that outline that cannot leave along the move stays where it was, with the halves."""
        mold = self.m
        kind = decision.get('kind')
        try:
            v = np.asarray(decision.get('dir'), float)
            if v.shape != (3,) or not np.all(np.isfinite(v)) or np.linalg.norm(v) == 0:
                raise ValueError('A finite, nonzero direction is needed to move steel.')
            d = mold.R @ (v / np.linalg.norm(v))
            step = step_of(decision)
            fm = mold.faces
            said = self.said(d)
            corners = np.array([[x, y, z] for x in (mold.lo[0], mold.hi[0]) for y in (mold.lo[1], mold.hi[1])
                                for z in (mold.lo[2], mold.hi[2])])
            top = float((corners @ d).max()) + 1.0
            if kind == 'pin':
                col, replay, ids, diameter = self.pin_column(decision, d, corners)
                asked = None
            else:
                ids = self.chosen_faces(decision.get('faces'))
                sel = np.isin(fm.ready(), ids)
                T, normals, area = fm.T[sel], fm.n[sel], fm.area[sel]
                asked = float(area.sum())
                facing = normals @ d
                front = facing > 1e-6
                if area[front].sum() <= 1e-6 * max(asked, 1e-9):
                    if area[facing < -1e-6].sum() > 1e-6 * max(asked, 1e-9):
                        raise ValueError(f'Along {said} a slider would push into these faces: they face away from '
                                         'that direction, so the steel in front of them cannot leave that way. Try '
                                         'the direction the faces look towards.')
                    raise ValueError(f'These faces run parallel to {said}: a slider moving that way would slide along '
                                     'them, so there is no steel in front of them to take. Choose the faces it would '
                                     'leave (those facing that way) and these ones come with it where they border '
                                     'them.')
                col = column(T[front], d, top)
                given = ids if fm.from_read else [dict(at=(mold.R.T @ fm.centre(i)).tolist()) for i in ids]
                replay = dict(kind='slider', faces=given, dir=v.tolist())
            what = 'pin' if kind == 'pin' else 'slider'
            if decision.get('cut') is not None:
                # bounded by the engineer's planes (four sliders around one round face, say)
                for q, n in planes(decision['cut'], mold.R):
                    col = col.trim_by_plane(tuple(n), float(n @ q))
                replay['cut'] = [dict(at=np.asarray(c['at'], float).tolist(),
                                      normal=np.asarray(c['normal'], float).tolist()) for c in decision['cut']]
            room = col ^ union([mold.cavity, mold.core])

            def resting(solid, toward=None):
                if solid.is_empty():
                    return True
                touch = contact(solid, fm, toward=toward)
                return (touch.sum() if ids is None else touch[ids].sum()) <= 1e-6
            if resting(room):
                where = 'on the part inside this circle' if kind == 'pin' else 'on these faces'
                raise ValueError(f'No steel of the cavity or the core rests {where}' +
                                 (': side pieces already made take it.' if self.sides else '.'))
            stays = [('the part', mold.part), ('caught steel', union(self.lumps)),
                     ('a piece that leaves later', self.later(step, False))]
            shadows = []
            for label, solid in stays:
                near = solid ^ col if not solid.is_empty() else solid
                if not near.is_empty():
                    shadows.append((label, sweep(near, -d, mold.far)))
            body = room - union([s for _, s in shadows])
            pieces = lumps_of(body)
            keep = [c for c in pieces if not resting(c)]
            if len(keep) < len(pieces):
                # Steel in the outline that does not rest on the part stays with the halves; whatever lies behind
                # it along the move cannot leave either.
                apart = union([c for c in pieces if not any(c is k for k in keep)])
                shadows.append(('steel that stays with the cavity or core', sweep(apart, -d, mold.far)))
                body = union(keep) - shadows[-1][1]
                keep = [c for c in lumps_of(body) if not resting(c)]
            body = union(keep)
            # Steel resting on the faces that cannot leave: it stays where it was, with the halves.
            # (Only steel on faces that look along the move counts: steel behind the part never could leave.)
            held = union([c for c in lumps_of(room - body) if not resting(c, d)] if not body.is_empty()
                         else lumps_of(room))
            blockers = [label for label, s in shadows if not held.is_empty() and (s ^ held).volume() > 1e-3]
            if body.is_empty():
                where = 'inside this circle' if kind == 'pin' else 'in front of these faces'
                raise ValueError(f'Along {said} the steel {where} would run into '
                                 f'{" and ".join(blockers or ["the part"])}: none of it has a clear run out.')
            face_area = fm.face_area()
            # contact() counts a steel triangle whose middle lies on a face whole; over a hole in the face (a
            # screw hole the outline fills) that counted steel against nothing, so no face is formed beyond its area
            formed = np.minimum(contact(body, fm), face_area)
            forms = [int(i) for i in np.nonzero(formed > np.maximum(0.01, 1e-3 * face_area))[0]]
            held_mm3 = held.volume()
            when = (f'in step {step}' if step is not None else
                    'before the cavity and the core')
            if kind == 'pin':
                formed_mm2 = float(formed.sum())
                note = (f'The pin, {diameter:.2f} mm across, forms {formed_mm2:.0f} mm2 of the part and leaves along '
                        f'{said}, {when}.')
            else:
                formed_mm2 = float(formed[ids].sum())
                note = (f'The slider forms {formed_mm2:.0f} of the {asked:.0f} mm2 asked for and leaves along '
                        f'{said}, {when}.')
                if formed_mm2 < 0.995 * asked:
                    missing = [i for i in ids if formed[i] < 0.995 * face_area[i]]
                    why = []
                    if area[facing < -1e-6].sum() > 1e-3:
                        why.append('some of it faces away from the move, so no slider moving that way can form it')
                    if blockers:
                        why.append(f'{" and ".join(blockers)} {"stand" if len(blockers) > 1 else "stands"} in '
                                   'front of the steel on the rest')
                    if area[np.abs(facing) <= 1e-6].sum() > 1e-3:
                        why.append('some of it runs parallel to the move and has no steel in front of it')
                    if decision.get('cut') is not None:
                        why.append('the cut leaves part of it to other pieces')
                    taken = sum(1 for p in self.sides if p['role'] != 'lifter')
                    other = ('side pieces made earlier take the steel on the rest' if taken else
                             'the steel on the rest is not in the cavity or the core')
                    note += (f' Not all of face{"s" if len(missing) > 1 else ""} {", ".join(map(str, missing))} '
                             f'is formed: {"; ".join(why) or other}.')
            also = [i for i in forms if kind != 'pin' and i not in ids]
            if also:
                note += (f' Its steel also rests on face{"s" if len(also) > 1 else ""} '
                         f'{", ".join(map(str, also[:-1])) + " and " if len(also) > 1 else ""}{also[-1]} '
                         f'({float(formed[also].sum()):.0f} mm2), next to the faces asked for, so it forms '
                         f'{"them" if len(also) > 1 else "it"} too.')
            if held_mm3 > 1e-3:
                up = (held ^ mold.cavity).volume() if not mold.cavity.is_empty() else 0.
                down = (held ^ mold.core).volume() if not mold.core.is_empty() else 0.
                where = ('the cavity' if down <= 1e-3 * held_mm3 else 'the core' if up <= 1e-3 * held_mm3 else
                         f'the cavity ({up:.0f} mm3) and the core ({down:.0f} mm3)')
                note += (f' {held_mm3:.0f} mm3 of steel on {"the part inside the circle" if kind == "pin" else "these faces"} '
                         f'cannot leave this way{" (" + " and ".join(blockers) + " in the way)" if blockers and kind == "pin" else ""}; '
                         f'it stays with {where}.')
            new = copy(self)
            new.m = copy(mold)
            new.m.core, new.m.cavity = mold.core - body, mold.cavity - body
            name = decision['name'] if 'name' in decision else self.fresh(what)
            if 'name' in decision:
                replay['name'] = name
            if step is not None:
                replay['step'] = step
            info = dict(name=name, role='slider', by=by, as_decision=replay, forms=forms, solid=body,
                        moves=[(d, mold.far / 4)])
            if step is not None:
                info['step'] = step
            new.sides = self.sides + [info]
            snap, failures = new.snapshot()
            self.cannot_open(failures, name, what)
            new.failed_halves = set(failures)
            row = dict(id=by, made=True, piece=name, freed_mm3=0., left_mm3=0., formed_mm2=formed_mm2,
                       held_mm3=held_mm3, mm3=body.volume(), note=note)
            if asked is not None:
                row['asked_mm2'] = asked
            return new, row, snap
        except (ValueError, TypeError, KeyError, OverflowError, RuntimeError) as error:
            row = rejected(decision, str(error), by=by)
            row.update(formed_mm2=0.)
            return None, row, None

    def pin_column(self, decision, d, corners):
        """The prism of a pin along d: a circle through `at` with `diameter_mm`, or the polygon of a bore's own
        triangles ("faces": [a cylinder face]) so the pin fills the bore exactly. Returns (column, as_decision,
        None, diameter)."""
        mold = self.m
        fm = mold.faces
        R = frame(d)
        replay = dict(kind='pin', dir=np.asarray(decision['dir'], float).tolist())
        if decision.get('faces') is not None:
            ids = self.chosen_faces(decision['faces'])
            if len(ids) != 1:
                raise ValueError('A pin fills one bore: give one cylinder face.')
            Q = fm.T[fm.ready() == ids[0]].reshape(-1, 3) @ R.T
            hull = m.CrossSection.hull_points(Q[:, :2])
            flat = np.linalg.svd(Q[:, :2] - Q[:, :2].mean(0), compute_uv=False)
            if hull.area() <= 1e-6 or np.ptp(Q[:, 2]) <= 1e-6 or flat.min() < 1e-3 * flat.max():
                raise ValueError(f'Face {ids[0]} is not a bore along {self.said(d)}: seen along the pin it does not '
                                 'enclose any area.')
            # the bore's faces must run along the pin, or the pin would not slide out of it
            sel = fm.ready() == ids[0]
            if np.max(np.abs(fm.n[sel] @ d)) > 1e-3:
                raise ValueError(f'Face {ids[0]} does not run along {self.said(d)}; a pin that fills it must leave '
                                 'along its axis.')
            outline = hull
            diameter = 2 * np.sqrt(hull.area() / np.pi)
            replay['faces'] = ids if fm.from_read else [dict(at=(mold.R.T @ fm.centre(ids[0])).tolist())]
        else:
            at = np.asarray(decision.get('at'), float)
            size = float(decision.get('diameter_mm', np.nan))
            if at.shape != (3,) or not np.all(np.isfinite(at)):
                raise ValueError('A pin needs a point on its axis ("at") or the bore it fills ("faces").')
            if not np.isfinite(size) or size <= 0:
                raise ValueError('Pin diameter must be positive.')
            centre = (R @ (mold.R @ at))[:2]
            outline = m.CrossSection.circle(size / 2, 96).translate(tuple(centre))
            diameter = size
            replay.update(at=at.tolist(), diameter_mm=size)
        h = corners @ d
        low, high = float(h.min()) - 1.0, float(h.max()) + 1.0
        return turned(outline.extrude(high - low).translate((0, 0, low)), R.T), replay, None, diameter

    def later(self, step, lifter):
        """Steel of side pieces still in place while a piece of this step leaves (step None: today's order, where
        sliders and pins leave before every numbered piece and before the halves, and lifters after them)."""
        return union([p['solid'] for p in self.later_pieces(step, lifter)])

    def later_pieces(self, step, lifter):
        stays = []
        for p in self.sides:
            other = p.get('step')
            if step is None:
                if other is not None and not lifter:
                    stays.append(p)
                elif other is None and p['role'] == 'lifter' and not lifter:
                    stays.append(p)
            elif other is None and p['role'] == 'lifter':
                stays.append(p)
            elif other is not None and other > step:
                stays.append(p)
        return stays

    def named(self, selected, lifter, step=None):
        """What obstacles() is made of, by name: the part, the other caught lumps (named as the caught list names
        them), the side pieces still in place and, for a numbered lifter, the halves still in place."""
        out = [('the part', self.m.part, None)]
        out += [(f'caught-{i + 1}', v, None) for i, v in enumerate(self.lumps) if v is not selected]
        for p in self.later_pieces(step, lifter):
            when = f'step {p["step"]}' if p.get('step') is not None else (
                'after the halves' if p['role'] == 'lifter' else 'before the halves')
            out.append((p['name'], p['solid'], when))
        if lifter and step is not None:
            for name in ('cavity', 'core'):
                if not getattr(self.m, name).is_empty() and (name not in self.half_steps or self.half_steps[name] >= step):
                    when = f'step {self.half_steps[name]}' if name in self.half_steps else 'unnumbered, after every numbered piece'
                    out.append((f'the {name}', getattr(self.m, name), when))
        return out

    def in_the_way(self, path, stays):
        """[(name, mm, when)] of the named obstacles a path bites deeper than the engine allows, deepest first."""
        hits = [(n, depth(path, b), w) for n, b, w in stays if not b.is_empty()]
        return sorted([h for h in hits if h[1] > TOL], key=lambda h: -h[1])

    @staticmethod
    def listed(hits):
        words = [f'{n} by {mm:.2f} mm' + (f' ({w})' if w and not n.startswith('the ') else '') for n, mm, w in hits]
        return ', '.join(words[:-1]) + (' and ' if len(words) > 1 else '') + words[-1] if words else ''

    def order_hint(self, hits, kind, step):
        """A way forward when what blocks is a piece or a half that leaves later than this one."""
        later = list(dict.fromkeys(n for n, _, w in hits if w is not None))
        if not later or step is None:
            return ''
        halves = [n[4:] for n in later if n in ('the cavity', 'the core')]
        if halves:
            return (f' The order is what blocks it: this {kind} is numbered (step {step}), so it leaves while '
                    f'the {" and the ".join(halves)} {"is" if len(halves) == 1 else "are"} still in place. Give '
                    f'{"it" if len(halves) == 1 else "them"} an earlier step, e.g. '
                    f'{{"kind": "order", "piece": "{halves[0]}", "step": {max(step - 1, 0)}}}, or leave this {kind} '
                    'unnumbered so it leaves after the halves.')
        return (f' The order is what blocks it: {", ".join(later)} {"leaves" if len(later) == 1 else "leave"} after '
                f'step {step}. Give this {kind} a later step, or the blocking piece an earlier one.')

    def lifter_refusal(self, s, d, decision):
        """Why no lifter (whole or share) steps along d and then leaves: what it runs into, and by how much."""
        mold = self.m
        step = step_of(decision)
        stays = self.named(s, True, step)
        given = decision.get('step_mm')
        V = arrays(s)[0]
        mm = float(given) if given is not None else float(np.ptp(V @ d)) + 1.0
        how = 'the step asked for' if given is not None else "the lump's depth along the step, plus 1 mm"
        during = self.in_the_way(sweep(s, d, mm), stays)
        text = (f'No lifter, whole or a share of this lump, can step along {self.said(d)} and then leave along '
                f'the pull. Stepping {mm:.2f} mm ({how})')
        text += f' it would run into {self.listed(during)}.' if during else ' it runs into nothing.'
        after = []
        for d2, half in ((DOWN, 'core'), (UP, 'cavity')):
            hits = self.in_the_way(sweep(s.translate(tuple(d * mm)), d2, mold.far), stays)
            after.append(f'leaving with the {half} it would run into {self.listed(hits)}' if hits else
                         f'it could leave with the {half}')
            during = during + hits
        text += ' After that step, ' + '; '.join(after) + '.'
        return text + self.order_hint(during, 'lifter', step)

    def slider_refusal(self, s, d, decision):
        step = step_of(decision)
        hits = self.in_the_way(sweep(s, d, self.m.far), self.named(s, False, step))
        text = (f'Along {self.said(d)} none of this lump has a clear run out: it would run into '
                f'{self.listed(hits) or "the part"}.')
        return text + self.order_hint(hits, 'slider', step)

    def said(self, d):
        x, y, z = self.m.R.T @ d + 0.0
        return f'({x:.2f}, {y:.2f}, {z:.2f})'

    def share_note(self, kind, s, rest, d, moves, vol, remainder, step=None):
        """Plain words for a decision that frees only a share of its lump: how much, and what holds the rest."""
        mold = self.m
        others = self.obstacles(s, kind == "lifter", step)
        head = (f'Only a share can leave this way: {vol-remainder:.0f} of {vol:.0f} mm3. '
                f'The other {remainder:.0f} mm3 stays caught')
        near = 'caught steel next to it' if step is None else 'steel still in place next to it'
        if kind == 'slider':
            path = sweep(rest, d, mold.far)
            into = [w for w, b in (('the part', mold.part), (near, others)) if depth(path, b) > TOL]
            what = ' and '.join(into) or 'the part'
            return (f'{head}, because moving along {self.said(d)} it would run into {what}. '
                    'The slider takes only the steel that has a clear run out.')
        (d1, step), (d2, _) = moves
        def hits(path):
            return ' and '.join(w for w, b in (('the part', mold.part), (near, others))
                                if depth(path, b) > TOL)
        during = hits(sweep(rest, d1, step))
        after = hits(sweep(rest.translate(tuple(d1 * step)), d2, mold.far))
        half = 'core' if d2[2] < 0 else 'cavity'
        why = []
        if during:
            why.append(f'it would run into {during} during the {step:.1f} mm step along {self.said(d1)}')
        if after:
            why.append(f'after the step {after} would still be in its way out with the {half}')
        why = ', and '.join(why) or 'it could not be split off cleanly from the share that moves'
        return f'{head}, because {why}. The lifter takes only the steel that can step clear and leave.'

    def options(self,s,offered,more=False):
        mold = self.m
        others = self.obstacles(s,False)
        lump = self.lumpinfo.setdefault(s, dict(solid=s))
        at = (mold.R.T@point_in(s)).tolist()
        def option(kind,d):
            return dict(kind=kind,at=at,dir=(mold.R.T@d).tolist())
        tests = mold.straight(lump,others)
        if more:
            # a lifter beside the sliders already found (two_steps needs the open directions straight() found)
            # (not for a lump whose whole way leaves fins behind: lifting the whole lump drags them through the wall)
            if all(w['kind'] != 'lifter' for w in offered) and not lump.get('finned'):
                lift = mold.two_steps(lump,self.obstacles(s,True))
                if lift:
                    d, step = lift['moves'][0]
                    yield dict(**option('lifter',d), step_mm=step)
            return
        for t in sorted(tests,key=lambda t:t['room']):
            if t['bite'] <= TOL:
                yield option('slider',t['dir'])
        if offered:
            return
        rest = self.obstacles(s,True)
        # A straight move that leaves behind only fins thinner than dust (they go with the cavity) is a whole way
        # out; it is tried first, and then nothing slower is needed.
        partial = mold.partly(lump,others)
        if partial and not lumps_of(s - partial['freed']):
            lump['finned'] = True
            yield option('slider',partial['dir'])
            partial = None
            if any(w.get('whole') for w in offered):
                return
        lift = mold.two_steps(lump,rest)
        if lift:
            d, step = lift['moves'][0]
            yield dict(**option('lifter',d), step_mm=step)
        if partial:
            yield option('slider',partial['dir'])
        if any(w.get('whole') for w in offered):
            return      # a share-cutting lifter cannot beat a way that already frees the whole lump
        share = mold.stepped_share(lump,rest,halvings=3)     # an offer: a decision shortens it further
        if share:
            d,step = share['moves'][0]
            yield dict(**option('lifter',d),step_mm=step)
        if not self.m.late():
            self.notes[s] = self.m.why(lump)


def initial(tri,pull,deadline,checkpoint):
    """The two halves and the caught steel, proved. Returns (state, result)."""
    state = Partition(tri,pull,deadline)
    hits = {}
    result,failures = state.snapshot(half_hits=hits)
    if 'cavity' in hits and 0 < state.m.fin_dust <= state.m.dust_budget and not state.m.late():
        # A thin fin can cross deep into a rib. Try the cavity without its tessellation dust first.
        repair = copy(state)
        repair.m = copy(state.m)
        repair.m.cavity = state.m.bare_cavity
        repair.m.omitted_dust = state.m.fin_dust
        repair_hits = {}
        repaired, remaining = repair.snapshot(half_hits=repair_hits)
        if 'cavity' not in remaining and set(remaining) < set(failures):
            state, result, failures = repair, repaired, remaining
            hits = repair_hits
    if failures and not state.m.late():
        # A nearly parallel sheet can produce a different boundary after STL
        # rounding. Recut the shadows as individual triangular prisms.
        repair = copy(state)
        repair.m = copy(state.m)
        repair.lumps = repair.m.halves(solids.sweep)
        repair_hits = {}
        repaired, remaining = repair.snapshot(half_hits=repair_hits)
        if len(remaining) < len(failures):
            state, result = repair, repaired
            failures = remaining
            hits = repair_hits
    for label, witness in hits.items():
        if label in failures and not state.m.late():
            fixed = state.isolate_graze(label, witness)
            if fixed is not None:
                state, result, failures = fixed
    blocked = set(failures) - state.half_notes.keys()
    state.failed_halves = set(failures) - blocked
    if blocked:
        for label, note in failures.items():
            if label not in blocked:
                continue
            steel = getattr(state.m,label)
            state.lumps.append(steel)
            state.notes[steel] = note
            setattr(state.m,label,m.Manifold())
        result,_ = state.snapshot()
    checkpoint(state,result,0)
    return state,result


class Memo:
    """What one worker remembers about one part and pull: the proved state after the halves and after every
    run of decisions it has built, so a build whose decisions extend an earlier one only does the new work.
    Every remembered state was proved in full when it was made; nothing is remembered from a build that ran
    out of time, since a search cut short by the clock can give a different answer."""
    LIMIT = 48

    def __init__(self):
        self.base = None
        self.steps = OrderedDict()
        self.finished = OrderedDict()       # (decisions key, guess) -> (proved state, final result)

    def get(self, key):
        if key in self.steps:
            self.steps.move_to_end(key)
            return self.steps[key]
        return None

    def put(self, key, value):
        self.steps[key] = value
        while len(self.steps) > self.LIMIT:
            self.steps.popitem(last=False)

    def done(self, key, value):
        self.finished[key] = value
        while len(self.finished) > self.LIMIT:
            self.finished.popitem(last=False)


MEMOS = OrderedDict()


def memo_for(tri, pull, labels=None):
    geometry = hashlib.sha1(np.ascontiguousarray(tri, dtype=np.float64).tobytes()
                            + np.asarray(pull, dtype=np.float64).tobytes()).digest()
    # The same triangles can be supplied directly or with different STEP face numbering.
    face_key = None if labels is None else hashlib.sha256(pickle.dumps(labels, protocol=5)).digest()
    key = geometry, face_key
    if key not in MEMOS:
        MEMOS[key] = Memo()
        while len(MEMOS) > 4:
            MEMOS.popitem(last=False)
    MEMOS.move_to_end(key)
    return MEMOS[key]


def decision_key(d, by):
    try:
        return by, json.dumps(d, sort_keys=True)
    except (TypeError, ValueError):
        return by, repr(d)


def run(tri,pull,decisions,guess,deadline,emit,memo=None,labels=None,with_ways=True,retain=None):
    start = time.perf_counter()
    memo = memo or Memo()
    deadline -= .12
    def publish(state, result):
        if retain is not None:
            retain(state, result)
        emit(result)

    def checkpoint(state, result, done):
        snap = dict(result, decisions=state.rows+[rejected(d,TIMEOUT,by=ident(d,j)) for j,d in enumerate(decisions)][done:])
        snap['caught'] = [dict(l,note=l['note']+' '+TIMEOUT) if i < len(state.lumps) and not l['ways']
                          and 'time budget' not in l['note'] else l for i,l in enumerate(snap['caught'])]
        publish(state, snap)
    fresh = memo.base is not None       # True while the state in hand has not been sent as a checkpoint
    if memo.base is None:
        state, result = initial(tri, pull, deadline, checkpoint)
        if state.m.late():
            return
        memo.base = state, result
    state, result = memo.base
    state.m.deadline = deadline
    state.m.faces.give(labels)
    key = ()
    for i,d in enumerate(decisions):
        by = ident(d, i)
        key += (decision_key(d, by),)
        known = memo.get(key)
        if known:
            state, result = known
            state.m.deadline = deadline
            fresh = True
            continue
        if fresh:
            checkpoint(state, result, i)
            fresh = False
        if state.m.late():
            return
        new,row,snap = state.attempt(d,by)
        if new:
            state,result = new,snap
        else:
            state = copy(state)
        state.rows = state.rows + [row]
        if state.m.late():
            checkpoint(state, result, i+1)
            return
        memo.put(key, (state, result))
        checkpoint(state, result, i+1)
    if not guess and not with_ways:
        publish(state, dict(result, decisions=state.rows))
        return
    done = memo.finished.get((key, guess))
    if done:
        publish(*done)
        return
    if fresh:
        checkpoint(state, result, len(decisions))
    proved = state
    def progress(s, r):
        nonlocal proved
        proved = s
        checkpoint(s, r, len(decisions))

    final, complete = (guessed if guess else find_ways)(state, result, progress, start + WAYS_BOX)
    if final is not None:
        if complete:
            memo.done((key, guess), (proved, final))
        publish(proved, final)


def guessed(state, result, checkpoint, box):
    """The engine's own pieces for everything still caught, after the decisions. Uses the whole budget.

    Pieces are looked for with the quick proof, and the whole mold is proved with the judge's own sweep every
    PROOF_EVERY seconds, when the budget is about to run out, and at the end. Only a fully proved state is
    ever sent. If a full proof finds a bite, the search goes back to the last proved state and carries on
    proving every piece in full as it is found (as the first pass did)."""
    proved = state
    last = time.perf_counter()
    tried = {}                   # lump -> what stopped the last way tried for it (kept while the lump is unchanged)
    made = len(state.sides)

    def told(state, result):
        """A proved state as it stands if the budget stops the guess here: every lump still caught says so, and
        whether the guess had tried it. Only a finished guess is the same on every run; this one may not be."""
        result = dict(result, caught=[dict(c) for c in result['caught']])
        n = len(state.sides) - made
        for i, s in enumerate(state.lumps):
            if i >= len(result['caught']) or result['caught'][i]['ways']:
                continue
            done = f'{n} piece{"s" if n != 1 else ""} guessed and proved by then'
            if tried.get(s):
                why = f'{tried[s]} Then the time budget stopped the guess ({done})'
            else:
                why = f'The time budget stopped the guess before it found a proved way for this steel ({done})'
            earlier = state.notes.get(s)
            note = f'{why}. A longer budget, or another run, may free more of it.'
            result['caught'][i]['note'] = f'{earlier} {note}' if earlier else note
        checkpoint(state, result)

    cost = [None]                # seconds the last full proof took; the first piece found is proved at once to learn it
    careful = False
    pending = False

    def prove():
        nonlocal proved, last, careful, state, result, pending
        t = time.perf_counter()
        snap, failures = state.snapshot()
        cost[0] = time.perf_counter() - t
        pending = False
        if any(label not in state.failed_halves for label in failures):
            state, careful = proved, True
            return False
        proved, result, last = state, snap, time.perf_counter()
        told(state, result)
        return True

    def short():
        return state.m.deadline - time.perf_counter() < 1.3 * (cost[0] or 1.0) + .3

    blocked = {}
    while True:
        moved = False
        for s in state.lumps:
            if state.m.late() or (pending and short()):
                break
            if s in blocked:
                continue
            blocked[s] = None
            for opt in state.options(s, []):
                if state.m.late() or (pending and short()):
                    break
                new, row, snap = state.attempt(opt, 'guess', s, quick=not careful)
                if new:
                    state, moved, blocked = new, True, {}
                    if careful:
                        proved, result = state, snap
                        told(state, result)
                    else:
                        pending = True
                        if cost[0] is None or time.perf_counter() - last > max(PROOF_EVERY, 3 * cost[0]) or short():
                            prove()
                    break
                blocked[s] = tried[s] = row['note']
            if moved:
                break
        if state.m.late() or (pending and short()):
            if pending and not state.m.late():
                prove()
            return None, False      # out of time: the last proved checkpoint stands
        if not moved:
            if pending and not prove():
                blocked = {}
                continue            # a bite was found: search again from the last proved state, carefully
            break
    result = dict(result, caught=[dict(c) for c in result['caught']])
    for i, s in enumerate(state.lumps):
        result['caught'][i]['note'] = blocked.get(s) or state.notes.get(s, result['caught'][i]['note'])
    # the guess tried every way it knows for what is left: none was proved
    return dict(result, decisions=state.rows), scored(state, result, {})


def find_ways(state, result, checkpoint, box, lump=None, full_proof=False):
    """Up to three proved ways out for every caught lump, best first. The first way for each lump is looked
    for before a second for any, and second ways only while the time box lasts."""
    result = dict(result, caught=[dict(c, ways=[]) for c in result['caught']])
    ways = {s: [] for s in state.lumps}
    made = {s: [] for s in state.lumps}         # (way, the state it leads to), for the score
    tried = {s: set() for s in state.lumps}
    blocked = {}
    complete = True

    def way_from(opt, new, row):
        way = {k: v for k, v in opt.items() if k != 'at'}
        piece = new.sides[-1]
        if 'leaves_with' in piece:
            way['leaves_with'] = piece['leaves_with']
        return dict(**way, frees_mm3=row['freed_mm3'], whole=row['left_mm3'] < 1e-8)

    for second in (False, True):
        for i, s in enumerate(state.lumps):
            if lump is not None and result['caught'][i]['name'] != lump:
                continue
            if state.m.late() or (second and time.perf_counter() > box):
                complete = False
                break
            if second and (not ways[s] or len(ways[s]) >= 3):
                continue
            for opt in state.options(s, ways[s], more=second):
                if state.m.late() or (second and time.perf_counter() > box):
                    complete = False
                    break
                same = (opt['kind'], tuple(np.round(opt['dir'], 6)))
                if same in tried[s]:
                    continue
                tried[s].add(same)
                new, row, _ = state.attempt(opt, 'guess', s, quick=not full_proof)
                if not new:
                    if not second:
                        blocked[s] = row['note']
                    continue
                ways[s].append(way_from(opt, new, row))
                made[s].append((ways[s][-1], new))
                result['caught'][i]['ways'] = list(ways[s])
                if full_proof:
                    checkpoint(state, result)
                if len(ways[s]) >= 3 or not second and not (opt['kind'] == 'slider' and ways[s][-1]['whole']):
                    break
            if not complete:
                break
            if not second:
                checkpoint(state, result)
        if not complete:
            break
    for i, s in enumerate(state.lumps):
        if not ways[s]:
            why = ' '.join(note for note in (state.notes.get(s), blocked.get(s)) if note)
            if why:
                result['caught'][i]['note'] = why
            elif not complete:
                result['caught'][i]['note'] += ' ' + UNWORKED
    if state.m.late():
        return None, False
    # a result whose scores were cut short by the clock is not remembered as finished
    complete = scored(state, result, made, lump, complete) and complete
    return dict(result, decisions=state.rows), complete


def scored(state, result, made, lump=None, complete=True):
    """The demolding score of every lump searched (facts.py measures, score.py weighs). A lump
    whose ways were not all looked for, or whose facts were not measured in time, keeps a score of null. Returns
    False if the clock cut any score short."""
    def late():
        return time.perf_counter() > state.m.deadline - SCORE_MARGIN
    for i, s in enumerate(state.lumps):
        if lump is not None and result['caught'][i]['name'] != lump:
            continue
        found = made.get(s, [])
        if not found and not complete:
            continue
        if late():
            return False
        top = max(w['frees_mm3'] for w, _ in found) if found else 0.
        best = next(((w, n) for kind in ('slider', 'lifter') for w, n in found
                     if w['kind'] == kind and w['frees_mm3'] >= top * (1 - 1e-6)), None)
        result['caught'][i]['score'] = facts.measure(state, s, best, late)
        if result['caught'][i]['score']['value'] is None and late():
            return False
    return True


def deferred(kept, token, lump, seconds, emit):
    if token not in kept:
        emit(dict(status='unavailable', ways={}))
        return
    state, result = kept[token]
    state.m.deadline = time.perf_counter() + seconds - .04
    def answer(snapshot, status):
        emit(dict(status=status, ways={c['name']: c['ways'] for c in snapshot['caught']
                                      if lump is None or lump == c['name']},
                  scores={c['name']: c.get('score') or facts.pending() for c in snapshot['caught']
                          if lump is None or lump == c['name']}))
    def progress(_, snapshot):
        answer(snapshot, 'partial')
    final, complete = find_ways(state, result, progress, state.m.deadline, lump, full_proof=True)
    if final is not None:
        answer(final, 'complete' if complete else 'partial')


CHECKPOINT, DONE, ERROR = b'c', b'd', b'e'


def send_frame(out, kind, obj):
    data = pickle.dumps(obj, protocol=5)
    out.write(kind + struct.pack('<Q', len(data)) + data)
    out.flush()


def serve():
    """Answer builds until standard input closes. Each request is (tri, pull, decisions, guess, seconds).
    Every proved state is written as a CHECKPOINT frame as soon as it exists, so the caller always holds the
    last proved result if it has to stop this process at its deadline; DONE says the last one is final."""
    inp = sys.stdin.buffer
    out = os.fdopen(os.dup(sys.stdout.fileno()), 'wb')
    sys.stdout = sys.stderr             # nothing else may write into the frames
    kept = OrderedDict()
    while True:
        head = inp.read(8)
        if len(head) < 8:
            return
        size, = struct.unpack('<Q', head)
        request = pickle.loads(inp.read(size))
        def emit(result):
            send_frame(out, CHECKPOINT, result)
        try:
            if isinstance(request, dict):
                deferred(kept, request['token'], request['lump'], request['seconds'], emit)
            else:
                tri, pull, decisions, guess, seconds, labels, *extra = request
                with_ways, token = extra if extra else (True, None)
                def retain(state, result):
                    kept[token] = (state, result)
                    if len(kept) > 8:
                        kept.popitem(last=False)
                run(tri, pull, decisions, guess, time.perf_counter() + seconds, emit, memo_for(tri, pull, labels),
                    labels, with_ways, retain if token is not None else None)
            send_frame(out, DONE, None)
        except Exception as error:      # reported to the caller; what this process remembers may be suspect
            MEMOS.clear()
            send_frame(out, ERROR, RuntimeError(f'{type(error).__name__}: {error}'))


if __name__=='__main__':
    serve()
