"""Export seat annotations using the assigned tool's contact tessellation.

This changes annotation tessellation only. Exact annotation STEP is intersected
with the actual tool; no tooling geometry or motion is changed.
"""
import sys,json
sys.dont_write_bytecode=True
from regions import *

def clip_seat(tri,center,radius,lip):
    # Rotating float32 world vertices back to the feature frame introduces
    # coordinate-sized noise on an otherwise planar lip. Snap only within
    # that representational bound before clipping; exact STEP is untouched.
    tri=tri.copy();level=float(np.float32(lip))
    quantum=float(np.max(np.abs(np.spacing(tri.astype(np.float32)))))
    near=np.abs(tri[:,:,2]-level)<=max(1e-6,4*quantum)
    tri[:,:,2][near]=level
    selected=(tri[:,:,2].min(1)<lip-1e-5)&np.all(np.linalg.norm(tri[:,:,:2]-center[:2],axis=2)<radius+.035,axis=1)
    result=[]
    for t in tri[selected]:
        polygon=[]
        for a,b in zip(t,np.roll(t,-1,axis=0)):
            ina=a[2]<=level;inb=b[2]<=level
            if ina:polygon.append(a)
            if ina!=inb:
                # Canonical endpoint order makes neighbouring intersections exact.
                x,y=(a,b) if tuple(a)<tuple(b) else (b,a)
                point=x+(y-x)*((level-x[2])/(y[2]-x[2]));point[2]=level
                polygon.append(point.astype(np.float32).astype(float))
        for i in range(1,len(polygon)-1):result.append([polygon[0],polygon[i],polygon[i+1]])
    mesh=np.asarray(result,float)
    verts,ix=np.unique(mesh.reshape(-1,3),axis=0,return_inverse=True);faces=ix.reshape(-1,3)
    raw=np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]])
    _,inverse,count=np.unique(np.sort(raw,axis=1),axis=0,return_inverse=True,return_counts=True)
    boundary=raw[count[inverse]==1]
    if not len(boundary) or not np.all(np.abs(verts[boundary,2]-level)<1e-6):raise ValueError('seat clipping did not produce a single planar cap boundary')
    cap=verts[np.unique(boundary)].mean(0);cap[2]=level
    caps=np.array([[verts[b],verts[a],cap] for a,b in boundary])
    return np.concatenate([mesh,caps])

def rewrite(folder,knowledge,proposals,original):
    """Use each actual family axis; independent of source name and world axes."""
    root=Path(folder);doc=json.loads((root/'mold.json').read_text())
    original_faces=list(entities(original,TopAbs_FACE))
    for number,proposal in enumerate(proposals,1):
        name=f'undercut_{number}';tool=f'lifter_{number}'
        from family_tools import family_frame,round_bounds
        axis=family_frame(knowledge,proposal,original)
        triangles_tool=read_stl(root/(tool+'.stl'))@axis;parts=[]
        for feature in knowledge['features']:
            if feature.get('family')!=proposal['family']:continue
            bounds=np.array([bbox(transform(original_faces[i],axis.T)) for i in feature['faces']]);lo=bounds[:,0].min(0);hi=bounds[:,1].max(0)
            parts.append(clip_seat(triangles_tool,(lo+hi)*.5,max(hi[:2]-lo[:2])*.5,hi[2]))
        if not parts:continue
        exact=common(read_step(root/(name+'.step')),read_step(root/(tool+'.step')))
        output=np.concatenate(parts)@axis.T
        temporary=root/(name+'-check.stl');write_stl(temporary,output);output=read_stl(temporary)
        if not mesh_closed(output):raise ValueError(name+' annotation export is not closed')
        write_step(exact,root/(name+'.step'));temporary.replace(root/(name+'.stl'))
        entry=next(x for x in doc['undercuts'] if x['file']==name+'.stl')
        entry.update(volume_mm3=float(mesh_volume(output)),exact_volume_mm3=float(volume(exact)),bbox=[output.min((0,1)).tolist(),output.max((0,1)).tolist()])
    doc['notes'].append('Seat annotations share their assigned lifter contact tessellation, clipped in each detected family axis and closed at the measured lip.')
    (root/'mold.json').write_text(json.dumps(doc,indent=2))


