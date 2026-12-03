import test from 'node:test'
import assert from 'node:assert/strict'
import {alarmSelection,toggleAlarmPosition} from '../src/utils/alarmScope.js'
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
