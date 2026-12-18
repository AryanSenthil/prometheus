"""Sweep triangle meshes by joining adjacent forward triangles into single prisms."""
import manifold3d as m
import numpy as np
from solids import arrays


def sweep_patches(solid, direction, length):
    d = np.asarray(direction) / np.linalg.norm(direction)
    v, t = arrays(solid)
    p = v[t]
    normals = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    areas = normals @ d
    front = areas > 1e-9 * np.linalg.norm(normals, axis=1)
    t, areas = t[front], areas[front]
    # Shared edges join adjacent forward faces. Each patch needs side walls
    # only on its boundary, however many triangles cover its interior.
    parent = list(range(len(t)))
    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    edges = {}
    for i, (a, b, c) in enumerate(t.tolist()):
        for u, w in ((a, b), (b, c), (c, a)):
            neighbor = edges.pop((w, u), None)
            if neighbor is None:
                edges[u, w] = i
            else:
                parent[root(i)] = root(neighbor)
    groups, boundaries = {}, {}
    for i in range(len(t)):
        groups.setdefault(root(i), []).append(i)
    for edge, i in edges.items():
        boundaries.setdefault(root(i), []).append(edge)

    u = np.cross(np.eye(3)[np.argmin(np.abs(d))], d)
    u /= np.linalg.norm(u)
    xy = np.column_stack((v @ u, v @ np.cross(d, u)))
    n = len(v)
    verts = np.vstack((v, v + length * d))
    pieces = [solid]
    for k, ids in groups.items():
        faces = t[ids]
        if len(ids) > 1:
            # If the patch folds over itself in projection, separate prisms
            # must be unioned in 3-D at their actual heights.
            area = areas[ids].sum() / 2
            footprint = m.CrossSection(list(xy[faces])).area()
            if abs(area - footprint) < 1e-8 * max(1., area):
                a, b = np.asarray(boundaries[k]).T
                shell = np.vstack((faces[:, ::-1], faces + n,
                                   np.column_stack((a, b, b+n)), np.column_stack((a, b+n, a+n))))
                prism = m.Manifold(m.Mesh64(verts, np.ascontiguousarray(shell, dtype=np.uint64)))
                if prism.status() == m.Error.NoError:
                    pieces.append(prism)
                    continue
        for face in faces:
            prism = m.Manifold.hull_points(verts[np.r_[face, face+n]])
            if not prism.is_empty():
                pieces.append(prism)
    return m.Manifold.batch_boolean(pieces, m.OpType.Add).as_original().simplify(1e-7)
