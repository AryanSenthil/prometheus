"""Build a pull-oriented tooling concept from a STEP job."""
import ctypes
import json
import os
import sys
import time
from pathlib import Path


def limit_workers():
    """Limit scheduling overhead on large Windows hosts processing small solids."""
    if sys.platform != 'win32':
        return
    kernel = ctypes.windll.kernel32
    process = ctypes.c_void_p(-1)
    allowed = ctypes.c_size_t()
    system = ctypes.c_size_t()
    if kernel.GetProcessAffinityMask(process, ctypes.byref(allowed), ctypes.byref(system)):
        cpus = [1 << i for i in range(allowed.value.bit_length()) if allowed.value & (1 << i)]
        if len(cpus) > 4:
            first = kernel.GetCurrentProcessorNumber() % len(cpus)
            kernel.SetProcessAffinityMask(process, ctypes.c_size_t(sum((cpus + cpus)[first:first + 4])))


if __name__ == '__main__':
    limit_workers()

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
from solids import clean, from_triangles, write_stl  # noqa: E402
from release import inserts
from swept import sweep_patches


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


def triangles(shape, accuracy=0.04):
    """Triangles of a solid, (n, 3, 3), outward facing, accurate to `accuracy` mm on curved faces."""
    BRepMesh_IncrementalMesh(shape, accuracy, False, 0.3, False)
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
    return solid.as_original().simplify(1e-6).transform(np.hstack([R, np.zeros((3, 1))]))


def build_part(shape, pull):
    R = frame(pull)
    tri = triangles(shape)
    part = from_triangles(np.round(tri @ R.T, 9)).simplify(1e-8)
    lo, hi = np.array(part.bounding_box()[:3]), np.array(part.bounding_box()[3:])
    pad = 0.25 * (hi - lo).max()
    lo, hi = lo - pad, hi + pad
    block = m.Manifold.cube(tuple(hi - lo)).translate(tuple(lo))
    reach = 2 * float(hi[2] - lo[2])
    up, down = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])
    above = sweep_patches(part, up, reach)
    below = sweep_patches(part, down, reach)
    # Keep the parting plane clear of faces on the lowest surface of the part.
    high, low = block.split_by_plane(up, float(part.bounding_box()[2]) - pad * 0.01)
    under, cavity = high.split(below)
    enclosed, lower_steel = under.split(above)
    core = clean(low + lower_steel)
    cavity = clean(cavity)
    caught = clean((enclosed - part).as_original().simplify(1e-7))
    pieces, caught = inserts(shape, R, part, block, caught, above, below, cavity, core)
    return dict(part=turned(part, R.T), block=turned(block, R.T),
                pieces=[(role, turned(s, R.T), [dict(dir=(R.T @ d).tolist(), mm=mm) for d, mm in moves])
                        for role, s, moves in pieces], caught=[turned(c, R.T) for c in caught])


def main(job_file, out):
    job, out = json.loads(Path(job_file).read_text()), Path(out)
    shapes = solids_in(job['step'])
    doc = dict(format='prometheus-mold-2', engine='solids-a1', parts=[])
    for wanted in job['parts']:
        started = time.perf_counter()
        built = build_part(shapes[wanted['solid']], wanted['pull'])
        folder = out / wanted['name']
        folder.mkdir(parents=True, exist_ok=True)
        write_stl(folder / 'part.stl', built['part'])
        write_stl(folder / 'block.stl', built['block'])
        entry = dict(name=wanted['name'], pull=wanted['pull'], part=f"{wanted['name']}/part.stl",
                     block=f"{wanted['name']}/block.stl", pieces=[], caught=[])
        counts = {}
        for role, solid, moves in built['pieces']:
            counts[role] = counts.get(role, 0) + 1
            name = role if role in ('cavity', 'core') else f'{role}-{counts[role]}'
            write_stl(folder / f'{name}.stl', solid)
            entry['pieces'].append(dict(name=name, role=role, mesh=f"{wanted['name']}/{name}.stl",
                                        moves=moves))
        for i, lump in enumerate(built['caught'], 1):
            write_stl(folder / f'caught-{i}.stl', lump)
            entry['caught'].append(dict(name=f'caught-{i}', mesh=f"{wanted['name']}/caught-{i}.stl",
                                        note='Part walls obstruct the pull in both directions. No tested insert path cleared the remaining geometry.'))
        entry['seconds'] = round(time.perf_counter() - started, 3)
        doc['parts'].append(entry)
    (out / 'mold.json').write_text(json.dumps(doc, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
    # All result files are closed. The one-shot CAD worker owns no persistent
    # state, so Windows can release the native libraries together on exit.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
