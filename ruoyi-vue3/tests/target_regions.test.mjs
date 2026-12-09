import test from 'node:test'
import assert from 'node:assert/strict'
import {rayHitsTarget,targetRegion,targetGeometry} from '../src/utils/targetRegions.js'

test('a circular target is a disk, a spherical target is a volume',()=>{
 const circle={kind:'CIRCLE',north:0,east:0,tvd:100,radius_m:10}
 assert.equal(rayHitsTarget([-20,0,105],[1,0,0],circle),false)
 assert.equal(rayHitsTarget([-20,0,105],[1,0,0],{...circle,kind:'SPHERE'}),true)
 assert.equal(rayHitsTarget([0,0,0],[0,0,1],circle),true)
})
test('dip direction follows positive-down TVD',()=>{
 const circle={kind:'CIRCLE',north:0,east:0,tvd:100,radius_m:20,dip_angle:45,dip_direction:0}
 assert.equal(rayHitsTarget([10,0,105],[0,0,1],circle),true)
})
test('box deviations follow longitudinal and lateral target axes',()=>{
 const box={kind:'BOX',north:0,east:0,tvd:100,longitudinal_tolerance_m:20,lateral_tolerance_m:2,vertical_tolerance_m:1,axis_azimuth_deg:90}
 assert.equal(rayHitsTarget([0,15,0],[0,0,1],box),true)
 assert.equal(rayHitsTarget([15,0,0],[0,0,1],box),false)
})
test('target editor sends a centre plus radius or three named deviations',()=>{
 const base={north:1,east:2,tvd:100,type:'BOX',longitudinalTolerance:20,lateralTolerance:2,verticalTolerance:1,axisAzimuth:90}
 const geometry=targetGeometry(base)
 assert.equal(geometry.longitudinal_tolerance_m,20);assert.equal(Object.hasOwn(geometry,'tolerance_north'),false)
 assert.equal(targetGeometry({...base,type:'CIRCLE',radius:70}).radius,70)
 assert.throws(()=>targetGeometry({...base,lateralTolerance:0}))
})
test('stored circular regions retain their shape when selected for replanning',()=>{
 const point={north:0,east:0,tvd:100}
 assert.equal(targetRegion(point,[{...point,geometry:{shape:'CIRCLE',radius:70}}]).kind,'CIRCLE')
})
test('nested shapes preserve their outer target orientation',()=>{
 const point={north:0,east:0,tvd:100}
 const circle=targetRegion(point,[{...point,geometry:{shape:{type:'CIRCLE',radius_m:70},dip_angle:30,dip_direction:90}}])
 assert.equal(circle.dip_angle,30)
 assert.equal(circle.dip_direction,90)
 const box=targetRegion(point,[{...point,geometry:{shape:{type:'BOX',length:40,width:4,height:2},axis_azimuth_deg:75}}])
 assert.equal(box.axis_azimuth_deg,75)
 assert.equal(box.longitudinal_tolerance_m,20)
})
test('target A screenshot uses the design bearing and all three box bounds',()=>{
 const measured=[4191757.33,19391410.95,2819.52]
 const box={kind:'BOX',north:4191723.08,east:19391412.54,tvd:2816.97,longitudinal_tolerance_m:30,lateral_tolerance_m:17,vertical_tolerance_m:3,axis_azimuth_deg:26.57}
 // These tolerances are test inputs: the screenshot contains no allowed widths.
 assert.equal(rayHitsTarget(measured,[0,0,1],box),true)
 for(const overrides of [{longitudinal_tolerance_m:29.9},{lateral_tolerance_m:16.7},{vertical_tolerance_m:2.5},{axis_azimuth_deg:24.56},{axis_azimuth_deg:0}]){
  assert.equal(rayHitsTarget(measured,[0,0,1],{...box,...overrides}),false,JSON.stringify(overrides))
 }
})
