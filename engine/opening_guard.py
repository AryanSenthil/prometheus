"""Continuous pull-ray guard with exact STEP intersections and 0.05 mm probes."""
import time
from regions import *
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN,TopAbs_SHELL
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Dir,gp_Lin
from OCP.IntCurveSurface import IntCurveSurface_In

def check(part,pieces,length,tolerance=.05):
    begin=time.perf_counter();inter=IntCurvesFace_ShapeIntersector();inter.Load(part,1e-7)
    classifier=BRepClass3d_SolidClassifier(part)
    part_faces=list(entities(part,TopAbs_FACE))
    bounds=bbox(part)
    boundary=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(boundary)
    for shell in entities(part,TopAbs_SHELL):builder.Add(boundary,shell)
    def inside(p):
        classifier.Perform(gp_Pnt(*p),1e-7);return classifier.State()==TopAbs_IN
    result={'passed':True,'tolerance_mm':tolerance,'rays':0,'checks':[],'method':'Exact continuous pull rays from sampled leading steel faces; oriented entry transitions, exact boundary distance and exact solid classifications at a catch. Finite samples are not a continuum proof.'}
    for name,shape,sign in pieces:
        direction=np.array([0.,0.,float(sign)]);hit=None;catches=[];caught_faces=set()
        steel=BRepClass3d_SolidClassifier(shape)
        BRepMesh_IncrementalMesh(shape,.03,False,.15,True)
        for face in entities(shape,TopAbs_FACE):
            hit=None
            try:
                ts=triangles(face,.03,mesh=False)
            except ValueError:
                from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
                isolated=BRepBuilderAPI_Copy(face).Shape()
                try:ts=triangles(isolated,.01)
                except ValueError:
                    from OCP.GProp import GProp_GProps
                    from OCP.BRepGProp import BRepGProp
                    properties=GProp_GProps();BRepGProp.SurfaceProperties_s(face,properties)
                    if properties.Mass()<1e-6:
                        result['zero_area_faces_ignored']=result.get('zero_area_faces_ignored',0)+1
                        continue
                    result['passed']=False
                    result.setdefault('untriangulated_faces',[]).append(dict(piece=name,bbox=bbox(face).tolist(),area_mm2=properties.Mass()))
                    continue
            if not len(ts):continue
            # Area-stratified triangles and near-corner samples cover narrow joins.
            size=np.linalg.norm(np.cross(ts[:,1]-ts[:,0],ts[:,2]-ts[:,0]),axis=1)
            ids=np.unique(np.r_[np.argmax(size),np.linspace(0,len(ts)-1,min(5,len(ts)),dtype=int)])
            for tri in ts[ids]:
                normal=np.cross(tri[1]-tri[0],tri[2]-tri[0]);normal/=max(np.linalg.norm(normal),1e-20)
                # Only a leading steel surface can enter new material during a
                # translation. Trailing split facets cannot create a collision.
                if normal@direction<=1e-8:continue
                for weight in ([1/3,1/3,1/3],[.98,.01,.01]):
                    p=np.array(weight)@tri-normal*.002
                    if np.any(p[:2]<bounds[0,:2]) or np.any(p[:2]>bounds[1,:2]):continue
                    result['rays']+=1
                    inter.Perform(gp_Lin(gp_Pnt(*p),gp_Dir(*direction)),0,length)
                    heights=sorted(inter.WParameter(i) for i in range(1,inter.NbPnt()+1))
                    if not heights:continue
                    cuts=[0]+[h for i,h in enumerate(heights) if i==0 or h-heights[i-1]>1e-6]+[length]
                    for a,b in zip(cuts,cuts[1:]):
                        if b-a<=tolerance:continue
                        q=p+direction*((a+b)*.5)
                        if np.any(q<bounds[0]) or np.any(q>bounds[1]):continue
                        crossing=min(range(1,inter.NbPnt()+1),key=lambda i:abs(inter.WParameter(i)-a))
                        if a<1e-7 or inter.Transition(crossing)!=IntCurveSurface_In:continue
                        distance=BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*q)).Vertex(),boundary)
                        if distance.Value()<=tolerance:continue
                        # An oriented IN transition followed by no other crossing
                        # identifies the interior interval exactly. Boundary
                        # distance > tolerance also contains the entire tolerance
                        # ball, replacing the six redundant offset classifiers.
                        if inter.Transition(crossing)==IntCurveSurface_In:
                            crossed=inter.Face(crossing)
                            face_id=next((i for i,f in enumerate(part_faces) if f.IsSame(crossed)),None)
                            if face_id in caught_faces:continue
                            steel.Perform(gp_Pnt(*p),1e-7)
                            if steel.State()!=TopAbs_IN:continue
                            hit={'piece':name,'point_pull_frame':q.tolist(),'initial_point_pull_frame':p.tolist(),'travel_mm':float((a+b)*.5),'entry_mm':distance.Value(),'entry_face':face_id};break
                    if hit:break
                if hit:break
            if hit and hit['entry_face'] not in caught_faces:
                catches.append(hit);caught_faces.add(hit['entry_face'])
        result['checks'].append({'piece':name,'passed':not catches,'catch':catches[0] if catches else None,'catches':catches})
        if catches:result['passed']=False
    result['seconds']=time.perf_counter()-begin
    return result

def refine_regions(part,regions,check,lo,hi):
    """Clamp only a caught join to the exact entry face and its silhouette.

    Transferring the identical volume between regions keeps a shared boundary.
    Parallel face extrusion makes the repaired join monotone along the pull.
    """
    faces=list(entities(part,TopAbs_FACE));regions=list(regions);changed=[]
    for hit in [h for row in check['checks'] for h in row.get('catches',[row['catch']]) if h]:
        if not hit or hit['entry_face'] is None:continue
        index=0 if hit['piece']=='core' else 1;other=1-index
        face=faces[hit['entry_face']];family=[face]
        surf=BRepAdaptor_Surface(TopoDS.Face(face))
        if surf.GetType()==GeomAbs_Plane:
            plane=surf.Plane();normal=np.array(plane.Axis().Direction().Coord());point=np.array(plane.Location().Coord())
            for i,candidate in enumerate(faces):
                if i==hit['entry_face']:continue
                test=BRepAdaptor_Surface(TopoDS.Face(candidate))
                if test.GetType()!=GeomAbs_Plane:continue
                p=test.Plane();n=np.array(p.Axis().Direction().Coord())
                if abs(n@normal)>1-1e-8 and abs((np.array(p.Location().Coord())-point)@normal)<1e-5:family.append(candidate)
        patches=[]
        from traps import projectable_faces
        for face in [patch for member in family for patch in projectable_faces(member)]:
            try:
                prism=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,float((hi[2]-lo[2]+1)*(1 if index==0 else -1)))).Shape()
                if volume(prism)<0:prism.Reverse()
                if abs(volume(prism))<1e-7:continue
                patch=common(regions[index],prism)
                if abs(volume(patch))>1e-7:patches.append(patch)
            except (ValueError,RuntimeError):continue
        if not patches:continue
        patch=fuse(patches) if len(patches)>1 else patches[0]
        regions[index]=ocp_cut(regions[index],patch)
        regions[other]=fuse([regions[other],patch])
        changed.append({'piece':hit['piece'],'face':hit['entry_face'],'coplanar_faces':len(family),'transferred_mm3':volume(patch)})
    return tuple(regions),changed


def attach_islands(part,halves,length):
    """Transfer disconnected cut islands only when the opposite pull is clear."""
    pieces={name:sorted(entities(shape,TopAbs_SOLID),key=lambda s:abs(volume(s)),reverse=True)
            for name,shape in halves.items()}
    pending=[]
    for name,solids in pieces.items():
        for index,solid in enumerate(solids[1:],1):
            pending.append((f'{name}:{index}',solid,1 if name=='core' else -1))
    if not pending:return halves,[]
    audited=check(part,pending,length)
    accepted={row['piece'] for row in audited['checks'] if row['passed']}
    transfers=[];groups={name:[] for name in halves}
    for name,solids in pieces.items():
        for index,solid in enumerate(solids):
            target=('cavity' if name=='core' else 'core') if f'{name}:{index}' in accepted else name
            groups[target].append(solid)
            if target!=name:transfers.append(dict(source=name,target=target,volume_mm3=volume(solid)))
    if not transfers:return halves,[]
    try:
        result={name:fuse(solids) if len(solids)>1 else solids[0] for name,solids in groups.items()}
        if not all(BRepCheck_Analyzer(s).IsValid() for s in result.values()):return halves,[]
        return result,transfers
    except (ValueError,RuntimeError):return halves,[]
