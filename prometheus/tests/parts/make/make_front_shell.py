"""Family 1: a clamshell front shell (a handheld device's front half), about 40,000 triangles.

The cosmetic front face is the outside of the floor (z = 0); the inside opens toward +Z, so the engineer pulls +Z:
the cavity forms the outside, the core the inside. Built in:
- a lens window through the front face, with a lens seat stepped in from the inside (both straight along Z);
- a speaker grille of small round holes through the front face (straight along Z);
- six screw bosses with pilot holes, the middle two with gussets (straight along Z);
- a tongue on the rim for the clamshell joint (straight along Z);
- UNDERCUT: four snap hooks standing above the rim, each barb pointing inward: the steel under each barb, down to
  the floor, is caught on +Z; a lifter moving inward (away from its wall) frees it;
- UNDERCUT: two round button holes through the +Y wall: a slider moving +Y frees both;
- UNDERCUT: a USB-C style slot through the -X wall: a slider moving -X frees it.
"""
from shapes import box, cut, cut_all, cylinder, edge_box, fillet, fuse_all, rounded_rect_wire, tidy, write

L, W, H, WALL = 150.0, 74.0, 18.0, 1.8
GRILLE = (11, 11)        # holes in x and y; the main knob for the triangle count


def _vertical(h):
    def pick(e):
        x0, y0, z0, x1, y1, z1 = edge_box(e)
        return (x1 - x0) < 1e-6 and (y1 - y0) < 1e-6 and (z1 - z0) > h - 1e-3
    return pick


def _at_z(z):
    def pick(e):
        x0, y0, z0, x1, y1, z1 = edge_box(e)
        return abs(z0 - z) < 1e-6 and abs(z1 - z) < 1e-6
    return pick


def _prism_from_wire(wire, height):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire).Face(), gp_Vec(0, 0, height)).Shape()


def shell():
    outer = fillet(box((0, 0, 0), (L, W, H)), 8.0, _vertical(H))
    outer = fillet(outer, 3.0, _at_z(0.0))
    inner = fillet(box((WALL, WALL, WALL), (L - WALL, W - WALL, H + 5)), 8.0 - WALL, _vertical(H + 5 - WALL))
    inner = fillet(inner, 1.2, _at_z(WALL))
    s = cut(outer, inner)

    adds = []
    # rim tongue: the inner half of the wall, 1 mm proud of the rim, all round (a ring of two rounded rectangles)
    t_out = _prism_from_wire(rounded_rect_wire(WALL / 2, WALL / 2, L - WALL / 2, W - WALL / 2, 8.0 - WALL / 2, H - 0.2), 1.2)
    t_in = _prism_from_wire(rounded_rect_wire(WALL - 0.05, WALL - 0.05, L - WALL + 0.05, W - WALL + 0.05,
                                              8.0 - WALL + 0.05, H - 0.5), 2.0)   # 0.05 mm inside the wall: no ledge
    adds.append(cut(t_out, t_in))
    # screw bosses: corners merge into the wall corners; middle pair with gussets to the long walls
    bosses = [(11, 11), (139, 11), (11, 63), (139, 63), (95, 9.5), (95, 64.5)]
    for x, y in bosses:
        adds.append(cylinder((x, y, WALL - 0.3), (0, 0, 1), 3.0, H - 1.0 - WALL + 0.3))
    for x, y in bosses[4:]:
        y0, y1 = (WALL - 0.3, y) if y < W / 2 else (y, W - WALL + 0.3)
        adds.append(box((x - 0.45, y0, WALL - 0.3), (x + 0.45, y1, 12.0)))
        adds.append(box((x - 6.0, y - 0.45, WALL - 0.3), (x + 6.0, y + 0.45, 8.0)))
    # stiffening ribs on the inside of the floor, between the lens and the grille
    for y in (20.0, 37.0, 54.0):
        adds.append(box((84.0, y - 0.45, WALL - 0.3), (98.0, y + 0.45, 5.0)))
    # snap hooks: arm 1.4 thick standing 1.5 mm off the wall, rising 3 mm above the rim, barb pointing inward
    hooks = []
    for xc in (45.0, 115.0):
        for side in (-1, 1):
            if side < 0:     # the -Y wall: arm at y 3.3..4.7, barb toward +Y
                arm = box((xc - 4, WALL + 1.5, WALL - 0.3), (xc + 4, WALL + 2.9, H + 3.0))
                barb = box((xc - 4, WALL + 2.8, H + 0.6), (xc + 4, WALL + 4.0, H + 2.2))
            else:            # the +Y wall: mirror
                arm = box((xc - 4, W - WALL - 2.9, WALL - 0.3), (xc + 4, W - WALL - 1.5, H + 3.0))
                barb = box((xc - 4, W - WALL - 4.0, H + 0.6), (xc + 4, W - WALL - 2.8, H + 2.2))
            adds += [arm, barb]
            hooks.append(dict(x=xc, wall='-Y' if side < 0 else '+Y'))
    s = fuse_all(s, adds)

    holes = []
    for x, y in bosses:                                   # pilot holes, blind, from the top of each boss
        holes.append(cylinder((x, y, WALL + 1.0), (0, 0, 1), 1.1, H))
    win = _prism_from_wire(rounded_rect_wire(20, 15, 80, 59, 4.0, -1.0), WALL + 2.0)        # lens window
    seat = _prism_from_wire(rounded_rect_wire(18.5, 13.5, 81.5, 60.5, 5.0, WALL - 0.8), 2.0)  # lens seat ledge
    holes += [win, seat]
    gx, gy = GRILLE                                       # speaker grille
    for i in range(gx):
        for j in range(gy):
            holes.append(cylinder((104 + i * 3.2, 24 + j * 3.2, -1), (0, 0, 1), 0.65, WALL + 2))
    s = cut_all(s, holes)
    sides = []
    for x in (70.0, 82.0):                                # button holes through the +Y wall
        sides.append(cylinder((x, W + 1, 9.0), (0, -1, 0), 2.5, WALL + 3))
    usb = [box((-1, 37 - 3.4, 7.0), (WALL + 1.5, 37 + 3.4, 10.2)),      # USB-C slot through the -X wall
           cylinder((-1, 37 - 3.4, 8.6), (1, 0, 0), 1.6, WALL + 2.5),
           cylinder((-1, 37 + 3.4, 8.6), (1, 0, 0), 1.6, WALL + 2.5)]
    for h in sides + usb:
        s = cut(s, h)
    return tidy(s), hooks


def make(out):
    s, hooks = shell()
    path = out / 'front-shell.step'
    info = write(s, path)
    undercuts = []
    for h in hooks:
        inward = [0, 1, 0] if h['wall'] == '-Y' else [0, -1, 0]
        y = WALL + 3.4 if h['wall'] == '-Y' else W - WALL - 3.4
        undercuts.append(dict(kind='snap hook', at=[h['x'], y, (WALL + H) / 2], caught_on='+Z',
                              way_out=dict(tool='lifter', dir=inward),
                              why='the barb overhangs inward 1.2 mm above the rim; the air under it reaches the floor'))
    undercuts.append(dict(kind='button holes (2)', at=[76.0, W - WALL / 2, 9.0], caught_on='+Z',
                          way_out=dict(tool='slider', dir=[0, 1, 0]), why='two round holes through the +Y wall, '
                          'one slider frees both (they may show as two lumps)'))
    undercuts.append(dict(kind='USB-C slot', at=[WALL / 2, 37.0, 8.6], caught_on='+Z',
                          way_out=dict(tool='slider', dir=[-1, 0, 0]), why='a slot through the -X wall'))
    return dict(name='front-shell', step=path.name, family='clamshell front shell',
                expect='pull +Z; caught: 4 snap-hook lumps (lifters inward), the 2 button holes (+Y slider, one or two '
                       'lumps) and the USB slot (-X slider); the lens window, grille, bosses and tongue pull straight',
                parts=[dict(solid=0, name='part', pull=[0.0, 0.0, 1.0])],
                undercuts=undercuts, expected_lumps=dict(low=7, high=8), **info)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'families'
    out.mkdir(parents=True, exist_ok=True)
    print(make(out))
