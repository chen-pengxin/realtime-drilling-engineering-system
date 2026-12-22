import test from 'node:test'
import assert from 'node:assert/strict'
import {planningStopReason,planningFailureReasons,canPublishPlanningResult,planningInitializationSummary} from '../src/utils/replanningDiagnostics.js'

test('initialization and numerical failure reasons are readable and remain distinct',()=>{
 assert.equal(planningStopReason('no_feasible_initial_point'),'未构造出通过约束核验的初值')
 assert.equal(planningStopReason('SOLVER_ERROR'),'求解器计算异常')
 assert.equal(planningStopReason('MAX_WAIT_SECONDS'),'达到最长等待时间')
 assert.equal(planningStopReason('engine-specific message'),'engine-specific message')
 assert.deepEqual(planningFailureReasons({constraint_violations:['靶心距离超限'],diagnostics:{failure_reasons:['靶心距离超限','最小SF不足']}}),['靶心距离超限','最小SF不足'])
})

test('candidate trajectories are viewable but cannot be published unless fully feasible',()=>{
 const feasible={status:'FEASIBLE_NOT_CONVERGED',feasible_solution:true,trajectory:[{md:0},{md:10}],constraint_violations:[]}
 assert.equal(canPublishPlanningResult(feasible),true)
 for(const patch of [{status:'INFEASIBLE',feasible_solution:false},{verification_complete:false},{constraint_violations:['SF不足']},{trajectory:[]}]){
  assert.equal(canPublishPlanningResult({...feasible,...patch}),false)
 }
 assert.equal(canPublishPlanningResult(null),false)
})

test('length improvement stop has an engineering label and still requires final verification',()=>{
 assert.equal(planningStopReason('FEASIBLE_LENGTH_TOLERANCE'),'连续可行更新的总长改善不足阈值')
 const result={status:'SUCCESS',solver_converged:true,feasible_solution:true,verification_complete:true,stop_reason:'FEASIBLE_LENGTH_TOLERANCE',trajectory:[{md:0},{md:10}],constraint_violations:[]}
 assert.equal(canPublishPlanningResult(result),true)
 assert.equal(canPublishPlanningResult({...result,verification_complete:false}),false)
 assert.equal(canPublishPlanningResult({...result,feasible_solution:false,constraint_violations:['最小SF不足']}),false)
})

test('initialization diagnostics distinguish actual fallback from configured direction closure',()=>{
 const metadata={initialization:{strategy:'direction_closure',fallback_initializer_used:true,elapsed_seconds:7,fallback:{elapsed_seconds:5}},configuration:{solver:{random_seed:17}}}
 const old=planningInitializationSummary({solver_metadata:metadata})
 assert.equal(old.method,'物理可行性搜索（方向闭合搜索后回退）')
 assert.equal(old.closureSeconds,2)
 assert.equal(old.physicalSeconds,5)
 assert.equal(old.randomSeed,17)
 const direct=planningInitializationSummary({random_seed:42,solver_metadata:{initialization:{strategy:'direction_closure',effective_strategy:'direction_closure',fallback_initializer_used:false,elapsed_seconds:1}}})
 assert.equal(direct.method,'方向闭合初值搜索')
 assert.equal(direct.randomSeed,42)
 const skipped=planningInitializationSummary({solver_metadata:{initialization:{...metadata.initialization,closure_search_performed:false,closure_fallback_reason:'near_singular_planar_three_length_chart'}}})
 assert.equal(skipped.method,'物理可行性搜索（方向闭合图不适用）')
 assert.equal(skipped.reason,'近共面三段闭合方程病态')
 assert.equal(planningInitializationSummary({}),null)
})
