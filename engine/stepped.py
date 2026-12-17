"""Few level patches with vertical transitions; the second half is the complement."""
import numpy as np
from scipy.ndimage import distance_transform_edt,binary_erosion,binary_dilation,label,maximum_filter,minimum_filter
from regions import *
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace

def level_cover(plan,margin=.05,maximum=64):
    ids=np.flatnonzero(plan['valid']);h=plan['hits'][ids].astype(float)
    low=h[:,::2]+margin;high=h[:,1::2]-margin;left=np.ones(len(ids),bool);levels=[]
    for repeat in range(maximum):
        a,b=low[left].ravel(),high[left].ravel();good=np.isfinite(a)&np.isfinite(b)&(b>a);a,b=a[good],b[good]
        if not len(a):break
        events=np.r_[a,b];signs=np.r_[np.ones(len(a)), -np.ones(len(a))];order=np.argsort(events)
        score=np.cumsum(signs[order]);best=score[:-1].max();candidates=np.flatnonzero(score[:-1]==best)
        width=np.diff(events[order]);i=candidates[np.argmax(width[candidates])]
        height=float(events[order[i:i+2]].mean());levels.append(height)
        left&=~np.any((low<=height)&(high>=height),axis=1)
        if not left.any():break
    # Remove levels made redundant by later choices. Merge nearby levels only
    # when their midpoint retains every previously covered ray.
    levels=np.asarray(levels)
    if len(levels)>1:
        coverage=validity(plan,levels,margin)
        for i in range(len(levels)-1,-1,-1):
            other=np.delete(coverage,i,axis=0)
            if len(other) and np.all(~coverage[i]|other.any(0)):
                levels=np.delete(levels,i);coverage=other
        for i in range(len(levels)-1,0,-1):
            j=int(np.argmin(np.abs(levels[:i]-levels[i])))
            if abs(levels[i]-levels[j])>.1:continue
            middle=(levels[i]+levels[j])*.5;merged=validity(plan,[middle],margin)[0]
            if np.all(~(coverage[i]|coverage[j])|merged):
                levels[j]=middle;levels=np.delete(levels,i);coverage[j]=merged;coverage=np.delete(coverage,i,axis=0)
    return levels,int(left.sum())

def validity(plan,levels,margin=.05):
    h=plan['hits'];return np.stack([np.any((h[:,::2]+margin<=z)&(h[:,1::2]-margin>=z),axis=1)&plan['valid'] for z in levels])

def assign(plan,levels):
    valid=validity(plan,levels);count=valid.sum(0);dims=tuple(plan['dims'])
    edge=plan['valid']&~binary_erosion(plan['valid'].reshape(dims),iterations=2).ravel()
    rim=int(np.argmax((valid&edge).sum(1)))
    costs=[]
    for i in range(len(levels)):
        # A late level must grow from the rays that justified adding it. Seeding
        # it everywhere it is valid creates needless joins across the floor.
        earlier=np.any(valid[:i],axis=0) if i else np.zeros(valid.shape[1],bool)
        seed=valid[i]&~earlier
        if not seed.any():seed=valid[i]&(count==1)
        if not seed.any():
            costs.append(np.full(valid.shape[1],np.inf));continue
        cost=distance_transform_edt(~seed.reshape(dims),sampling=plan['pitch']).ravel()
        clearance=distance_transform_edt(np.pad(valid[i].reshape(dims),1),sampling=plan['pitch'])[1:-1,1:-1].ravel()
        cost += 100*np.maximum(0,.5-clearance)
        cost[~valid[i]]=np.inf;costs.append(cost)
    costs=np.asarray(costs);labels=np.argmin(costs,axis=0);labels[count==0]=rim
    return labels.reshape(dims),rim,valid

def refine(part,plan,levels,labels,slope):
    """Cast 0.1 mm rays only in a narrow band around coarse transitions."""
    band=maximum_filter(labels,5)!=minimum_filter(labels,5)
    edge=plan['valid'].reshape(plan['dims'])
    band |= binary_dilation(edge,iterations=2)^binary_erosion(edge,iterations=2)
    factor=4
    fine_mask=np.repeat(np.repeat(band,factor,0),factor,1)
    fine=ray_plan(triangles(part,.015),bbox(part),pitch=plan['pitch']/factor,query_mask=fine_mask)
    fine['hits']-= (fine['uv']@slope)[:,None]
    up=np.repeat(np.repeat(labels,factor,0),factor,1)
    valid=validity(fine,levels);count=valid.sum(0)
    costs=[]
    for i in range(len(levels)):
        seeds=(labels==i)&~band
        if not seeds.any():seeds=labels==i
        seeds=np.repeat(np.repeat(seeds,factor,0),factor,1)
        cost=distance_transform_edt(~seeds,sampling=fine['pitch']).ravel()
        good=valid[i].reshape(fine['dims']) | ((up==i)&~fine_mask)
        clearance=distance_transform_edt(np.pad(good,1),sampling=fine['pitch'])[1:-1,1:-1].ravel()
        cost += 100*np.maximum(0,.25-clearance)
        cost[~valid[i]]=np.inf;costs.append(cost)
    choose=np.argmin(costs,axis=0)
    use=fine_mask.ravel()&(count>0)
    up.ravel()[use]=choose[use]
    # At silhouette borders continue the nearest occupied level across the empty
    # band. It avoids placing a vertical join through a rounded outline.
    occupied=fine['valid'].reshape(fine['dims'])
    near=distance_transform_edt(~occupied,return_distances=False,return_indices=True)
    outside=fine_mask&~occupied
    up[outside]=up[tuple(near[:,outside])]
    return up,fine,{'pitch_mm':fine['pitch'].tolist(),'rays':int(fine_mask.sum()),'seconds':fine['seconds']}

def simplify(points,tolerance):
    def rdp(p):
        if len(p)<3:return p
        v=p[-1]-p[0];length=np.linalg.norm(v)
        delta=p-p[0]
        d=np.linalg.norm(delta,axis=1) if length==0 else np.abs(v[0]*delta[:,1]-v[1]*delta[:,0])/length
        i=int(np.argmax(d))
        if d[i]<=tolerance:return p[[0,-1]]
        return np.r_[rdp(p[:i+1])[:-1],rdp(p[i:])]
    p=np.asarray(points,float);start=int(np.argmin(p[:,0]+p[:,1]*1e-5));p=np.roll(p,-start,axis=0)
    opposite=int(np.argmax(np.linalg.norm(p-p[0],axis=1)))
    return np.r_[rdp(p[:opposite+1])[:-1],rdp(np.r_[p[opposite:],p[:1]])[:-1]]

def contours(mask,origin,pitch,tolerance=.04):
    """Oriented boundaries of cell unions; exact XY coordinates before simplification."""
    pad=np.pad(mask,1);edges={}
    for side,neighbor,a,b in [
        ('bottom',pad[1:-1,:-2],(0,0),(1,0)),('right',pad[2:,1:-1],(1,0),(1,1)),
        ('top',pad[1:-1,2:],(1,1),(0,1)),('left',pad[:-2,1:-1],(0,1),(0,0))]:
        for i,j in np.argwhere(mask&~neighbor):
            start=(int(i+a[0]),int(j+a[1]));end=(int(i+b[0]),int(j+b[1]));edges.setdefault(start,[]).append(end)
    loops=[]
    while edges:
        start=next(iter(edges));p=start;points=[];previous=None
        for iteration in range(sum(map(len,edges.values()))+1):
            points.append(p);choices=edges[p]
            if len(choices)>1 and previous is not None:
                old=np.array(p)-previous
                q=max(choices,key=lambda q:np.arctan2(old[0]*(q[1]-p[1])-old[1]*(q[0]-p[0]),old@(np.array(q)-p)))
            else:q=choices[0]
            choices.remove(q)
            if not choices:del edges[p]
            previous=np.array(p);p=q
            if p==start:break
        if p!=start:raise ValueError('open split contour')
        xy=origin-pitch*.5+np.asarray(points)*pitch
        xy=simplify(xy,tolerance)
        if len(xy)>=3:loops.append(xy)
    return loops

def area(loop):return float(np.sum(loop[:,0]*np.roll(loop[:,1],-1)-loop[:,1]*np.roll(loop[:,0],-1))*.5)
def contains(loop,point):
    a=loop;b=np.roll(loop,-1,axis=0);y=point[1]
    hit=((a[:,1]>y)!=(b[:,1]>y));x=a[:,0]+(y-a[:,1])*(b[:,0]-a[:,0])/np.where(b[:,1]!=a[:,1],b[:,1]-a[:,1],1)
    return np.count_nonzero(hit&(x>point[0]))%2==1
def wire(loop,z,slope=(0,0)):
    p=BRepBuilderAPI_MakePolygon()
    for x,y in loop:p.Add(gp_Pnt(float(x),float(y),float(z+x*slope[0]+y*slope[1])))
    p.Close();return p.Wire()
def prisms(loops,z0,z1,slope=(0,0)):
    outer=[p for p in loops if area(p)>0];holes=[p for p in loops if area(p)<0];result=[]
    for p in outer:
        face=BRepBuilderAPI_MakeFace(wire(p,z0,slope))
        for hole in holes:
            if contains(p,hole[0]):face.Add(wire(hole,z0,slope))
        solid=BRepPrimAPI_MakePrism(face.Face(),gp_Vec(0,0,float(z1-z0))).Shape()
        if volume(solid)<0:solid.Reverse()
        result.append(solid)
    return result

def build(part,plan,lo,hi,work=None):
    levels,uncovered=level_cover(plan);slope=np.zeros(2)
    if len(levels)>8:
        sheet=choose_sheet(part,plan)
        trial=dict(plan,hits=plan['hits']-(plan['uv']@np.asarray(sheet['slope']))[:,None])
        alternative,left=level_cover(trial)
        if len(alternative)<len(levels):
            slope=np.asarray(sheet['slope']);levels,uncovered=alternative,left;plan=trial
    labels,rim,valid=assign(plan,levels)
    if len(levels)>24:raise ValueError(f'constant levels need {len(levels)} patches; a ruled outline treatment is required')
    fine_info=None
    if len(levels)>1:
        labels,fine,fine_info=refine(part,plan,levels,labels,slope)
        outline_plan=fine
    else:outline_plan=plan
    # Extend the rim plane across all stock outside the part's UV rectangle.
    zbase=float(levels[rim]);basehi=hi.copy();basehi[2]=zbase
    core=plane_regions(lo,hi,{'slope':slope,'height':zbase})[0] if np.any(slope) else box(lo,basehi)
    patches=[];statistics=[]
    for i,z in enumerate(levels):
        if i==rim:continue
        mask=labels==i
        loops=contours(mask,outline_plan['origin'],outline_plan['pitch'],tolerance=.15)
        solids=prisms(loops,min(zbase,z),max(zbase,z),slope)
        statistics.append({'height':float(z),'contours':len(loops),'vertices':sum(map(len,loops))})
        if not solids:continue
        region=fuse(solids) if len(solids)>1 else solids[0]
        if z>zbase:patches.append(region)
        else:core=ocp_cut(core,region)
    if patches:core=fuse([core,*patches])
    core=heal(core);cavity=ocp_cut(box(lo,hi),core)
    if not BRepCheck_Analyzer(core).IsValid() or not BRepCheck_Analyzer(cavity).IsValid():raise ValueError('invalid shared stepped split')
    info={'method':'parallel levels with vertical transitions; cavity is stock minus the same core region','levels':levels.tolist(),'slope':slope.tolist(),'rim_level':zbase,'patches':statistics,'uncovered_rays':uncovered,'grid_mm':outline_plan['pitch'].tolist(),'fine_transition_rays':fine_info}
    if work:
        np.save(work/'split-labels.npy',labels)
        (work/'split-plan.json').write_text(json.dumps(info,indent=2))
        write_step(core,work/'shared-core-region.step');write_step(cavity,work/'shared-cavity-region.step')
    return (core,cavity),info
