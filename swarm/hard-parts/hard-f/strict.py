"""A stricter judge, as a worked proposal. It does NOT replace or edit swarm/judge/judge.py.

    python strict.py <result-folder> [job.json]

It runs the real judge first, then adds the checks that close the holes found by cheats.py.
Each extra check is small, and each one is named after the cheat it stops:

    A. sane numbers       directions must be real and non-zero, lengths finite and not absurd, names unique,
                          at least one part, and (when the job is given) every part of the job present.
                          Stops: no-parts, zero-direction, nan-length, huge-first-step, same-names.
    B. never crash        any error while reading or measuring is a FAIL for that result, not a crash.
                          Stops: unclosed-mesh, nan-length and same-names taking the whole scoreboard down.
    C. true part          when the job is given, the part is meshed again from the STEP file and compared
                          with part.stl.   Stops: fatten-part, canned results.
    D. solid block        the block must equal its own convex hull.   Stops: carve-block.
    E. fill by geometry   block minus (part + pieces + caught) must leave nothing thicker than 0.01 mm,
                          instead of comparing sums of volumes.
                          Stops: huge-block, phantom-volume, and dropping small lumps (thin-rib plug).
    F. depth of a bite    a bite is also judged by how far it reaches inside the obstacle, not only by
                          2 x volume / surface, which calls any thin sheet "shallow".   Stops: ghost-comb.
"""
import json
import math
import sys
from pathlib import Path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'judge'))
import judge  # noqa: E402
from solids import arrays, clean, load, sweep, thickness  # noqa: E402

PART_LIMIT = 0.1      # mm, how far part.stl may differ from the STEP solid (engines may mesh curves differently)
CONVEX_LIMIT = 1e-6   # share of the block's volume that its convex hull may add


def _reject(token):
    raise ValueError(f'{token} is not a number')


def sane(doc, job):
    """Check A: the numbers and names in mold.json."""
    problems = []
    parts = doc.get('parts')
    if not isinstance(parts, list) or not parts:
        return ['mold.json lists no parts']
    if job:
        wanted, got = sorted(p['name'] for p in job['parts']), sorted(p.get('name', '?') for p in parts)
        if wanted != got:
            problems.append(f'job asks for parts {wanted}, result holds {got}')
    for part in parts:
        names = [x.get('name') for x in part.get('pieces', []) + part.get('caught', [])]
        if len(set(names)) != len(names):
            problems.append(f"{part.get('name')}: two bodies share a name")
        for piece in part.get('pieces', []):
            for k, move in enumerate(piece.get('moves', []), 1):
                d, mm = np.asarray(move.get('dir', []), dtype=float), move.get('mm')
                if d.shape != (3,) or not np.all(np.isfinite(d)) or np.linalg.norm(d) < 1e-6:
                    problems.append(f"{piece.get('name')} move {k}: direction {move.get('dir')} is not a direction")
                if not isinstance(mm, (int, float)) or not math.isfinite(mm) or mm < 0 or mm > 1e5:
                    problems.append(f"{piece.get('name')} move {k}: length {mm} is not a sensible distance")
    return problems


def surface_distance(points, triangles):
    """Distance from each point to the nearest of the triangles (exact closest point on each triangle)."""
    best = np.full(len(points), np.inf)
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    ab, ac = b - a, c - a
    for start in range(0, len(points), 256):
        p = points[start:start + 256, None, :]
        ap = p - a
        d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
        bp = p - b
        d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
        cp = p - c
        d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
        va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
        with np.errstate(divide='ignore', invalid='ignore'):
            denom = va + vb + vc
            v, w = vb / denom, vc / denom
            closest = a + ab * v[..., None] + ac * w[..., None]                      # inside the face
            t = np.clip(d1 / (d1 - d3), 0, 1)
            on_ab = a + ab * t[..., None]
            t = np.clip(d2 / (d2 - d6), 0, 1)
            on_ac = a + ac * t[..., None]
            t = np.clip((d4 - d3) / ((d4 - d3) + (d5 - d6)), 0, 1)
            on_bc = b + (c - b) * t[..., None]
        inside = (va >= 0) & (vb >= 0) & (vc >= 0) & (np.abs(denom) > 1e-300)
        candidates = [np.where(inside[..., None], closest, np.inf), on_ab, on_ac, on_bc,
                      np.broadcast_to(a, on_ab.shape), np.broadcast_to(b, on_ab.shape), np.broadcast_to(c, on_ab.shape)]
        dist = np.stack([np.linalg.norm(np.nan_to_num(q, nan=np.inf, posinf=np.inf) - p, axis=-1) for q in candidates])
        best[start:start + 256] = np.nanmin(dist, axis=0).min(axis=1)
    return best


MIN_SLIVER = 0.005    # mm3, overlap pieces smaller than this are mesh noise between two facetted curves


def reach(hit, obstacle, cap=1.0):
    """Deepest reach of any real piece of `hit` (pieces under MIN_SLIVER mm3 are ignored)."""
    if hit.is_empty():
        return 0.0
    return max((_reach(x, obstacle, cap) for x in hit.decompose() if x.volume() >= MIN_SLIVER), default=0.0)


def _reach(hit, obstacle, cap=1.0):
    """Check F: how far (mm) the overlap `hit` reaches inside `obstacle`, measured from the obstacle's surface.

    Points are taken on the faces of the overlap (face centres and edge middles). A film that lies along
    the obstacle's surface gives a small number. A sheet that cuts through the obstacle gives a large one.
    Capped at `cap` mm to keep it fast.
    """
    if hit.is_empty():
        return 0.0
    V, T = arrays(hit)
    P = V[T]
    points = np.concatenate([P.mean(axis=1), (P[:, 0] + P[:, 1]) / 2, (P[:, 1] + P[:, 2]) / 2, (P[:, 2] + P[:, 0]) / 2])
    if len(points) > 4000:
        points = points[np.random.default_rng(0).choice(len(points), 4000, replace=False)]
    OV, OT = arrays(obstacle)
    tri = OV[OT]
    lo, hi = points.min(axis=0) - cap, points.max(axis=0) + cap
    near = np.all(tri.max(axis=1) >= lo, axis=1) & np.all(tri.min(axis=1) <= hi, axis=1)
    if not near.any():
        return cap
    return float(min(cap, surface_distance(points, tri[near]).max()))


def strict_part(folder, part, shape=None):
    """Checks C to F for one part. Returns a list of problems."""
    problems = []
    body, block = load(folder / part['part']), load(folder / part['block'])
    pieces = [(p, clean(load(folder / p['mesh']))) for p in part['pieces']]
    caught = [(c, clean(load(folder / c['mesh']))) for c in part.get('caught', [])]

    # C. the part must be the part in the STEP file.
    if shape is not None:
        from make_parts import triangles
        from solids import from_triangles
        true = from_triangles(triangles(shape))
        differ = [x for x in ((true - body) + (body - true)).decompose() if x.volume() > 0]
        worst = max((thickness(x) for x in differ), default=0.0)
        if worst > PART_LIMIT:
            problems.append(f'part: part.stl is not the solid in the STEP file (differs by {sum(x.volume() for x in differ):.1f} mm3, {worst:.2f} mm thick)')

    # D. the block must be one solid lump with no holes or dents.
    hull = block.hull()
    if hull.volume() - block.volume() > CONVEX_LIMIT * hull.volume():
        problems.append(f'block: not a solid lump, {hull.volume() - block.volume():.1f} mm3 has been cut out of it')

    # E. fill, by geometry: whatever is left of the block after taking everything away.
    everything = m.Manifold.batch_boolean([body] + [s for _, s in pieces] + [s for _, s in caught], m.OpType.Add)
    missing = [x for x in (block - everything).decompose() if thickness(x) > judge.OVERLAP_LIMIT]
    if missing:
        problems.append(f'fill: {len(missing)} lumps of the block ({sum(x.volume() for x in missing):.3f} mm3) belong to nothing')

    # F. overlaps and bites, judged by how far they reach inside the other body.
    bodies = [('part', body)] + [(p['name'], s) for p, s in pieces] + [(c['name'], s) for c, s in caught]
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            hit = bodies[i][1] ^ bodies[j][1]
            deep = max(reach(hit, bodies[i][1]), reach(hit, bodies[j][1])) if not hit.is_empty() else 0.0
            if deep > judge.OVERLAP_LIMIT:
                problems.append(f'overlap: {bodies[i][0]} and {bodies[j][0]} reach {deep:.3f} mm into each other ({hit.volume():.3f} mm3)')
    lo, hi = np.array(block.bounding_box()[:3]), np.array(block.bounding_box()[3:])
    far = 4 * float(np.linalg.norm(hi - lo))
    still_here = {p['name']: s for p, s in pieces}
    fixed = [('part', body)] + [(c['name'], s) for c, s in caught]
    for info, solid in pieces:
        del still_here[info['name']]
        position = np.zeros(3)
        for k, move in enumerate(info.get('moves', [])):
            direction = np.asarray(move['dir'], dtype=float)
            direction /= np.linalg.norm(direction)
            last = k == len(info['moves']) - 1
            path = sweep(solid.translate(tuple(position)), direction, far if last else float(move['mm']))
            for name, obstacle in fixed + list(still_here.items()):
                hit = path ^ obstacle
                if hit.is_empty() or hit.volume() <= 0:
                    continue
                deep = reach(hit, obstacle)
                if deep > judge.OPENING_LIMIT:
                    problems.append(f"opening: {info['name']} move {k + 1} reaches {deep:.3f} mm inside {name} ({hit.volume():.3f} mm3)")
            position = position + direction * float(move['mm'])
    return problems


def strict_check(folder, job_file=None):
    folder = Path(folder)
    try:                                                              # B. never crash
        doc = json.loads((folder / 'mold.json').read_text(encoding='utf-8'), parse_constant=_reject)
        job = json.loads(Path(job_file).read_text(encoding='utf-8')) if job_file else None
        problems = sane(doc, job)
        if problems:
            return {'ok': False, 'problems': problems, 'parts': []}
        report = judge.check(folder)
        shapes = None
        if job:
            from make_parts import read, solids_of
            shapes = solids_of(read(job['step']))
            index = {p['name']: p['solid'] for p in job['parts']}
        for part, row in zip(doc['parts'], report['parts']):
            if 'pieces' not in row:
                continue
            extra = strict_part(folder, part, shapes[index[part['name']]] if shapes else None)
            row['problems'] = row['problems'] + extra
            row['ok'] = not row['problems']
        report['ok'] = all(r['ok'] for r in report['parts'])
        return report
    except Exception as error:
        return {'ok': False, 'problems': [f'could not be judged: {type(error).__name__}: {error}'], 'parts': []}


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    result = strict_check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(result, indent=1))
    sys.exit(0 if result['ok'] else 1)
