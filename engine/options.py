"""Explicit action approvals and arbitrary-axis ejector-pin construction."""
import json,hashlib
from pathlib import Path
import numpy as np
from regions import *
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2,gp_Dir

def choices(path,source,pull,root):
    c=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if c.get('format')!='prometheus-choices-1' or c.get('units')!='mm' or c.get('index_base')!=0:raise ValueError('unsupported choices format')
    if c.get('source_sha256')!=hashlib.sha256(Path(source).read_bytes()).hexdigest():raise ValueError('choices belong to a different STEP')
    if not np.allclose(c.get('pull'),pull,atol=1e-8):raise ValueError('choices belong to a different pull')
    candidates=list((root/'knowledge').glob('*.json'))+list((root/'measure').glob('*faces*.json'))+list(Path(path).parent.glob('*.json'))
    knowledge=None
    for p in candidates:
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()==c.get('knowledge_sha256'):
            knowledge=json.loads(raw);break
    if knowledge is None:raise ValueError('choices have missing or stale face knowledge')
    occupied=set();actions=[]
    for approval in c['approved']:
        for a in approval['actions']:
            faces=a['faces']
            if not faces or any(not isinstance(i,int) or i<0 or i>=len(knowledge['faces']) for i in faces):raise ValueError('choices contain invalid face indices')
            if occupied.intersection(faces):raise ValueError('choices overlap an existing approved action')
            occupied.update(faces)
            d=np.asarray(a['direction'],float)
            if d.shape!=(3,) or not np.isfinite(d).all() or abs(np.linalg.norm(d)-1)>1e-6:raise ValueError('choice direction must be a unit vector')
            if a['kind'] not in ('slider','lifter') or not np.isfinite(a['travel_mm']) or a['travel_mm']<=0:raise ValueError('invalid approved action kind or travel')
            if a['kind']=='lifter':frame(a['ride_direction'])
            actions.append(a)
    return knowledge,actions

def cylinder(tip,d,r,length,extra=0):
    origin=np.asarray(tip)-np.asarray(d)*length
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*origin),gp_Dir(*d)),r,length+extra).Shape()

def pins(path,original,basis,lo,hi,pieces,notes):
    """Return accepted rods/clearance bores and refused rods with explicit reasons."""
    rows=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(rows,list):raise ValueError('pins must be a list')
    accepted=[];refused=[]
    for i,row in enumerate(rows):
        tip=np.asarray(row['tip'],float);d=np.asarray(row['direction'],float);r=float(row['diameter_mm'])/2
        if tip.shape!=(3,) or not np.isfinite(tip).all() or d.shape!=(3,) or not np.isfinite(d).all() or np.linalg.norm(d)<1e-12 or not 0<r<10000:raise ValueError(f'pin {i+1} has invalid tip, direction, or diameter')
        d=d/np.linalg.norm(d);p=tip@basis;e=d@basis
        distances=[(p[j]-(lo[j] if e[j]>0 else hi[j]))/e[j] for j in range(3) if abs(e[j])>1e-8]
        length=max(1,min(t for t in distances if t>=0)+2)
        shave=2*r+.03
        for raw in entities(original,TopAbs_FACE):
            surface=BRepAdaptor_Surface(TopoDS.Face(raw))
            if surface.GetType()!=GeomAbs_Plane:continue
            plane=surface.Plane();normal=np.array(plane.Axis().Direction().Coord());origin=np.array(plane.Location().Coord())
            bb=bbox(raw);cosine=abs(normal@d)
            if abs((tip-origin)@normal)<.02 and np.all(tip>=bb[0]-.02) and np.all(tip<=bb[1]+.02) and cosine>.05:
                shave=min(shave,r*np.sqrt(max(0,1-cosine*cosine))/cosine+.04)
        rod=cylinder(tip,d,r,length,shave)
        # The guided bore must also clear the tip's full 10 mm ejection stroke,
        # including ribs ahead of an oblique ground tip in its carrier.
        clear=cylinder(tip,d,r+.02,length,shave+10)
        reason=None
        # An oblique pin needs a ground tip, whose axial length depends on angle.
        deep=cylinder(tip-d*shave,d,r,max(.01,length-shave))
        if volume(common(deep,original))>1e-4:reason='the shaft would cross the part before reaching its tip'
        for item in accepted:
            if volume(common(rod,item['shape']))>1e-4:reason='the shaft would cross another ejector pin'
        for item in pieces:
            if item['role'] in ('slider','lifter') and volume(common(rod,item['shape']))>1e-4:reason='the shaft would cross a side action'
        shaped=ocp_cut(rod,original)
        solids=list(entities(shaped,TopAbs_SOLID))
        if len(solids)>1:
            ef=frame(d);shaped=min(solids,key=lambda s:bbox(transform(s,ef.T))[0,2])
        item={'name':f'pin_{i+1}','shape':shaped,'clearance':clear,'direction':d,'tip':tip,'radius':r}
        if reason:
            # Red refusal geometry represents the requested straight approach,
            # including its requested tip, rather than only the tail segment
            # left after the obstructing part has been subtracted.
            item['shape']=cylinder(tip,d,r,length)
            item['reason']=reason;refused.append(item);notes.append(f'Pin {i+1} refused: {reason}; its red geometry is saved separately.')
        else:accepted.append(item)
    return accepted,refused
