"""Family 4: a gear-pump housing with a bore across the pull and side ports.

A 90 x 70 x 40 mm block on a bolting flange. The figure-eight gear chamber is sunk from the top face and the two
shaft bores go down through the floor, all along Z, so the engineer pulls +Z (cover face up). Built in:
- six blind cover-bolt holes and two dowel holes from the top, four flange holes: all straight along Z;
- UNDERCUT: the inlet port, a 12 mm bore with a counterbored fitting seat, through a round boss on the -Y face into
  the chamber: a slider moving -Y frees it;
- UNDERCUT: the outlet port, the same on the +Y face: a slider moving +Y;
- UNDERCUT: the relief-valve bore, 8 mm, blind, 55 mm deep from the +X face, across the pull: a slider moving +X
  (a long core pin on it). It breaks 1 mm into the outlet bore (relief z 16..24, outlet z 23..35), as a relief
  passage does in a real pump, so the two side cores meet and their steel is one connected caught region: expect
  2 lumps (inlet; outlet with relief), freed by 3 sliders. (Found by the quick mold, not planned; kept.)
- Not an undercut, a wart: the four flange holes (r 4.5 at x -4 and 94) nick the body sides 0.5 mm, leaving small
  blind notches that open downward.
"""
from shapes import box, cut, cylinder, edge_box, fillet, fuse_all, tidy, write

L, W, H = 90.0, 70.0, 40.0
GEARS = ((33.0, 35.0), (57.0, 35.0))
R_GEAR, FLOOR = 16.0, 18.0
ZP = 29.0                       # port axis height (middle of the chamber)
RELIEF = dict(y=58.0, z=20.0, r=4.0, deep=55.0)


def _vertical(h):
    def pick(e):
        x0, y0, z0, x1, y1, z1 = edge_box(e)
        return (x1 - x0) < 1e-6 and (y1 - y0) < 1e-6 and (z1 - z0) > h - 1e-3
    return pick


def housing():
    body = fillet(box((0, 0, 0), (L, W, H)), 6.0, _vertical(H))
    flange = fillet(box((-10, 10, 0), (L + 10, W - 10, 8)), 4.0, _vertical(8))
    bosses = [cylinder((45, 0.5, ZP), (0, -1, 0), 10.5, 8.5), cylinder((45, W - 0.5, ZP), (0, 1, 0), 10.5, 8.5)]
    body = tidy(fuse_all(body, [flange] + bosses))
    tools = [cylinder((x, y, FLOOR), (0, 0, 1), R_GEAR, H) for x, y in GEARS]               # gear chamber
    tools += [cylinder((x, y, -1), (0, 0, 1), 6.0, FLOOR + 2) for x, y in GEARS]            # shaft bores
    tools += [cylinder((x, y, H - 15), (0, 0, 1), 2.1, 16) for x, y in
              ((12, 12), (45, 8), (78, 12), (12, 58), (45, 62), (78, 58))]                  # cover bolts
    tools += [cylinder((x, 35, H - 10), (0, 0, 1), 2.0, 11) for x in (8.0, 82.0)]           # dowels
    tools += [cylinder((x, y, -1), (0, 0, 1), 4.5, 10) for x in (-4.0, L + 4.0) for y in (18.0, 52.0)]  # flange
    for t in tools:                     # one at a time: these tools overlap one another
        body = cut(body, t)
    ports = [cylinder((45, -9, ZP), (0, 1, 0), 6.0, 9 + 30), cylinder((45, -9, ZP), (0, 1, 0), 8.5, 9 + 3.0 - 8),
             cylinder((45, W + 9, ZP), (0, -1, 0), 6.0, 9 + 30), cylinder((45, W + 9, ZP), (0, -1, 0), 8.5, 9 + 3.0 - 8)]
    r = RELIEF
    ports.append(cylinder((L + 1, r['y'], r['z']), (-1, 0, 0), r['r'], r['deep'] + 1))
    for t in ports:
        body = cut(body, t)
    return tidy(body)


def make(out):
    s = housing()
    path = out / 'pump-housing.step'
    info = write(s, path)
    r = RELIEF
    undercuts = [
        dict(kind='inlet port', at=[45.0, -4.0, ZP], caught_on='+Z', way_out=dict(tool='slider', dir=[0, -1, 0]),
             why='12 mm bore with a 17 mm counterbore through the -Y boss into the chamber'),
        dict(kind='outlet port', at=[45.0, W + 4.0, ZP], caught_on='+Z', way_out=dict(tool='slider', dir=[0, 1, 0]),
             why='the same on the +Y face; the relief bore breaks 1 mm into it'),
        dict(kind='relief-valve bore', at=[L - r['deep'] / 2, r['y'], r['z']], caught_on='+Z',
             way_out=dict(tool='slider', dir=[1, 0, 0]), why='8 mm blind bore 55 mm deep from the +X face, '
             'breaking 1 mm into the outlet bore')]
    return dict(name='pump-housing', step=path.name, family='gear-pump housing',
                expect='pull +Z; caught: inlet port (-Y slider) and, as one region, the outlet port (+Y slider) with '
                       'the relief bore (+X slider) that breaks 1 mm into it; gear chamber, shaft bores, bolt, dowel '
                       'and flange holes pull straight',
                parts=[dict(solid=0, name='part', pull=[0.0, 0.0, 1.0])],
                undercuts=undercuts, expected_lumps=dict(low=2, high=3), **info)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'families'
    out.mkdir(parents=True, exist_ok=True)
    print(make(out))
