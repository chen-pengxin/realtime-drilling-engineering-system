import test from 'node:test'
import assert from 'node:assert/strict'
import {nearestUpcomingTarget} from '../src/utils/replanningTarget.js'
const design=[0,100,200,300].map(md=>({md,north:md,east:0,tvd:md,inclination:45,azimuth:0}))
const target=(id,md,extra={})=>({target_id:id,target_name:`靶点${id}`,geometry:{north:md,east:0,tvd:md,md,...extra}})
test('chooses nearest upcoming constrained target rather than the design endpoint',()=>{
 const result=nearestUpcomingTarget({md:120,north:90,east:10,tvd:90},design,[target(1,100),target(2,200),target(3,300)])
 assert.equal(result.target_id,1)
 assert.equal(result.progress_md,90)
 assert.equal(result.md,100)
 assert.equal(result.inclination,45)
})
test('passed targets and unconstrained horizontal extension are excluded',()=>{
 const targets=[target(1,100),target(2,200,{requires_constraint:false}),{...target(3,300),target_name:'水平段终止点，无需约束'}]
 assert.equal(nearestUpcomingTarget({md:150,north:150,east:0,tvd:150},design,targets),null)
})
test('selects by physical distance among upcoming targets and does not use actual MD as design progress',()=>{
 const targets=[target(1,200,{east:500}),target(2,250)]
 assert.equal(nearestUpcomingTarget({md:280,north:120,east:0,tvd:120},design,targets).target_id,2)
})
test('legacy single-target endpoint remains supported and all-passed targets do not wrap to the first',()=>{
 assert.equal(nearestUpcomingTarget({md:50,north:50,east:0,tvd:50},design,[]).md,300)
 assert.equal(nearestUpcomingTarget({md:400,north:400,east:0,tvd:400},design,[target(1,100)]),null)
 assert.equal(nearestUpcomingTarget(null,design,[]),null)
})

test('historical circular and rectangular evaluations have shape-neutral hit-probability labeling', async()=>{
 const fs=await import('node:fs')
 const table=fs.readFileSync(new URL('../src/views/drilling/tasks/replanning/ReplanningTargetEvaluations.vue',import.meta.url),'utf8')
 assert.match(table,/label="上下方向中靶概率（%）"/)
 assert.doesNotMatch(table,/label="盒体靶中靶概率（%）"/)
 assert.match(table,/row\.target_box_probability == null/)
 assert.match(table,/row\.target_box_probability \* 100/)
})
