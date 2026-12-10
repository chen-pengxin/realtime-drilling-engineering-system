import test from 'node:test'
import assert from 'node:assert/strict'
import {predictionAssessment,predictionDistances,replanningDeviation,updatePredictionWindows} from '../src/utils/predictionAssessment.js'
test('plane selection, thresholds and rod windows are independent configuration',()=>{
 const first=replanningDeviation(),other=replanningDeviation()
 first.planes.normal.enabled=false
 assert.equal(other.planes.normal.enabled,true)
 const configured=replanningDeviation({planes:{horizontal:{enabled:true,thresholdM:12},normal:{enabled:false}}})
 assert.equal(configured.planes.horizontal.thresholdM,12)
 assert.equal(configured.planes.normal.enabled,false)
 assert.equal(configured.planes.vertical.enabled,false)
 assert.equal(predictionAssessment({planes:configured.planes}).planes,undefined)
 assert.deepEqual(predictionDistances({sensorOffsetM:10,trajectoryAssessment:{trendRods:5,controlRods:2}}),{zero:10,control:18,trend:45})
})
test('trend defaults to 28 m while saved rod settings keep their length',()=>{
 assert.equal(predictionDistances().trend,28)
 assert.equal(predictionDistances({trajectoryAssessment:{trendRods:5}}).trend,45)
 assert.equal(predictionDistances({trajectoryAssessment:{trendRods:3,rodLengthM:9,trendMode:'RODS',trendLengthM:27}}).trend,27)
})
test('removing a displayed prediction window selects the longest remaining window',()=>{
 const reduced=updatePredictionWindows({},'enabledWindows',['ZERO','NC'])
 assert.deepEqual(reduced.displayWindows,['NC'])
 assert.deepEqual(updatePredictionWindows(reduced,'enabledWindows',['ZERO']).displayWindows,['ZERO'])
 const short=updatePredictionWindows({},'displayWindows',['ZERO'])
 assert.deepEqual(updatePredictionWindows(short,'enabledWindows',['ZERO','NC']).displayWindows,['ZERO'])
 assert.throws(()=>updatePredictionWindows({},'enabledWindows',[]))
 assert.throws(()=>updatePredictionWindows(reduced,'displayWindows',['NP']))
})
