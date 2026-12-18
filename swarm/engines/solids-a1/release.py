"""Plan steel inserts in the pull frame. Every result has a swept clearance path."""
import numpy as np
import manifold3d as m

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from solids import arrays, clean, sweep

UP = np.array([0., 0., 1.])


def shadow(lump, direction, length):
    """A convex insert sweeps the hull of its two endpoint positions."""
    hull = lump.hull()
    if abs(hull.volume() - lump.volume()) <= max(lump.volume(), 1.) * 1e-12:
        return m.Manifold.batch_hull([hull, hull.translate(direction * length)])
    return sweep(lump, direction, length).as_original().simplify(1e-7)


def curved_axes(shape, rotation):
    axes = []
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        surf = BRepAdaptor_Surface(TopoDS.Face(faces.Current()))
        kind = surf.GetType()
        if kind in (GeomAbs_Cylinder, GeomAbs_Cone):
            axis = (surf.Cylinder() if kind == GeomAbs_Cylinder else surf.Cone()).Axis()
            d = rotation @ axis.Direction().Coord()
            if abs(d[2]) < 1 - 1e-8:
                axes.append((d, rotation @ axis.Location().Coord()))
        faces.Next()
    return axes


def unique(directions, limit):
    used = []
    for d in directions:
        if not any(x @ d > 1 - 1e-8 for x in used):
            used.append(d)
            if len(used) == limit:
                break
    return used


def flat_directions(lump):
    """Rank face normals by area. Opposite directions can have different exits."""
    v, t = arrays(lump)
    p = v[t]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    weight = np.linalg.norm(n, axis=1)
    good = weight > 1e-10
    n, weight = n[good] / weight[good, None], weight[good]
    keys, inv = np.unique(np.round(n, 6), axis=0, return_inverse=True)
    area = np.bincount(inv, weights=weight)
    return [keys[k] / np.linalg.norm(keys[k]) for k in np.argsort(-area)
            if abs(keys[k, 2]) < .99999]


def bounds_center(solid):
    b = np.array(solid.bounding_box())
    return (b[:3] + b[3:]) / 2


def has_material(solid):
    return not clean(solid).is_empty()


def make_slider(lump, directions, block, part, reach):
    """First try whole-lump release. The reverse shadow clips a partly blocked insert."""
    best = None
    best_volume = 0.
    for d in directions:
        path = shadow(lump, d, reach)
        if not has_material(path ^ part):
            return clean((path ^ block) - part), d, m.Manifold()
    for d in directions:
        if best_volume >= 0.99 * lump.volume():
            break
        fixed, mobile = lump.split(shadow(part, -d, reach))
        mobile = clean(mobile)
        volume = mobile.volume()
        if volume <= max(0.1 * lump.volume(), best_volume):
            continue
        bar = clean(shadow(mobile, d, reach) ^ block)
        if has_material(bar ^ part):
            continue
        best = clean(bar - part), d, clean(fixed)
        best_volume = volume
    return best


def lifter(lump, directions, part, neighbors, shadows, reach):
    """Test a short first move, then test each of the two full pull exits."""
    verts, _ = arrays(lump)
    for d in directions:
        width = np.ptp(verts @ d)
        # A lip may be shorter or longer than the trapped insert.
        for travel in (width + .05, width * .5 + .05, width * 1.5 + .05, width * 2 + .05):
            moved = lump.translate(tuple(d * travel))
            exits = [axis for axis, blocked in shadows if not has_material(moved ^ blocked)]
            if not exits:
                continue
            stroke = sweep(lump, d, travel)
            if has_material(stroke ^ part) or any(has_material(stroke ^ n) for n in neighbors):
                continue
            for axis in exits:
                if neighbors:
                    path = shadow(moved, axis, reach)
                    if any(has_material(path ^ n) for n in neighbors):
                        continue
                return [(d, travel), (axis, reach)]
    return None


def split_sliders(seed, part, block, obstacles, reach):
    """Bisect in the pull frame and test opposed straight withdrawals."""
    vertices, _ = arrays(seed)
    for direction in np.eye(3)[:2]:
        projection = vertices @ direction
        middle = (projection.min() + projection.max()) / 2
        chunks = seed.split_by_plane(direction, middle)
        bars = []
        for chunk, d in zip(chunks, (direction, -direction)):
            if chunk.is_empty():
                break
            bar = clean(shadow(chunk, d, reach) ^ block)
            if has_material(bar ^ part) or any(has_material(bar ^ s) for s in obstacles):
                break
            bar = clean(bar - part)
            if len(bar.decompose()) != 1:
                break
            bars.append(('slider', bar, [(d, reach)]))
        if len(bars) == 2:
            return bars
    return []


def split_lifters(lump, part, neighbors, shadows, reach):
    """Use parallel cuts so the middle inserts can retract between the end caps."""
    vertices, _ = arrays(lump)
    center = bounds_center(lump)
    for normal in np.eye(3)[:2]:
        along = np.cross(UP, normal)
        half_width = np.ptp(vertices @ normal) / 2
        offset = half_width / np.sqrt(2)
        end, rest = lump.split_by_plane(normal, center @ normal + offset)
        band, start = rest.split_by_plane(normal, center @ normal - offset)
        # First empty the central band, then draw the end caps into that space.
        chunks = [(c, along) for c in band.decompose()]
        chunks.extend((c, normal) for cap in (end, start) for c in cap.decompose())
        result = []
        for i, (c, axis) in enumerate(chunks):
            inward = axis if axis @ (center - bounds_center(c)) > 0 else -axis
            obstacles = neighbors + [other for other, _ in chunks[i+1:]]
            moves = lifter(c, [inward], part, obstacles, shadows, reach)
            if not moves:
                break
            result.append(('lifter', c, moves))
        if len(result) == len(chunks):
            return result
    return []


def crossing_bar(bar, seed, d, earlier, part, block, reach):
    """Keep the later slider connected around a crossing channel."""
    if not earlier:
        return bar
    occupied = m.Manifold.batch_boolean([s for _, s, _ in earlier], m.OpType.Add)
    trimmed = clean(bar - occupied)
    if len(trimmed.decompose()) == 1:
        return trimmed

    # Add a rectangular shank behind the working end. It starts beyond
    # the last part face in its section and widens only toward the exit.
    lateral = np.cross(d, np.eye(3)[np.argmin(np.abs(d))])
    lateral /= np.linalg.norm(lateral)
    basis = np.column_stack((lateral, np.cross(d, lateral), d))
    vertices, _ = arrays(seed)
    local = vertices @ basis
    lo, hi = local.min(axis=0), local.max(axis=0)
    margin = (hi[:2] - lo[:2]) / 4
    lo[:2] -= margin
    hi[:2] += margin
    lo[2], hi[2] = hi[2], hi[2] + reach
    shank = m.Manifold.cube(hi - lo).translate(lo).transform(np.column_stack((basis, np.zeros(3))))
    shank = shank ^ block
    obstruction = shank ^ part
    if not obstruction.is_empty():
        contact, _ = arrays(obstruction)
        shank = shank.trim_by_plane(d, (contact @ d).max() + 1e-5)
    widened = clean((bar + shank) - occupied)
    return widened if len(widened.decompose()) == 1 else None


def inserts(shape, frame, part, block, caught, above, below, cavity, core):
    b = np.array(block.bounding_box())
    reach = np.linalg.norm(b[3:] - b[:3]) * 1.1
    # Withdraw small inserts first, so crossing bars can keep steel around
    # the smaller channel and remain connected.
    seeds = sorted(caught.decompose(), key=lambda c: c.volume())
    curves = curved_axes(shape, frame) if seeds else []
    sliders, leftovers = [], []
    for seed in seeds:
        center = bounds_center(seed)
        outward = center - bounds_center(part)
        ranked = sorted(curves, key=lambda a: np.linalg.norm(np.cross(center - a[1], a[0])))
        dirs = []
        for axis, _ in ranked:
            d = axis if axis @ outward >= 0 else -axis
            dirs.extend((d, -d))
        result = make_slider(seed, unique(dirs, 8), block, part, reach)
        if result is None:
            leftovers.append(seed)
            continue
        bar, direction, remaining = result
        # At a crossing, the earlier bar owns the steel. The later bar
        # travels through the cleared crossing after the earlier bar leaves.
        bar = crossing_bar(bar, seed, direction, sliders, part, block, reach)
        if bar is None or (not remaining.is_empty() and has_material(bar ^ remaining)) or any(
                has_material(bar ^ other) for other in seeds if other is not seed):
            leftovers.append(seed)
            continue
        if not remaining.is_empty():
            leftovers.extend(remaining.decompose())
        sliders.append(('slider', bar, [(direction, reach)]))
        cavity, core = clean(cavity - bar), clean(core - bar)

    lifters, fixed = [], []
    shadows = [(UP, below), (-UP, above)]
    for i, lump in enumerate(leftovers):
        neighbors = fixed + leftovers[i+1:]
        # For a loop try opening it at a pair of parting faces first.
        loop = lump.genus() > 0
        moves = None if loop else lifter(lump, unique(flat_directions(lump), 12), part, neighbors, shadows, reach)
        if moves:
            lifters.append(('lifter', lump, moves))
            continue
        obstacles = [s for s in leftovers if s is not lump] + [s for _, s, _ in sliders]
        bars = split_sliders(lump, part, block, obstacles, reach)
        if bars:
            sliders.extend(bars)
            for _, bar, _ in bars:
                cavity, core = clean(cavity - bar), clean(core - bar)
            continue
        if loop:
            sections = split_lifters(lump, part, neighbors, shadows, reach)
            if sections:
                lifters.extend(sections)
                continue
            moves = lifter(lump, unique(flat_directions(lump), 12), part, neighbors, shadows, reach)
            if moves:
                lifters.append(('lifter', lump, moves))
                continue
        fixed.append(lump)
    halves = [('cavity', cavity, [(UP, reach)]), ('core', core, [(-UP, reach)])]
    return sliders + halves + lifters, fixed
