import test from 'node:test'
import assert from 'node:assert/strict'
import {effectScope,ref} from 'vue'
import {useTaskHistory} from '../src/views/drilling/composables/useTaskHistory.js'
import {requireHistoryScope} from '../src/utils/taskHistory.js'

const row=(bore,type='PREDICTION',field=1)=>({field_id:field,wellbore_id:bore,record_type:type,record_key:`${type}:${bore}`})
function fixture(fetchPage,bore=10){
  const scope=effectScope(),fieldId=ref(1),wellboreId=ref(bore)
  const state=scope.run(()=>useTaskHistory(fieldId,wellboreId,'PREDICTION',fetchPage))
  return {scope,fieldId,wellboreId,state}
}

test('history is restricted to one bore and task, including different bores of the same well',async()=>{
  const calls=[],f=fixture(async(...args)=>{calls.push(args);return {rows:[row(10),row(11),row(10,'COLLISION'),row(10,'PREDICTION',2)],total:1}})
  await f.state.loadHistory()
  assert.deepEqual(f.state.history.value,[row(10)])
  assert.deepEqual(calls.at(-1),[1,'PREDICTION',10,{pageNum:1,pageSize:20}])
  f.scope.stop()
})
test('no selected bore never requests the entire field history',async()=>{
  let calls=0
  const f=fixture(async()=>{calls++;return {rows:[row(10)],total:1}},null)
  await f.state.showHistory()
  assert.equal(calls,0);assert.deepEqual(f.state.history.value,[])
  f.scope.stop()
})
test('switching bore discards delayed results and errors from the previous bore',async()=>{
  const pending=[]
  const f=fixture((field,type,bore)=>new Promise((resolve,reject)=>pending.push({bore,resolve,reject})))
  f.state.historyOpen.value=true;f.wellboreId.value=11
  pending.find(p=>p.bore===11).resolve({rows:[row(11)],total:1})
  await Promise.resolve();await Promise.resolve()
  pending.find(p=>p.bore===10).reject(Error('旧井眼请求失败'))
  await Promise.resolve();await Promise.resolve()
  assert.deepEqual(f.state.history.value,[row(11)])
  assert.equal(f.state.historyError.value,'');assert.equal(f.state.historyOpen.value,false)
  f.scope.stop()
})
test('pagination retains bore scope and a failed request can be retried',async()=>{
  let failed=true
  const f=fixture(async(field,type,bore,{pageNum})=>{
    if(failed)throw Error('连接中断')
    return {rows:[{...row(bore),record_id:pageNum}],total:45}
  })
  await f.state.loadHistory();assert.equal(f.state.historyError.value,'连接中断')
  failed=false;await f.state.loadHistory({page:3})
  assert.equal(f.state.history.value[0].record_id,3)
  assert.equal(f.state.historyTotal.value,45);assert.equal(f.state.historyError.value,'')
  f.scope.stop()
})
test('history result cannot be opened under another field, bore or module',()=>{
  assert.doesNotThrow(()=>requireHistoryScope(row(10),1,10,'PREDICTION'))
  for(const args of [[2,10,'PREDICTION'],[1,11,'PREDICTION'],[1,10,'REPLANNING'],[1,null,'PREDICTION']])
    assert.throws(()=>requireHistoryScope(row(10),...args),/不属于/)
})
