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
  assert.deepEqual(engineeringConfigPatch({errorModel:{settings:{old:1}}},{errorModel:{settings:{new:2}}},'1'),{errorModel:{settings:{new:2}},$remove:[['errorModel','settings','old']]})
  assert.throws(()=>engineeringConfigPatch({},{} ,'invalid'))
})
test('unit follow-dimension, style reset and custom-target removal emit scoped deletions',()=>{
  const before={quantityUnits:{fieldUnits:{md:'ft',tvd:'m'}},visualization:{categories:{REFERENCE_ACTUAL:{color:'#123456'}}},planning:{target:{north:1},maxInclinationRateDegPer30m:6}}
  const after=structuredClone(before)
  delete after.quantityUnits.fieldUnits.md
  after.visualization.categories={}
  delete after.planning.target
  after.planning.maxInclinationRateDegPer30m=null
  assert.deepEqual(engineeringConfigPatch(before,after,'units'),{$remove:[['quantityUnits','fieldUnits','md']]})
  assert.deepEqual(engineeringConfigPatch(before,after,'visualization'),{$remove:[['visualization','categories','REFERENCE_ACTUAL']]})
  assert.deepEqual(engineeringConfigPatch(before,after,'planning'),{planning:{maxInclinationRateDegPer30m:null},$remove:[['planning','target']]})
})
test('one model parameter produces one leaf edit and retains the original snapshots',()=>{
  const before={errorModel:{settings:{parameters:{sag_deg:.1,gravity:9.81}}}},after=structuredClone(before)
  after.errorModel.settings.parameters.sag_deg=.2
  assert.deepEqual(engineeringConfigPatch(before,after,'1'),{errorModel:{settings:{parameters:{sag_deg:.2}}}})
  assert.equal(before.errorModel.settings.parameters.sag_deg,.1)
})
test('switching model or tool removes the previous profile without clearing unrelated fields',()=>{
  const before={errorModel:{modelVersion:'iscwsa',settings:{uncertainty_model:{type:'iscwsa'},error_model:'old',tool_error_parameters:{OLD:1},tool_model_parameters:{speed:5},header:{latitude:35}}}}
  const tool=structuredClone(before);tool.errorModel.settings.error_model='new';tool.errorModel.settings.tool_error_parameters={};tool.errorModel.settings.tool_model_parameters={}
  assert.deepEqual(engineeringConfigPatch(before,tool,'1'),{errorModel:{settings:{error_model:'new'}},$remove:[['errorModel','settings','tool_error_parameters','OLD'],['errorModel','settings','tool_model_parameters','speed']]})
  const model={errorModel:{modelVersion:'constant_isotropic',settings:{uncertainty_model:{type:'constant_isotropic',sigma_m:.5}}}}
  const patch=engineeringConfigPatch(before,model,'1')
  assert.deepEqual(patch.errorModel,{modelVersion:'constant_isotropic',settings:{uncertainty_model:{type:'constant_isotropic',sigma_m:.5}}})
  assert.deepEqual(patch.$remove,[['errorModel','settings','error_model'],['errorModel','settings','tool_error_parameters'],['errorModel','settings','tool_model_parameters'],['errorModel','settings','header']])
})
