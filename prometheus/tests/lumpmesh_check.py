"""Check the draft lump surfaces (prometheus/engine/quick/lumpmesh.py) on the housings and the tilted parts.

    python -B prometheus/tests/lumpmesh_check.py [--parts DIR] [--mold FILE] [--runs N] [--stl DIR] [--only NAME]

Runs the quick mold on each part (the housings with their own best pull, the tilted parts with the pull in
`cases.json`), then per lump: its cells, cells the repair added, triangles (merged, and what one pair per cell
face would be), milliseconds for `surface` (first call and best of `--runs`), and the check of the triangles as an
STL reader sees them (written and read back): watertight (every edge in exactly two triangles), oriented,
pinched vertices, zero-area triangles, enclosed volume against the lump's `mm3`. manifold3d is asked to accept
each mesh as well, as an independent judge. Exit 1 when any lump fails, or a housing lump takes 20 ms or more.

The quick mold comes from `prometheus.engine.quick.mold` when it is there (quick-engine's module, cells kept per
result), else from `--mold` (default `incoming/sol/quickmold.py`, Codex Sol's prototype, whose grid is rebuilt
here and handed to `lump_surfaces`). Parts come from `prometheus/tests/parts/quick` when it is there, else
`incoming/parts` and `incoming/tilted`.
"""

import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from prometheus.engine.quick import lumpmesh  # noqa: E402


def load_mold(path):
    try:
        from prometheus.engine.quick import mold
        return mold, 'prometheus.engine.quick.mold'
    except ImportError:
        pass
    path = Path(path)
    sys.path.insert(0, str(path.parent))          # quickmold imports stepmesh beside it
    spec = importlib.util.spec_from_file_location('quickmold', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['quickmold'] = module
    spec.loader.exec_module(module)
    return module, str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name


def parts(folder):
    if folder:
        housings, tilted = Path(folder), Path(folder) / 'tilted'
    elif (ROOT / 'prometheus/tests/parts/quick').is_dir():
        housings, tilted = ROOT / 'prometheus/tests/parts/quick', ROOT / 'prometheus/tests/parts/quick/tilted'
    else:
        housings, tilted = ROOT / 'incoming/parts', ROOT / 'incoming/tilted'
    for path in sorted(housings.glob('housing*.step')):
        yield path.stem, path, 0, None, True
    for case in json.loads((tilted / 'cases.json').read_text()):
        for row in case['parts']:
            name = case['name'] + (f"/{row['solid']}" if len(case['parts']) > 1 else '')
            yield name, tilted / case['step'], row['solid'], row['pull'], False


def cells_and_grid(mold, result, path, solid):
    """Each lump's cells and the grid, from the kept store or by rebuilding the grid quick() used."""
    if 'cells_key' in result:
        kept = mold.CELLS[result['cells_key']]
        return kept['cells'], kept, lumpmesh.lump_surfaces(result)
    stat = path.stat()
    part = mold._read(str(path.resolve()), solid, stat.st_mtime_ns, stat.st_size)
    pitch = max(0.13, part.span / (235 if part.span > 90 else 130))
    grid = mold.Grid(part, part.frame(np.asarray(result['pull'])), pitch)
    cells = [np.asarray(c) for c in mold._components(grid)]
    surfaces = lumpmesh.lump_surfaces(result, grid)
    kept = dict(frame=grid.frame, origin=grid.origin, pitch=pitch, center=part.center, cells=cells)
    return cells, kept, surfaces


def manifold_ok(triangles):
    try:
        import manifold3d
    except ImportError:
        return None
    tri = np.asarray(triangles, dtype=np.float32).reshape(-1, 3, 3)
    vertices, inverse = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    mesh = manifold3d.Mesh(vert_properties=vertices.astype(np.float32),
                           tri_verts=inverse.reshape(-1, 3).astype(np.uint32))
    solid = manifold3d.Manifold(mesh)
    return solid.status() == manifold3d.Error.NoError and not solid.is_empty(), solid.volume()


def exposed_faces(cells):
    mask, _ = lumpmesh._mask(cells)
    return sum(int(np.count_nonzero(np.diff(mask, axis=a))) for a in range(3))


def naive_surface(cells):
    """Two triangles per exposed cell face, no merging and no repair (what one would write first)."""
    mask, low = lumpmesh._mask(cells)
    out = []
    for axis in range(3):
        b, c = (axis + 1) % 3, (axis + 2) % 3
        for sign in (1, -1):
            shifted = np.roll(mask, -sign, axis=axis)
            for cell in np.argwhere(mask & ~shifted):
                quad = []
                for db, dc in ((0, 0), (1, 0), (1, 1), (0, 1))[::sign]:
                    p = cell.astype(float).copy()
                    p[axis] += 1 if sign > 0 else 0
                    p[b] += db
                    p[c] += dc
                    quad.append(p)
                out += [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]
    return np.array(out)


def synthetic():
    """The check on hand-made cells: it must catch the two faults, and the surface must not have them."""
    failures = []
    edge = np.array([[0, 0, 0], [1, 1, 0]])          # two cells sharing only an edge
    corner = np.array([[0, 0, 0], [1, 1, 1]])        # two cells sharing only a corner
    naive_edge, naive_corner = lumpmesh.check(naive_surface(edge)), lumpmesh.check(naive_surface(corner))
    if naive_edge['watertight']:
        failures.append('the check passed an edge with four triangles')
    if naive_corner['pinched'] < 1:
        failures.append('the check passed a pinched corner')
    print(f"check on a naive surface: edge contact watertight={naive_edge['watertight']}; "
          f"corner contact pinched={naive_corner['pinched']} (both must be caught)")
    rng = np.random.default_rng(1)
    count = added = 0
    for trial in range(300):
        cells = np.argwhere(rng.random(rng.integers(2, 9, size=3)) < rng.uniform(0.2, 0.8))
        if not len(cells):
            continue
        info = lumpmesh.surface_info(cells)
        facts = lumpmesh.check(lumpmesh.surface(cells, 1.0, np.eye(3), np.zeros(3)))
        count += 1
        added += info['added']
        if not (facts['watertight'] and facts['oriented'] and facts['pinched'] == 0 and facts['degenerate'] == 0
                and abs(facts['volume'] - info['cells'] - info['added']) < 1e-6):
            failures.append(f'random cells {trial}: {facts}')
    print(f'{count} random cell sets (2 to 8 cells a side, 20 to 80 % full): '
          f'{count - len([f for f in failures if f.startswith("random")])} clean, volume = cells + {added} added')
    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--parts', help='folder with housing*.step and tilted/cases.json')
    parser.add_argument('--mold', default=str(ROOT / 'incoming/sol/quickmold.py'))
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--stl', help='also keep the STLs in this folder')
    parser.add_argument('--only', help='only parts whose name contains this')
    args = parser.parse_args()
    failures = synthetic()
    mold, source = load_mold(args.mold)
    print(f'quick mold: {source}')
    print(f"{'part':26s} {'lump':>4s} {'cells':>6s} {'added':>5s} {'tri':>6s} {'unmerged':>8s} {'ms first':>8s} "
          f"{'ms best':>7s} {'tight':>5s} {'orient':>6s} {'pinch':>5s} {'zero':>4s} {'vol/mm3':>8s} {'manifold3d':>10s}")
    slow, rows = [], []
    written_ok = False
    keep = Path(args.stl) if args.stl else None
    with tempfile.TemporaryDirectory() as scratch:
        for name, path, solid, pull, housing in parts(args.parts):
            if args.only and args.only not in name:
                continue
            result = mold.quick(str(path), solid, pull, budget=4.0)
            cells, kept, surfaces = cells_and_grid(mold, result, path, solid)
            if 'cells_key' in result:
                # Merged with quick-engine: the contract's write_meshes, from the cells the quick mold kept.
                folder = Path(scratch) / 'written'
                lumpmesh.write_meshes(result, folder)
                for i, (lump, triangles) in enumerate(zip(result['lumps'], surfaces), 1):
                    written = lumpmesh.read_stl(folder / lump['mesh'])
                    if (lump['mesh'] != f'draft-{i}.stl' or lump['mesh_kind'] != 'voxels'
                            or not np.allclose(written, triangles.astype(np.float32), rtol=0, atol=1e-4)):
                        failures.append(f"{name} lump {i}: write_meshes wrote {lump['mesh']} ({lump['mesh_kind']})")
                written_ok = True
            if not cells:
                print(f'{name:26s}    -  no lumps')
            for i, (c, lump, triangles) in enumerate(zip(cells, result['lumps'], surfaces), 1):
                args_ = (c, kept['pitch'], kept['frame'], kept['origin'], kept['center'])
                t0 = perf_counter()
                first = lumpmesh.surface(*args_)
                first_ms = (perf_counter() - t0) * 1000
                best = first_ms
                for _ in range(args.runs):
                    t0 = perf_counter()
                    lumpmesh.surface(*args_)
                    best = min(best, (perf_counter() - t0) * 1000)
                same = first.shape == triangles.shape and np.allclose(first, triangles, rtol=0, atol=1e-6)
                info = lumpmesh.surface_info(c)
                stl = Path(scratch) / f'lump-{i}.stl'
                lumpmesh.write_stl(stl, triangles)
                if keep:
                    keep.mkdir(parents=True, exist_ok=True)
                    lumpmesh.write_stl(keep / f"{name.replace('/', '-')}-{i}.stl", triangles)
                facts = lumpmesh.check(lumpmesh.read_stl(stl))
                ratio = facts['volume'] / lump['mm3']
                expected = (info['cells'] + info['added']) / info['cells']
                judged = manifold_ok(triangles)
                ok = (same and facts['watertight'] and facts['oriented'] and facts['pinched'] == 0
                      and facts['degenerate'] == 0 and abs(ratio - expected) < 1e-3 and (judged is None or judged[0]))
                if not ok:
                    failures.append(f'{name} lump {i}')
                if housing and best >= 20:
                    slow.append(f'{name} lump {i}: {best:.1f} ms')
                rows.append(dict(name=name, housing=housing, tri=facts['triangles'], best=best, first=first_ms,
                                 added=info['added'], cells=info['cells'], ok=ok))
                print(f"{name:26s} {i:4d} {info['cells']:6d} {info['added']:5d} {facts['triangles']:6d} "
                      f"{2 * exposed_faces(c):8d} {first_ms:8.2f} {best:7.2f} {str(facts['watertight']):>5s} "
                      f"{str(facts['oriented']):>6s} {facts['pinched']:5d} {facts['degenerate']:4d} {ratio:8.4f} "
                      f"{'-' if judged is None else ('yes' if judged[0] else 'NO'):>10s}"
                      + ('' if ok else '   FAIL'), flush=True)
    housings = [r for r in rows if r['housing']]
    print(f"\n{len(rows)} lumps on {len({r['name'] for r in rows})} parts; {sum(r['ok'] for r in rows)} pass all checks; "
          f"{sum(r['added'] > 0 for r in rows)} needed the repair ({sum(r['added'] for r in rows)} cells added).")
    if housings:
        print(f"housings: {len(housings)} lumps, {sum(r['tri'] for r in housings)} triangles, slowest best "
              f"{max(r['best'] for r in housings):.2f} ms, slowest first call {max(r['first'] for r in housings):.2f} ms")
    print(f"all: slowest best {max(r['best'] for r in rows):.2f} ms, most triangles {max(r['tri'] for r in rows)}")
    if written_ok:
        print('write_meshes: every lump written as draft-<n>.stl, kind voxels, the same surface' if not any('write_meshes' in f for f in failures) else 'write_meshes: see FAIL')
    for line in failures:
        print('FAIL', line)
    for line in slow:
        print('SLOW', line)
    return 1 if failures or slow else 0


if __name__ == '__main__':
    sys.exit(main())
