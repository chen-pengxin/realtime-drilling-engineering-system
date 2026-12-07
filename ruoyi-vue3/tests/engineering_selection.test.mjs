import test from 'node:test'
import assert from 'node:assert/strict'
import {catalogWellbores, selectedWellbore, selectionStatus, rememberedWellbore, wellboreStates, wellboreStatusLabel} from '../src/utils/engineeringSelection.js'

test('flat catalog supplies the complete ancestry without changing source nodes',()=>{
  const nodes=[{node_id:1,node_type:'BLOCK',block_id:11,node_name:'区块'},
    {node_id:2,parent_id:1,node_type:'WELL_GROUP',well_group_id:21,node_name:'井场'},
    {node_id:3,parent_id:2,node_type:'WELL',well_id:31,node_name:'井'},
    {node_id:4,parent_id:3,node_type:'WELLBORE',well_id:31,wellbore_id:41,node_name:'分支',engineering_status:'DRILLING'}]
  const snapshot=structuredClone(nodes),[row]=catalogWellbores(nodes)
  assert.equal(row.block_name,'区块');assert.equal(row.well_group_id,21)
  assert.equal(row.well_group_name,'井场');assert.equal(row.well_name,'井');assert.equal(row.wellbore_name,'分支')
  assert.deepEqual(nodes,snapshot)
})
test('empty, removed and cross-field selections never substitute another wellbore',()=>{
  const rows=[{wellbore_id:1,well_group_id:2},{wellbore_id:2,well_group_id:3,owner_well_group_id:2}]
  assert.equal(selectedWellbore(rows,null,2),undefined)
  assert.equal(selectedWellbore(rows,99,2),undefined)
  assert.equal(selectedWellbore(rows,1,3),undefined)
  assert.equal(selectedWellbore(rows,2,2),rows[1])
})
test('status filter preserves unknown construction status and handles unstarted designs',()=>{
  assert.equal(selectionStatus({engineering_status:'UNPLANNED'}),'PLANNED')
  assert.equal(selectionStatus({engineering_status:'UNKNOWN'}),'UNKNOWN')
  assert.equal(selectionStatus({engineering_status:'COMPLETED'}),'COMPLETED')
  assert.equal(selectionStatus({engineering_status:'SUSPENDED'}),'DRILLING')
  assert.equal(selectionStatus({engineering_status:'ABANDONED'}),'COMPLETED')
  assert.deepEqual(wellboreStates.map(s=>s.label),['设计井','正钻井','已钻井'])
  assert.equal(wellboreStatusLabel({engineering_status:'ABANDONED'}),'已钻井')
  assert.equal(wellboreStatusLabel({engineering_status:'UNKNOWN'}),'—')
})

test('remembered selection is revalidated against current accessible bores and status',()=>{
  const completed={wellbore_id:41,well_group_id:21,engineering_status:'COMPLETED'}
  const rows=[completed,{wellbore_id:42,engineering_status:'UNKNOWN'}]
  assert.equal(rememberedWellbore(rows,'{"wellboreId":41}'),completed)
  assert.equal(rememberedWellbore(rows,'{"wellboreId":99}'),undefined)
  assert.equal(rememberedWellbore(rows,'{"wellboreId":42}'),undefined)
  for(const cookie of [undefined,'invalid','null','{}','{"wellboreId":-1}'])assert.equal(rememberedWellbore(rows,cookie),undefined)
})
