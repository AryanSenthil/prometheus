"""Create a source-bound display mesh with exact STEP face ownership."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def confined(path, exists=True):
    path = Path(os.path.abspath(ROOT / path))
    if not path.is_relative_to(ROOT):
        raise ValueError('Path must stay inside the app folder')
    cursor = ROOT
    for part in path.relative_to(ROOT).parts:
        cursor /= part
        if cursor.is_symlink() or (hasattr(cursor, 'is_junction') and cursor.is_junction()):
            raise ValueError('Links and junctions are not allowed')
    return path.resolve(strict=exists)


def prepare(part, folder, knowledge):
    part, folder, knowledge = map(confined, (part, folder, knowledge))
    doc = json.loads(knowledge.read_text(encoding='utf-8'))
    source_hash = digest(part)
    if doc['source_sha256'] != source_hash:
        raise ValueError('Face knowledge belongs to a different STEP')
    model = json.loads((folder / 'mold.json').read_text())
    original = confined(folder / model['part']['file'])
    target = folder / 'face-map.json'
    if target.exists():
        old = json.loads(target.read_text())
        if (old['source_sha256'] == source_hash and old['original_stl_sha256'] == digest(original)
                and old['mesh_sha256'] == digest(confined(folder / old['mesh']))
                and old['knowledge_sha256'] == digest(knowledge)):
            return old
    sys.path.insert(0, str(ROOT / 'faces'))
    from faces import read_step, explore
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    shape = read_step(part)
    BRepMesh_IncrementalMesh(shape, .006, False, .10, False)
    fs = explore(shape, TopAbs_FACE)
    if len(fs) != len(doc['faces']):
        raise ValueError('STEP face count differs from knowledge')
    triangles, ids = [], []
    for i, raw in enumerate(fs):
        face, loc = TopoDS.Face(raw), TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, loc)
        if mesh is None:
            raise ValueError(f'Face {i} has no display triangles')
        vertices = np.array([mesh.Node(j).Transformed(loc.Transformation()).Coord()
                             for j in range(1, mesh.NbNodes()+1)], dtype=np.float32)
        indices = np.array([mesh.Triangle(j).Get() for j in range(1, mesh.NbTriangles()+1)])-1
        if face.Orientation() == TopAbs_REVERSED:
            indices = indices[:, [0, 2, 1]]
        tris = vertices[indices]
        valid = np.linalg.norm(np.cross(tris[:, 1]-tris[:, 0], tris[:, 2]-tris[:, 0]), axis=1)>1e-12
        tris = tris[valid]
        if not len(tris):
            raise ValueError(f'Face {i} vanished at display precision')
        triangles.append(tris)
        ids.extend([i]*len(tris))
    tris = np.concatenate(triangles)
    normals = np.cross(tris[:, 1]-tris[:, 0], tris[:, 2]-tris[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    dtype = np.dtype([('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attr', '<u2')])
    records = np.zeros(len(tris), dtype=dtype)
    records['normal'], records['vertices'] = normals, tris
    mesh_path = folder / 'part-view.stl'
    mesh_path.write_bytes(b'Original STEP face display'.ljust(80, b'\0')+struct.pack('<I', len(tris))+records.tobytes())
    data = dict(format='prometheus-picking-1', source=part.relative_to(ROOT).as_posix(),
                source_sha256=source_hash, original_stl_sha256=digest(original),
                mesh=mesh_path.name, mesh_sha256=digest(mesh_path),
                knowledge=knowledge.relative_to(ROOT).as_posix(), knowledge_sha256=digest(knowledge),
                triangle_faces=ids, face_count=len(fs),
                probes=[dict(index=f['index'], point=f['samples'][0], normal=f['sample_normals'][0]) for f in doc['faces']])
    target.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
    print(f'{len(fs)} faces, {len(tris)} owned triangles', flush=True)
    return data


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('part'); p.add_argument('folder'); p.add_argument('knowledge')
    a = p.parse_args()
    prepare(a.part, a.folder, a.knowledge)
