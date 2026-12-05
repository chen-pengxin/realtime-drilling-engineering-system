import test from 'node:test'
import assert from 'node:assert/strict'
import {mergeRiskSegments,insertRiskBoundaries,evaluationNotice} from '../src/utils/collisionRiskDisplay.js'

test('overlapping well pairs always display the highest engineering risk regardless of order',()=>{
 const segments=[{start_md:0,end_md:100,risk_level:'YELLOW'},{start_md:20,end_md:60,risk_level:'RED'},{start_md:40,end_md:80,risk_level:'ORANGE'}]
 const expected=[{start_md:0,end_md:20,risk_level:'YELLOW'},{start_md:80,end_md:100,risk_level:'YELLOW'},{start_md:60,end_md:80,risk_level:'ORANGE'},{start_md:20,end_md:60,risk_level:'RED'}]
 assert.deepEqual(mergeRiskSegments(segments),expected)
 assert.deepEqual(mergeRiskSegments([...segments].reverse()),expected)
})
test('short intervals retain exact display endpoints and isolated red evaluation points',()=>{
 const segments=[{start_md:40.25,end_md:40.75,risk_level:'ORANGE'},{start_md:50,end_md:50,risk_level:'RED'}]
 const points=[{md:0,north:0,east:0,tvd:0,azimuth:359,inclination:0},{md:100,north:100,east:50,tvd:100,azimuth:1,inclination:30}]
 const result=insertRiskBoundaries(points,segments)
 assert.deepEqual(result.map(p=>p.md),[0,40.25,40.75,50,100])
 assert.equal(result[3].azimuth,0);assert.equal(result[3].north,50)
 assert.equal(points.length,2);assert(mergeRiskSegments(segments).some(s=>s.risk_level==='RED'&&s.start_md===s.end_md))
})
test('a history record without an active job never claims that computation is running',()=>{
 assert.match(evaluationNotice({evaluation_state:'REVIEW_REQUIRED'}),/等待自动补评/)
 assert.doesNotMatch(evaluationNotice({evaluation_state:'REVIEW_REQUIRED'}),/正在|排队/)
 assert.match(evaluationNotice({evaluation_state:'RUNNING'}),/正在计算/)
 assert.match(evaluationNotice({evaluation_state:'NOT_SCHEDULED'}),/检查自动评价设置和输入条件/)
})
