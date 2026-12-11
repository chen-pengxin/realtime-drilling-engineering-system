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
export function planningFailureReasons(result){
 const reasons=[...(result?.diagnostics?.failure_reasons||[]),...(result?.constraint_violations||[])]
 if(!result?.feasible_solution&&result?.failure_reason)reasons.push(planningStopReason(result.failure_reason))
 return [...new Set(reasons)].filter(Boolean)
}
export function canPublishPlanningResult(result){
 return !!result?.trajectory?.length&&result.feasible_solution===true&&result.verification_complete!==false&&
  ['SUCCESS','FEASIBLE_NOT_CONVERGED'].includes(result.status)&&!result.constraint_violations?.length
}
