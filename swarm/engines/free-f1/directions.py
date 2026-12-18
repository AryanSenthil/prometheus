"""Which way can a lump of steel move? Answered from the faces it touches, with no rays and no trial sweeps.

A lump resting against part faces with outward normals n can only start to move along d if n.d >= 0 for every
face it touches: it may slide along a face or leave it, never push into it. On the sphere of directions each
face rules out one half. The corners of what is left are cross products of pairs of normals, so the exact
candidates, at any angle, come straight from the geometry: the axis of a bore is n1 x n2 for any two of its facets.
"""
import numpy as np

EPS = 2e-4          # a face blocks a direction when n.d is below -EPS (about 0.01 degrees)
MOST = 40           # how many of the biggest face directions take part in pairing


def _unit(v):
    size = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(size, 1e-300)


def polish(d, n, a):
    """Move d exactly onto the faces it slides along (those with n.d close to 0)."""
    along = np.abs(n @ d) < 5e-3
    if along.sum() < 2:
        return d
    M = (n[along] * a[along, None]).T @ n[along]
    value, vector = np.linalg.eigh(M)
    free = vector[:, value < 1e-7 * value.sum()]
    if free.shape[1] == 0:
        return d
    better = free @ (free.T @ d)
    return _unit(better) if np.linalg.norm(better) > 0.9 else d


def _pool(n, a, extra=()):
    """Every direction worth scoring: the face normals, their cross products, their sum, and the extras."""
    key, inverse = np.unique(np.round(n, 3), axis=0, return_inverse=True)
    inverse = inverse.ravel()
    weight = np.bincount(inverse, weights=a)
    mean = np.zeros((len(key), 3))
    np.add.at(mean, inverse, n * a[:, None])
    mean = _unit(mean)
    A = mean[np.argsort(-weight)[:MOST]]
    X = np.cross(A[:, None, :], A[None, :, :]).reshape(-1, 3)
    size = np.linalg.norm(X, axis=1)
    X = X[size > 0.05] / size[size > 0.05, None]
    total = (n * a[:, None]).sum(0)
    pool = [X, A, np.asarray(extra, float).reshape(-1, 3)]
    if np.linalg.norm(total) > 1e-6 * a.sum():
        pool.append(_unit(total)[None])
    D = _unit(np.concatenate(pool))
    return D[np.unique(np.round(D, 3), axis=0, return_index=True)[1]]      # one of each; polish() sharpens it later


def candidates(n, a, extra=()):
    """Directions worth trying for a lump touching faces with unit normals n (k, 3) and areas a (k,).

    Returns (directions, blocked area, draft), best first: least blocked area, then the most area moving
    clearly away from its face.
    """
    if not len(n):
        return np.zeros((0, 3)), np.zeros(0), np.zeros(0)
    D = _pool(n, a, extra)

    def score(D):
        dots = D @ n.T
        return ((dots < -EPS) * a).sum(1), (np.maximum(dots, 0) * a).sum(1)
    blocked, draft = score(D)
    limit = 2e-3 * a.sum()
    open_ = blocked <= limit
    if open_.sum() > 1:
        # the middle of the open directions is the gentlest one: it leaves every face it can
        middle = (D[open_] * (draft[open_, None] + 1e-9)).sum(0)
        if np.linalg.norm(middle) > 1e-6:
            D = np.concatenate([_unit(middle)[None], D])
            blocked, draft = score(D)
    step = np.round(blocked / max(limit, 1e-12))
    D = D[np.lexsort((-draft, step))[:60]]
    D = np.array([polish(d, n, a) for d in D])
    blocked, draft = score(D)
    step = np.round(blocked / max(limit, 1e-12))
    order = np.lexsort((-draft, step))
    D, blocked, draft = D[order], blocked[order], draft[order]
    keep = []
    for i in range(len(D)):
        if all(D[i] @ D[j] < 1 - 1e-7 for j in keep):
            keep.append(i)
        if len(keep) >= 24:
            break
    return D[keep], blocked[keep], draft[keep]


def spread(n, a, tried, extra=(), most=4, apart=0.94):
    """Open directions well away from the ones already tried, furthest first.

    The best directions all sit near the middle of what the touched faces allow. When those run into
    something further on, the edges of the allowed region are the other honest things to try: there the
    lump slides along its faces instead of leaving them (a plug along its bore, a key along its slot).
    """
    if not len(n):
        return np.zeros((0, 3))
    D = _pool(n, a, extra)
    limit = 2e-3 * a.sum()
    D = D[((D @ n.T < -EPS) * a).sum(1) <= limit]
    chosen, out = [np.asarray(t, float) for t in tried], []
    while len(D) and len(out) < most:
        nearest = np.max(D @ np.array(chosen).T, axis=1) if chosen else np.full(len(D), -1.0)
        i = int(np.argmin(nearest))
        if nearest[i] > apart:
            break
        d = polish(D[i], n, a)
        chosen.append(D[i])
        if ((d @ n.T < -EPS) * a).sum() <= limit:
            out.append(d)
            chosen.append(d)
    return np.array(out).reshape(-1, 3)
