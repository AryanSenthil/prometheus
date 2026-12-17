"""Exact-surface side-action discovery. Units mm; no fixture or truth inputs.

stock_frame: {basis: column vectors, min: local corner, max: local corner,
              out: optional output directory}. Region files use world coordinates.
Sampling is evidence, not a mathematical certification of every surface point.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_key, '1')
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT/'tools'/'faces'), str(ROOT/'tools'), str(ROOT/'engine')]
import numpy as np
import faces
import features
from regions import (bbox, box, clean_solids, common, entities, frame, fuse,
                     ocp_cut, read_step, transform, volume, write_step, triangles,
                     write_stl, BRepCheck_Analyzer)
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_IN, TopAbs_ON
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Dir, gp_Lin, gp_Vec, gp_Ax2


def unit(d):
    return faces.unit(d)


def inside(shape, p, tol=1e-6):
    c = BRepClass3d_SolidClassifier(shape, gp_Pnt(*np.asarray(p, float)), tol)
    return c.State() in (TopAbs_IN, TopAbs_ON)


def exact_gaps(part, pull, pitch=.5):
    """Fine parallel exact B-rep rays, with entry/exit parity and face IDs.

    Faces supply a second, independent detection channel for sub-grid features.
    Only store trapped intervals, not a dense volume or a mesh.
    """
    basis = frame(pull)
    lo, hi = bbox(transform(part, basis.T))
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(part, 1e-7)
    result, odd = [], 0
    for x in np.arange(lo[0]+pitch*.5, hi[0], pitch):
        for y in np.arange(lo[1]+pitch*.5, hi[1], pitch):
            origin = basis @ np.array([x, y, lo[2]-1])
            inter.Perform(gp_Lin(gp_Pnt(*origin), gp_Dir(*pull)), 0, float(hi[2]-lo[2]+2))
            hits = sorted(float(inter.WParameter(i)) for i in range(1, inter.NbPnt()+1))
            hits = [v for i,v in enumerate(hits) if i == 0 or v-hits[i-1] > 1e-5]
            if len(hits) % 2:
                odd += 1
                continue
            for a,b in zip(hits[1:-1:2], hits[2::2]):
                if b-a > .02:
                    result.append((origin + pull*(a+b)/2, (b-a)*pitch*pitch))
    return result, odd


def feature_samples(feature, data, trapped_only=True, per_face=18):
    points, normals = [], []
    for i in feature['faces']:
        d = data[i]
        ids = np.flatnonzero(~d['plus'] & ~d['minus']) if trapped_only else np.arange(len(d['pts']))
        if len(ids):
            ids = ids[np.linspace(0,len(ids)-1,min(per_face,len(ids)),dtype=int)]
            points.extend(d['pts'][ids]); normals.extend(d['normals'][ids])
    return np.asarray(points).reshape(-1,3), np.asarray(normals).reshape(-1,3)


def candidate_directions(feature, rows, data, pull):
    """Own analytic axis, wall intersections/SVD, normals, then the sphere."""
    axes = []
    for i in feature['faces']:
        if rows[i]['type'] in ('cylinder','cone'):
            axes.extend([unit(rows[i]['axis']), -unit(rows[i]['axis'])])
    normals = np.array([rows[i]['normal'] for i in feature['faces'] if rows[i]['type']=='plane'])
    for a,b in itertools.combinations(normals,2):
        c = np.cross(a,b)
        if np.linalg.norm(c) > 1e-6:
            axes.extend([unit(c), -unit(c)])
    if len(normals):
        axes.extend([np.linalg.svd(normals)[2][-1], -np.linalg.svd(normals)[2][-1]])
    axes.extend([unit(feature['axis']),-unit(feature['axis'])])
    axes.extend(normals)
    axes.extend([pull,-pull])
    unique = []
    for d in axes:
        if not any(d @ e > 1-1e-8 for e in unique):
            unique.append(d)
    yield from unique
    # Full-sphere fallback. Feasibility against all target normals prunes first.
    for i in range(642):
        z = 1-2*(i+.5)/642
        phi = i*math.pi*(3-math.sqrt(5))
        yield np.array([math.sqrt(1-z*z)*math.cos(phi),math.sqrt(1-z*z)*math.sin(phi),z])


def surface_moves(feature, rows, data, rays, pull, stock,deadline=None):
    pts, ns = feature_samples(feature,data)
    if len(pts)==0:
        return []
    origins = pts + ns*.004
    span = float(np.linalg.norm(stock[1]-stock[0])+5)
    results = []
    for index,d in enumerate(candidate_directions(feature,rows,data,pull)):
        if deadline is not None and time.perf_counter()>deadline:break
        if np.min(ns@d) < -1e-5:
            continue
        if index>=24:
            # Refine a feasible spherical sample on its tangent plane down to
            # 0.1 degree. Analytic axes are retained exactly, never quantized.
            def merit(e):
                if np.min(ns@e)<-1e-5:return (-1,-math.inf)
                values=[rays.hit(p,e) for p in origins]
                return (sum(v is None for v in values),min((v for v in values if v is not None),default=span))
            best=merit(d)
            for angle in (2.,1.,.5,.2,.1):
                tangent=frame(d)[:,:2]
                for sign in (-1,1):
                    for axis in tangent.T:
                        e=unit(d+sign*math.tan(math.radians(angle))*axis)
                        score=merit(e)
                        if score>best:d,best=e,score
        hits = [rays.hit(p,d) for p in origins]
        limit = min((h for h in hits if h is not None),default=span) - .02
        if limit <= .03:
            continue
        if all(h is None for h in hits):
            results.append(dict(direction=d,kind='slider',travel_mm=span,limit=span,priority=index))
        if limit > .03:
            for ride in (-pull,pull):
                # Scan monotonically rather than assume clear endpoints imply a clear step.
                upper = None
                axial = frame(d)
                lengths = []
                axial_edges=[]
                for face_id in feature['faces']:
                    bounds = bbox(transform(data[face_id]['face'],axial.T))
                    length = bounds[1,2]-bounds[0,2]
                    lengths.extend([length-.02,length,length+.02,length+.08])
                    from OCP.TopAbs import TopAbs_EDGE
                    from OCP.BRepAdaptor import BRepAdaptor_Curve
                    for raw in entities(data[face_id]['face'],TopAbs_EDGE):
                        curve=BRepAdaptor_Curve(TopoDS.Edge(raw))
                        if str(curve.GetType()).endswith('Line'):
                            start=np.asarray(curve.Value(curve.FirstParameter()).Coord())
                            end=np.asarray(curve.Value(curve.LastParameter()).Coord())
                            delta=end-start;size=np.linalg.norm(delta)
                            if size>.01 and abs(delta@d)/size>1-1e-7:axial_edges.append(float(size))
                steps = sorted(set(float(t) for t in [*np.geomspace(.03,limit,28),*lengths] if .005<t<limit))
                for t in steps:
                    if all(rays.hit(p+t*d,ride) is None for p in origins):
                        upper = t
                        break
                if upper is None:
                    continue
                lower = 0.
                for _ in range(12):
                    middle=(lower+upper)/2
                    if all(rays.hit(p+middle*d,ride) is None for p in origins): upper=middle
                    else: lower=middle
                stroke=upper+.02
                nearby=[t for t in lengths if abs(t-upper)<.08 and t>=upper]
                if nearby: stroke=min(nearby)
                analytic=[t for t in axial_edges if upper<=t<upper+.5]
                if analytic:stroke=min(analytic)+.002
                if stroke < limit:
                    results.append(dict(direction=d,kind='lifter',travel_mm=stroke,
                                        ride_direction=ride,limit=limit,priority=index))
        # Analytic solutions dominate a sampled sphere. Sphere candidates are refined below.
        if results and index >= 24:
            break
    wall_normals=[np.asarray(rows[i]['normal']) for i in feature['faces'] if rows[i]['type']=='plane']
    opposed=[n for n in wall_normals if any(n@m < -.99999 for m in wall_normals)]
    def support(p):
        return sum(abs(n@p['direction'])<1e-5 for n in opposed) if feature['kind'] in ('pocket','T-slot') else 0
    results.sort(key=lambda p:(p['priority']>=24,-support(p),p['priority'],
                              (p['kind']!='lifter' if feature['kind']=='pocket' and abs(p['direction']@pull)>.9 else p['kind']!='slider'),
                              p['travel_mm']))
    return results[:16]


def shape_samples(shape, count=48):
    pts = []
    for raw in entities(shape,TopAbs_FACE):
        face = TopoDS.Face(raw)
        surface=BRepAdaptor_Surface(face)
        p,n,_,_ = faces.sample_face(face,surface,count)
        pts.extend(p-n*.006)
        # Trimmed-face corners can expose a collision missed by interior Halton
        # points. Probe narrow strips near every UV boundary independently.
        u0,u1,v0,v1=faces.BRepTools.UVBounds_s(face)
        classifier=faces.BRepClass_FaceClassifier()
        for edge in (.001,.015,.985,.999):
            for along in (.002,.21,.49,.77,.998):
                for fu,fv in ((edge,along),(along,edge)):
                    u=u0+(u1-u0)*fu;v=v0+(v1-v0)*fv
                    classifier.Perform(face,faces.gp_Pnt2d(u,v),1e-8)
                    if classifier.State()!=TopAbs_IN:continue
                    sample=faces.evaluate(surface,face,u,v)
                    if sample is not None:pts.append(sample[0]-.006*sample[1])
    return np.array(pts)


def motion_clear(shape, part, moves, rays=None):
    """Trace whole move segments, not just poses. Exact surface intersections."""
    rays = rays or faces.Rays(part)
    pts = shape_samples(shape)
    offset = np.zeros(3)
    for move in moves:
        d, mm = unit(move['dir']),float(move['mm'])
        for p in pts+offset:
            rays.inter.Perform(gp_Lin(gp_Pnt(*p),gp_Dir(*d)),0,mm)
            hits=sorted(float(rays.inter.WParameter(i)) for i in range(1,rays.inter.NbPnt()+1))
            stops=[0.]+[h for i,h in enumerate(hits) if i==0 or h-hits[i-1]>1e-6]+[mm]
            for lower,upper in zip(stops,stops[1:]):
                if upper-lower<=.05:continue
                q=p+d*(lower+upper)*.5
                if not inside(part,q,1e-7):continue
                # A shallow tangent interval is not a >0.05 mm penetration.
                if all(inside(part,q+axis*sign*.05,1e-7) for axis in np.eye(3) for sign in (-1,1)):
                    return False, {'point':q.tolist(),'at_mm':(lower+upper)*.5,'direction':d.tolist()}
        offset += d*mm
    return True, None


def move(d,mm,start,end):
    return {'dir':np.asarray(d).tolist(),'mm':float(mm),'start':start,'end':end}


def construct(feature, proposal, rows, data, part, stock_shape, pull, boolean=None):
    cut_solid=ocp_cut if boolean is None else boolean.apply
    d = unit(proposal['direction']); af = frame(d)
    # Mostly trapped faces define the tool head. Partly trapped long well walls
    # must not drag the entire lower, differently directed well into the head.
    ids = [i for i in feature['faces'] if rows[i]['shares']['undercut'] > .45]
    if not ids: ids = feature['faces']
    if proposal.get('compact'):
        caps = [i for i in ids if rows[i]['type']=='plane' and np.dot(rows[i]['normal'],d)>.3]
        if caps: ids=caps
    bounds = np.array([bbox(transform(data[i]['face'],af.T)) for i in ids])
    a,b = bounds[:,0].min(0),bounds[:,1].max(0)
    a -= [.008,.008,.008]; b += [.008,.008,0]
    top = b[2]
    sb = bbox(transform(stock_shape,af.T))
    travel = float(proposal['travel_mm'])
    if proposal['kind']=='slider':
        b[2] = max(top+.1,sb[1,2]+.05)
        travel = b[2]-a[2]+.1
        moves = [move(d,travel,0,.14)]
    else:
        b[2] += .12 if proposal.get('compact') else min(3.,max(.12,(proposal['limit']-travel)*.35))
        ride = unit(proposal['ride_direction'])
        moves = [move(d,travel,.15,.3),move(ride,float(np.linalg.norm(bbox(stock_shape)[1]-bbox(stock_shape)[0])+5),.65,.88 if ride@pull<0 else .6)]
        if ride@pull>0: moves[1].update(start=.35,end=.6)
    circular = next((rows[i] for i in feature['faces'] if rows[i]['type']=='cylinder'),None)
    if circular is not None and feature['kind']=='through hole':
        a[2] += .010
    def envelope(end):
        if circular is not None and feature['kind'] in ('through hole','round seat'):
            center = np.asarray(circular['axis_origin']) @ af
            center[2] = a[2]
            return transform(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*center),gp_Dir(0,0,1)),
                                                     float(circular['radius_mm']),float(end-a[2])).Shape(),af)
        return transform(box(a,[b[0],b[1],end]),af)
    region = envelope(b[2])
    if proposal.get('compact') and len(ids)==1 and rows[ids[0]]['type']=='plane':
        cap=data[ids[0]]['face'];n=np.asarray(rows[ids[0]]['normal'])
        region=BRepPrimAPI_MakePrism(transform(cap,np.eye(3),-n*.004),gp_Vec(*(n*3.004))).Shape()
        a,b=bbox(transform(region,af.T))
    if proposal.get('section'):
        # A constant exact section keeps T-shaped and other non-rectangular
        # channels intact; a bounding rectangle wraps steel around their lips.
        low,high=bounds[:,0,2].max(),bounds[:,1,2].min()
        z=float((low+high)*.5 if high>low+.01 else (bounds[:,0,2].min()+bounds[:,1,2].max())*.5)
        slab=transform(box([a[0]+.008,a[1]+.008,z],[b[0]-.008,b[1]-.008,z+.002]),af)
        steel=cut_solid(slab,part)
        cap_faces=[]
        for raw in entities(steel,TopAbs_FACE):
            surf=BRepAdaptor_Surface(TopoDS.Face(raw))
            if str(surf.GetType()).endswith('Plane'):
                bb=bbox(transform(raw,af.T))
                if abs(bb[0,2]-z)<1e-5 and abs(bb[1,2]-z)<1e-5:
                    cap_faces.append(raw)
        pts,ns=feature_samples(feature,data)
        choices=[]
        for face in cap_faces:
            solid=BRepPrimAPI_MakePrism(transform(face,np.eye(3),d*(a[2]-z)),gp_Vec(*(d*(b[2]-a[2])))).Shape()
            score=sum(inside(solid,p+.01*n) for p,n in zip(pts,ns))
            if score:choices.append((score,solid))
        if not choices:raise ValueError('No exact section reaches a trapped sample')
        region=max(choices,key=lambda x:x[0])[1]
    piece = cut_solid(region,part)
    solids = list(entities(piece,TopAbs_SOLID))
    if not solids: raise ValueError('the region has no steel')
    if len(solids)>1:
        # Discard disconnected pieces only by trimming the region to the component
        # that actually touches the target feature, never export floating debris.
        pts,ns = feature_samples(feature,data)
        scored = [(sum(inside(s,p+.01*n) for p,n in zip(pts,ns)),s) for s in solids]
        _, best = max(scored,key=lambda pair:pair[0])
        others = [s for s in solids if not s.IsSame(best)]
        for other in others: region=cut_solid(region,other)
        piece=best
    ok, collision = motion_clear(piece,part,moves)
    if not ok: raise ValueError('complete body hits the part: '+json.dumps(collision))
    # The swept region includes its starting volume; the engine removes this whole
    # pocket from the stationary steel. A translational prism box is exact here.
    end = b.copy(); end[2] += travel
    pocket = envelope(end[2])
    return region,pocket,piece,moves


def make_features(rows,data,rays,pull):
    # Reuse analytic recognition; replace only its incomplete direction search.
    old = features.leaving
    features.leaving = lambda *args: []
    try: fs,families = features.build_features(rows,data,rays,pull)
    finally: features.leaving = old
    # An intersecting bore can split one cylindrical wall into disconnected
    # faces. Coaxial pieces still belong to one feature across that intersection.
    removed=set()
    for f in fs:
        if f['kind']!='through hole' or f['id'] in removed:continue
        base=next((rows[i] for i in f['faces'] if rows[i]['type']=='cylinder'),None)
        if base is None:continue
        for g in fs:
            if g is f or g['kind']!='through hole' or g['id'] in removed:continue
            other=next((rows[i] for i in g['faces'] if rows[i]['type']=='cylinder'),None)
            if other and abs(base['radius_mm']-other['radius_mm'])<.001 and features.axis_match(base,other):
                f['faces']=sorted(set(f['faces']+g['faces']));removed.add(g['id'])
    fs=[f for f in fs if f['id'] not in removed]
    # A split cylindrical ring is not a seat family; a shared huge support disk
    # can otherwise be assigned to every small cylindrical arc.
    used = set()
    for f in fs:
        if f['kind']=='T-slot':
            connected=[g for g in fs if g['kind']=='pocket' and set(f['faces'])&set(g['faces'])]
            f['faces']=sorted(set(f['faces'])|{i for g in connected for i in g['faces']})
    def order(f):
        circular=[rows[i]['radius_mm'] for i in f['faces'] if rows[i]['type']=='cylinder']
        return (f['kind']=='surface',f['kind']=='round seat',f['kind']!='through hole',
                min(circular) if circular else math.inf,f['kind']!='T-slot',len(f['faces']))
    ordered = sorted(fs,key=order)
    result=[]
    for f in ordered:
        trapped = {i for i in f['faces'] if rows[i]['shares']['undercut']>.001}
        if f['state']!='undercut' or not trapped-used: continue
        if f['kind']=='round seat' and any(len(rows[i]['features'])>2 for i in f['faces']):
            continue
        result.append(f); used.update(trapped)
    # Any omitted trapped face stays explicitly represented.
    for r in rows:
        if r['shares']['undercut']>.001 and r['index'] not in used:
            result.append(dict(id=f"face-{r['index']}",faces=[r['index']],kind='surface',axis=r['axis'] or r['normal'],
                               center=r['centroid'],depth_mm=0,shares=r['shares']))
    # Identical seats on a common axial plane form one family. The complete
    # connector is still cut and motion-tested; proximity alone cannot accept it.
    merged=[];consumed=set()
    for f in result:
        if f['id'] in consumed:continue
        if f['kind']=='round seat':
            group=[g for g in result if g['kind']=='round seat' and g['id'] not in consumed
                   and np.dot(g['axis'],f['axis'])>1-1e-6
                   and abs(g['depth_mm']-f['depth_mm'])<.02
                   and abs(np.dot(np.asarray(g['center'])-f['center'],f['axis']))<.2
                   and abs(g.get('diameter_mm',0)-f.get('diameter_mm',0))<.05]
            if len(group)>1:
                f=dict(f,id='family-'+f['id'],kind='seat family',members=group,
                       faces=sorted({i for g in group for i in g['faces']}))
                consumed.update(g['id'] for g in group)
        consumed.add(f['id']);merged.append(f)
    return merged


def find_actions(part_step, pull, stock_frame, choices=None, boolean=None):
    started=time.perf_counter()
    source=Path(part_step).resolve(); pull=unit(pull)
    part=read_step(source)
    basis=np.asarray(stock_frame['basis'],float)
    if basis.shape!=(3,3) or not np.allclose(basis.T@basis,np.eye(3),atol=1e-7) or np.linalg.det(basis)<.999:
        raise ValueError('stock_frame basis must be a right-handed orthonormal matrix')
    lo,hi=np.asarray(stock_frame['min'],float),np.asarray(stock_frame['max'],float)
    if lo.shape!=(3,) or hi.shape!=(3,) or not np.isfinite([lo,hi]).all() or np.any(hi<=lo):
        raise ValueError('stock_frame needs finite min and max corners')
    out=Path(stock_frame.get('out',ROOT/'out'/source.stem)).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('output must be inside the working root')
    out.mkdir(parents=True,exist_ok=True)
    stock_shape=transform(box(lo,hi),basis)
    print('Measuring analytic faces and trapped intervals.',flush=True)
    rows,data,rays=faces.inventory(part,pull)
    print('Face inventory complete.',flush=True)
    fs=make_features(rows,data,rays,pull)
    print(f'Recognized {len(fs)} feature groups.',flush=True)
    approvals=None
    if choices is not None:
        import options
        _,approvals=options.choices(choices,source,pull,ROOT)
        fs=[dict(id=f'choice-{i+1}',faces=p['faces'],kind='approved',axis=p['direction'],depth_mm=0,
                 center=np.mean([rows[j]['centroid'] for j in p['faces']],axis=0).tolist()) for i,p in enumerate(approvals)]
    actions=[]; accepted=[]; failures=[];attempts=[]
    search_budget=float(stock_frame.get('max_search_seconds',90))
    search_limited=False
    for number,f in enumerate(fs):
        if accepted:
            covered_pts,covered_ns=feature_samples(f,data)
            if len(covered_pts) and all(any(inside(a['region'],p+.01*n) for a in accepted) for p,n in zip(covered_pts,covered_ns)):
                continue
        if choices is None and time.perf_counter()-started>search_budget:
            pts,ns=feature_samples(f,data)
            point=pts[0]+.01*ns[0] if len(pts) else np.asarray(f['center'])
            failures.append(dict(unresolved=True,why='The local side-action search budget ended; this feature is retained for exact red-region construction.',point=point.tolist(),volume_mm3=0.,faces=f['faces'],feature=f['id']))
            search_limited=True;continue
        try:
            proposals=surface_moves(f,rows,data,rays,pull,bbox(stock_shape),started+search_budget) if approvals is None else [dict(approvals[number],limit=float(np.linalg.norm(hi-lo)),priority=0)]
        except Exception as error:
            failures.append(dict(unresolved=True,why=f'Action search failed: {error}',faces=f['faces'],feature=f['id']))
            continue
        if approvals is None:
            proposals = [variant for p in proposals for variant in
                         ([p,dict(p,compact=True)] if p['kind']=='lifter' else [p,dict(p,section=True)])]
        reason='No straight release or clear step followed by a main-pull ride was found.'
        found=False
        for proposal in proposals:
            if approvals is None and time.perf_counter()>started+search_budget:
                reason='The local side-action search budget ended; feature remains unresolved.'
                search_limited=True;break
            try:
                region,pocket,piece,moves=construct(f,proposal,rows,data,part,stock_shape,pull,boolean)
                # Deterministic precedence: later tools give up the full earlier
                # stroke envelope, so the earlier tool has a clear first move.
                for prior in accepted:
                    cut_solid=ocp_cut if boolean is None else boolean.apply
                    region=cut_solid(region,prior['pocket'])
                    piece=cut_solid(piece,prior['pocket'])
                if volume(piece)<.001: raise ValueError('earlier actions consume this entire region')
                ok,hit=motion_clear(piece,part,moves,rays)
                if not ok: raise ValueError('trimmed action intersects the part')
                name=f"{proposal['kind']}_{len(accepted)+1}"
                write_step(region,out/(name+'-region.step'))
                write_step(pocket,out/(name+'-pocket.step'))
                # A witness lies just into open space beside a trapped face.
                pts,ns=feature_samples(f,data)
                witnesses=[p+.01*n for p,n in zip(pts,ns) if inside(region,p+.01*n)]
                if not witnesses: raise ValueError('constructed region misses its trapped faces')
                rec=dict(name=name,kind=proposal['kind'],direction=unit(proposal['direction']).tolist(),travel_mm=moves[0]['mm'],moves=moves,
                         region_step=str(out/(name+'-region.step')),pocket_step=str(out/(name+'-pocket.step')),order=len(accepted),
                         frees=[dict(feature=f['id'],faces=f['faces'],point=witnesses[0].tolist(),volume_mm3=0.,volume_method='fine-ray estimate pending')],
                         leaves_with='none' if proposal['kind']=='slider' else ('core' if np.dot(proposal['ride_direction'],pull)<0 else 'cavity'),
                         evidence='exact B-rep face samples and continuous segment rays; finite sampling')
                actions.append(rec);accepted.append(dict(region=region,pocket=pocket,piece=piece,record=rec,feature=f))
                found=True
                print(f"Found {name}: {np.round(rec['direction'],5).tolist()}",flush=True)
                break
            except Exception as exc:
                reason=str(exc)
                attempts.append(dict(feature=f['id'],direction=np.asarray(proposal['direction']).tolist(),kind=proposal['kind'],
                                     compact=proposal.get('compact',False),section=proposal.get('section',False),why=reason))
        if not found:
            pts,ns=feature_samples(f,data)
            point=pts[0]+.01*ns[0] if len(pts) else np.asarray(f['center'])
            failures.append(dict(unresolved=True,why=reason,point=point.tolist(),volume_mm3=0.,faces=f['faces'],feature=f['id']))
    # Stagger every initial stroke in actual precedence order. Both mold halves
    # remain closed until all side actions have completed their first move.
    for i,a in enumerate(accepted):
        a['record']['moves'][0].update(start=.3*i/max(1,len(accepted)),end=.3*(i+1)/max(1,len(accepted)))
    # A feature split by recognition may already be covered by another tool.
    # Suppress only when every original trapped sample lies in accepted steel.
    retained=[]
    for failure in failures:
        pts,ns=feature_samples(failure,data)
        remaining=[p+.01*n for p,n in zip(pts,ns) if not any(inside(a['region'],p+.01*n) for a in accepted)]
        if remaining:
            failure['point']=remaining[0].tolist();retained.append(failure)
    failures=retained
    already={i for failure in failures for i in failure.get('faces',[])}
    for row in rows:
        i=row['index']
        if i in already or row['shares']['undercut']<.001:continue
        pts,ns=feature_samples({'faces':[i]},data,per_face=64)
        missing=next((p+.01*n for p,n in zip(pts,ns)
                      if not any(inside(a['region'],p+.01*n) for a in accepted)),None)
        if missing is not None:
            failures.append(dict(unresolved=True,why='A trapped face sample remains outside the accepted regions.',
                                 point=missing.tolist(),volume_mm3=0.,volume_method='face evidence; volume is counted by the separate gap records',faces=[i]))
    print('Checking the fine ray grid for uncovered gaps.',flush=True)
    if search_limited:
        gaps,odd=[],0
        print('Search budget reached; retaining exact face evidence and delegating gap geometry to the engine.',flush=True)
    else:gaps,odd=exact_gaps(part,pull)
    uncovered=[]
    # Classify exact gaps into built regions; never silently drop grid-only gaps.
    classifiers=[BRepClass3d_SolidClassifier(a['region']) for a in accepted]
    estimates=np.zeros(len(accepted))
    for point,v in gaps:
        found=False
        for i,c in enumerate(classifiers):
            c.Perform(gp_Pnt(*point),1e-6)
            if c.State() in (TopAbs_IN,TopAbs_ON):
                estimates[i]+=v;found=True;break
        if not found: uncovered.append((point,v))
    for a,v in zip(accepted,estimates):
        a['record']['frees'][0].update(volume_mm3=float(v),volume_method='0.5 mm exact ray quadrature')
    if uncovered:
        # Spatial components preserve separate unresolved regions and total volume.
        from scipy.spatial import cKDTree
        points=np.array([p for p,v in uncovered]);tree=cKDTree(points)
        remaining=set(range(len(points)))
        while remaining:
            seed=min(remaining);remaining.remove(seed);queue=[seed];component=[]
            while queue:
                i=queue.pop();component.append(i)
                near=set(tree.query_ball_point(points[i],.9))&remaining
                remaining-=near;queue.extend(near)
            ids=np.array(component);bb=np.array([points[ids].min(0)-.2,points[ids].max(0)+.2])
            failures.append(dict(unresolved=True,why='Fine exact rays find trapped space outside every accepted region.',point=points[seed].tolist(),
                                 volume_mm3=float(sum(uncovered[i][1] for i in component)),bbox=bb.tolist(),ray_count=len(component)))
    # Identify the complete connected recess as context, including its visible
    # walls. A truth witness may name a cavity wall rather than the trapped subset.
    for failure in failures:
        component=set(failure.get('faces',[]));queue=list(component)
        while queue:
            i=queue.pop()
            for adjacent in rows[i]['neighbours']:
                j=adjacent['face']
                if adjacent['edge']=='concave' and j not in component:
                    component.add(j);queue.append(j)
        if component:failure['context_faces']=sorted(component)
    actions.extend(failures)
    manifest={'part':str(source),'pull':pull.tolist(),'actions':actions,'seconds':time.perf_counter()-started,
              'search_limited':search_limited,
              'grid_pitch_mm':.5,'odd_rays':odd,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'implementation_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'rejected_candidates':attempts,
              'limitations':['Finite ray and face sampling does not certify unsampled geometry.']}
    (out/'actions.json').write_text(json.dumps(manifest,indent=2))
    return actions


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part');parser.add_argument('--pull',nargs=3,type=float,required=True)
    parser.add_argument('--out',required=True);parser.add_argument('--stock',type=float,default=20)
    parser.add_argument('--choices');parser.add_argument('--pins')
    args=parser.parse_args();part=read_step(args.part);basis=frame(args.pull)
    lo,hi=bbox(transform(part,basis.T));lo-=args.stock;hi+=args.stock
    stock={'basis':basis.tolist(),'min':lo.tolist(),'max':hi.tolist(),'out':args.out}
    actions=find_actions(args.part,args.pull,stock,args.choices)
    if args.pins:
        import options
        notes=[]
        pieces=[dict(role=a['kind'],shape=ocp_cut(read_step(a['region_step']),part)) for a in actions if not a.get('unresolved')]
        accepted,refused=options.pins(args.pins,part,basis,lo,hi,pieces,notes)
        result={'accepted':[],'refused':[],'notes':notes}
        for key,items in [('accepted',accepted),('refused',refused)]:
            for p in items:
                filename=('refused_' if key=='refused' else '')+p['name']+'.step'
                write_step(p['shape'],Path(args.out)/filename)
                result[key].append({'name':p['name'],'file':filename,'reason':p.get('reason')})
        (Path(args.out)/'pins.json').write_text(json.dumps(result,indent=2))
    print(f"{sum(not a.get('unresolved',False) for a in actions)} actions; {sum(a.get('unresolved',False) for a in actions)} unresolved records.")


if __name__=='__main__': main()
