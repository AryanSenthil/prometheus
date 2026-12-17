"""Conservative feature recognition from analytic surfaces and exact edge adjacency."""
import math
import numpy as np


def axis_match(a, b):
    ea, eb = np.array(a["axis"]), np.array(b["axis"])
    return (abs(ea @ eb) > .9999 and
            np.linalg.norm(np.cross(np.array(a["axis_origin"]) - b["axis_origin"], ea)) < .05)


def joined_components(ids, connected):
    left, groups = set(ids), []
    while left:
        todo, group = [min(left)], []
        left.remove(todo[0])
        while todo:
            i = todo.pop()
            group.append(i)
            near = {j for j in left if connected(i, j)}
            left -= near
            todo.extend(sorted(near))
        groups.append(sorted(group))
    return groups


def build_features(rows, data, rays, pull):
    from faces import EPS, unit
    adjacent = [{n["face"] for n in r["neighbours"]} for r in rows]
    round_ids = [r["index"] for r in rows if r["type"] in ("cone", "cylinder")]
    groups = joined_components(round_ids, lambda i, j: j in adjacent[i] and axis_match(rows[i], rows[j]))
    features, used = [], set()
    for group in groups:
        base = min(group, key=lambda i: abs(rows[i].get("semi_angle_deg", 0)))
        axis = unit(rows[base]["axis"])
        origin = np.array(rows[base]["axis_origin"])
        p = data[base]["pts"]
        radial = p - origin - np.outer((p-origin) @ axis, axis)
        inward = float(np.mean(np.sum(radial * data[base]["normals"], axis=1))) < 0
        radii = np.linalg.norm(radial, axis=1)
        diameter = float(2 * np.median(radii))
        floors = []
        for j in sorted(set().union(*(adjacent[i] for i in group)) - set(group)):
            r = rows[j]
            if r["type"] != "plane" or abs(np.dot(r["normal"], axis)) < .999:
                continue
            center = np.array(r["centroid"])
            off = np.linalg.norm(np.cross(center-origin, axis))
            # A cap is a compact disk, not the common plate surrounding 25 seats.
            if off < .1 and r["area_mm2"] <= math.pi * (diameter / 2 + .2)**2 * 1.02:
                floors.append(j)
        group = sorted(set(group + floors))
        # Include small transition blends only when bounded by this same round feature.
        for j in sorted(set().union(*(adjacent[i] for i in group)) - set(group)):
            if rows[j]["type"] in ("bspline", "torus") and rows[j]["area_mm2"] < diameter:
                if len(adjacent[j] & set(group)) >= 2:
                    group.append(j)
        all_pts = np.concatenate([data[i]["pts"] for i in group])
        # Exact extrema of the surfaces along their axial parameter (not sample extrema).
        axial_ends = []
        for i in group:
            from OCP.BRepTools import BRepTools
            u0, u1, v0, v1 = BRepTools.UVBounds_s(data[i]["face"])
            if rows[i]["type"] in ("cone", "cylinder"):
                axial_ends += [np.dot(data[i]["surface"].Value((u0+u1)/2, v).Coord(), axis) for v in (v0,v1)]
            elif rows[i]["type"] == "plane":
                axial_ends.append(np.dot(rows[i]["centroid"], axis))
        depth = max(axial_ends) - min(axial_ends)
        if floors:
            opening = unit(rows[floors[0]]["normal"])
            if not inward:
                opening = -opening
        else:
            opening = axis
        kind = ("round seat" if floors else "through hole") if inward else "round boss"
        feature = dict(id=f"feature-{len(features)}", kind=kind, faces=sorted(group),
                       name=f"{kind}, {diameter:.1f} mm across, {depth:.2f} mm {'deep' if inward else 'high'}",
                       diameter_mm=diameter, depth_mm=float(depth), axis=opening.tolist(),
                       center=np.mean(all_pts, axis=0).tolist(),
                       floor_faces=floors, recognition="analytic coaxial surfaces and shared edges")
        features.append(feature)
        used.update(group)
    # Planar concave components recognize pockets and T channels without relying on names.
    flat_ids = [i for i, r in enumerate(rows) if i not in used and r["type"] == "plane"]
    concave = [{n["face"] for n in r["neighbours"] if n["edge"] == "concave"} for r in rows]
    for group in joined_components(flat_ids, lambda i,j: j in concave[i]):
        if len(group) < 3:
            continue
        normals = np.array([rows[i]["normal"] for i in group])
        # Avoid swallowing a whole casing with unrelated concave connections.
        if len(group) > 12:
            continue
        from OCP.TopAbs import TopAbs_WIRE
        from faces import explore
        largest = max(group,key=lambda i:rows[i]["area_mm2"])
        if len(explore(data[largest]["face"],TopAbs_WIRE)) > 1:
            # A support with an inner wire surrounds a protrusion; it is not a
            # closed pocket floor. Preserve it for the convex-cap recognition.
            continue
        axial = np.linalg.svd(normals)[2][-1]
        channel = np.max(np.abs(normals @ axial)) < 1e-4
        under_faces = [i for i in group if rows[i]["shares"]["undercut"] > .99]
        kind = "T-slot" if channel and len(under_faces) >= 2 and len(group) >= 5 else "pocket"
        if kind == "T-slot":
            # The neck walls join the underside shoulders at convex edges; the
            # concave-only component contains just the wider lower channel.
            neck = set()
            for i in under_faces:
                for j in adjacent[i] - set(group) - used:
                    if (rows[j]["type"] == "plane" and
                        abs(np.dot(rows[j]["normal"],axial)) < 1e-5 and
                        abs(np.dot(rows[j]["normal"],rows[i]["normal"])) < 1e-5):
                        neck.add(j)
            group = sorted(set(group) | neck)
            normals = np.array([rows[i]["normal"] for i in group])
        sizes = np.max([rows[i]["bbox"][1] for i in group], axis=0) - np.min([rows[i]["bbox"][0] for i in group], axis=0)
        opening = axial if channel else np.average(normals, axis=0, weights=[rows[i]["area_mm2"] for i in group])
        if np.linalg.norm(opening) < 1e-8:
            opening = pull
        feature = dict(id=f"feature-{len(features)}", kind=kind, faces=group,
                       name=f"{kind}, " + " by ".join(f"{v:.1f}" for v in sorted(sizes)) + " mm",
                       size_mm=sizes.tolist(), depth_mm=float(min(sizes)), axis=unit(opening).tolist(),
                       center=np.mean([rows[i]["centroid"] for i in group], axis=0).tolist(),
                       recognition="connected concave planar faces")
        features.append(feature)
        used.update(group)
    # Rectangular protrusions: a compact planar cap with convex side walls, which
    # terminate at a concave shoulder on a larger support face. This avoids naming
    # arbitrary long casing faces as ribs or lips solely from their bounding box.
    for i, r in enumerate(rows):
        if i in used or r["type"] != "plane":
            continue
        sides = sorted({n["face"] for n in r["neighbours"] if n["edge"] == "convex"
                        and rows[n["face"]]["type"] == "plane" and n["face"] not in used})
        if len(sides) != 4:
            continue
        normal = np.array(r["normal"])
        if any(abs(np.dot(rows[j]["normal"],normal)) > 1e-5 for j in sides):
            continue
        supports = set.intersection(*(concave[j] - {i} - set(sides) for j in sides))
        if not supports:
            continue
        surface = data[i]["surface"].Plane()
        x,y = np.array(surface.XAxis().Direction().Coord()),np.array(surface.YAxis().Direction().Coord())
        from OCP.BRepTools import BRepTools
        u0,u1,v0,v1 = BRepTools.UVBounds_s(data[i]["face"])
        width,length = sorted((abs(u1-u0),abs(v1-v0)))
        support = min(supports,key=lambda j:abs(np.dot(np.array(rows[j]["centroid"])-r["centroid"],normal)))
        height = abs(np.dot(np.array(rows[support]["centroid"])-r["centroid"],normal))
        if min(width,height) < 1e-6:
            continue
        kind = ("rib" if height >= width else "lip") if length/width >= 4 else "rectangular boss"
        group = [i]+sides
        features.append(dict(id=f"feature-{len(features)}",kind=kind,faces=sorted(group),
                             name=f"{kind}, {width:.1f} by {length:.1f} mm, {height:.1f} mm high",
                             size_mm=[width,length,float(height)],depth_mm=float(height),
                             center=r["centroid"],axis=normal.tolist(),
                             recognition="convex cap and four walls on a shared concave shoulder"))
        used.update(group)
    for i, r in enumerate(rows):
        if i in used:
            continue
        # No invented product purpose for a surface that cannot be grouped confidently.
        features.append(dict(id=f"feature-{len(features)}", kind="surface", faces=[i],
                             name=f"{r['type']} surface, {r['area_mm2']:.1f} square mm",
                             center=r["centroid"], axis=r["normal"], depth_mm=0.,
                             recognition="unclassified surface; not a recognized manufacturing feature"))
    for f in features:
        area = sum(rows[i]["area_mm2"] for i in f["faces"])
        f["shares"] = {k: sum(rows[i]["area_mm2"] * rows[i]["shares"][k] for i in f["faces"])/area
                       for k in ("cavity", "core", "either", "undercut")}
        # A feature requires side action if any constituent patch is trapped.
        f["state"] = "undercut" if f["shares"]["undercut"] > 1e-6 else (
            max(f["shares"], key=f["shares"].get) if max(f["shares"].values()) > .999999 else "split")
        for i in f["faces"]:
            rows[i]["features"].append(f["id"])
        f["leaving"] = []
        if f["state"] == "undercut" and f["kind"] != "surface":
            f["leaving"] = leaving(f, rows, data, rays, pull)
    families = build_families(features)
    return features, families


def leaving(feature, rows, data, rays, pull):
    from faces import unit, EPS
    axis = unit(feature["axis"])
    points, normals = [], []
    for i in feature["faces"]:
        # Every constituent face contributes; evenly spaced original interior samples.
        select = np.linspace(0, len(data[i]["pts"])-1, min(12, len(data[i]["pts"])), dtype=int)
        points.extend(data[i]["pts"][select])
        normals.extend(data[i]["normals"][select])
    points, normals = np.array(points), np.array(normals)
    origins = points + EPS * normals
    candidates = [axis, -axis]
    for i in feature["faces"]:
        if rows[i]["type"] == "plane":
            candidates.append(unit(rows[i]["normal"]))
    candidates.extend([np.array(e, float) * s for e in np.eye(3) for s in (1, -1)])
    unique, result = [], []
    for direction in candidates:
        if any(np.dot(direction, e) > .99999 for e in unique):
            continue
        unique.append(direction)
        # A direction into a face cannot release the rigid insert.
        if np.min(normals @ direction) < -1e-5:
            continue
        hits = [rays.hit(p, direction) for p in origins]
        finite = [h for h in hits if h is not None]
        slider = None
        if not finite:
            # Travel to beyond the part bounding box + the spec's default 20 mm stock.
            end = np.where(direction >= 0, rays.box[1]+20, rays.box[0]-20)
            distances = [(end[j]-origins[:,j])/direction[j] for j in range(3) if abs(direction[j]) > 1e-9]
            travel = float(np.max(np.min(distances, axis=0)))
            slider = dict(direction=direction.tolist(), kind="slider", travel_mm=travel,
                               clear_mm=float(feature["depth_mm"]), tested_points=len(points),
                               evidence="all sampled rays leave the part; travel exits default stock")
            result.append(slider)
        limit = (min(finite) if finite else rays.length) - EPS
        # A lifter must complete the step before the first collision, then clear along a main pull.
        depth = max(feature["depth_mm"], .05)
        initial = min(depth + .01, limit)
        if initial <= .005:
            continue
        best = None
        for ride in (-pull, pull):
            def clears(t):
                return all(rays.hit(p + t * direction, ride) is None for p in origins)
            upper = initial
            while upper < limit and not clears(upper):
                upper = min(limit, upper * 2)
            if not clears(upper):
                continue
            # Use the measured full feature depth plus 0.01 mm when it clears.
            # A sample-minimum stroke can be shorter than the true rim height.
            if feature["kind"] not in ("round seat", "round boss", "through hole"):
                lower = 0.
                for _ in range(12):
                    if upper-lower < .01:
                        break
                    middle = (upper+lower)/2
                    if clears(middle):
                        upper = middle
                    else:
                        lower = middle
            if best is None or upper < best[0]:
                best = (upper, ride)
        if best:
            result.append(dict(direction=direction.tolist(), kind="lifter", travel_mm=float(best[0]),
                               ride_direction=best[1].tolist(), tested_points=len(points),
                               first_obstacle_mm=float(min(finite)) if finite else None,
                               evidence="sampled step segment clear, followed by clear main-pull rays"))
    # Preserve own-axis-first order, not shortest travel at an arbitrary direction.
    return result


def signature(f):
    return (f["kind"], round(f.get("diameter_mm", 0), 1), round(f["depth_mm"], 1),
            tuple(round(v, 3) for v in f["axis"]), tuple(round(v,1) for v in f.get("size_mm",[])))


def build_families(features):
    families, buckets = [], {}
    for f in features:
        if f["kind"] != "surface":
            buckets.setdefault(signature(f), []).append(f)
    for key, group in buckets.items():
        axis = np.array(group[0]["axis"])
        # Separate identical geometry on distinct axial plate levels.
        for ids in joined_components(range(len(group)), lambda i,j:
                                     abs(np.dot(np.array(group[i]["center"])-group[j]["center"], axis)) < .2):
            fs = [group[i] for i in ids]
            family = dict(id=f"family-{len(families)}", features=[f["id"] for f in fs],
                          faces=sorted({i for f in fs for i in f["faces"]}), count=len(fs),
                          kind=fs[0]["kind"], shape_signature=list(key), axis=axis.tolist())
            families.append(family)
            for f in fs:
                f["family"] = family["id"]
    return families


def make_proposals(features, families, data=None, rays=None):
    proposals = []
    by_id = {f["id"]: f for f in features}
    for f in features:
        f["proposals"] = []
        for move in f["leaving"]:
            p = dict(id=f"proposal-{len(proposals)}", scope="feature", features=[f["id"]],
                     faces=f["faces"], **move)
            proposals.append(p)
            f["proposals"].append(p["id"])
    for family in families:
        fs = [by_id[i] for i in family["features"]]
        family["proposals"] = []
        if len(fs) < 2 or not fs[0]["leaving"]:
            continue
        for reference in fs[0]["leaving"]:
            moves = []
            for f in fs:
                match = next((m for m in f["leaving"] if m["kind"] == reference["kind"] and
                              np.dot(m["direction"], reference["direction"]) > .9999 and
                              (m["kind"] != "lifter" or np.dot(m["ride_direction"], reference["ride_direction"]) > .9999)), None)
                if match:
                    moves.append(match)
            if len(moves) != len(fs):
                continue
            travel = max(m["travel_mm"] for m in moves)
            if any((m.get("first_obstacle_mm") or math.inf) <= travel + .002 for m in moves):
                continue
            if data is not None and reference["kind"] == "lifter":
                # Verify the common stroke, not merely each member's different stroke.
                direction = np.array(reference["direction"])
                ride = np.array(reference["ride_direction"])
                valid = True
                for i in family["faces"]:
                    select = np.linspace(0, len(data[i]["pts"])-1, 12, dtype=int)
                    origins = data[i]["pts"][select] + .002*data[i]["normals"][select]
                    if not rays.clear(origins, direction, travel).all() or not rays.clear(origins+travel*direction, ride).all():
                        valid = False
                        break
                if not valid:
                    continue
            p = dict(reference, id=f"proposal-{len(proposals)}", scope="family", family=family["id"],
                     features=family["features"], faces=family["faces"], travel_mm=travel,
                     evidence="each feature tested separately; common connector/tool body not yet built")
            proposals.append(p)
            family["proposals"].append(p["id"])
        for f in fs:
            f["proposals"] = family["proposals"] + f["proposals"]
    # Offer alike features on separate plates as separate actions, never one giant lifter.
    combined = {}
    for family in families:
        if family["proposals"]:
            combined.setdefault(str(family["shape_signature"]), []).append(family)
    for group in combined.values():
        if len(group) < 2:
            continue
        actions = [next(p for p in proposals if p["id"] == f["proposals"][0]) for f in group]
        p = dict(id=f"proposal-{len(proposals)}", scope="multiple_families", kind="compound",
                 features=[i for f in group for i in f["features"]],
                 faces=sorted({i for f in group for i in f["faces"]}),
                 actions=[a["id"] for a in actions], action_count=len(actions))
        proposals.append(p)
        for i in p["features"]:
            by_id[i]["proposals"].append(p["id"])
    return proposals
