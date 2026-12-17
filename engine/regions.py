"""Round 2 planning with rays; exact geometry is cut only after regions are chosen."""
import time
import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.gp import gp_Trsf
from OCP.GeomAbs import GeomAbs_Plane
from cad import *


def transform(shape,matrix,translation=None):
    translation=np.zeros(3) if translation is None else np.asarray(translation,float)
    t=gp_Trsf()
    t.SetValues(*[float(x) for row,shift in zip(matrix,translation) for x in (*row,shift)])
    return BRepBuilderAPI_Transform(shape,t,True).Shape()


def box(lo,hi):
    return BRepPrimAPI_MakeBox(gp_Pnt(*[float(v) for v in lo]),gp_Pnt(*[float(v) for v in hi])).Shape()


def ocp_cut(region,part,fuzzy=1e-5):
    op=BRepAlgoAPI_Cut()
    from OCP.collections import List_TopoDS_Shape
    objects=List_TopoDS_Shape(); objects.Append(region)
    tools=List_TopoDS_Shape(); tools.Append(part)
    op.SetArguments(objects); op.SetTools(tools)
    op.SetFuzzyValue(fuzzy); op.SetRunParallel(True); op.Build()
    if not op.IsDone() or op.Shape().IsNull():
        raise ValueError('OCP subtraction failed')
    result=clean_solids(op.Shape())
    if not BRepCheck_Analyzer(result).IsValid():
        result=clean_solids(heal(result))
    if not BRepCheck_Analyzer(result).IsValid():
        raise ValueError('OCP subtraction returned invalid topology')
    return clean_solids(result)


def clean_solids(shape):
    """Discard numeric boolean artifacts smaller than 1e-6 cubic millimetres."""
    solids=list(entities(shape,TopAbs_SOLID))
    kept=[s for s in solids if abs(volume(s))>1e-6]
    if len(kept)==1:return kept[0]
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    result=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(result)
    for solid in kept:builder.Add(result,solid)
    return result


def ray_plan(tris,bounds,pitch=.4,query_mask=None):
    start=time.perf_counter()
    lo,hi=bounds
    dims=np.asarray(query_mask.shape) if query_mask is not None else np.ceil((hi[:2]-lo[:2])/pitch).astype(int)
    pitch=(hi[:2]-lo[:2])/dims
    origin=lo[:2]+pitch*.5
    columns,heights=[],[]
    for tri in tris:
        a,b,c=tri
        ab,ac=b[:2]-a[:2],c[:2]-a[:2]
        det=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(det)<1e-10:
            continue
        low=np.maximum(0,np.ceil((tri[:,:2].min(0)-origin)/pitch).astype(int))
        high=np.minimum(dims-1,np.floor((tri[:,:2].max(0)-origin)/pitch).astype(int))
        if np.any(low>high):
            continue
        i,j=np.meshgrid(np.arange(low[0],high[0]+1),np.arange(low[1],high[1]+1),indexing='ij')
        dx,dy=origin[0]+i*pitch[0]-a[0],origin[1]+j*pitch[1]-a[1]
        r=(dx*ac[1]-dy*ac[0])/det
        s=(ab[0]*dy-ab[1]*dx)/det
        inside=(r>=0)&(s>=0)&(r+s<1)
        if query_mask is not None:inside &= query_mask[i,j]
        if inside.any():
            columns.append((i[inside]*dims[1]+j[inside]).ravel())
            heights.append(a[2]+r[inside]*(b[2]-a[2])+s[inside]*(c[2]-a[2]))
    ids=np.concatenate(columns)
    z=np.concatenate(heights)
    order=np.lexsort((z,ids))
    ids,z=ids[order],z[order]
    keep=np.r_[True,(ids[1:]!=ids[:-1])|(np.abs(z[1:]-z[:-1])>1e-5)]
    ids,z=ids[keep],z[keep]
    unique,first,count=np.unique(ids,return_index=True,return_counts=True)
    hits=np.full((int(np.prod(dims)),int((count.max()+1)//2*2)),np.nan,np.float32)
    rank=np.arange(len(ids))-np.repeat(first,count)
    hits[ids,rank]=z
    uv=np.stack(np.meshgrid(origin[0]+np.arange(dims[0])*pitch[0],origin[1]+np.arange(dims[1])*pitch[1],indexing='ij'),axis=-1).reshape(-1,2)
    valid=(np.isfinite(hits).sum(1)%2==0)&np.isfinite(hits[:,0])
    return {'uv':uv,'hits':hits,'valid':valid,'dims':dims,'pitch':pitch,'origin':origin,'seconds':time.perf_counter()-start}


def choose_sheet(shape,plan):
    """Choose a plane whose height is in material on the most occupied rays."""
    ids=np.flatnonzero(plan['valid'])
    if len(ids)>30000:
        ids=ids[np.linspace(0,len(ids)-1,30000,dtype=int)]
    uv,hits=plan['uv'][ids],plan['hits'][ids].astype(float)
    candidates=[np.zeros(2)]
    for raw in entities(shape,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(raw))
        if surf.GetType()!=GeomAbs_Plane:
            continue
        n=np.array(surf.Plane().Axis().Direction().Coord())
        if abs(n[2])<.12:
            continue
        slope=-n[:2]/n[2]
        if not any(np.linalg.norm(slope-s)<1e-4 for s in candidates):
            candidates.append(slope)
    best=None
    for slope in candidates:
        level=hits-uv.dot(slope)[:,None]
        a,b=level[:,::2].ravel(),level[:,1::2].ravel()
        good=np.isfinite(a)&np.isfinite(b)&(b-a>.01)
        a,b=a[good]+.004,b[good]-.004
        events=np.r_[a,b]
        signs=np.r_[np.ones(len(a),int),-np.ones(len(b),int)]
        order=np.argsort(events)
        scores=np.cumsum(signs[order])
        k=int(np.argmax(scores[:-1]))
        height=float((events[order[k]]+events[order[k+1]])/2)
        score=int(scores[k])
        if best is None or score>best['sample_hits']:
            best={'slope':slope.tolist(),'height':height,'sample_hits':score,'sample_count':len(ids)}
    w=plan['uv']@np.array(best['slope'])+best['height']
    h=plan['hits']
    inside=np.any((w[:,None]>=h[:,::2])&(w[:,None]<=h[:,1::2]),axis=1)
    best['rays_in_material']=int(np.count_nonzero(inside&plan['valid']))
    best['occupied_rays']=int(plan['valid'].sum())
    best['uncovered_rays']=int(np.count_nonzero(plan['valid']&~inside))
    return best


def plane_regions(lo,hi,sheet):
    """Prisms with a tilted planar roof, one exact split per stock ray."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    slope=np.array(sheet['slope']); height=sheet['height']
    corners=np.array([[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]])
    vertices=np.c_[corners,corners@slope+height]
    poly=BRepBuilderAPI_MakePolygon()
    for v in vertices:
        poly.Add(gp_Pnt(*v))
    poly.Close()
    face=BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    depth=float(hi[2]-lo[2]+np.ptp(vertices[:,2])+1)
    stock=box(lo,hi)
    below=common(stock,BRepPrimAPI_MakePrism(face,gp_Vec(0,0,-depth)).Shape())
    above=common(stock,BRepPrimAPI_MakePrism(face,gp_Vec(0,0,depth)).Shape())
    return below,above


def adaptive_sheet(plan,lo,hi,sheet,limit=500):
    """Fit a continuous piecewise planar sheet inside sampled material intervals."""
    from scipy.spatial import Delaunay,cKDTree
    ids=np.flatnonzero(plan['valid'])
    uv=plan['uv'][ids]; h=plan['hits'][ids].astype(float)
    slope=np.asarray(sheet['slope']); height=sheet['height']
    xy=np.array([[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]])
    z=xy@slope+height
    # Seed the occupied domain uniformly before chasing the worst boundary errors.
    grid=np.stack(np.meshgrid(*[np.linspace(uv[:,a].min(),uv[:,a].max(),9) for a in range(2)]),axis=-1).reshape(-1,2)
    seed=np.unique(cKDTree(uv).query(grid)[1])
    predicted=uv[seed]@slope+height
    distances=np.maximum(h[seed,::2]-predicted[:,None],predicted[:,None]-h[seed,1::2])
    distances[~np.isfinite(distances)]=np.inf
    near=np.argmin(distances,axis=1)
    targets=(h[seed,::2][np.arange(len(seed)),near]+h[seed,1::2][np.arange(len(seed)),near])*.5
    xy=np.r_[xy,uv[seed]];z=np.r_[z,targets]
    remaining=0
    for iteration in range(18):
        dt=Delaunay(xy)
        simp=dt.find_simplex(uv)
        t=dt.transform[simp]
        b=np.einsum('nij,nj->ni',t[:,:2],uv-t[:,2])
        bary=np.c_[b,1-b.sum(1)]
        predicted=np.sum(z[dt.simplices[simp]]*bary,axis=1)
        low,high=h[:,::2],h[:,1::2]
        distance=np.maximum(low-predicted[:,None],predicted[:,None]-high)
        distance[~np.isfinite(distance)]=np.inf
        nearest=np.argmin(distance,axis=1)
        err=distance[np.arange(len(uv)),nearest]
        bad=np.flatnonzero(err>.015)
        remaining=len(bad)
        if not remaining or len(xy)>=limit:break
        # At most one worst violation per spatial cell, spreading refinement.
        order=bad[np.argsort(err[bad])[::-1]]
        cells=np.floor((uv[order]-lo[:2])/(hi[:2]-lo[:2])*18).astype(int)
        _,first=np.unique(cells[:,0]*20+cells[:,1],return_index=True)
        picks=order[np.sort(first)[:min(80,limit-len(xy))]]
        target=(low[picks,nearest[picks]]+high[picks,nearest[picks]])*.5
        xy=np.r_[xy,uv[picks]];z=np.r_[z,target]
    return np.c_[xy,z],dt.simplices,{'patches':len(dt.simplices),'vertices':len(xy),'missed_rays':remaining}


def sheet_regions(vertices,faces,lo,hi):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
    from OCP.BRepLib import BRepLib
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from scipy.spatial import ConvexHull
    hull=ConvexHull(vertices[:,:2]).vertices
    def make(bottom):
        sewing=BRepBuilderAPI_Sewing(1e-6)
        def polygon(points):
            p=BRepBuilderAPI_MakePolygon()
            for v in points:p.Add(gp_Pnt(*[float(x) for x in v]))
            p.Close();sewing.Add(BRepBuilderAPI_MakeFace(p.Wire()).Face())
        for f in faces:polygon(vertices[f])
        floor=vertices[hull].copy();floor[:,2]=bottom
        polygon(floor)
        for i in range(len(hull)):
            j=(i+1)%len(hull)
            polygon([vertices[hull[i]],vertices[hull[j]],floor[j],floor[i]])
        sewing.Perform()
        result=BRepBuilderAPI_MakeSolid(TopoDS.Shell(sewing.SewedShape())).Solid()
        BRepLib.OrientClosedSolid_s(result)
        u=ShapeUpgrade_UnifySameDomain(result,True,True,False);u.Build()
        return u.Shape()
    # A tilted roof may cross a stock end plane at its corners. Sew below
    # every roof vertex, clip once, and use the exact complement for the mate.
    stock=box(lo,hi)
    core=common(make(float(min(lo[2],vertices[:,2].min()-1))),stock)
    return core,ocp_cut(stock,core)


def backplate_regions(part,lo,hi,sheet):
    """Rejected offset experiment; deliberately not used by the generator."""
    from OCP.BRepTools import BRepTools
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffset
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.GeomAbs import GeomAbs_Arc
    candidates=[]
    for raw in entities(part,TopAbs_FACE):
        face=TopoDS.Face(raw);surface=BRepAdaptor_Surface(face)
        if surface.GetType()!=GeomAbs_Plane:continue
        normal=np.array(surface.Plane().Axis().Direction().Coord())
        if abs(normal[2])<.99999:continue
        props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props)
        candidates.append((props.Mass(),face,surface.Plane().Location().Z()))
    _,face,height=max(candidates,key=lambda x:x[0])
    other=[abs(height-z) for area,f,z in candidates if area>1000 and abs(height-z)>.1]
    thickness=min(other)
    wire=BRepTools.OuterWire_s(face)
    offset=BRepOffsetAPI_MakeOffset(face,GeomAbs_Arc,False);offset.Perform(thickness*.5)
    def outer(shape):
        if shape.IsNull():raise ValueError('back-plate outline offset failed')
        if shape.ShapeType()==wire.ShapeType():return shape
        from OCP.TopAbs import TopAbs_WIRE
        wires=list(entities(shape,TopAbs_WIRE))
        return max(wires,key=lambda w:np.prod(np.diff(bbox(w),axis=0)[0,:2]))
    outline=outer(offset.Shape())
    if np.prod(np.diff(bbox(outline),axis=0)[0,:2])<np.prod(np.diff(bbox(wire),axis=0)[0,:2]):
        offset.Perform(-thickness*.5);outline=outer(offset.Shape())
    roof=BRepBuilderAPI_MakeFace(TopoDS.Wire(outline)).Face()
    roof=transform(roof,np.eye(3),[0,0,sheet['height']-height])
    prism=BRepPrimAPI_MakePrism(roof,gp_Vec(0,0,float(lo[2]-sheet['height']))).Shape()
    if volume(prism)<0:prism.Reverse()
    basehi=hi.copy();basehi[2]=bbox(part)[0,2]+.05
    core=fuse([box(lo,basehi),prism])
    return core,ocp_cut(box(lo,hi),core)
