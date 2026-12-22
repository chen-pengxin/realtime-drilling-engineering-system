import test from 'node:test'
import assert from 'node:assert/strict'
import {alarmSelection,normalizeAlarmPolicy,normalizeAlarmTone,toggleAlarmPosition} from '../src/utils/alarmScope.js'
import {predictionDistances} from '../src/utils/predictionAssessment.js'
test('longer alarm range includes every earlier position and can be shortened',()=>{
 assert.deepEqual(alarmSelection({alarmPositions:['NP']}),['MEASURED','BIT','NC','NP'])
 assert.deepEqual(alarmSelection({alarmPositions:['NC']}),['MEASURED','BIT','NC'])
 let p=toggleAlarmPosition({alarmPositions:[]},'NP',true)
 assert.deepEqual(p.alarmSources,['ACTUAL','PREDICTED'])
 p=toggleAlarmPosition(p,'NC',false);assert.deepEqual(p.alarmPositions,['MEASURED','BIT'])
 p=toggleAlarmPosition(p,'BIT',false);assert.deepEqual(p.alarmSources,['ACTUAL'])
 p=toggleAlarmPosition(p,'MEASURED',false);assert.deepEqual(p.alarmPositions,[]);assert.deepEqual(p.alarmSources,[])
})
test('legacy sources and disabled selection migrate without enabling an unselected range',()=>{
 assert.deepEqual(alarmSelection({alarmSources:['ACTUAL']}),['MEASURED'])
 assert.deepEqual(alarmSelection({alarmSources:['PREDICTED']}),['MEASURED','BIT','NC','NP'])
 assert.deepEqual(alarmSelection({alarmSources:[]}),[])
 assert.deepEqual(alarmSelection({alarmPositions:[]}),[])
 assert.throws(()=>alarmSelection({alarmPositions:['BAD']}));assert.throws(()=>alarmSelection({alarmPositions:['NP','NP']}))
})
test('alarm labels use actual shared forecast lengths without adding Nc to Np',()=>{
 const d=predictionDistances({sensorOffsetM:12,trajectoryAssessment:{rodLengthM:10,controlRods:2,trendRods:5}})
 assert.equal(d.zero,12);assert.equal(d.zero+d.control,32);assert.equal(d.zero+d.trend,62)
})
test('legacy null alarm selections and tones resolve to valid defaults while preserving configured rules',()=>{
 const policy=normalizeAlarmPolicy({alarmMinimumLevel:null,alarmTransitions:null,alarmRules:[{position:'NP',level:'RED',popup:false,sound:true,autoReplan:false,message:'风险提示'}]})
 assert.equal(normalizeAlarmPolicy().replanningSfThreshold,1.8)
 assert.equal(normalizeAlarmPolicy().replanningNpSfThreshold,1.9)
 assert.equal(normalizeAlarmPolicy().alarmNpSfThreshold,1.5)
 assert.equal('replanningCollisionPosition' in normalizeAlarmPolicy({replanningCollisionPosition:'NC'}),false)
 assert.equal(policy.alarmMinimumLevel,'YELLOW')
 assert.deepEqual(policy.alarmTransitions,['INITIAL','UPGRADE'])
 assert.equal(policy.alarmRules.length,12)
 assert.deepEqual(policy.alarmRules.find(row=>row.position==='NP'&&row.level==='RED'),{position:'NP',level:'RED',popup:false,sound:true,autoReplan:false,message:'风险提示'})
 assert.equal(normalizeAlarmTone(null),'TRIPLE')
 assert.equal(normalizeAlarmTone('LOW'),'LOW')
})
