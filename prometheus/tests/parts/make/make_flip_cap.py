"""Family 3: a threaded round cap with a living-hinge flip-top lid, molded open.

The body is a 30 mm round cap opening toward -Z (the bottle side), with a dispensing spout on its deck and grip ribs
round its skirt. The lid is molded open beside it (turned 180 degrees about the hinge), so its inside faces +Z; a
0.4 mm thick living hinge joins the deck edge to the lid. The engineer pulls along Z (+Z here): the body's inside
is formed from below, the lid's inside from above.
Built in:
- UNDERCUT: the thread inside the body, modelled as three closed rings with sloped flanks (not a helix: a real
  thread would come off an unscrewing core; rings are what a collapsible core or a strip-off would face). The steel
  between consecutive rings, and between the top ring and the deck, is caught on Z: three annular lumps;
- UNDERCUT: the snap bead inside the lid skirt, 0.5 mm deep: the steel under it is caught on Z (one annular lump),
  normally stripped (bumped) off the core;
- the spout, the seal plug in the lid, the grip ribs, the thumb tab and the hinge all pull straight.
"""
import math

from shapes import box, cut, cut_all, cylinder, fuse_all, moved, revolved, tidy, write

R, HB, DECK = 15.0, 16.0, 1.5         # body radius, height, deck thickness
RI = 13.2                             # bore radius
RINGS = (2.5, 5.5, 8.5)               # bottom of each thread ring
LID = (32.0, 0.0)                     # lid centre, molded open beside the body


def _thread_ring(z0):
    """A closed thread ring inside the bore: root at r = 13.4 (in the wall), crest at r = 12.3, 1 mm tall at the
    root and 0.5 mm at the crest (sloped flanks)."""
    return revolved([(12.3, z0 + 0.25), (13.4, z0), (13.4, z0 + 1.0), (12.3, z0 + 0.75)])


def cap():
    body = cut(cylinder((0, 0, 0), (0, 0, 1), R, HB), cylinder((0, 0, -1), (0, 0, 1), RI, HB - DECK + 1))
    adds = [_thread_ring(z) for z in RINGS]
    adds.append(cut(cylinder((0, 0, HB - 0.5), (0, 0, 1), 3.5, 4.0), cylinder((0, 0, HB - 1), (0, 0, 1), 2.5, 6)))  # spout
    for k in range(36):                                          # grip ribs, none in the hinge sector
        a = k * 10.0
        if a <= 30.0 or a >= 330.0:
            continue
        adds.append(moved(box((R - 0.2, -0.4, 1.0), (R + 0.7, 0.4, HB - 1.0)), axis=(0, 0, 1), degrees=a))
    # living hinge: 0.4 mm web level with the deck top, from the body deck to the lid plate
    adds.append(box((13.0, -6.0, HB - 0.4), (19.5, 6.0, HB)))
    lx, ly = LID
    lid = cylinder((lx, ly, HB - DECK), (0, 0, 1), R, DECK)                          # lid plate, top face down
    skirt = cut(cylinder((lx, ly, HB - 0.1), (0, 0, 1), R, 4.1), cylinder((lx, ly, HB - 1), (0, 0, 1), 13.5, 6))
    bead = moved(revolved([(13.0, 18.6), (13.6, 18.4), (13.6, 19.5), (13.0, 19.3)]), (lx, ly, 0))   # 0.5 mm inward
    plug = cut(cylinder((lx, ly, HB - 0.1), (0, 0, 1), 2.45, 3.6), cylinder((lx, ly, HB), (0, 0, 1), 1.9, 4))
    tab = box((lx + R - 1.0, -4.0, HB - DECK), (lx + R + 3.0, 4.0, HB))
    lid = fuse_all(lid, [skirt, bead, plug, tab])
    adds.append(lid)
    body = fuse_all(body, adds)
    body = cut_all(body, [cylinder((0, 0, HB - DECK - 1), (0, 0, 1), 2.5, DECK + 6)])      # orifice through the deck
    return tidy(body)


def make(out):
    s = cap()
    path = out / 'flip-cap.step'
    info = write(s, path)
    undercuts = [dict(kind='thread (closed ring model)', at=[0.0, RI - 0.45, (RINGS[i] + 1.0 + top) / 2], caught_on='+Z',
                      way_out=dict(tool='collapsible or unscrewing core, or strip-off', dir=None),
                      why='annulus between two thread rings (or the top ring and the deck), all round the bore')
                 for i, top in enumerate(list(RINGS[1:]) + [HB - DECK])]
    undercuts.append(dict(kind='lid snap bead', at=[LID[0] + 13.25, LID[1], HB + 1.3], caught_on='+Z',
                          way_out=dict(tool='strip-off (bump-off) from the core', dir=None),
                          why='0.5 mm bead inside the lid skirt; the annulus under it has the lid plate below'))
    return dict(name='flip-cap', step=path.name, family='threaded cap with living-hinge lid',
                expect='pull along Z (+Z); caught: 3 thread annuli inside the body and 1 bead annulus inside the lid, '
                       'none of them freed by a straight slider or lifter; spout, plug, ribs, hinge and tab pull '
                       'straight',
                parts=[dict(solid=0, name='part', pull=[0.0, 0.0, 1.0])],
                undercuts=undercuts, expected_lumps=dict(low=4, high=4), **info)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'families'
    out.mkdir(parents=True, exist_ok=True)
    print(make(out))
