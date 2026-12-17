"""Small OCP adapters for the standalone exact mold experiment (millimetres)."""
import json
import time
from pathlib import Path

import numpy as np
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
from OCP.BOPAlgo import BOPAlgo_BOP, BOPAlgo_Operation
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.ShapeFix import ShapeFix_Shape
from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_SOLID, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Vec


def log(s):
    print(s, flush=True)


def entities(shape, kind):
    ex = TopExp_Explorer(shape, kind)
    while ex.More():
        yield ex.Current()
        ex.Next()


def volume(shape):
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p)
    return p.Mass()


def bbox(shape):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, b, False, False)
    return np.array([b.CornerMin().Coord(), b.CornerMax().Coord()])


def read_step(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError('STEP could not be read')
    reader.TransferRoots()
    s = reader.OneShape()
    if s.IsNull():
        raise ValueError('STEP is empty')
    return s


def heal(shape):
    fix = ShapeFix_Shape(shape)
    fix.SetPrecision(1e-6)
    fix.SetMaxTolerance(0.05)
    fix.Perform()
    return fix.Shape()


def write_step(shape, path):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError('STEP writing failed')


def boolean(objects, tools, operation):
    op = BOPAlgo_BOP()
    for s in objects:
        op.AddArgument(s)
    for s in tools:
        op.AddTool(s)
    op.SetOperation(operation)
    op.SetFuzzyValue(1e-5)
    op.SetRunParallel(True)
    # These arguments intersect: gluing would incorrectly skip intersections.
    op.Perform()
    if op.HasErrors() or op.Shape().IsNull():
        raise ValueError('OCP boolean failed')
    return op.Shape()


def fuse(shapes):
    if len(shapes) == 1:
        return shapes[0]
    return boolean(shapes[:1], shapes[1:], BOPAlgo_Operation.BOPAlgo_FUSE)


def cut(a, b):
    return boolean([a], b if isinstance(b, list) else [b], BOPAlgo_Operation.BOPAlgo_CUT)


def common(a, b):
    return boolean([a], [b], BOPAlgo_Operation.BOPAlgo_COMMON)


def frame(d):
    d = np.asarray(d, float)
    if not np.all(np.isfinite(d)) or np.linalg.norm(d) < 1e-12:
        raise ValueError('pull must be a finite nonzero vector')
    d /= np.linalg.norm(d)
    axis = np.eye(3)[np.argmin(np.abs(d))]
    u = np.cross(axis, d)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d], axis=1)


def triangles(shape, deflection=0.04, mesh=True):
    if mesh:BRepMesh_IncrementalMesh(shape, deflection, False, 0.15, True)
    tris = []
    for raw in entities(shape, TopAbs_FACE):
        face = TopoDS.Face(raw)
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            continue
        verts = np.array([list(tri.Node(i).Transformed(loc.Transformation()).Coord())
                          for i in range(1, tri.NbNodes() + 1)])
        ix = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)]) - 1
        if face.Orientation() == TopAbs_REVERSED:
            ix = ix[:, [0, 2, 1]]
        tris.append(verts[ix])
    if not tris:
        raise ValueError('shape has no triangulation')
    return np.concatenate(tris)


STL_DTYPE = np.dtype([('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)), ('attr', '<u2')])


def write_stl(path, tris):
    # STL stores float32 coordinates: compute its normals after quantization.
    tris=np.asarray(tris,dtype=np.float32).astype(float)
    area=np.linalg.norm(np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0]),axis=1)
    tris=tris[area>1e-12]
    flat_shells_removed=0
    # Coincident opposite faces of sub-float32 slivers have zero STL volume.
    # Cancel their triangle pairs instead of exporting a nonmanifold double skin.
    vertices,indices=np.unique(tris.reshape(-1,3),axis=0,return_inverse=True)
    faces=indices.reshape(-1,3)
    _,inverse,count=np.unique(np.sort(faces,axis=1),axis=0,return_inverse=True,return_counts=True)
    remove=np.zeros(len(tris),bool)
    for duplicate in np.flatnonzero(count>1):
        ids=np.flatnonzero(inverse==duplicate)
        for a,b in zip(ids[::2],ids[1::2]):
            na=np.cross(tris[a,1]-tris[a,0],tris[a,2]-tris[a,0])
            nb=np.cross(tris[b,1]-tris[b,0],tris[b,2]-tris[b,0])
            if np.dot(na,nb)<0:remove[[a,b]]=True
    tris=tris[~remove]
    # A sub-float32 cavity can quantize to coincident skins with different
    # triangulations. Remove only isolated, tiny, effectively zero-volume skins.
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    vertices,index=np.unique(tris.reshape(-1,3),axis=0,return_inverse=True);f=index.reshape(-1,3)
    edges=np.r_[f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]
    graph=coo_matrix((np.ones(len(edges),np.uint8),(edges[:,0],edges[:,1])),shape=(len(vertices),len(vertices)))
    count,labels=connected_components(graph,directed=False)
    if count>1:
        keep=np.ones(len(tris),bool)
        for component in range(count):
            ids=labels[f[:,0]]==component;ts=tris[ids]
            span=np.ptp(ts.reshape(-1,3),axis=0)
            if span.max()<=.05 and abs(mesh_volume(ts))<1e-10:
                keep[ids]=False;flat_shells_removed+=1
        tris=tris[keep]
    data = np.zeros(len(tris), STL_DTYPE)
    data['vertices'] = tris
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(n, axis=1)
    good = length > 1e-12
    data = data[good]
    data['normal'] = n[good] / length[good, None]
    with open(path, 'wb') as f:
        f.write(b'Exact mold prototype'.ljust(80, b' '))
        f.write(np.array([len(data)], '<u4').tobytes())
        data.tofile(f)
    return {'flat_shells_removed':flat_shells_removed}


def stitch_display_mesh(tris,tolerance=1e-5):
    """Join display vertices within ten nanometres; never used for CAD decisions."""
    from scipy.spatial import cKDTree
    vertices,indices=np.unique(tris.reshape(-1,3),axis=0,return_inverse=True)
    parent=np.arange(len(vertices))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    pairs=cKDTree(vertices).query_pairs(tolerance,output_type='ndarray')
    for a,b in pairs:
        a,b=root(a),root(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    index=np.array([root(i) for i in range(len(vertices))])
    return vertices[index[indices]].reshape(-1,3,3),len(pairs)


def write_shape_stl(path,shape,deflection=.02):
    """Retry display tessellation and vertex welding, without altering the solid.

    Validate the serialized float32 triangles, including opposite edge winding.
    A failed retry is never reported as a closed mesh.
    """
    from OCP.BRepTools import BRepTools
    last=None
    for tolerance in dict.fromkeys((deflection,deflection*.5,deflection*2,.001,.0005)):
        BRepTools.Clean_s(shape)
        mesh=triangles(shape,tolerance)
        last=write_stl(path,mesh)
        if mesh_closed(read_stl(path)):
            return dict(last,closed=True,deflection=tolerance,weld_mm=0.)
        stitched=stitch_display_edges(read_stl(path))
        last=write_stl(path,stitched)
        if mesh_closed(read_stl(path)):
            return dict(last,closed=True,deflection=tolerance,weld_mm=0.,split_edges=True)
        for weld in (1e-7,1e-6,1e-5,2e-5):
            joined,count=stitch_display_mesh(mesh,weld)
            if not count:continue
            last=write_stl(path,joined)
            if mesh_closed(read_stl(path)):
                return dict(last,closed=True,deflection=tolerance,weld_mm=weld)
    return dict(last,closed=False,deflection=tolerance,weld_mm=weld)


def stitch_display_edges(tris,tolerance=2e-5):
    """Split a long boundary edge at existing collinear boundary vertices.

    This repairs tessellation T-junctions; it never fills an arbitrary hole.
    New triangles cover the same triangle, within float32 edge roundoff.
    """
    vertices,index=np.unique(tris.reshape(-1,3),axis=0,return_inverse=True)
    faces=index.reshape(-1,3)
    directed=np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]])
    edges,inverse,count=np.unique(np.sort(directed,axis=1),axis=0,return_inverse=True,return_counts=True)
    boundary=edges[count==1]
    if not len(boundary):return tris
    points=vertices[np.unique(boundary)]
    splits={}
    for a,b in boundary:
        delta=vertices[b]-vertices[a];length=float(delta@delta)
        if length<tolerance*tolerance:continue
        along=(points-vertices[a])@delta/length
        distance=np.linalg.norm(points-(vertices[a]+along[:,None]*delta),axis=1)
        ids=np.flatnonzero((along>tolerance/np.sqrt(length))&(along<1-tolerance/np.sqrt(length))&(distance<tolerance))
        if len(ids):splits[(a,b)]=points[ids[np.argsort(along[ids])]]
    output=[]
    for face in faces:
        polygon=[];changed=False
        for i in range(3):
            a,b=int(face[i]),int(face[(i+1)%3]);polygon.append(vertices[a])
            extra=splits.get(tuple(sorted((a,b))))
            if extra is not None:
                polygon.extend(extra if a<b else extra[::-1]);changed=True
        if not changed:output.append(vertices[face]);continue
        center=vertices[face].mean(0)
        output.extend([center,a,b] for a,b in zip(polygon,polygon[1:]+polygon[:1]))
    return np.asarray(output)


def read_stl(path):
    with open(path, 'rb') as f:
        f.seek(80)
        n = int(np.fromfile(f, '<u4', 1)[0])
        return np.fromfile(f, STL_DTYPE, n)['vertices'].astype(float)


def mesh_volume(t):
    return np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6


def mesh_closed(t):
    _,ix=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    f=ix.reshape(-1,3)
    raw=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    _,inverse,count=np.unique(np.sort(raw,axis=1),axis=0,return_inverse=True,return_counts=True)
    balance=np.bincount(inverse,weights=np.where(raw[:,0]<raw[:,1],1,-1))
    return bool(np.all(count==2) and np.all(balance==0) and mesh_volume(t)>0)


def feature_edges(shape):
    result = []
    for raw in entities(shape, TopAbs_EDGE):
        try:
            c = BRepAdaptor_Curve(TopoDS.Edge(raw))
            a, b = c.FirstParameter(), c.LastParameter()
            if not np.isfinite([a, b]).all():
                continue
            # Adaptive chord sampling keeps curves smooth without assuming type.
            def segment(t0, t1, p0, p1, depth):
                tm = (t0 + t1) / 2
                pm = np.array(c.Value(tm).Coord())
                if depth < 12 and np.linalg.norm(pm - (p0 + p1) / 2) > 0.04:
                    return segment(t0, tm, p0, pm, depth + 1)[:-1] + segment(tm, t1, pm, p1, depth + 1)
                return [p0.tolist(), p1.tolist()]
            result.append(segment(a, b, np.array(c.Value(a).Coord()), np.array(c.Value(b).Coord()), 0))
        except Exception:
            continue
    return result

