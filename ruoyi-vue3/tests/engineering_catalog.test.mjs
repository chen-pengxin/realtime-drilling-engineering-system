import test from 'node:test'
import assert from 'node:assert/strict'
import { catalogPath, catalogCreationTarget, catalogAccess, catalogFileTargetAllowed, catalogUploadError, catalogBoreConflict } from '../src/utils/engineeringCatalog.js'

test('locked bore import rejects another branch but accepts source aliases and well summaries',()=>{
  assert.match(catalogBoreConflict('WELLBORE','F-1 B','F-1 A'),/不一致/)
  assert.equal(catalogBoreConflict('WELLBORE','15\/9-F-15A','F-15 A'),'')
  assert.equal(catalogBoreConflict('WELL','F-1 B',''),'')
  assert.equal(catalogBoreConflict('WELLBORE','','F-1 A'),'')
})

const block={node_id:-1000000000001,node_type:'BLOCK',block_id:1,node_name:'测试区块'}
const field={node_id:-2000000000001,parent_id:block.node_id,node_type:'WELL_GROUP',well_group_id:1,node_name:'测试井场'}
const well={node_id:11,parent_id:field.node_id,node_type:'WELL',well_id:21,well_group_id:1,node_name:'测试井'}
const bore={node_id:12,parent_id:well.node_id,node_type:'WELLBORE',well_id:21,wellbore_id:31,well_group_id:1,node_name:'主井眼'}
const nodes=[block,field,well,bore]

test('new wells use the selected field and capture its full path',()=>{
  const target=catalogCreationTarget(field,nodes,'WELL')
  assert.equal(target.wellGroupId,1)
  assert.equal(target.parentId,field.node_id)
  assert.deepEqual(target.path.map(n=>n.node_type),['BLOCK','WELL_GROUP'])
  const originalName=target.path[1].node_name
  field.node_name='后续变更'
  assert.equal(target.path[1].node_name,originalName)
  field.node_name='测试井场'
})
test('all creation levels require the right parent',()=>{
  assert.equal(catalogCreationTarget(block,nodes,'WELL_GROUP').blockId,1)
  assert.equal(catalogCreationTarget(well,nodes,'WELLBORE').parentId,11)
  assert.equal(catalogCreationTarget(bore,nodes,'PLAN').parentId,12)
  assert.equal(catalogCreationTarget(bore,nodes,'SURVEY').parentId,12)
  assert.throws(()=>catalogCreationTarget(field,nodes,'WELLBORE'))
  assert.throws(()=>catalogCreationTarget(null,nodes,'WELL'))
})
test('missing and cross-field ancestry cannot create an orphan',()=>{
  assert.throws(()=>catalogCreationTarget(field,[field],'WELL'))
  assert.throws(()=>catalogCreationTarget({...well,well_group_id:2},nodes,'WELLBORE'))
})
test('circular input terminates with an error rather than freezing the page',()=>{
  assert.throws(()=>catalogPath({...well,parent_id:well.node_id},nodes),/循环/)
  assert.deepEqual(catalogPath(bore,nodes).map(n=>n.node_type),['BLOCK','WELL_GROUP','WELL','WELLBORE'])
})

test('field files can be managed without granting permission to create wells',()=>{
  const access=catalogAccess(field,['drilling:well:list','drilling:file:list','drilling:file:add'])
  assert.equal(access.attach,true)
  assert.equal(access.upload,false)
  assert.equal(access.writeData,false)
  assert.equal(catalogFileTargetAllowed(field),true)
  assert.equal(catalogFileTargetAllowed({node_type:'INBOX',status:'ACTIVE'}),true)
  assert.equal(catalogFileTargetAllowed(block),true)
})
test('read-only accounts keep viewing and export access without version writes',()=>{
  const access=catalogAccess(bore,['drilling:well:list','drilling:file:list'])
  assert.equal(access.readFiles,true)
  assert.equal(access.readData,true)
  for(const key of ['attach','upload','writeData','renameFile'])assert.equal(access[key],false)
  const dataOnly=catalogAccess(bore,['drilling:well:list'])
  assert.equal(dataOnly.readData,true)
  assert.equal(dataOnly.readFiles,false)
})
test('file mutations require their own permissions and readable file context',()=>{
  assert.equal(catalogAccess(bore,['drilling:well:survey:import']).upload,false)
  assert.equal(catalogAccess(bore,['drilling:file:list','drilling:well:survey:import']).upload,true)
  assert.equal(catalogAccess(bore,['drilling:file:list','drilling:file:upload']).renameFile,true)
  assert.equal(catalogAccess(bore,['drilling:file:list','drilling:file:add']).renameFile,false)
})
test('reference and archived objects remain read-only even for an administrator',()=>{
  for(const node of [{...bore,properties:{reference_only:true}},{...bore,status:'ARCHIVED'}]){
    const access=catalogAccess(node,['*:*:*'])
    for(const key of ['attach','upload','writeData','renameFile'])assert.equal(access[key],false)
    assert.equal(access.readFiles,true)
    assert.ok(catalogUploadError(node,'REFERENCE',''))
  }
})
test('hierarchical imports stage downstream associations and still require trajectory classification',()=>{
  assert.equal(catalogUploadError(field,'ENGINEERING_REPORT',''),'')
  assert.equal(catalogUploadError(field,'REFERENCE',''),'')
  for(const parent of [block,field,well]){
    assert.equal(catalogUploadError(parent,'TRAJECTORY_DATA','ACTUAL'),'')
    assert.equal(catalogUploadError(parent,'TRAJECTORY_DATA','DESIGN'),'')
    assert.ok(catalogUploadError(parent,'TRAJECTORY_DATA',''))
  }
  assert.ok(catalogUploadError(bore,'TRAJECTORY_DATA',''))
  assert.equal(catalogUploadError(bore,'TRAJECTORY_DATA','ACTUAL'),'')
  assert.ok(catalogUploadError({...bore,node_type:'PLAN'},'TRAJECTORY_REPORT','ACTUAL'))
  assert.equal(catalogUploadError({...bore,node_type:'SURVEY'},'TRAJECTORY_DATA','ACTUAL'),'')
})
