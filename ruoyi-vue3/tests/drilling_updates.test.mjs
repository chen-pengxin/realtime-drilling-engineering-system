import test from 'node:test'
import assert from 'node:assert/strict'
import {snapshotChanges,latestUpdateQueue} from '../src/utils/drillingUpdates.js'
import {evaluationTrajectoryKind,drillingStageNotice} from '../src/utils/drillingTarget.js'

test('identical snapshots and reconnects do not initiate new calculation or redraw',()=>{
  const snapshot={input_revision:'version-1',result_revision:'result-1',config_version:7}
  assert.equal(snapshotChanges(snapshot,{...snapshot}),null)
  assert.equal(snapshotChanges(snapshot,{...snapshot,config_version:'7'}),null)
  assert.equal(snapshotChanges(snapshot,{...snapshot,input_revision:'version-2'}).inputsChanged,true)
  const result=snapshotChanges(snapshot,{...snapshot,result_revision:'result-2'})
  assert.equal(result.inputsChanged,false);assert.equal(result.resultsChanged,true)
  assert.equal(snapshotChanges(snapshot,{...snapshot,config_version:8}).configurationChanged,true)
  assert.equal(snapshotChanges(snapshot,{}),null)
})
test('an input committed during an in-flight read is delivered after that read',async()=>{
  let release;const gate=new Promise(resolve=>release=resolve),seen=[]
  const queue=latestUpdateQueue(async update=>{seen.push(update);if(seen.length===1)await gate})
  const first=queue.push({inputsChanged:true,revision:1})
  queue.push({resultsChanged:true,revision:2})
  queue.push({inputsChanged:true,revision:3})
  release();await first
  assert.equal(seen.length,2)
  assert.equal(seen[1].revision,3);assert.equal(seen[1].inputsChanged,true);assert.equal(seen[1].resultsChanged,true)
  queue.close();await queue.push({revision:4});assert.equal(seen.length,2)
})
test('design-only wells use a design reference and never fabricate measured data',()=>{
  assert.equal(evaluationTrajectoryKind({engineering_status:'PLANNED',design_version_id:8}),'DESIGN')
  assert.equal(evaluationTrajectoryKind({engineering_status:'DRILLING',design_version_id:8}),'DESIGN')
  assert.equal(evaluationTrajectoryKind({engineering_status:'DRILLING',design_version_id:8,actual_version_id:9}),'ACTUAL')
  assert.match(drillingStageNotice([{engineering_status:'PLANNED',design_version_id:8}]),/钻前防碰/)
})
