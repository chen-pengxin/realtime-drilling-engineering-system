import test from 'node:test'
import assert from 'node:assert/strict'
import {equipmentColumns,flatColumns,motorDiameters,motorConnections,toolGroupTabs,trainingDatasetColumns} from '../src/views/drilling/basic/survey/equipmentColumns.js'
import {neighborObstacleDomains,standardObstacleScene} from '../src/utils/replanningScenarios.js'
test('motor diameter, bend and full designation remain independent engineering fields',()=>{
 const keys=flatColumns(equipmentColumns.motors).map(c=>c.key)
 for(const k of ['outer_diameter_mm','bend_angle_deg','model','upper_connection','lower_connection','hole_size_in'])assert(keys.includes(k))
 assert(motorDiameters.includes(185));assert(!motorDiameters.includes(1.25))
})
test('standard motor connections preserve the alternative threads at both ends',()=>{
 assert.deepEqual(motorConnections(185),{upper:['NC50'],lower:['4 1/2 REG','6 5/8 REG'],hole:'8 3/8～9 7/8'})
 assert.deepEqual(motorConnections(244),{upper:['6 5/8 REG','7 5/8 REG'],lower:['6 5/8 REG','7 5/8 REG'],hole:'12 1/4～17 1/2'})
})
test('engineering tables expose mud and drilling log groups while tools stay ordered under one tab',()=>{
 assert.deepEqual(toolGroupTabs.map(item=>item[0]),['bha_runs','stabilizers','motors','bits'])
 assert(equipmentColumns.mud_performance.some(c=>c.key==='sample_date'))
 assert.equal(equipmentColumns.drilling_logs.at(-1).key,'drilling_mode')
})
test('training dataset columns follow the generated one metre record contract',()=>{
 const keys=trainingDatasetColumns.map(column=>column.key)
 assert.deepEqual(keys.slice(0,11),['index','md','inclination','azimuth','tvd','north','east','horizontal_displacement','translation_azimuth','apparent_horizontal_length','toolface_deg'])
 for(const key of ['drilling_mode','formation_description','motor_type','motor_specification','motor_bend_angle','drilling_speed','mud_density','zero_length_m','cleaning_status','cleaning_note'])assert(keys.includes(key))
})
test('neighbor projected envelopes cover the span between sparse surveys',()=>{
 const circles=neighborObstacleDomains([{points:[{north:50,east:-20},{north:50,east:20}]}],5)
 assert.equal(circles[0].radius_m,5)
 assert.equal(standardObstacleScene({north:0,east:0},{north:100,east:0},circles).scene,'COLLISION')
 assert.equal(standardObstacleScene({north:0,east:0},{north:100,east:0},[]).scene,'DEVIATION')
})

test('distant long neighbor segments cannot become artificial oversized obstacles',()=>{
 const domains=neighborObstacleDomains([{points:[{north:1,east:30},{north:99,east:30}]}],5)
 assert.equal(standardObstacleScene({north:0,east:0},{north:100,east:0},domains).scene,'DEVIATION')
})
