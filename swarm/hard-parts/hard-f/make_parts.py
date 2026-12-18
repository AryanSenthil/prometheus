"""Make the hard test parts: simple shapes built on purpose, each with an answer known in advance.

    python make_parts.py        writes parts/*.step and cases.json next to this file

Every part is made from boxes and cylinders with Open CASCADE, checked to be one valid closed solid,
and comes with an `answer`: what a correct engine must produce, and the reasoning.

The number `two_halves_mm3` is what an engine with only a cavity and a core (such as the reference
engine) must leave caught. It is worked out here by formula, not by running an engine, so running the
reference engine and comparing is a real test of both the part and the engine.
"""
import json
import math
import sys
from pathlib import Path

import manifold3d
import numpy as np
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

HERE = Path(__file__).resolve().parent
PARTS = HERE / 'parts'
sys.path.insert(0, str(HERE.parents[1] / 'judge'))
from solids import from_triangles  # noqa: E402

PI = math.pi


# ---------------------------------------------------------------- shape helpers

def box(lo, hi):
    return BRepPrimAPI_MakeBox(gp_Pnt(*map(float, lo)), gp_Pnt(*map(float, hi))).Shape()


def cylinder(start, direction, radius, length):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*map(float, start)), gp_Dir(*map(float, direction))),
                                    float(radius), float(length)).Shape()


def cut(a, b):
    return BRepAlgoAPI_Cut(a, b).Shape()


def fuse(a, b):
    return BRepAlgoAPI_Fuse(a, b).Shape()


def tidy(shape):
    """Join faces that lie on the same surface, and return the one solid inside."""
    unify = ShapeUpgrade_UnifySameDomain(shape, True, True, True)
    unify.Build()
    found = solids_of(unify.Shape())
    if len(found) != 1:
        raise ValueError(f'expected one solid, got {len(found)}')
    return found[0]


def solids_of(shape):
    found, explorer = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def count(shape, kind):
    n, explorer = 0, TopExp_Explorer(shape, kind)
    while explorer.More():
        n += 1
        explorer.Next()
    return n


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def rotation(axis, degrees):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    a = np.radians(degrees)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def moved(shape, R=np.eye(3), shift=(0, 0, 0)):
    t = gp_Trsf()
    t.SetValues(*[float(x) for row, s in zip(R, shift) for x in (*row, s)])
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def unit(v):
    v = np.asarray(v, float)
    return (v / np.linalg.norm(v)).tolist()


def write(shape, path):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot write {path}')


def read(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot read {path}')
    reader.TransferRoots()
    return reader.OneShape()


def triangles(shape, accuracy=0.02):
    BRepMesh_IncrementalMesh(shape, accuracy, False, 0.2, True)
    out, explorer = [], TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face, location = TopoDS.Face(explorer.Current()), TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if mesh is not None:
            move = location.Transformation()
            points = np.array([mesh.Node(i).Transformed(move).Coord() for i in range(1, mesh.NbNodes() + 1)])
            index = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
            if face.Orientation() == TopAbs_REVERSED:
                index = index[:, [0, 2, 1]]
            out.append(points[index])
        explorer.Next()
    return np.concatenate(out)


# ---------------------------------------------------------------- the parts

def tray(size, wall, floor):
    """An open box: the opening faces +Z."""
    sx, sy, sz = size
    return cut(box((0, 0, 0), size), box((wall, wall, floor), (sx - wall, sy - wall, sz + 1)))


def hole_15():
    """Tray with a round hole through the +X wall. The hole lies flat and is turned 15 degrees from square to the wall."""
    axis = np.array([math.cos(math.radians(15)), math.sin(math.radians(15)), 0])
    centre = np.array([58.5, 20, 16])
    shape = cut(tray((60, 40, 30), 3, 3), cylinder(centre - 10 * axis, axis, 4, 20))
    return tidy(shape), dict(axis=axis, trapped=PI * 16 * 3 / math.cos(math.radians(15)))


def hole_45():
    """The same tray. The hole climbs at 45 degrees as it goes out through the wall."""
    axis = np.array([math.cos(math.radians(45)), 0, math.sin(math.radians(45))])
    centre = np.array([58.5, 20, 15])
    shape = cut(tray((60, 40, 30), 3, 3), cylinder(centre - 8 * axis, axis, 4, 16))
    return tidy(shape), dict(axis=axis, trapped=PI * 16 * 3 / math.cos(math.radians(45)))


def lip_cup():
    """Round cup, opening up, with a lip 4 mm deep all around the inside of the rim."""
    shape = cylinder((0, 0, 0), (0, 0, 1), 25, 40)
    shape = cut(shape, cylinder((0, 0, 3), (0, 0, 1), 22, 33))       # inside of the cup, floor at z=3
    shape = cut(shape, cylinder((0, 0, 35.5), (0, 0, 1), 18, 5))     # the mouth, narrower: lip from z=36 to 40
    return tidy(shape), dict(trapped=PI * (22 ** 2 - 18 ** 2) * 33)


def groove_post():
    """A round post on a plate, with a groove 3 mm deep all the way around the post."""
    shape = fuse(box((-25, -25, 0), (25, 25, 4)), cylinder((0, 0, 4), (0, 0, 1), 10, 40))
    ring = cut(cylinder((0, 0, 20), (0, 0, 1), 12, 6), cylinder((0, 0, 19), (0, 0, 1), 7, 8))
    return tidy(cut(shape, ring)), dict(trapped=PI * (10 ** 2 - 7 ** 2) * 6)


def snap_hook():
    """Tray with a small hook on the inside of the -X wall, 16 mm above the floor."""
    shape = fuse(tray((60, 40, 25), 2, 2), box((2, 15, 18), (4, 25, 21)))
    return tidy(shape), dict(trapped=2 * 10 * 16)


def closed_pocket():
    """A solid cube with a closed hollow inside. Steel in the hollow has no way out at all."""
    return tidy(cut(box((0, 0, 0), (30, 30, 30)), box((10, 10, 10), (20, 20, 20)))), dict(trapped=1000.0)


def tilt_hole():
    """A flat plate 10 mm thick with a round hole drilled through it 30 degrees off square."""
    axis = np.array([math.sin(math.radians(30)), 0, math.cos(math.radians(30))])
    centre = np.array([30, 20, 5])
    shape = cut(box((0, 0, 0), (60, 40, 10)), cylinder(centre - 15 * axis, axis, 5, 30))
    return tidy(shape), dict(axis=axis, trapped=tilt_hole_trapped(5, 10, 30))


def tilt_hole_trapped(radius, thick, degrees, n=1200):
    """Steel in a tilted hole that has plate both over it and under it. Counted on a fine grid.

    At height z the hole is an ellipse. A point is trapped when it is inside the ellipse at its own
    height, outside the ellipse at the top face and outside the ellipse at the bottom face.
    """
    a, b, slope = radius / math.cos(math.radians(degrees)), radius, math.tan(math.radians(degrees))
    reach = a + thick * slope
    x = (np.arange(n) + 0.5) / n * 2 * reach - reach
    y = (np.arange(n // 2) + 0.5) / (n // 2) * 2 * b - b
    X, Y = np.meshgrid(x, y, indexing='ij')
    cell = (2 * reach / n) * (2 * b / (n // 2))
    inside = lambda centre: ((X - centre) / a) ** 2 + (Y / b) ** 2 < 1  # noqa: E731
    top, bottom = inside(thick / 2 * slope), inside(-thick / 2 * slope)
    layers, total = 400, 0.0
    for k in range(layers):
        z = (k + 0.5) / layers * thick - thick / 2
        total += np.count_nonzero(inside(z * slope) & ~top & ~bottom) * cell * thick / layers
    return total


def t_slot():
    """A block with a T-shaped slot along X, open at the top and at both ends."""
    shape = cut(box((0, 0, 0), (40, 30, 20)), box((-1, 12, 8), (41, 18, 21)))    # the stem, open at the top
    shape = cut(shape, box((-1, 7, 8), (41, 23, 13)))                            # the wide part at the bottom
    return tidy(shape), dict(trapped=2 * 5 * 5 * 40)


def blind_compound():
    """A block with a blind round hole going into the +X face at a compound angle: off square both ways."""
    inward = np.array(unit([-1, -0.35, -0.3]))
    mouth = np.array([40, 20, 15])
    shape = cut(box((0, 0, 0), (40, 40, 30)), cylinder(mouth + 14 * inward, -inward, 4, 20))
    return tidy(shape), dict(axis=-inward, trapped=PI * 16 * 14)


def thin_rib():
    """A plate with a rib 0.3 mm thick and 25 mm tall, a 0.3 mm hole down through the plate,
    and a 0.4 mm hole sideways through the rib."""
    shape = fuse(box((0, 0, 0), (40, 40, 3)), box((5, 19.85, 3), (35, 20.15, 28)))
    shape = cut(shape, cylinder((10, 10, -1), (0, 0, 1), 0.15, 5))
    shape = cut(shape, cylinder((20, 19, 15), (0, 1, 0), 0.2, 2))
    return tidy(shape), dict(trapped=PI * 0.2 ** 2 * 0.3)


# ---------------------------------------------------------------- answers

def answer(pieces, side_min, moves_each, caught, two_halves, why, directions=None, tolerance=0.01):
    """The known answer for one part.

    pieces          the smallest correct set, counted by role. An engine may split further.
    side_actions    pieces besides the cavity and the core: the fewest that can work, and how many
                    straight moves each needs (1 = slider or pin, 2 = lifter or stepped piece).
    directions      where the answer is forced, the direction the first move must take (unit vectors,
                    in the STEP file's coordinates). `either_way` means the opposite direction is as good.
    caught_mm3      what a correct engine leaves caught. Steel that truly cannot leave must be here.
    two_halves_mm3  what an engine with only a cavity and a core must leave caught.
    tolerance       share by which a measured volume may differ (curved faces are flat triangles).
    """
    out = dict(pieces=pieces, side_actions=dict(min=side_min, moves_each=moves_each),
               caught_mm3=round(caught, 3), two_halves_mm3=round(two_halves, 3), tolerance=tolerance, why=why)
    if directions:
        out['side_actions'].update(directions)
    return out


def main():
    PARTS.mkdir(exist_ok=True)
    cases, shapes = [], {}
    Z = np.array([0, 0, 1.0])

    def add(name, shape, parts, expect, file=None):
        target = PARTS / (file or f'{name}.step')
        if not target.exists() or file is None:
            write(shape, target)
        cases.append(dict(name=name, step=f'parts/{target.name}', expect=expect,
                          parts=[dict(solid=p['solid'], name=p['name'], pull=unit(p['pull'])) for p in parts],
                          answer=dict(parts=[dict(name=p['name'], **p['answer']) for p in parts])))

    # 1. hole at 15 degrees
    s, info = hole_15()
    shapes['hole-15'] = s
    add('hole-15', s, [dict(solid=0, name='tray', pull=Z, answer=answer(
        dict(cavity=1, core=1, slider=1), 1, 1, 0, info['trapped'],
        'The plug of steel in the hole has wall over it and under it. A round plug in a round hole can only '
        'slide along the hole, so one slider along the hole axis, which lies flat and 15 degrees off the wall normal.',
        dict(dir=[unit(info['axis'])], either_way=True)))],
        'one slider along the hole, 15 degrees off square to the wall; nothing caught')

    # 2. hole at 45 degrees, whole part turned in space so the pull is not along an axis
    s, info = hole_45()
    R = rotation([1, -0.6, 0.3], 37)
    add('hole-45-turned', moved(s, R), [dict(solid=0, name='tray', pull=R @ Z, answer=answer(
        dict(cavity=1, core=1, slider=1), 1, 1, 0, info['trapped'],
        'Same tray, but the hole climbs at 45 degrees to the pull as it goes out through the wall, and the whole '
        'part is turned in space. One slider along the hole axis, 45 degrees from the pull.',
        dict(dir=[unit(R @ info['axis'])], either_way=True)))],
        'one slider along the hole, 45 degrees from the pull; nothing caught; part turned in space')

    # 3. cup with a lip
    s, info = lip_cup()
    add('lip-cup', s, [dict(solid=0, name='cup', pull=Z, answer=answer(
        dict(cavity=1, core=1, lifter=4), 4, 2, 0, info['trapped'],
        'The steel under the lip (a ring 18 to 22 mm from the axis, 33 mm tall) has lip over it and floor under it. '
        'It must first move inward, then up through the mouth. A piece that holds an arc of the 22 mm wall must fit '
        'through the 18 mm mouth after one sideways shift, so it can span at most 2*asin(18/22) = 109.8 degrees: '
        'at least 4 stepped pieces, each with two moves, after the middle of the core has left. '
        'A single straight move cannot work: steel touching the underside of the lip can only start sideways, '
        'and sideways for ever runs into the far wall.'))],
        'inside of the cup cannot leave in one piece: centre first, then at least 4 pieces that step inward and up; nothing caught')

    # 4. groove around a post
    s, info = groove_post()
    shapes['groove-post'] = s
    groove_answer = lambda R=np.eye(3), trapped=info['trapped']: answer(  # noqa: E731
        dict(cavity=1, core=1, slider=2), 2, 1, 0, trapped,
        'The ring of steel in the groove has post over it and under it. A piece that wraps more than half way around '
        'the 7 mm neck cannot slide off it, so at least two sliders, moving square to the post and away from each other.',
        dict(plane_normal=unit(R @ Z), note='first moves lie in the plane square to the post'))
    add('groove-post', s, [dict(solid=0, name='post', pull=Z, answer=groove_answer())],
        'two sliders, one from each side, square to the pull; nothing caught')

    # 5. snap hook inside a wall
    s, info = snap_hook()
    shapes['snap-hook'] = s
    hook_answer = answer(
        dict(cavity=1, core=1, lifter=1), 1, 2, 0, info['trapped'],
        'The steel under the hook (2 x 10 x 16 mm) has hook over it and floor under it, and it is inside the tray, '
        'so it cannot leave sideways in one move: walls all round. One lifter: at least 2 mm away from the wall '
        '(or 10 mm along it), then up along the pull.')
    add('snap-hook', s, [dict(solid=0, name='tray', pull=Z, answer=hook_answer)],
        'one lifter: sideways off the hook, then up; nothing caught')

    # 6. closed pocket
    s, info = closed_pocket()
    add('closed-pocket', s, [dict(solid=0, name='cube', pull=[0.3, 0.2, 0.93], answer=answer(
        dict(cavity=1, core=1), 0, 0, 1000.0, 1000.0,
        'The hollow is closed on every side. Its 1000 mm3 of steel cannot leave by any path and must be listed as '
        'caught. An engine that reports less than 1000 mm3 caught has hidden it or freed it wrongly.', tolerance=0.001))],
        'cavity + core; exactly 1000 mm3 must stay caught')

    # 7 and 8. one part, two pulls
    s, info = tilt_hole()
    shapes['tilt-hole'] = s
    add('tilt-hole-square', s, [dict(solid=0, name='plate', pull=Z, answer=answer(
        dict(cavity=1, core=1, pin=1), 1, 1, 0, info['trapped'],
        'Pulled square to the plate, the hole leans 30 degrees. Most of its steel leaves with one half or the other, '
        'but two thin crescents along the sides of the hole have plate over them and under them. '
        'They touch the round wall, so they can only slide along the hole: one pin along the hole axis, 30 degrees from the pull.',
        dict(dir=[unit(info['axis'])], either_way=True), tolerance=0.03))],
        'one pin along the hole, 30 degrees from the pull; nothing caught')
    add('tilt-hole-along', s, [dict(solid=0, name='plate', pull=info['axis'], answer=answer(
        dict(cavity=1, core=1), 0, 0, 0, 0,
        'The same plate pulled along the hole. Nothing is undercut: cavity and core only, nothing caught, no side actions.'))],
        'the same file pulled along the hole: cavity + core only; nothing caught', file='tilt-hole-square.step')

    # 9. T slot
    s, info = t_slot()
    add('t-slot', s, [dict(solid=0, name='block', pull=Z, answer=answer(
        dict(cavity=1, core=1, slider=1), 1, 1, 0, info['trapped'],
        'The two wings of the T (5 x 5 x 40 mm each) have block over them and under them. They leave along the slot, '
        'either end. One slider can carry both wings; two sliders, or two lifters stepping into the stem, are also right.',
        dict(dir=[[1.0, 0.0, 0.0]], either_way=True)))],
        'at least one slider along the slot; nothing caught')

    # 10. blind hole at a compound angle, part turned in space
    s, info = blind_compound()
    R = rotation([0.2, 1, -0.5], 63)
    add('blind-compound-turned', moved(s, R), [dict(solid=0, name='block', pull=R @ Z, answer=answer(
        dict(cavity=1, core=1, slider=1), 1, 1, 0, info['trapped'],
        'A blind hole 14 mm deep going into a side face, off square both ways (24.7 degrees from the face normal). '
        'The plug can only leave out of the mouth, along the hole: one slider, one direction only.',
        dict(dir=[unit(R @ info['axis'])], either_way=False)))],
        'one slider out along the hole, one way only; nothing caught; part turned in space')

    # 11. dust: thin rib and tiny holes
    s, info = thin_rib()
    add('thin-rib', s, [dict(solid=0, name='plate', pull=Z, answer=answer(
        dict(cavity=1, core=1, pin=1), 1, 1, 0, info['trapped'],
        'The 0.3 mm rib and the 0.3 mm hole down through the plate need nothing: they leave with the halves, and the '
        '225 mm3 rib slot and the hole must not be lost as dust. The 0.4 mm hole sideways through the rib holds a '
        'plug of only 0.038 mm3. It is 0.3 mm thick, far more than dust: it needs a tiny pin along Y, or it must be '
        'listed as caught. An engine that drops it silently is wrong (and the judge will not notice: see the report).',
        dict(dir=[[0.0, 1.0, 0.0]], either_way=True), tolerance=0.15))],
        'thin rib and tiny holes: cavity + core + one tiny pin through the rib; nothing caught')

    # 12. three parts in one file, each with its own pull
    R1, R2 = rotation([1, 0.3, 0.2], 28), rotation([0.1, 1, 0.4], 51)
    compound, builder = TopoDS_Compound(), BRep_Builder()
    builder.MakeCompound(compound)
    builder.Add(compound, shapes['snap-hook'])
    builder.Add(compound, moved(shapes['groove-post'], R1, (140, 0, 0)))
    builder.Add(compound, moved(shapes['tilt-hole'], R2, (0, 140, 0)))
    tilt_axis = np.array([math.sin(math.radians(30)), 0, math.cos(math.radians(30))])
    add('three-parts', compound, [
        dict(solid=0, name='tray', pull=Z, answer=hook_answer),
        dict(solid=1, name='post', pull=R1 @ Z, answer=groove_answer(R1)),
        dict(solid=2, name='plate', pull=R2 @ tilt_axis, answer=answer(
            dict(cavity=1, core=1), 0, 0, 0, 0, 'The tilted-hole plate pulled along its hole, turned in space: nothing needed.')),
    ], 'three parts in one file: a lifter, two sliders, and nothing, each with its own pull')

    (HERE / 'cases.json').write_text(json.dumps(cases, indent=1))
    print(f'{len(cases)} cases written to {HERE}')
    verify(cases)


def verify(cases):
    """Read every file back and check each solid is valid, closed, and meshes to a closed solid."""
    print(f"{'file':<28} {'solid':>5} {'valid':>6} {'shells':>6} {'faces':>6} {'volume mm3':>12} {'mesh mm3':>12} {'triangles':>9}")
    seen, bad = set(), 0
    for case in cases:
        if case['step'] in seen:
            continue
        seen.add(case['step'])
        found = solids_of(read(HERE / case['step']))
        wanted = {p['solid'] for c in cases if c['step'] == case['step'] for p in c['parts']}
        if set(range(len(found))) != wanted:
            bad += 1
            print(f"{case['step']}: holds {len(found)} solids, cases use {sorted(wanted)}")
        for i, solid in enumerate(found):
            valid = BRepCheck_Analyzer(solid).IsValid()
            tri = triangles(solid)
            mesh = from_triangles(tri)
            closed = mesh.status() == manifold3d.Error.NoError and mesh.volume() > 0
            exact = volume(solid)
            ok = valid and closed and abs(mesh.volume() - exact) < 0.005 * exact
            bad += not ok
            print(f"{Path(case['step']).name:<28} {i:>5} {str(valid):>6} {count(solid, TopAbs_SHELL):>6} {count(solid, TopAbs_FACE):>6} "
                  f"{exact:>12.2f} {mesh.volume():>12.2f} {len(tri):>9}{'' if ok else '   <-- PROBLEM'}")
    print('all solids are valid and closed' if not bad else f'{bad} PROBLEMS')
    return bad


if __name__ == '__main__':
    main()
