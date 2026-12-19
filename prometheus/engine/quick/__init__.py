"""The quick mold: a draft pull, caught lumps and proposed sliders or lifters in about a second (approximate).

STAND-IN, written by job quick-app so the app can be built against the contract (`.swarm` round 3, CONTRACT.md
section 1) while job quick-engine writes the real module; the coordinator replaces this folder at the merge.
The algorithm is Codex Sol's voxel-column prototype (`quickmold.py`, `stepmesh.py`), unchanged except for a
package-relative import; `pictures.py` is Codex Sol's, unchanged. Nothing here is proved.
"""
import math
import struct
from pathlib import Path

import numpy as np

from . import pictures                       # noqa: F401  (pictures.draw)
from .quickmold import Part, quick as _quick, _rank, _unit, Grid, _components, _component_anchor, _near_faces, _feature, _moves, _prefix
from time import perf_counter


def _short(feature, n):
    """'snap ledge, 6.1 mm wide, at the +X wall' -> 'snap ledge'; no feature words -> 'undercut n'."""
    return (feature or '').split(',')[0].split(';')[0].strip() or f'undercut {n}'


def _named(result):
    for n, lump in enumerate(result['lumps'], 1):
        lump['name'] = _short(lump.get('feature'), n)
    return result


def grid_mm(span):
    """The measuring grid quickmold uses for a part whose largest side is `span` mm."""
    return max(0.13, span / (235 if span > 90 else 130))


def quick(step_path, solid=0, pull=None, budget=2.0):
    return _named(_quick(step_path, solid, pull, budget))


def _rows(tri, faces):
    """The engine's face list (engine.read: kind, area, point, axis, radius, normal, first, count) as quickmold's face
    rows (kind, area, axis, radius, point, inner, arc) and the owner of every triangle."""
    owners = np.full(len(tri), len(faces), dtype=np.int32)
    rows = []
    for i, f in enumerate(faces):
        first, count = int(f.get('first', 0)), int(f.get('count', 0))
        owners[first:first + count] = i
        own = tri[first:first + count]
        twice = np.cross(own[:, 1] - own[:, 0], own[:, 2] - own[:, 0]) if len(own) else np.zeros((0, 3))
        row = dict(kind='other', area=float(f.get('area') or 0), axis=None, radius=None, point=None, inner=False, arc=0.0)
        if f.get('kind') == 'plane' and f.get('normal'):
            row.update(kind='plane', axis=np.asarray(f['normal'], float))
        elif f.get('kind') in ('cylinder', 'cone') and f.get('axis') and len(own):
            axis = np.asarray(f['axis'], float) / np.linalg.norm(f['axis'])
            point = np.asarray(f['point'], float)
            radial = own.mean(axis=1) - point
            radial -= np.outer(radial @ axis, axis)
            inner = bool(np.einsum('ij,ij->', twice, radial) < 0)
            u = np.cross(axis, np.eye(3)[int(np.argmin(np.abs(axis)))])
            u /= np.linalg.norm(u)
            angles = np.sort(np.arctan2(radial @ np.cross(axis, u), radial @ u))
            gaps = np.diff(np.r_[angles, angles[0] + 2 * np.pi])
            row.update(kind=f['kind'], axis=axis, point=point, radius=float(f.get('radius') or 0), inner=inner,
                       arc=float(2 * np.pi - gaps.max()) if len(angles) > 2 else 0.0)
        rows.append(row)
    rows.append(dict(kind='other', area=0.0, axis=None, radius=None, point=None, inner=False, arc=0.0))
    return owners, rows


def from_triangles(tri, pull=None, budget=2.0, faces=None):
    """quick() from triangles already read ((n, 3, 3) mm) and, when given, the engine's face list for them."""
    start = perf_counter()
    deadline = start + max(0.0, budget)
    tri = np.asarray(tri, dtype=float).reshape(-1, 3, 3)
    owners, rows = _rows(tri, faces or [])
    part = Part(tri, owners, rows)
    read_time = perf_counter()
    if pull is None:
        pulls = _rank(part, min(deadline, read_time + 0.23))
        chosen = np.asarray(pulls[0]['dir'])
    else:
        chosen = _unit(pull)
        pulls = [dict(dir=chosen.tolist(), note='Specified pull.')]
    rank_time = perf_counter()
    pitch = grid_mm(part.span)
    grid = Grid(part, part.frame(chosen), pitch)
    components = list(_components(grid))
    lumps, projections = [], {}
    pull_shadows = (_prefix(grid.words), _prefix(grid.words, reverse=True)) if components else ()
    deadline = max(deadline, rank_time + 0.28)
    for cells in components:
        points = grid.points(cells)
        at = grid.points(_component_anchor(cells)) + part.center
        contacts, normals, weights = _near_faces(part, points, pitch, cells)
        feature, preferred = _feature(contacts, points, grid) if faces else (None, None)
        kind, direction, frees = _moves(part, grid, points, contacts, normals, weights, preferred, projections,
                                        pull_shadows, deadline)
        decision = None if kind == 'none' else dict(kind=kind, at=at.tolist(), dir=direction.tolist())
        lumps.append(dict(name=f'lump-{len(lumps) + 1}', at=at.tolist(), mm3=len(cells) * pitch ** 3, feature=feature,
                          action=dict(kind=kind, dir=direction.tolist(), frees=frees), as_decision=decision))
    pulls[0].update(caught_mm3=sum(l['mm3'] for l in lumps), lumps=len(lumps))
    end = perf_counter()
    return _named(dict(pull=chosen.tolist(), pulls=pulls, lumps=lumps, triangles=len(part.tri), approximate=True,
                       grid_mm=pitch, seconds=dict(read=read_time - start, rank=rank_time - read_time,
                                                    lumps=end - rank_time, total=end - start)))


def _cube(at, side):
    c = np.asarray(at, float)
    h = side / 2
    v = np.array([[x, y, z] for x in (-h, h) for y in (-h, h) for z in (-h, h)]) + c
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([[v[a], v[b], v[c_]] for a, b, c_, d in quads for a, b, c_ in ((a, b, c_), (a, c_, d))])


def write_meshes(result, folder, prefix='draft'):
    """One binary STL per lump, `<prefix>-<n>.stl`: here a cube of the lump's volume at its anchor (stand-in)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for n, lump in enumerate(result['lumps'], 1):
        t = _cube(lump['at'], max(float(lump['mm3']), 1e-6) ** (1 / 3)).astype(np.float32)
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-20)
        rec = np.zeros(len(t), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
        rec['n'], rec['v'] = nrm, t
        name = f'{prefix}-{n}.stl'
        (folder / name).write_bytes(b'\0' * 80 + struct.pack('<I', len(t)) + rec.tobytes())
        lump['mesh'] = name
    return result


def _axis_words(d):
    k = int(np.argmax(np.abs(d)))
    name = ('+' if d[k] > 0 else '-') + 'XYZ'[k]
    off = math.degrees(math.acos(min(1.0, abs(d[k]) / max(np.linalg.norm(d), 1e-12))))
    return name if off < 0.5 else f'{name} (tilted {off:.0f}°)'


def card(result, part_name, size_mm):
    """A plain listing (stand-in): the part, the ranked pulls, each lump numbered as in the pictures."""
    size = [float(x) for x in size_mm]
    lines = [f"{part_name}: {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm.",
             'Pulls, best first:']
    for k, p in enumerate(result['pulls'], 1):
        lines.append(f"  {k}. {_axis_words(p['dir'])}: about {p.get('caught_mm3', 0):,.0f} mm³ caught in "
                     f"{p.get('lumps', 0)} lumps")
    lumps = result['lumps']
    lines.append(f"At pull {_axis_words(result['pull'])}, {len(lumps)} caught lumps:" if lumps else
                 f"At pull {_axis_words(result['pull'])}, nothing is caught.")
    for n, l in enumerate(lumps, 1):
        a = l['action']
        way = f"{a['kind']} {_axis_words(a['dir'])}, frees about {100 * a['frees']:.0f}%" if a['kind'] != 'none' else 'no way out found'
        lines.append(f"  {n}. {l['name']}: {l.get('feature') or 'no feature words'}; {l['mm3']:,.1f} mm³; {way}.")
    g = result.get('grid_mm') or grid_mm(max(size))
    lines.append(f'This is a draft from a grid of about {g:.2g} mm; nothing here is proved.')
    return '\n'.join(lines)
