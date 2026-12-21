import test from 'node:test'
import assert from 'node:assert/strict'
import {rayHitsTarget,targetPlaneIntersection,targetRegion,targetGeometry} from '../src/utils/targetRegions.js'

test('a circular target is a disk, a spherical target is a volume',()=>{
 const circle={kind:'CIRCLE',north:0,east:0,tvd:100,radius_m:10}
 assert.equal(rayHitsTarget([-20,0,105],[1,0,0],circle),false)
 assert.equal(rayHitsTarget([-20,0,105],[1,0,0],{...circle,kind:'SPHERE'}),true)
 assert.equal(rayHitsTarget([0,0,0],[0,0,1],circle),true)
})
test('dip direction follows positive-down TVD',()=>{
 const circle={kind:'CIRCLE',north:0,east:0,tvd:100,radius_m:20,dip_angle:45,dip_direction:0}
 const hit=targetPlaneIntersection([10,0,105],[0,0,1],circle)
 assert.ok(Math.abs(hit.point[2]-110)<1e-9)
 assert.equal(rayHitsTarget([10,0,105],[0,0,1],circle),false)
 assert.equal(rayHitsTarget([.2,0,99],[0,0,1],circle),true)
})
test('circle acceptance uses the selected tolerance and forward plane intersection',()=>{
 const circle={kind:'CIRCLE',north:0,east:0,tvd:100,radius_m:10,plane_tolerance_m:.001}
 assert.equal(rayHitsTarget([.5,0,0],[0,0,1],circle,.5),true)
 assert.equal(rayHitsTarget([.500001,0,0],[0,0,1],circle,.5),false)
 assert.equal(rayHitsTarget([.7,0,0],[0,0,1],{...circle,radius_m:.01},.8),true)
 assert.equal(rayHitsTarget([0,0,99.9],[1,0,.01],circle,.5),false)
 assert.equal(targetPlaneIntersection([0,0,101],[0,0,1],circle).status,'BEHIND')
 assert.equal(targetPlaneIntersection([0,0,99.9995],[1,0,0],circle).status,'PARALLEL')
 assert.equal(rayHitsTarget([-10,.4,100],[1,0,0],circle,.5),true)
 assert.equal(rayHitsTarget([10,.4,100],[1,0,0],circle,.5),false)
 assert.equal(targetPlaneIntersection([0,0,0],[0,0,0],circle).status,'INVALID_DIRECTION')
})
test('reported well terminal misses its circular target by the projected 5.7587905 m',()=>{
 const circle={kind:'CIRCLE',north:4999008.741201,east:5025991,tvd:2353.571445,radius_m:9.009085}
 const inc=67.1818870287694*Math.PI/180,azi=201.80298036396948*Math.PI/180
 const hit=targetPlaneIntersection([4999008.212472183,5025996.735323621,2353.57018328828],[Math.sin(inc)*Math.cos(azi),Math.sin(inc)*Math.sin(azi),Math.cos(inc)],circle)
 assert.ok(Math.abs(hit.distance_m-5.75879052339)<1e-8)
 assert.ok(Math.abs(hit.extension_m-.0032534527)<1e-8)
 assert.equal(hit.point[2],circle.tvd)
 assert.equal(rayHitsTarget(hit.point,[0,0,1],circle,.5),false)
})
test('box deviations follow longitudinal and lateral target axes',()=>{
 const box={kind:'BOX',north:0,east:0,tvd:100,longitudinal_tolerance_m:20,lateral_tolerance_m:2,vertical_tolerance_m:1,axis_azimuth_deg:90}
 assert.equal(rayHitsTarget([0,15,0],[0,0,1],box),true)
 assert.equal(rayHitsTarget([15,0,0],[0,0,1],box),false)
})
test('rectangle intersects its paper-defined plane and checks lateral plus vertical limits',()=>{
 const rectangle={kind:'RECTANGLE',north:5,east:0,tvd:5,lateral_tolerance_m:.5,vertical_tolerance_m:1,
  target_plane_inclination_deg:90,target_plane_azimuth_deg:0}
 assert.equal(rayHitsTarget([0,.4,5],[1,0,0],rectangle),true)
 assert.equal(rayHitsTarget([0,.6,5],[1,0,0],rectangle),false)
 assert.equal(rayHitsTarget([0,0,6.1],[1,0,0],rectangle),false)
 const tilted={...rectangle,north:1,target_plane_inclination_deg:30,lateral_tolerance_m:2,vertical_tolerance_m:1}
 assert.equal(rayHitsTarget([0,0,0],[0,0,1],tilted),false)
 assert.equal(rayHitsTarget([0,0,0],[0,0,1],{...tilted,vertical_tolerance_m:2}),true)
})
test('target editor sends a centre plus radius or three named deviations',()=>{
 const base={north:1,east:2,tvd:100,type:'BOX',longitudinalTolerance:20,lateralTolerance:2,verticalTolerance:1,axisAzimuth:90}
 const geometry=targetGeometry(base)
 assert.equal(geometry.longitudinal_tolerance_m,20);assert.equal(Object.hasOwn(geometry,'tolerance_north'),false)
 assert.equal(targetGeometry({...base,type:'CIRCLE',radius:70}).radius,70)
 assert.throws(()=>targetGeometry({...base,lateralTolerance:0}))
 const rectangle=targetGeometry({...base,type:'RECTANGLE',targetPlaneInclination:35,targetPlaneAzimuth:120})
 assert.equal(rectangle.shape,'RECTANGLE');assert.equal(rectangle.target_plane_inclination_deg,35)
 assert.equal(rectangle.target_plane_azimuth_deg,120);assert.equal(Object.hasOwn(rectangle,'longitudinal_tolerance_m'),false)
})
test('stored circular regions retain their shape when selected for replanning',()=>{
 const point={north:0,east:0,tvd:100}
 assert.equal(targetRegion(point,[{...point,geometry:{shape:'CIRCLE',radius:70}}]).kind,'CIRCLE')
})
test('an unconstrained terminal can move without gaining a target radius',()=>{
 const terminal=targetGeometry({type:'POINT',north:10,east:20,tvd:1600})
 assert.equal(terminal.shape,'无约束终止点')
 assert.equal(Object.hasOwn(terminal,'radius'),false)
 assert.equal(Object.hasOwn(terminal,'vertical_tolerance_m'),false)
 assert.throws(()=>targetGeometry({type:'POINT',north:10,east:20,tvd:null}))
})
test('nested shapes preserve their outer target orientation',()=>{
 const point={north:0,east:0,tvd:100}
 const circle=targetRegion(point,[{...point,geometry:{shape:{type:'CIRCLE',radius_m:70},dip_angle:30,dip_direction:90}}])
 assert.equal(circle.dip_angle,30)
 assert.equal(circle.dip_direction,90)
 const box=targetRegion(point,[{...point,geometry:{shape:{type:'BOX',length:40,width:4,height:2},axis_azimuth_deg:75}}])
 assert.equal(box.axis_azimuth_deg,75)
 assert.equal(box.longitudinal_tolerance_m,20)
 const rectangle=targetRegion(point,[{...point,geometry:{shape:{type:'RECTANGLE',lateral_tolerance_m:3,vertical_tolerance_m:4,target_plane_inclination_deg:35,target_plane_azimuth_deg:120}}}])
 assert.equal(rectangle.kind,'RECTANGLE');assert.equal(rectangle.lateral_tolerance_m,3)
 assert.equal(rectangle.target_plane_inclination_deg,35);assert.equal(rectangle.target_plane_azimuth_deg,120)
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
