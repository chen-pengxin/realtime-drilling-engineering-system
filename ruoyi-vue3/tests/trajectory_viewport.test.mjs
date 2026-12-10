import {test} from 'node:test'
import assert from 'node:assert/strict'
import {viewportFromProjection,projectionViewport,viewportFromCamera} from '../src/utils/trajectoryViewport.js'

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
 assert.ok(Math.abs(p.center[0]-90)<1e-9)
 assert.ok(Math.abs(p.center[1]-30)<1e-9)
 assert.equal(p.center[2],330)
})
test('3D camera zoom and pan map to a world viewport including reversed depth',()=>{
 const ranges=[[0,100],[0,100],[100,0]]
 assert.deepEqual(viewportFromCamera({eye:{x:2,y:2,z:1.2},center:{x:.2,y:-.4,z:.1}},ranges),{center:[60,30,45],span:100})
 assert.equal(viewportFromCamera({eye:{x:1,y:1,z:.6}},ranges).span,50)
})
test('linked ranges preserve equal physical scale in narrow and wide projections',()=>{
 for(const size of [{w:100,h:500},{w:500,h:100}]){
  const v={center:[50,60,100],span:200}
  const ranges=projectionViewport('vertical',v,0,size)
  assert.equal(Math.abs(ranges.x[1]-ranges.x[0])/size.w,Math.abs(ranges.y[1]-ranges.y[0])/size.h)
  assert.deepEqual(viewportFromProjection('vertical',ranges.x,ranges.y,0,v),v)
 }
})
