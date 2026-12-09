import test from 'node:test'
import assert from 'node:assert/strict'
import {referenceFocusPoint,centeredRange,focusedCamera} from '../src/utils/trajectoryFocus.js'
import {sectionAzimuth} from '../src/utils/trajectoryCamera.js'

test('focus uses measured endpoint before future predictions and supports a design-only reference',()=>{
 const measured={north:10,east:20,tvd:30},design={north:100,east:200,tvd:300}
 assert.equal(referenceFocusPoint([{kind:'NEIGHBOR',points:[design]},{kind:'PREDICTED',points:[design]},{kind:'ACTUAL',points:[measured]}]),measured)
 assert.equal(referenceFocusPoint([{kind:'DESIGN',points:[measured,design]}]),design)
 assert.equal(referenceFocusPoint([{kind:'NEIGHBOR',points:[design]}]),null)
})
test('focus centers reversed and regular ranges without changing their span',()=>{
 assert.deepEqual(centeredRange([300,100],800),[900,700])
 assert.deepEqual(centeredRange([-20,20],30),[10,50])
})
test('3D focus retains eye-center vector, up, azimuth and projection with reversed depth',()=>{
 const camera={eye:{x:1,y:-2,z:3},center:{x:.2,y:.1,z:-.2},up:{x:0,y:0,z:1},projection:{type:'perspective'}}
 const scene={xaxis:{range:[-100,100]},yaxis:{range:[-200,200]},zaxis:{range:[1000,0]},aspectratio:{x:1,y:2,z:3}}
 const next=focusedCamera(camera,scene,{x:20,y:80,z:800})
 for(const [axis,value] of Object.entries({x:.1,y:.4,z:-.9}))assert(Math.abs(next.center[axis]-value)<1e-12)
 for(const a of ['x','y','z'])assert(Math.abs((next.eye[a]-next.center[a])-(camera.eye[a]-camera.center[a]))<1e-12)
 assert(Math.abs(sectionAzimuth(next)-sectionAzimuth(camera))<1e-12)
 assert.deepEqual(next.up,camera.up);assert.deepEqual(next.projection,camera.projection)
 assert.equal(camera.center.x,.2)
})

const {surfacePlanningDefaults}=await import('../src/utils/surfacePlanning.js')
test('surface defaults use straight approaches for round targets and arcs for a box, with editable choices',()=>{
 assert.deepEqual(surfacePlanningDefaults({},'SPHERE'),{mode:'straight-arc',count:3})
 assert.deepEqual(surfacePlanningDefaults({},'BOX'),{mode:'straight-arc',count:4})
 assert.deepEqual(surfacePlanningDefaults({segmentCount:5},'CIRCLE'),{mode:'straight-arc',count:5})
 assert.deepEqual(surfacePlanningDefaults({segmentCount:3,boxFirstTargetLastSegment:'straight'},'BOX'),{mode:'straight-arc',count:3})
 assert.deepEqual(surfacePlanningDefaults({trajectoryMode:'arc-straight',segmentCount:3,followTargetType:false},'SPHERE'),{mode:'arc-straight',count:3})
})
