import test from 'node:test'
import assert from 'node:assert/strict'
import {planningStopReason,planningFailureReasons,canPublishPlanningResult} from '../src/utils/replanningDiagnostics.js'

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
