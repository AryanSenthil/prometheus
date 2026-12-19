"""One binary STL per draft lump: the lump's grid cells merged into one closed surface of voxel boxes.

Every cell face that has no lump cell beside it becomes two triangles, outward facing, so the mesh is closed
(each directed edge has its reverse) and its volume is exactly the lump's `mm3`. Cells are cubes of the quick
mold's fine grid (`grid_mm` on a side), turned into the part's axes. When the cells are not at hand (the result
came back from JSON, or from another process) the lump's box (`box`: centre and half sizes along the grid's
axes, `frame`) is written instead, and `mesh_kind` says so.
"""

import struct
from pathlib import Path

import numpy as np

from . import mold

# The six faces of a unit cube around a cell centre: outward direction and corners, counter-clockwise seen from
# outside, so the triangles (0, 1, 2) and (0, 2, 3) face out.
_SIDES = []
for _axis in range(3):
    for _sign in (-1, 1):
        u, v = (_axis + 1) % 3, (_axis + 2) % 3
        corners = []
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            c = [0.0, 0.0, 0.0]
            c[_axis], c[u], c[v] = 0.5 * _sign, 0.5 * a, 0.5 * b
            corners.append(c)
        if _sign < 0:
            corners = corners[::-1]
        normal = [0, 0, 0]
        normal[_axis] = _sign
        _SIDES.append((np.array(normal), np.array(corners)))


def voxel_surface(cells):
    """(m, 3, 3) triangles, in cell units, of the outer surface of a set of integer cells."""
    cells = np.asarray(cells, dtype=np.int64)
    low = cells.min(axis=0) - 1
    local = cells - low
    mask = np.zeros(local.max(axis=0) + 2, dtype=bool)
    mask[tuple(local.T)] = True
    out = []
    for normal, corners in _SIDES:
        open_ = ~mask[tuple((local + normal).T)]
        centres = local[open_] + low
        quads = centres[:, None, :] + corners[None]
        out.append(quads[:, [0, 1, 2]])
        out.append(quads[:, [0, 2, 3]])
    return np.concatenate(out).astype(float)


def box_triangles(center, half, frame):
    """(12, 3, 3) triangles of a box with these half sizes along the rows of `frame`, outward facing."""
    tri = voxel_surface(np.zeros((1, 3), dtype=int))         # a unit cube around the origin
    return np.asarray(center, float) + (tri * (2 * np.asarray(half, float))) @ np.asarray(frame, float)


def write_stl(path, triangles):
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


def write_meshes(result, folder, prefix='draft'):
    """Write `<prefix>-<n>.stl` for each lump (n from 1, in list order) and set `lump['mesh']` to its file name."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    kept = mold.CELLS.get(result.get('cells_key'))
    if kept is not None and len(kept['cells']) != len(result['lumps']):
        kept = None
    for i, lump in enumerate(result['lumps']):
        name = f'{prefix}-{i + 1}.stl'
        if kept is not None:
            cell_tri = voxel_surface(kept['cells'][i])
            triangles = (cell_tri * kept['pitch'] + kept['origin']) @ kept['frame'].T + kept['center']
            lump['mesh_kind'] = 'voxels'
        else:
            triangles = box_triangles(lump['box']['center'], lump['box']['half'], result['frame'])
            lump['mesh_kind'] = 'box'
        write_stl(folder / name, triangles)
        lump['mesh'] = name
    return result
