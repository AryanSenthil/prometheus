"""Family 2: a connector insert with 50 pin seats, each with a retention ledge, about 75,000 triangles.

Two rows of 25 round contact seats at 2.54 mm pitch run along Z through the block: a contact cavity from the bottom
with a chamfered lead-in, a 45 degree step down to the pin bore, and a chamfered lead-in at the top. Every seat has a
lance window cut in from the nearest long outer wall at mid height: the contact's lance springs into it and its top
face is the retention ledge. Pulled +Z (the seats and bores are straight along Z), the steel that forms each window
between the outer wall and the seat has part above and below it: 50 undercuts. One comb slider per side (-Y for
the row at y = 3.5, +Y for the row at y = 10.5) frees a whole row. Mounting ears with round-edged holes and four standoffs
under the block pull straight.
"""
import math

from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire
from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
from OCP.GC import GC_MakeArcOfCircle
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt

from shapes import box, cut, cut_all, cylinder, edge_box, fillet, fuse_all, moved, tidy, write

L, W, H = 70.0, 14.0, 12.0
PITCH, N = 2.54, 25
ROWS = (3.5, 10.5)
RC, RB = 0.85, 0.5           # contact cavity and pin bore radii
CH_B, CH_T = 0.3, 0.3        # 45 degree lead-in chamfers at the bottom and at the top
ZC = 8.0                     # top of the contact cavity
WIN = (0.6, 4.0, 6.0)        # lance window half width, bottom, top


def _revolved(profile):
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


def _seat_cutter():
    """The negative of one seat, from z = -0.5 to H + 0.5: chamfered lead-in at the bottom into the contact cavity,
    a 45 degree step to the pin bore, chamfered lead-in at the top."""
    return _revolved([(0, -0.5), (RC + CH_B, -0.5), (RC + CH_B, 0), (RC, CH_B), (RC, ZC), (RB, ZC + RC - RB),
                      (RB, H - CH_T), (RB + CH_T, H), (RB + CH_T, H + 0.5), (0, H + 0.5)])


def _ear_hole_cutter(r=1.3, rho=0.4, t=3.0):
    """A hole through a mounting ear 0 <= z <= t, rounded (radius rho) where it meets both faces."""
    return _revolved([(0, -0.5), (r + rho, -0.5), (r + rho, 0), ('arc', (r + rho, rho), rho, 270, 180),
                      (r, t - rho), ('arc', (r + rho, t - rho), rho, 180, 90), (r + rho, t + 0.5), (0, t + 0.5)])


def seats():
    return [(4.5 + i * PITCH, y) for y in ROWS for i in range(N)]


def insert():
    def vertical(e):
        x0, y0, z0, x1, y1, z1 = edge_box(e)
        return (x1 - x0) < 1e-6 and (y1 - y0) < 1e-6 and (z1 - z0) > H - 1e-3
    body = fillet(box((0, 0, 0), (L, W, H)), 1.0, vertical)
    adds = [box((-8, 2, 0), (0.5, 12, 3)), box((L - 0.5, 2, 0), (L + 8, 12, 3))]      # mounting ears
    def foot_edge(e):
        x0, y0, z0, x1, y1, z1 = edge_box(e)
        return abs(z0 + 0.6) < 1e-6 and abs(z1 + 0.6) < 1e-6
    adds += [fillet(cylinder((x, W / 2, -0.6), (0, 0, 1), 1.0, 0.7), 0.25, foot_edge)       # standoffs, rounded feet
             for x in (1.8, 24.0, 46.0, L - 1.8)]
    body = fuse_all(body, adds)
    cutter = _seat_cutter()
    tools = [moved(cutter, (x, y, 0)) for x, y in seats()]
    tools += [moved(_ear_hole_cutter(), (x, W / 2, 0)) for x in (-4.0, L + 4.0)]    # ear holes
    body = cut_all(body, tools)
    hw, z0, z1 = WIN
    windows = []
    for x, y in seats():
        if y < W / 2:
            windows.append(box((x - hw, -1, z0), (x + hw, y, z1)))
        else:
            windows.append(box((x - hw, y, z0), (x + hw, W + 1, z1)))
    body = cut_all(body, windows)
    return tidy(body)


def make(out):
    s = insert()
    path = out / 'connector-insert.step'
    info = write(s, path)
    hw, z0, z1 = WIN
    undercuts = []
    for x, y in seats():
        low = y < W / 2
        undercuts.append(dict(kind='lance window (retention ledge)', at=[round(x, 3), (y - RC) / 2 if low else (W + y + RC) / 2,
                                                                         (z0 + z1) / 2],
                              caught_on='+Z', way_out=dict(tool='slider', dir=[0, -1 if low else 1, 0]),
                              mm3_about=round(2 * hw * (z1 - z0) * ((y - RC) if low else (W - y - RC)), 1)))
    return dict(name='connector-insert', step=path.name, family='connector insert',
                expect='pull +Z; caught: 50 lance-window lumps, 25 along each long wall; a comb slider -Y frees the '
                       'row at y = 3.5 and a comb slider +Y the row at y = 10.5; seats, bores, ears and standoffs '
                       'pull straight',
                parts=[dict(solid=0, name='part', pull=[0.0, 0.0, 1.0])],
                undercuts=undercuts, expected_lumps=dict(low=50, high=50), **info)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'families'
    out.mkdir(parents=True, exist_ok=True)
    print(make(out))
