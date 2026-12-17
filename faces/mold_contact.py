"""Associate 0.05 mm outward face samples with closed mold STL pieces."""
import json
from pathlib import Path
import struct
import numpy as np


def read_stl(path):
    raw = Path(path).read_bytes()
    count = struct.unpack_from("<I", raw, 80)[0] if len(raw) >= 84 else 0
    if len(raw) == 84 + 50 * count:
        dtype = np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3,3)), ("attr", "<u2")])
        tri = np.frombuffer(raw, dtype=dtype, offset=84, count=count)["vertices"].astype(float)
    else:
        verts = [list(map(float, line.split()[1:])) for line in raw.decode("ascii").splitlines()
                 if line.strip().startswith("vertex ")]
        tri = np.array(verts, dtype=float).reshape(-1,3,3)
    if not len(tri) or not np.isfinite(tri).all():
        raise ValueError(f"invalid STL: {path.name}")
    # Exact vertex-pair topology check; required before parity has an inside meaning.
    edges = {}
    for t in tri:
        for i,j in ((0,1),(1,2),(2,0)):
            a,b = tuple(t[i]), tuple(t[j])
            key = tuple(sorted((a,b)))
            edges[key] = edges.get(key,0)+1
    if any(v != 2 for v in edges.values()):
        raise ValueError(f"mold STL is not closed: {path.name}")
    return tri


class InsideSTL:
    def __init__(self, triangles):
        self.tri = triangles
        self.lo = triangles.min(axis=(0,1))
        self.hi = triangles.max(axis=(0,1))
        self.d = np.array([1., .371390676, .12783127])
        self.e1 = triangles[:,1]-triangles[:,0]
        self.e2 = triangles[:,2]-triangles[:,0]
        self.h = np.cross(self.d, self.e2)
        det = np.einsum("ij,ij->i", self.e1, self.h)
        self.valid = np.abs(det) > 1e-12
        self.inv = np.divide(1., det, out=np.zeros_like(det), where=self.valid)

    def contains(self, p):
        if np.any(p < self.lo) or np.any(p > self.hi):
            return False
        s = p-self.tri[:,0]
        u = self.inv*np.einsum("ij,ij->i", s,self.h)
        q = np.cross(s,self.e1)
        v = self.inv*(q @ self.d)
        t = self.inv*np.einsum("ij,ij->i", self.e2,q)
        hits = np.sort(t[self.valid & (u >= -1e-9) & (v >= -1e-9) & (u+v <= 1+1e-9) & (t > 1e-8)])
        # Shared triangle edges may produce the same crossing twice.
        return bool(len(hits) and (1+np.count_nonzero(np.diff(hits) > 1e-6)) % 2)


def contacts(rows, folder):
    folder = folder.resolve()
    document = json.loads((folder/"mold.json").read_text(encoding="utf-8"))
    for r in rows:
        r["mold_contacts"] = []
    for piece in document["pieces"]:
        path = (folder/piece["file"]).resolve()
        if not path.is_relative_to(folder):
            raise ValueError("mold STL path must be inside its mold folder")
        inside = InsideSTL(read_stl(path))
        for r in rows:
            points = np.array(r["samples"]) + .05*np.array(r["sample_normals"])
            mask = np.array([inside.contains(p) for p in points])
            if mask.any():
                r["mold_contacts"].append(dict(piece=piece["name"], role=piece["role"],
                                               share=float(np.array(r["sample_weights"])[mask].sum()),
                                               samples=int(mask.sum()), offset_mm=.05))
