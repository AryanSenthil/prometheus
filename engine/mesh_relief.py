"""Tiny exact relief for collapsed four-face contacts in float32 STL output."""
from regions import *
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2,gp_Dir

def quantized_skins(tris):
    """Drop only disconnected skins collapsed within float32 resolution.

    STEP is unchanged. Local volume avoids cancellation from world offsets;
    both thickness and volume must be below the coordinate quantization bound.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    vertices,index=np.unique(tris.reshape(-1,3),axis=0,return_inverse=True)
    faces=index.reshape(-1,3);edges=np.r_[faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]
    graph=coo_matrix((np.ones(len(edges),np.uint8),(edges[:,0],edges[:,1])),shape=(len(vertices),len(vertices)))
    count,labels=connected_components(graph,directed=False)
    keep=np.ones(len(tris),bool);removed=[]
    for component in range(count):
        ids=labels[faces[:,0]]==component;ts=tris[ids]
        pts=np.unique(ts.reshape(-1,3),axis=0);center=pts.mean(0)
        if len(pts)<3:continue
        _,_,axes=np.linalg.svd(pts-center,full_matrices=False)
        thickness=float(np.ptp((pts-center)@axes[-1]))
        quantum=float(np.max(np.abs(np.spacing(pts.astype(np.float32)))))
        area=float(np.linalg.norm(np.cross(ts[:,1]-ts[:,0],ts[:,2]-ts[:,0]),axis=1).sum()*.5)
        v=abs(float(mesh_volume(ts-center)))
        if thickness<=4*quantum and v<=area*quantum and area<1:
            keep[ids]=False;removed.append(dict(triangles=len(ts),volume_mm3=v,thickness_mm=thickness,coordinate_quantum_mm=quantum))
    return tris[keep],removed

def repair(shape,world_triangles,basis,radius=.005):
    vertices,ix=np.unique(world_triangles.reshape(-1,3),axis=0,return_inverse=True);faces=ix.reshape(-1,3)
    raw=np.r_[faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]
    edges,count=np.unique(np.sort(raw,axis=1),axis=0,return_counts=True)
    bad=edges[(count>=4)&(count%2==0)]
    if not len(bad) or len(bad)>32:return shape,0,0.
    tools=[]
    for a,b in vertices[bad]:
        vector=b-a;length=float(np.linalg.norm(vector))
        if length<1e-5:continue
        direction=vector/length
        cylinder=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*(a-direction*radius)),gp_Dir(*direction)),radius,length+2*radius).Shape()
        tools.append(transform(cylinder,basis.T))
    if not tools:return shape,0,0.
    result=ocp_cut(shape,fuse(tools));removed=volume(shape)-volume(result)
    return result,len(tools),removed
