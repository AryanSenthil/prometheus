"""Simple gap regions and full-sphere release proposals, never shadow solids."""
import sys
from regions import *
from scipy.ndimage import label
from scipy.spatial import ConvexHull,QhullError

GAP_NOTES=[]

def cut_gap_region(region,part):
    last=None
    for tolerance in (1e-5,1e-4,.001):
        try:
            result=ocp_cut(region,part,fuzzy=tolerance)
            if tolerance>1e-5:GAP_NOTES.append(f'Local gap/part cut required {tolerance:g} mm fuzzy tolerance.')
            return result
        except ValueError as error:last=error
    raise last

def curved_gap_candidate(points,lower,upper,pitch):
    """Small faceted caps inside material; the final part cut supplies real walls."""
    from scipy.spatial import Delaunay,cKDTree
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
    from OCP.BRepLib import BRepLib
    boundary=points[ConvexHull(points).vertices]
    extra=np.concatenate([boundary+np.maximum(pitch*.6,.1)*np.array(d) for d in [(-1,-1),(1,-1),(1,1),(-1,1)]])
    xy=np.unique(np.r_[points,extra],axis=0);nearest=cKDTree(points).query(xy)[1]
    bottom=np.c_[xy,lower[nearest]];top=np.c_[xy,upper[nearest]]
    triangulation=Delaunay(xy);sew=BRepBuilderAPI_Sewing(1e-6)
    def face(vertices):
        p=BRepBuilderAPI_MakePolygon()
        for v in vertices:p.Add(gp_Pnt(*v))
        p.Close();sew.Add(BRepBuilderAPI_MakeFace(p.Wire()).Face())
    for ids in triangulation.simplices:
        a,b,c=xy[ids]
        if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<0:ids=ids[::-1]
        face(bottom[ids[::-1]]);face(top[ids])
    hull=ConvexHull(xy).vertices
    for i,j in zip(hull,np.roll(hull,-1)):face([bottom[i],bottom[j],top[j],top[i]])
    sew.Perform()
    from OCP.TopAbs import TopAbs_SHELL
    if sew.SewedShape().ShapeType()!=TopAbs_SHELL:raise ValueError('local gap caps did not sew to one shell')
    result=BRepBuilderAPI_MakeSolid(TopoDS.Shell(sew.SewedShape())).Solid();BRepLib.OrientClosedSolid_s(result)
    return result

def clip_gap_ceiling(part,region,probes):
    """Use the finite STEP ceiling faces to bound a sub-grid gap footprint."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin,gp_Dir
    inter=IntCurvesFace_ShapeIntersector();inter.Load(part,1e-7)
    span=float(np.linalg.norm(np.diff(bbox(part),axis=0))+10);faces=[]
    for point in probes:
        inter.PerformNearest(gp_Lin(gp_Pnt(*point),gp_Dir(0,0,1)),1e-7,span)
        if inter.NbPnt():
            face=inter.Face(1)
            if not any(face.IsSame(f) for f in faces):faces.append(face)
    prisms=[]
    for face in faces:
        for patch in projectable_faces(face):
            prism=BRepPrimAPI_MakePrism(patch,gp_Vec(0,0,-span)).Shape()
            if volume(prism)<0:prism.Reverse()
            if volume(prism)>1e-7:prisms.append(prism)
    return common(region,fuse(prisms)) if prisms else region

def projectable_faces(raw):
    """Split a cylinder at its pull silhouette before making a local prism.

    Extruding the entire cylindrical lateral face creates a folded, self-
    intersecting sweep. Each half has a single-valued projection instead.
    """
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeHalfSpace
    from OCP.gp import gp_Pln,gp_Dir
    surface=BRepAdaptor_Surface(TopoDS.Face(raw))
    if surface.GetType()==GeomAbs_Cone:
        from OCP.BRepTools import BRepTools
        cone=surface.Cone();u0,u1,v0,v1=BRepTools.UVBounds_s(TopoDS.Face(raw))
        axes=cone.Position();angle=cone.SemiAngle()
        a=np.cos(angle)*axes.XDirection().Z();b=np.cos(angle)*axes.YDirection().Z();c=-np.sin(angle)*axes.Direction().Z()
        radius=np.hypot(a,b)
        if radius<1e-10 or abs(c)>=radius:return [raw]
        phase=np.arctan2(b,a);theta=np.arccos(-c/radius);cuts=[u0,u1]
        for k in range(-3,4):
            for u in (phase-theta+2*np.pi*k,phase+theta+2*np.pi*k):
                if u0+1e-8<u<u1-1e-8:cuts.append(float(u))
        cuts=sorted(cuts);patches=[]
        for low,high in zip(cuts,cuts[1:]):
            patch=BRepBuilderAPI_MakeFace(cone,low,high,v0,v1).Face()
            patches.extend(entities(common(raw,patch),TopAbs_FACE))
        return patches
    if surface.GetType()!=GeomAbs_Cylinder:return [raw]
    cylinder=surface.Cylinder();axis=np.array(cylinder.Axis().Direction().Coord());origin=np.array(cylinder.Location().Coord())
    normal=np.array([0.,0.,1.])-axis*axis[2];size=np.linalg.norm(normal)
    if size<1e-8:return []
    normal/=size;span=float(np.linalg.norm(np.diff(bbox(raw),axis=0))*2+10)
    plane=BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(*origin),gp_Dir(*normal)),-span,span,-span,span).Face()
    result=[]
    for sign in (-1,1):
        half=BRepPrimAPI_MakeHalfSpace(plane,gp_Pnt(*(origin+normal*sign))).Solid()
        result.extend(entities(common(raw,half),TopAbs_FACE))
    return result

def exact_gap(part,region,cut_region=None,intersection=None):
    """Clip a local candidate to exact material shadows on both sides.

    Only faces over this candidate are extruded; this never constructs a global
    shadow of the whole part. The final subtraction removes the actual part.
    """
    rb=bbox(region);pb=bbox(part);length=float(pb[1,2]-pb[0,2]+2)
    candidates=[]
    for raw in entities(part,TopAbs_FACE):
        bb=bbox(raw)
        if np.any(bb[1,:2]<rb[0,:2]-1e-5) or np.any(bb[0,:2]>rb[1,:2]+1e-5):continue
        surface=BRepAdaptor_Surface(TopoDS.Face(raw))
        if surface.GetType()==GeomAbs_Plane and abs(surface.Plane().Axis().Direction().Z())<1e-8:continue
        candidates.extend((patch,bbox(patch)) for patch in projectable_faces(raw))
    gap=cut_gap_region(region,part) if cut_region is None else cut_region
    for sign in (1,-1):
        sections=[]
        for raw,bb in candidates:
            if sign==1 and bb[0,2]>rb[1,2]:continue
            if sign==-1 and bb[1,2]<rb[0,2]:continue
            prism=BRepPrimAPI_MakePrism(raw,gp_Vec(0,0,sign*length)).Shape()
            if volume(prism)<0:prism.Reverse()
            if abs(volume(prism))<1e-8:continue
            try:
                section=common(gap,prism)
            except ValueError:
                if intersection is not None:
                    section=intersection(gap,prism)
                    if volume(section)>1e-7:sections.append(section)
                    continue
                from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
                local=[]
                for tri in triangles(raw,.02):
                    if np.any(tri[:,:2].max(0)<rb[0,:2]) or np.any(tri[:,:2].min(0)>rb[1,:2]):continue
                    if abs(np.cross(tri[1]-tri[0],tri[2]-tri[0])[2])<1e-10:continue
                    polygon=BRepBuilderAPI_MakePolygon()
                    for point in tri:polygon.Add(gp_Pnt(*point))
                    polygon.Close();face=BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
                    small=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,sign*length)).Shape()
                    if volume(small)<0:small.Reverse()
                    clipped=common(gap,small)
                    if volume(clipped)>1e-7:local.append(clipped)
                if not local:continue
                section=fuse(local)
                GAP_NOTES.append('One local exact face-prism intersection failed; replaced that face only with 0.02 mm faceted prisms, retaining the exact part subtraction.')
            if abs(volume(section))>1e-7:sections.append(section)
        if not sections:return common(gap,part)
        gap=fuse(sections) if len(sections)>1 else sections[0]
    return clean_solids(gap)


def faceted_local_gap(part,region):
    """Local fallback for folded STEP faces: 0.01 mm display facets as prisms.

    The original exact part is still subtracted. Callers must disclose this
    approximation; it is not an exact shadow or a formal tolerance certificate.
    """
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    rb=bbox(region);pb=bbox(part);length=float(pb[1,2]-pb[0,2]+2)
    plan=ray_plan(triangles(part,.015),rb,pitch=.05);h=plan['hits'];limits=[]
    for layer in range(1,h.shape[1]-2,2):
        valid=plan['valid']&np.isfinite(h[:,layer+2])&(h[:,layer+1]-h[:,layer]>.025)
        if valid.any():limits.append((h[valid,layer].min(),h[valid,layer+1].max()))
    if limits:
        rb[0,2]=max(rb[0,2],min(a for a,b in limits)-.05)
        rb[1,2]=min(rb[1,2],max(b for a,b in limits)+.05)
        region=common(region,box(*rb))
    patches={1:[],-1:[]}
    for raw in entities(part,TopAbs_FACE):
        bb=bbox(raw)
        if np.any(bb[1,:2]<rb[0,:2]) or np.any(bb[0,:2]>rb[1,:2]):continue
        for tri in triangles(raw,.025):
            if np.any(tri[:,:2].max(0)<rb[0,:2]) or np.any(tri[:,:2].min(0)>rb[1,:2]):continue
            z=np.cross(tri[1]-tri[0],tri[2]-tri[0])[2]
            if abs(z)<1e-10:continue
            sign=1 if z<0 else -1
            polygon=BRepBuilderAPI_MakePolygon()
            for point in tri:polygon.Add(gp_Pnt(*point))
            polygon.Close();face=BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
            prism=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,sign*length)).Shape()
            if volume(prism)<0:prism.Reverse()
            patches[sign].append(prism)
    gap=cut_gap_region(region,part)
    for sign in (1,-1):
        sections=[];remaining=gap
        ordered=sorted(patches[sign],key=lambda shape:-float(np.prod(np.diff(bbox(shape),axis=0)[0,:2])))
        for prism in ordered:
            section=common(remaining,prism);size=volume(section)
            if size>1e-7:
                sections.append(section)
                if abs(volume(remaining)-size)<1e-6:break
                remaining=cut_gap_region(remaining,section)
        if not sections:return common(gap,part)
        gap=clean_solids(fuse(sections))
    if not BRepCheck_Analyzer(gap).IsValid():raise ValueError('local faceted gap remains invalid')
    return gap

def regions_from_gaps(plan,excluded=(),conservative=False,minimum=.3,minimum_rays=3):
    h=plan['hits'];uv=plan['uv'];pitch=plan['pitch'];result=[]
    for layer in range(1,h.shape[1]-2,2):
        valid=plan['valid']&np.isfinite(h[:,layer+2])&(h[:,layer+1]-h[:,layer]>.08)
        centers=np.c_[uv,(h[:,layer]+h[:,layer+1])*.5]
        for a,b in excluded:valid&=~np.all((centers>=a)&(centers<=b),axis=1)
        labels,count=label(valid.reshape(plan['dims']))
        for group in range(1,count+1):
            ids=np.flatnonzero(labels.ravel()==group)
            estimate=float(np.sum(h[ids,layer+1]-h[ids,layer])*np.prod(pitch))
            if estimate<minimum or len(ids)<minimum_rays:continue
            points=uv[ids]
            center=points.mean(0)
            try:
                singular=np.linalg.svd(points-center,compute_uv=False)
                if singular[-1]<min(pitch)*1e-5:raise ValueError('single-row footprint')
                if conservative or minimum<.3:
                    margin=1 if conservative else .6
                    expanded=np.concatenate([points+pitch*margin*np.array(delta) for delta in [(-1,-1),(1,-1),(1,1),(-1,1)]])
                    hull=expanded[ConvexHull(expanded).vertices]
                else:hull=points[ConvexHull(points).vertices]
            except (QhullError,ValueError):
                # A one-cell-wide component still has finite width; do not lose
                # it or crash by asking Qhull to enclose collinear ray centres.
                expanded=np.concatenate([points+pitch*np.array(delta) for delta in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]])
                hull=expanded[ConvexHull(expanded).vertices]
            xy=np.c_[points-center,np.ones(len(points))]
            lower=(h[ids,layer-1]+h[ids,layer])*.5
            upper=(h[ids,layer+1]+h[ids,layer+2])*.5
            if minimum<.3 and len(points)>=3:
                try:
                    shape=curved_gap_candidate(points,lower,upper,pitch)
                    if BRepCheck_Analyzer(shape).IsValid():
                        probes=centers[ids[np.linspace(0,len(ids)-1,min(24,len(ids)),dtype=int)]]
                        result.append((shape,probes,estimate));continue
                except (ValueError,RuntimeError,QhullError):pass
            low=np.linalg.lstsq(xy,lower,rcond=None)[0];high=np.linalg.lstsq(xy,upper,rcond=None)[0]
            levels=np.c_[hull-center,np.ones(len(hull))]
            bottom=np.c_[hull,levels@low];top=np.c_[hull,levels@high]
            if conservative:
                bottom[:,2]=np.nanmin(h[ids,layer-1])-.1
                top[:,2]=np.nanmax(h[ids,layer+2])+.1
            if np.any(top[:,2]<=bottom[:,2]):continue
            from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
            from OCP.BRepLib import BRepLib
            sew=BRepBuilderAPI_Sewing(1e-6)
            def face(p):
                wire=BRepBuilderAPI_MakePolygon()
                for v in p:wire.Add(gp_Pnt(*[float(x) for x in v]))
                wire.Close();sew.Add(BRepBuilderAPI_MakeFace(wire.Wire()).Face())
            face(bottom);face(top)
            for i in range(len(top)):
                j=(i+1)%len(top);face([bottom[i],bottom[j],top[j],top[i]])
            sew.Perform();shape=BRepBuilderAPI_MakeSolid(TopoDS.Shell(sew.SewedShape())).Solid();BRepLib.OrientClosedSolid_s(shape)
            probes=centers[ids[np.linspace(0,len(ids)-1,min(24,len(ids)),dtype=int)]]
            result.append((shape,probes,estimate))
    return sorted(result,key=lambda row:-row[2])

def directions(shape,points):
    """Analytic axes first, then a Fibonacci sphere and local tangent refinements."""
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin,gp_Dir
    candidates=[*np.eye(3),*-np.eye(3)]
    for raw in entities(shape,TopAbs_FACE):
        s=BRepAdaptor_Surface(TopoDS.Face(raw));kind=s.GetType()
        if kind==GeomAbs_Plane:d=np.array(s.Plane().Axis().Direction().Coord())
        elif kind==GeomAbs_Cylinder:d=np.array(s.Cylinder().Axis().Direction().Coord())
        elif kind==GeomAbs_Cone:d=np.array(s.Cone().Axis().Direction().Coord())
        else:continue
        for e in (d,-d):
            if not any(np.dot(e,x)>.99999 for x in candidates):candidates.append(e)
    for i in range(48):
        z=1-2*(i+.5)/48;r=np.sqrt(1-z*z);a=i*np.pi*(3-np.sqrt(5));candidates.append(np.array([r*np.cos(a),r*np.sin(a),z]))
    inter=IntCurvesFace_ShapeIntersector();inter.Load(shape,1e-7);length=float(np.linalg.norm(np.diff(bbox(shape),axis=0))*3+40)
    def score(d):
        free=[]
        for p in points:
            inter.PerformNearest(gp_Lin(gp_Pnt(*p),gp_Dir(*d)),1e-6,length)
            free.append(length if not inter.NbPnt() else inter.WParameter(1))
        return min(free)
    best=max(((score(d),d) for d in candidates),key=lambda q:q[0])
    for radians in (.12,.04,.012):
        base=frame(best[1])
        trial=[best]
        for a in np.arange(8)*np.pi/4:
            d=best[1]+radians*(base[:,0]*np.cos(a)+base[:,1]*np.sin(a));d/=np.linalg.norm(d);trial.append((score(d),d))
        best=max(trial,key=lambda q:q[0])
    return {'direction':best[1].tolist(),'clearance_mm':float(best[0]),'full_release':best[0]>=length-1e-6,'directions_tested':len(candidates)+24}
