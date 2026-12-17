"""Local mold app: viewer control, persistent face queries and serialized builds."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import uuid

sys.dont_write_bytecode = True
from prepare import ROOT, confined, digest
sys.path.insert(0, str(ROOT/'viewer'))
from serve import Viewer, vector
sys.path.insert(0, str(ROOT/'faces'))
from ask import FaceIndex

PYTHON = sys.executable


class Ask:
    def __init__(self, path):
        self.lines = queue.Queue()
        self.process = subprocess.Popen([PYTHON, '-B', '-X', 'utf8', str(ROOT/'faces/ask.py'),
                                         str(path), '--serve'], cwd=ROOT, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        def read():
            for line in self.process.stdout:
                self.lines.put(line)
            self.lines.put(None)
        threading.Thread(target=read, daemon=True).start()
        try:
            if not self.receive().get('ready'):
                raise ValueError('Face query process did not become ready')
        except Exception:
            self.close()
            raise

    def receive(self):
        try:
            line = self.lines.get(timeout=15)
        except queue.Empty:
            self.close()
            raise ValueError('Face query timed out') from None
        if line is None:
            raise ValueError('Face query process stopped')
        result = json.loads(line)
        if 'error' in result:
            raise ValueError(result['error'])
        return result

    def query(self, point, index):
        self.process.stdin.write(json.dumps(dict(point=point, face=index))+'\n')
        self.process.stdin.flush()
        return self.receive()

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.wait(timeout=5)
        self.process.stdin.close();self.process.stdout.close()


def describe(model, doc):
    counts = {}
    for piece in model['pieces']:
        role = piece['role'];counts[role] = counts.get(role, 0)+1
        piece['label'] = role.title()+(f" {counts[role]}" if role in ('lifter','slider') else '')
    resolved = [u for u in model['undercuts'] if u.get('resolved') and (u.get('resolved_by') or u.get('by'))]
    for u in resolved:
        u['resolved_by'] = u.get('resolved_by') or u['by']
    freed = set();owners = set()
    for feature in doc.get('features', []):
        if feature['kind'] != 'round seat':
            continue
        point = feature.get('center')
        for u in resolved:
            if point and 'bbox' in u and all(u['bbox'][0][i]-.02 <= point[i] <= u['bbox'][1][i]+.02 for i in range(3)):
                freed.add(feature['id']);owners.add(u['resolved_by']);break
    roles = {p['name']:p['role'] for p in model['pieces']}
    noun = 'lifters' if owners and all(roles.get(n)=='lifter' for n in owners) else 'pieces'
    if len(owners)==1:noun=noun[:-1]
    if freed:
        summary = f"{len(freed)} seats freed by {len(owners)} {noun}."
    elif resolved:
        summary = f"{len(resolved)} regions freed by {len({u['resolved_by'] for u in resolved})} pieces."
    else:
        summary = 'No undercut regions freed yet.'
    remaining = [u for u in model['undercuts'] if not u.get('resolved')]
    tiny = remaining and all(u.get('volume_mm3', math.inf)/max(model['part'].get('volume_mm3',1),1)<.00001 for u in remaining)
    summary += (f" {len(remaining)} {'tiny ' if tiny else ''}spot{'s' if len(remaining)!=1 else ''} still {'catch' if len(remaining)!=1 else 'catches'}."
                if remaining else ' No spots still catch.')
    rubs=[c['entry_mm'] for x in model.get('opening_check',{}).get('checks',[]) for c in (x.get('catches') or ([x['catch']] if x.get('catch') else [])) if c.get('entry_mm')]
    if rubs:summary+=f' Rubs by up to {max(rubs):.2f} mm while opening.'
    # Choose a side from area-weighted pocket normals; reverse the main pull when
    # pockets face mostly up/down, then lift the eye so their floors can be seen.
    pull=model['pull'];direction=[-v for v in pull]
    weight=[0.,0.,0.]
    for face in doc.get('faces',[]):
        area=face['area_mm2']*face['shares'].get('undercut',0)
        for i in range(3):weight[i]+=face['normal'][i]*area
    if math.hypot(weight[0],weight[1])>abs(weight[2])*.25:
        n=math.hypot(weight[0],weight[1]);direction=[weight[0]/n,weight[1]/n,.55]
    else:
        direction[2]+=.55
    model['home_direction']=direction
    return summary


def direction_words(direction, pull):
    for axis, positive, negative in ((0,'right','left'),(1,'front','back'),(2,'up','down')):
        if abs(abs(direction[axis])-1)<1e-5:
            return positive if direction[axis]>0 else negative
    length=math.sqrt(sum(x*x for x in direction))*math.sqrt(sum(x*x for x in pull))
    angle=math.degrees(math.acos(min(1,abs(sum(a*b for a,b in zip(direction,pull)))/max(length,1e-12))))
    return f'at {angle:.0f} degrees to the pull'


def designer_answer(doc, model, answer):
    face=doc['faces'][answer['face']]
    features={f['id']:f for f in doc['features']}
    feature=features.get(answer.get('feature'))
    proposal=answer.get('proposal')
    count=answer['matching_count']
    others=f"it and the {count-1} others like it" if count>1 else 'it'
    if feature and feature['kind']=='round seat':
        title=f"Round seat, {feature['diameter_mm']:.1f} mm across and {feature['depth_mm']:.2f} mm deep."
    elif face['type']=='plane':
        title=f"Flat face, {face['area_mm2']/100:.0f} cm2."
    else:
        names={'cylinder':'Round wall','cone':'Tapered face','sphere':'Rounded face',
               'torus':'Rounded face','bspline':'Curved face','bezier':'Curved face'}
        title=names.get(face['type'],'Curved face')+'.'
    resolved=[u for u in model['undercuts'] if u.get('resolved') and (u.get('resolved_by') or u.get('by'))]
    owners=[]
    group=[features[i] for i in proposal.get('features',[]) if i in features] if proposal else ([feature] if feature else [])
    for member in group:
        center=member.get('center')
        owner=next((u.get('resolved_by') or u.get('by') for u in resolved
                    if (set(member['faces']).issubset(set(u.get('faces',[]))) or
                        (center and 'bbox' in u and all(u['bbox'][0][i]-.02<=center[i]<=u['bbox'][1][i]+.02 for i in range(3))))),None)
        owners.append(owner)
    owner=owners[0] if owners and all(x==owners[0] and x for x in owners) else None
    piece=next((p for p in model['pieces'] if p['name']==owner),None)
    answer['already_freed_by']=owner if piece else None
    if piece:
        sentence=f"{piece.get('label',piece['role'].title())} already frees {others}."
    elif proposal and proposal['kind'] in ('lifter','slider'):
        direction=direction_words(proposal['direction'],doc['pull'])
        distance=f"{proposal['travel_mm']:.1f} mm"
        movement=(distance+' '+direction) if direction.startswith('at ') else (direction+' '+distance)
        action='stepping' if proposal['kind']=='lifter' else 'sliding'
        tool='lifter' if proposal['kind']=='lifter' else 'slide'
        sentence=f"It catches when the mold opens. A {tool} can free {others} by {action} {movement}."
    else:
        sentence={'core':'It comes out with the core.','cavity':'It comes out with the cavity.',
                  'either':'It can come out with either half.',
                  'split':'Parts of this face catch when the mold opens.',
                  'undercut':'It catches when the mold opens. There is no checked way to free it yet.'}.get(answer['state'],'It needs a closer look before release.')
    answer['text']=title+' '+sentence
    return answer


def build_failure(code, seconds, reason=''):
    if code==124:
        duration=f'{seconds/60:g} minutes' if seconds>=60 else f'{seconds:g} seconds'
        happened=f'The rebuild ran out of time after {duration}.'
    elif code==125:
        happened='The rebuild stopped because it needed too much memory.'
    else:
        lower=reason.lower()
        if 'permission' in lower or 'access is denied' in lower:
            happened='The rebuild could not read or save a required file.'
        elif 'step' in lower and ('read' in lower or 'empty' in lower):
            happened='The rebuild could not read the part.'
        elif any(word in lower for word in ('boolean','topology','cut','intersect')):
            happened='The rebuild could not make a valid mold shape.'
        else:
            happened='The rebuild failed before a new mold was ready.'
    return happened+' This is still the old mold.'


class MoldApp(Viewer):
    def __init__(self, address, workspace=ROOT, build_seconds=600):
        if Path(workspace).resolve()!=ROOT:
            raise ValueError('App root must be its working folder')
        self.ask = None;self.context = None;self.worker = None
        self.build_seconds = min(600, max(1, build_seconds))
        super().__init__(address, ROOT)
        self.state.update(selected=None, building=None, build_error=None, last_build=None, summary='')

    def publish(self, **values):
        with self.lock:
            self.state.update(values)
            self.state['revision']+=1
            self.emit('state', self.snapshot())
            return self.snapshot()

    def models(self):
        result=[]
        for parent, pattern in ((ROOT/'results','*/mold.json'),(ROOT/'engine/app-runs','*/result/mold.json')):
            for path in parent.glob(pattern):
                path=self.confined(str(path))
                if (path.parent/'face-map.json').is_file():result.append(path.parent.relative_to(ROOT).as_posix())
        return sorted(result)

    def context_for(self, folder, model):
        path = self.confined(str(folder/'face-map.json'))
        data = json.loads(path.read_text())
        source, knowledge = self.confined(data['source']), self.confined(data['knowledge'])
        for file, expected in [(source,data['source_sha256']), (knowledge,data['knowledge_sha256']),
                               (self.confined(str(folder/model['part']['file'])),data['original_stl_sha256']),
                               (self.confined(str(folder/data['mesh'])),data['mesh_sha256'])]:
            if digest(file)!=expected:raise ValueError('Stale face map; prepare the result again')
        doc=json.loads(knowledge.read_text(encoding='utf-8'))
        if len(data['triangle_faces'])!=int.from_bytes((folder/data['mesh']).read_bytes()[80:84],'little'):
            raise ValueError('Face ownership count differs from display mesh')
        if len(doc['faces'])!=data['face_count'] or any(type(i)!=int or not 0<=i<data['face_count'] for i in data['triangle_faces']):
            raise ValueError('Invalid face ownership map')
        if any(abs(a-b)>1e-7 for a,b in zip(model['pull'],doc['pull'])):
            raise ValueError('Face knowledge uses a different pull')
        return dict(source=source,knowledge=knowledge,doc=doc,map=data,index=FaceIndex(doc))

    def open_model(self, name):
        relative, model = super().open_model(name)
        folder=self.confined(relative)
        context=self.context_for(folder,model)
        summary=describe(model,context['doc'])
        model['picking']={k:context['map'][k] for k in ('mesh','mesh_sha256','source_sha256')}
        # Loading is transactional: finish all validation before replacing context.
        fresh=Ask(context['knowledge'])
        if self.ask:self.ask.close()
        self.ask=fresh;self.context=context
        self.state.update(selected=None, summary=summary)
        return relative,model

    def command(self, route, data):
        if not isinstance(data,dict):raise ValueError('Expected a JSON object')
        with self.lock:
            if route=='/open':
                if self.state['building']:raise ValueError('Wait for the current build before opening another result')
                result=super().command(route,data)
                # Viewer.command snapshots before open_model; include new app fields.
                return self.publish(selected=None, summary=describe(result['model'],self.context['doc']))
            if route=='/face':return self.select(data)
            if route=='/build':
                part=self.confined(data['part'])
                if part.suffix.lower() not in ('.step','.stp'):raise ValueError('Build expects a STEP file')
                pull=vector(data['pull']);n=math.sqrt(sum(x*x for x in pull))
                if n<1e-10:raise ValueError('Pull must be nonzero')
                pull=[x/n for x in pull]
                knowledge=None
                for candidate in (ROOT/'faces/out').glob('*/faces.json'):
                    candidate=self.confined(str(candidate));doc=json.loads(candidate.read_text())
                    if doc['source_sha256']==digest(part) and all(abs(a-b)<1e-7 for a,b in zip(doc['pull'],pull)):
                        knowledge=candidate;break
                return self.begin_build(part,pull,knowledge)
            return super().command(route,data)

    def select(self,data):
        if data.get('index','missing') is None:return self.publish(selected=None)
        if not self.context:raise ValueError('Open a result with face knowledge first')
        doc=self.context['doc'];index=data.get('index');point=data.get('point')
        if index is not None:
            if type(index)!=int or not 0<=index<len(doc['faces']):raise ValueError('Face index is out of range')
            if point is None:point=doc['faces'][index]['samples'][0]
        if point is None:raise ValueError('Supply index or point')
        point=vector(point)
        if index is None:
            index,_,ties=self.context['index'].locate(point)
            if ties:raise ValueError('Point meets several faces; supply the picked index')
        answer=self.ask.query(point,index)
        proposal=answer.get('proposal')
        answer['matching_faces']=sorted(set([index]+(proposal.get('faces',[]) if proposal else [])))
        answer['matching_count']=len(proposal['features']) if proposal else 1
        answer['point']=point
        return self.publish(selected=designer_answer(doc,self.state['model'],answer))

    def begin_build(self,part,pull,knowledge):
        if self.state['building']:raise ValueError('A mold is already rebuilding')
        ident=uuid.uuid4().hex[:12]
        folder=confined(ROOT/'engine/app-runs'/ident,False);folder.mkdir(parents=True)
        staged=folder/part.name;shutil.copyfile(part,staged)
        if knowledge:shutil.copyfile(knowledge,folder/'faces.json')
        args=['build_task.py',staged.relative_to(ROOT).as_posix(),'--pull',*map(str,pull),
              '--out',(folder/'result').relative_to(ROOT).as_posix()]
        if knowledge:args+=['--knowledge',(folder/'faces.json').relative_to(ROOT).as_posix()]
        started=self.publish(building=dict(id=ident,part=part.relative_to(ROOT).as_posix(),pull=pull),build_error=None)
        def work():
            failure=None
            try:
                env=dict(os.environ,OPENBLAS_NUM_THREADS='2',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',PYTHONDONTWRITEBYTECODE='1')
                log=folder/'build.log'
                result=subprocess.run([PYTHON,'-B','-X','utf8',str(ROOT/'timed.py'),'--seconds',str(self.build_seconds),'--mem-gb','4','--log',str(log),
                                       '--',PYTHON,'-B','-X','utf8',*args],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8')
                (folder/'budget.txt').write_text(result.stdout+result.stderr,encoding='utf-8')
                if result.returncode in (124,125):
                    failure=build_failure(result.returncode,self.build_seconds)
                    raise ValueError(failure)
                if result.returncode:
                    lines=log.read_text(encoding='utf-8',errors='replace').splitlines() if log.exists() else []
                    useful=[x for x in lines if x and not x.startswith(('Traceback','  File','    ','subprocess.CalledProcessError'))]
                    reason=(useful[-1] if useful else result.stderr.strip() or f'engine exit {result.returncode}')[:260]
                    failure=build_failure(result.returncode,self.build_seconds,reason)
                    raise ValueError(reason)
                with self.lock:
                    self.state['building']=None
                    self.command('/open',{'dir':(folder/'result').relative_to(ROOT).as_posix()})
                    self.publish(last_build=dict(id=ident,outcome='new result opened',log=log.relative_to(ROOT).as_posix()),build_error=None)
            except Exception as error:
                with self.lock:
                    self.publish(building=None,build_error=failure or build_failure(1,self.build_seconds,str(error)),
                                 last_build=dict(id=ident,outcome='old mold kept',reason=str(error)))
        self.worker=threading.Thread(target=work,daemon=True);self.worker.start()
        return started

    def server_close(self):
        if self.ask:self.ask.close();self.ask=None
        super().server_close()
