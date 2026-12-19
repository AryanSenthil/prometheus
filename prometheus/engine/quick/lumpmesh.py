"""A watertight surface for each draft lump, from the quick mold's grid cells (CONTRACT.md section 1).

The quick mold finds each caught lump as a set of cells of its measuring grid. The window draws a lump from an
STL. Here a lump's cells become one closed surface:

1. Repair. Where two lump cells meet only along an edge (a 2 by 2 square of cells set like a chessboard) the
   edge would carry four triangles, and where two meet only at a corner the surface would pinch to a point. The
   empty cell that joins them is filled, again until no such place is left (and the same for two empty cells
   meeting so inside the lump). This adds a cell here and there and only on lumps that have such places;
   `surface_info` says how many.
2. Every cell face with no lump cell beside it, merged into rectangles: runs of faces along one axis of the
   face's plane, then equal runs on neighbouring rows stacked into one rectangle.
3. Each rectangle's edges are split at every surface corner lying on them (a big rectangle beside several small
   ones), so no corner of one rectangle sits on the side of another: every edge is shared by exactly two
   triangles, which is what "watertight" means here.
4. A rectangle with no split edge is two triangles; one with split edges a fan from its centre.

Triangles face outward (counter-clockwise seen from outside). Cell index `i` along a grid axis is the sample at
`i * pitch + origin` in the grid's frame; a cell is the cube of side `pitch` around it, as in `Grid.points`.
The grid's frame is right-handed (`_frame` builds x, pull cross x, pull), so turning back into part coordinates
keeps the triangles facing out.

    surface(cells, pitch, frame, origin, center=0) -> (n, 3, 3) float     one lump, in part coordinates (mm)
    surface_info(cells) -> dict                                             cells, cells added, rectangles
    lump_surfaces(result, grid=None, center=None) -> [(n, 3, 3), ...]       every lump of a quick() result
    write_meshes(result, folder, prefix='draft') -> result                  one STL per lump (the contract's)
    write_stl(path, triangles), read_stl(path), check(triangles)
"""

import struct
import sys
from pathlib import Path

import numpy as np


# ---------------------------------------------------------------------------------------------------------------
# The cells as a mask, and the repair.

def _mask(cells):
    """A boolean block holding the cells with one empty layer all round, and the index of its first cell."""
    cells = np.asarray(cells, dtype=np.int64).reshape(-1, 3)
    low = cells.min(axis=0) - 1
    local = cells - low
    mask = np.zeros(local.max(axis=0) + 2, dtype=bool)
    mask[tuple(local.T)] = True
    return mask, low


def _distinct(values):
    """The sorted distinct values of an integer array. (Plain np.unique takes a hashing path in numpy 2.5 that is
    some 25 times slower than a sort on a few hundred thousand values.)"""
    values = np.sort(np.asarray(values).ravel())
    return values[np.r_[True, values[1:] != values[:-1]]] if len(values) else values


def _repair(mask):
    """Fill empty cells until no two cells of the same kind (lump or not) meet only along an edge or at a corner.

    Those are the two places where a surface of cell faces is not a simple closed sheet: the chessboard square
    (an edge with four faces) and two opposite corners of a 2 by 2 by 2 block alone (a pinched point), of lump
    cells or of empty cells. The cell filled lies between the two that meet, so the lump never grows past its own
    box. Every test starts from the lump's own cells (flat indices; the mask's empty rim keeps every neighbour
    looked at inside), so a hollow lump in a big box costs what its cells cost. Returns the cells added."""
    if not mask.flags.c_contiguous:
        raise ValueError('The mask must be C-contiguous.')
    n = mask.shape
    sx, sy = n[1] * n[2], n[2]
    flat = mask.reshape(-1)                       # a view: filling it fills the mask
    occupied = np.flatnonzero(flat)
    added = 0
    while True:
        fills = []
        for su, sv in ((sx, sy), (sy, 1), (sx, 1)):
            near = occupied[~flat[occupied + su]]
            for dv in (sv, -sv):
                # p and p + su + dv are lump, p + su and p + dv are not: fill p + su.
                p = near[~flat[near + dv]]
                fills.append(p[flat[p + su + dv]] + su)
        near = occupied[~flat[occupied + sx]]
        hollow = occupied - sx
        hollow = hollow[~flat[hollow]]
        for dy in (sy, -sy):
            for dz in (1, -1):
                # p and p + d are lump and the six other cells of their block are not: fill p + sx.
                p = near[flat[near + sx + dy + dz]]
                alone = ~(flat[p + dy] | flat[p + dz] | flat[p + dy + dz] | flat[p + sx + dy] | flat[p + sx + dz])
                fills.append(p[alone] + sx)
                # e and e + d are empty and the six others are lump (e + sx is, by the choice of e): fill e.
                e = hollow[~flat[hollow + sx + dy + dz]]
                full = flat[e + dy] & flat[e + dz] & flat[e + dy + dz] & flat[e + sx + dy] & flat[e + sx + dz]
                fills.append(e[full])
        fill = _distinct(np.concatenate(fills))
        if not len(fill):
            return added
        flat[fill] = True
        occupied = np.flatnonzero(flat)          # (np.union1d is far slower here)
        added += len(fill)


# ---------------------------------------------------------------------------------------------------------------
# Exposed faces merged into rectangles.

def _rectangles(mask):
    """(m, 4, 3) corners of the merged rectangles, counter-clockwise seen from outside, in the corner lattice
    of the mask (cell i spans i to i + 1 along each axis).

    Works from the lump's own cells (flat indices into the mask turned so the face's axis comes first), not
    the whole box, so a hollow lump in a big box costs what its cells cost."""
    out = []
    for axis in range(3):
        b, c = (axis + 1) % 3, (axis + 2) % 3     # e_b x e_c = e_axis
        m = np.ascontiguousarray(mask.transpose(axis, b, c))
        _, nb, nc = m.shape
        flat = m.ravel()
        cells = np.flatnonzero(flat)              # sorted by layer, then row, then column
        for sign in (1, -1):
            faces = cells[~flat[cells + sign * nb * nc]]    # the mask's empty rim keeps every neighbour inside
            if not len(faces):
                continue
            # Runs along the column: consecutive flat indices. A run never wraps to the next row, because the
            # last column of every row is the empty rim.
            breaks = np.ones(len(faces), dtype=bool)
            breaks[1:] = np.diff(faces) != 1
            first = faces[breaks]
            last = faces[np.r_[breaks[1:], True]]
            layer, rest = np.divmod(first, nb * nc)
            row, c0 = np.divmod(rest, nc)
            c1 = last % nc + 1
            order = np.lexsort((row, c1, c0, layer))
            layer, row, c0, c1 = layer[order], row[order], c0[order], c1[order]
            new = np.ones(len(row), dtype=bool)
            new[1:] = ((layer[1:] != layer[:-1]) | (c0[1:] != c0[:-1]) | (c1[1:] != c1[:-1])
                       | (row[1:] != row[:-1] + 1))
            start = np.flatnonzero(new)
            rows = np.diff(np.r_[start, len(row)])
            plane = layer[start] + (1 if sign > 0 else 0)
            b0, b1 = row[start], row[start] + rows
            c0, c1 = c0[start], c1[start]
            corners = np.empty((len(start), 4, 3), dtype=np.int64)
            corners[:, :, axis] = plane[:, None]
            bs, cs = (b0, b1, b1, b0), (c0, c0, c1, c1)
            if sign < 0:
                bs, cs = bs[::-1], cs[::-1]
            for k in range(4):
                corners[:, k, b], corners[:, k, c] = bs[k], cs[k]
            out.append(corners)
    return np.concatenate(out) if out else np.zeros((0, 4, 3), dtype=np.int64)


def _triangulate(rect, size):
    """Vertices (lattice, float) and triangles (indices) of the rectangles, edges split at the corners on them.

    `size` bounds the lattice coordinates (mask shape + 1)."""
    size = np.asarray(size, dtype=np.int64)
    flat = rect.reshape(-1, 3)
    key = (flat[:, 0] * size[1] + flat[:, 1]) * size[2] + flat[:, 2]
    unique, inverse = np.unique(key, return_inverse=True)
    inverse = inverse.ravel()
    vertices = np.column_stack((unique // (size[1] * size[2]), unique // size[2] % size[1], unique % size[2]))
    count = len(vertices)
    corner = inverse.reshape(-1, 4)

    # For each axis t: every vertex keyed by its line along t (the other two coordinates) and then by t, sorted.
    keys, perms = [], []
    for t in range(3):
        u, v = (t + 1) % 3, (t + 2) % 3
        line = (vertices[:, u] * size[v] + vertices[:, v]) * size[t] + vertices[:, t]
        order = np.argsort(line, kind='stable')
        keys.append(line[order])
        perms.append(order)
    perm = np.concatenate(perms)

    start = rect                                  # edge k runs from corner k to corner k + 1
    end = np.roll(rect, -1, axis=1)
    axis = np.argmax(start != end, axis=2)        # the axis each edge runs along
    s, e, ax = start.reshape(-1, 3), end.reshape(-1, 3), axis.ravel()
    low = np.minimum(s, e)[np.arange(len(ax)), ax]
    high = np.maximum(s, e)[np.arange(len(ax)), ax]
    u, v = (ax + 1) % 3, (ax + 2) % 3
    rows = np.arange(len(ax))
    base = (s[rows, u] * size[v] + s[rows, v]) * size[ax]
    left = np.empty(len(ax), dtype=np.int64)
    right = np.empty(len(ax), dtype=np.int64)
    for t in range(3):
        pick = ax == t
        left[pick] = np.searchsorted(keys[t], base[pick] + low[pick], side='right') + t * count
        right[pick] = np.searchsorted(keys[t], base[pick] + high[pick], side='left') + t * count
    inner = right - left                          # corners strictly inside each edge
    descending = (e[rows, ax] < s[rows, ax])

    split = inner.reshape(-1, 4).sum(axis=1) > 0
    plain = np.flatnonzero(~split)
    triangles = [corner[plain][:, [0, 1, 2]], corner[plain][:, [0, 2, 3]]]
    centres = np.zeros((0, 3))
    fan = np.flatnonzero(split)
    if len(fan):
        edges = (fan[:, None] * 4 + np.arange(4)).ravel()            # the fanned rectangles' edges, in order
        items = 1 + inner[edges]
        total = int(items.sum())
        edge_of = np.repeat(np.arange(len(edges)), items)
        offset = np.arange(total) - np.repeat(np.cumsum(items) - items, items)
        g = edges[edge_of]
        pick = np.where(descending[g], right[g] - offset, left[g] + offset - 1)
        boundary = np.where(offset == 0, corner.ravel()[g], perm[np.clip(pick, 0, len(perm) - 1)])
        rect_of = edge_of // 4
        size_of = np.bincount(rect_of, minlength=len(fan))
        first = np.cumsum(size_of) - size_of
        within = np.arange(total) - first[rect_of]
        following = np.where(within + 1 < size_of[rect_of], np.arange(total) + 1, first[rect_of])
        centre_id = count + rect_of
        triangles.append(np.column_stack((centre_id, boundary, boundary[following])))
        centres = (rect[fan, 0] + rect[fan, 2]) / 2.0
    points = np.vstack((vertices.astype(float), centres))
    return points, np.concatenate(triangles)


# ---------------------------------------------------------------------------------------------------------------
# The public functions.

def surface_indexed(cells, pitch, frame, origin, center=0.0):
    """(vertices (v, 3), triangles (n, 3) of int, info) of the lump's surface in part coordinates."""
    cells = np.asarray(cells, dtype=np.int64).reshape(-1, 3)
    if not len(cells):
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), dict(cells=0, added=0, rectangles=0)
    mask, low = _mask(cells)
    added = _repair(mask)
    rect = _rectangles(mask)
    lattice, faces = _triangulate(rect, np.array(mask.shape) + 1)
    index = lattice - 0.5 + low                   # back to the grid's cell indices
    frame = np.asarray(frame, dtype=float)
    points = (index * float(pitch) + np.asarray(origin, dtype=float)) @ frame.T + np.asarray(center, dtype=float)
    return points, faces, dict(cells=len(cells), added=added, rectangles=len(rect))


def surface(cells, pitch, frame, origin, center=0.0):
    """(n, 3, 3) triangles, in part coordinates (mm), of the closed outer surface of these grid cells.

    `cells`: (m, 3) integer grid indices. `pitch`, `frame` (3 by 3, columns the grid's axes in part coordinates)
    and `origin` (in the grid's frame) are the quick mold's `Grid.pitch`, `Grid.frame` and `Grid.origin`;
    `center` is the part centre the quick mold subtracted (`part.center`), so a cell's centre lands at
    `(index * pitch + origin) @ frame.T + center`, where `Grid.points` puts it plus the centre."""
    points, faces, _ = surface_indexed(cells, pitch, frame, origin, center)
    return points[faces]


def surface_info(cells):
    """How many cells, cells added by the repair, and merged rectangles a lump's surface has."""
    return surface_indexed(cells, 1.0, np.eye(3), np.zeros(3))[2]


def _kept(result):
    """The fine grid and lump cells the quick mold kept for this result in this process (quick-engine's store)."""
    try:
        from . import mold
    except ImportError:
        return None
    kept = mold.CELLS.get(result.get('cells_key'))
    if kept is None or len(kept['cells']) != len(result['lumps']):
        return None
    return kept


def lump_surfaces(result, grid=None, center=None):
    """The triangles of every lump of a quick() result, in `result['lumps']` order, in part coordinates.

    With no `grid`, from the cells the quick mold kept for the result (`mold.CELLS[result['cells_key']]`).
    With the `Grid` the result was measured on, the lumps are found again with that grid's own module's
    `_components` (same order as quick() made them); `center` (the part centre) is then worked out from the
    lumps' `at` when not given. Raises ValueError when the cells do not match the result's lumps."""
    if grid is None:
        kept = _kept(result)
        if kept is None:
            raise ValueError('The cells of this draft are not kept in this process; pass the grid it used.')
    else:
        module = sys.modules[type(grid).__module__]
        cells = [np.asarray(c, dtype=np.int64) for c in module._components(grid)]
        if len(cells) != len(result['lumps']):
            raise ValueError(f"The grid gives {len(cells)} lumps and the result has {len(result['lumps'])}.")
        if center is None:
            if cells:
                offsets = np.array([np.asarray(lump['at'], float) - grid.points(module._component_anchor(c))
                                    for lump, c in zip(result['lumps'], cells)])
                center = offsets[0]
                if np.abs(offsets - center).max() > 1e-6 * max(1.0, np.abs(center).max()):
                    raise ValueError("The lumps' anchors do not match this grid.")
            else:
                center = np.zeros(3)
        kept = dict(frame=grid.frame, origin=grid.origin, pitch=grid.pitch, center=center, cells=cells)
    for lump, cells in zip(result['lumps'], kept['cells']):
        volume = len(cells) * kept['pitch'] ** 3
        if abs(volume - lump['mm3']) > 1e-6 * max(1.0, lump['mm3']):
            raise ValueError(f"Lump {lump.get('n', '?')} ({lump['name']}): its cells hold {volume:.4g} mm3, the result says {lump['mm3']:.4g}.")
    return [surface(c, kept['pitch'], kept['frame'], kept['origin'], kept['center']) for c in kept['cells']]


def _box(lump, result):
    """(12, 3, 3) triangles of the lump's box when its cells are not at hand: `box` along the result's `frame`
    (quick-engine's result), else a cube holding `mm3` at `at`."""
    cube = surface(np.zeros((1, 3), dtype=int), 1.0, np.eye(3), np.zeros(3))    # unit cube round the origin
    if 'box' in lump and 'frame' in result:
        half = np.asarray(lump['box']['half'], dtype=float)
        return np.asarray(lump['box']['center'], float) + (cube * 2 * half) @ np.asarray(result['frame'], float)
    return np.asarray(lump['at'], float) + cube * float(lump['mm3']) ** (1 / 3)


def write_meshes(result, folder, prefix='draft'):
    """Write `<prefix>-<n>.stl` for each lump (n from 1, in list order) and set `lump['mesh']` to its file name.

    The lump's merged, watertight surface when the quick mold kept its cells in this process
    (`mesh_kind: "voxels"`); otherwise its box (`mesh_kind: "box"`)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    kept = _kept(result)
    for i, lump in enumerate(result['lumps']):
        name = f'{prefix}-{i + 1}.stl'
        if kept is not None:
            triangles = surface(kept['cells'][i], kept['pitch'], kept['frame'], kept['origin'], kept['center'])
            lump['mesh_kind'] = 'voxels'
        else:
            triangles = _box(lump, result)
            lump['mesh_kind'] = 'box'
        write_stl(folder / name, triangles)
        lump['mesh'] = name
    return result


# ---------------------------------------------------------------------------------------------------------------
# STL in and out, and the check.

def write_stl(path, triangles):
    """A binary STL of (n, 3, 3) triangles, each with its unit normal."""
    triangles = np.asarray(triangles, dtype=np.float32).reshape(-1, 3, 3)
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1, keepdims=True)
    normal = np.where(length > 0, normal / np.where(length > 0, length, 1), 0).astype(np.float32)
    record = np.zeros(len(triangles), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    record['n'], record['v'] = normal, triangles
    with open(path, 'wb') as out:
        out.write(b'Prometheus quick-mold draft lump (approximate, not proved)'.ljust(80, b' '))
        out.write(struct.pack('<I', len(triangles)))
        out.write(record.tobytes())


def read_stl(path):
    """(n, 3, 3) float32 triangles of a binary STL."""
    data = Path(path).read_bytes()
    count = struct.unpack_from('<I', data, 80)[0]
    if len(data) != 84 + 50 * count:
        raise ValueError(f'{Path(path).name} is not a binary STL of {count} triangles.')
    record = np.frombuffer(data, dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')], count=count, offset=84)
    return record['v'].copy()


def check(triangles):
    """What makes a surface closed and clean, measured on (n, 3, 3) triangles with corners welded where their
    float32 coordinates are equal (as an STL reader would see them).

    `watertight`: every edge is in exactly two triangles. `oriented`: those two run it in opposite directions
    (no directed edge twice, every one with its reverse). `pinched`: vertices where the surface meets itself at a
    point (the triangles round a vertex make more than one fan). `degenerate`: triangles of zero area. `volume`:
    enclosed, positive when the triangles face out."""
    tri = np.asarray(triangles, dtype=np.float32).reshape(-1, 3, 3)
    if not len(tri):
        return dict(triangles=0, vertices=0, watertight=False, oriented=False, pinched=0, degenerate=0, volume=0.0)
    vertices, inverse = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    f = inverse.reshape(-1, 3).astype(np.int64)
    n = len(vertices)
    tail, head = f.ravel(), np.roll(f, -1, axis=1).ravel()
    directed = tail * n + head
    keys = np.sort(directed)
    once = bool((keys[1:] != keys[:-1]).all())
    reverse = np.isin(head * n + tail, keys)
    pairs = np.sort(np.minimum(tail, head) * n + np.maximum(tail, head))
    undirected = np.diff(np.flatnonzero(np.r_[True, pairs[1:] != pairs[:-1], True]))
    watertight = bool((undirected == 2).all() and reverse.all())
    oriented = once and bool(reverse.all())
    t = tri.astype(np.float64)
    twice = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    degenerate = int(np.count_nonzero(np.linalg.norm(twice, axis=1) == 0))
    volume = float(np.einsum('ij,ij->', t[:, 0], twice) / 6)
    pinched = -1
    if oriented:
        # Round each vertex, the edge opposite it in each triangle goes from one neighbour to the next; on a
        # clean surface these make one loop per vertex. Count the loops by pointer doubling.
        centre = f.ravel()
        a, b = np.roll(f, -1, axis=1).ravel(), np.roll(f, -2, axis=1).ravel()
        start = centre * n + a
        order = np.argsort(start)
        position = np.searchsorted(start[order], centre * n + b)
        following = order[np.clip(position, 0, len(order) - 1)]
        label = np.arange(len(centre))
        pointer = following.copy()
        for _ in range(int(np.ceil(np.log2(len(centre) + 1))) + 1):
            label = np.minimum(label, label[pointer])
            pointer = pointer[pointer]
        pinched = int(len(_distinct(label)) - len(_distinct(centre)))
    return dict(triangles=len(tri), vertices=n, watertight=watertight, oriented=oriented, pinched=pinched,
                degenerate=degenerate, volume=volume)
