"""Continuous translational sweep of a small action body, from its leading faces."""
from regions import *
from traps import projectable_faces

def convex_planar_sweep(shape,direction,distance):
    """Exact-vertex hull of a convex polyhedron and its translated endpoint."""
    from scipy.spatial import ConvexHull,QhullError
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
    from OCP.BRepLib import BRepLib
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    if any(BRepAdaptor_Surface(TopoDS.Face(f)).GetType()!=GeomAbs_Plane for f in entities(shape,TopAbs_FACE)):return None
    points=np.unique(np.array([BRep_Tool.Pnt_s(TopoDS.Vertex(v)).Coord() for v in entities(shape,TopAbs_VERTEX)]),axis=0)
    if len(points)<4:return None
    try:
        initial=ConvexHull(points)
        if abs(initial.volume-volume(shape))>max(1e-6,abs(volume(shape))*1e-9):return None
        points=np.r_[points,points+np.asarray(direction)*distance];hull=ConvexHull(points)
    except QhullError:return None
    sew=BRepBuilderAPI_Sewing(1e-6)
    for ids,equation in zip(hull.simplices,hull.equations):
        tri=points[ids]
        if np.cross(tri[1]-tri[0],tri[2]-tri[0])@equation[:3]<0:tri=tri[::-1]
        wire=BRepBuilderAPI_MakePolygon()
        for point in tri:wire.Add(gp_Pnt(*point))
        wire.Close();sew.Add(BRepBuilderAPI_MakeFace(wire.Wire()).Face())
    sew.Perform()
    from OCP.TopAbs import TopAbs_SHELL
    if sew.SewedShape().ShapeType()!=TopAbs_SHELL:return None
    solid=BRepBuilderAPI_MakeSolid(TopoDS.Shell(sew.SewedShape())).Solid();BRepLib.OrientClosedSolid_s(solid)
    unify=ShapeUpgrade_UnifySameDomain(solid,True,True,False);unify.Build();solid=unify.Shape()
    return solid if BRepCheck_Analyzer(solid).IsValid() else None

def swept_piece(shape,direction,distance,clip=None):
    poly=convex_planar_sweep(shape,direction,distance)
    if poly is not None:return common(poly,clip) if clip is not None else poly
    basis=frame(direction);local=transform(shape,basis.T);solids=[local]
    clip=transform(clip,basis.T) if clip is not None else None
    for raw in entities(local,TopAbs_FACE):
        for face in projectable_faces(raw):
            ts=triangles(face,.03)
            normals=np.cross(ts[:,1]-ts[:,0],ts[:,2]-ts[:,0])
            if np.sum(normals[:,2])<=1e-8:continue
            prism=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,float(distance))).Shape()
            if volume(prism)<0:prism.Reverse()
            if clip is not None:prism=common(prism,clip)
            if volume(prism)>1e-7:
                # Union already removes overlap with the start body. Cutting
                # each coincident prism first creates fragile zero-width faces
                # after a rigid rotation and is mathematically unnecessary.
                solids.append(prism)
    result=clean_solids(fuse(solids))
    if not BRepCheck_Analyzer(result).IsValid():result=clean_solids(heal(result))
    if not BRepCheck_Analyzer(result).IsValid():
        from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
        simplify=ShapeUpgrade_UnifySameDomain(result,True,True,False);simplify.Build();result=simplify.Shape()
    if not BRepCheck_Analyzer(result).IsValid():
        result=solids[0]
        for solid in solids[1:]:result=clean_solids(heal(fuse([result,solid])))
    if not BRepCheck_Analyzer(result).IsValid():raise ValueError('actual action sweep has invalid topology')
    return transform(result,basis)
