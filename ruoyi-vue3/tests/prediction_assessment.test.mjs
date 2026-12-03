import test from 'node:test'
import assert from 'node:assert/strict'
import {predictionAssessment,predictionDistances} from '../src/utils/predictionAssessment.js'
test('plane selection, thresholds and rod windows are independent configuration',()=>{
 const first=predictionAssessment(),other=predictionAssessment()
 first.planes.normal.enabled=false
 assert.equal(other.planes.normal.enabled,true)
 const configured=predictionAssessment({trendRods:5,controlRods:2,planes:{horizontal:{enabled:true,thresholdM:12},normal:{enabled:false}}})
 assert.equal(configured.planes.horizontal.thresholdM,12)
 assert.equal(configured.planes.normal.enabled,false)
 assert.equal(configured.planes.vertical.enabled,false)
 assert.deepEqual(predictionDistances({sensorOffsetM:10,trajectoryAssessment:configured}),{zero:10,control:18,trend:45})
})
