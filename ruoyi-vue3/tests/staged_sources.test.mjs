import test from 'node:test'
import assert from 'node:assert/strict'
import {isUnconfirmedSource,displayedFileState,stagedSourceRow} from '../src/utils/stagedSources.js'

test('pending files are drafts even if an older upload stored ACTIVE',()=>{
  const pending={source_id:4,file_usage_state:'ACTIVE',confirmed_at:null}
  assert.equal(isUnconfirmedSource(pending),true)
  assert.equal(displayedFileState(pending),'DRAFT')
  assert.equal(displayedFileState({...pending,confirmed_at:'2026-12-12'}),'ACTIVE')
  assert.equal(isUnconfirmedSource({...pending,source_review_status:'CONFIRMED'}),false)
})
test('resume preserves the immutable source and cannot discard it on cancel',()=>{
  const file={source_id:4,node_id:12,original_name:'survey.csv',file_size:320,edition_no:2,document_roles:['TRAJECTORY_DATA','WELL_SUMMARY'],source_well_group_id:7}
  const row=stagedSourceRow(file,11,99)
  assert.equal(row.source.source_id,4)
  assert.equal(row.source.staged_new,false)
  assert.equal(row.uploadStatus,'SUCCESS')
  assert.equal(row.nodeId,12)
  assert.equal(row.editionNo,2)
  assert.equal(row.source.source_well_group_id,7)
  assert.deepEqual(row.roles,file.document_roles)
  assert.equal(file.staged_new,undefined)
})
