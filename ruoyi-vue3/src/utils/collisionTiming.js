const finite = value => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value)) && Number(value) >= 0 ? Number(value) : null
const scopeNames = {
  REQUEST_TO_RESULT_COMMIT: '手动扫描请求开始 → 结果提交',
  DATA_RECEIVED_TO_RESULT_COMMIT: '实时数据接收 → 结果提交',
  EVENT_TO_RESULT_COMMIT: '变更事件生成 → 结果提交',
  EVENT_TO_TASK_FINISH: '变更事件生成 → 任务完成（历史时间恢复）'
}
export function collisionTiming(result) {
  const timing = result?.timing || {}
  const canonical = finite(timing.end_to_end_seconds)
  const legacyGateway = finite(timing.gateway_total_seconds)
  return {
    algorithm: finite(result?.elapsed_seconds) ?? finite(timing.algorithm_seconds),
    total: canonical ?? legacyGateway,
    scope: timing.unavailable_reason || (timing.origin === 'GATEWAY_RECEIVE' ? '接入请求处理开始 → 结果提交' : scopeNames[timing.scope]) || (legacyGateway !== null ? '扫描请求开始 → 服务端响应生成' : '历史记录未保存完整计时'),
    recovered: timing.recovered_from_history === true,
    stages: [
      ['等待及前序处理', timing.queue_and_upstream_seconds],
      ['本阶段输入准备', timing.input_preparation_seconds],
      ['算法服务调用', timing.algorithm_http_seconds],
      ['结果处理与提交', timing.result_persistence_seconds]
    ].filter(([, value]) => finite(value) !== null).map(([label, value]) => ({ label, seconds: finite(value) }))
  }
}
export function formatCollisionSeconds(value) {
  const number = finite(value)
  return number === null ? '未记录' : `${number.toFixed(3)} s`
}
export function collisionDeliveryKey(result) {
  return JSON.stringify([result?.task_id, result?.input_is_current, result?.data_pending, result?.evaluation_state,
    result?.timing?.complete, result?.timing?.completed_at_epoch_ms, result?.timing?.end_to_end_seconds])
}

export function acceptsCollisionDelivery(current,incoming){
  if(!incoming)return false
  if(!current?.task_id||!incoming.task_id)return true
  return Number(incoming.task_id)>=Number(current.task_id)
}
