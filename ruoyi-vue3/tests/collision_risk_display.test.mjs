import test from 'node:test'
import assert from 'node:assert/strict'
import {mergeRiskSegments,insertRiskBoundaries,evaluationNotice,collisionFailureNotice,combinedRiskLevel,predictedNetworkRisk} from '../src/utils/collisionRiskDisplay.js'

test('a safe forecast cannot override an actual hazard and missing evidence cannot imply safety',()=>{
 assert.equal(combinedRiskLevel('RED','BLUE'),'RED')
 assert.equal(combinedRiskLevel('ORANGE','RED'),'RED')
 assert.equal(combinedRiskLevel('BLUE','BLUE'),'BLUE')
 assert.equal(combinedRiskLevel('UNKNOWN','BLUE'),'UNKNOWN')
 assert.equal(combinedRiskLevel('BLUE','UNKNOWN'),'UNKNOWN')
 assert.equal(combinedRiskLevel('RED','UNKNOWN'),'RED')
 assert.equal(combinedRiskLevel('BLUE',null),'BLUE')
})
test('forecast risk requires complete current evidence and uses only future measured-depth rows',()=>{
 const result={status:'COMPLETED',input_is_current:true,results:[{neighbor_well_id:2,profile:[{md:90,risk_level:'RED',sf:.1},{md:110,risk_level:'BLUE',sf:4}]}]}
 assert.equal(predictedNetworkRisk(result,100).level,'BLUE')
 for(const invalid of [{...result,status:'INCOMPLETE'},{...result,input_is_current:false},{...result,failed_pairs:[{reason:'missing'}]}])assert.equal(predictedNetworkRisk(invalid,100),null)
 const unknown={...result,results:[{profile:[{md:110,risk_level:'UNKNOWN'},{md:120,risk_level:'BLUE'}]}]}
 assert.equal(predictedNetworkRisk(unknown,100),null)
 result.results[0].profile.push({md:120,operating_risk_level:'RED',sf:.8})
 assert.equal(predictedNetworkRisk(result,100).level,'RED')
 assert.equal(predictedNetworkRisk(result,null),null)
})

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
 assert.equal(evaluationNotice({evaluation_state:'NO_NEIGHBORS'}),'')
 assert.equal(collisionFailureNotice({evaluation_state:'NO_NEIGHBORS',network:{failed_pairs:[{reason:'历史井对失败'}]}}),'')
})

test('a completed current scan clears old failed-job notices and pending repairs suppress old errors',()=>{
 const jobs=[{stage:'COLLISION',status:'INCOMPLETE',result_json:'{"message":"旧任务失败"}'}]
 assert.equal(collisionFailureNotice({network:{status:'COMPLETED',input_is_current:true,failed_pairs:[]},jobs}),'')
 assert.equal(collisionFailureNotice({evaluation_state:'QUEUED',network:{status:'INCOMPLETE',failed_pairs:[{reason:'缺少明细'}]},jobs}),'')
 assert.equal(collisionFailureNotice({network:{status:'COMPLETED',input_is_current:false},jobs}),'旧任务失败')
})
test('incomplete pairs retain concrete reasons and malformed job results do not break the page',()=>{
 const failed_pairs=[{reason:'防碰明细块缺失'},{reason:'防碰明细块缺失'},{reason:'坐标无效'}]
 assert.equal(collisionFailureNotice({network:{status:'INCOMPLETE',failed_pairs}}),'3 个井对评价未完成：防碰明细块缺失；坐标无效')
 assert.match(collisionFailureNotice({jobs:[{stage:'COLLISION',status:'FAILED',result_json:'invalid'}]}),/检查输入及工程配置/)
})
