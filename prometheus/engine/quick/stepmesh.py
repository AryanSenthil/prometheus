"""Tessellate a single STEP B-rep with plane, cylinder and sphere faces.

The caller can use a CAD reader for assemblies, other surfaces or unsupported trims.
All incident faces share sampled 3D edges, including at analytic surface seams.
"""

import re
from functools import lru_cache

import numpy as np


class UnsupportedStep(ValueError):
    pass


_ENTITY = re.compile(rb'^[^\S\r\n]*#(\d+)\s*=\s*([A-Z_][A-Z_0-9]*)\((.*?)\)\s*;', re.M | re.S)
_REFERENCE = re.compile(rb'#(\d+)')
_STRING = re.compile(rb"'(?:[^']|'')*'")
_MILLIMETRES = re.compile(rb'LENGTH_UNIT\s*\(\s*\)\s*NAMED_UNIT\s*\(\s*\*\s*\)\s*SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.\s*\)')


def _references(record):
    return [int(match) for match in _REFERENCE.findall(record)]


def _direct(record):
    if record.endswith(b'.T.'):
        return True
    if record.endswith(b'.F.'):
        return False
    raise UnsupportedStep('Expected an orientation in the B-rep.')


def _angle_step(radius):
    return min(0.34, 2 * np.arccos(max(-1.0, 1 - 0.055 / radius)))


def _spline(record, control):
    # A clamped, nonrational B-spline whose full domain is used as the edge.
    start = record.index(b'#')
    degree = int(record[:start].split(b',')[1])
    suffix = record[record.index(b')', start) + 1:]
    lists = re.findall(rb'\(([^()]*)\)', suffix)
    multiplicity = np.fromstring(lists[0].decode(), dtype=int, sep=',')
    values = np.fromstring(lists[1].decode(), sep=',')
    if multiplicity[0] != degree + 1 or multiplicity[-1] != degree + 1:
        raise UnsupportedStep('The spline edge is not clamped.')
    knots = np.repeat(values, multiplicity)
    if degree < 1 or len(knots) != len(control) + degree + 1 or np.any(np.diff(values) <= 0):
        raise UnsupportedStep('Invalid spline knots.')
    segments = max(16, 5 * len(values))
    t = np.linspace(values[0], values[-1], segments + 1)
    span = np.clip(np.searchsorted(knots, t, side='right') - 1, degree, len(control) - 1)
    work = control[span[:, None] - degree + np.arange(degree + 1)]
    for width in range(1, degree + 1):
        for j in range(degree, width - 1, -1):
            i = span - degree + j
            weight = (t - knots[i]) / (knots[i + degree - width + 1] - knots[i])
            work[:, j] = (1 - weight[:, None]) * work[:, j - 1] + weight[:, None] * work[:, j]
    return work[:, degree]


class _BRep:
    def __init__(self, data):
        if not _MILLIMETRES.search(data) or b'CONVERSION_BASED_UNIT' in data:
            raise UnsupportedStep('The B-rep does not use millimetres.')
        self.records = {int(key): (kind, _STRING.sub(b"''", record).strip())
                        for key, kind, record in _ENTITY.findall(data)}
        solids = [record for kind, record in self.records.values() if kind == b'MANIFOLD_SOLID_BREP']
        representations = [record for kind, record in self.records.values()
                           if kind == b'ADVANCED_BREP_SHAPE_REPRESENTATION']
        if (len(solids) != 1 or len(representations) != 1 or
                any(kind in (b'MAPPED_ITEM', b'CONTEXT_DEPENDENT_SHAPE_REPRESENTATION', b'BREP_WITH_VOIDS')
                    for kind, _ in self.records.values())):
            raise UnsupportedStep('Expected a single untransformed B-rep.')
        self.faces = self.refs(_references(solids[0])[0], b'CLOSED_SHELL')
        self.edges = {}
        self.edge_uses = {}
        self.vectors = {}
        self.frames = {}

    def refs(self, key, expected):
        kind, record = self.records[key]
        if kind != expected:
            raise UnsupportedStep(f'Expected {expected.decode()} in the B-rep.')
        return _references(record)

    def vector(self, key):
        if key not in self.vectors:
            kind, record = self.records[key]
            if kind not in (b'CARTESIAN_POINT', b'DIRECTION'):
                raise UnsupportedStep('Expected a point or direction.')
            values = np.fromstring(record[record.index(b'(') + 1:-1].decode(), sep=',')
            if values.shape != (3,):
                raise UnsupportedStep('Expected a 3D coordinate.')
            self.vectors[key] = values
        return self.vectors[key]

    def frame(self, key):
        if key not in self.frames:
            location, normal, reference = self.refs(key, b'AXIS2_PLACEMENT_3D')
            z = self.vector(normal)
            z = z / np.linalg.norm(z)
            x = self.vector(reference)
            y = np.cross(z, x)
            y /= np.linalg.norm(y)
            self.frames[key] = self.vector(location), np.stack((np.cross(y, z), y, z))
        return self.frames[key]

    def edge(self, key):
        if key in self.edges:
            return self.edges[key]
        first, last, geometry = self.refs(key, b'EDGE_CURVE')
        a = self.vector(self.refs(first, b'VERTEX_POINT')[0])
        b = self.vector(self.refs(last, b'VERTEX_POINT')[0])
        forward = _direct(self.records[key][1])
        kind, record = self.records[geometry]
        if kind in (b'SURFACE_CURVE', b'SEAM_CURVE'):
            kind, record = self.records[_references(record)[0]]
        if kind == b'LINE':
            points = np.stack((a, b))
        elif kind == b'CIRCLE':
            center, xyz = self.frame(_references(record)[0])
            radius = float(record.rsplit(b',', 1)[1])
            xy = (np.stack((a, b)) - center) @ xyz[:2].T
            low, high = np.arctan2(xy[:, 1], xy[:, 0])
            turn = (high - low) % (2 * np.pi) if forward else -((low - high) % (2 * np.pi))
            if np.linalg.norm(a - b) < 1e-7:
                turn = 2 * np.pi if forward else -2 * np.pi
            ts = np.linspace(low, low + turn, max(1, int(np.ceil(abs(turn) / _angle_step(radius)))) + 1)
            points = center + radius * (np.outer(np.cos(ts), xyz[0]) + np.outer(np.sin(ts), xyz[1]))
            points[[0, -1]] = a, b
        elif kind == b'B_SPLINE_CURVE_WITH_KNOTS':
            points = _spline(record, np.array([self.vector(i) for i in _references(record)]))
            if not forward:
                points = points[::-1]
            if np.max(np.linalg.norm(points[[0, -1]] - (a, b), axis=1)) > 1e-5:
                raise UnsupportedStep('A spline edge has trimmed endpoints.')
            points[[0, -1]] = a, b
        else:
            raise UnsupportedStep(f'Unsupported edge geometry {kind.decode()}.')
        self.edges[key] = points
        return points

    def loop(self, bound):
        kind, record = self.records[bound]
        if kind not in (b'FACE_BOUND', b'FACE_OUTER_BOUND'):
            raise UnsupportedStep('Expected a face boundary.')
        oriented = self.refs(_references(record)[0], b'EDGE_LOOP')
        edges = []
        for orientation in oriented:
            key, = self.refs(orientation, b'ORIENTED_EDGE')
            self.edge_uses[key] = self.edge_uses.get(key, 0) + 1
            edge = self.edge(key)
            edges.append(edge if _direct(self.records[orientation][1]) else edge[::-1])
        for i, edge in enumerate(edges):
            if np.max(np.abs(edges[i - 1][-1] - edge[0])) > 1e-5:
                raise UnsupportedStep('A face boundary is open.')
        return np.concatenate([edge[:-1] for edge in edges])


def _plane(loops, center, xyz):
    from manifold3d import triangulate

    uv = [(loop - center) @ xyz[:2].T for loop in loops]
    areas = [np.sum(p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1)) for p in uv]
    outer = int(np.argmax(np.abs(areas)))
    for i, a in enumerate(areas):
        if (a > 0) != (i == outer):
            uv[i], loops[i] = uv[i][::-1].copy(), loops[i][::-1]
    order = [outer] + [i for i in range(len(loops)) if i != outer]
    index = triangulate([uv[i] for i in order], epsilon=1e-7)
    return np.concatenate([loops[i] for i in order])[index]


def _cylinder(loops, center, xyz, radius):
    edges, param = [], []
    for loop in loops:
        local = (loop - center) @ xyz.T
        angle = np.arctan2(local[:, 1], local[:, 0])
        unwrapped = np.unwrap(np.r_[angle, angle[0]])
        if abs(unwrapped[-1] - unwrapped[0]) > 1e-5:
            raise UnsupportedStep('A cylindrical trim does not close in its parameter space.')
        edges.append(np.stack((loop, np.roll(loop, -1, axis=0)), axis=1))
        param.append(np.column_stack((unwrapped[:-1], local[:, 2])))
    bounds = np.array([[min(p[:, 0]), max(p[:, 0])] for p in param])
    outer = int(np.argmax(np.ptp(bounds, axis=1)))
    for i, p in enumerate(param):
        shift = np.rint((bounds[outer].mean() - bounds[i].mean()) / (2 * np.pi))
        p[:, 0] += 2 * np.pi * shift
    uv = np.concatenate([np.stack((p, np.roll(p, -1, axis=0)), axis=1) for p in param])
    xyz_edges = np.concatenate(edges)
    cuts = np.unique(np.round(uv[:, :, 0], 10))
    extra = np.linspace(cuts[0], cuts[-1], max(2, int(np.ceil(np.ptp(cuts) / _angle_step(radius))) + 1))
    cuts = np.unique(np.r_[cuts, np.round(extra, 10)])
    mid = (cuts[1:] + cuts[:-1]) / 2
    lo, hi = np.sort(uv[:, :, 0], axis=1).T
    strips, edge = np.nonzero((mid[:, None] > lo + 1e-10) & (mid[:, None] < hi - 1e-10))
    if not len(edge) or np.any(np.bincount(strips) % 2):
        raise UnsupportedStep('A cylindrical trim has unpaired crossings.')
    start, end = uv[edge, 0], uv[edge, 1]
    du = end[:, 0] - start[:, 0]
    fraction = (mid[strips] - start[:, 0]) / du
    height = start[:, 1] + fraction * (end[:, 1] - start[:, 1])
    order = np.lexsort((height, strips))
    edge, strips, du = edge[order], strips[order], du[order]
    start = start[order]
    segments = xyz_edges[edge]
    delta = segments[:, 1] - segments[:, 0]
    left = segments[:, 0] + delta * ((cuts[strips] - start[:, 0]) / du)[:, None]
    right = segments[:, 0] + delta * ((cuts[strips + 1] - start[:, 0]) / du)[:, None]
    return np.concatenate((np.stack((left[::2], right[::2], right[1::2]), axis=1),
                           np.stack((left[::2], right[1::2], left[1::2]), axis=1)))


@lru_cache(maxsize=8)
def _subdivision(count):
    weights = []
    for i in range(count):
        for j in range(count - i):
            weights.append(((i, j), (i + 1, j), (i, j + 1)))
            if i + j + 1 < count:
                weights.append(((i + 1, j), (i + 1, j + 1), (i, j + 1)))
    uv = np.asarray(weights) / count
    return np.concatenate((1 - uv.sum(axis=2, keepdims=True), uv), axis=2)


def _sphere(loops, center, radius):
    from manifold3d import triangulate

    if len(loops) != 1:
        raise UnsupportedStep('A spherical trim has multiple loops.')
    points = loops[0]
    radial = (points - center) / radius
    pole = radial.mean(axis=0)
    pole /= np.linalg.norm(pole)
    if np.min(radial @ pole) < 0.2:
        raise UnsupportedStep('The spherical patch is too wide for one chart.')
    x = np.cross(np.eye(3)[np.argmin(np.abs(pole))], pole)
    x /= np.linalg.norm(x)
    chart = radial / (radial @ pole)[:, None]
    uv = chart @ np.column_stack((x, np.cross(pole, x)))
    if np.cross(radial, np.roll(radial, -1, axis=0)).sum(axis=0) @ pole < 0:
        uv, chart, points = uv[::-1].copy(), chart[::-1], points[::-1]
    index = triangulate([uv], epsilon=1e-8)
    levels = max(2, int(np.ceil(1.5 * np.arccos(np.min(radial @ pole)) / _angle_step(radius))))
    weights = _subdivision(levels)
    direction = np.einsum('svi,tij->tsvj', weights, chart[index])
    vertices = center + radius * direction / np.linalg.norm(direction, axis=3, keepdims=True)
    pairs = (index[:, [1, 2, 0]] - index[:, [2, 0, 1]]) % len(points)
    boundary = (pairs == 1) | (pairs == len(points) - 1)
    on_boundary = np.any((weights[None] < 1e-9) & boundary[:, None, None], axis=3)
    linear = np.einsum('svi,tij->tsvj', weights, points[index])
    vertices[on_boundary] = linear[on_boundary]
    return vertices.reshape(-1, 3, 3)


def mesh_step(path):
    """Return triangles, face indices and analytic face metadata for a supported B-rep."""
    with open(path, 'rb') as stream:
        shell = _BRep(stream.read())
    triangles, owners, faces = [], [], []
    for face in shell.faces:
        refs = shell.refs(face, b'ADVANCED_FACE')
        kind, record = shell.records[refs[-1]]
        center, xyz = shell.frame(_references(record)[0])
        loops = [shell.loop(i) for i in refs[:-1]]
        forward = _direct(shell.records[face][1])
        radius = None
        if kind == b'PLANE':
            tri = _plane(loops, center, xyz)
            category = 'plane'
        elif kind == b'CYLINDRICAL_SURFACE':
            radius = float(record.rsplit(b',', 1)[1])
            tri = _cylinder(loops, center, xyz, radius)
            category = 'cylinder'
        elif kind == b'SPHERICAL_SURFACE':
            radius = float(record.rsplit(b',', 1)[1])
            tri = _sphere(loops, center, radius)
            category = 'sphere'
        else:
            raise UnsupportedStep(f'Unsupported face geometry {kind.decode()}.')
        if not forward:
            tri = tri[:, [0, 2, 1]]
        area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
        clean = area > 1e-10
        if not np.any(clean):
            raise UnsupportedStep('A face did not produce any triangles.')
        triangles.append(tri[clean])
        owners.append(np.full(np.count_nonzero(clean), len(faces), dtype=np.int32))
        axis = (xyz[2] if forward or category != 'plane' else -xyz[2]) if category != 'sphere' else None
        arc = 0.0
        if category == 'cylinder':
            u, v = ((loops[0] - center) @ xyz[:2].T).T
            arc = np.ptp(np.unwrap(np.arctan2(v, u)))
        faces.append(dict(kind=category, area=area.sum(), axis=axis, radius=radius,
                          point=center, inner=not forward, arc=arc))
    if any(uses != 2 for uses in shell.edge_uses.values()):
        raise UnsupportedStep('Each edge of a closed, manifold shell must have two uses.')
    return np.concatenate(triangles), np.concatenate(owners), faces
