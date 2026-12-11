const reasons={
 CONVERGED:'算法收敛',ITERATION_LIMIT:'达到迭代次数上限',FUNCTION_EVALUATION_LIMIT:'达到函数计算次数上限',
 MAX_WAIT_SECONDS:'达到最长等待时间',FEASIBLE_NOT_CONVERGED:'得到可行解，尚未收敛',
 FEASIBLE_LENGTH_TOLERANCE:'连续可行更新的总长改善不足阈值',
 NO_FEASIBLE_SOLUTION:'未得到可行解',NO_SOLVER_RESULT:'未返回求解结果',NO_CANDIDATE:'未生成候选轨迹',
 NO_FEASIBLE_INITIAL_POINT:'未构造出通过约束核验的初值',NO_INITIAL_POINT:'未构造出通过约束核验的初值',
 NO_VERIFIED_FEASIBLE_DESIGN:'候选轨迹未通过最终核验',SOLVER_ERROR:'求解器计算异常',
 FINAL_CONSTRAINT_REVIEW_FAILED:'最终约束复核未通过',
 PARALLEL_WINNER_SELECTED:'已有可行结果，停止其余算法',MAX_WAIT_SECONDS_EXCEEDED:'达到最长等待时间',
}
export const planningStopReason=value=>reasons[String(value||'').toUpperCase()]||value||'—'
export const planningResultState=value=>({NOT_REQUIRED:'无需再规划',SUCCESS:'规划完成',FEASIBLE_NOT_CONVERGED:'得到可行方案',TIMEOUT:'达到最长等待时间',INFEASIBLE:'未得到可行方案',FAILED:'执行失败',CANCELLED:'已停止'}[value]||value||'未生成')
export function planningInitializationSummary(result){
 const metadata=result?.solver_metadata||{},initial=metadata.initialization
 if(!initial)return null
 const fallback=initial.fallback_initializer_used===true
 const method=initial.effective_strategy==='exact_vertical_solution'||initial.basis==='VERTICAL_LINE'?'直井解析初值':
  fallback?(initial.closure_search_performed===false?'物理可行性搜索（方向闭合图不适用）':'物理可行性搜索（方向闭合搜索后回退）'):
  initial.strategy==='direction_closure'?'方向闭合初值搜索':'物理可行性搜索'
 const reason={near_singular_planar_three_length_chart:'近共面三段闭合方程病态',singular_planar_three_length_chart:'共面三段闭合方程奇异',closure_search_did_not_produce_verified_start:'方向闭合搜索未得到通过核验的初值',forward_plane_intersection_target:'采用靶平面交点约束',insufficient_independent_length_columns:'独立段长不足',fixed_steering_controls:'控制参数固定'}[initial.closure_fallback_reason]||''
 return {method,reason,randomSeed:result.random_seed??initial.random_seed??metadata.configuration?.solver?.random_seed,
  seconds:initial.elapsed_seconds??result.timing?.initialization_seconds,
  closureSeconds:initial.closure_search_seconds??(fallback&&initial.fallback?.elapsed_seconds!=null?Math.max(0,initial.elapsed_seconds-initial.fallback.elapsed_seconds):null),
  physicalSeconds:initial.physical_initialization_seconds??initial.fallback?.elapsed_seconds}
}
export function planningFailureReasons(result){
 const reasons=[...(result?.diagnostics?.failure_reasons||[]),...(result?.constraint_violations||[])]
 if(!result?.feasible_solution&&result?.failure_reason)reasons.push(planningStopReason(result.failure_reason))
 return [...new Set(reasons)].filter(Boolean)
}
export function canPublishPlanningResult(result){
 return !!result?.trajectory?.length&&result.feasible_solution===true&&result.verification_complete!==false&&
  ['SUCCESS','FEASIBLE_NOT_CONVERGED'].includes(result.status)&&!result.constraint_violations?.length
}
