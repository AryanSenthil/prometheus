'use strict';
// Shared by the browser and the executable 366-face picking check.
function pickFace(mesh, faceIds, origin, direction, section=null) {
  let best=Infinity, hit=null;
  for(let t=0;t<faceIds.length;t++) {
    const k=t*18, ax=mesh[k],ay=mesh[k+1],az=mesh[k+2];
    const ux=mesh[k+6]-ax,uy=mesh[k+7]-ay,uz=mesh[k+8]-az;
    const vx=mesh[k+12]-ax,vy=mesh[k+13]-ay,vz=mesh[k+14]-az;
    const px=direction[1]*vz-direction[2]*vy,py=direction[2]*vx-direction[0]*vz,pz=direction[0]*vy-direction[1]*vx;
    const det=ux*px+uy*py+uz*pz;if(Math.abs(det)<1e-14)continue;
    const tx=origin[0]-ax,ty=origin[1]-ay,tz=origin[2]-az;
    const u=(tx*px+ty*py+tz*pz)/det;if(u< -1e-8||u>1+1e-8)continue;
    const qx=ty*uz-tz*uy,qy=tz*ux-tx*uz,qz=tx*uy-ty*ux;
    const v=(direction[0]*qx+direction[1]*qy+direction[2]*qz)/det;
    if(v< -1e-8||u+v>1+1e-8)continue;
    const distance=(vx*qx+vy*qy+vz*qz)/det;
    if(distance<0||distance>=best)continue;
    const point=origin.map((x,i)=>x+direction[i]*distance);
    if(section&&section.on&&point.reduce((s,x,i)=>s+x*section.normal[i],0)>section.offset)continue;
    best=distance;hit={index:faceIds[t],point,triangle:t,distance};
  }
  return hit;
}
if(typeof module!=='undefined')module.exports={pickFace};
