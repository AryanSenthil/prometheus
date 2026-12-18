"""The strict judge, the judge of record. It trusts nothing an engine says about itself.

    python strict.py check <result-folder> [job.json]    judge one result folder, print JSON
    python strict.py run <engine-folder> [case ...]      run an engine on the nine official cases and print a scoreboard

It stands alone inside swarm/judge/ (it imports solids.py from here and needs nothing from hard-parts/).
It is the old judge.py plus every check that closed a hole found by the cheats in swarm/hard-parts/hard-f/.
Every check of judge.py is kept as it was. The one place this judge is looser than the proposal it grew from
(swarm/hard-parts/hard-f/strict.py) is documented at MIN_SLIVER: overlap lumps under 0.001 mm3 are not measured for
reach (that proposal ignored 0.005), because measurement showed they are films, and the ignored lumps are capped
in total (SLIVER_TOTAL).

    A. sane numbers    directions real and non-zero, lengths finite and not absurd, names unique, at least one part,
                       and (when the job is known) exactly the parts of the job, with the job's pull.
    B. never crash     any error while reading or measuring is a FAIL for that part, with a reason.
    C. true part       the part is meshed again from the STEP file and compared with part.stl.
    D. solid block     the block must equal its own convex hull.
    E. fill by geometry   block minus (part + pieces + caught) leaves nothing thicker than 0.01 mm.
                          (judge.py's volume sum is kept as well.)
    F. depth of a bite an overlap or a bite is judged by how far it reaches inside the other body,
                       as well as by 2 x volume / surface.
    G. roles           exactly one cavity and one core, each with one move, along the pull and against it.
                       slider: one move. lifter: two moves, the second along the pull axis (either way).
                       ejector: one move. In a prometheus-mold-2 result `pin` is read as `slider`.
                       The fields added in prometheus-mold-3 (by, as_decision, ways, decisions, at,
                       leaves_with, mm3, note) are ignored.

The job: `run` keeps the job in memory and never reads it back from the engine's folder, so an engine
cannot change what it was asked. `check` reads <result-folder>/job.json (or the second argument); without
one, checks C and the job comparison in A cannot run, and the verdict says so in "unverified".
"""
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from solids import arrays, clean, from_triangles, load, sweep, thickness  # noqa: E402

CASES = HERE.parent / 'parts' / 'cases.json'
FILL_LIMIT = 1e-5       # share of the block volume that may be unaccounted for (volume sum, as judge.py)
OVERLAP_LIMIT = 0.01    # mm, deepest overlap allowed between two bodies at rest
OPENING_LIMIT = 0.02    # mm, deepest bite allowed while a piece moves out
TIME_LIMIT = 300        # seconds per case
PART_LIMIT = 0.1        # mm, how far part.stl may differ from the STEP solid
CONVEX_LIMIT = 1e-6     # share of the block's volume that its convex hull may add
MIN_SLIVER = 0.001      # mm3, overlap lumps smaller than this are mesh noise (films between two flush, differently facetted bodies)
SLIVER_TOTAL = 0.05     # mm3, but all the ignored lumps between one pair, or one move and one obstacle, may add up to this much
AXIS_TOLERANCE = 1e-4   # radians, how far a move may be off the pull axis and still be "along" it
SOFT_SECONDS = 20       # once a part has failed and measuring has taken this long, stop: the verdict cannot change
HARD_SECONDS = 240      # measuring one part may never take longer than this; it fails instead
ROLES = {'cavity', 'core', 'slider', 'lifter', 'ejector', 'pin'}


def _reject(token):
    raise ValueError(f'{token} is not a number')


# ---------------------------------------------------------------- A and G: numbers, names, roles

def _unit(v):
    try:
        a = np.asarray(v, dtype=float)
    except (TypeError, ValueError):
        return None
    if a.shape != (3,) or not np.all(np.isfinite(a)) or np.linalg.norm(a) < 1e-6:
        return None
    return a / np.linalg.norm(a)


def _along(direction, axis):
    """+1 if `direction` points along `axis`, -1 if against it, 0 if neither."""
    c = float(np.dot(direction, axis))
    if abs(c) < 1 - AXIS_TOLERANCE ** 2 / 2:
        return 0
    return 1 if c > 0 else -1


def sane_doc(doc, job):
    """A: the document as a whole."""
    parts = doc.get('parts') if isinstance(doc, dict) else None
    if not isinstance(parts, list) or not parts:
        return ['mold.json lists no parts']
    problems = []
    if not all(isinstance(p, dict) for p in parts):
        return ['mold.json: a part entry is not an object']
    names = [p.get('name') for p in parts]
    if len(set(map(str, names))) != len(names):
        problems.append('two parts share a name')
    if job:
        wanted, got = sorted(str(p['name']) for p in job['parts']), sorted(str(n) for n in names)
        if wanted != got:
            problems.append(f'job asks for parts {wanted}, result holds {got}')
    fmt = doc.get('format')
    if fmt not in ('prometheus-mold-2', 'prometheus-mold-3'):
        problems.append(f'format {fmt!r} is not prometheus-mold-2 or prometheus-mold-3')
    return problems


def sane_part(part, fmt, job_part):
    """A and G for one part, from the JSON alone."""
    problems = []
    pieces, caught = part.get('pieces'), part.get('caught', [])
    if not isinstance(pieces, list) or not isinstance(caught, list):
        return ['pieces or caught is not a list']
    for x in pieces + caught:
        if not isinstance(x, dict) or not isinstance(x.get('name'), str) or not isinstance(x.get('mesh'), str):
            return ['a piece or caught lump has no name or mesh']
    names = [x['name'] for x in pieces + caught] + ['part']
    if len(set(names)) != len(names):
        problems.append('two bodies share a name')
    pull = _unit(part.get('pull'))
    if pull is None:
        return problems + [f"pull {part.get('pull')} is not a direction"]
    if job_part is not None:
        wanted = _unit(job_part.get('pull'))
        if wanted is None or float(np.dot(wanted, pull)) < 1 - 1e-6:
            problems.append(f"pull {part.get('pull')} is not the pull asked for {job_part.get('pull')}")

    cavity = core = 0
    for piece in pieces:
        name, role = piece['name'], piece.get('role')
        if role == 'pin' and fmt == 'prometheus-mold-2':
            role = 'slider'
        if role not in ROLES - {'pin'}:
            problems.append(f'{name}: role {piece.get("role")!r} is not allowed in {fmt}')
            continue
        moves = piece.get('moves')
        if not isinstance(moves, list) or not moves:
            problems.append(f'{name}: has no moves')
            continue
        dirs = []
        for k, move in enumerate(moves, 1):
            d = _unit(move.get('dir')) if isinstance(move, dict) else None
            mm = move.get('mm') if isinstance(move, dict) else None
            if d is None:
                problems.append(f"{name} move {k}: direction {move.get('dir') if isinstance(move, dict) else move} is not a direction")
            if isinstance(mm, bool) or not isinstance(mm, (int, float)) or not math.isfinite(mm) or mm < 0 or mm > 1e5:
                problems.append(f'{name} move {k}: length {mm} is not a sensible distance')
            dirs.append(d)
        if any(d is None for d in dirs):
            continue
        want = {'cavity': 1, 'core': 1, 'slider': 1, 'ejector': 1, 'lifter': 2}[role]
        if len(moves) != want:
            problems.append(f'{name}: a {role} makes {want} move{"s" if want > 1 else ""}, this one makes {len(moves)}')
            continue
        if role == 'cavity':
            cavity += 1
            if _along(dirs[0], pull) != 1:
                problems.append(f'{name}: the cavity must leave along the pull')
        elif role == 'core':
            core += 1
            if _along(dirs[0], pull) != -1:
                problems.append(f'{name}: the core must leave against the pull')
        elif role == 'lifter' and _along(dirs[1], pull) == 0:
            problems.append(f'{name}: a lifter leaves along the pull axis on its second move')
    if cavity != 1:
        problems.append(f'{cavity} cavities, exactly one is needed')
    if core != 1:
        problems.append(f'{core} cores, exactly one is needed')
    return problems


# ---------------------------------------------------------------- C: the true part, from the STEP file

_SHAPES = {}


def step_solids(path):
    """The solids of a STEP file in file order, meshed at 0.02 mm. Open CASCADE is loaded here and only here."""
    path = Path(path)
    key = (str(path.resolve()), path.stat().st_mtime_ns)
    if key not in _SHAPES:
        from OCP.BRep import BRep_Tool
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopLoc import TopLoc_Location
        from OCP.TopoDS import TopoDS
        reader = STEPControl_Reader()
        if reader.ReadFile(str(path)) != IFSelect_RetDone:
            raise ValueError(f'cannot read {path}')
        reader.TransferRoots()
        found, explorer = [], TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
        while explorer.More():
            found.append(explorer.Current())
            explorer.Next()
        meshed = []
        for shape in found:
            BRepMesh_IncrementalMesh(shape, 0.02, False, 0.2, True)
            out, faces = [], TopExp_Explorer(shape, TopAbs_FACE)
            while faces.More():
                face, location = TopoDS.Face(faces.Current()), TopLoc_Location()
                mesh = BRep_Tool.Triangulation_s(face, location)
                if mesh is not None:
                    move = location.Transformation()
                    points = np.array([mesh.Node(i).Transformed(move).Coord() for i in range(1, mesh.NbNodes() + 1)])
                    index = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
                    if face.Orientation() == TopAbs_REVERSED:
                        index = index[:, [0, 2, 1]]
                    out.append(points[index])
                faces.Next()
            meshed.append(np.concatenate(out))
        _SHAPES[key] = meshed
    return _SHAPES[key]


# ---------------------------------------------------------------- F: how deep an overlap reaches

def surface_distance(points, triangles):
    """Distance from each point to the nearest of the triangles (exact closest point on each triangle)."""
    best = np.full(len(points), np.inf)
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    ab, ac, bc = b - a, c - a, c - b
    n = np.cross(ab, ac)
    nn = (n * n).sum(-1)
    flat = nn > 1e-300
    inv = np.where(flat, 1.0 / np.where(flat, nn, 1.0), 0.0)
    ab2, ac2, bc2 = (ab * ab).sum(-1), (ac * ac).sum(-1), (bc * bc).sum(-1)
    inv_ab, inv_ac, inv_bc = (1 / np.maximum(x, 1e-300) for x in (ab2, ac2, bc2))
    for start in range(0, len(points), 512):
        p = points[start:start + 512, None, :]
        ap, bp = p - a, p - b
        d2 = np.full(ap.shape[:2], np.inf)
        # the face itself: project onto its plane, valid only when the projection falls inside
        h = (ap * n).sum(-1) * inv
        q = ap - h[..., None] * n                       # projection, relative to a
        u = (np.cross(q, ac) * n).sum(-1) * inv         # barycentric weight of b
        v = (np.cross(ab, q) * n).sum(-1) * inv         # barycentric weight of c
        inside = flat & (u >= 0) & (v >= 0) & (u + v <= 1)
        d2 = np.where(inside, h * h * nn, d2)
        # the three edges (clipped, so the corners are covered too)
        for origin, edge, inv_len, rel in ((a, ab, inv_ab, ap), (a, ac, inv_ac, ap), (b, bc, inv_bc, bp)):
            t = np.clip((rel * edge).sum(-1) * inv_len, 0, 1)
            r = rel - t[..., None] * edge
            d2 = np.minimum(d2, (r * r).sum(-1))
        best[start:start + 512] = np.sqrt(d2.min(axis=1))
    return best


def _reach(hit, obstacle, cap=1.0):
    """How far (mm) the overlap `hit` reaches inside `obstacle`, measured from the obstacle's surface.

    Points are taken on the faces of the overlap (face centres and edge middles). A film that lies along the
    obstacle's surface gives a small number. A sheet that cuts through the obstacle gives a large one. Capped
    at `cap` mm to keep it fast.
    """
    V, T = arrays(hit)
    P = V[T]
    points = np.concatenate([P.mean(axis=1), (P[:, 0] + P[:, 1]) / 2, (P[:, 1] + P[:, 2]) / 2, (P[:, 2] + P[:, 0]) / 2])
    if len(points) > 1500:      # keep a fixed random share, and always every corner of the overlap
        points = np.concatenate([V[:1500], points[np.random.default_rng(0).choice(len(points), 1500, replace=False)]])
    OV, OT = arrays(obstacle)
    tri = OV[OT]
    lo, hi = points.min(axis=0) - cap, points.max(axis=0) + cap
    near = np.all(tri.max(axis=1) >= lo, axis=1) & np.all(tri.min(axis=1) <= hi, axis=1)
    if not near.any():
        return cap
    return float(min(cap, surface_distance(points, tri[near]).max()))


def measure(a, b, min_sliver=MIN_SLIVER):
    """How badly `a` digs into `b` (a may be a swept path): (depth by thickness, reach into either body, volume, ignored dust volume).

    depth is judge.py's number (2 x volume / surface of the worst overlap lump). reach is the deepest any
    overlap lump of at least `min_sliver` mm3 goes inside a body. Lumps under `min_sliver` are not measured, but if
    together they add up to more than SLIVER_TOTAL mm3, reach is returned as the cap (1 mm) and dust as their volume.
    Each is zero when the two do not touch.
    """
    ba, bb = a.bounding_box(), b.bounding_box()
    if any(ba[i] > bb[i + 3] + 1e-3 or bb[i] > ba[i + 3] + 1e-3 for i in range(3)):
        return 0.0, 0.0, 0.0, 0.0
    hit = a ^ b
    if hit.is_empty():
        return 0.0, 0.0, 0.0, 0.0
    lumps = [c for c in hit.decompose() if c.volume() > 0]
    depth = max((thickness(c) for c in lumps), default=0.0)
    real = [c for c in lumps if c.volume() >= min_sliver]
    deep = max((max(_reach(c, a), _reach(c, b)) for c in real), default=0.0)
    dust = float(sum(c.volume() for c in lumps if c.volume() < min_sliver))
    if dust > SLIVER_TOTAL:
        deep = max(deep, 1.0)
    return depth, deep, float(sum(c.volume() for c in lumps)), dust


# ---------------------------------------------------------------- the checks on meshes

def _union(solids):
    solids = [s for s in solids if not s.is_empty()]
    if not solids:
        return m.Manifold()
    return solids[0] if len(solids) == 1 else m.Manifold.batch_boolean(solids, m.OpType.Add)


def mesh_problems(folder, part, true_tri, min_sliver=MIN_SLIVER):
    """C to F and the opening, for one part whose JSON is sane. Returns (numbers, problems)."""
    problems = []
    started = time.perf_counter()

    def late():
        spent = time.perf_counter() - started
        if spent > HARD_SECONDS:
            problems.append(f'judging stopped after {spent:.0f} s: too many or too complex bodies')
            return True
        if problems and spent > SOFT_SECONDS:
            problems.append(f'measuring stopped after {spent:.0f} s because the result already fails')
            return True
        return False

    body, block = load(folder / part['part']), load(folder / part['block'])
    pieces = [(p, clean(load(folder / p['mesh']))) for p in part['pieces']]
    caught = [(c, clean(load(folder / c['mesh']))) for c in part.get('caught', [])]

    if true_tri is not None:                                                         # C
        true = from_triangles(true_tri)
        differ = [x for x in ((true - body) + (body - true)).decompose() if x.volume() > 0]
        worst = max((thickness(x) for x in differ), default=0.0)
        if worst > PART_LIMIT:
            problems.append(f'part: part.stl is not the solid in the STEP file (differs by '
                            f'{sum(x.volume() for x in differ):.1f} mm3, {worst:.2f} mm thick)')

    hull = block.hull()                                                              # D
    if hull.volume() - block.volume() > CONVEX_LIMIT * hull.volume():
        problems.append(f'block: not a solid lump, {hull.volume() - block.volume():.1f} mm3 has been cut out of it')

    total = body.volume() + sum(s.volume() for _, s in pieces) + sum(s.volume() for _, s in caught)   # E
    fill = abs(block.volume() - total)
    if fill > FILL_LIMIT * block.volume():
        problems.append(f'fill: {fill:.3f} mm3 of the block is unaccounted for')
    everything = _union([body] + [s for _, s in pieces] + [s for _, s in caught])
    missing = [x for x in (block - everything).decompose() if thickness(x) > OVERLAP_LIMIT]
    if missing:
        problems.append(f'fill: {len(missing)} lumps of the block ({sum(x.volume() for x in missing):.3f} mm3) belong to nothing')
    outside = clean(everything - block)
    if not outside.is_empty() and thickness(outside) > OVERLAP_LIMIT:
        problems.append(f'fill: {outside.volume():.3f} mm3 lies outside the block')

    bodies = [('part', body)] + [(p['name'], s) for p, s in pieces] + [(c['name'], s) for c, s in caught]   # F
    worst_overlap = 0.0
    stop = False
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            if late():
                stop = True
                break
            depth, deep, volume, dust = measure(bodies[i][1], bodies[j][1], min_sliver)
            worst_overlap = max(worst_overlap, depth)
            if depth > OVERLAP_LIMIT:
                problems.append(f'overlap: {bodies[i][0]} and {bodies[j][0]} share {volume:.3f} mm3, {depth:.3f} mm deep')
            elif deep > OVERLAP_LIMIT:
                problems.append(f'overlap: {bodies[i][0]} and {bodies[j][0]} reach {deep:.3f} mm into each other ({volume:.3f} mm3'
                                + (f', {dust:.3f} mm3 of it in many tiny slivers)' if dust > SLIVER_TOTAL else ')'))
        if stop:
            break

    lo, hi = np.array(block.bounding_box()[:3]), np.array(block.bounding_box()[3:])      # the opening
    far = 4 * float(np.linalg.norm(hi - lo))
    still_here = {p['name']: s for p, s in pieces}
    fixed = [('part', body)] + [(c['name'], s) for c, s in caught]
    worst_bite, moves_checked = 0.0, 0
    for info, solid in pieces:
        if stop or late():
            break
        del still_here[info['name']]
        obstacles = fixed + list(still_here.items())
        position = np.zeros(3)
        for k, move in enumerate(info['moves']):
            direction = np.asarray(move['dir'], dtype=float)
            direction /= np.linalg.norm(direction)
            last = k == len(info['moves']) - 1
            if late():
                stop = True
                break
            path = sweep(solid.translate(tuple(position)), direction, far if last else float(move['mm']))
            moves_checked += 1
            for name, obstacle in obstacles:
                if late():
                    stop = True
                    break
                depth, deep, volume, dust = measure(path, obstacle, min_sliver)
                worst_bite = max(worst_bite, depth)
                if depth > OPENING_LIMIT:
                    problems.append(f"opening: {info['name']} move {k + 1} bites {name} by {depth:.3f} mm ({volume:.3f} mm3)")
                elif deep > OPENING_LIMIT:
                    problems.append(f"opening: {info['name']} move {k + 1} reaches {deep:.3f} mm inside {name} ({volume:.3f} mm3"
                                    + (f', {dust:.3f} mm3 of it in many tiny slivers)' if dust > SLIVER_TOTAL else ')'))
            if stop:
                break
            position = position + direction * float(move['mm'])

    roles = {}
    for info, _ in pieces:
        role = 'slider' if info.get('role') == 'pin' else info.get('role')
        roles[role] = roles.get(role, 0) + 1
    numbers = {'fill_mm3': round(fill, 4), 'overlap_mm': round(worst_overlap, 4), 'bite_mm': round(worst_bite, 4),
               'pieces': roles, 'caught': len(caught), 'caught_mm3': round(float(sum(s.volume() for _, s in caught)), 3),
               'part_mm3': round(body.volume(), 3), 'moves_checked': moves_checked}
    return numbers, problems


def judge_part(folder, part, fmt, job_part=None, step_tri=None, min_sliver=MIN_SLIVER):
    """One part: numbers and plain-language problems. Never raises."""
    name = part.get('name', '?') if isinstance(part, dict) else '?'
    try:
        problems = sane_part(part, fmt, job_part)
        if problems:
            return {'name': name, 'ok': False, 'problems': problems}
        try:
            numbers, problems = mesh_problems(folder, part, step_tri, min_sliver)
        except (ValueError, OSError, KeyError) as error:
            return {'name': name, 'ok': False, 'problems': [f'unreadable result: {error}']}
        return {'name': name, 'ok': not problems, 'problems': problems, **numbers}
    except Exception as error:                                         # B. never crash
        return {'name': name, 'ok': False, 'problems': [f'could not be judged: {type(error).__name__}: {error}']}


def check(folder, job=None, min_sliver=MIN_SLIVER):
    """Judge one result folder. `job` is the job dict, or a path to a job file, or None (then <folder>/job.json)."""
    folder = Path(folder)
    try:
        doc = json.loads((folder / 'mold.json').read_text(encoding='utf-8'), parse_constant=_reject)
    except (OSError, ValueError) as error:
        return {'ok': False, 'problems': [f'no usable mold.json: {error}'], 'parts': []}
    try:
        if job is None and (folder / 'job.json').exists():
            job = folder / 'job.json'
        if isinstance(job, (str, Path)):
            job = json.loads(Path(job).read_text(encoding='utf-8'))
        problems = sane_doc(doc, job)
        if problems:
            return {'ok': False, 'problems': problems, 'parts': []}
        unverified, shapes = [], None
        if job is None:
            unverified.append('no job: part.stl not compared with the STEP file, parts not compared with the job')
        else:
            shapes = step_solids(job['step'])
        index = {str(p['name']): p for p in job['parts']} if job else {}
        rows = []
        for part in doc['parts']:
            job_part = index.get(str(part.get('name')))
            tri = None
            if job_part is not None:
                if not isinstance(job_part.get('solid'), int) or not 0 <= job_part['solid'] < len(shapes):
                    rows.append({'name': part.get('name'), 'ok': False, 'problems': ['the job names a solid the STEP file does not have']})
                    continue
                tri = shapes[job_part['solid']]
            rows.append(judge_part(folder, part, doc['format'], job_part, tri, min_sliver))
        report = {'ok': all(r['ok'] for r in rows), 'parts': rows}
        if unverified:
            report['unverified'] = unverified
        return report
    except Exception as error:                                         # B. never crash
        return {'ok': False, 'problems': [f'could not be judged: {type(error).__name__}: {error}'], 'parts': []}


# ---------------------------------------------------------------- the scoreboard

def run(engine, wanted, cases_file=CASES):
    engine = Path(engine).resolve()
    cases_file = Path(cases_file)
    cases = json.loads(cases_file.read_text(encoding='utf-8'))
    rows = []
    for case in cases:
        if wanted and case['name'] not in wanted:
            continue
        out = engine / 'out' / case['name']
        out.mkdir(parents=True, exist_ok=True)
        job = {'step': str((cases_file.parent / case['step']).resolve()), 'parts': case['parts']}
        (out / 'job.json').write_text(json.dumps(job, indent=1))
        started = time.perf_counter()
        try:
            done = subprocess.run(['cmd', '/c', str(engine / 'build.cmd'), str(out / 'job.json'), str(out)], cwd=engine,
                                  capture_output=True, text=True, timeout=TIME_LIMIT)
            seconds = time.perf_counter() - started
            if done.returncode:
                tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ['']
                result = {'ok': False, 'problems': [f'build failed: {tail[0][:200]}'], 'parts': []}
            else:
                judging = time.perf_counter()
                result = check(out, job)           # the job in memory, never read back from the engine's folder
                result['judge_seconds'] = round(time.perf_counter() - judging, 2)
        except subprocess.TimeoutExpired:
            seconds = TIME_LIMIT
            result = {'ok': False, 'problems': [f'no result within {TIME_LIMIT} s'], 'parts': []}
        rows.append(dict(case=case['name'], seconds=round(seconds, 2), expect=case.get('expect', ''), **result))
        _print_row(rows[-1])
    (engine / 'scoreboard-strict.json').write_text(json.dumps(rows, indent=1))
    passed = sum(r['ok'] for r in rows)
    caught = sum(p.get('caught_mm3', 0) for r in rows for p in r['parts'])
    print(f"\n{passed}/{len(rows)} cases pass | total still caught {caught:.1f} mm3 | total time {sum(r['seconds'] for r in rows):.1f} s")
    return 0 if passed == len(rows) else 1


def _print_row(row):
    print(f"{'PASS' if row['ok'] else 'FAIL'}  {row['case']:<18} {row['seconds']:>6.2f} s (judging {row.get('judge_seconds', 0):.1f} s)", end='')
    for p in row['parts']:
        if 'pieces' in p:
            print(f"  | {p['name']}: {p['pieces']} caught {p['caught']} ({p['caught_mm3']} mm3) "
                  f"fill {p['fill_mm3']} overlap {p['overlap_mm']} bite {p['bite_mm']}", end='')
    print()
    for problem in row.get('problems', []) + [x for p in row['parts'] for x in p.get('problems', [])]:
        print('      -', problem[:200])


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'check':
        report = check(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        print(json.dumps(report, indent=1))
        sys.exit(0 if report['ok'] else 1)
    if len(sys.argv) >= 3 and sys.argv[1] == 'run':
        sys.exit(run(sys.argv[2], set(sys.argv[3:])))
    print(__doc__)
    sys.exit(2)
