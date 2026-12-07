import test from 'node:test'
import assert from 'node:assert/strict'
import {isDrillingTarget,drillingTargets} from '../src/utils/drillingTarget.js'

test('only an explicitly drilling bore can receive a new forecast or replan',()=>{
  for(const status of ['COMPLETED','ABANDONED','PLANNED','UNPLANNED','UNKNOWN',undefined])
    assert.equal(isDrillingTarget({engineering_status:status}),false,status)
  assert.equal(isDrillingTarget({engineering_status:'DRILLING',well_status:'ACTIVE'}),true)
  assert.equal(isDrillingTarget({engineering_status:'SUSPENDED',well_status:'ACTIVE'}),true)
  assert.equal(isDrillingTarget(),false)
  for(const status of ['COMPLETED','ABANDONED','ARCHIVED'])
    assert.equal(isDrillingTarget({engineering_status:'DRILLING',well_status:status}),false)
})

test('a drilling sibling or linked offset does not authorize a completed bore',()=>{
  const rows=[
    {well_id:20,wellbore_id:59,owner_well_group_id:3,engineering_status:'COMPLETED'},
    {well_id:20,wellbore_id:24,owner_well_group_id:3,engineering_status:'DRILLING'},
    {well_id:21,wellbore_id:44,owner_well_group_id:8,context_well_group_id:3,engineering_status:'DRILLING'}
  ]
  assert.deepEqual(drillingTargets(rows,3).map(b=>b.wellbore_id),[24])
  assert.equal(rows.length,3,'target filtering must preserve historical and collision-neighbor records')
  assert.deepEqual(drillingTargets([rows[0]],3),[],'no fallback to a completed bore')
})
