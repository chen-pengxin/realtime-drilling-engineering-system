import { test } from 'node:test'
import assert from 'node:assert/strict'
import { engineeringConfigPatch, otherEngineeringDrafts } from '../src/utils/engineeringConfigPatch.js'

test('saving one tab excludes drafts and default aliases in other tabs',()=>{
  const before={planning:{scenarios:{DEVIATION:{maxInclinationRateDegPer30m:6,maxIterations:90}}},errorModel:{k:1},visualization:{color:'#123456'}}
  const after=structuredClone(before);after.planning.scenarios.DEVIATION.maxIterations=100;after.errorModel.k=2
  assert.deepEqual(engineeringConfigPatch(before,after,'planning'),{planning:{scenarios:{DEVIATION:{maxIterations:100}}}})
  assert.deepEqual(engineeringConfigPatch(before,after,'1'),{errorModel:{k:2}})
  assert.deepEqual(engineeringConfigPatch(before,after,'visualization'),{})
})
test('saving one section preserves unsaved edits in every other section',()=>{
  const before={planning:{maxIterations:90},prediction:{timeoutSeconds:30},errorModel:{k:1}}
  const after=structuredClone(before);after.planning.maxIterations=100;after.prediction.timeoutSeconds=40
  const drafts=otherEngineeringDrafts(before,after,'planning')
  assert.deepEqual(drafts,{prediction:{timeoutSeconds:40}})
  after.prediction.timeoutSeconds=50
  assert.equal(drafts.prediction.timeoutSeconds,40)
})
test('explicit nulls and model profiles retain their intended meaning',()=>{
  assert.deepEqual(engineeringConfigPatch({prediction:{modelVersionId:9}},{prediction:{modelVersionId:null}},'prediction'),{prediction:{modelVersionId:null}})
  assert.deepEqual(engineeringConfigPatch({errorModel:{settings:{old:1}}},{errorModel:{settings:{new:2}}},'1'),{errorModel:{settings:{new:2}}})
  assert.throws(()=>engineeringConfigPatch({},{} ,'invalid'))
})
