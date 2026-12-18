"""Reference engine: the smallest thing that obeys the contract.

It builds the two halves and leaves everything else as caught lumps. No sliders, no lifters.
It exists so every agent has a working example of the job and result formats, and a baseline to beat.

    python engine.py <job.json> <out-folder>
"""
import json
import sys
import time
from pathlib import Path

import manifold3d as m
import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'judge'))
from solids import clean, from_triangles, sweep, write_stl  # noqa: E402


def solids_in(step):
    """Every solid in a STEP file, in file order."""
    reader = STEPControl_Reader()
    if reader.ReadFile(str(step)) != IFSelect_RetDone:
        raise ValueError(f'cannot read {step}')
    reader.TransferRoots()
    found, explorer = [], TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def triangles(shape, accuracy=0.02):
    """Triangles of a solid, (n, 3, 3), outward facing, accurate to `accuracy` mm on curved faces."""
    BRepMesh_IncrementalMesh(shape, accuracy, False, 0.2, True)
    out, explorer = [], TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face, location = TopoDS.Face(explorer.Current()), TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if mesh is not None:
            move = location.Transformation()
            points = np.array([mesh.Node(i).Transformed(move).Coord() for i in range(1, mesh.NbNodes() + 1)])
            index = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
            if face.Orientation() == TopAbs_REVERSED:
                index = index[:, [0, 2, 1]]
            out.append(points[index])
        explorer.Next()
    return np.concatenate(out)


def frame(pull):
    """Rows turn world coordinates into a frame whose Z is the pull."""
    d = np.asarray(pull, float)
    d = d / np.linalg.norm(d)
    a = np.eye(3)[np.argmin(np.abs(d))]
    u = np.cross(a, d)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d])


def turned(solid, R):
    """Apply a rotation (3x3, row form) to a Manifold."""
    return solid.transform(np.hstack([R, np.zeros((3, 1))]))


def build_part(shape, pull):
    R = frame(pull)
    tri = triangles(shape)
    part = from_triangles(np.round(tri @ R.T, 9))      # work with the pull straight up
    lo, hi = np.array(part.bounding_box()[:3]), np.array(part.bounding_box()[3:])
    pad = 0.25 * (hi - lo).max()
    lo, hi = lo - pad, hi + pad
    block = m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))
    reach = 2 * float(hi[2] - lo[2])
    up, down = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])
    above = sweep(part, up, reach)      # the part and everything over it
    below = sweep(part, down, reach)    # the part and everything under it
    either = clean(block - (above + below))                      # steel that could leave both ways
    high, low = either.split_by_plane((0, 0, 1), float(part.bounding_box()[2]))
    cavity = clean(clean((above - below) ^ block) + high)       # nothing over it: leaves along the pull
    core = clean(clean((below - above) ^ block) + low)          # nothing under it: leaves the other way
    caught = clean((above ^ below) - part)                       # part above and below: trapped
    travel = float(hi[2] - lo[2])
    back = R.T                                                   # pull frame -> world
    pieces = [('cavity', cavity, [0, 0, 1]), ('core', core, [0, 0, -1])]
    return dict(part=turned(part, back), block=turned(block, back),
                pieces=[(name, turned(s, back), (back @ np.array(d, float)).tolist(), travel) for name, s, d in pieces],
                caught=[turned(c, back) for c in sorted(caught.decompose(), key=lambda c: -c.volume())] if not caught.is_empty() else [])


def main(job_file, out):
    job, out = json.loads(Path(job_file).read_text()), Path(out)
    shapes = solids_in(job['step'])
    doc = dict(format='prometheus-mold-2', engine='reference', parts=[])
    for wanted in job['parts']:
        started = time.perf_counter()
        built = build_part(shapes[wanted['solid']], wanted['pull'])
        folder = out / wanted['name']
        folder.mkdir(parents=True, exist_ok=True)
        write_stl(folder / 'part.stl', built['part'])
        write_stl(folder / 'block.stl', built['block'])
        entry = dict(name=wanted['name'], pull=wanted['pull'], part=f"{wanted['name']}/part.stl",
                     block=f"{wanted['name']}/block.stl", pieces=[], caught=[])
        for name, solid, direction, travel in built['pieces']:
            write_stl(folder / f'{name}.stl', solid)
            entry['pieces'].append(dict(name=name, role=name, mesh=f"{wanted['name']}/{name}.stl",
                                        moves=[dict(dir=direction, mm=travel)]))
        for i, lump in enumerate(built['caught'], 1):
            write_stl(folder / f'caught-{i}.stl', lump)
            entry['caught'].append(dict(name=f'caught-{i}', mesh=f"{wanted['name']}/caught-{i}.stl",
                                        note='part above and below along the pull'))
        entry['seconds'] = round(time.perf_counter() - started, 3)
        doc['parts'].append(entry)
    (out / 'mold.json').write_text(json.dumps(doc, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
