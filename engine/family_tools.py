"""Discover repeated analytic features and trim their tools against riding walls."""
import json
import subprocess
import sys
from regions import *
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone
from OCP.TopAbs import TopAbs_REVERSED


def repeated_shallow(shape):
    groups={}
    for face in entities(shape,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(face))
        kind=surf.GetType()
        if kind not in (GeomAbs_Cylinder,GeomAbs_Cone):continue
        analytic=surf.Cylinder() if kind==GeomAbs_Cylinder else surf.Cone()
        radius=analytic.Radius() if kind==GeomAbs_Cylinder else analytic.RefRadius()
        axis=np.array(analytic.Axis().Direction().Coord())
        extent=np.diff(bbox(transform(face,frame(axis).T)),axis=0)[0,2]
        if radius<=0 or extent>radius:continue
        key=(str(kind),round(radius,1),round(extent,1))
        groups[key]=groups.get(key,0)+1
    return max(groups.values(),default=0)>=8


def part_frame(shape,pull):
    """Anchor the transverse planning axes to exact part geometry, not world X."""
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.BRep import BRep_Tool
    direction=np.asarray(pull,float);direction/=np.linalg.norm(direction)
    points=np.array([BRep_Tool.Pnt_s(TopoDS.Vertex(v)).Coord() for v in entities(shape,TopAbs_VERTEX)])
    center=points.mean(0);q=points-center;q-=np.outer(q@direction,direction)
    axis=np.linalg.svd(q,full_matrices=False)[2][0]
    candidates=[]
    for raw in entities(shape,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(raw))
        if surf.GetType()!=GeomAbs_Plane:continue
        normal=np.array(surf.Plane().Axis().Direction().Coord())
        normal-=direction*(normal@direction);norm=np.linalg.norm(normal)
        if norm>1e-6:candidates.append(normal/norm)
    if candidates:
        nearest=max(candidates,key=lambda n:abs(n@axis))
        if abs(nearest@axis)>.99:axis=nearest
    anchor=next((p for p in q if abs(p@axis)>1e-3),q[0])
    if axis@anchor<0:axis=-axis
    axis-=direction*(axis@direction);axis/=np.linalg.norm(axis)
    return np.stack([np.cross(axis,direction),axis,direction],axis=1)


def start_inventory(source,pull,out,shape):
    if not repeated_shallow(shape):return None
    target=out/'faces.json'
    stream=(out/'faces.log').open('w',encoding='utf-8')
    proc=subprocess.Popen([sys.executable,'-X','utf8','-B',str(Path(__file__).with_name('faces.py')),
                           str(source),'--pull',*[str(v) for v in pull],'--out',str(target)],
                          stdout=stream,stderr=subprocess.STDOUT)
    return proc,stream,target


def finish_inventory(task):
    if task is None:return {},[]
    proc,stream,target=task
    try:code=proc.wait()
    finally:stream.close()
    if code:raise ValueError('Repeated-feature face analysis failed; see faces.log')
    data=json.loads(target.read_text(encoding='utf-8'))
    family_ids={f['id'] for f in data['families'] if f['kind']=='round seat' and f['count']>=8}
    chosen={}
    for p in data['proposals']:
        if p.get('scope')=='family' and p['kind']=='lifter' and p['family'] in family_ids:
            chosen.setdefault(p['family'],p)
    return data,list(chosen.values())


def family_frame(data,proposal,shape):
    direction=np.asarray(proposal['direction'],float);direction/=np.linalg.norm(direction)
    transverse=np.asarray(data['pull'],float)
    transverse-=direction*(transverse@direction)
    if np.linalg.norm(transverse)>1e-6:
        transverse/=np.linalg.norm(transverse)
        return np.stack([transverse,np.cross(direction,transverse),direction],axis=1)
    centers=np.array([f['center'] for f in data['features'] if f['id'] in proposal['features']])
    centered=centers-centers.mean(0);centered-=np.outer(centered@direction,direction)
    axis=np.linalg.svd(centered,full_matrices=False)[2][0]
    # Snap the statistical layout direction to an actual lateral plane normal.
    # This retains exact geometric axes and rigid-rotation invariance.
    candidates=[]
    for raw in entities(shape,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(raw))
        if surf.GetType()!=GeomAbs_Plane:continue
        normal=np.array(surf.Plane().Axis().Direction().Coord())
        normal-=direction*(normal@direction)
        norm=np.linalg.norm(normal)
        if norm<1e-6:continue
        normal/=norm
        candidates.append(normal)
    if candidates:
        nearest=max(candidates,key=lambda n:abs(n@axis))
        if abs(nearest@axis)>.999:axis=nearest
    axis-=direction*(axis@direction);axis/=np.linalg.norm(axis)
    return np.stack([axis,np.cross(direction,axis),direction],axis=1)


def round_bounds(faces,ids,basis):
    """Analytic full-round bounds, stable for nearly axial rotated circles."""
    from OCP.BRepTools import BRepTools
    bounds=[]
    for index in ids:
        face=TopoDS.Face(faces[index]);surf=BRepAdaptor_Surface(face);kind=surf.GetType()
        if kind not in (GeomAbs_Cone,GeomAbs_Cylinder):continue
        analytic=surf.Cone() if kind==GeomAbs_Cone else surf.Cylinder()
        axis=np.array(analytic.Axis().Direction().Coord())
        if abs(axis@basis[:,2])<1-1e-8:continue
        origin=np.array(analytic.Location().Coord());local_origin=basis.T@origin
        u0,u1,v0,v1=BRepTools.UVBounds_s(face)
        ends=np.array([surf.Value((u0+u1)*.5,v).Coord() for v in (v0,v1)])
        radius=float(np.linalg.norm(np.cross(ends-origin,axis),axis=1).max())
        z=(ends@basis)[:,2]
        bounds.append(np.array([[local_origin[0]-radius,local_origin[1]-radius,z.min()],
                                [local_origin[0]+radius,local_origin[1]+radius,z.max()]]))
    if not bounds:bounds=[bbox(transform(faces[i],basis.T)) for i in ids]
    bounds=np.asarray(bounds)
    return np.array([bounds[:,0].min(0),bounds[:,1].max(0)])


def trim_ride_walls(part,region,swept,direction,ride,step,travel,excluded):
    """Remove the exact backward ride shadows of lateral part walls.

    Floor/seat faces are excluded geometrically. Only wall faces pointing into
    the backwards ride contribute; their finite prisms encode actual walls.
    """
    direction=np.asarray(direction);ride=np.asarray(ride)
    region_bounds=bbox(region);removed=0.;count=0
    for index,raw in enumerate(entities(part,TopAbs_FACE)):
        if index in excluded:continue
        face=TopoDS.Face(raw);surf=BRepAdaptor_Surface(face)
        if surf.GetType()!=GeomAbs_Plane:continue
        normal=np.array(surf.Plane().Axis().Direction().Coord())
        if face.Orientation()==TopAbs_REVERSED:normal=-normal
        if abs(normal@direction)>.5 or normal@ride>=-1e-6:continue
        shifted=transform(face,np.eye(3),-direction*step)
        shadow=BRepPrimAPI_MakePrism(shifted,gp_Vec(*(-ride*travel))).Shape()
        if volume(shadow)<0:shadow.Reverse()
        if abs(volume(shadow))<1e-7:continue
        bb=bbox(shadow)
        if np.any(bb[0]>region_bounds[1]) or np.any(bb[1]<region_bounds[0]):continue
        cut=common(region,shadow)
        v=volume(cut)
        if v<=1e-6:continue
        region=ocp_cut(region,shadow);removed+=v;count+=1
    if count:
        from exact_sweep import swept_piece
        swept=swept_piece(region,direction,step)
    return region,swept,dict(walls=count,removed_mm3=removed)


def localized_gap(part,region,intersection=None):
    """Bound exact shadow intersections to small transverse windows."""
    import traps
    bounds=bbox(region);sizes=bounds[1]-bounds[0]
    counts=np.maximum(1,np.ceil(sizes[:2]/32).astype(int))
    if np.prod(counts)==1:return traps.exact_gap(part,region,intersection=intersection)
    patches=[]
    for i in range(counts[0]):
        for j in range(counts[1]):
            low=bounds[0].copy();high=bounds[1].copy()
            low[:2]+=sizes[:2]*np.array([i,j])/counts
            high[:2]=bounds[0,:2]+sizes[:2]*np.array([i+1,j+1])/counts
            local=common(region,box(low,high))
            if volume(local)<1e-6:continue
            gap=traps.exact_gap(part,local,intersection=intersection)
            if volume(gap)>1e-6:patches.append(gap)
    if not patches:return common(region,ocp_cut(region,region))
    return clean_solids(fuse(patches))
