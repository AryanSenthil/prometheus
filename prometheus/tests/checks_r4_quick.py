"""Round 4 quick-mold checks. Run this file with -B, without an app.

Pass check names to run a subset. Length, area and volume are in millimetres.
"""

import json
import re
import struct
import subprocess
import sys
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from prometheus.engine.quick import card, from_triangles, lumpmesh, meshes, mold, pictures, quick, write_meshes
from prometheus.engine.quick import stepmesh
from prometheus.tests.checks_quick_pictures import _check_png, _geometry

PARTS = ROOT / 'prometheus' / 'tests' / 'parts'
PULL = [0, 0, 1]
VIEWS = ['pull-iso', 'opposite-iso', 'parting', 'across-pull']


def raises(kind, message, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except kind as error:
        assert re.search(message, str(error), re.I), str(error)
    else:
        raise AssertionError(f'{function.__name__} did not raise {kind.__name__}')


def box(dimensions):
    return meshes.box_triangles([0, 0, 0], np.asarray(dimensions) / 2, np.eye(3))


def perforated(nx, nz):
    """One rectangular solid with a grid of square through holes along Y.

    Use boundary quads of a 3 mm lattice. The windows are separated by solid
    walls in X and Z, so each is one distinct catch for a Z pull.
    """
    stock = np.ones((2 * nx + 1, 1, 2 * nz + 1), dtype=bool)
    stock[1::2, 0, 1::2] = False
    quads = []
    for cell in np.argwhere(stock):
        for axis in range(3):
            u, v = (axis + 1) % 3, (axis + 2) % 3
            for sense in (-1, 1):
                neighbor = cell.copy()
                neighbor[axis] += sense
                if 0 <= neighbor[axis] < stock.shape[axis] and stock[tuple(neighbor)]:
                    continue
                corners = np.tile(cell, (4, 1)).astype(float)
                corners[:, axis] += .5 * sense
                corners[:, u] += [-.5, .5, .5, -.5]
                corners[:, v] += [-.5, -.5, .5, .5]
                quads.append(corners if sense == 1 else corners[::-1])
    quads = 3 * np.asarray(quads)
    return quads[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3, 3)


def draft_facts(result, count):
    assert result['approximate'] is True
    assert [l['n'] for l in result['lumps']] == list(range(1, count + 1))
    first = result['pulls'][0]
    assert first['lumps'] == count
    assert first['dir'] == result['pull']
    assert first['caught_mm3'] == sum(l['mm3'] for l in result['lumps'])
    assert first['caught_mm3'] >= 0
    for row in result['lumps']:
        action = row['action']
        assert row['mm3'] > 0 and 0 <= action['frees'] <= 1
        assert action['kind'] in ('slider', 'lifter', 'none')
        assert np.isclose(np.linalg.norm(action['dir']), 1)
        if action['kind'] == 'none':
            assert row['as_decision'] is None
        else:
            assert row['as_decision'] == dict(kind=action['kind'], dir=action['dir'], at=row['at'])
    json.dumps(result, allow_nan=False)


def scales(ctx=None):
    cases = [(.1, .1, .1), (100, 1, 1), (2000, 1, 1), (2000, 1000, 600)]
    fills = []
    for dimensions in cases:
        result = from_triangles(box(dimensions), pull=PULL, budget=0)
        draft_facts(result, 0)
        assert result['part']['size_mm'] == list(dimensions)
        assert result['grid_mm'] == round(max(.13, dimensions[0] / (235 if dimensions[0] > 90 else 130)), 4)
        volume = result['part']['volume_mm3']
        fill = result['part']['fill']
        fills.append(fill)
        assert np.isclose(volume, np.prod(dimensions), rtol=.03, atol=0), (dimensions, volume)
        assert .97 <= fill <= 1, (dimensions, fill)
        assert 'Nothing caught' in card(result, 'box.step')
    tiny = from_triangles(box(cases[0]), pull=PULL)
    assert '0.001 mm3' in card(tiny, 'box.step')
    return f'4 boxes, spans .1 to 2000 mm, zero catches, fill {fills} in [.97, 1], volumes within 3%'


def step_readers(ctx=None):
    housing = PARTS / 'quick' / 'housing.step'
    mold._read.cache_clear()
    with patch.object(stepmesh, 'mesh_step', wraps=stepmesh.mesh_step) as fast, \
            patch.object(mold, '_read_ocp', wraps=mold._read_ocp) as slow:
        draft = quick(housing, pull=PULL, budget=0)
        draft_facts(draft, 11)
        assert fast.call_count == 1 and slow.call_count == 0
        stat = housing.stat()
        part = mold._read(str(housing), 0, stat.st_mtime_ns, stat.st_size)
        kinds = {face['kind'] for face in part.faces}
        assert {'plane', 'cylinder', 'sphere'} <= kinds, kinds
        assert b'SPHERICAL_SURFACE' in housing.read_bytes()
        assert all(face['radius'] > 0 and face['axis'] is None for face in part.faces if face['kind'] == 'sphere')
        np.testing.assert_allclose(draft['part']['size_mm'], [160, 100, 34], atol=.5)
        assert fast.call_count == 1 and np.isfinite(part.tri).all()
    return f'one fast read and cache hit, {draft["triangles"]} finite triangles, housing size {draft["part"]["size_mm"]} mm (0.5 mm tolerance)'


def step_solid(ctx=None):
    path = PARTS / 'quick' / 'tilted' / 'pair.step'
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        renamed = Path(tmp) / 'Bügel 漢字.step'
        renamed.write_bytes(path.read_bytes())
        left = quick(renamed, solid=0, pull=PULL, budget=0)
        right = quick(renamed, solid=1, pull=PULL, budget=0)
        draft_facts(left, 1)
        draft_facts(right, 5)
        assert left['part']['size_mm'] != right['part']['size_mm']
        for invalid in (-1, 2):
            raises(IndexError, 'out of range', quick, renamed, solid=invalid)
        raises(FileNotFoundError, '', quick, Path(tmp) / 'missing.step')
    return f'Unicode STEP path, 2 solids with {left["triangles"]} and {right["triangles"]} triangles, missing file and invalid indices rejected'


def step_padding(ctx=None):
    raw = (PARTS / 'quick' / 'housing.step').read_bytes()
    assert b'\nDATA;' in raw
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        path = Path(tmp) / 'padded.step'
        path.write_bytes(raw.replace(b'\nDATA;', b'\n' + b'\n' * 200_000 + b'DATA;', 1))
        assert path.stat().st_size < 2_000_000
        script = ('import sys; from prometheus.engine.quick import quick; '
                  'r = quick(sys.argv[1], pull=[0,0,1], budget=0); '
                  'print(r["triangles"], len(r["lumps"]))')
        completed = subprocess.run([sys.executable, '-B', '-c', script, str(path)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=30, check=True)
        triangles, count = map(int, completed.stdout.split())
        assert triangles == 11333 and count == 11, (triangles, count)
    return '200,000 STEP blank lines preserve 11,333 fast triangles and 11 catches, 30 s subprocess ceiling'


def _freeform_step(folder):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.GProp import GProp_GProps
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt

    loft = BRepOffsetAPI_ThruSections(True, False)
    for x, z, radius in ((0, 0, 10), (4, 8, 12), (-2, 20, 9), (1, 28, 10)):
        circle = gp_Circ(gp_Ax2(gp_Pnt(x, 0, z), gp_Dir(0, 0, 1)), radius)
        loft.AddWire(BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(circle).Edge()).Wire())
    loft.Build()
    assert loft.IsDone()
    shape = loft.Shape()
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    path = folder / 'freeform.step'
    writer = STEPControl_Writer()
    assert writer.Transfer(shape, STEPControl_AsIs) == IFSelect_RetDone
    assert writer.Write(str(path)) == IFSelect_RetDone
    raw = path.read_bytes()
    assert b'B_SPLINE_SURFACE' in raw and b'\nDATA;' in raw
    # Keep the generated file above quick's fast-reader threshold without changing its geometry.
    padding = b'/* round 4 freeform reader fixture */\n' * 14_000
    path.write_bytes(raw.replace(b'\nDATA;', b'\n' + padding + b'DATA;', 1))
    assert 500_000 < path.stat().st_size < 2_000_000
    return path, properties.Mass()


def step_fallback(ctx=None):
    mold._read.cache_clear()
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        freeform, volume = _freeform_step(Path(tmp))
        cases = [(freeform, {'plane', 'other'}),
                 (PARTS / 'families' / 'flip-cap.step', {'cone'}),
                 (PARTS / 'families' / 'front-shell.step', {'torus'})]
        counts = []
        for path, kinds in cases:
            with patch.object(stepmesh, 'mesh_step', wraps=stepmesh.mesh_step) as fast, \
                    patch.object(mold, '_read_ocp', wraps=mold._read_ocp) as slow:
                draft = quick(path, pull=PULL, budget=0)
                assert fast.call_count == slow.call_count == 1, path.name
                stat = path.stat()
                part = mold._read(str(path), 0, stat.st_mtime_ns, stat.st_size)
                assert kinds <= {face['kind'] for face in part.faces}, path.name
                assert np.isfinite(part.tri).all() and len(part.tri) == draft['triangles']
                assert set(part.owners) == set(range(len(part.faces))), path.name
                counts.append(len(part.tri))
                draft_facts(draft, len(draft['lumps']))
                if path == freeform:
                    a, b, c = np.moveaxis(part.tri, 1, 0)
                    signed_volume = np.einsum('ij,ij->', a, np.cross(b, c)) / 6
                    assert np.isclose(signed_volume, volume, rtol=.03), (signed_volume, volume)
                    assert np.isclose(draft['part']['volume_mm3'], volume, rtol=.05), draft['part']
                    assert draft['part']['size_mm'][2] == 28
    return (f'3 fallbacks, triangles {counts} for B-spline, cone and torus parts, '
            'loft mesh within 3% and draft within 5% of CAD volume')


def sphere_faces(ctx=None):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        path = Path(tmp) / 'sphere.step'
        writer = STEPControl_Writer()
        assert writer.Transfer(BRepPrimAPI_MakeSphere(10).Shape(), STEPControl_AsIs) == IFSelect_RetDone
        assert writer.Write(str(path)) == IFSelect_RetDone
        result = quick(path, pull=PULL, budget=0)
        draft_facts(result, 0)
        assert result['part']['flat_share'] == 0 and result['part']['round_share'] == 1, result['part']
        assert 'a round part' in card(result, 'sphere.step')
    return '10 mm radius sphere has zero catches and 100% round face area'


def triangle_inputs(ctx=None):
    tri = perforated(1, 1)
    for faces in (None, [], np.empty(0, dtype=object)):
        result = from_triangles(tri, pull=PULL, budget=0, faces=faces)
        draft_facts(result, 1)
        assert result['named'] is False and result['lumps'][0]['feature'] is None
    raises(ValueError, 'triangle', from_triangles, np.empty((0, 3, 3)))
    for value in (np.nan, np.inf):
        bad = tri.copy()
        bad[0, 0, 0] = value
        raises(ValueError, 'finite', from_triangles, bad)
    line = np.array([[[100, 100, 100], [101, 101, 101], [102, 102, 102]]])
    raises(ValueError, 'degenerate|area', from_triangles, line, pull=PULL)
    reference = from_triangles(tri, pull=PULL, budget=1e9)
    with_line = from_triangles(np.concatenate((line, tri)), pull=PULL, budget=1e9)
    for key in ('part', 'lumps', 'pulls', 'grid_mm'):
        assert with_line[key] == reference[key], key
    planes = [dict(kind='plane', first=i, count=2) for i in range(0, len(tri), 2)]
    named = from_triangles(tri, pull=PULL, budget=1e9, faces=planes)
    displaced_owners = [dict(face, first=face['first'] + 1) for face in planes]
    named_with_line = from_triangles(np.concatenate((line, tri)), pull=PULL, budget=1e9, faces=displaced_owners)
    assert named['named'] and named['part']['flat_share'] == 1
    for key in ('part', 'lumps', 'pulls', 'grid_mm'):
        assert named_with_line[key] == named[key], key
    return '3 empty face forms, empty and non-finite geometry rejected, degenerate triangle cannot alter a valid part'


def draft_timing(ctx=None):
    describe = mold._describe
    clock = 0.0

    def report(part, grid):
        nonlocal clock
        clock += 2.0
        return describe(part, grid)

    with patch.object(mold, '_describe', report), patch.object(mold, 'perf_counter', lambda: clock):
        result = from_triangles(box((5, 4, 3)), pull=PULL, budget=0)
    assert result['seconds']['total'] == clock, result['seconds']
    return 'a 2 s simulated part description is included in the returned total'


def grid_and_budget(ctx=None):
    tri = perforated(1, 1)
    expected = from_triangles(tri, pull=PULL, budget=1e9)
    for budget in (0, .001, 1e9):
        fixed = from_triangles(tri, pull=[0, 0, 70], budget=budget)
        draft_facts(fixed, 1)
        assert fixed['pull'] == PULL and fixed['grid_mm'] == .13
        for key in ('at', 'box', 'mm3', 'n'):
            assert fixed['lumps'][0][key] == expected['lumps'][0][key]
        ranked = from_triangles(tri, budget=budget)
        draft_facts(ranked, 0)
        assert 3 <= len(ranked['pulls']) <= 8
        assert abs(ranked['pull'][1]) == 1, ranked['pull']
    for pull in ([0, 0, 0], [0, np.nan, 1], [0, 1]):
        raises(ValueError, 'direction', from_triangles, tri, pull=pull)

    # Analytic intervals span both 64-bit boundaries. Test material, air,
    # caught runs, padding, and the final count independently of lump filtering.
    words = np.zeros((1, 1, 3), dtype=np.uint64)
    material = np.r_[np.arange(58, 62), np.arange(130, 136)]
    for z in material:
        words[0, 0, z // 64] |= np.uint64(1) << np.uint64(z % 64)
    grid = mold.Grid.__new__(mold.Grid)
    grid.words, grid.shape = words, np.array([1, 1, 139])
    caught = np.flatnonzero(np.unpackbits(grid.caught().view(np.uint8), bitorder='little'))
    np.testing.assert_array_equal(caught, np.arange(62, 130))
    counts, _, runs = mold._connected_runs(grid)
    np.testing.assert_array_equal(counts, [68])
    np.testing.assert_array_equal(runs, [[0, 0, 62, 68]])
    assert grid.solid_cells() == len(material)
    assert not grid.sample(words, np.array([[0, 0, -1], [0, 0, 139]])).any()
    for span, pitch in ((16.9, .13), (90, 90 / 130), (90.1, 90.1 / 235)):
        draft = from_triangles(box((span, span / 2, span / 3)), pull=PULL, budget=0)
        draft_facts(draft, 0)
        assert draft['grid_mm'] == round(pitch, 4)
    return '3 budgets, 3 pitch breakpoints, 68 caught cells crossing both word boundaries and no padding catches'


def many_lumps(ctx=None):
    for nx, nz in ((10, 10), (11, 11)):
        tri = perforated(nx, nz)
        count = nx * nz
        result = from_triangles(tri, pull=PULL, budget=.001)
        draft_facts(result, count)
        expected = {(x, z) for x in range(nx) for z in range(nz)}
        for lump in result['lumps']:
            x, y, z = lump['at']
            ix, iz = int((x + 1.5) // 6), int((z + 1.5) // 6)
            assert (ix, iz) in expected, (lump['n'], lump['at'])
            expected.remove((ix, iz))
            assert abs(x - (6 * ix + 3)) < 1.5 and abs(z - (6 * iz + 3)) < 1.5 and abs(y) < 1.5
            assert abs(lump['mm3'] - 27) <= 27 * .25, lump
        assert not expected
        text = card(result, 'perforated.step')
        assert f'... and {count - 18} smaller lumps' in text
    return '100 and 121 catches for isolated 27 mm3 holes, anchors in distinct holes, volumes within 25%'


def contact_meshes(ctx=None):
    # Edge/corner neighbors touch but must not merge as connected runs.
    for neighbor in ([1, 1, 3], [1, 1, 4], [1, 0, 4]):
        grid = mold.Grid.__new__(mold.Grid)
        grid.words = np.zeros((2, 2, 1), dtype=np.uint64)
        for x, y, z in ([0, 0, 3], neighbor):
            grid.words[x, y, 0] = np.uint64((1 << (z - 1)) | (1 << (z + 1)))
        _, groups, _ = mold._connected_runs(grid)
        assert len(set(groups)) == 2

    for neighbor, repaired in (([1, 0, 0], 0), ([1, 1, 0], 1), ([1, 1, 1], 2)):
        cells = np.array([[0, 0, 0], neighbor])
        frame = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
        origin, center = [2, 3, 4], [15, -10, 6]
        vertices, faces, info = lumpmesh.surface_indexed(cells, .5, frame, origin, center)
        facts = lumpmesh.check(vertices[faces])
        assert info['added'] == repaired, info
        assert facts['watertight'] and facts['oriented'] and facts['pinched'] == facts['degenerate'] == 0, facts
        assert np.isclose(facts['volume'], (len(cells) + repaired) * .5**3), facts
        cell_centers = (cells * .5 + origin) @ frame.T + center
        np.testing.assert_allclose(vertices.min(axis=0), cell_centers.min(axis=0) - .25)
        np.testing.assert_allclose(vertices.max(axis=0), cell_centers.max(axis=0) + .25)
    return 'edge/corner contacts stay separate in the grid, repaired STL surfaces closed with 0, 1, 2 documented extra cells'


def mesh_output(ctx=None):
    tri = perforated(1, 1)
    result = from_triangles(tri, pull=PULL, budget=0)
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        folder = Path(tmp) / 'missing' / 'nested'
        assert write_meshes(result, folder, prefix='side') is result
        row = result['lumps'][0]
        path = folder / 'side-1.stl'
        assert row['mesh'] == path.name and row['mesh_kind'] == 'voxels'
        actual = lumpmesh.read_stl(path)
        facts = lumpmesh.check(actual)
        assert facts['watertight'] and facts['oriented'] and facts['pinched'] == 0, facts
        assert np.isclose(facts['volume'], row['mm3'], rtol=.001), facts
        result['cells_key'] = ''
        write_meshes(result, folder)
        assert row['mesh_kind'] == 'box' and len(lumpmesh.read_stl(folder / row['mesh'])) == 12
        legacy = meshes.write_meshes(result, folder, prefix='legacy')
        legacy_stl = lumpmesh.read_stl(folder / legacy['lumps'][0]['mesh'])
        fallback_stl = lumpmesh.read_stl(folder / 'draft-1.stl')
        np.testing.assert_array_equal(np.unique(legacy_stl.reshape(-1, 3), axis=0),
                                      np.unique(fallback_stl.reshape(-1, 3), axis=0))
        assert lumpmesh.check(legacy_stl)['oriented']

        with patch.object(lumpmesh, 'open', create=True, side_effect=PermissionError('folder is read-only')):
            old = row['mesh']
            raises(PermissionError, 'read-only', write_meshes, result, folder, prefix='denied')
            assert row['mesh'] == old and not (folder / 'denied-1.stl').exists()
        raises(FileExistsError, '', write_meshes, result, path)
        empty = from_triangles(box((8, 7, 6)), pull=PULL)
        write_meshes(empty, folder / 'empty')
        assert not list((folder / 'empty').iterdir())
    return 'nested output, voxel volume within 0.1%, 12-triangle box fallback, permission and file collisions, empty output'


def mesh_denied(ctx=None):
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        for writer, module in ((write_meshes, lumpmesh), (meshes.write_meshes, meshes)):
            result = from_triangles(perforated(1, 1), pull=PULL, budget=0)
            before = result['lumps'][0].copy()
            with patch.object(module, 'open', create=True, side_effect=PermissionError('folder is read-only')):
                raises(PermissionError, 'read-only', writer, result, tmp)
            assert result['lumps'][0] == before, result['lumps'][0]
            assert not list(Path(tmp).iterdir())
    return 'both writers leave the denied lump untouched when opening its file fails'


def mesh_cache(ctx=None):
    # Compare the first result generated by each fresh interpreter.
    script = ('import json, numpy as np; from prometheus.tests.checks_r4_quick import perforated; '
              'from prometheus.engine.quick import from_triangles; '
              'r = from_triangles(perforated(1, 1) + [80, 10, 5], pull=[0,0,1], budget=0); '
              'print(json.dumps(r))')
    other = subprocess.check_output([sys.executable, '-B', '-c', script], cwd=ROOT, timeout=30, text=True)
    verify = ('import json, sys; from prometheus.tests.checks_r4_quick import check_foreign_mesh; '
              'check_foreign_mesh(json.load(sys.stdin))')
    completed = subprocess.run([sys.executable, '-B', '-c', verify], cwd=ROOT, input=other,
                               timeout=30, text=True, capture_output=True)
    assert completed.returncode == 0, completed.stderr
    return 'cross-process draft with one equal-volume lump writes its own box, centered within 0.0001 mm'


def check_foreign_mesh(other):
    current = from_triangles(perforated(1, 1), pull=PULL, budget=0)
    draft_facts(current, 1)
    draft_facts(other, 1)
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        write_meshes(other, tmp)
        row = other['lumps'][0]
        stl = lumpmesh.read_stl(Path(tmp) / row['mesh']).reshape(-1, 3)
        assert row['mesh_kind'] == 'box', (row['mesh_kind'], stl.mean(axis=0), row['at'])
        np.testing.assert_allclose((stl.min(axis=0) + stl.max(axis=0)) / 2, row['box']['center'], atol=1e-4)


def picture_bounds(ctx=None):
    def record(points, width, height, top, radius, margin):
        centers, leaders = place(points, width, height, top, radius, margin)
        layouts.append((centers, leaders, width, height, radius))
        return centers, leaders

    tri = box((12, 11, 9))
    random = np.random.default_rng(334)
    lumps = [dict(name=f'window {i}', at=at.tolist(), mm3=i, action=dict(kind='slider', dir=[1, 0, -1]))
             for i, at in enumerate(random.uniform(-6, 6, (60, 3)), 1)]
    place = pictures._balloons
    layouts = []
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        folder = Path(tmp)
        raises(ValueError, '180 pixels', pictures.draw, tri, PULL, [], folder, size=16)
        raises(ValueError, 'views', pictures.draw, tri, PULL, [], folder, views='unknown')
        raises(ValueError, 'distinct views', pictures.draw, tri, PULL, [], folder, views=['parting', 'parting'])
        raises(ValueError, 'nonzero', pictures.draw, tri, [0, 0, 0], [], folder)
        assert not list(folder.iterdir())
        empty = pictures.draw(tri, PULL, [], folder, views=None)
        assert empty['legend'] == [] and list(empty['hidden']) == VIEWS
        for path in map(Path, empty['paths']):
            pixels = _check_png(path)
            assert not np.any(pixels[:, :, 0] != pixels[:, :, 1]), path.stem
            assert empty['hidden'][path.stem] == []
        sizes = []
        for size, views in ((180, ['parting']), (900, VIEWS), (4000, ['across-pull'])):
            layouts.clear()
            with patch.object(pictures, '_balloons', record):
                result = pictures.draw(tri, [0, 0, 3], lumps, folder, size=size, views=views)
            assert [Path(path).stem for path in result['paths']] == views
            assert list(result['hidden']) == views
            assert [row['n'] for row in result['legend']] == list(range(1, 61))
            for path, layout in zip(map(Path, result['paths']), layouts, strict=True):
                facts = _geometry(*layout)
                assert facts['balloons'] == 60 and facts['leader_crossings'] == facts['leaders_through_balloons'] == 0
                with path.open('rb') as png:
                    header = png.read(33)
                assert header.startswith(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR')
                width, height = struct.unpack_from('>II', header, 16)
                assert (width, height) == layout[2:4] and height == round(.72 * width)
                assert size <= width < 2 * max(size, 900)
                assert (width > size) == (size < 4000)
            sizes.append(width)
    return f'16 px refused (180 min), 4 empty views, 60 balloons per dense view at widths {sizes} with no crossings or clipping'


def picture_pull(ctx=None):
    tri = box((9, 8, 7))
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        for scale in (1, 7, 1e-300, 1e300):
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                result = pictures.draw(tri, [0, 0, scale], [], tmp, size=180, views='parting')
            data = Path(result['paths'][0]).read_bytes()
            if scale == 1:
                reference = data
            assert data == reference, scale
    return 'same parting PNG for 4 finite positive pull scales, including 1e-300 and 1e300'


def numbering(ctx=None):
    from prometheus.app import Draft, Session

    tri = perforated(2, 2)
    result = from_triangles(tri, pull=PULL, budget=0)
    draft_facts(result, 4)
    name = "Bügel 漢字 #7 (left & right).step"
    scaled = card(result, name, [10, 9, 8])
    assert scaled.startswith(name + ': ') and '10.0 x 9.0 x 8.0 mm' in scaled.splitlines()[0]
    assert '3.0 x 3.0 x 3.0 mm' in card(result, 'a[1] #2', 3).splitlines()[0]
    assert scaled.endswith('nothing here is proved.')
    assert 'undercut' in scaled
    numbers = [int(match) for match in re.findall(r'^  (\d+)\.', scaled, re.M)]
    with TemporaryDirectory(prefix='r4-quick-') as tmp:
        folder = Path(tmp)
        file = folder / name
        file.write_bytes(b'fixture for the session fingerprint')
        session = Session(folder, file, [dict(name=name, solid=0)], [])
        draft = session.drafts[name] = Draft(name)
        draft.result = write_meshes(result, folder / 'meshes')
        draft.grid_mm = result['grid_mm']
        draft.card = scaled
        with patch.object(pictures, '_text', wraps=pictures._text) as render_text:
            draft.pictures = pictures.draw(tri, PULL, result['lumps'], folder / 'look', size=240, views='parting')
        labels = [int(call.args[3]) for call in render_text.call_args_list if call.args[3].isdecimal()]
        block = session.draft_block(name)
        assert block['status'] == 'draft' and block['pictures'] == ['look/parting.png']
        assert not session.log
        assert numbers == labels == [lump['n'] for lump in draft.pictures['legend']] == [lump['n'] for lump in block['lumps']]
        for a, b, c in zip(result['lumps'], draft.pictures['legend'], block['lumps'], strict=True):
            assert a['name'] == b['name'] == c['name'] and a['feature'] == b['feature'] == c['feature']
            assert a['mm3'] == b['mm3'] and abs(a['mm3'] - c['mm3']) <= .051
            assert c['mesh'] == f"draft-{a['n']}.stl"
    return '4 numbered catches agree across card, PNG legend, STL paths and real session draft block, with Unicode name'


CHECKS = {
    'r4-quick-scales': scales,
    'r4-quick-step-fast': step_readers,
    'r4-quick-step-solid': step_solid,
    'r4-quick-step-padding': step_padding,
    'r4-quick-step-fallback': step_fallback,
    'r4-quick-sphere': sphere_faces,
    'r4-quick-triangles': triangle_inputs,
    'r4-quick-timing': draft_timing,
    'r4-quick-grid-budget': grid_and_budget,
    'r4-quick-many-lumps': many_lumps,
    'r4-quick-contacts': contact_meshes,
    'r4-quick-mesh-output': mesh_output,
    'r4-quick-mesh-denied': mesh_denied,
    'r4-quick-mesh-cache': mesh_cache,
    'r4-quick-picture-bounds': picture_bounds,
    'r4-quick-picture-pull': picture_pull,
    'r4-quick-numbering': numbering,
}


def main(names):
    names = names or CHECKS
    unknown = set(names) - CHECKS.keys()
    if unknown:
        print(f'Unknown checks: {", ".join(sorted(unknown))}', file=sys.stderr)
        return 2
    started = perf_counter()
    passed = 0
    for name in names:
        begin = perf_counter()
        try:
            detail = CHECKS[name]()
        except Exception:
            print(f'FAIL {name} {perf_counter() - begin:.2f} s', flush=True)
            traceback.print_exc()
        else:
            print(f'PASS {name} {perf_counter() - begin:.2f} s  {detail}', flush=True)
            passed += 1
    print(f'Round 4 quick: {passed}/{len(names)} passed in {perf_counter() - started:.2f} s')
    return int(passed != len(names))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
