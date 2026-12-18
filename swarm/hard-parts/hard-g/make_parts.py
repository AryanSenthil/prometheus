"""Make twelve test parts from the owner's world: housings and caps for luxury products.

    python -B swarm/hard-parts/hard-g/make_parts.py

Writes parts/*.step, cases.json (24 cases: each part on the pull an engineer would pick, and on one awkward pull)
and decisions.json (the decisions an engineer would make on the named pull) next to this file.

Shapes are made from boxes and cylinders with Open CASCADE (helpers borrowed, read only, from hard-f's script).
Nothing here looks at an engine. Expected outcomes are written in words in `expect`; exact caught volumes are
given only where they follow from a formula.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PARTS = HERE / 'parts'
sys.path.insert(0, str(HERE.parent / 'hard-f'))
from make_parts import (box, cylinder, cut, fuse, tidy, moved, rotation, unit, write, read,  # noqa: E402
                        triangles, solids_of, count, volume)
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL  # noqa: E402
from OCP.BRepCheck import BRepCheck_Analyzer  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402
import manifold3d  # noqa: E402
from solids import from_triangles  # noqa: E402  (hard-f's script put swarm/judge on the path)

PI = math.pi
Z = [0.0, 0.0, 1.0]


def tray(size, wall, floor):
    sx, sy, sz = size
    return cut(box((0, 0, 0), size), box((wall, wall, floor), (sx - wall, sy - wall, sz + 1)))


def sector(z0, height, r, start_deg, span_deg):
    """A pie slice of a cylinder about Z, from start_deg, span_deg wide."""
    a = math.radians(start_deg)
    ax = gp_Ax2(gp_Pnt(0, 0, float(z0)), gp_Dir(0, 0, 1), gp_Dir(math.cos(a), math.sin(a), 0))
    return BRepPrimAPI_MakeCylinder(ax, float(r), float(height), math.radians(span_deg)).Shape()


def ring(z0, height, r_in, r_out):
    return cut(cylinder((0, 0, z0), Z, r_out, height), cylinder((0, 0, z0 - 1), Z, r_in, height + 2))


def at_angle(deg, r, z):
    a = math.radians(deg)
    return [r * math.cos(a), r * math.sin(a), z]


def radial(deg):
    a = math.radians(deg)
    return [math.cos(a), math.sin(a), 0.0]


# ---------------------------------------------------------------- the twelve parts
# Each returns (shape, named pull, awkward pull, what the engineer is trying to do, decision sets, expect, extra)

def ribbed_box():
    """1. Jewellery-box base: 90 x 60 x 35, no draft on the outer walls, ribs inside."""
    s = tray((90, 60, 35), 2, 2)
    s = fuse(s, box((2, 19.4, 2), (88, 20.6, 25)))
    s = fuse(s, box((2, 39.4, 2), (88, 40.6, 25)))
    s = fuse(s, box((44.4, 2, 2), (45.6, 58, 25)))
    walls = [dict(kind='slider', faces=[{'at': [0, 30, 17]}], dir=[-1, 0, 0]),
             dict(kind='slider', faces=[{'at': [90, 30, 17]}], dir=[1, 0, 0]),
             dict(kind='slider', faces=[{'at': [45, 0, 17]}], dir=[0, -1, 0]),
             dict(kind='slider', faces=[{'at': [45, 60, 17]}], dir=[0, 1, 0])]
    together = [dict(d, step=1) for d in walls] + [dict(kind='order', piece='cavity', step=2)]
    return (tidy(s), Z, unit([0.35, 0.2, 0.92]),
            'no-draft outer walls on a box with internal ribs: a slider on each of the four walls, pull +Z',
            {'four walls': walls, 'four walls together, then cavity': together},
            'nothing caught on +Z (ribs and walls are straight); the four chosen wall sliders each form their whole wall',
            dict(caught_mm3=0.0))


def groove_cap():
    """2. Fragrance cap: 40 mm round, 24 tall, closed end down, a snap ring groove inside the bore."""
    s = cut(cylinder((0, 0, 0), Z, 20, 24), cylinder((0, 0, 2.5), Z, 17, 30))
    s = cut(s, ring(14, 2, 16, 18.2))
    trapped = PI * (18.2 ** 2 - 17 ** 2) * 2
    pin = dict(kind='pin', at=[0, 0, 2.5], dir=[0, 0, 1], diameter_mm=30, step=1)
    lifters = [dict(kind='lifter', at=at_angle(a, 17.6, 15), dir=[-x for x in radial(a)], step=2) for a in (0, 90, 180, 270)]
    return (tidy(s), Z, unit([0.42, 0.0, 0.906]),
            'snap ring groove inside a cap bore: centre pin, then a collapsing core (lifters stepping inward), pull +Z',
            {'pin then four lifters': [pin] + lifters, 'one lifter alone': [lifters[0]]},
            f'the groove ring ({trapped:.0f} mm3) is caught on +Z; no straight slider frees it whole; it needs inward-stepping pieces',
            dict(two_halves_mm3=round(trapped, 3)))


def window_housing():
    """3. Speaker/charger housing: 80 x 50 x 40, a window in the +Y wall, two screw bosses on the -X wall."""
    s = tray((80, 50, 40), 2.5, 2.5)
    s = cut(s, box((25, 47, 12), (55, 51, 28)))                     # window
    for y in (15, 35):
        s = fuse(s, cylinder((2, y, 20), [1, 0, 0], 4, 10))         # boss on the inside of the -X wall
        s = cut(s, cylinder((-1, y, 20), [1, 0, 0], 1.5, 14))       # screw hole through boss and wall
    window = dict(kind='slider', at=[40, 48.75, 20], dir=[0, 1, 0])
    holes = [dict(kind='slider', at=[6, y, 20], dir=[-1, 0, 0]) for y in (15, 35)]
    under = [dict(kind='lifter', at=[7, y, 8], dir=[1, 0, 0]) for y in (15, 35)]
    wall = dict(kind='slider', faces=[{'at': [0, 25, 32]}], dir=[-1, 0, 0])
    return (tidy(s), Z, unit([-0.3, 0.3, 0.9]),
            'window slider on the +Y wall, screw-hole sliders out of the -X wall, lifters under the bosses, pull +Z',
            {'window, holes, lifters': [window] + holes + under,
             'outer -X wall slider, then holes': [wall] + holes,
             'holes, then outer -X wall slider': holes + [wall]},
            'caught: window plug, two hole plugs, steel under each boss; window slides +Y, holes slide -X, under-boss needs a lifter',
            {})


def four_hooks():
    """4. Lid insert with four snap hooks, one on the inside of each wall, each facing a different way."""
    s = tray((70, 70, 30), 2, 2)
    s = fuse(s, box((2, 29, 20), (4, 41, 23)))
    s = fuse(s, box((66, 29, 20), (68, 41, 23)))
    s = fuse(s, box((29, 2, 20), (41, 4, 23)))
    s = fuse(s, box((29, 66, 20), (41, 68, 23)))
    lifters = [dict(kind='lifter', at=[3, 35, 10], dir=[1, 0, 0]), dict(kind='lifter', at=[67, 35, 10], dir=[-1, 0, 0]),
               dict(kind='lifter', at=[35, 3, 10], dir=[0, 1, 0]), dict(kind='lifter', at=[35, 67, 10], dir=[0, -1, 0])]
    return (tidy(s), Z, unit([0.2, -0.25, 0.95]),
            'four inward snap hooks: one lifter under each, stepping away from its wall, pull +Z',
            {'four lifters': lifters, 'four lifters together (step 1)': [dict(d, step=1) for d in lifters]},
            'four lumps of 2 x 12 x 18 mm (432 mm3 each, 1728 total), each freed by a lifter stepping >= 2 mm off its wall',
            dict(two_halves_mm3=4 * 2 * 12 * 18.0, caught_mm3=0.0))


def angled_boss_axes():
    return [np.array(unit(a)) for a in ([0.3, 0.25, 0.92], [-0.4, 0.2, 0.89], [0.1, -0.5, 0.86])]


def angled_bosses():
    """5. Base plate with three screw bosses tilted at compound angles (to meet a domed lid)."""
    s = box((0, 0, 0), (80, 60, 3))
    bases = [np.array(p) for p in ([20, 20, 3], [55, 22, 3], [40, 42, 3])]
    pins = []
    for b, a in zip(bases, angled_boss_axes()):
        s = fuse(s, cylinder(b - a * 1.5, a, 4, 16))
        s = cut(s, cylinder(b + a * 3, a, 1.6, 15))
        perp = np.cross(a, [1, 0, 0])
        perp /= np.linalg.norm(perp)
        pins.append(dict(kind='pin', faces=[{'at': (b + a * 9 + perp * 1.6).tolist()}], dir=a.tolist()))
    return (tidy(s), Z, angled_boss_axes()[0].tolist(),
            'bosses at compound angles: a pin along each boss hole, then the crescents under the bosses, pull +Z',
            {'three bore pins': pins},
            'caught: crescents under each tilted boss and the steel in each tilted hole; all leave along their boss axis',
            {})


def hooded_channel():
    """6. Hinge housing with a hood: a channel closed in behind a wall, open only through a 3 mm gap."""
    s = tray((60, 40, 30), 3, 3)
    s = fuse(s, box((3, 3, 20), (15, 37, 23)))     # hood roof
    s = fuse(s, box((13, 3, 6), (15, 37, 20)))     # hood front wall, stops 3 mm above the floor
    tries = [dict(kind='slider', at=[8, 20, 12], dir=[1, 0, 0]),
             dict(kind='lifter', at=[8, 20, 12], dir=[1, 0, 0], step_mm=12),
             dict(kind='slider', at=[8, 20, 12], dir=[0, -1, 0]),
             dict(kind='slider', at=[8, 20, 12], dir=[0, 0, 1])]
    return (tidy(s), Z, [0.0, 0.0, -1.0],
            'a channel closed in behind the hood wall: the engineer wants to know it has no way out, pull +Z',
            {**{f'try {d["kind"]} {d["dir"]}': [d] for d in tries}},
            'channel lump (10 x 34 x 17 mm plus the gap) has no whole way out; a share may leave through the 3 mm gap; notes must say what blocks it',
            {})


def lip_box():
    """7. Compact case: rectangular box 70 x 45 x 30 with a thin lip (1.2 thick, 1.5 in) all round the opening."""
    s = tray((70, 45, 30), 2, 2)
    s = fuse(s, cut(box((2, 2, 28.8), (68, 43, 30)), box((3.5, 3.5, 28), (66.5, 41.5, 31))))
    lifters = [dict(kind='lifter', at=[2.75, 22.5, 15], dir=[1, 0, 0]), dict(kind='lifter', at=[67.25, 22.5, 15], dir=[-1, 0, 0]),
               dict(kind='lifter', at=[35, 2.75, 15], dir=[0, 1, 0]), dict(kind='lifter', at=[35, 42.25, 15], dir=[0, -1, 0])]
    trapped = (66 * 41 - 63 * 38) * 26.8
    return (tidy(s), Z, unit([0.0, 0.3, 0.95]),
            'thin lip round the opening: lifters along each side stepping inward (corners are the hard bit), pull +Z',
            {'four side lifters': lifters, 'one side lifter alone': [lifters[0]]},
            f'one ring lump under the lip ({trapped:.0f} mm3); side lifters free shares; corners may stay caught',
            dict(two_halves_mm3=trapped))


LOUVRE = np.array(unit([1, 0, 1]))


def louvre_panel():
    """8. Speaker grille: a 100 x 60 x 10 frame with eleven blades 1.2 mm thick at 45 degrees, pitch 7 mm,
    overlapping so there is no straight view through along Z.
    (A first version, six slanted slots through a flat 3 mm panel, caught nothing on +Z: a straight-walled slot
    through a plate is never an undercut. That was the part's fault, so it was replaced by real blades.)"""
    s = cut(box((0, 0, 0), (100, 60, 10)), box((10, 10, -1), (90, 50, 11)))
    R = rotation([0, 1, 0], -45)
    for x in range(16, 87, 7):
        s = fuse(s, moved(box((-6, -21, -0.6), (6, 21, 0.6)), R, (x, 30, 5)))
    return (tidy(s), Z, LOUVRE.tolist(),
            'overlapping louvre blades: pull +Z for the frame; the steel between blades then needs side pieces (or pull along the blades)',
            {},
            'on +Z, the steel between each pair of overlapping blades is caught and leaves along the blades (1,0,1); pulled along the blades nothing is caught',
            {})


def bayonet_ring():
    """9. Closure collar: round cup, 44 mm, with three bayonet L-slots through the wall."""
    s = cut(cylinder((0, 0, 0), Z, 22, 25), cylinder((0, 0, 2), Z, 19.5, 30))
    sliders = []
    for base in (0, 120, 240):
        s = cut(s, sector(14, 12, 26, base, 10))      # vertical leg, open at the rim
        s = cut(s, sector(14, 4, 26, base, 40))       # horizontal leg, 40 degrees round
        sliders.append(dict(kind='slider', at=at_angle(base + 25, 20.75, 16), dir=radial(base + 25)))
    return (tidy(s), Z, unit([0.3, 0.3, 0.9]),
            'three bayonet L-slots: a radial slider out of each horizontal leg, pull +Z',
            {'three radial sliders': sliders},
            'the horizontal leg of each L (outside the vertical leg) is caught; a radial slider outward frees it',
            {})


CROSS = [np.array(unit([1, 0.5, 0])), np.array(unit([1, -0.5, 0]))]


def crossing_holes():
    """10. Housing whose +X wall has two angled vent holes converging outside the wall: their sliders cross."""
    s = tray((60, 40, 30), 3, 3)
    centres = [np.array([58.5, 16, 15]), np.array([58.5, 24, 15])]
    for c, a in zip(centres, CROSS):
        s = cut(s, cylinder(c - 8 * a, a, 2.5, 16))
    sl = [dict(kind='slider', at=[58.5, 16, 15], dir=CROSS[0].tolist()), dict(kind='slider', at=[58.5, 24, 15], dir=CROSS[1].tolist())]
    return (tidy(s), Z, unit([0.25, 0.0, 0.97]),
            'two angled holes whose sliders cross outside the wall: the order of the two sliders matters, pull +Z',
            {'A then B (no steps)': sl, 'B then A (no steps)': sl[::-1],
             'A step 2, B step 1': [dict(sl[0], step=2), dict(sl[1], step=1)],
             'A step 1, B step 2': [dict(sl[0], step=1), dict(sl[1], step=2)],
             'A and B together (step 1)': [dict(sl[0], step=1), dict(sl[1], step=1)]},
            'two hole plugs caught; each leaves along its hole; whichever is made first takes the crossing steel, so the other must leave after it',
            {})


def thread_bore():
    """11. Atomiser collar: closed-end round collar, bore 22 mm with four ring grooves 5 mm apart, like a coarse thread."""
    s = cut(cylinder((0, 0, 0), Z, 16, 30), cylinder((0, 0, 3), Z, 11, 30))
    for z in (8, 13, 18, 23):
        s = cut(s, ring(z, 2, 10, 12.5))
    trapped = 4 * PI * (12.5 ** 2 - 11 ** 2) * 2
    pin = dict(kind='pin', at=[0, 0, 3], dir=[0, 0, 1], diameter_mm=20, step=1)
    lifters = [dict(kind='lifter', at=at_angle(a, 11.75, 9), dir=[-x for x in radial(a)], step=2) for a in (0, 180)]
    return (tidy(s), Z, unit([0.17, 0.0, 0.985]),
            'internal coarse thread as ring grooves: centre pin, then a collapsing core, pull +Z',
            {'pin then two lifters on the lowest groove': [pin] + lifters},
            f'four ring lumps ({trapped:.0f} mm3 in all); no straight way frees a whole ring',
            dict(two_halves_mm3=round(trapped, 3)))


PERFUME_R = rotation([0.3, 1, 0.5], 41)
PERFUME_HOLE = np.array(unit([1, 0.3, 0.2]))


def perfume_cap():
    """12. Perfume over-cap, thin wall 1.2 mm, inner retaining bead at the mouth, outer decoration groove,
    a compound-angle vent hole, and the whole part turned in space. Expected hardest."""
    s = cut(cylinder((0, 0, 0), Z, 18, 30), cylinder((0, 0, 3), Z, 16.8, 30))
    s = fuse(s, ring(26, 1.5, 15.6, 17))                     # inward bead under the rim
    s = cut(s, ring(10, 2, 17.2, 19))                         # outer decoration groove
    s = cut(s, cylinder(np.array([17.4, 0, 20]) - 4 * PERFUME_HOLE, PERFUME_HOLE, 1.5, 8))
    R = PERFUME_R
    rot = lambda p: (R @ np.asarray(p, float)).tolist()  # noqa: E731
    pull = rot(Z)
    groove = [dict(kind='slider', faces=[{'at': rot(at_angle(a, 17.2, 11))}], dir=rot(radial(a)),
                   cut=[{'at': rot([0, 0, 0]), 'normal': rot(radial(a))}]) for a in (0, 180)]
    vent = dict(kind='slider', at=rot([17.4, 0, 20]), dir=rot(PERFUME_HOLE))
    return (tidy(moved(s, R)), pull, rot(unit([0.3, 0.0, 0.95])),
            'thin perfume over-cap turned in space: two outer half-sliders (the decoration groove), a vent slider, then the bead inside',
            {'two outer half sliders, vent, guess': groove + [vent]},
            'caught: outer groove ring, inner ring under the bead, the vent plug; outer halves free the groove, the bead needs stepping pieces',
            {})


MAKERS = [('ribbed-box', ribbed_box), ('groove-cap', groove_cap), ('window-housing', window_housing),
          ('four-hooks', four_hooks), ('angled-bosses', angled_bosses), ('hooded-channel', hooded_channel),
          ('lip-box', lip_box), ('louvre-panel', louvre_panel), ('bayonet-ring', bayonet_ring),
          ('crossing-holes', crossing_holes), ('thread-bore', thread_bore), ('perfume-cap', perfume_cap)]


def main():
    PARTS.mkdir(exist_ok=True)
    cases, decisions = [], {}
    for name, maker in MAKERS:
        shape, pull, odd, aim, sets, expect, extra = maker()
        path = PARTS / f'{name}.step'
        write(shape, path)
        for label, p, guess_sets in ((name, pull, True), (name + '-odd', odd, False)):
            cases.append(dict(name=label, step=f'parts/{path.name}',
                              expect=(expect if label == name else f'awkward pull {np.round(unit(p), 3).tolist()}; same part'),
                              aim=aim, parts=[dict(solid=0, name='part', pull=unit(p))],
                              answer=dict(parts=[dict(name='part', **extra)])))
        decisions[name] = sets
    (HERE / 'cases.json').write_text(json.dumps(cases, indent=1))
    (HERE / 'decisions.json').write_text(json.dumps(decisions, indent=1))
    print(f'{len(cases)} cases, {len(MAKERS)} parts written to {HERE}')
    verify()


def verify():
    print(f"{'file':<24} {'valid':>6} {'shells':>6} {'faces':>6} {'volume mm3':>12} {'mesh mm3':>12} {'tri':>7} size")
    bad = 0
    for name, _ in MAKERS:
        found = solids_of(read(PARTS / f'{name}.step'))
        if len(found) != 1:
            bad += 1
            print(name, 'holds', len(found), 'solids')
            continue
        solid = found[0]
        valid = BRepCheck_Analyzer(solid).IsValid()
        tri = triangles(solid)
        mesh = from_triangles(tri)
        closed = mesh.status() == manifold3d.Error.NoError and mesh.volume() > 0
        exact = volume(solid)
        ok = valid and closed and abs(mesh.volume() - exact) < 0.005 * exact
        bad += not ok
        size = np.ptp(tri.reshape(-1, 3), axis=0).round(1).tolist()
        print(f"{name:<24} {str(valid):>6} {count(solid, TopAbs_SHELL):>6} {count(solid, TopAbs_FACE):>6} {exact:>12.2f} "
              f"{mesh.volume():>12.2f} {len(tri):>7} {size}{'' if ok else '   <-- PROBLEM'}")
    print('all solids are valid and closed' if not bad else f'{bad} PROBLEMS')


if __name__ == '__main__':
    main()
