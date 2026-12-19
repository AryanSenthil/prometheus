"""Small Open CASCADE helpers for the synthetic part families (boxes, cylinders, cones, lofts, fillets, booleans,
STEP write with a read-back check). Self-contained on purpose: the older generators reach into
swarm/hard-parts/hard-f/make_parts.py, which also pulls in the judge; these need only OCP."""
import math
from pathlib import Path

from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire,
                                BRepBuilderAPI_Transform)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeRevol
from OCP.GC import GC_MakeArcOfCircle
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec


def box(lo, hi):
    return BRepPrimAPI_MakeBox(gp_Pnt(*map(float, lo)), gp_Pnt(*map(float, hi))).Shape()


def cylinder(start, direction, radius, length):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*map(float, start)), gp_Dir(*map(float, direction))),
                                    float(radius), float(length)).Shape()


def cone(start, direction, r0, r1, length):
    return BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(*map(float, start)), gp_Dir(*map(float, direction))),
                                float(r0), float(r1), float(length)).Shape()


def compound(shapes):
    comp, builder = TopoDS_Compound(), BRep_Builder()
    builder.MakeCompound(comp)
    for s in shapes:
        builder.Add(comp, s)
    return comp


def cut(a, b):
    return BRepAlgoAPI_Cut(a, b).Shape()


def fuse(a, b):
    return BRepAlgoAPI_Fuse(a, b).Shape()


def cut_all(base, tools):
    """One boolean against all tools at once (much faster than one cut each)."""
    return cut(base, compound(tools)) if tools else base


def fuse_all(base, tools):
    for t in tools:
        base = fuse(base, t)
    return base


def edges(shape):
    out, ex = [], TopExp_Explorer(shape, TopAbs_EDGE)
    while ex.More():
        out.append(TopoDS.Edge(ex.Current()))
        ex.Next()
    return out


def fillet(shape, radius, pick=None):
    """Round the edges `pick(edge)` accepts (all edges when pick is None)."""
    f = BRepFilletAPI_MakeFillet(shape)
    n = 0
    for e in edges(shape):
        if pick is None or pick(e):
            f.Add(float(radius), e)
            n += 1
    return f.Shape() if n else shape


def edge_box(e):
    """Axis-aligned bounds of an edge: (xmin, ymin, zmin, xmax, ymax, zmax)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.Add_s(e, b)
    lo, hi = b.CornerMin(), b.CornerMax()
    return lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()


def rounded_rect_wire(x0, y0, x1, y1, r, z):
    """A closed wire: rectangle with corner radius r, in the plane z. r = 0 gives sharp corners."""
    if r <= 0:
        poly = BRepBuilderAPI_MakePolygon()
        for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            poly.Add(gp_Pnt(p[0], p[1], z))
        poly.Close()
        return poly.Wire()
    w = BRepBuilderAPI_MakeWire()
    corners = [((x1 - r, y0 + r), -90.0), ((x1 - r, y1 - r), 0.0), ((x0 + r, y1 - r), 90.0), ((x0 + r, y0 + r), 180.0)]
    pts = []
    for (cx, cy), a0 in corners:
        a = [math.radians(a0 + d) for d in (0.0, 45.0, 90.0)]
        pts.append([gp_Pnt(cx + r * math.cos(t), cy + r * math.sin(t), z) for t in a])
    for i, (p0, pm, p1) in enumerate(pts):
        w.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(p0, pm, p1).Value()).Edge())
        nxt = pts[(i + 1) % 4][0]
        w.Add(BRepBuilderAPI_MakeEdge(p1, nxt).Edge())
    return w.Wire()


def loft(wires, ruled=True):
    """A solid through closed wires (bottom to top)."""
    t = BRepOffsetAPI_ThruSections(True, ruled)
    for w in wires:
        t.AddWire(w)
    t.Build()
    return t.Shape()


def drafted_block(x0, y0, x1, y1, z0, z1, r, deg, grow_up=True):
    """A block whose four sides lean by `deg` degrees: the footprint grows (grow_up) or shrinks going up +Z.
    Corner radius r at z0 (it changes with the offset so the walls stay at one draft)."""
    d = (z1 - z0) * math.tan(math.radians(deg)) * (1 if grow_up else -1)
    lo = rounded_rect_wire(x0, y0, x1, y1, r, z0)
    hi = rounded_rect_wire(x0 - d, y0 - d, x1 + d, y1 + d, max(r + d, 0.0) if r > 0 else 0.0, z1)
    return loft([lo, hi])


def revolved(profile):
    """A solid of revolution about Z from a closed profile in the XZ plane: items are points (x, z), or
    ('arc', centre, radius, a0, a1) for a circular arc in degrees (it starts where the last item ended)."""
    def edge_line(p, q):
        return BRepBuilderAPI_MakeEdge(gp_Pnt(p[0], 0, p[1]), gp_Pnt(q[0], 0, q[1])).Edge()

    w, last = BRepBuilderAPI_MakeWire(), None
    pts = []
    for item in profile + [profile[0]]:
        if isinstance(item, tuple) and item and item[0] == 'arc':
            _, c, r, a0, a1 = item
            p3 = [gp_Pnt(c[0] + r * math.cos(math.radians(a)), 0, c[1] + r * math.sin(math.radians(a)))
                  for a in (a0, (a0 + a1) / 2, a1)]
            w.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(*p3).Value()).Edge())
            last = (p3[2].X(), p3[2].Z())
        else:
            if last is not None and (abs(last[0] - item[0]) > 1e-9 or abs(last[1] - item[1]) > 1e-9):
                w.Add(edge_line(last, item))
            last = item
    face = BRepBuilderAPI_MakeFace(w.Wire()).Face()
    return BRepPrimAPI_MakeRevol(face, gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 2 * math.pi).Shape()


def moved(shape, shift=(0, 0, 0), axis=None, degrees=0.0, about=(0, 0, 0)):
    t = gp_Trsf()
    if axis is not None and degrees:
        t.SetRotation(gp_Ax1(gp_Pnt(*map(float, about)), gp_Dir(*map(float, axis))), math.radians(degrees))
    s = gp_Trsf()
    s.SetTranslation(gp_Vec(*map(float, shift)))
    return BRepBuilderAPI_Transform(shape, s.Multiplied(t), True).Shape()


def solids_of(shape):
    found, ex = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        found.append(ex.Current())
        ex.Next()
    return found


def tidy(shape):
    """Join faces on the same surface; there must be exactly one solid inside."""
    unify = ShapeUpgrade_UnifySameDomain(shape, True, True, True)
    unify.Build()
    found = solids_of(unify.Shape())
    if len(found) != 1:
        raise ValueError(f'expected one solid, got {len(found)}')
    return found[0]


def count(shape, kind=TopAbs_FACE):
    n, ex = 0, TopExp_Explorer(shape, kind)
    while ex.More():
        n += 1
        ex.Next()
    return n


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def write(shape, path):
    """Write one solid to STEP, then read it back: one solid, valid, same volume within 0.1 %."""
    if not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError(f'{path}: the solid is not valid before writing')
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot write {path}')
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot read back {path}')
    reader.TransferRoots()
    back = solids_of(reader.OneShape())
    if len(back) != 1 or not BRepCheck_Analyzer(back[0]).IsValid():
        raise ValueError(f'{path}: read back {len(back)} solids, or an invalid one')
    v0, v1 = volume(shape), volume(back[0])
    if abs(v1 - v0) > 1e-3 * abs(v0):
        raise ValueError(f'{path}: volume {v0:.1f} written, {v1:.1f} read back')
    return dict(faces=count(back[0]), mm3=round(v1, 1), bytes=Path(path).stat().st_size)
