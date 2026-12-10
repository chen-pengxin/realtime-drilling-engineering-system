// Coordinates are local N/E/TVD in canonical metres. A plan-view gesture
// preserves depth; a section gesture preserves the cross-section coordinate.
export function viewportFromProjection(view,x,y,azimuth,previous={center:[0,0,0]}){
 const c=[...previous.center],a=azimuth*Math.PI/180,m=r=>(r[0]+r[1])/2
 if(view==='horizontal'){c[0]=m(y);c[1]=m(x)}
 else {const cross=-c[0]*Math.sin(a)+c[1]*Math.cos(a);c[0]=m(x)*Math.cos(a)-cross*Math.sin(a);c[1]=m(x)*Math.sin(a)+cross*Math.cos(a);c[2]=m(y)}
 return {center:c,span:Math.max(Math.abs(x[1]-x[0]),Math.abs(y[1]-y[0]),1e-6)}
}
export function projectionViewport(view,viewport,azimuth,size={w:1,h:1}){
 const [n,e,d]=viewport.center,a=azimuth*Math.PI/180,s=viewport.span/(2*Math.max(size.w,size.h)),sx=s*size.w,sy=s*size.h
 const x=view==='horizontal'?e:n*Math.cos(a)+e*Math.sin(a),y=view==='horizontal'?n:d
 return {x:[x-sx,x+sx],y:view==='horizontal'?[y-sy,y+sy]:[y+sy,y-sy]}
}
export function viewportFromCamera(camera,ranges){
 const spans=ranges.map(r=>Math.abs(r[1]-r[0])),scale=Math.max(...spans,1e-6)/2
 const center=ranges.map((r,i)=>(r[0]+r[1])/2+(camera.center?.[['x','y','z'][i]]||0)*scale*(i===2?-1:1))
 const eye=camera.eye||{x:2,y:2,z:1.2},distance=Math.hypot(eye.x,eye.y,eye.z)
 return {center,span:scale*2*Math.max(.02,distance/Math.hypot(2,2,1.2))}
}
