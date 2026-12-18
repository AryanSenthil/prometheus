"""Shared solid helpers for the judge. Millimetres, world coordinates, closed triangle meshes."""
import struct

import manifold3d as m
import numpy as np

TAU = 0.005  # mm. Anything thinner than this is dust and is ignored.


def read_stl(path):
    """Binary STL -> (n, 3, 3) float64 triangles."""
    raw = open(path, 'rb').read()
    count = struct.unpack_from('<I', raw, 80)[0]
    if len(raw) != 84 + 50 * count:
        raise ValueError(f'{path}: not a binary STL')
    rec = np.frombuffer(raw, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]), offset=84, count=count)
    return rec['v'].astype(np.float64)


def write_stl(path, solid):
    """Write a Manifold as binary STL."""
    V, T = arrays(solid)
    tri = V[T].astype('<f4')
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]).astype(np.float64)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    rec = np.zeros(len(tri), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    rec['n'], rec['v'] = n, tri
    with open(path, 'wb') as f:
        f.write(b'prometheus'.ljust(80, b'\0') + struct.pack('<I', len(rec)) + rec.tobytes())


def from_triangles(tri):
    """(n, 3, 3) triangles -> Manifold. Vertices with identical coordinates are joined."""
    verts, inverse = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    T = inverse.reshape(-1, 3)
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    mesh = m.Mesh64(vert_properties=np.ascontiguousarray(verts, dtype=np.float64),
                    tri_verts=np.ascontiguousarray(T, dtype=np.uint64))
    return m.Manifold(mesh)


def load(path):
    """Read a closed mesh. Raises ValueError if it is not a valid closed solid."""
    solid = from_triangles(read_stl(path))
    if solid.status() != m.Error.NoError:
        raise ValueError(f'{path}: not a closed solid ({solid.status()})')
    if solid.is_empty() or solid.volume() <= 0:
        raise ValueError(f'{path}: empty or inside-out solid')
    return solid


def arrays(solid):
    mesh = solid.to_mesh64()
    return np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts).astype(np.int64)


def thickness(solid):
    """Rough thickness in mm: 2 * volume / surface. Exact for a thin plate."""
    area = solid.surface_area()
    return 2 * abs(solid.volume()) / area if area > 0 else 0.0


def clean(solid):
    """Drop dust: connected lumps (and hollows) thinner than TAU."""
    if solid.is_empty():
        return solid
    keep = [c for c in solid.decompose() if thickness(c) >= TAU]
    if not keep:
        return m.Manifold()
    return keep[0] if len(keep) == 1 else m.Manifold.batch_boolean(keep, m.OpType.Add)


def sweep(solid, direction, length):
    """Everything `solid` passes through when it slides `length` mm along `direction`.

    Exact for the triangle mesh: the solid plus a prism in front of every triangle that faces the motion.
    """
    e = np.asarray(direction, dtype=np.float64)
    e = e / np.linalg.norm(e)
    V, T = arrays(solid)
    P = V[T]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(n, axis=1)
    front = (n @ e) > 1e-9 * np.maximum(size, 1e-300)
    prisms = [m.Manifold.hull_points(np.concatenate([p, p + e * length])) for p in P[front]]
    prisms = [p for p in prisms if not p.is_empty()]
    return m.Manifold.batch_boolean([solid] + prisms, m.OpType.Add)


def bite(swept, obstacle):
    """How badly a swept solid digs into an obstacle: (deepest thickness in mm, volume in mm3)."""
    hit = swept ^ obstacle
    if hit.is_empty():
        return 0.0, 0.0
    lumps = [c for c in hit.decompose() if c.volume() > 0]
    return max((thickness(c) for c in lumps), default=0.0), float(sum(c.volume() for c in lumps))
