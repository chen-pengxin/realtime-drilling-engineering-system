import test from 'node:test'
import assert from 'node:assert/strict'
import {initialSourceState,sourceConfirmation} from '../src/utils/sourceImport.js'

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
