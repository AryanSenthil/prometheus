"""Sweep a solid along a direction by building whole 'sheets' of prisms at once instead of one prism per triangle."""
import manifold3d as m
import numpy as np

SMOOTH = 0.8   # cosine of the sharpest bend a sheet may contain
GRAZE = 1e-6   # a face this close to parallel to the motion (0.2 arc seconds) is treated as parallel to it.
#                Turned parts have hundreds of walls 1e-9 to 1e-7 off parallel from rounding alone; sweeping those
#                leaves skins of steel with no thickness on the pieces. Ignoring them moves a surface by at most
#                GRAZE x the length of the sweep, under 0.001 mm.


def arrays(solid):
    mesh = solid.to_mesh64()
    return np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts).astype(np.int64)


def _connected(n, a, b):
    """Connected components of a graph with n nodes and edges a[i]-b[i]: (count, label per node)."""
    lab = np.arange(n)
    while True:
        la, lb = lab[a], lab[b]
        if np.array_equal(la, lb):
            break
        low = np.minimum(la, lb)
        np.minimum.at(lab, la, low)     # hang each root under the smallest root it touches
        np.minimum.at(lab, lb, low)
        while True:                     # then point every node straight at its root
            up = lab[lab]
            if np.array_equal(up, lab):
                break
            lab = up
    roots, label = np.unique(lab, return_inverse=True)
    return len(roots), label.ravel()


def shells(solid):
    """The connected shells of a solid's mesh, as (volume, surface area, build) per shell, where build() makes
    that shell into a solid. The same split as Manifold.decompose() (hollows come out as shells of negative
    volume), but measured from the triangles first, so only the shells that are kept are ever built.
    decompose() itself took over a second on meshes of a few thousand triangles."""
    V, T = arrays(solid)
    if not len(T):
        return []
    count, label = _connected(len(V), np.concatenate([T[:, 0], T[:, 1]]), np.concatenate([T[:, 1], T[:, 2]]))
    if count == 1:
        return [(solid.volume(), solid.surface_area(), lambda: solid)]
    owner = label[T[:, 0]]
    P = V[T] - V.mean(0)        # measured about the middle, so small shells far from the origin keep their digits
    cross = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.bincount(owner, np.linalg.norm(cross, axis=1) / 2, count)
    volume = np.bincount(owner, np.einsum('ij,ij->i', P[:, 0], np.cross(P[:, 1], P[:, 2])) / 6, count)

    def builder(j):
        def build():
            ids, inv = np.unique(T[owner == j], return_inverse=True)
            return m.Manifold(m.Mesh64(vert_properties=np.ascontiguousarray(V[ids]),
                                       tri_verts=np.ascontiguousarray(inv.reshape(-1, 3), dtype=np.uint64)))
        return build
    return [(float(volume[j]), float(area[j]), builder(j)) for j in range(count) if (owner == j).any()]


def _groups(F, nv, unit):
    """Split triangles into smooth groups: joined through shared edges whose two sides face nearly the same way.

    Returns (labels, open half-edges per triangle). A smooth group that faces the motion cannot easily hide
    part of itself behind another part of itself, which is what makes it safe to sweep as one solid.
    """
    k = len(F)
    a = F.ravel()                                    # half-edge i*3+j goes F[i,j] -> F[i,(j+1)%3]
    b = np.roll(F, -1, axis=1).ravel()
    key, rev = a * nv + b, b * nv + a
    order = np.argsort(key)
    pos = np.searchsorted(key[order], rev)
    pos[pos >= len(key)] = 0
    twin = order[pos]
    paired = key[twin] == rev
    paired &= np.einsum('ij,ij->i', unit[np.arange(3 * k) // 3], unit[twin // 3]) > SMOOTH
    parent = list(range(k))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    he = np.nonzero(paired)[0]
    for i, j in zip((he // 3).tolist(), (twin[he] // 3).tolist()):
        if i < j:
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri
    labels = np.array([find(i) for i in range(k)])
    return labels, ~paired.reshape(k, 3)


def sweep(solid, direction, length, check=True):
    """Everything `solid` passes through when it slides `length` mm along `direction` (exact for the mesh)."""
    e = np.asarray(direction, dtype=np.float64)
    e = e / np.linalg.norm(e)
    V, T = arrays(solid)
    P = V[T]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    size = np.linalg.norm(n, axis=1)
    flux = n @ e
    front = flux > GRAZE * np.maximum(size, 1e-300)
    F = T[front]
    if not len(F):
        return solid
    labels, open_edge = _groups(F, len(V), n[front] / np.maximum(size[front], 1e-300)[:, None])
    out = [solid]
    shift = e * length
    for lab in np.unique(labels):
        sel = labels == lab
        Fc, oc = F[sel], open_edge[sel]
        ids, inv = np.unique(Fc, return_inverse=True)
        Fl = inv.reshape(-1, 3)
        k = len(ids)
        ti, tj = np.nonzero(oc)
        a, b = Fl[ti, tj], Fl[ti, (tj + 1) % 3]
        tris = np.concatenate([Fl[:, ::-1], Fl + k, np.stack([a, b, b + k], 1), np.stack([a, b + k, a + k], 1)])
        verts = np.concatenate([V[ids], V[ids] + shift])
        sheet = m.Manifold(m.Mesh64(vert_properties=np.ascontiguousarray(verts), tri_verts=np.ascontiguousarray(tris, dtype=np.uint64)))
        good = sheet.status() == m.Error.NoError
        if good and check:
            # the sheet must not fold over itself when seen along the motion: its volume must equal shadow * length
            want = 0.5 * float(flux[front][sel].sum()) * length
            good = abs(sheet.volume() - want) <= 1e-9 * abs(want) and _flat(sheet, e, want / length)
        if good:
            out.append(sheet)
        else:
            out += [h for h in (m.Manifold.hull_points(np.concatenate([p, p + shift])) for p in P[front][sel]) if not h.is_empty()]
    return m.Manifold.batch_boolean(out, m.OpType.Add)


def _flat(sheet, e, shadow):
    """True if the sheet's shadow along e has the area its triangles add up to (so no two of them overlap)."""
    a = np.eye(3)[np.argmin(np.abs(e))]
    u = np.cross(a, e)
    u /= np.linalg.norm(u)
    R = np.stack([u, np.cross(e, u), e])
    seen = sheet.transform(np.hstack([R, np.zeros((3, 1))])).project().area()
    return abs(seen - shadow) <= 1e-6 * max(shadow, 1e-9)
