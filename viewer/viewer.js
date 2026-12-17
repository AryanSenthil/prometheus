'use strict';
// Original WebGL2 renderer. All GPU storage and frame scratch arrays are reused.
const $ = id => document.getElementById(id);
const canvas = $('scene');
const status = $('status');
const gl = canvas.getContext('webgl2', {alpha:false, antialias:false, preserveDrawingBuffer:true});
const theme = getComputedStyle(document.documentElement);
// A freed undercut fills its seat and would hide the yellow selected face under it.
function holds(u,face){return [0,1,2].every(k=>face.low[k]>u.bounds[0][k]-1&&face.high[k]<u.bounds[1][k]+1);}
function extent(d){const low=[1/0,1/0,1/0],high=[-1/0,-1/0,-1/0];for(let i=0;i<d.length;i+=6)for(let k=0;k<3;k++){low[k]=Math.min(low[k],d[i+k]);high[k]=Math.max(high[k],d[i+k]);}return {low,high};}

function color(token) {
  const s=theme.getPropertyValue(token).trim();
  return new Float32Array([parseInt(s.slice(1,3),16)/255,parseInt(s.slice(3,5),16)/255,parseInt(s.slice(5,7),16)/255]);
}
const colors={core:color('--core'),cavity:color('--cavity'),slider:color('--slider'),lifter:color('--lifter'),
  selected:color('--selected-face'),matching:color('--matching-face'),
  part:new Float32Array([.88,.65,.42]),undercut:color('--red'),edge:new Float32Array([.24,.17,.11]),grid:new Float32Array([.19,.24,.29])};
const background=color('--bg');
let state=null, scene=null, loadVersion=0, loadedRevision=-1, animationEpoch=0, viewKey='', loading=Promise.resolve();
let errorMessage='', frameCount=0, frameTotal=0, lastFrame=0;
const zero=new Float32Array(3), eye=new Float32Array(3), right=new Float32Array(3), up=new Float32Array(3), back=new Float32Array(3);
const matrix=new Float32Array(16), sectionPlane=new Float32Array(4), pickColor=new Float32Array(3);
const camera={target:new Float64Array([0,0,0]),yaw:-.85,pitch:.57,scale:90,distance:400,autoFit:false};
const motion={tx:0,ty:0,tz:0,rx:0,ry:0,rz:0,stamp:0};
const stats={triangles:0,frames:0,meanFrameMs:0,peelLayers:12,renderer:'WebGL2 depth peeling',ready:false};
window.viewerStats=stats;
function fail(message) {errorMessage=message;status.textContent=message;status.classList.add('error');}
function clearError() {errorMessage='';status.classList.remove('error');}
async function command(path, body={}) {
  try {
    const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok) throw new Error(result.error);
    return result;
  } catch(error) {fail(error.message);throw error;}
}
function send(path,body) {command(path,body).catch(()=>{});}
function shader(type,source) {
  const item=gl.createShader(type);gl.shaderSource(item,source);gl.compileShader(item);
  if(!gl.getShaderParameter(item,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(item));
  return item;
}
function program(vertex,fragment,names) {
  const vs=shader(gl.VERTEX_SHADER,vertex),fs=shader(gl.FRAGMENT_SHADER,fragment),p=gl.createProgram();
  gl.attachShader(p,vs);gl.attachShader(p,fs);gl.linkProgram(p);gl.deleteShader(vs);gl.deleteShader(fs);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const result={p};for(const name of names) result[name]=gl.getUniformLocation(p,name);return result;
}
const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 position; layout(location=1) in vec3 normal;
uniform mat4 vp; uniform vec3 shift;
out vec3 world; out vec3 norm;
void main(){ world=position+shift; norm=normal; gl_Position=vp*vec4(world,1.); }
`;
const fragment=`#version 300 es
precision highp float;
in vec3 world; in vec3 norm; out vec4 result;
uniform vec3 tint,eye; uniform float opacity; uniform int mode,selected;
uniform vec4 section; uniform bool cutting,first;
uniform sampler2D previousDepth,opaqueDepth;
void main(){
 if(cutting && dot(section.xyz,world)>section.w) discard;
 if(mode==2){result=vec4(tint,1.);return;}
 vec3 n=normalize(norm); if(!gl_FrontFacing)n=-n;
 float lighting=.58+.32*max(dot(n,normalize(vec3(-.3,-.5,1.))),0.)+.10*abs(n.z);
 if(mode==0){result=vec4(tint*lighting,1.);return;}
 ivec2 pixel=ivec2(gl_FragCoord.xy);
 float z=gl_FragCoord.z;
 if(z>=texelFetch(opaqueDepth,pixel,0).r-0.0000001)discard;
 if(!first && z<=texelFetch(previousDepth,pixel,0).r+0.0000001)discard;
 float fresnel=pow(1.-abs(dot(n,normalize(eye-world))),3.);
 float alpha=opacity*(.50+.48*fresnel);
 // Glass has a uniform tint: flat STL facets must not appear as dark triangles.
 vec3 rgb=tint+fresnel*.12;
 if(selected==1){rgb=mix(rgb,vec3(.92,.96,1.),.28);alpha=min(.8,alpha+.07);}
 result=vec4(rgb,alpha);
}`;
const fullscreen=`#version 300 es
precision highp float;
out vec2 uv;
void main(){vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}
`;
const composite=`#version 300 es
precision highp float;
in vec2 uv;out vec4 result;uniform sampler2D image,base;uniform int finalPass;
void main(){vec4 c=texture(image,uv);if(finalPass==1)result=vec4(c.rgb+texture(base,uv).rgb*c.a,1.);else result=vec4(c.rgb*c.a,c.a);}
`;
let meshProgram,screenProgram,fullVAO,opaque,peels,accum,pickTarget,width=0,height=0;
function target(depth) {
  const fbo=gl.createFramebuffer(),texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
  gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,texture,0);
  let depthTexture=null;
  if(depth){depthTexture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,depthTexture);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,width,height,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,depthTexture,0);
  }
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw new Error('The GPU cannot create the render targets.');
  return {fbo,texture,depth:depthTexture};
}
function destroyTarget(t){if(!t)return;gl.deleteFramebuffer(t.fbo);gl.deleteTexture(t.texture);if(t.depth)gl.deleteTexture(t.depth);}
function resize(){
  const ratio=Math.min(window.devicePixelRatio||1,1.5),w=Math.max(1,Math.round(canvas.clientWidth*ratio)),h=Math.max(1,Math.round(canvas.clientHeight*ratio));
  if(w===width&&h===height)return;
  width=w;height=h;canvas.width=w;canvas.height=h;
  destroyTarget(opaque);destroyTarget(accum);destroyTarget(pickTarget);
  if(peels){destroyTarget(peels[0]);destroyTarget(peels[1]);}
  opaque=target(true);peels=[target(true),target(true)];accum=target(false);pickTarget=target(true);
}
function geometry(data,primitive=gl.TRIANGLES){
  const vao=gl.createVertexArray(),buffer=gl.createBuffer();gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,0);
  gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,3,gl.FLOAT,false,24,12);gl.bindVertexArray(null);
  return {vao,buffer,count:data.length/6,primitive,shift:new Float32Array(3)};
}
function dispose(g){gl.deleteVertexArray(g.vao);gl.deleteBuffer(g.buffer);}
function disposeScene(s){if(!s)return;dispose(s.part);dispose(s.edges);dispose(s.grid);if(s.selection)dispose(s.selection);if(s.clicked)dispose(s.clicked);
  for(const p of s.pieces){dispose(p);if(p.outline)dispose(p.outline);for(const a of p.arrows)dispose(a);}for(const u of s.undercuts)dispose(u);}
function lines(points){const data=new Float32Array(points.length*6);let k=0;for(const p of points){data[k++]=p[0];data[k++]=p[1];data[k++]=p[2];data[k++]=0;data[k++]=0;data[k++]=1;}return geometry(data,gl.LINES);}
async function asset(dir,file){const r=await fetch('/asset?path='+encodeURIComponent(dir+'/'+file));if(!r.ok)throw new Error('Cannot read '+file);return r;}
async function readMesh(dir,item){
  const response=await asset(dir,item.file),buffer=await response.arrayBuffer(),view=new DataView(buffer);
  if(buffer.byteLength<84)throw new Error('STL header is incomplete: '+item.file);
  const count=view.getUint32(80,true);
  if(count>4000000||84+count*50!==buffer.byteLength)throw new Error('Expected a bounded binary STL: '+item.file);
  const data=new Float32Array(count*18),low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];let dst=0;
  for(let i=0;i<count;i++){
    let at=84+i*50;const nx=view.getFloat32(at,true),ny=view.getFloat32(at+4,true),nz=view.getFloat32(at+8,true);at+=12;
    for(let v=0;v<3;v++){
      for(let axis=0;axis<3;axis++){const n=view.getFloat32(at,true);at+=4;if(!Number.isFinite(n))throw new Error('STL has a non-finite vertex');data[dst++]=n;low[axis]=Math.min(low[axis],n);high[axis]=Math.max(high[axis],n);}
      if(!Number.isFinite(nx+ny+nz))throw new Error('STL has a non-finite normal');
      data[dst++]=nx;data[dst++]=ny;data[dst++]=nz;
    }
  }
  const mesh=geometry(data);mesh.data=data;mesh.bounds=[low,high];mesh.info=item;mesh.center=new Float32Array([(low[0]+high[0])/2,(low[1]+high[1])/2,(low[2]+high[2])/2]);return mesh;
}
function outline(mesh){
  const edges=new Map(),a=mesh.data;
  for(let i=0;i<a.length;i+=18)for(let j=0;j<3;j++){
    const p=Array.from(a.slice(i+j*6,i+j*6+3)),q=Array.from(a.slice(i+((j+1)%3)*6,i+((j+1)%3)*6+3));
    const pk=p.map(x=>x.toFixed(4)).join(','),qk=q.map(x=>x.toFixed(4)).join(','),key=pk<qk?pk+'|'+qk:qk+'|'+pk;
    const n=[a[i+3],a[i+4],a[i+5]],old=edges.get(key);
    if(old){old.count++;if(old.n.reduce((s,x,k)=>s+x*n[k],0)<.70)old.sharp=true;}
    else edges.set(key,{p,q,n,count:1,sharp:false});
  }
  const points=[];for(const e of edges.values())if(e.count===1||e.sharp)points.push(e.p,e.q);
  return lines(points);
}
function arrow(mesh,move,size){
  const d=move.dir,c=mesh.center,base=[c[0],c[1],mesh.bounds[1][2]+size*.05];
  // Place each arrow outside its piece rather than buried in the glass.
  for(let i=0;i<3;i++)base[i]+=d[i]*((mesh.bounds[1][i]-mesh.bounds[0][i])/2+size*.04);
  const end=base.map((v,i)=>v+d[i]*size*.22),a=Math.abs(d[2])<.9?[0,0,1]:[1,0,0];
  const cross=[d[1]*a[2]-d[2]*a[1],d[2]*a[0]-d[0]*a[2],d[0]*a[1]-d[1]*a[0]],len=Math.hypot(...cross);
  const left=end.map((v,i)=>v-d[i]*size*.05+cross[i]/len*size*.025),r=end.map((v,i)=>v-d[i]*size*.05-cross[i]/len*size*.025);
  // Solid narrow prisms remain readable where WebGL line widths are fixed at 1 px.
  const data=[];
  for(const [a,b] of [[base,end],[end,left],[end,r]]){
    const d=b.map((x,i)=>x-a[i]),len=Math.hypot(...d),unit=d.map(x=>x/len),ref=Math.abs(unit[2])<.9?[0,0,1]:[1,0,0];
    let u=[unit[1]*ref[2]-unit[2]*ref[1],unit[2]*ref[0]-unit[0]*ref[2],unit[0]*ref[1]-unit[1]*ref[0]];
    const ul=Math.hypot(...u);u=u.map(x=>x/ul*size*.0025);
    const v=[unit[1]*u[2]-unit[2]*u[1],unit[2]*u[0]-unit[0]*u[2],unit[0]*u[1]-unit[1]*u[0]];
    const points=[];for(const p of [a,b])for(const [su,sv] of [[1,1],[-1,1],[-1,-1],[1,-1]])points.push(p.map((x,i)=>x+su*u[i]+sv*v[i]));
    for(let j=0;j<4;j++){const k=(j+1)%4;for(const ix of [j,k,j+4,k,k+4,j+4])data.push(...points[ix],0,0,1);}
  }
  const g=geometry(new Float32Array(data)),lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
  for(let i=0;i<data.length;i+=6)for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],data[i+j]);hi[j]=Math.max(hi[j],data[i+j]);}
  g.bounds=[lo,hi];return g;
}
async function load(next,version){
  stats.ready=false;clearError();status.textContent='Loading the mold.';
  const s={dir:next.dir,model:next.model,pieces:[],undercuts:[]};
  try{
    s.part=await readMesh(next.dir,{...next.model.part,file:next.model.picking?.mesh||next.model.part.file});
    if(next.model.picking){s.faceMap=await (await asset(next.dir,'face-map.json')).json();
      if(s.faceMap.triangle_faces.length!==s.part.count/3)throw new Error('Face map does not match the part mesh');}
    for(const p of next.model.pieces)s.pieces.push(await readMesh(next.dir,p));
    for(const u of next.model.undercuts)s.undercuts.push(await readMesh(next.dir,u));
    const edges=await (await asset(next.dir,'edges.json')).json(),segments=[];
    for(const line of edges){for(let i=1;i<line.length;i++){
      if(line[i].length!==3||line[i-1].length!==3||!line[i].every(Number.isFinite)||!line[i-1].every(Number.isFinite))throw new Error('Invalid feature edge');
      segments.push(line[i-1],line[i]);}}
    s.edges=lines(segments);
    const b=next.model.part.bbox,size=Math.max(b[1][0]-b[0][0],b[1][1]-b[0][1],b[1][2]-b[0][2]);s.size=size;
    const grid=[],step=Math.pow(10,Math.floor(Math.log10(size/5))),extent=step*20,z=b[0][2]-size*.35;
    for(let i=-20;i<=20;i++){const x=i*step;grid.push([-extent,x,z],[extent,x,z],[x,-extent,z],[x,extent,z]);}
    s.grid=lines(grid);
    for(const p of s.pieces){p.outline=outline(p);p.arrows=[];for(const m of p.info.moves)p.arrows.push(arrow(p,m,size));}
    s.unresolved=next.model.undercuts.filter(u=>!u.resolved).length;
    if(version!==loadVersion){disposeScene(s);return;}
    disposeScene(scene);scene=s;stats.triangles=s.part.count/3;
    for(const p of s.pieces)stats.triangles+=p.count/3;
    for(const p of s.undercuts)stats.triangles+=p.count/3;
    rebuildChips();viewKey='';applyView(state.view);loadedRevision=state.revision;stats.ready=true;clearError();updateUI();
  }catch(error){
    if(s.part)dispose(s.part);if(s.edges)dispose(s.edges);if(s.grid)dispose(s.grid);
    for(const p of s.pieces){dispose(p);if(p.arrows)for(const a of p.arrows)dispose(a);}for(const u of s.undercuts)dispose(u);
    if(version===loadVersion)fail(error.message);
  }
}
function rebuildChips(){
  $('chips').replaceChildren();
  for(const p of scene.pieces){const button=document.createElement('button'),swatch=document.createElement('span');
    button.className='chip';button.dataset.role=p.info.role;button.title='Highlight '+(p.info.label||p.info.name);swatch.className='swatch';
    button.append(swatch,document.createTextNode(p.info.label||p.info.name));button.addEventListener('click',()=>send('/highlight',{piece:p.info.name}));
    $('chips').append(button);p.chip=button;
  }
}
function updateUI(){
  if(!state)return;
  const selected=state.selected;
  $('face-card').hidden=!selected;$('face-text').textContent=selected?.text||'';
  $('building').textContent=state.building?'Rebuilding the mold':(state.build_error||'');
  const selectionKey=JSON.stringify([selected?.face,selected?.matching_faces||[]]);
  if(scene&&scene.dir===state.dir&&scene.selectionKey!==selectionKey){
    scene.selectionKey=selectionKey;if(scene.selection)dispose(scene.selection);if(scene.clicked)dispose(scene.clicked);scene.selection=null;scene.clicked=null;
    if(selected&&scene.faceMap){const ids=new Set(selected.matching_faces),a=[],clicked=[];
      scene.faceMap.triangle_faces.forEach((id,t)=>{const target=id===selected.face?clicked:ids.has(id)?a:null;if(target)for(let j=0;j<18;j++)target.push(scene.part.data[t*18+j]);});
      scene.selection=geometry(new Float32Array(a));scene.clicked=geometry(new Float32Array(clicked));Object.assign(scene.clicked,extent(clicked));}
  }
  $('play').textContent=state.playing?'Pause':'Play';$('play').setAttribute('aria-label',state.playing?'Pause opening sequence':'Play opening sequence');
  $('time').value=state.t;$('opacity').value=1-state.opacity;$('section').setAttribute('aria-pressed',String(state.section.on));$('cut').hidden=!state.section.on;
  $('models').value=state.dir;
  if(scene&&scene.dir===state.dir){
    const b=scene.model.part.bbox,n=state.section.normal;let low=0,high=0,axis='';
    for(let i=0;i<3;i++){low+=Math.min(n[i]*b[0][i],n[i]*b[1][i]);high+=Math.max(n[i]*b[0][i],n[i]*b[1][i]);if(Math.abs(n[i])>.999999)axis='xyz'[i];}
    $('axis').value=axis;$('cut').value=(state.section.offset-low)/(high-low);
    for(const p of scene.pieces){p.chip.setAttribute('aria-pressed',String(state.visible[p.info.name]));p.chip.classList.toggle('selected',state.highlight===p.info.name);}
    if(!errorMessage)status.textContent=state.summary||(scene.unresolved?`${scene.unresolved} undercut${scene.unresolved===1?'':'s'} left.`:'No unresolved undercuts.');
  }
}
function basis(){
  const cy=Math.cos(camera.yaw),sy=Math.sin(camera.yaw),cp=Math.cos(camera.pitch),sp=Math.sin(camera.pitch);
  back[0]=cp*cy;back[1]=cp*sy;back[2]=sp;
  right[0]=-sy;right[1]=cy;right[2]=0;
  up[0]=-sp*cy;up[1]=-sp*sy;up[2]=cp;
  for(let i=0;i<3;i++)eye[i]=camera.target[i]+back[i]*camera.distance;
}
function cameraMatrix(){
  basis();const sx=1/(camera.scale*width/height),sy=1/camera.scale,sz=-1/(Math.max(camera.distance,scene?scene.size*6:100)*2);
  matrix[0]=right[0]*sx;matrix[4]=right[1]*sx;matrix[8]=right[2]*sx;
  matrix[1]=up[0]*sy;matrix[5]=up[1]*sy;matrix[9]=up[2]*sy;
  matrix[2]=back[0]*sz;matrix[6]=back[1]*sz;matrix[10]=back[2]*sz;
  matrix[3]=matrix[7]=matrix[11]=0;matrix[15]=1;
  matrix[12]=-(right[0]*camera.target[0]+right[1]*camera.target[1]+right[2]*camera.target[2])*sx;
  matrix[13]=-(up[0]*camera.target[0]+up[1]*camera.target[1]+up[2]*camera.target[2])*sy;
  matrix[14]=-(back[0]*camera.target[0]+back[1]*camera.target[1]+back[2]*camera.target[2])*sz;
}
function opening(now){return state.playing?(state.t+(now-animationEpoch)/8000)%1:state.t;}
function offsets(t){
  for(let i=0;i<scene.pieces.length;i++){const p=scene.pieces[i];p.shift.fill(0);
    for(let j=0;j<p.info.moves.length;j++){const m=p.info.moves[j],k=Math.max(0,Math.min(1,(t-m.start)/(m.end-m.start)))*m.mm;
      p.shift[0]+=m.dir[0]*k;p.shift[1]+=m.dir[1]*k;p.shift[2]+=m.dir[2]*k;}}
}
function fit(allMotion=false){
  if(!scene)return;offsets(opening(performance.now()));basis();
  const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
  const meshes=[scene.part,...scene.pieces.filter(p=>state.visible[p.info.name]),...scene.undercuts];
  for(const p of scene.pieces)if(state.visible[p.info.name])for(const a of p.arrows||[])meshes.push({bounds:a.bounds,shift:p.shift});
  for(const p of meshes)for(let i=0;i<3;i++){low[i]=Math.min(low[i],p.bounds[0][i]+p.shift[i]);high[i]=Math.max(high[i],p.bounds[1][i]+p.shift[i]);}
  if(allMotion)for(const p of scene.pieces){const shift=[0,0,0];
    for(const m of p.info.moves){for(let i=0;i<3;i++){shift[i]+=m.dir[i]*m.mm;low[i]=Math.min(low[i],p.bounds[0][i]+shift[i]);high[i]=Math.max(high[i],p.bounds[1][i]+shift[i]);}}}
  for(let i=0;i<3;i++)camera.target[i]=(low[i]+high[i])/2;
  const projectedLow=[Infinity,Infinity,Infinity],projectedHigh=[-Infinity,-Infinity,-Infinity];
  // Fit actual piece/arrow boxes, not the empty corners of one combined box.
  const fitMeshes=allMotion?[{bounds:[low,high],shift:zero}]:meshes;
  for(const p of fitMeshes)for(let mask=0;mask<8;mask++){
    const point=[0,1,2].map(i=>p.bounds[(mask>>i)&1][i]+p.shift[i]-camera.target[i]);
    for(const [i,axis] of [right,up,back].entries()){const n=point.reduce((s,x,j)=>s+x*axis[j],0);projectedLow[i]=Math.min(projectedLow[i],n);projectedHigh[i]=Math.max(projectedHigh[i],n);}}
  for(let i=0;i<3;i++)camera.target[i]+=right[i]*(projectedLow[0]+projectedHigh[0])/2+up[i]*(projectedLow[1]+projectedHigh[1])/2;
  const rx=(projectedHigh[0]-projectedLow[0])/2,ry=(projectedHigh[1]-projectedLow[1])/2,rz=(projectedHigh[2]-projectedLow[2])/2;
  camera.scale=Math.max(ry,rx/(canvas.clientWidth/canvas.clientHeight),1)*1.18;camera.distance=Math.max(100,rz*4,scene.size*6);
}
function applyView(view){
  const key=JSON.stringify(view);if(key===viewKey)return;viewKey=key;
  camera.autoFit=view.name==='home';
  if(view.name){
    if(view.name==='home'){const direction=scene?.model.home_direction||[0,1,.55];camera.yaw=Math.atan2(direction[1],direction[0])-25*Math.PI/180;camera.pitch=Math.atan2(direction[2],Math.hypot(direction[0],direction[1]));}
    if(view.name==='front'){camera.yaw=-Math.PI/2;camera.pitch=0;}
    if(view.name==='right'){camera.yaw=0;camera.pitch=0;}
    if(view.name==='top'){camera.yaw=-Math.PI/2;camera.pitch=Math.PI/2;}
    fit();$('views').value=view.name;
  }else{
    const x=view.eye[0]-view.target[0],y=view.eye[1]-view.target[1],z=view.eye[2]-view.target[2];
    camera.target.set(view.target);camera.yaw=Math.atan2(y,x);camera.pitch=Math.atan2(z,Math.hypot(x,y));camera.distance=Math.hypot(x,y,z);
    if(view.scale)camera.scale=view.scale;
  }
}
// Mouse, touch, WebHID and HTTP views all use this one Z-up camera and matrix path.
function navigate(orbitX,orbitY,panX,panY,zoom,cursorX=0,cursorY=0){
  camera.autoFit=false;
  $('views').value='';
  basis();camera.yaw+=orbitX;camera.pitch=Math.max(-Math.PI/2+.001,Math.min(Math.PI/2-.001,camera.pitch+orbitY));
  const before=camera.scale;camera.scale=Math.max(.001,Math.min(1e8,before*Math.exp(zoom)));
  const delta=before-camera.scale,aspect=canvas.clientWidth/canvas.clientHeight;
  for(let i=0;i<3;i++)camera.target[i]+=right[i]*(panX*before+cursorX*delta*aspect)+up[i]*(panY*before+cursorY*delta);
}
let cameraTimer=0;
function publishCamera(){clearTimeout(cameraTimer);cameraTimer=setTimeout(()=>{
  basis();const view={eye:Array.from(eye),target:Array.from(camera.target),scale:camera.scale};viewKey=JSON.stringify(view);send('/view',view);
},90);}
function uniforms(mode){
  const p=meshProgram;gl.useProgram(p.p);gl.uniformMatrix4fv(p.vp,false,matrix);gl.uniform3fv(p.eye,eye);gl.uniform1i(p.mode,mode);
  sectionPlane[0]=state.section.normal[0];sectionPlane[1]=state.section.normal[1];sectionPlane[2]=state.section.normal[2];sectionPlane[3]=state.section.offset;
  gl.uniform4fv(p.section,sectionPlane);gl.uniform1i(p.cutting,state.section.on?1:0);gl.uniform1i(p.selected,0);
}
function draw(mesh,tint,shift=mesh.shift){gl.uniform3fv(meshProgram.tint,tint);gl.uniform3fv(meshProgram.shift,shift);gl.bindVertexArray(mesh.vao);gl.drawArrays(mesh.primitive,0,mesh.count);}
function bindTexture(unit,texture){gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,texture);}
function screen(texture,base,final){gl.useProgram(screenProgram.p);gl.uniform1i(screenProgram.image,0);gl.uniform1i(screenProgram.base,1);gl.uniform1i(screenProgram.finalPass,final);bindTexture(0,texture);bindTexture(1,base);gl.bindVertexArray(fullVAO);gl.drawArrays(gl.TRIANGLES,0,3);}
function render(now){
  if(!gl||!meshProgram)return;resize();gl.viewport(0,0,width,height);
  if(!scene||!state){gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.clearColor(background[0],background[1],background[2],1);gl.clear(gl.COLOR_BUFFER_BIT);return;}
  const t=opening(now);if(camera.autoFit)fit();offsets(t);cameraMatrix();
  gl.bindFramebuffer(gl.FRAMEBUFFER,opaque.fbo);gl.clearColor(background[0],background[1],background[2],1);gl.clearDepth(1);
  bindTexture(0,null);bindTexture(1,null);
  gl.depthMask(true);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  uniforms(0);gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1);draw(scene.part,colors.part);gl.disable(gl.POLYGON_OFFSET_FILL);
  for(const u of scene.undercuts){if(u.info.resolved&&scene.clicked&&holds(u,scene.clicked))continue;const owner=scene.pieces.find(p=>p.info.name===(u.info.resolved_by||u.info.by));draw(u,u.info.resolved&&owner?colors[owner.info.role]:colors.undercut);}
  if(scene.selection){gl.uniform1i(meshProgram.mode,2);gl.depthFunc(gl.LEQUAL);gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(-2,-2);draw(scene.selection,colors.matching);if(scene.clicked)draw(scene.clicked,colors.selected);gl.disable(gl.POLYGON_OFFSET_FILL);gl.depthFunc(gl.LESS);}
  gl.uniform1i(meshProgram.mode,2);draw(scene.edges,colors.edge);
  for(const p of scene.pieces)if(state.visible[p.info.name]&&p.outline){
    const tint=colors[p.info.role];pickColor.set(tint.map((x,i)=>x*.3+background[i]*.7));draw(p.outline,pickColor,p.shift);}
  gl.uniform1i(meshProgram.cutting,0);draw(scene.grid,colors.grid);
  for(let i=0;i<scene.pieces.length;i++){
    const p=scene.pieces[i];if(!state.visible[p.info.name])continue;
    let active=0;for(let j=0;j<p.info.moves.length;j++)if(t>=p.info.moves[j].start)active=j;
    if(p.arrows.length)draw(p.arrows[active],colors[p.info.role],p.shift);
  }
  gl.bindFramebuffer(gl.FRAMEBUFFER,accum.fbo);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);
  // Peel front-to-back into an RGB accumulation / remaining-transmittance target.
  // No triangle sorting, CPU mesh work, buffer uploads or array allocation in this loop.
  for(let layer=0;layer<stats.peelLayers;layer++){
    const current=peels[layer&1],previous=peels[1-(layer&1)];
    gl.bindFramebuffer(gl.FRAMEBUFFER,current.fbo);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.disable(gl.BLEND);uniforms(1);
    gl.uniform1i(meshProgram.first,layer===0?1:0);gl.uniform1i(meshProgram.previousDepth,0);gl.uniform1i(meshProgram.opaqueDepth,1);
    gl.uniform1f(meshProgram.opacity,state.opacity*.6);bindTexture(0,previous.depth);bindTexture(1,opaque.depth);
    for(let i=0;i<scene.pieces.length;i++){
      const p=scene.pieces[i];if(!state.visible[p.info.name]||state.opacity===0)continue;
      gl.uniform1i(meshProgram.selected,state.highlight===p.info.name?1:0);draw(p,colors[p.info.role]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER,accum.fbo);gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.DST_ALPHA,gl.ONE,gl.ZERO,gl.ONE_MINUS_SRC_ALPHA);
    screen(current.texture,opaque.texture,0);gl.disable(gl.BLEND);
  }
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.disable(gl.DEPTH_TEST);screen(accum.texture,opaque.texture,1);
}
const pixel=new Uint8Array(4);
function pick(x,y){
  if(!scene||!state)return;cameraMatrix();offsets(opening(performance.now()));
  if(scene.faceMap){
    const rect=canvas.getBoundingClientRect(),nx=2*(x-rect.left)/rect.width-1,ny=1-2*(y-rect.top)/rect.height;
    const origin=Array.from(camera.target,(v,i)=>v+right[i]*nx*camera.scale*width/height+up[i]*ny*camera.scale+back[i]*camera.distance);
    const hit=pickFace(scene.part.data,scene.faceMap.triangle_faces,origin,Array.from(back,v=>-v),state.section);
    send('/face',hit?{index:hit.index,point:hit.point}:{index:null});return;
  }
  gl.bindFramebuffer(gl.FRAMEBUFFER,pickTarget.fbo);gl.viewport(0,0,width,height);gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);
  gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);uniforms(2);draw(scene.part,zero);
  for(let i=0;i<scene.undercuts.length;i++)draw(scene.undercuts[i],zero);
  for(let i=0;i<scene.pieces.length;i++){const p=scene.pieces[i];if(!state.visible[p.info.name])continue;const id=i+1;pickColor[0]=(id&255)/255;pickColor[1]=((id>>8)&255)/255;pickColor[2]=((id>>16)&255)/255;draw(p,pickColor);}
  gl.readPixels(Math.min(width-1,Math.max(0,Math.floor(x*width/canvas.clientWidth))),Math.min(height-1,Math.max(0,Math.floor((canvas.clientHeight-y)*height/canvas.clientHeight))),1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
  const id=pixel[0]+pixel[1]*256+pixel[2]*65536;
  if(id>0&&id<=scene.pieces.length)send('/highlight',{piece:scene.pieces[id-1].info.name});
  render(performance.now());
}
const pointers=new Map();let dragged=false,gestureStartX=0,gestureStartY=0;
canvas.addEventListener('contextmenu',e=>e.preventDefault());
canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY,button:e.button});gestureStartX=e.clientX;gestureStartY=e.clientY;dragged=pointers.size>1;});
canvas.addEventListener('pointermove',e=>{
  const p=pointers.get(e.pointerId);if(!p)return;const dx=e.clientX-p.x,dy=e.clientY-p.y;
  if(Math.hypot(e.clientX-gestureStartX,e.clientY-gestureStartY)>4)dragged=true;
  if(pointers.size===2){let other;for(const [id,value] of pointers)if(id!==e.pointerId)other=value;
    const before=Math.hypot(p.x-other.x,p.y-other.y),after=Math.hypot(e.clientX-other.x,e.clientY-other.y);
    navigate(0,0,-dx/canvas.clientHeight,dy/canvas.clientHeight,Math.log(Math.max(1,before)/Math.max(1,after)));
  }else if(p.button===1||p.button===2||e.shiftKey)navigate(0,0,-2*dx/canvas.clientHeight,2*dy/canvas.clientHeight,0);
  else navigate(-dx*.006,dy*.006,0,0,0);
  p.x=e.clientX;p.y=e.clientY;publishCamera();
});
canvas.addEventListener('pointerup',e=>{const p=pointers.get(e.pointerId);if(p&&!dragged&&p.button===0)pick(e.clientX,e.clientY);pointers.delete(e.pointerId);});
canvas.addEventListener('pointercancel',e=>pointers.delete(e.pointerId));
canvas.addEventListener('wheel',e=>{e.preventDefault();const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1);
  navigate(0,0,0,0,Math.max(-1,Math.min(1,delta*.001)),2*e.clientX/canvas.clientWidth-1,1-2*e.clientY/canvas.clientHeight);publishCamera();},{passive:false});
canvas.addEventListener('keydown',e=>{if(e.key==='f'||e.key==='Home'){e.preventDefault();send('/view',{name:e.key==='f'?'fit':'home'});}if(e.code==='Space'){e.preventDefault();send('/play',{on:!state.playing});}});
window.addEventListener?.('keydown',e=>{if(e.key==='Escape')send('/face',{index:null});});
// Coalesce slider requests; commands remain ordered and only the latest queued value is sent.
const pendingCommands=new Map();let sending=false;
async function flushCommands(){if(sending)return;sending=true;try{while(pendingCommands.size){const [path,value]=pendingCommands.entries().next().value;pendingCommands.delete(path);await command(path,value);}}catch(_){}finally{sending=false;}}
function coalesce(path,value){pendingCommands.set(path,value);flushCommands();}
$('play').onclick=()=>send('/play',{on:!state.playing});
$('time').oninput=e=>coalesce('/time',{t:Number(e.target.value)});
$('opacity').oninput=e=>coalesce('/opacity',{value:1-Number(e.target.value)});
$('section').onclick=()=>send('/section',{on:!state.section.on});
$('fit').onclick=()=>{viewKey='';send('/view',{name:'fit'});};
$('views').onchange=e=>{viewKey='';send('/view',{name:e.target.value});};
$('models').onchange=e=>send('/open',{dir:e.target.value});
function cutPosition(changeAxis=false){if(!scene)return;const b=scene.model.part.bbox,normal=state.section.normal.slice();
  if(changeAxis){normal.fill(0);normal[{x:0,y:1,z:2}[$('axis').value]]=1;}
  let low=0,high=0;for(let i=0;i<3;i++){low+=Math.min(normal[i]*b[0][i],normal[i]*b[1][i]);high+=Math.max(normal[i]*b[0][i],normal[i]*b[1][i]);}
  coalesce('/section',{on:true,normal,offset:low+Number($('cut').value)*(high-low)});}
$('axis').onchange=()=>cutPosition(true);$('cut').oninput=()=>cutPosition();
let hidDevice=null;
$('hid').onclick=async()=>{
  try{
    if(!navigator.hid)throw new Error('WebHID requires a supported Chromium browser.');
    const devices=await navigator.hid.requestDevice({filters:[{vendorId:0x046d},{vendorId:0x256f}]});if(!devices.length)return;
    hidDevice=devices[0];await hidDevice.open();
    hidDevice.addEventListener('inputreport',e=>{
      const d=e.data;motion.stamp=performance.now();
      if(e.reportId===1&&d.byteLength>=6){motion.tx=d.getInt16(0,true)/350;motion.ty=d.getInt16(2,true)/350;motion.tz=d.getInt16(4,true)/350;
        if(d.byteLength>=12){motion.rx=d.getInt16(6,true)/350;motion.ry=d.getInt16(8,true)/350;motion.rz=d.getInt16(10,true)/350;}}
      if(e.reportId===2&&d.byteLength>=6){motion.rx=d.getInt16(0,true)/350;motion.ry=d.getInt16(2,true)/350;motion.rz=d.getInt16(4,true)/350;}
    });
    $('hid').textContent='3D mouse connected';clearError();updateUI();
  }catch(error){fail(error.message);}
};
if(navigator.hid)navigator.hid.addEventListener('disconnect',e=>{if(e.device===hidDevice){hidDevice=null;motion.stamp=0;$('hid').textContent='Connect 3D mouse';}});
let wasHidMoving=false;
function frame(now){
  const dt=lastFrame?Math.min(.05,(now-lastFrame)/1000):.016;
  if(hidDevice&&now-motion.stamp<120){navigate(-(motion.rz*1.8+motion.ry)*dt,-motion.rx*dt*1.8,-motion.tx*dt,motion.tz*dt,motion.ty*dt);
    // Roll is constrained by the required Z-up camera; ry contributes to yaw.
    wasHidMoving=true;
  }else if(wasHidMoving){wasHidMoving=false;publishCamera();}
  render(now);
  if(state&&state.playing)$('time').valueAsNumber=opening(now);
  if(lastFrame){frameCount++;frameTotal+=now-lastFrame;if(frameCount===120){stats.meanFrameMs=frameTotal/frameCount;stats.frames+=frameCount;frameCount=0;frameTotal=0;}}
  lastFrame=now;requestAnimationFrame(frame);
}
async function capture(request){
  await loading;
  if(!stats.ready||loadedRevision<request.revision){await new Promise(resolve=>setTimeout(resolve,30));await loading;}
  if(!stats.ready)return;
  render(performance.now());
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  if(blob)await fetch('/capture/'+request.id,{method:'POST',body:blob});
}
async function start(){
  if(!gl){fail('WebGL2 is unavailable in this browser.');return;}
  try{
    meshProgram=program(vertex,fragment,['vp','shift','tint','eye','opacity','mode','selected','section','cutting','first','previousDepth','opaqueDepth']);
    screenProgram=program(fullscreen,composite,['image','base','finalPass']);fullVAO=gl.createVertexArray();resize();
    const models=await (await fetch('/models')).json();for(const name of models){const option=document.createElement('option');option.value=name;option.textContent=name;$('models').append(option);}
    const events=new EventSource('/events');
    events.addEventListener('state',e=>{
      const next=JSON.parse(e.data);if(state&&next.revision<state.revision)return;
      const changed=!state||state.open_revision!==next.open_revision;
      const viewChanged=!state||state.view_revision!==next.view_revision;state=next;animationEpoch=performance.now();
      if(next.model&&changed){const version=++loadVersion;loading=load(next,version);}
      else{if(viewChanged){viewKey='';applyView(next.view);}loadedRevision=next.revision;updateUI();}
      if(!next.model)status.textContent='Open a result folder with POST /open.';
    });
    events.addEventListener('screenshot',e=>capture(JSON.parse(e.data)).catch(error=>fail(error.message)));
    events.onerror=()=>fail('Connection lost; reconnecting to the local server.');
    events.onopen=()=>{clearError();updateUI();};
    requestAnimationFrame(frame);
  }catch(error){fail(error.message);}
}
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();stats.ready=false;fail('The GPU context was lost. Reload the page to restore it.');});
start();
