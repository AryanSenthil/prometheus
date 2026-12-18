"""Small solid geometry in plain Python (standard library only), for the tool server.

It reads the binary STL meshes an engine wrote and answers three questions about a caught lump:
how big it is and where, where the part touches it, and which straight moves look free.

Everything here is a reading of triangle meshes by sampled rays. It is a hint for the conversation.
The proof that a piece really leaves is the engine's build and the judge, never this file.
"""
import math
import struct

INF = float('inf')
EPS = 0.03        # mm. Ray starts are pushed this far inside their own solid: touching is not hitting, and
                  # neither is the 0.02 mm by which the flats of a curved face stand off the true surface.
TOUCH = 0.01      # mm. Two faces closer than this, back to back, are touching.
BUDGET = 3_000_000  # face-against-face tests allowed for one lump before we say it is too detailed.


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def length(a): return math.sqrt(dot(a, a))


def unit(a):
    n = length(a)
    if n < 1e-12:
        raise ValueError('a direction needs some length')
    return (a[0] / n, a[1] / n, a[2] / n)


def angle(a, b):
    """Degrees between two unit vectors."""
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(a, b)))))


def read_stl(path):
    """Binary STL -> list of triangles, each three (x, y, z) points."""
    raw = open(path, 'rb').read()
    count = struct.unpack_from('<I', raw, 80)[0]
    if len(raw) != 84 + 50 * count:
        raise ValueError(f'{path}: not a binary STL')
    return [(r[3:6], r[6:9], r[9:12]) for r in struct.iter_unpack('<12fH', raw[84:])]


def measure(tris):
    """Volume (mm3), centre of volume, and the box (lo, hi) of a closed mesh."""
    vol, cx, cy, cz = 0.0, 0.0, 0.0, 0.0
    lo, hi = [INF] * 3, [-INF] * 3
    for a, b, c in tris:
        v = dot(a, cross(b, c)) / 6.0
        vol += v
        cx += v * (a[0] + b[0] + c[0]) / 4.0
        cy += v * (a[1] + b[1] + c[1]) / 4.0
        cz += v * (a[2] + b[2] + c[2]) / 4.0
        for p in (a, b, c):
            for k in range(3):
                if p[k] < lo[k]: lo[k] = p[k]
                if p[k] > hi[k]: hi[k] = p[k]
    centre = (cx / vol, cy / vol, cz / vol) if abs(vol) > 1e-12 else tuple((l + h) / 2 for l, h in zip(lo, hi))
    return vol, centre, (tuple(lo), tuple(hi))


class Face:
    """One triangle with what the tests below need worked out once."""
    __slots__ = ('a', 'b', 'c', 'n', 'area', 'mid', 'radius')

    def __init__(self, a, b, c):
        self.a, self.b, self.c = a, b, c
        n = cross(sub(b, a), sub(c, a))
        size = length(n)
        self.area = size / 2.0
        self.n = (n[0] / size, n[1] / size, n[2] / size) if size > 1e-14 else None
        self.mid = ((a[0] + b[0] + c[0]) / 3.0, (a[1] + b[1] + c[1]) / 3.0, (a[2] + b[2] + c[2]) / 3.0)
        self.radius = max(length(sub(a, self.mid)), length(sub(b, self.mid)), length(sub(c, self.mid)))

    def inside_points(self):
        """Four points just under the face, inside the solid: near each corner and the middle."""
        back = mul(self.n, -EPS)
        m = self.mid
        return [add(m, back)] + [add(add(m, mul(sub(p, m), 0.8)), back) for p in (self.a, self.b, self.c)]


def faces(tris):
    return [f for f in (Face(a, b, c) for a, b, c in tris) if f.n is not None]


def touching(lump, part, box):
    """The lump's faces that lie against the part: a list of the lump's own Face objects.

    A lump face touches when its middle lies on a part face that looks the opposite way.
    Returns None when the lump is too detailed to test within the budget.
    """
    lo, hi = box
    near = [p for p in part if all(p.mid[k] + p.radius >= lo[k] - TOUCH and p.mid[k] - p.radius <= hi[k] + TOUCH for k in range(3))]
    if len(lump) * len(near) > BUDGET:
        return None
    found = []
    for f in lump:
        m, n = f.mid, f.n
        for p in near:
            pn = p.n
            if n[0] * pn[0] + n[1] * pn[1] + n[2] * pn[2] > -0.999:
                continue
            if abs(dot(sub(m, p.a), pn)) > TOUCH:
                continue
            if length(sub(m, p.mid)) > p.radius + TOUCH:
                continue
            ok = True
            for s, e in ((p.a, p.b), (p.b, p.c), (p.c, p.a)):
                edge = sub(e, s)
                if dot(cross(edge, sub(m, s)), pn) < -TOUCH * length(edge):
                    ok = False
                    break
            if ok:
                found.append(f)
                break
    return found


def _frame(d):
    """Two unit vectors square to d and to each other."""
    k = min(range(3), key=lambda i: abs(d[i]))
    a = tuple(1.0 if i == k else 0.0 for i in range(3))
    u = unit(cross(a, d))
    return u, cross(d, u)


def reach(lump, part, d, shift=(0.0, 0.0, 0.0), first_only=False):
    """How far the lump, first moved by `shift`, can slide along unit direction d before it digs into the part.

    INF means nothing was hit. Sampled both ways: rays forward from the lump's faces, and rays back
    from the part's faces that lie in the lump's path. Touching and sliding along a wall is not a hit.
    """
    u, v = _frame(d)
    lump_lo, lump_hi = [INF] * 3, [-INF] * 3
    for f in lump:
        for p in (f.a, f.b, f.c):
            for k in range(3):
                if p[k] < lump_lo[k]: lump_lo[k] = p[k]
                if p[k] > lump_hi[k]: lump_hi[k] = p[k]
    centre = add(tuple((l + h) / 2 for l, h in zip(lump_lo, lump_hi)), shift)
    radius = length(sub(lump_hi, lump_lo)) / 2

    # The part's faces that the moving lump could meet: inside a tube around its path, not behind it.
    lane = []
    for p in part:
        rel = sub(p.mid, centre)
        along = dot(rel, d)
        reach_out = radius + p.radius
        if along < -reach_out or dot(rel, rel) - along * along > reach_out * reach_out:
            continue
        lane.append(p)
    if not lane:
        return INF

    def flat(point):
        return (dot(point, u), dot(point, v), dot(point, d))

    def cast(origins, targets):
        """Smallest forward distance from any origin to any target triangle, all given in (u, v, w)."""
        best = INF
        for pu, pv, pw in origins:
            for au, av, aw, bu, bv, bw, cu, cv, cw, lo_u, hi_u, lo_v, hi_v in targets:
                if pu < lo_u or pu > hi_u or pv < lo_v or pv > hi_v:
                    continue
                e0 = (bu - au) * (pv - av) - (bv - av) * (pu - au)
                e1 = (cu - bu) * (pv - bv) - (cv - bv) * (pu - bu)
                e2 = (au - cu) * (pv - cv) - (av - cv) * (pu - cu)
                if (e0 < 0 or e1 < 0 or e2 < 0) and (e0 > 0 or e1 > 0 or e2 > 0):
                    continue
                total = e0 + e1 + e2
                if abs(total) < 1e-14:
                    continue
                t = (e1 * aw + e2 * bw + e0 * cw) / total - pw
                if 1e-9 < t < best:
                    best = t
                    if first_only:
                        return best
        return best

    def target(f, move):
        a, b, c = (flat(add(p, move)) for p in (f.a, f.b, f.c))
        return (*a, *b, *c, min(a[0], b[0], c[0]), max(a[0], b[0], c[0]), min(a[1], b[1], c[1]), max(a[1], b[1], c[1]))

    zero = (0.0, 0.0, 0.0)
    # Forward: from just inside the lump, onto part faces that look back at the motion.
    entering = [target(p, zero) for p in lane if dot(p.n, d) < -1e-9]
    origins = [flat(add(q, shift)) for f in lump for q in f.inside_points()]
    best = cast(origins, entering) if entering else INF
    if first_only and best < INF:
        return best
    # Back: from just inside the part, against the motion, onto the lump's leading faces.
    leading = [target(f, shift) for f in lump if dot(f.n, d) > 1e-9]
    if leading:
        back_origins = []
        for p in lane:
            for q in p.inside_points():
                qu, qv, qw = flat(q)
                back_origins.append((qu, qv, -qw))
        mirrored = [(t[0], t[1], -t[2], t[3], t[4], -t[5], t[6], t[7], -t[8], *t[9:]) for t in leading]
        best = min(best, cast(back_origins, mirrored))
    return best


def free_cone(touch):
    """Directions that move away from (or along) every touching face. `touch` is the lump's faces that lie
    against the part; their normals point from the lump into the part.

    Returns candidate unit directions, the most roomy first, each with its room in degrees: how far the
    direction can tip before it starts pushing into a touching face. Curved faces are stored as small flats
    that lean up to a degree or so off the true surface, so a direction may push that much into a face and
    still be offered. The path test in `reach` is what then accepts or rejects it.
    """
    normals = [f.n for f in touch]
    every = list({(round(n[0], 4), round(n[1], 4), round(n[2], 4)): n for n in normals}.values())
    if not every:
        return []

    def along_the_walls(d):
        """The direction nearest d that best lies along every face d slides on, weighing faces by area.
        On a faceted hole this is the hole's axis, far more exactly than any two facets give it."""
        m = [[0.0] * 3 for _ in range(3)]
        for f in touch:
            n = f.n
            if abs(d[0] * n[0] + d[1] * n[1] + d[2] * n[2]) < 0.06:
                for i in range(3):
                    for j in range(3):
                        m[i][j] += f.area * n[i] * n[j]
        trace = m[0][0] + m[1][1] + m[2][2]
        if trace <= 0:
            return d
        v = d
        for _ in range(60):
            v = unit(tuple(trace * v[i] - (m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2]) for i in range(3)))
        return v

    def worst(d):
        return max(d[0] * n[0] + d[1] * n[1] + d[2] * n[2] for n in every)

    few = []                                    # one normal per 5 degrees is enough to propose directions
    for n in every:
        if all(dot(n, k) < 0.9962 for k in few):
            few.append(n)
    few = few[:40]
    total = (sum(n[0] for n in normals), sum(n[1] for n in normals), sum(n[2] for n in normals))
    seeds = [mul(n, -1.0) for n in few]
    if length(total) > 1e-6:
        seeds.append(mul(unit(total), -1.0))
    for i in range(len(few)):
        for j in range(i + 1, len(few)):
            c = cross(few[i], few[j])
            if length(c) > 1e-4:
                c = unit(c)
                seeds += [c, mul(c, -1.0)]
    scored = sorted((worst(d), d) for d in seeds)
    exact, starts = [], []
    for w, d in scored:
        if w > 0.2:
            break
        if w <= 2e-4 and len(exact) < 8 and all(dot(d, e) < 0.99985 for e in exact):
            exact.append(d)                     # free as it stands: an edge of the cone
        if len(starts) < 6 and all(dot(d, e) < 0.94 for e in starts):
            starts.append(d)
    tuned = []
    for d in starts:                            # lean away from whichever face is worst, in smaller and smaller steps
        best, best_w, step = d, worst(d), 0.05
        for _ in range(80):
            n = max(every, key=lambda n: d[0] * n[0] + d[1] * n[1] + d[2] * n[2])
            d = unit(sub(d, mul(n, step)))
            w = worst(d)
            if w < best_w:
                best, best_w = d, w
            step *= 0.93
        polished = along_the_walls(best)
        if worst(polished) <= 0.03:
            best, best_w = polished, worst(polished)
        if best_w <= 0.03 and all(dot(best, e) < 0.99985 for e in tuned):
            tuned.append(best)
    out = tuned + [d for d in exact if all(dot(d, e) < 0.99985 for e in tuned)]
    return sorted(((d, math.degrees(math.asin(max(0.0, min(1.0, -worst(d)))))) for d in out), key=lambda x: -x[1])


def ways_out(lump, part, touch, pull, tries=6):
    """Straight moves that look free for a caught lump, and failing that a short step followed by a move
    along or against the pull. Returns a list of plain dicts, best first. Sampled, not proven.
    """
    if not touch:
        return []
    found, blocked = [], []
    for d, room in free_cone(touch)[:tries]:
        far = reach(lump, part, d)
        if far == INF:
            found.append(dict(piece='slider', dir=d, room_deg=round(room, 1), from_pull_deg=round(angle(d, pull), 1)))
        elif far > 0.05:
            blocked.append((far, d))
    if found:
        return found[:3]
    down = mul(pull, -1.0)
    for far, d in sorted(blocked, key=lambda x: -x[0])[:4]:
        best = None
        for then, way in (('against the pull', down), ('along the pull', pull)):
            top = next((far * k for k in (0.25, 0.5, 0.75, 1.0)
                        if reach(lump, part, way, mul(d, far * k), first_only=True) == INF), None)
            if top is None:
                continue
            lo, hi = top - far * 0.25, top      # smallest step that still lets it out, by halving
            while hi - lo > 0.05:
                mid = (lo + hi) / 2
                if reach(lump, part, way, mul(d, mid), first_only=True) == INF:
                    hi = mid
                else:
                    lo = mid
            if best is None or hi < best['step_mm']:
                best = dict(piece='lifter', dir=d, step_mm=hi, room_mm=round(far, 2), then=then)
        if best:
            best['step_mm'] = math.ceil(best['step_mm'] * 10) / 10
            found.append(best)
    return sorted(found, key=lambda x: x['step_mm'])[:3]


def hole_axis(tris, point, toward=None):
    """The axis of the round hole or boss at `point` on a mesh, or None if the face there is not round.

    Grows a patch from the triangle at the point across gentle edges (under 25 degrees), then finds the
    one direction square to every face in the patch. `toward` picks which of the two senses is returned.
    """
    fs = faces(tris)
    if not fs:
        return None
    start = min(range(len(fs)), key=lambda i: length(sub(fs[i].mid, point)))

    def key(p):
        return (round(p[0], 4), round(p[1], 4), round(p[2], 4))

    by_edge = {}
    for i, f in enumerate(fs):
        ks = (key(f.a), key(f.b), key(f.c))
        for s, e in ((ks[0], ks[1]), (ks[1], ks[2]), (ks[2], ks[0])):
            by_edge.setdefault((s, e) if s < e else (e, s), []).append(i)
    patch, queue = {start}, [start]
    while queue:
        i = queue.pop()
        f = fs[i]
        ks = (key(f.a), key(f.b), key(f.c))
        for s, e in ((ks[0], ks[1]), (ks[1], ks[2]), (ks[2], ks[0])):
            for j in by_edge[(s, e) if s < e else (e, s)]:
                if j not in patch and dot(f.n, fs[j].n) > 0.906:
                    patch.add(j)
                    queue.append(j)
    normals = [fs[i].n for i in patch]
    if len(normals) < 6:
        return None
    best, score = None, INF                     # the axis is square to every normal: try each pair's cross product
    step = max(1, len(normals) // 24)
    sample = normals[::step]
    for i in range(len(sample)):
        for j in range(i + 1, len(sample)):
            c = cross(sample[i], sample[j])
            if length(c) < 0.2:
                continue
            c = unit(c)
            worst = max(abs(dot(c, n)) for n in normals)
            if worst < score:
                best, score = c, worst
    if best is None or score > 0.05:
        return None
    spread = min(dot(normals[0], n) for n in normals)
    if spread > 0.5:                            # less than a 60 degree arc: a fillet or a bend, not a hole
        return None
    if toward is not None and dot(best, toward) < 0:
        best = mul(best, -1.0)
    return best
