"""Make the round end cap from the owner's tooling-concept drawing (six steps: side core, halves A and B,
centre pin, five narrow segments, five wide segments).

    python make_endcap.py        writes endcap.step next to this file and checks it reads back as one closed solid

In the style of swarm/hard-parts/hard-f/make_parts.py: built from cylinders and boxes with Open CASCADE.

The part, in file axes (mm), axis along Z:
- a round cap, outside radius 20, 30 tall; the closed end is at the top (z 27 to 30), the open end at z = 0
  (the drawing's centre pin withdraws downwards, out of the open end);
- the bore, radius 16 (wall 4 mm);
- a port window through the wall at 0 deg (+X): 8 wide (Y -4..4), 8 tall (z 12..20). It needs the side core;
- ten detent pockets in the bore wall at the open end, one per segment, every 36 deg starting at 0 deg:
  1.5 mm deep into the wall (radius 16 to 17.5), 5 mm wide, z 2 to 6. Steel in a pocket has bore wall
  under it (z 0..2) and over it, so it cannot leave along the axis: the core has to collapse inward.
- not modelled: the flutes on the outside and their ridges at 90 and 270 deg (the drawing's split line),
  the support ring (it is tooling, not part), gate.
"""
import math
import sys
from pathlib import Path

import manifold3d
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]                       # the worktree: prometheus/demo/usecases/endcap -> root
sys.path.insert(0, str(ROOT / 'swarm' / 'hard-parts' / 'hard-f'))
from make_parts import read, triangles        # noqa: E402  (reuse the hard parts' reader and mesher)
sys.path.insert(0, str(ROOT / 'swarm' / 'judge'))
from solids import from_triangles             # noqa: E402

R_OUT, R_BORE, HEIGHT, TOP = 20.0, 16.0, 30.0, 3.0
WINDOW = dict(y=4.0, z0=12.0, z1=20.0)
POCKET = dict(depth=1.5, width=5.0, z0=2.0, z1=6.0, count=10)


def box(lo, hi):
    return BRepPrimAPI_MakeBox(gp_Pnt(*map(float, lo)), gp_Pnt(*map(float, hi))).Shape()


def cylinder(start, direction, radius, length):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*map(float, start)), gp_Dir(*map(float, direction))),
                                    float(radius), float(length)).Shape()


def cut(a, b):
    return BRepAlgoAPI_Cut(a, b).Shape()


def turned_about_z(shape, degrees):
    t = gp_Trsf()
    t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), math.radians(degrees))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def solids_of(shape):
    found, explorer = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def tidy(shape):
    unify = ShapeUpgrade_UnifySameDomain(shape, True, True, True)
    unify.Build()
    found = solids_of(unify.Shape())
    if len(found) != 1:
        raise ValueError(f'expected one solid, got {len(found)}')
    return found[0]


def end_cap():
    shape = cylinder((0, 0, 0), (0, 0, 1), R_OUT, HEIGHT)
    shape = cut(shape, cylinder((0, 0, -1), (0, 0, 1), R_BORE, HEIGHT - TOP + 1))          # bore, open at z = 0
    shape = cut(shape, box((R_BORE - 1, -WINDOW['y'], WINDOW['z0']), (R_OUT + 1, WINDOW['y'], WINDOW['z1'])))
    half = POCKET['width'] / 2
    for k in range(POCKET['count']):
        pocket = box((R_BORE - 0.5, -half, POCKET['z0']), (R_BORE + POCKET['depth'], half, POCKET['z1']))
        shape = cut(shape, turned_about_z(pocket, 360.0 / POCKET['count'] * k))
    return tidy(shape)


def write(shape, path):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot write {path}')


def main():
    path = HERE / 'endcap.step'
    write(end_cap(), path)
    found = solids_of(read(path))
    solid = found[0]
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid, props)
    mesh = from_triangles(triangles(solid))
    closed = mesh.status() == manifold3d.Error.NoError and mesh.volume() > 0
    faces, explorer = 0, TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        faces += 1
        explorer.Next()
    print(f'{path.name}: {len(found)} solid, valid {BRepCheck_Analyzer(solid).IsValid()}, closed mesh {closed}, '
          f'{faces} faces, volume {props.Mass():.1f} mm3 (mesh {mesh.volume():.1f})')


if __name__ == '__main__':
    main()
