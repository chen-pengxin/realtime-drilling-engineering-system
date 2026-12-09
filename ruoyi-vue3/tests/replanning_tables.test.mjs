import test from 'node:test'
import assert from 'node:assert/strict'
import {planningSegmentAt,replanningDesignTables} from '../src/utils/replanningTables.js'

test('source profile and detailed table preserve every source station description',()=>{
  const nodes=[['井口',0],['稳斜完',300],['扭方位完',330],['稳斜完',430],['调整完',460],['造斜点',1800],['增斜完',1927.77],['稳斜完',3832.58],['井底',3986.77]]
    .map(([remark,md])=>({remark,md,inclination:md>1800?14.91:0,azimuth:39.25,north:md/10,east:md/20,tvd:md,apparent_horizontal_length:md/8}))
  const intermediate={md:360,inclination:1.5,azimuth:315,north:.83,east:-.83,tvd:359.99,source_label:'004'}
  const input={trajectory:[...nodes.map(({remark,...rest})=>rest),intermediate],design_nodes:nodes}
  const before=JSON.stringify(input),tables=replanningDesignTables(input,{sourceOffsets:true})
  assert.deepEqual(tables.profile.map(row=>row.remark),nodes.map(row=>row.remark))
  assert.equal(tables.details.length,10)
  assert.equal(tables.details.find(row=>row.md===360).remark,'')
  assert.equal(tables.details.find(row=>row.md===460).remark,'调整完')
  assert.equal(tables.profile.at(-1).apparent_horizontal_length,nodes.at(-1).apparent_horizontal_length)
  assert.deepEqual(tables.details.map(row=>row.md),[0,300,330,360,430,460,1800,1927.77,3832.58,3986.77])
  assert.equal(JSON.stringify(input),before)
})

test('new plans mark segment boundaries without annotating every interpolation point',()=>{
  const trajectory=[
    {md:1800,inclination:0,azimuth:30,north:1000,east:2000,tvd:1800,segment:1},
    {md:1850,inclination:0,azimuth:30,north:1000,east:2000,tvd:1850,segment:1},
    {md:1900,inclination:0,azimuth:30,north:1000,east:2000,tvd:1900,segment:1},
    {md:1950,inclination:10,azimuth:30,north:1004,east:2002,tvd:1950,segment:2},
    {md:2000,inclination:20,azimuth:30,north:1010,east:2005,tvd:1998,segment:2},
    {md:2050,inclination:20,azimuth:30,north:1020,east:2010,tvd:2045,segment:3},
    {md:2100,inclination:20,azimuth:30,north:1030,east:2015,tvd:2092,segment:3}
  ]
  const result={trajectory,segments:[
    {segment:1,type:'直线',start_md:1800,end_md:1900},
    {segment:2,type:'圆弧',start_md:1900,end_md:2000},
    {segment:3,type:'直线',start_md:2000,end_md:2100}
  ]}
  const tables=replanningDesignTables(result,{reference:{wellhead_north:1000,wellhead_east:2000}})
  assert.deepEqual(tables.profile.map(row=>[row.md,row.remark]),[[1800,'规划起点'],[1900,'造斜点'],[2000,'增斜完'],[2100,'井底']])
  assert.deepEqual(tables.details.filter(row=>[1850,1950,2050].includes(row.md)).map(row=>row.remark),['','',''])
  assert.equal(tables.profile.at(-1).north,30)
  assert.equal(tables.profile.at(-1).east,15)
  assert.ok(Math.abs(tables.profile.at(-1).apparent_horizontal_length-Math.hypot(30,15))<1e-8)
  assert.equal(trajectory.at(-1).north,1030)
})

test('turn and adjustment endpoints use source report station terms',()=>{
  const trajectory=[
    {md:0,inclination:10,azimuth:10},
    {md:100,inclination:10,azimuth:20},
    {md:200,inclination:0,azimuth:0},
    {md:300,inclination:0,azimuth:0}
  ]
  const tables=replanningDesignTables({trajectory,segments:[
    {type:'圆弧',start_md:0,end_md:100},
    {type:'圆弧',start_md:100,end_md:200},
    {type:'直线',start_md:200,end_md:300}
  ]},{sourceOffsets:true})
  assert.deepEqual(tables.profile.map(row=>row.remark),['井口','扭方位完','调整完','井底'])
})

test('switching result never reuses nodes or segment controls from another plan',()=>{
  const latest={trajectory:[{md:0,inclination:0,azimuth:0},{md:100,inclination:10,azimuth:0}],design_nodes:[{md:100,remark:'靶点A'}]}
  const history={trajectory:[{md:20,inclination:0,azimuth:0},{md:80,inclination:10,azimuth:0}],segments:[{segment:7,type:'圆弧',start_md:20,end_md:80,start_toolface_deg:30}]}
  assert.equal(replanningDesignTables(latest).profile.at(-1).remark,'靶点A')
  assert.equal(replanningDesignTables(history).profile.at(-1).remark,'井底')
  assert.equal(planningSegmentAt(history.segments,{segment:0,md:30}).segment,7)
  assert.deepEqual(replanningDesignTables(null),{profile:[],details:[]})
})
