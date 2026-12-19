"""The quick mold: a draft pull, the caught steel and a proposed way out for each lump, in about a second.

The algorithm is Codex Sol's quick-mold prototype (`quickmold.py`, 18 December 2026), the winner of the
head-to-head judged that day; this file moves it into the engine and changes nothing the judge measures.

How it works. The part is packed into bit columns along a candidate pull (one 64-bit word per 64 cells); a
cell of air is caught when there is part both above and below it in its column (two prefix scans). About a
dozen candidate pulls come from the part's own face normals and axes and their cross products; each is scored
on a coarse grid (the part's span / 49), and the winner is measured on a fine grid (span / 235 above 90 mm,
span / 130 below, never finer than 0.13 mm). Caught runs that share a face across neighbouring columns are
joined into lumps. Each lump is named from the faces it touches (side hole, snap ledge, side window, slot) and
given a proposed slider (a straight move that leaves nothing of the part beyond it) or lifter (a step sideways,
then out along the pull), found by scanning sideways on local grids.

It is approximate: everything it returns is a draft for the engineer to react to. Nothing is proved; the exact
engine (`prometheus.engine.build`) proves. It never calls the exact engine or its worker.
"""

import math
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import numpy as np


def _unit(vector):
    vector = np.asarray(vector, dtype=float)
    if vector.shape != (3,) or not np.all(np.isfinite(vector)) or not np.any(vector):
        raise ValueError('A direction must have three finite coordinates and nonzero length.')
    scaled = vector / np.max(np.abs(vector))
    return scaled / np.linalg.norm(scaled)


def _axis(vector):
    return vector if vector[np.argmax(np.abs(vector))] > 0 else -vector


def _frame(pull, guide=None):
    if guide is None:
        guide = np.eye(3)[np.argmin(np.abs(pull))]
    x = guide - np.dot(guide, pull) * pull
    x /= np.linalg.norm(x)
    return np.column_stack((x, np.cross(pull, x), pull))


# ---------------------------------------------------------------------------------------------------------------
# Reading: the fast reader for single B-reps of planes, cylinders and spheres, else OpenCASCADE.

@lru_cache(maxsize=4)
def _read(path, solid, modified, size):
    if solid == 0 and size > 500_000:
        from .stepmesh import mesh_step

        try:
            return Part(*mesh_step(path))
        except (ValueError, KeyError, IndexError, RuntimeError):
            pass
    return _read_ocp(path, solid, size)


def _read_ocp(path, solid, size):
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Plane, GeomAbs_Sphere, GeomAbs_Torus
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    reader = STEPControl_Reader()
    if reader.ReadFile(path) != IFSelect_RetDone:
        raise ValueError(f'Could not read STEP file {path}')
    reader.TransferRoots()
    solids = TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    for _ in range(solid):
        if not solids.More():
            break
        solids.Next()
    if solid < 0 or not solids.More():
        raise IndexError(f'Solid {solid} is out of range.')
    shape = solids.Current()
    large = size > 500_000
    BRepMesh_IncrementalMesh(shape, 0.11 if large else 0.065, False, 0.42 if large else 0.32, large)
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    triangles, owners, faces = [], [], []
    while explorer.More():
        face = TopoDS.Face(explorer.Current())
        explorer.Next()
        location = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if mesh is None or not mesh.NbTriangles():
            continue
        transform = location.Transformation()
        if location.IsIdentity():
            vertices = np.array([mesh.Node(i).Coord() for i in range(1, mesh.NbNodes() + 1)])
        else:
            vertices = np.array([mesh.Node(i).Transformed(transform).Coord() for i in range(1, mesh.NbNodes() + 1)])
        indices = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
        if face.Orientation() == TopAbs_REVERSED:
            indices = indices[:, [0, 2, 1]]
        tri = vertices[indices]
        twice_normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        area = np.linalg.norm(twice_normal, axis=1).sum() / 2
        surface = BRepAdaptor_Surface(face)
        category = surface.GetType()
        row = dict(kind='other', area=area, axis=None, radius=None, point=None, inner=False)
        if category == GeomAbs_Plane:
            direction = np.array(surface.Plane().Axis().Direction().Coord())
            if twice_normal.sum(axis=0) @ direction < 0:
                direction = -direction
            row.update(kind='plane', axis=direction)
        elif category == GeomAbs_Sphere:
            row.update(kind='sphere', radius=surface.Sphere().Radius())
        elif category in (GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Torus):
            if category == GeomAbs_Cylinder:
                geometry = surface.Cylinder()
                kind, radius = 'cylinder', geometry.Radius()
            elif category == GeomAbs_Cone:
                geometry = surface.Cone()
                kind, radius = 'cone', geometry.RefRadius()
            else:
                geometry = surface.Torus()
                kind, radius = 'torus', geometry.MajorRadius()
            direction = np.array(geometry.Axis().Direction().Coord())
            point = np.array(geometry.Location().Coord())
            radial = tri.mean(axis=1) - point
            inner = np.einsum('ij,ij->', twice_normal, radial) < 0
            row.update(kind=kind, axis=direction, point=point, radius=radius, inner=inner,
                       arc=surface.LastUParameter() - surface.FirstUParameter())
        faces.append(row)
        triangles.append(tri)
        owners.append(np.full(len(tri), len(faces) - 1, dtype=np.int32))
    if not triangles:
        raise ValueError('The solid has no triangulated faces.')
    return Part(np.concatenate(triangles), np.concatenate(owners), faces)


# ---------------------------------------------------------------------------------------------------------------
# Reading from triangles the app already has (no second STEP read).

def _faces_from_app(tri, faces, keep):
    """Owners and face rows from `engine.read`'s faces (each with kind, point, axis, radius, first, count).

    Planes take their outward normal from their own triangles; cylinders and cones their side (inner or outer)
    and their arc around the axis from their triangles, as the STEP reader would give them. All faces at once."""
    n = len(faces)
    owners = np.full(len(keep), n, dtype=np.int32)
    for index, face in enumerate(faces):
        first, count = int(face.get('first', 0)), int(face.get('count', 0))
        owners[first:first + count] = index
    owners = owners[keep]
    twice = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.bincount(owners, weights=np.linalg.norm(twice, axis=1) / 2, minlength=n + 1)
    normal = np.column_stack([np.bincount(owners, weights=twice[:, k], minlength=n + 1) for k in range(3)])
    has = np.bincount(owners, minlength=n + 1) > 0
    rows = [dict(kind='other', area=float(area[i]), axis=None, radius=None, point=None, inner=False) for i in range(n)]
    for i, face in enumerate(faces):
        length = np.linalg.norm(normal[i])
        if face.get('kind') == 'plane' and has[i] and length > 1e-12:
            rows[i].update(kind='plane', axis=normal[i] / length)
    round_ = np.array([i for i, face in enumerate(faces)
                       if face.get('kind') in ('cylinder', 'cone') and face.get('axis') is not None and has[i]], dtype=int)
    if len(round_):
        axes = np.array([faces[i]['axis'] for i in round_], dtype=float)
        axes /= np.linalg.norm(axes, axis=1, keepdims=True)
        points = np.array([faces[i]['point'] for i in round_], dtype=float)
        which = np.full(n + 1, -1)
        which[round_] = np.arange(len(round_))
        ids = np.flatnonzero(which[owners] >= 0)
        local = which[owners[ids]]
        radial = tri[ids].mean(axis=1) - points[local]
        inner = np.bincount(local, weights=np.einsum('ij,ij->i', twice[ids], radial), minlength=len(round_)) < 0
        _, span = _spans(tri[ids], local, axes, points)
        for k, i in enumerate(round_):
            rows[i].update(kind=faces[i]['kind'], axis=axes[k], point=points[k],
                           radius=float(faces[i].get('radius') or 0.0), inner=bool(inner[k]), arc=float(span[k]))
    if not has[n]:
        return owners, rows
    rows.append(dict(kind='other', area=float(area[n]), axis=None, radius=None, point=None, inner=False))
    return owners, rows      # the last row holds triangles no face claims


def _spans(tri, face, axes, points):
    """Where each face starts around its axis and the angle it covers (radians, 2 pi for a whole turn), from
    its triangles' corners; `face` gives each triangle's row in `axes` and `points`, and every row has some."""
    count = len(axes)
    guide = np.eye(3)[np.argmin(np.abs(axes), axis=1)]
    x = guide - np.einsum('ij,ij->i', guide, axes)[:, None] * axes
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    y = np.cross(axes, x)
    face = np.repeat(face, 3)
    local = tri.reshape(-1, 3) - points[face]
    angle = np.arctan2(np.einsum('ij,ij->i', local, y[face]), np.einsum('ij,ij->i', local, x[face])) % (2 * np.pi)
    order = np.lexsort((angle, face))
    angle, face = angle[order], face[order]
    first = np.searchsorted(face, np.arange(count))
    last = np.searchsorted(face, np.arange(count), side='right') - 1
    gap = np.r_[np.diff(angle), 0.0]
    gap[last] = angle[first] + 2 * np.pi - angle[last]    # the gap that wraps round
    widest = np.maximum.reduceat(gap, first)
    at_widest = np.flatnonzero(gap == widest[face])
    _, keep = np.unique(face[at_widest], return_index=True)
    where = at_widest[keep]
    start = np.where(where == last, angle[first], angle[np.minimum(where + 1, len(angle) - 1)])
    return start, 2 * np.pi - widest


def _plane_axes(tri):
    """Without faces: the axes of the part's flat areas, from triangles sharing a normal and a plane."""
    twice_normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(twice_normal, axis=1)
    keep = length > 1e-12
    normal = twice_normal[keep] / length[keep, None]
    area = length[keep] / 2
    offset = np.einsum('ij,ij->i', normal, tri[keep, 0])
    key = np.column_stack((np.round(normal * 2e4), np.round(offset * 1e2)))
    _, group = np.unique(key, axis=0, return_inverse=True)
    group = group.ravel()
    totals = np.bincount(group, weights=area)
    counts = np.bincount(group)
    first = np.full(len(totals), -1)
    first[group[::-1]] = np.arange(len(group))[::-1]
    floor = 1e-4 * area.sum()
    return [(normal[first[g]], float(totals[g])) for g in np.flatnonzero((counts >= 2) & (totals >= floor))]


class Part:
    def __init__(self, triangles, owners, faces, axes=None):
        vertices = triangles.reshape(-1, 3)
        low, high = vertices.min(axis=0), vertices.max(axis=0)
        self.low, self.high = low, high
        self.center = (low + high) / 2
        self.span = float(np.max(high - low))
        if not np.isfinite(self.span) or self.span <= 0:
            raise ValueError('The solid does not have finite, nonzero dimensions.')
        self.tri = triangles - self.center
        self.tri_min = self.tri.min(axis=1)
        self.tri_max = self.tri.max(axis=1)
        self.owners = owners
        self.faces = faces
        self.named = axes is None
        self.axes = self.face_axes() if axes is None else self.group_axes(axes)

    def face_axes(self):
        return self.group_axes((face['axis'], face['area']) for face in self.faces
                               if face['axis'] is not None and face['kind'] != 'torus')

    @staticmethod
    def group_axes(pairs):
        groups = []
        for axis, area in sorted(pairs, key=lambda pair: -pair[1]):
            axis = _axis(np.asarray(axis, dtype=float))
            for group in groups:
                if abs(axis @ group[0]) > 0.99995:
                    group[1] += area
                    break
            else:
                groups.append([axis, area])
        return sorted(groups, key=lambda pair: -pair[1])

    def frame(self, pull):
        for direction, _ in self.axes:
            if abs(direction @ pull) < 0.02:
                return _frame(pull, direction)
        return _frame(pull)


def part_from_triangles(tri, faces=None):
    """A Part from (n, 3, 3) triangles in mm, with `engine.read`'s faces when there are some."""
    tri = np.asarray(tri, dtype=float).reshape(-1, 3, 3)
    if not len(tri) or not np.isfinite(tri).all():
        raise ValueError('Expected a nonempty array of finite triangles.')
    keep = np.any(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) != 0, axis=1)
    if not keep.any():
        raise ValueError('All triangles are degenerate.')
    tri = tri[keep]
    if faces is not None and len(faces):
        owners, rows = _faces_from_app(tri, faces, keep)
        return Part(tri, owners, rows)
    rows = [dict(kind='other', area=0.0, axis=None, radius=None, point=None, inner=False)]
    return Part(tri, np.zeros(len(tri), dtype=np.int32), rows, axes=_plane_axes(tri))


# ---------------------------------------------------------------------------------------------------------------
# The grid of packed columns.

def _crossings(tri, pitch, origin, shape):
    """Yield rasterized surface crossings in a grid whose samples are integer coordinates."""
    grid = (tri - origin) / pitch
    low = np.maximum(np.ceil(grid[:, :, :2].min(axis=1)).astype(np.int32), 0)
    high = np.minimum(np.floor(grid[:, :, :2].max(axis=1)).astype(np.int32), shape[:2] - 1)
    extent = np.maximum(high - low + 1, 0)
    edge1 = grid[:, 1] - grid[:, 0]
    edge2 = grid[:, 2] - grid[:, 0]
    area = edge1[:, 0] * edge2[:, 1] - edge1[:, 1] * edge2[:, 0]
    counts = extent.prod(axis=1)
    counts[np.abs(area) < 1e-10] = 0
    ends = np.cumsum(counts)
    start = 0
    while start < len(ends):
        prior = ends[start - 1] if start else 0
        end = max(start + 1, int(np.searchsorted(ends, prior + 225_000, side='right')))
        ids = np.repeat(np.arange(start, end, dtype=np.int32), counts[start:end])
        offset = np.arange(len(ids), dtype=np.int32) - (ends[ids] - counts[ids] - prior)
        start = end
        if not len(ids):
            continue
        x = low[ids, 0] + offset // extent[ids, 1]
        y = low[ids, 1] + offset % extent[ids, 1]
        dx, dy = x - grid[ids, 0, 0], y - grid[ids, 0, 1]
        u = (dx * edge2[ids, 1] - dy * edge2[ids, 0]) / area[ids]
        v = (dy * edge1[ids, 0] - dx * edge1[ids, 1]) / area[ids]
        inside = (u >= 0) & (v >= 0) & (u + v < 1)
        ids, u, v = ids[inside], u[inside], v[inside]
        z = grid[ids, 0, 2] + u * edge1[ids, 2] + v * edge2[ids, 2]
        yield x[inside], y[inside], z, ids


def _prefix(words, reverse=False):
    result = words.copy()
    for shift in (1, 2, 4, 8, 16, 32):
        if reverse:
            result |= result >> np.uint64(shift)
        else:
            result |= result << np.uint64(shift)
    if reverse:
        crosses = np.maximum.accumulate((words != 0)[..., ::-1], axis=-1)[..., ::-1]
        result[..., :-1] |= np.uint64(0) - crosses[..., 1:].astype(np.uint64)
    else:
        crosses = np.maximum.accumulate(words != 0, axis=-1)
        result[..., 1:] |= np.uint64(0) - crosses[..., :-1].astype(np.uint64)
    return result


class Grid:
    def __init__(self, part, frame, pitch, region=None, projections=None):
        self.frame = frame
        self.pitch = pitch
        key = tuple(np.round(frame.ravel(), 7))
        if projections is not None and key in projections:
            tri, left, right = projections[key]
        else:
            tri = part.tri @ frame
            left, right = tri.min(axis=1), tri.max(axis=1)
            if projections is not None:
                if len(projections) >= 8:
                    projections.pop(next(iter(projections)))
                projections[key] = tri, left, right
        low, high = left.min(axis=0), right.max(axis=0)
        if region is not None:
            patch = region @ frame
            low[:2] = patch[:, :2].min(axis=0) - pitch
            high[:2] = patch[:, :2].max(axis=0) + pitch
            near = np.all((left[:, :2] <= high[:2]) & (right[:, :2] >= low[:2]), axis=1)
            tri = tri[near]
        self.shape = np.ceil((high - low) / pitch).astype(int) + 3
        self.origin = low - pitch * np.array([0.6618034, 0.7171573, 0.7949747])
        words = np.zeros((*self.shape[:2], (self.shape[2] + 63) // 64), dtype=np.uint64)
        for x, y, z, _ in _crossings(tri, pitch, self.origin, self.shape):
            z = np.ceil(z).astype(np.int32)
            np.bitwise_xor.at(words, (x, y, z // 64), np.uint64(1) << (z % 64).astype(np.uint64))
        for shift in (1, 2, 4, 8, 16, 32):
            words ^= words << np.uint64(shift)
        carry = np.bitwise_xor.accumulate(words >> np.uint64(63), axis=-1)
        words[..., 1:] ^= np.uint64(0) - carry[..., :-1]
        # An odd boundary count can occur at a tessellation seam. Ignore that column.
        words *= (carry[..., -1:] == 0)
        self.words = words

    def caught(self):
        return _prefix(self.words) & _prefix(self.words, reverse=True) & ~self.words

    def indices(self, points):
        return np.rint((points @ self.frame - self.origin) / self.pitch).astype(np.int32)

    def sample(self, words, indices):
        inside = np.all((indices >= 0) & (indices < self.shape), axis=1)
        x, y, z = indices[inside].T
        out = np.zeros(len(indices), dtype=bool)
        out[inside] = ((words[x, y, z // 64] >> (z % 64).astype(np.uint64)) & 1) != 0
        return out

    def points(self, indices):
        return (indices * self.pitch + self.origin) @ self.frame.T

    def solid_cells(self):
        """How many cells of the grid are inside the part."""
        return int(np.unpackbits(self.words.view(np.uint8)).sum())


# ---------------------------------------------------------------------------------------------------------------
# Ranking the pulls.

def _candidate_axes(part):
    face_axes = part.axes[:12]
    axes = [axis for axis, _ in face_axes]
    for i, (a, _) in enumerate(face_axes[:6]):
        for b, _ in face_axes[:i]:
            cross = np.cross(a, b)
            length = np.linalg.norm(cross)
            if length > 0.15 and abs(a @ b) > 0.025:
                axes.append(cross / length)
    axes.extend(np.eye(3))
    if not face_axes:
        _, vectors = np.linalg.eigh(part.tri.reshape(-1, 3).T @ part.tri.reshape(-1, 3))
        axes.extend(vectors.T)
    directions = []
    for axis in axes:
        if all(abs(axis @ other) < 0.9976 for other in directions):
            directions.append(_axis(axis))
    return directions


def _rank(part, deadline):
    pitch = part.span / 49
    results = []
    for direction in _candidate_axes(part):
        grid = Grid(part, part.frame(direction), pitch)
        lengths, _, _ = _connected_runs(grid)
        counts = lengths[lengths >= 3]
        number = len(counts)
        volume = float(counts.sum() * pitch ** 3)
        depth = (grid.shape[2] - 3) * pitch / part.span
        alignment = sum(area for axis, area in part.axes if abs(axis @ direction) > 0.9999)
        # Prefer the more compact opening and the dominant geometry when caught volumes tie.
        cost = volume / part.span ** 3 + 0.0015 * depth - 0.001 * min(1.0, alignment / part.span ** 2)
        results.append((cost, dict(dir=direction.tolist(), caught_mm3=volume, lumps=number,
                                   note='Coarse estimate of steel blocked along this pull.')))
        if len(results) >= 3 and perf_counter() > deadline:
            break
    return [row for _, row in sorted(results, key=lambda result: result[0])[:8]]


# ---------------------------------------------------------------------------------------------------------------
# Lumps.

def _connected_runs(grid):
    """Join runs that share a face across neighboring columns."""
    caught = grid.caught()
    _, ny, nw = caught.shape
    column = np.flatnonzero(caught.any(axis=-1))
    if not len(column):
        return np.zeros(0, dtype=int), np.zeros(0, dtype=int), np.zeros((0, 4), dtype=int)
    packed = caught.reshape(-1, nw)[column]
    bits = np.unpackbits(packed.view(np.uint8), axis=-1, bitorder='little')
    changes = np.diff(bits, axis=1, prepend=np.uint8(0))
    index, lo = np.nonzero(changes == 1)
    _, hi = np.nonzero(changes == 255)
    length = hi - lo
    xy = column[index]
    offsets = np.searchsorted(index, np.arange(len(column) + 1)).tolist()
    ranges = dict(zip(column.tolist(), zip(offsets, offsets[1:])))
    parent = list(range(len(length)))
    sizes = length.tolist()
    starts, stops = lo.tolist(), hi.tolist()

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for cell, (start, stop) in ranges.items():
        for neighbor in (cell - ny, cell - 1 if cell % ny else -1):
            if neighbor not in ranges:
                continue
            j, end = ranges[neighbor]
            i = start
            while i < stop and j < end:
                if starts[i] < stops[j] and starts[j] < stops[i]:
                    a, b = root(i), root(j)
                    if a != b:
                        if sizes[a] < sizes[b]:
                            a, b = b, a
                        parent[b] = a
                        sizes[a] += sizes[b]
                        sizes[b] = 0
                if stops[i] < stops[j]:
                    i += 1
                else:
                    j += 1
    groups = np.array([root(i) for i in range(len(length))])
    return np.asarray(sizes), groups, np.column_stack((xy // ny, xy % ny, lo, length))


def _components(grid):
    counts, groups, runs = _connected_runs(grid)
    biggest = counts.max(initial=0) * grid.pitch ** 3
    minimum = math.ceil(max(0.20, min(3.0, 0.0013 * biggest)) / grid.pitch ** 3)
    for index in np.argsort(-counts, kind='stable'):
        if counts[index] < minimum:
            break
        selected = runs[groups == index]
        if len(selected) == 1 and selected[0, 3] >= 6:
            # Long, single-column catches are sensitive to seams between faceted walls.
            continue
        ends = np.cumsum(selected[:, 3])
        expanded = np.repeat(selected[:, :3], selected[:, 3], axis=0)
        expanded[:, 2] += np.arange(len(expanded)) - np.repeat(ends - selected[:, 3], selected[:, 3])
        yield expanded


def _component_anchor(cells):
    """Point at the center or, for a hollow shape, behind a broad face."""
    center = cells.mean(axis=0)
    nearest = cells[np.argmin(np.sum((cells - center) ** 2, axis=1))]
    span = np.ptp(cells, axis=0)
    if np.linalg.norm(nearest - center) < max(2.0, 0.1 * span.max()):
        return nearest
    origin = cells.min(axis=0) - 1
    local = cells - origin
    mask = np.zeros(span + 3, dtype=bool)
    mask[tuple(local.T)] = True
    best, anchor = 0.0, nearest
    for axis in range(3):
        for sign in (1, -1):
            neighbor = local.copy()
            neighbor[:, axis] += sign
            surface = local[~mask[tuple(neighbor.T)]]
            layers = np.bincount(surface[:, axis])
            layer = np.argmax(layers)
            if layers[layer] < max(12, 0.013 * len(cells)):
                continue
            patch = surface[surface[:, axis] == layer]
            fill = len(patch) / np.prod(np.ptp(patch, axis=0) + 1)
            score = len(patch) * fill
            if fill < 0.45 or score <= best:
                continue
            point = patch[np.argmin(np.sum((patch - patch.mean(axis=0)) ** 2, axis=1))].copy()
            end = point.copy()
            end[axis] -= sign
            while mask[tuple(end)]:
                end[axis] -= sign
            point[axis] = (point[axis] + end[axis] + sign) // 2
            best, anchor = score, point + origin
    return anchor


def _near_faces(part, points, pitch, cells):
    """Find face contacts by comparing locally sampled steel with nearby triangles."""
    reach = 1.05 * pitch + 0.03
    left, right = points.min(axis=0) - reach, points.max(axis=0) + reach
    ids = np.flatnonzero(np.all((part.tri_min <= right) & (part.tri_max >= left), axis=1))
    votes = np.zeros(len(part.faces))
    normals, weights = [], []
    seam = np.flatnonzero(np.any(np.diff(cells[:, :2], axis=0) != 0, axis=1))
    ends = np.r_[0, seam, seam + 1, len(points) - 1]
    sample = points[np.unique(np.r_[np.arange(0, len(points), max(1, len(points) // 110)),
                                    ends[::max(1, len(ends) // 90)]])]
    for block in range(0, len(ids), 128):
        subset = ids[block:block + 128]
        tri = part.tri[subset]
        a, b, c = np.moveaxis(tri, 1, 0)
        ab, ac = b - a, c - a
        normal = np.cross(ab, ac)
        norm = np.maximum(np.linalg.norm(normal, axis=1), 1e-15)
        normal /= norm[:, None]
        delta = sample[:, None] - a
        distance = np.einsum('pij,ij->pi', delta, normal)
        inside = (distance >= -0.05 * pitch) & (distance < reach)
        for origin, edge in ((a, ab), (b, c - b), (c, -ac)):
            side = np.cross(normal, edge)
            tolerance = 0.4 * pitch * np.linalg.norm(edge, axis=1)
            inside &= np.einsum('pij,ij->pi', sample[:, None] - origin, side) >= -tolerance
        count = inside.sum(axis=0)
        np.add.at(votes, part.owners[subset], count)
        hit = count > 0
        normals.extend(normal[hit])
        weights.extend(count[hit])
    contacts = [(part.faces[i], votes[i]) for i in np.argsort(-votes) if votes[i] > 0]
    return contacts, np.array(normals).reshape(-1, 3), np.array(weights)


def _wall(direction):
    index = int(np.argmax(np.abs(direction)))
    if abs(direction[index]) < 0.94:
        return 'an angled wall'
    return f"the {'+' if direction[index] > 0 else '-'}{'XYZ'[index]} wall"


def _feature(contacts, points, grid):
    if not contacts:
        return None, None
    pull = grid.frame[:, 2]
    size = np.ptp(points @ grid.frame, axis=0) + grid.pitch
    short = int(np.argmin(size[:2]))
    across = grid.frame[:, short].copy()
    center = points.mean(axis=0)
    if center @ across < 0:
        across = -across
    thick, wide, height = size[short], size[1 - short], size[2]
    names = []
    bores = []
    preferred = None
    for face, votes in contacts:
        if (face['kind'] != 'cylinder' or not face['inner'] or face['arc'] < 3.0
                or abs(face['axis'] @ pull) > 0.91 or votes < max(2, 0.055 * contacts[0][1])):
            continue
        axis = face['axis']
        if abs(axis @ across) < 0.35 and 2 * face['radius'] > min(wide, height):
            continue
        origin = face['point'] - axis * (face['point'] @ axis)
        if any(abs(axis @ d) > 0.998 and np.linalg.norm(origin - p) < grid.pitch for d, p in bores):
            continue
        bores.append((axis, origin))
        side = axis if axis @ center >= 0 else -axis
        if preferred is None:
            preferred = side
        names.append(f"side hole, {2 * face['radius']:.2g} mm across, in {_wall(side)}")
    planes = [face['axis'] for face, _ in contacts if face['kind'] == 'plane']
    top = any(n @ pull > 0.95 for n in planes)
    bottom = any(n @ pull < -0.95 for n in planes)
    inner_wall = any(n @ across < -0.92 for n in planes)
    if inner_wall and height > 1.35 * wide and thick < 0.64 * wide:
        names.append(f'snap ledge, {wide:.2g} mm wide, at {_wall(across)}')
        preferred = -across
    elif not names and (top or bottom) and thick < 0.8 * min(wide, height):
        if wide >= 2.5 * height and height < 8:
            kind = 'USB-like side slot' if 8 <= wide <= 22 else 'side slot'
        else:
            kind = 'side window'
        names.append(f'{kind}, {wide:.2g} by {height:.2g} mm, in {_wall(across)}')
        preferred = across
    if names:
        return '; joined to '.join(names), preferred
    if any(face['kind'] in ('cylinder', 'torus') for face, _ in contacts[:3]):
        return 'curved undercut', None
    return f'recess, {max(size):.2g} mm across', None


def _moves(part, grid, points, contacts, normals, weights, preferred, projections, pull_shadows, deadline):
    pull = grid.frame[:, 2]
    axes = [axis for axis, _ in part.axes[:10]]
    axes.extend(grid.frame[:, :2].T)
    axes.extend(np.eye(3))
    axes.extend(face['axis'] for face, _ in contacts[:10] if face['axis'] is not None)
    if len(normals):
        total = weights @ normals
        if np.linalg.norm(total) > 1e-9:
            axes.append(_unit(total))
        contact_axis = normals[np.argsort(-weights)[:10]]
        axes.extend(contact_axis)
    choices = []
    for axis in axes:
        if abs(axis @ pull) < 0.998 and all(abs(axis @ d) < 0.9995 for d in choices):
            choices.append(axis)
    if not choices:
        choices = list(grid.frame[:, :2].T)
    dirs = np.array(choices + [-d for d in choices])
    if len(normals):
        dots = dirs @ normals.T
        blocked = ((dots < -0.012) * weights).sum(axis=1)
        leaving = np.maximum(dots, 0) @ weights
        order = np.lexsort((-leaving, blocked))
        dirs = dirs[order]
    if preferred is not None:
        dirs = np.vstack((preferred, dirs[dirs @ preferred < 0.9995]))
    sample = points[::max(1, len(points) // 380)]
    best_share, best_dir = 0.0, dirs[0]
    for i, d in enumerate(dirs[:5]):
        if i and perf_counter() > deadline:
            break
        axis = _axis(d)
        action_grid = Grid(part, part.frame(axis), grid.pitch * 1.07, region=sample, projections=projections)
        shadow = _prefix(action_grid.words, reverse=axis @ d > 0)
        share = float(np.mean(~action_grid.sample(shadow, action_grid.indices(sample))))
        if share > best_share:
            best_dir, best_share = d, share
        if share >= 0.94:
            break
    if best_share >= 0.71:
        return 'slider', best_dir, best_share

    lift_dir, lift_share = best_dir, 0.0
    for i, d in enumerate(dirs[:5]):
        if abs(d @ pull) > 0.7 or (i and perf_counter() > deadline):
            continue
        clear = np.ones(len(sample), dtype=bool)
        reach = min(np.ptp(sample @ d) + 1.0, 12.0)
        stride = grid.pitch * 0.8
        for step in np.arange(stride, reach + stride, stride):
            cells = grid.indices(sample + step * d)
            clear &= ~grid.sample(grid.words, cells)
            if np.mean(clear) < 0.71:
                break
            share = max(np.mean(clear & ~grid.sample(shadow, cells)) for shadow in pull_shadows)
            if share > lift_share:
                lift_dir, lift_share = d, float(share)
            if share >= 0.94:
                return 'lifter', lift_dir, lift_share
    if lift_share >= 0.71:
        return 'lifter', lift_dir, lift_share
    return 'none', dirs[0], 0.0


# ---------------------------------------------------------------------------------------------------------------
# The draft, and what is kept for the lump meshes.

_SHORT = ('USB-like side slot', 'side slot', 'side window', 'side hole', 'snap ledge', 'curved undercut', 'recess')
CELLS = OrderedDict()           # cells_key -> the fine grid and each lump's cells, for write_meshes in this process


def _short(feature):
    if not feature:
        return 'undercut'
    for word in _SHORT:
        if feature.startswith(word):
            return word
    return 'undercut'


def _rounds(part):
    """Holes, bosses and rounded ends, counted by kind, diameter and axis.

    Round faces on one axis line (a hole split in halves, say) are one feature: the angles their triangles
    cover around the axis are joined, in 5 degree steps. Nearly a whole turn is a hole or a boss; at least
    half a turn a rounded end (of a slot) or a partial bore; less (fillets, blends) is not named. All faces
    at once, so a part with hundreds of round faces costs a few milliseconds."""
    picked = [i for i, face in enumerate(part.faces)
              if face['kind'] == 'cylinder' and face['radius'] and face.get('arc', 0) >= 0.5]
    tri_ids = np.flatnonzero(np.isin(part.owners, picked))
    if not len(tri_ids):
        return {}
    picked = np.unique(part.owners[tri_ids])            # faces that have triangles
    axes = np.array([_axis(np.asarray(part.faces[i]['axis'], dtype=float)) for i in picked])
    points = np.array([np.asarray(part.faces[i]['point'], dtype=float) for i in picked]) - part.center
    start, span = _spans(part.tri[tri_ids], np.searchsorted(picked, part.owners[tri_ids]), axes, points)
    centres = (np.arange(72) + 0.5) * np.pi / 36
    covered = ((centres[None] - start[:, None]) % (2 * np.pi)) < span[:, None]
    inner = np.array([bool(part.faces[i]['inner']) for i in picked])
    across = np.array([round(2 * part.faces[i]['radius'], 1) for i in picked])
    origin = points - np.einsum('ij,ij->i', points, axes)[:, None] * axes
    key = np.column_stack((inner, across, np.round(axes, 2), np.round(origin, 1)))
    _, line = np.unique(key, axis=0, return_inverse=True)
    line = line.ravel()
    union = np.zeros((line.max() + 1, 72), dtype=bool)
    np.logical_or.at(union, line, covered)
    counts = {}
    for g in range(len(union)):
        member = int(np.argmax(line == g))
        arc = union[g].sum() * np.pi / 36
        if arc >= 5.5:
            kind = 'hole' if inner[member] else 'boss'
        elif arc >= 3.0:
            kind = 'rounded end' if inner[member] else 'rounded edge'
        else:
            continue                                    # fillets and small blends are not features worth a word
        k = (kind, float(across[member]), tuple(float(v) + 0.0 for v in np.round(axes[member], 2)))
        counts[k] = counts.get(k, 0) + 1
    return counts



def _describe(part, grid):
    """What the part is, from its faces and the measuring grid: size, how much of its box it fills, how its
    area splits between flat and round faces, its main axes, and its round holes and bosses."""
    area = sum(face['area'] for face in part.faces)
    flat = sum(face['area'] for face in part.faces if face['kind'] == 'plane')
    curved = sum(face['area'] for face in part.faces if face['kind'] in ('cylinder', 'cone', 'sphere', 'torus'))
    total = sum(a for _, a in part.axes) or 1.0
    axes = [dict(dir=[round(float(v), 4) + 0.0 for v in axis], share=round(float(a / total), 3))
            for axis, a in part.axes[:3] if a / total >= 0.01]
    counts = _rounds(part)
    order = {'hole': 0, 'boss': 1, 'rounded end': 2, 'rounded edge': 3}
    found = [dict(kind=k[0], across_mm=k[1], axis=[float(v) for v in k[2]], count=n) for k, n in counts.items()]
    found.sort(key=lambda r: (order[r['kind']], -r['across_mm']))
    solid = grid.solid_cells() * grid.pitch ** 3
    dimensions = part.high - part.low
    box = float(np.prod(dimensions))
    if box > 0 and (not 0 < solid <= box or dimensions.min() < 2 * grid.pitch):
        # Counting whole voxels can erase thin stock or claim more material than fits in the box.
        a, b, c = np.moveaxis(part.tri, 1, 0)
        mesh_volume = float(np.einsum('ij,ij->', a, np.cross(b, c)) / 6)
        solid = min(box, mesh_volume if mesh_volume > 0 else solid)
    return dict(size_mm=[round(float(v), 2) for v in dimensions],
                low=[round(float(v), 3) for v in part.low], high=[round(float(v), 3) for v in part.high],
                volume_mm3=round(solid, 1) if solid >= .1 else float(f'{solid:.3g}'),
                fill=round(solid / box, 3) if box > 0 else None,
                flat_share=round(flat / area, 3) if part.named and area else None,
                round_share=round(curved / area, 3) if part.named and area else None,
                axes=axes, rounds=found, faces=len(part.faces) if part.named else 0)


def _draft(part, pull, budget, start, read_time):
    deadline = start + max(0.0, budget)
    if pull is None:
        pulls = _rank(part, min(deadline, read_time + 0.23))
        chosen = np.asarray(pulls[0]['dir'])
    else:
        chosen = _unit(pull)
        pulls = [dict(dir=chosen.tolist(), note='Specified pull.')]
    rank_time = perf_counter()

    pitch = max(0.13, part.span / (235 if part.span > 90 else 130))
    grid = Grid(part, part.frame(chosen), pitch)
    components = list(_components(grid))
    lumps, kept = [], []
    projections = {}
    pull_shadows = (_prefix(grid.words), _prefix(grid.words, reverse=True)) if components else ()
    deadline = max(deadline, rank_time + 0.28)
    for cells in components:
        points = grid.points(cells)
        at = grid.points(_component_anchor(cells)) + part.center
        contacts, normals, weights = _near_faces(part, points, pitch, cells)
        feature, preferred = _feature(contacts, points, grid) if part.named else (None, None)
        kind, direction, frees = _moves(part, grid, points, contacts, normals, weights, preferred,
                                        projections, pull_shadows, deadline)
        decision = None if kind == 'none' else dict(kind=kind, at=at.tolist(), dir=direction.tolist())
        n = len(lumps) + 1
        low, high = cells.min(axis=0), cells.max(axis=0)
        size = (high - low + 1) * pitch
        middle = grid.points((low + high) / 2) + part.center
        lumps.append(dict(name=_short(feature), at=at.tolist(), mm3=len(cells) * pitch ** 3,     # n is its number (CONTRACT.md 2)
                          feature=feature,
                          action=dict(kind=kind, dir=direction.tolist(), frees=frees), as_decision=decision,
                          n=n, size_mm=[round(float(v), 2) for v in size],
                          box=dict(center=middle.tolist(), half=[float(v) / 2 for v in size])))
        kept.append(cells.astype(np.int32))
    pulls[0].update(caught_mm3=sum(lump['mm3'] for lump in lumps), lumps=len(lumps))
    lump_time = perf_counter()
    key = uuid4().hex
    CELLS[key] = dict(frame=grid.frame, origin=grid.origin, pitch=pitch, center=part.center, cells=kept)
    while len(CELLS) > 16:
        CELLS.popitem(last=False)
    description = _describe(part, grid)
    return dict(pull=chosen.tolist(), pulls=pulls, lumps=lumps, triangles=len(part.tri), approximate=True,
                seconds=dict(read=read_time - start, rank=rank_time - read_time,
                             lumps=lump_time - rank_time, total=perf_counter() - start),
                grid_mm=round(pitch, 4), frame=grid.frame.T.tolist(), part=description,
                named=part.named, cells_key=key)


def quick(step_path: str, solid: int = 0, pull=None, budget: float = 2.0) -> dict:
    """Return an approximate pull, caught components, and candidate side actions, read from the STEP file."""
    start = perf_counter()
    path = Path(step_path).resolve()
    stat = path.stat()
    part = _read(str(path), solid, stat.st_mtime_ns, stat.st_size)
    return _draft(part, pull, budget, start, perf_counter())


def from_triangles(tri, pull=None, budget: float = 2.0, faces=None) -> dict:
    """The same draft from triangles already read ((n, 3, 3) in mm, outward facing), without reading the STEP.

    `faces`: `engine.read`'s faces for these triangles (each with kind, point, axis, radius, first, count). With
    them the lumps are named as from the STEP. Without them the pull candidates come from the part's flat areas
    (triangles sharing a plane) and every lump is called "undercut <n>" with no feature words."""
    start = perf_counter()
    part = part_from_triangles(tri, faces)
    return _draft(part, pull, budget, start, perf_counter())
