"""Makes demo/tray: a hand-built result folder that has what the four samples lack: two sliders,
a lifter with two moves, a pin, one caught lump, and a pull that lines up with no axis.
It is only here to exercise the window. It is not the output of an engine.

Run:  python -B make_demo.py      (writes ./tray next to this file)
"""
import json
import os
import sys

import manifold3d as m
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'judge'))
from solids import write_stl  # noqa: E402


def box(x0, x1, y0, y1, z0, z1):
    return m.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl_z(x, y, r, z0, z1):
    return m.Manifold.cylinder(z1 - z0, r, r, 48).translate([x, y, z0])


def cyl_x(y, z, r, x0, x1):
    return m.Manifold.cylinder(x1 - x0, r, r, 48).rotate([0, 90, 0]).translate([x0, y, z])


# Built with the pull along +Z, then the whole thing is turned.
tray = box(-40, 40, -30, 30, 0, 30) - box(-37, 37, -27, 27, 0, 27)
tray += box(-2, 2, 10, 14, 15, 27) + box(-2, 2, 14, 17, 15, 18)          # a snap hook under the roof
tray += cyl_z(-20, 0, 6, 20, 27)                                           # a boss under the roof
tray -= cyl_x(0, 13, 5, 36, 41)                                            # round hole in the +X wall
tray -= box(-10, 10, -31, -26, 8, 18)                                      # window in the -Y wall
tray -= cyl_z(-20, 0, 3, 19, 31)                                           # hole down through the boss
tray -= box(-39, -36, -8, 8, 10, 16)                                       # a recess inside the -X wall

block = box(-70, 70, -60, 60, -30, 60)
steel = block - tray

pin = cyl_z(-20, 0, 3, 20, 60) ^ steel
slider1 = (box(40, 70, -12, 12, 3, 23) + cyl_x(0, 13, 5, 37, 40)) ^ steel
slider2 = (box(-18, 18, -60, -30, 3, 23) + box(-10, 10, -30, -27, 8, 18)) ^ steel
lifter = box(-3, 3, 14, 22, -30, 27) ^ steel
caught = box(-39, -37, -8, 8, 10, 16) ^ steel
rest = steel - pin - slider1 - slider2 - lifter - caught
inside = box(-37, 37, -27, 27, -30, 27) + box(-70, 70, -60, 60, -30, 0)
core = rest ^ inside
cavity = rest - inside

def spin(s):
    return s.rotate([18, -12, 25]).translate([15, -5, 40])


# rotation matrix of rotate([18,-12,25]) taken from a transformed unit frame
frame = m.Manifold.cube([1, 1, 1]).rotate([18, -12, 25])
V = np.array(frame.to_mesh().vert_properties)[:, :3]
ref = np.array(m.Manifold.cube([1, 1, 1]).to_mesh().vert_properties)[:, :3]
R = np.linalg.lstsq(ref, V, rcond=None)[0].T
vec = lambda d: [round(float(x), 8) for x in R @ np.array(d, float)]

out = os.path.join(HERE, 'tray', 'tray')
os.makedirs(out, exist_ok=True)
names = {'part': tray, 'block': block, 'pin-1': pin, 'slider-1': slider1, 'slider-2': slider2, 'cavity': cavity,
         'core': core, 'lifter-1': lifter, 'caught-1': caught}
for name, solid in names.items():
    assert not solid.is_empty(), name
    write_stl(os.path.join(out, name + '.stl'), spin(solid))

piece = lambda name, role, moves: {'name': name, 'role': role, 'mesh': f'tray/{name}.stl',
                                   'moves': [{'dir': vec(d), 'mm': mm} for d, mm in moves]}
mold = {'format': 'prometheus-mold-2', 'engine': 'hand-built demo for the window', 'parts': [{
    'name': 'tray', 'pull': vec([0, 0, 1]), 'part': 'tray/part.stl', 'block': 'tray/block.stl',
    'pieces': [
        piece('pin-1', 'pin', [([0, 0, 1], 50)]),
        piece('slider-1', 'slider', [([1, 0, 0], 45)]),
        piece('slider-2', 'slider', [([0, -1, 0], 45)]),
        piece('cavity', 'cavity', [([0, 0, 1], 70)]),
        piece('core', 'core', [([0, 0, -1], 70)]),
        piece('lifter-1', 'lifter', [([0, 1, 0], 4), ([0, 0, -1], 66)]),
    ],
    'caught': [{'name': 'caught-1', 'mesh': 'tray/caught-1.stl', 'note': 'part above and below along the pull'}],
    'seconds': 0.0}]}
json.dump(mold, open(os.path.join(HERE, 'tray', 'mold.json'), 'w'), indent=1)
print('wrote', os.path.join(HERE, 'tray'))
