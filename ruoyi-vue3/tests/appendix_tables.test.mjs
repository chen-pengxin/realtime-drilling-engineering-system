import test from 'node:test'
import assert from 'node:assert/strict'
import {horizontalSegmentLength,standardRows,versionTableRows,trajectoryColumns,basicColumns,targetPointColumns} from '../src/utils/appendixTables.js'
import {resolveGridStyle,normalizeTrajectoryStyles} from '../src/utils/trajectoryStyles.js'
test('standard table distinguishes dogleg angle from dogleg per 30 m and uses wellhead offsets',()=>{
 const rows=standardRows([{md:40,inclination:1,azimuth:90,north:4200001,east:19400002,dogleg:1,curvature:Math.PI/180/40},{md:0,inclination:0,azimuth:0,north:4200000,east:19400000,curvature:0}],{origin_north:4200000,origin_east:19400000})
 assert.deepEqual(rows.map(r=>r.md),[0,40]);assert.equal(rows[1].north,1);assert.equal(rows[1].east,2);assert.ok(Math.abs(rows[1].dogleg-.75)<1e-10)
})
test('source curvature and unknown apparent length remain source faithful',()=>{
 const rows=standardRows([{md:35.1,inclination:.4,azimuth:109.12,north:-.04,east:.12,dogleg:.34}],{},true)
 assert.equal(rows[0].dogleg,.34);assert.equal(rows[0].apparent_horizontal_length,undefined)
 assert.equal(trajectoryColumns(true)[8].label,'视平长\nm');assert.equal(trajectoryColumns(false)[8].label,'水平长度\nm')
 const basicFields=basicColumns.flatMap(group=>group.children)
 assert.equal(basicFields.find(column=>column.key==='kelly_bushing_elevation_m').label,'补心海拔\nm')
 assert.equal(basicFields.find(column=>column.key==='kelly_height').label,'补心距\nm')
 assert.equal(targetPointColumns[7].label,'靶心距\nm')
})
test('grid overrides inherit engineering values and reject invalid stored values',()=>{
 const saved=normalizeTrajectoryStyles({version:1,grid:{color:'#aabbcc',width:2}})
 assert.deepEqual(resolveGridStyle({grid:{width:1.5}},saved),{color:'#aabbcc',width:1.5})
 assert.deepEqual(normalizeTrajectoryStyles({version:1,grid:{color:'bad',width:999}}).grid,{})
})

test('horizontal length follows minimum curvature through a quarter-circle build',()=>{
 const h=horizontalSegmentLength({md:0,inclination:0,azimuth:90},{md:100,inclination:90,azimuth:90})
 assert.ok(Math.abs(h-200/Math.PI)<1e-7)
 assert.equal(horizontalSegmentLength({md:0,inclination:90,azimuth:90},{md:100,inclination:90,azimuth:90}),100)
})
test('Volve absolute UTM columns never become million-metre wellhead displacement',()=>{
 const ref={wellhead_north:6478566.687,wellhead_east:435046.488}
 const station={md:145.9,inclination:.7,azimuth:120,north:6478569.852,east:435042.954,tvd:145.9}
 const rows=versionTableRows([station],[{...station,remark:'原报告',apparent_horizontal_length:2.5}],ref)
 assert.ok(Math.abs(rows[0].north-3.165)<1e-8)
 assert.ok(Math.abs(rows[0].east+3.534)<1e-8)
 assert.ok(rows[0].closure_distance<5)
 assert.match(rows[0].remark,/原报告/);assert.match(rows[0].remark,/首测点/);assert.doesNotMatch(rows[0].remark,/井口/);assert.match(rows[0].remark,/井底/);assert.equal(rows[0].apparent_horizontal_length,2.5)
 assert.equal(station.north,6478569.852)
})

test('design profile notes mark wellhead, kickoff, build, drop, target and bottom',()=>{
 const rows=standardRows([
  {md:500,inclination:10,azimuth:90},
  {md:0,inclination:0,azimuth:90},
  {md:100,inclination:0,azimuth:90},
  {md:200,inclination:10,azimuth:90,remark:'设计阶段备注'},
  {md:300,inclination:20,azimuth:90},
  {md:400,inclination:10,azimuth:90}
 ],{},true,{targetMds:[300]})
 assert.equal(rows[0].remark,'井口')
 assert.match(rows[1].remark,/造斜点/)
 assert.match(rows[1].remark,/增斜段/)
 assert.match(rows[3].remark,/靶点/)
 assert.match(rows[3].remark,/降斜段/)
 assert.match(rows[5].remark,/井底/)
  assert.match(rows[2].remark,/设计阶段备注/)
  assert.doesNotMatch(rows[2].remark,/造斜点/)
})
