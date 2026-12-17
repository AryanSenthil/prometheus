"""Resolve a click against cached exact trimmed faces, and explain a stored proposal."""
import argparse
import base64
import io
import json
import math
from pathlib import Path
import sys
import time
import zlib


class FaceIndex:
    def __init__(self, document):
        self.document = document
        self.cache = {}

    def distance(self, face, point):
        # CAD loads only at first query, and only candidate faces are deserialized.
        from OCP.BRep import BRep_Builder
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.BRepTools import BRepTools
        from OCP.TopoDS import TopoDS_Shape
        from OCP.gp import gp_Pnt
        i = face["index"]
        if i not in self.cache:
            shape = TopoDS_Shape()
            raw = (zlib.decompress(base64.b64decode(face["brep_zlib_base64"]))
                   if "brep_zlib_base64" in face else face["brep"].encode("ascii"))
            BRepTools.Read_s(shape, io.BytesIO(raw), BRep_Builder())
            self.cache[i] = shape
        vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
        dist = BRepExtrema_DistShapeShape(vertex, self.cache[i])
        if not dist.IsDone():
            raise ValueError(f"distance query failed on face {i}")
        return float(dist.Value())

    def locate(self, point, face_id=None, tolerance=.2):
        if len(point) != 3 or not all(math.isfinite(x) for x in point):
            raise ValueError("point must have three finite coordinates")
        fs = self.document["faces"]
        if face_id is not None:
            if type(face_id) is not int:
                raise ValueError("face index must be an integer")
            if not 0 <= face_id < len(fs):
                raise ValueError("face index is out of range")
            distance = self.distance(fs[face_id], point)
            if distance > tolerance + 1e-6:
                raise ValueError(f"point is {distance:.4f} mm from the supplied face, beyond 0.2 mm")
            return face_id, distance, []
        candidates = []
        for f in fs:
            lo, hi = f["bbox"]
            lower = math.sqrt(sum(max(lo[j]-point[j], 0, point[j]-hi[j])**2 for j in range(3)))
            if lower <= tolerance + 1e-6:
                candidates.append((lower, f["index"]))
        best, found, ties, nearby = math.inf, None, [], []
        for lower, i in sorted(candidates):
            distance = self.distance(fs[i], point)
            if distance <= tolerance + 1e-6:
                nearby.append((distance,i))
            if distance < best - 1e-6:
                best, found, ties = distance, i, []
            elif abs(distance-best) <= 1e-6:
                ties.append(i)
        if found is None or best > tolerance + 1e-6:
            raise ValueError("no face within 0.2 mm of the point")
        if best > 1e-6:
            ties = [i for _,i in sorted(nearby) if i!=found]
        return found, best, ties


def direction_text(direction):
    for i, axis in enumerate("XYZ"):
        if abs(abs(direction[i])-1) < 1e-5:
            return ("+" if direction[i] > 0 else "-") + axis
    return "(" + ", ".join(f"{x:.3f}" for x in direction) + ")"


def answer(document, point, face_id=None, index=None):
    started = time.perf_counter()
    if document.get("format") != "prometheus-faces-1":
        raise ValueError("unsupported face knowledge format")
    index = index or FaceIndex(document)
    i, distance, ties = index.locate(point, face_id)
    face = document["faces"][i]
    if ties:
        return dict(face=None, nearest_face=i, distance_mm=distance,
                    ambiguous_faces=[i]+ties, needs_face_index=True,
                    feature=None, state=None, proposal=None, alternatives=[],
                    text="This offset point is near more than one face; supply the picked face index before approving a release.",
                    seconds=time.perf_counter()-started)
    feature = next((f for f in document["features"] if f["id"] in face["features"]), None)
    proposal_ids = feature["proposals"] if feature else []
    available = {p["id"]: p for p in document["proposals"]}
    proposals = [available[p] for p in proposal_ids]
    proposal = proposals[0] if proposals else None
    if feature:
        sentence = f"This is a {feature['name']}."
    else:
        sentence = f"This is a {face['type']} face."
    state = feature["state"] if feature else face["state"]
    if proposal and proposal["kind"] != "compound":
        n = len(proposal["features"])
        action = "step" if proposal["kind"] == "lifter" else "slide"
        subject = f"all {n} matching features" if n > 1 else "this feature"
        sentence += (f" It is an undercut for this pull; {subject} can "
                     f"{action} {direction_text(proposal['direction'])}, "
                     f"{proposal['travel_mm']:.2f} mm—approve {'all '+str(n) if n > 1 else 'this feature'}?")
    elif state == "undercut":
        sentence += " It is an undercut for this pull; no tested release proposal is available."
    elif state == "split":
        sh = face["shares"]
        sentence += (f" Its sampled area is {sh['cavity']:.0%} cavity, {sh['core']:.0%} core, "
                     f"{sh['either']:.0%} either side and {sh['undercut']:.0%} trapped.")
    else:
        meanings = {"cavity": "It opens with the cavity", "core": "It opens with the core",
                    "either": "It is visible from both pull directions"}
        sentence += " " + meanings[state] + "."
    return dict(face=i, distance_mm=distance, ambiguous_faces=ties,
                needs_face_index=bool(ties), feature=feature["id"] if feature else None,
                state=state, face_state=face["state"], shares=face["shares"],
                proposal=proposal, alternatives=proposals[1:], text=sentence,
                seconds=time.perf_counter()-started)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("faces", type=Path)
    parser.add_argument("--point", type=float, nargs=3)
    parser.add_argument("--face", type=int)
    parser.add_argument("--serve", action="store_true", help="read point/face requests as JSON lines on stdin")
    args = parser.parse_args()
    try:
        document = json.loads(args.faces.read_text(encoding="utf-8"))
        if args.serve:
            index = FaceIndex(document)
            # Warm CAD imports before signalling ready; no network or file watcher.
            from OCP.BRepExtrema import BRepExtrema_DistShapeShape
            print(json.dumps({"ready":True,"requires_face_index":True,"tolerance_mm":0.2}),flush=True)
            for line in sys.stdin:
                try:
                    request=json.loads(line)
                    if not isinstance(request,dict) or request.get("face") is None:
                        raise ValueError("renderer face index is required for click requests")
                    result=answer(document,request["point"],request["face"],index)
                except (ValueError,RuntimeError,KeyError,TypeError) as exc:
                    result={"error":str(exc)}
                print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)
            return 0
        if args.point is None:
            parser.error("--point or --serve is required")
        result = answer(document, args.point, args.face)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        print(result["text"])
        return 0
    except (ValueError, RuntimeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
