import {test} from 'node:test'
import assert from 'node:assert/strict'
import {viewportFromProjection,projectionViewport,viewportFromCamera,cameraFromViewport,sceneViewportRanges} from '../src/utils/trajectoryViewport.js'

const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} != ${b}`)
const sameViewport=(a,b)=>{a.center.forEach((v,i)=>close(v,b.center[i]));close(a.span,b.span)}

test('map pan/zoom preserves depth and section pan preserves cross-section position',()=>{
 const map=viewportFromProjection('horizontal',[20,40],[80,100],0,{center:[10,10,300]})
 assert.deepEqual(map,{center:[90,30,300],span:20})
 const section=viewportFromProjection('vertical',[80,100],[340,320],0,map)
 assert.deepEqual(section,{center:[90,30,330],span:20})
 assert.deepEqual(projectionViewport('horizontal',section,0),{x:[20,40],y:[80,100]})
 assert.deepEqual(projectionViewport('vertical',section,0),{x:[80,100],y:[340,320]})
})
test('rotating a section maintains its orthogonal world coordinate',()=>{
 const p=viewportFromProjection('vertical',[20,40],[340,320],90,{center:[90,30,300]})
 sameViewport(p,{center:[90,30,330],span:20})
})
test('unequal scene axes and reversed TVD use the actual scene aspect ratio',()=>{
 const ranges=[[-100,100],[-200,200],[1200,200]],aspect={x:.4,y:.8,z:2}
 const camera={eye:{x:2.2,y:1.6,z:1.3},center:{x:.2,y:-.4,z:.1}}
 const viewport=viewportFromCamera(camera,ranges,aspect)
 assert.deepEqual(viewport.center,[100,-200,650])
 close(viewport.span,500*2*Math.tan(Math.PI/8)*Math.hypot(2,2,1.2))
 // Translating eye and target equally is a pan, not a zoom.
 const panned={eye:{x:3.2,y:.6,z:1.8},center:{x:1.2,y:-1.4,z:.6}}
 close(viewportFromCamera(panned,ranges,aspect).span,viewport.span)
 const zoomed={...camera,eye:{x:1.2,y:.6,z:.7}}
 close(viewportFromCamera(zoomed,ranges,aspect).span,viewport.span/2)
})
test('rotation preserves world centre and zoom even after a camera pan',()=>{
 const ranges=[[-100,100],[-200,200],[1200,200]],aspect={x:.4,y:.8,z:2}
 const center={x:.3,y:-.2,z:.7},size={w:340,h:650}
 const expected=viewportFromCamera({center,eye:{x:2.3,y:-.2,z:1.7}},ranges,aspect,size)
 for(let angle=0;angle<Math.PI*2;angle+=.1){
  sameViewport(viewportFromCamera({center,eye:{x:center.x+2*Math.cos(angle),y:center.y+2*Math.sin(angle),z:1.7}},ranges,aspect,size),expected)
 }
})
test('narrow and wide projections fit the shared window at equal physical axis scale',()=>{
 for(const size of [{w:100,h:500},{w:500,h:100}])for(const view of ['vertical','horizontal']){
  const viewport={center:[50,60,100],span:200},azimuth=127
  const ranges=projectionViewport(view,viewport,azimuth,size)
  close(Math.abs(ranges.x[1]-ranges.x[0])/size.w,Math.abs(ranges.y[1]-ranges.y[0])/size.h)
  assert.ok(Math.abs(ranges.x[1]-ranges.x[0])>=200)
  assert.ok(Math.abs(ranges.y[1]-ranges.y[0])>=200)
  sameViewport(viewportFromProjection(view,ranges.x,ranges.y,azimuth,viewport,size),viewport)
 }
})
test('repeated 2D/3D handoffs retain the world window, rotation and source axis ranges',()=>{
 const ranges=[[-100,100],[-200,200],[1200,200]],aspect={x:.4,y:.8,z:2}
 const before=JSON.stringify(ranges),size={w:360,h:720},mapSize={w:280,h:150}
 const original={eye:{x:2.2,y:1.6,z:1.3},center:{x:.2,y:-.4,z:.1},up:{x:0,y:0,z:1},projection:{type:'perspective'}}
 let camera=original
 const target={center:[-130,70,690],span:80}
 for(let i=0;i<100;i++){
  camera=cameraFromViewport(target,camera,ranges,aspect,size)
  const actual=viewportFromCamera(camera,ranges,aspect,size)
  sameViewport(actual,target)
  const map=projectionViewport('horizontal',actual,0,mapSize)
  sameViewport(viewportFromProjection('horizontal',map.x,map.y,0,actual,mapSize),target)
  close((camera.eye.x-camera.center.x)/(camera.eye.y-camera.center.y),1)
  assert.deepEqual(camera.up,original.up)
  assert.deepEqual(camera.projection,original.projection)
 }
 assert.equal(JSON.stringify(ranges),before)
 assert.equal(original.center.x,.2)
})

test('camera-only Plotly relayout uses renderer bounds instead of normalized tick ranges',()=>{
 const scene={
  xaxis:{range:[-1,6]},yaxis:{range:[-1,4]},zaxis:{range:[-1,6],autorange:'reversed'},
  _scene:{dataScale:[.001,.002,.0005],glplot:{bounds:[[-.1,-.2,1.5],[1.1,1.2,-.1]]}}
 }
 assert.deepEqual(sceneViewportRanges(scene),[[-100,1100],[-100,600],[3000,-200]])
 delete scene._scene
 assert.deepEqual(sceneViewportRanges(scene),[[-1,6],[-1,4],[6,-1]])
})
