import test from 'node:test'
import assert from 'node:assert/strict'
import {scanPoint,scanFrame,cylinderOffset,cylinderRadii,scanSelection,nearestScanRow,scanPairKey} from '../src/utils/collisionScanGeometry.js'
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-9,`${a} != ${b}`)
const track=(inc,azi)=>[{kind:'ACTUAL',points:[0,100].map(md=>({md,north:0,east:0,tvd:md,inclination:inc,azimuth:azi}))}]
test('vertical cylinder uses grid north as high side and east as right, preserving axial offset',()=>{
 const frame=scanFrame(track(0,123),50),offset=cylinderOffset({reference_point:[100,200,50],neighbor_point:[104,203,57]},frame)
 close(offset.high,4);close(offset.right,3);close(offset.axial,7)
})
test('horizontal northbound cylinder maps high side upwards, and separates downhole spacing',()=>{
 const frame=scanFrame(track(90,0),50),offset=cylinderOffset({reference_point:[0,0,50],neighbor_point:[7,3,46]},frame)
 close(offset.high,4);close(offset.right,3);close(offset.axial,7)
})
test('normal frame is orthonormal for inclined and wraparound azimuths',()=>{
 const tracks=track(65,359);tracks[0].points[1].azimuth=1
 const frame=scanFrame(tracks,50)
 for(const axis of Object.values(frame))close(Math.hypot(...axis),1)
 for(const [a,b]of [[frame.high,frame.right],[frame.high,frame.tangent],[frame.right,frame.tangent]])close(a.reduce((s,v,i)=>s+v*b[i],0),0)
 assert.ok(frame.tangent[0]>0);close(frame.tangent[1],0)
})
test('missing attitude falls back to measured coordinates; missing geometry never becomes zero',()=>{
 const frame=scanFrame([{kind:'ACTUAL',points:[{md:0,north:0,east:0,tvd:0},{md:10,north:10,east:0,tvd:0}]}],5)
 close(frame.tangent[0],1)
 assert.equal(scanPoint([null,2,3]),null);assert.equal(scanPoint([1,NaN,3]),null);assert.equal(cylinderOffset({},frame),null)
 assert.equal(scanFrame([],0),null)
})
test('planned track direction takes priority over old actual/design in collision design',()=>{
 const frame=scanFrame([...track(0,0),{kind:'PLANNED',points:[{md:0,inclination:90,azimuth:90},{md:100,inclination:90,azimuth:90}]}],50)
 close(frame.tangent[1],1)
})
test('safety radius uses saved uncertainty and physical margins, and refuses ellipsoid radial reinterpretation',()=>{
 const row={center_distance:20,distance_d:19,error_envelope_radius:4}
 assert.deepEqual(cylinderRadii(row,{redDistance:5,redSf:1.5}),{spacing:5,envelope:4,safety:7})
 assert.equal(cylinderRadii({...row,reference_radius_method:'ellipsoid_distance'},{red_distance:5,red_sf:1.5}).safety,null)
 assert.equal(cylinderRadii({},{}).safety,null)
})
test('selection preserves canonical metres and version identity between branches of one well',()=>{
 const row={md:10,neighbor_md:12,reference_point:[1,2,3],neighbor_point:[4,5,6],sf:1.3}
 const selected=scanSelection({neighbor_well_id:9,neighbor_survey_version_id:101},row)
 assert.equal(selected.pair_key,'101');assert.equal(selected.md,10);assert.deepEqual(selected.reference,{north:1,east:2,tvd:3})
 assert.notEqual(scanPairKey({neighbor_well_id:9,neighbor_survey_version_id:101}),scanPairKey({neighbor_well_id:9,neighbor_survey_version_id:102}))
 assert.equal(nearestScanRow([{md:null},row,{md:20}],14),row)
 assert.equal(nearestScanRow([row],null),null)
})
const {cylinderCurve}=await import('../src/utils/collisionScanGeometry.js')
test('travelling cylinder preserves the entire neighbor locus, toolface directions, MD and gaps',()=>{
 const rows=[{md:0,reference_point:[0,0,0],neighbor_point:[10,0,0]},{md:20,reference_point:[0,0,20],neighbor_point:[0,5,20]},{md:30,reference_point:null,neighbor_point:[1,2,3]},{md:50,reference_point:[0,0,50],neighbor_point:[-3,0,50]}]
 const curve=cylinderCurve(rows,track(0,0));assert.equal(curve.length,4)
 assert.equal(curve[0].row,rows[0]);close(curve[0].angle,0);close(curve[0].radius,10)
 close(curve[1].angle,90);close(curve[1].radius,5);assert.equal(curve[2],null);close(curve[3].angle,180)
})
const {cylinderLabelIndices}=await import('../src/utils/collisionScanGeometry.js')
test('depth labels avoid overlapping positions without dropping scan rows',()=>{
 const repeated=Array.from({length:100},()=>({radius:10,angle:90})),labels=cylinderLabelIndices(repeated)
 assert.equal(labels.size,1);assert.equal(repeated.length,100)
 assert.equal(cylinderLabelIndices([]).size,0)
})
test('attitude interpolation follows the minimum-curvature great circle at station fractions',()=>{
 const frame=scanFrame([{kind:'ACTUAL',points:[{md:0,inclination:0,azimuth:0},{md:100,inclination:90,azimuth:0}]}],25)
 close(frame.tangent[0],Math.sin(Math.PI/8));close(frame.tangent[2],Math.cos(Math.PI/8))
})
