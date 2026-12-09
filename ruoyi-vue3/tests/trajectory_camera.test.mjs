import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const src=fs.readFileSync(new URL('../src/utils/trajectoryCamera.js',import.meta.url),'utf8')
const {sectionAzimuth,cameraAtAzimuth,sameAzimuth}=await import('data:text/javascript;base64,'+Buffer.from(src).toString('base64'))
test('manual section direction agrees with the 3D screen horizontal at every bearing',()=>{
  for(let a=0;a<360;a+=7)assert(sameAzimuth(sectionAzimuth(cameraAtAzimuth(a)),a))
})
test('rotation changes section; zoom and pan preserve it; vertical views retain the last direction',()=>{
  assert.equal(sectionAzimuth({eye:{x:2,y:0,z:1}}),90)
  assert.equal(sectionAzimuth({eye:{x:4,y:0,z:2},center:{x:1,y:0,z:1}}),90)
  assert.equal(sectionAzimuth({eye:{x:0,y:0,z:2}},73),73)
  const c=cameraAtAzimuth(120,{eye:{x:3,y:4,z:2},center:{x:1,y:2,z:0}})
  assert.equal(c.eye.z,2);assert.equal(Math.hypot(c.eye.x-c.center.x,c.eye.y-c.center.y),Math.hypot(2,2));assert.equal(c.center.x,1)
})
