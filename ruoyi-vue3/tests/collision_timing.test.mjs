import test from 'node:test'
import assert from 'node:assert/strict'
import {collisionTiming,collisionDeliveryKey,formatCollisionSeconds} from '../src/utils/collisionTiming.js'

test('automatic end-to-end and algorithm durations have distinct sources',()=>{
  const data={elapsed_seconds:4.109,timing:{end_to_end_seconds:7.2,scope:'DATA_RECEIVED_TO_RESULT_COMMIT',algorithm_http_seconds:4.3,result_persistence_seconds:.2}}
  const result=collisionTiming(data)
  assert.equal(result.algorithm,4.109);assert.equal(result.total,7.2);assert.match(result.scope,/实时数据接收/)
  assert.equal(result.stages.length,2)
})
test('same task can deliver newly finalized timings without reloading profiles',()=>{
  const pending={task_id:9,timing:{complete:false}}
  const ready={task_id:9,timing:{complete:true,end_to_end_seconds:8,completed_at_epoch_ms:5000}}
  assert.notEqual(collisionDeliveryKey(pending),collisionDeliveryKey(ready))
})
test('missing timing is never substituted with algorithm time; old manual totals remain readable',()=>{
  assert.equal(collisionTiming({elapsed_seconds:4.109}).total,null)
  assert.equal(formatCollisionSeconds(null),'未记录')
  assert.equal(collisionTiming({timing:{gateway_total_seconds:5}}).total,5)
  assert.equal(formatCollisionSeconds(0),'0.000 s')
  for(const value of [-1,Infinity,NaN,''])assert.equal(formatCollisionSeconds(value),'未记录')
})
test('historical timestamp reconstruction and clock issues are clearly identified',()=>{
  assert.match(collisionTiming({timing:{scope:'EVENT_TO_TASK_FINISH',end_to_end_seconds:8,recovered_from_history:true}}).scope,/历史时间恢复/)
  assert.equal(collisionTiming({timing:{scope:'DATA_RECEIVED_TO_RESULT_COMMIT',unavailable_reason:'接入时钟异常'}}).scope,'接入时钟异常')
})
