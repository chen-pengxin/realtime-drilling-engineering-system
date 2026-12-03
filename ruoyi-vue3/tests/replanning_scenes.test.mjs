import test from 'node:test'
import assert from 'node:assert/strict'
import {sceneProfiles,recognizePlanningScene,planningTargetRegion} from '../src/utils/replanningScenarios.js'
import fs from 'node:fs'
test('scene profiles are independent and only obstacle defaults change',()=>{
const base={maxDoglegDegPer30m:6,nativeOptions:{solver:{maxiter:500}}},p=sceneProfiles(base)
assert.equal(p.OBSTACLE.maxDoglegDegPer30m,10);assert.equal(p.OBSTACLE.maxInclinationRateDegPer30m,8)
p.BUILD.nativeOptions.solver.maxiter=9;assert.equal(p.DROP.nativeOptions.solver.maxiter,500)
})
test('local geometry waits for model endpoint and collision assessment',()=>{
 const start={north:0,east:0,tvd:1000,inclination:45,azimuth:0}
 const state=recognizePlanningScene(start,{north:100,east:0,tvd:1100})
 assert.equal(state.scene,'PENDING')
 assert.equal(state.requiresAdjustment,false)
 assert.match(state.reason,/Np/)
})
test('task constraint sections use requested order',()=>{
 const t=fs.readFileSync(new URL('../src/views/drilling/tasks/replanning/index.vue',import.meta.url),'utf8')
 const labels=['算法配置','目标点约束','防碰约束','其他工程约束'].map(x=>t.indexOf(`title="${x}"`))
 assert.ok(labels.every(x=>x>0));assert.deepEqual([...labels].sort((a,b)=>a-b),labels)
})

test('legacy per-segment obstacle upgrades arc limits without changing other scenes',()=>{
 const base={constraintMode:'PER_SEGMENT',maxDoglegDegPer30m:6,nativeOptions:{trajectory_mode:'straight-arc',n_segments:3},segmentBounds:[{minDls:0,maxDls:0},{minDls:0,maxDls:5.999},{minDls:0,maxDls:0}]}
 const profiles=sceneProfiles(base)
 assert.equal(profiles.OBSTACLE.segmentBounds[1].maxDls,10)
 assert.equal(profiles.BUILD.segmentBounds[1].maxDls,5.999)
 assert.equal(base.segmentBounds[1].maxDls,5.999)
})
test('explicit disabled rates and partial solver settings survive expansion',()=>{
 const profiles=sceneProfiles({nativeOptions:{solver:{maxiter:500,random_seed:17}},scenarios:{OBSTACLE:{maxInclinationRateDegPer30m:null,maxAzimuthRateDegPer30m:null,nativeOptions:{solver:{maxiter:700}}}}})
 assert.equal(profiles.OBSTACLE.maxInclinationRateDegPer30m,null)
 assert.equal(profiles.OBSTACLE.maxAzimuthRateDegPer30m,null)
 assert.equal(profiles.OBSTACLE.nativeOptions.solver.random_seed,17)
 assert.equal(profiles.OBSTACLE.nativeOptions.solver.maxiter,700)
 assert.equal(profiles.DROP.nativeOptions.solver.maxiter,500)
})

test('five options only, positive controls never become an adjustment profile',()=>{
 const p=sceneProfiles({scenarios:{TREND:{solver:'COBYLA'}}})
 assert.equal(Object.keys(p).length,5);assert.equal(p.TREND,undefined)
 assert.equal(recognizePlanningScene(null,null).scene,'PENDING')
 assert.equal(recognizePlanningScene({north:0,east:0,tvd:1000,inclination:45,azimuth:0},{north:100,east:0,tvd:1100}).requiresAdjustment,false)
})

test('a ray hitting the target does not certify the configured prediction window',()=>{
 const start={north:0,east:0,tvd:1000,inclination:45,azimuth:0}
 const target=planningTargetRegion({north:100,east:10,tvd:1100,tolerance:.5},[{north:100,east:10,tvd:1100,geometry:{radius:70}}])
 assert.equal(recognizePlanningScene(start,target).scene,'PENDING')
})
