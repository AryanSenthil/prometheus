"""Faces of the part, and a slider the engineer chooses for some of them.

A chosen slider is not freed from caught steel: the engineer points at faces of the part (the outer wall of a
box, say) and a direction, and the slider is the steel in front of those faces, out to the face of the block,
taken from the cavity and the core. Everything here works in the pull frame, like geometry.py.
"""
import manifold3d as m
import numpy as np

from .geometry import faces_of, frame, turned


class FaceMap:
    """Which STEP face every triangle of the part belongs to. Shared by every copy of one part's mold.

    Triangles from read() come with their faces. Triangles from anywhere else get flat faces instead: triangles
    joined through edges into one plane (a curved face then becomes many small faces)."""

    def __init__(self, tri):
        self.T = np.asarray(tri, float)                      # pull frame, the order read() gave
        n = np.cross(self.T[:, 1] - self.T[:, 0], self.T[:, 2] - self.T[:, 0])
        size = np.linalg.norm(n, axis=1)
        self.area = size / 2
        self.n = n / np.maximum(size, 1e-300)[:, None]
        self.off = np.einsum('ij,ij->i', self.n, self.T[:, 0])
        self.lo, self.hi = self.T.min(1), self.T.max(1)
        self.labels = None
        self.meta = []
        self.from_read = False

    def give(self, faces):
        """faces: (label per triangle, read()'s face list with kind, point, axis, radius), or None."""
        if faces is not None and not self.from_read and len(faces[0]) == len(self.T):
            self.labels = np.asarray(faces[0], np.int64)
            self.meta = list(faces[1])
            self.from_read = True

    def ready(self):
        if self.labels is None:
            self.labels = flat_faces(self.T, self.n, self.off)
        return self.labels

    @property
    def count(self):
        return int(self.ready().max()) + 1 if len(self.T) else 0

    def face_area(self):
        return np.bincount(np.maximum(self.ready(), 0), self.area * (self.ready() >= 0), self.count)

    def nearest(self, p, within=0.5):
        """The face nearest point p (pull frame), if it lies within `within` mm."""
        d = point_triangle_distance(np.asarray(p, float), self.T)
        d[self.ready() < 0] = np.inf
        i = int(np.argmin(d)) if len(d) else -1
        return int(self.labels[i]) if i >= 0 and d[i] <= within else None

    def centre(self, face):
        sel = self.ready() == face
        c = self.T[sel].mean(1)
        a = self.area[sel]
        mid = (c * a[:, None]).sum(0) / max(a.sum(), 1e-300)
        return c[int(np.argmin(np.linalg.norm(c - mid, axis=1)))]


def flat_faces(T, n, off):
    """Labels for triangles grouped into flat faces: connected through shared edges and lying in one plane."""
    k = len(T)
    if not k:
        return np.zeros(0, np.int64)
    V, inv = np.unique(np.round(T.reshape(-1, 3), 7), axis=0, return_inverse=True)
    F = inv.reshape(-1, 3)
    a, b = F.ravel(), np.roll(F, -1, axis=1).ravel()
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    key = lo * len(V) + hi
    order = np.argsort(key, kind='stable')
    same = key[order][1:] == key[order][:-1]
    t1, t2 = order[:-1][same] // 3, order[1:][same] // 3
    flat = (np.einsum('ij,ij->i', n[t1], n[t2]) > 1 - 1e-9) & (np.abs(off[t1] - off[t2]) < 1e-6)
    parent = np.arange(k)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, j in zip(t1[flat].tolist(), t2[flat].tolist()):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)
    roots = np.array([find(i) for i in range(k)])
    return np.unique(roots, return_inverse=True)[1].ravel().astype(np.int64)


def point_triangle_distance(p, T):
    """Distance from point p to each triangle in T (n, 3, 3)."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    n = np.cross(ab, ac)
    nn = np.einsum('ij,ij->i', n, n)
    # projection onto the plane, and its barycentric coordinates
    t = np.einsum('ij,ij->i', ap, n) / np.maximum(nn, 1e-300)
    q = p - n * t[:, None]
    v0, v1, v2 = ab, ac, q - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-300)
    v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    inside = (nn > 0) & (v >= 0) & (w >= 0) & (v + w <= 1)
    best = np.where(inside, np.linalg.norm(p - q, axis=1), np.inf)

    def segment(x, y):
        d = y - x
        s = np.clip(np.einsum('ij,ij->i', p - x, d) / np.maximum((d * d).sum(1), 1e-300), 0, 1)
        return np.linalg.norm(p - (x + d * s[:, None]), axis=1)
    return np.minimum.reduce([best, segment(a, b), segment(b, c), segment(c, a)])


def contact(body, fm, chunk=1024, toward=None):
    """Area of each face of the part that `body` rests against (the face it forms), as an array per face.
    With `toward`, only the part's triangles that face that way count."""
    labels = fm.ready()
    out = np.zeros(max(fm.count, 1))
    if body.is_empty() or not len(fm.T):
        return out
    P, n, a = faces_of(body)
    c = P.mean(1)
    lo, hi = P.reshape(-1, 3).min(0) - 1e-3, P.reshape(-1, 3).max(0) + 1e-3
    near = np.all(fm.hi >= lo, 1) & np.all(fm.lo <= hi, 1) & (labels >= 0)
    if toward is not None:
        near &= fm.n @ np.asarray(toward, float) > 1e-6
    near = np.nonzero(near)[0]
    if not len(near):
        return out
    Q, qn, qo, ql = fm.T[near], fm.n[near], fm.off[near], labels[near]
    for s in range(0, len(P), chunk):
        cn, cc, ca = n[s:s + chunk], c[s:s + chunk], a[s:s + chunk]
        pair = ((cn @ qn.T) < -0.99999) & (np.abs(cc @ qn.T - qo[None, :]) < 1e-4)
        i, j = np.nonzero(pair)
        if not len(i):
            continue
        v0, v1, v2 = Q[j, 1] - Q[j, 0], Q[j, 2] - Q[j, 0], cc[i] - Q[j, 0]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-300)
        v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        inside = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
        i, j = i[inside], j[inside]
        i, first = np.unique(i, return_index=True)
        np.add.at(out, ql[j[first]], ca[i])
    return out


def column(T, e, top):
    """The prism over the outline of triangles T (all facing e) seen along e, holes in it filled, from the
    lowest point of T along e up to `top` along e."""
    R = frame(e)
    Q = T @ R.T
    cs = m.CrossSection([q[:, :2] for q in Q])
    outer = [c for c in cs.to_polygons() if _signed(c) > 0]
    if not outer:
        return m.Manifold()
    filled = m.CrossSection(outer)
    h0 = float(Q[:, :, 2].min())
    if top <= h0:
        return m.Manifold()
    return turned(filled.extrude(top - h0).translate((0, 0, h0)), R.T)


def _signed(c):
    c = np.asarray(c, float)
    x, y = c[:, 0], c[:, 1]
    return 0.5 * float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum())
