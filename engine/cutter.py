"""Isolated SolidCraft headless cutter. Never connects to a running UI or reads tokens."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode=True
from headless import Headless


class Cutter(Headless):
    def __init__(self):
        super().__init__(os.environ.get('SOLIDCRAFT_CLI',r'C:\Program Files\SolidCraft\solidcraft-cli.exe'))
        self.descriptions={}
        self.must('diagnostics.validation',{'mode':'off'})

    def tool(self,name,args):
        message=self.ask('tools/call',{'name':name,'arguments':args})
        if 'error' in message:
            raise RuntimeError(str(message['error']))
        result=message['result']
        text='\n'.join(c.get('text','') for c in result.get('content',[]))
        if result.get('isError'):
            raise RuntimeError(text)
        return result.get('structuredContent') or json.loads(text)

    def describe(self,command):
        if command not in self.descriptions:
            self.descriptions[command]=self.tool('call_command',{'id':'engine.describe','params':{'command':command}})
        return self.descriptions[command]

    def run(self,command,params=None):
        try:
            self.describe(command)
            return True,self.tool('call_command',{'id':command,'params':params or {}})
        except RuntimeError as e:
            return False,str(e)

    def close(self):
        self.p.terminate()
        self.p.wait(timeout=10)

    def insert(self,path):
        r=self.must('file.insert_step',{'path':str(Path(path).resolve()),'reader':'cadmpeg','link':False})
        return r['created_bodies']

    def subtract(self,region,tools,out):
        return self.combine(region,tools,out,'cut')

    def intersect(self,region,tools,out):
        return self.combine(region,tools,out,'intersect')

    def combine(self,region,tools,out,operation):
        names=self.insert(region)
        results=[]
        for name in names:
            try:
                reply=self.must('solid.combine',{'target':name,'tools':tools,'operation':operation,'keep_tools':True})
            except Exception as error:
                if operation=='intersect' and 'the intersection is empty' in str(error).lower():
                    continue
                raise
            results.extend(x for x in reply['changed_bodies']+reply['created_bodies'] if x not in tools)
            if name not in reply['removed_bodies']:results.append(name)
        if not results:return False
        self.must('file.export',{'path':str(Path(out).resolve()),'format':'step','bodies':sorted(set(results)),'writer':'solidcraft'})
        return True


class BooleanFallback:
    """Validate OCP first; retry a failed solid boolean once in the other kernel."""
    def __init__(self, folder, notes):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.notes=notes;self.engine=None;self.serial=0

    def close(self):
        if self.engine is not None:self.engine.close()

    def union(self,shapes):
        from regions import fuse, heal, clean_solids, write_step, read_step, entities, TopAbs_SOLID, BRepCheck_Analyzer
        try:
            result=clean_solids(fuse(shapes))
            if not BRepCheck_Analyzer(result).IsValid():result=clean_solids(heal(result))
            if not BRepCheck_Analyzer(result).IsValid():raise ValueError('invalid local union')
            return result
        except Exception as first:
            try:return self._union_exact(shapes,first)
            except Exception as second:return self._union_stepwise(shapes,second)

    def _union_stepwise(self,shapes,reason):
        """Join what joins; keep a solid that will not join as its own body, never drop it."""
        from regions import fuse, heal, clean_solids, entities, TopAbs_SOLID, BRepCheck_Analyzer, volume
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Compound
        kept=[]
        for shape in shapes:
            for solid in entities(shape,TopAbs_SOLID):
                if abs(volume(solid))<1e-7:continue
                if not BRepCheck_Analyzer(solid).IsValid():
                    try:solid=heal(solid)
                    except Exception:pass
                for index,other in enumerate(kept):
                    try:
                        joined=clean_solids(fuse([other,solid]))
                        ok=BRepCheck_Analyzer(joined).IsValid() and len(list(entities(joined,TopAbs_SOLID)))==1 and volume(joined)>=max(volume(other),volume(solid))-1e-6
                    except Exception:ok=False
                    if ok:kept[index]=joined;break
                else:kept.append(solid)
        compound=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(compound)
        for solid in kept:builder.Add(compound,solid)
        self.notes.append(f'A trapped region would not join into one solid ({str(reason)[:120]}); kept as {len(kept)} separate solids.')
        return compound

    def _union_exact(self,shapes,first):
        from regions import clean_solids, write_step, read_step, entities, TopAbs_SOLID, BRepCheck_Analyzer
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Compound
        compound=TopoDS_Compound();builder=BRep_Builder();builder.MakeCompound(compound)
        for shape in shapes:
            for solid in entities(shape,TopAbs_SOLID):builder.Add(compound,solid)
        self.serial+=1;source=self.folder/f'union-{self.serial}.step';target=self.folder/f'union-{self.serial}-result.step'
        write_step(compound,source)
        if self.engine is None:self.engine=Cutter()
        names=self.engine.insert(source)
        if len(names)<2:return read_step(source)
        reply=self.engine.must('solid.combine',{'target':names[0],'tools':names[1:],'operation':'join','keep_tools':False})
        result_names=set(names+reply['changed_bodies']+reply['created_bodies'])-set(reply['removed_bodies'])
        self.engine.must('file.export',{'path':str(target.resolve()),'format':'step','bodies':sorted(result_names),'writer':'solidcraft'})
        result=clean_solids(read_step(target))
        if not BRepCheck_Analyzer(result).IsValid():raise ValueError('alternate union returned invalid topology')
        self.notes.append(f'Local union failed in OCP ({str(first)[:120]}); the alternate exact cutter succeeded.')
        return result

    def apply(self, left, right, operation='cut', fuzzy=1e-5):
        from regions import ocp_cut, common, clean_solids, write_step, read_step, BRepCheck_Analyzer, bbox, volume
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Compound
        def empty():
            result=TopoDS_Compound();BRep_Builder().MakeCompound(result);return result
        if abs(volume(left))<1e-9:return empty()
        if abs(volume(right))<1e-9:return left if operation=='cut' else empty()
        bounds_left,bounds_right=bbox(left),bbox(right)
        import numpy as np
        if np.any(np.minimum(bounds_left[1],bounds_right[1])-np.maximum(bounds_left[0],bounds_right[0])<=1e-9):
            return left if operation=='cut' else empty()
        try:
            result=ocp_cut(left,right,fuzzy=fuzzy) if operation=='cut' else common(left,right)
            result=clean_solids(result)
            if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
                raise ValueError('invalid solid topology')
            return result
        except Exception as first:
            if operation=='intersect':
                try:
                    # The exact set identity avoids a fragile coincident COMMON
                    # while keeping the same surfaces and modelling tolerance.
                    result=ocp_cut(left,ocp_cut(left,right,fuzzy=fuzzy),fuzzy=fuzzy)
                    if BRepCheck_Analyzer(result).IsValid():
                        self.notes.append('A coincident intersection used the equivalent exact difference of differences.')
                        return result
                except Exception:
                    pass
            self.serial+=1
            prefix=self.folder/f'boolean-{self.serial}'
            a=prefix.with_suffix('.left.step');b=prefix.with_suffix('.right.step');out=prefix.with_suffix('.result.step')
            try:
                write_step(left,a);write_step(right,b)
                if self.engine is None:self.engine=Cutter()
                tools=self.engine.insert(b)
                present=self.engine.combine(a,tools,out,operation)
                if present:result=clean_solids(read_step(out))
                else:
                    from OCP.BRep import BRep_Builder
                    from OCP.TopoDS import TopoDS_Compound
                    result=TopoDS_Compound();BRep_Builder().MakeCompound(result)
                if not BRepCheck_Analyzer(result).IsValid():raise ValueError('alternate cutter returned invalid topology')
                self.notes.append(f'{operation}: OCP failed ({str(first)[:120]}); the alternate exact cutter succeeded.')
                return result
            except Exception as second:
                raise ValueError(f'{operation} failed in both cutters: {first}; {second}') from second


if __name__=='__main__':
    c=Cutter()
    try:
        for command in ('file.new','file.insert_step','solid.box','solid.combine','file.export','inspect.measure'):
            description=c.describe(command)
            print(command,json.dumps(description),flush=True)
        folder=Path('measure/round2')
        folder.mkdir(exist_ok=True,parents=True)
        (folder/'cutter-command-descriptions.json').write_text(json.dumps(c.descriptions,indent=2))
    finally:
        c.close()
