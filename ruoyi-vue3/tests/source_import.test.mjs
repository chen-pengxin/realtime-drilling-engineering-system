import test from 'node:test'
import assert from 'node:assert/strict'
import {initialSourceState,sourceConfirmation,sourceDatasets,parsedSourceRole} from '../src/utils/sourceImport.js'

test('a new prototype remains a draft while unchanged file state is retained',()=>{
 const row={reviewData:{metadata:{engineering:{phase:'PROTOTYPE'}}}}
 assert.equal(initialSourceState(row,{file_usage_state:'ACTIVE',file_unchanged:false}),'DRAFT')
 assert.equal(initialSourceState(row,{file_usage_state:'ACTIVE',file_unchanged:true}),'ACTIVE')
})
test('confirmation preserves source revision, file edition and neighbor edits separately',()=>{
 const row={reviewData:{metadata:{engineering:{outcome_name:'F-2 rev#2',series_name:'F-2',business_revision:'rev#2',phase:'PLAN'}}},role:'ENGINEERING_REPORT',kind:'DESIGN',displayName:'F-2_工程设计_7',editionNo:7,fileState:'ACTIVE',revisionReason:'修订'}
 const payload=sourceConfirmation(row,{block:'15/9',field:'Volve F',well:'F-2',wellbore:'F-2',neighbor_candidates:['F-1 B'],neighbors_edited:true})
 assert.equal(payload.business_revision,'rev#2');assert.equal(payload.file_edition_no,7)
 assert.equal(payload.document_scope,'WELLBORE');assert.equal(payload.activate_trajectory,true)
 assert.deepEqual(payload.neighbor_candidates,['F-1 B']);assert.equal(payload.neighbors_edited,true)
})
test('a survey that also supplies measurements is reviewed once while other logs remain separate',()=>{
  const survey={extraction_id:10,locator:'legacy:table:15:header:2',row_count:249,kind:'ACTUAL',reference:{}}
  const result=sourceDatasets({extractions:[survey],metadata:{business_measurements:{catalogue:[
    {locator:'legacy:table:15',point_count:249},{locator:'legacy:table:30',point_count:5,name:'仪器测量'}
  ]}}})
  assert.equal(result.length,2)
  assert.equal(result[0],survey)
  assert.equal(result[1].measurement_locator,'legacy:table:30')
})


test('a typed drilling report keeps its purpose when it also has survey stations',()=>{
 assert.equal(parsedSourceRole('PRODUCTION_DATA','ACTUAL','report.xml'),'PRODUCTION_DATA')
 assert.equal(parsedSourceRole('WELL_SUMMARY','ACTUAL','completion.xlsx'),'WELL_SUMMARY')
 assert.equal(parsedSourceRole('CEMENTING_DATA','ACTUAL','cement.csv'),'CEMENTING_DATA')
})
test('unclassified exchange files still use trajectory kind as a fallback',()=>{
 assert.equal(parsedSourceRole('REFERENCE','ACTUAL','survey.xml'),'TRAJECTORY_DATA')
 assert.equal(parsedSourceRole('','DESIGN','plan.xml'),'ENGINEERING_REPORT')
})
