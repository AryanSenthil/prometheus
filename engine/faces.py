"""Exact STEP face inventory and sampled, exact-surface pull analysis (millimetres)."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import time
import zlib

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve, BRepAdaptor_Curve2d
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepGProp import BRepGProp
from OCP.BRepTools import BRepTools
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Pnt, gp_Pnt2d, gp_Vec, gp_Dir, gp_Lin
from OCP.IFSelect import IFSelect_RetDone
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_REVERSED, TopAbs_IN, TopAbs_ON
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

EPS = 0.002


def unit(v):
    v = np.asarray(v, dtype=float)
    length = np.linalg.norm(v)
    if not np.isfinite(v).all() or length < 1e-12:
        raise ValueError("direction must be a finite nonzero vector")
    return v / length


def xyz(p):
    return np.array(p.Coord())


def explore(shape, kind):
    exp = TopExp_Explorer(shape, kind)
    result = []
    while exp.More():
        result.append(exp.Current())
        exp.Next()
    return result


def read_step(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP could not be read")
    if not reader.TransferRoots():
        raise ValueError("STEP contains no transferable roots")
    shape = reader.OneShape()
    if shape.IsNull():
        raise ValueError("STEP contains no shape")
    return shape


def bounds(shape):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, b, False, False)
    if b.IsVoid() or b.IsOpen():
        raise ValueError("unbounded or empty shape")
    return np.array([b.CornerMin().Coord(), b.CornerMax().Coord()])


def evaluate(surface, face, u, v):
    p, du, dv = gp_Pnt(), gp_Vec(), gp_Vec()
    surface.D1(float(u), float(v), p, du, dv)
    normal = np.cross(xyz(du), xyz(dv))
    jac = np.linalg.norm(normal)
    if jac < 1e-14:
        return None
    normal /= jac
    if face.Orientation() == TopAbs_REVERSED:
        normal = -normal
    return xyz(p), normal, jac


def radical(n, base):
    x, scale = 0., 1. / base
    while n:
        n, digit = divmod(n, base)
        x += digit * scale
        scale /= base
    return x


def sample_face(face, surface, count):
    lo_u, hi_u, lo_v, hi_v = BRepTools.UVBounds_s(face)
    if not np.isfinite([lo_u, hi_u, lo_v, hi_v]).all():
        raise ValueError("face has nonfinite UV bounds")
    pts, normals, weights, uvs = [], [], [], []
    classifier = BRepClass_FaceClassifier()
    for k in range(1, max(20000, count * 300) + 1):
        u = lo_u + (hi_u - lo_u) * radical(k, 2)
        v = lo_v + (hi_v - lo_v) * radical(k, 3)
        classifier.Perform(face, gp_Pnt2d(u, v), 1e-8)
        if classifier.State() != TopAbs_IN:
            continue
        ev = evaluate(surface, face, u, v)
        if ev is None:
            continue
        p, n, jac = ev
        pts.append(p)
        normals.append(n)
        weights.append(jac)
        uvs.append([u, v])
        if len(pts) == count:
            w = np.array(weights)
            return np.array(pts), np.array(normals), w / w.sum(), np.array(uvs)
    raise ValueError(f"could not obtain {count} interior samples on a trimmed face")


class Rays:
    def __init__(self, shape):
        self.inter = IntCurvesFace_ShapeIntersector()
        self.inter.Load(shape, 1e-7)
        self.box = bounds(shape)
        self.length = float(np.linalg.norm(self.box[1] - self.box[0]) * 3 + 80)
        self.count = 0

    def hit(self, point, direction, length=None):
        self.count += 1
        self.inter.PerformNearest(gp_Lin(gp_Pnt(*point), gp_Dir(*direction)),
                                  1e-7, self.length if length is None else length)
        if not self.inter.IsDone():
            raise ValueError("surface ray intersection failed")
        if self.inter.NbPnt():
            return float(min(self.inter.WParameter(k) for k in range(1, self.inter.NbPnt() + 1)))
        return None

    def clear(self, points, direction, length=None):
        return np.array([self.hit(p, direction, length) is None for p in points])


def shares(plus, minus, weights):
    masks = {"cavity": plus & ~minus, "core": minus & ~plus,
             "either": plus & minus, "undercut": ~plus & ~minus}
    result = {k: float(weights[v].sum()) for k, v in masks.items()}
    occupied = [k for k, v in result.items() if v > 1e-9]
    return occupied[0] if len(occupied) == 1 else "split", result


def inventory(shape, pull):
    fs = [TopoDS.Face(f) for f in explore(shape, TopAbs_FACE)]
    rows, data = [], []
    rays = Rays(shape)
    for i, f in enumerate(fs):
        surface = BRepAdaptor_Surface(f)
        g = GProp_GProps()
        BRepGProp.SurfaceProperties_s(f, g)
        area = float(g.Mass())
        count = min(256, 64 + int(math.sqrt(max(area, 0)) / 8))
        pts, normals, weights, uvs = sample_face(f, surface, count)
        origins = pts + EPS * normals
        plus, minus = rays.clear(origins, pull), rays.clear(origins, -pull)
        state, distribution = shares(plus, minus, weights)
        typ = str(surface.GetType()).split("GeomAbs_")[-1].replace("Surface", "").lower()
        draft = np.degrees(np.arcsin(np.clip(normals @ pull, -1, 1)))
        representative = int(np.argmax(weights))
        stream = io.BytesIO()
        BRepTools.Write_s(f, stream)
        row = dict(index=i, type=typ, area_mm2=area, centroid=xyz(g.CentreOfMass()).tolist(),
                   normal=normals[representative].tolist(), normal_at=pts[representative].tolist(),
                   normal_definition="outward at normal_at; curved faces have varying normals",
                   bbox=bounds(f).tolist(), radius_mm=None, axis=None, neighbours=[],
                   seen_plus=float(weights[plus].sum()), seen_minus=float(weights[minus].sum()),
                   state=state, shares=distribution, sample_count=count,
                   draft_deg=dict(min=float(draft.min()), max=float(draft.max()),
                                  mean=float(weights @ draft)),
                   samples=pts.tolist(), sample_normals=normals.tolist(), sample_weights=weights.tolist(),
                   brep_zlib_base64=base64.b64encode(zlib.compress(stream.getvalue(), 1)).decode("ascii"), features=[])
        if typ in ("cylinder", "cone", "torus", "sphere"):
            geom = getattr(surface, typ.capitalize())()
            row["axis"] = xyz(geom.Position().Direction()).tolist()
            row["axis_origin"] = xyz(geom.Location()).tolist()
            if typ == "cone":
                row["radius_mm"] = geom.RefRadius()
                row["semi_angle_deg"] = math.degrees(geom.SemiAngle())
            elif typ == "torus":
                row["radius_mm"], row["minor_radius_mm"] = geom.MajorRadius(), geom.MinorRadius()
            else:
                row["radius_mm"] = geom.Radius()
        rows.append(row)
        data.append(dict(face=f, surface=surface, pts=pts, normals=normals, weights=weights,
                         uvs=uvs, plus=plus, minus=minus))
        if i % 50 == 0:
            print(f"Measured face {i + 1}/{len(fs)}", file=sys.stderr, flush=True)
    adjacency(fs, rows, data)
    return rows, data, rays


def adjacency(fs, rows, data):
    edges = {}
    for i, face in enumerate(fs):
        for raw in explore(face, TopAbs_EDGE):
            edge = TopoDS.Edge(raw)
            # Shape equality includes orientation, IsSame does not. Hashes ignore it.
            key = hash(edge)
            entries = edges.setdefault(key, [])
            if not any(i == n and edge.IsSame(e) for n, e in entries):
                entries.append((i, edge))
    for entries in edges.values():
        for a in range(len(entries)):
            for b in range(a + 1, len(entries)):
                i, edge = entries[a]
                j, other = entries[b]
                if i == j or not edge.IsSame(other):
                    continue
                relation, angle = "unknown", None
                try:
                    cv = BRepAdaptor_Curve(edge)
                    t = (cv.FirstParameter() + cv.LastParameter()) / 2
                    p = xyz(cv.Value(t))
                    ns, inside = [], []
                    for k in (i, j):
                        uv_curve = BRepAdaptor_Curve2d(edge, fs[k])
                        uv = uv_curve.Value(t)
                        ev = evaluate(data[k]["surface"], fs[k], uv.X(), uv.Y())
                        n = ev[1]
                        # Find a nearby interior UV point, preserving trimmed-face membership.
                        u0, u1, v0, v1 = BRepTools.UVBounds_s(fs[k])
                        cl = BRepClass_FaceClassifier()
                        q = None
                        for du, dv in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)):
                            u, v = uv.X() + du * (u1-u0) * 1e-5, uv.Y() + dv * (v1-v0) * 1e-5
                            cl.Perform(fs[k], gp_Pnt2d(u, v), 1e-9)
                            if cl.State() == TopAbs_IN:
                                q = xyz(data[k]["surface"].Value(u, v))
                                break
                        ns.append(n)
                        inside.append(q)
                    angle = math.degrees(math.acos(float(np.clip(ns[0] @ ns[1], -1, 1))))
                    if angle < 0.5:
                        relation = "smooth"
                    elif all(q is not None for q in inside):
                        sign = np.dot(inside[0]-p, ns[1]) + np.dot(inside[1]-p, ns[0])
                        if abs(sign) > 1e-10:
                            relation = "concave" if sign > 0 else "convex"
                except (RuntimeError, ValueError, TypeError):
                    pass
                for k, n in ((i, j), (j, i)):
                    rows[k]["neighbours"].append(dict(face=n, edge=relation, angle_deg=angle))


def analyze(path, pull, mold=None):
    started = time.perf_counter()
    pull = unit(pull)
    shape = read_step(path)
    rows, data, rays = inventory(shape, pull)
    inventory_seconds = time.perf_counter() - started
    from features import build_features, make_proposals
    features, families = build_features(rows, data, rays, pull)
    proposals = make_proposals(features, families, data, rays)
    if mold:
        from mold_contact import contacts
        contacts(rows, Path(mold))
    for row in rows:
        # Exact B-rep is the lookup cache. Four interior probes are retained for QA;
        # visibility used sample_count points, not only these stored probes.
        select = np.linspace(0, len(row["samples"])-1, 4, dtype=int)
        row["samples"] = [row["samples"][i] for i in select]
        row["sample_normals"] = [row["sample_normals"][i] for i in select]
        row.pop("sample_weights")
        row["stored_probe_count"] = 4
    elapsed = time.perf_counter() - started
    return dict(format="prometheus-faces-1", units="mm", index_base=0,
                index_order="TopExp_Explorer FACE", source=Path(path).name,
                source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                pull=pull.tolist(), bbox=rays.box.tolist(), faces=rows,
                features=features, families=families, proposals=proposals,
                seconds=dict(inventory=inventory_seconds, total=elapsed), ray_count=rays.count,
                method=dict(ray="exact B-rep intersection", offset_mm=EPS,
                            samples="deterministic Halton UV, trimmed, Jacobian weighted",
                            limitations="Finite samples estimate area shares and release; not a swept-tool proof."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", type=Path)
    parser.add_argument("--pull", nargs=3, type=float, required=True)
    parser.add_argument("--mold", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = analyze(args.part, args.pull, args.mold)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        print(f"{len(result['faces'])} faces, {len(result['features'])} features, "
              f"{len(result['families'])} families, {result['seconds']['total']:.2f} s")
        return 0
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Cannot analyze part: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
