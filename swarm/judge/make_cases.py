"""Make the test cases: the four examples, rotated copies (to prove any-angle pulls), and a two-part file.

    python make_cases.py        writes ../parts/*.step and ../parts/cases.json
"""
import json
from pathlib import Path

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Trsf

HERE = Path(__file__).resolve().parent
PARTS = HERE.parent / 'parts'
EXAMPLES = HERE.parent.parent / 'examples'

# name, file, pull, what the README says it should need
BASE = [
    ('lid', 'lid-45-degrees.step', [0, 0.70710678, 0.70710678], 'cavity + core, nothing caught'),
    ('spout', 'angled-spout.step', [0, 0, 1], 'one slider at an angle, nothing caught'),
    ('skew', 'skew-sliders.step', [0, 0, 1], 'two sliders at different angles; two small spots may stay caught'),
    ('ring', 'six-hook-ring.step', [0, 0, 1], 'six lifters, nothing caught'),
]


def rotation(axis, degrees):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    a = np.radians(degrees)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def read(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot read {path}')
    reader.TransferRoots()
    return reader.OneShape()


def write(shape, path):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f'cannot write {path}')


def moved(shape, R, shift=(0, 0, 0)):
    t = gp_Trsf()
    t.SetValues(*[float(x) for row, s in zip(R, shift) for x in (*row, s)])
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def main():
    PARTS.mkdir(exist_ok=True)
    cases = []
    turns = {'lid': rotation([1, 2, 0.5], 15), 'spout': rotation([0.3, 1, 0.2], 45),
             'skew': rotation([1, 0.1, 0.7], 15), 'ring': rotation([0.4, -1, 0.6], 45)}
    shapes = {}
    for name, file, pull, expect in BASE:
        shapes[name] = read(EXAMPLES / file)
        cases.append(dict(name=name, step=f'../../examples/{file}', expect=expect,
                          parts=[dict(solid=0, name=name, pull=pull)]))
    for name, file, pull, expect in BASE:
        R = turns[name]
        target = PARTS / f'{name}-turned.step'
        write(moved(shapes[name], R), target)
        cases.append(dict(name=f'{name}-turned', step=target.name, expect=expect + ' (same part, turned in space)',
                          parts=[dict(solid=0, name=name, pull=(R @ np.array(pull)).tolist())]))
    # Two parts in one file, each with its own pull.
    compound, builder = TopoDS_Compound(), BRep_Builder()
    builder.MakeCompound(compound)
    builder.Add(compound, shapes['lid'])
    builder.Add(compound, moved(shapes['ring'], np.eye(3), (260, 0, 0)))
    write(compound, PARTS / 'pair.step')
    cases.append(dict(name='pair', step='pair.step', expect='two parts in one file: the lid and the ring, each with its own pull',
                      parts=[dict(solid=0, name='lid', pull=BASE[0][2]), dict(solid=1, name='ring', pull=BASE[3][2])]))
    (PARTS / 'cases.json').write_text(json.dumps(cases, indent=1))
    print(f'{len(cases)} cases written to {PARTS}')


if __name__ == '__main__':
    main()
