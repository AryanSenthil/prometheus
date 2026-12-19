"""What one slider or lifter would free of one draft lump: the `try` tool's answer for a move. Approximate, from a voxel
grid of the part; nothing here is proved and nothing is recorded.

The quick mold (`prometheus.engine.quick`) answers a pull; this answers one move for one lump. It is self-contained
(numpy and scipy.ndimage) so it does not lean on the quick mold's private functions. The method is the one Codex
Sol's quick mold uses: occupancy columns along an axis from the part's triangles, caught steel as air with part both
below and above it along the pull, and a move judged by whether each cell of the lump has part ahead of it.
"""
import numpy as np


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


class Voxels:
    """Which cells of a grid aligned with `axis` (its third index runs along the axis) are inside the part."""

    def __init__(self, tri, axis, pitch):
        z = _unit(axis)
        x = np.cross(z, np.eye(3)[int(np.argmin(np.abs(z)))])
        x /= np.linalg.norm(x)
        self.frame = np.column_stack((x, np.cross(z, x), z))         # world point @ frame -> local
        self.pitch = float(pitch)
        t = np.asarray(tri, dtype=float).reshape(-1, 3, 3) @ self.frame
        lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
        self.origin = lo - self.pitch * np.array([1.6618034, 1.7171573, 1.7949747])    # off the triangles' edges
        self.shape = tuple(int(n) for n in np.ceil((hi - self.origin) / self.pitch).astype(int) + 3)
        g = (t - self.origin) / self.pitch
        lo2 = np.maximum(np.ceil(g[:, :, :2].min(1)).astype(np.int64), 0)
        hi2 = np.minimum(np.floor(g[:, :, :2].max(1)).astype(np.int64), np.array(self.shape[:2]) - 1)
        ext = np.maximum(hi2 - lo2 + 1, 0)
        e1, e2 = g[:, 1] - g[:, 0], g[:, 2] - g[:, 0]
        area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        counts = ext[:, 0] * ext[:, 1]
        counts[np.abs(area) < 1e-12] = 0
        crossings = np.zeros(self.shape, dtype=np.uint8)
        ends = np.cumsum(counts)
        start = 0
        while start < len(counts):                 # about two million (triangle, column) pairs at a time
            prior = ends[start - 1] if start else 0
            stop = max(start + 1, int(np.searchsorted(ends, prior + 2_000_000, side='right')))
            ids = np.repeat(np.arange(start, stop), counts[start:stop])
            if len(ids):
                off = np.arange(len(ids)) - (ends[ids] - counts[ids] - prior)
                cx = lo2[ids, 0] + off // ext[ids, 1]
                cy = lo2[ids, 1] + off % ext[ids, 1]
                dx, dy = cx - g[ids, 0, 0], cy - g[ids, 0, 1]
                u = (dx * e2[ids, 1] - dy * e2[ids, 0]) / area[ids]
                v = (dy * e1[ids, 0] - dx * e1[ids, 1]) / area[ids]
                ok = (u >= 0) & (v >= 0) & (u + v < 1)
                i = ids[ok]
                cz = g[i, 0, 2] + u[ok] * e1[i, 2] + v[ok] * e2[i, 2]
                k = np.clip(np.ceil(cz).astype(np.int64), 0, self.shape[2] - 1)
                np.add.at(crossings, (cx[ok], cy[ok], k), 1)
            start = stop
        inside = (np.cumsum(crossings, axis=2, dtype=np.uint16) & 1).astype(bool)
        inside[(crossings.sum(axis=2, dtype=np.uint32) & 1) == 1] = False      # an odd count: a seam; skip the column
        self.inside = inside

    def index(self, points):
        return np.rint((np.asarray(points, float) @ self.frame - self.origin) / self.pitch).astype(np.int64)

    def points(self, index):
        return (np.asarray(index, float) * self.pitch + self.origin) @ self.frame.T

    def sample(self, grid, points):
        """grid (same shape) at the points; False outside the grid."""
        idx = self.index(points)
        ok = np.all((idx >= 0) & (idx < np.array(self.shape)), axis=1)
        out = np.zeros(len(idx), dtype=bool)
        out[ok] = grid[tuple(idx[ok].T)]
        return out

    def ahead(self):
        """Cells with part at or beyond them along +axis."""
        return np.maximum.accumulate(self.inside[:, :, ::-1], axis=2)[:, :, ::-1]

    def behind(self):
        """Cells with part at or before them along +axis (that is, ahead along -axis)."""
        return np.maximum.accumulate(self.inside, axis=2)


def lump_cells(grid, at, reach_mm=4.0):
    """The caught cells of the lump at (or nearest to) `at`, as world points; caught steel is air with part on both
    sides along the grid's axis (the pull)."""
    from scipy import ndimage
    caught = grid.ahead() & grid.behind() & ~grid.inside
    labels, count = ndimage.label(caught)
    if not count:
        return np.zeros((0, 3))
    i = grid.index([at])[0]
    r = int(np.ceil(reach_mm / grid.pitch))
    lo, hi = np.maximum(i - r, 0), np.minimum(i + r + 1, np.array(grid.shape))
    box = labels[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    near = np.argwhere(box > 0)
    if not len(near):
        return np.zeros((0, 3))
    best = near[np.argmin(((near + lo - i) ** 2).sum(1))]
    label = box[tuple(best)]
    return grid.points(np.argwhere(labels == label))


def move(tri, pull, at, kind, direction, pitch, grids=None):
    """What a slider (one straight move along `direction`) or a lifter (a short step along it, then out along the
    pull) would free of the caught lump at `at`. -> dict(frees, cells, pitch, step_mm for a lifter). `grids` keeps
    the voxel grids between calls (keyed by axis and pitch)."""
    grids = {} if grids is None else grids

    def grid(axis):
        key = (tuple(np.round(_unit(axis), 5)), round(pitch, 5))
        if key not in grids:
            grids[key] = Voxels(tri, axis, pitch)
        return grids[key]
    pull, d = _unit(pull), _unit(direction)
    g = grid(pull)
    points = lump_cells(g, at)
    if not len(points):
        return dict(frees=0.0, cells=0, pitch=pitch, note='No caught steel was found at that lump on this grid.')
    sample = points[::max(1, len(points) // 600)]
    if kind == 'slider':
        axis = d if d[np.argmax(np.abs(d))] > 0 else -d             # one grid serves both ways along an axis
        h = grid(axis)
        blocked = h.ahead() if axis @ d > 0 else h.behind()
        # a lump cell's own neighbours are part; step half a cell off before asking what is ahead
        free = ~h.sample(blocked, sample + 0.5 * pitch * d)
        return dict(frees=round(float(free.mean()), 3), cells=len(points), pitch=pitch)
    shadows = (g.ahead(), g.behind())
    clear = np.ones(len(sample), dtype=bool)
    best, best_step = 0.0, None
    reach = min(float(np.ptp(sample @ d)) + 1.0, 12.0)
    stride = 0.8 * pitch
    for step in np.arange(stride, reach + stride, stride):
        moved = sample + step * d
        clear &= ~g.sample(g.inside, moved)
        if clear.mean() < 0.5:
            break
        share = max(float(np.mean(clear & ~g.sample(s, moved + 0.5 * pitch * pull * (1 if s is shadows[0] else -1))))
                    for s in shadows)
        if share > best:
            best, best_step = share, float(step)
    return dict(frees=round(best, 3), cells=len(points), pitch=pitch,
                **({'step_mm': round(best_step, 2)} if best_step is not None else {}))
