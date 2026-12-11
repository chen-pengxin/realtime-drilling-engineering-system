const axes=['x','y','z']
const midpoint=range=>(range[0]+range[1])/2
const distance=camera=>Math.hypot(...axes.map(axis=>camera.eye[axis]-(camera.center?.[axis]||0)))
const shortSide=size=>Math.max(1,Math.min(size.w,size.h))
const perspectiveScale=2*Math.tan(Math.PI/8) // Plotly's 45° vertical field of view.

// Canonical N/E/TVD metres. Span is the extent along the shorter screen side;
// longer sides show additional context without cropping the shared window.
export function viewportFromProjection(view,x,y,azimuth,previous={center:[0,0,0]},size={w:1,h:1}){
 const c=[...previous.center],a=azimuth*Math.PI/180
 if(view==='horizontal'){c[0]=midpoint(y);c[1]=midpoint(x)}
 else {const cross=-c[0]*Math.sin(a)+c[1]*Math.cos(a);c[0]=midpoint(x)*Math.cos(a)-cross*Math.sin(a);c[1]=midpoint(x)*Math.sin(a)+cross*Math.cos(a);c[2]=midpoint(y)}
 return {center:c,span:Math.max(Math.abs(x[1]-x[0])/size.w,Math.abs(y[1]-y[0])/size.h,1e-6)*shortSide(size)}
}
export function projectionViewport(view,viewport,azimuth,size={w:1,h:1}){
 const [n,e,d]=viewport.center,a=azimuth*Math.PI/180,s=viewport.span/(2*shortSide(size)),sx=s*size.w,sy=s*size.h
 const x=view==='horizontal'?e:n*Math.cos(a)+e*Math.sin(a),y=view==='horizontal'?n:d
 return {x:[x-sx,x+sx],y:view==='horizontal'?[y-sy,y+sy]:[y+sy,y-sy]}
}
export function sceneViewportRanges(scene){
 const rendered=scene._scene,bounds=rendered?.glplot?.bounds,scale=rendered?.dataScale
 // A camera-only relayout can temporarily replace fullLayout axis ranges
 // with normalized tick coordinates. Renderer bounds retain the real domain.
 if(bounds?.length===2&&scale?.every(v=>Number.isFinite(v)&&v!==0))return axes.map((_,i)=>[bounds[0][i]/scale[i],bounds[1][i]/scale[i]])
 return axes.map(name=>{
  const axis=scene[name+'axis'],range=[...axis.range].sort((a,b)=>a-b)
  // Plotly's 3D tick pass sorts axis.range in place. The input range and
  // autorange still carry its direction; TVD must remain positive down.
  const input=axis._input_range||axis.range
  return String(axis.autorange).includes('reversed')||input[0]>input[1]?range.reverse():range
 })
}
function cameraScale(ranges,aspect){
 // Plotly maps each axis to [-aspect/2,+aspect/2], including reversed TVD.
 // With aspectmode=data, these three world-to-scene scales are equal.
 return Math.max(...ranges.map((range,i)=>Math.abs(range[1]-range[0])/(aspect[axes[i]]||1)),1e-6)
}
function cameraSpanFactor(camera,size){
 return (camera.projection?.type==='orthographic'?2:perspectiveScale)*Math.min(size.w/size.h,1)
}
export function viewportFromCamera(camera,ranges,aspect={x:1,y:1,z:1},size={w:1,h:1}){
 const scale=cameraScale(ranges,aspect)
 const center=ranges.map((range,i)=>midpoint(range)+(camera.center?.[axes[i]]||0)*(range[1]-range[0])/(aspect[axes[i]]||1))
 return {center,span:Math.max(1e-6,scale*distance(camera)*cameraSpanFactor(camera,size))}
}
export function cameraFromViewport(viewport,camera,ranges,aspect={x:1,y:1,z:1},size={w:1,h:1}){
 const next=JSON.parse(JSON.stringify(camera)),oldDistance=Math.max(distance(camera),1e-8)
 const newDistance=viewport.span/(cameraScale(ranges,aspect)*cameraSpanFactor(camera,size))
 next.center={};next.eye={}
 for(const [i,axis]of axes.entries()){
  const extent=ranges[i][1]-ranges[i][0]
  next.center[axis]=(viewport.center[i]-midpoint(ranges[i]))*(aspect[axis]||1)/extent
  next.eye[axis]=next.center[axis]+(camera.eye[axis]-(camera.center?.[axis]||0))*newDistance/oldDistance
 }
 return next
}
