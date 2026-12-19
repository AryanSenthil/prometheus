"""Family 5: a thin-wall tray, 1 degree of draft everywhere, ribs and a drafted rim.

200 x 140 x 32 mm, 1.4 mm wall and floor, 8 mm corner radius. The walls lean out 1 degree going up (+Z), inside and
outside; a 5 mm rim flange runs round the top with its outer edge drafted 1 degree the same way; five ribs on the
floor (three along X, two along Y), 12 mm tall, 1.2 mm thick at the root and 0.8 mm at the top (about 1 degree a
side). The engineer pulls +Z. Built in: no undercut at all. It is the control: a correct answer is nothing caught,
and anything caught is a false alarm (thin drafted walls against a grid are where those come from).
"""
from shapes import cut, drafted_block, fuse_all, loft, rounded_rect_wire, tidy, write

L, W, H, WALL, R = 200.0, 140.0, 32.0, 1.4, 8.0
DRAFT = 1.0
RIM = 5.0, 1.5                  # rim width and thickness
RIB_H, RIB_ROOT, RIB_TOP = 12.0, 1.2, 0.8


def _rib(x0, y0, x1, y1, along_x):
    """A rib on the floor: footprint (x0..x1, y0..y1) at the root, thinner at the top across its length."""
    z0, z1 = WALL - 0.1, WALL + RIB_H
    t = (RIB_ROOT - RIB_TOP) / 2
    lo = rounded_rect_wire(x0, y0, x1, y1, 0, z0)
    hi = rounded_rect_wire(x0, y0 + t, x1, y1 - t, 0, z1) if along_x else rounded_rect_wire(x0 + t, y0, x1 - t, y1, 0, z1)
    return loft([lo, hi])


def tray():
    outer = drafted_block(0, 0, L, W, 0, H, R, DRAFT)
    rim_w, rim_t = RIM
    rim = drafted_block(-rim_w, -rim_w, L + rim_w, W + rim_w, H - rim_t, H, R + rim_w, DRAFT)
    s = fuse_all(outer, [rim])
    inner = drafted_block(WALL, WALL, L - WALL, W - WALL, WALL, H + 1.0, R - WALL, DRAFT)
    s = cut(s, inner)
    ribs = []
    for y in (35.0, 70.0, 105.0):
        ribs.append(_rib(0.6, y - RIB_ROOT / 2, L - 0.6, y + RIB_ROOT / 2, True))
    for x in (L / 3, 2 * L / 3):
        ribs.append(_rib(x - RIB_ROOT / 2, 0.6, x + RIB_ROOT / 2, W - 0.6, False))
    s = fuse_all(s, ribs)
    return tidy(s)


def make(out):
    s = tray()
    path = out / 'tray.step'
    info = write(s, path)
    return dict(name='tray', step=path.name, family='thin-wall tray with draft',
                expect='pull +Z; nothing caught: every wall, rib and the rim lean 1 degree toward +Z',
                parts=[dict(solid=0, name='part', pull=[0.0, 0.0, 1.0])],
                undercuts=[], expected_lumps=dict(low=0, high=0), **info)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'families'
    out.mkdir(parents=True, exist_ok=True)
    print(make(out))
