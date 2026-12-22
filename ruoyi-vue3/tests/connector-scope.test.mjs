import {test} from 'node:test'
import assert from 'node:assert/strict'
import {connectorScopeOptions,connectorScopeParams,connectorGroups} from '../src/views/drilling/centers/connectors/connectorScope.js'

test('all four engineering levels remain independently selectable',()=>{
 const nodes=[{node_id:1,node_type:'BLOCK',block_id:10,node_name:'B'},
 {node_id:2,parent_id:1,node_type:'WELL_GROUP',well_group_id:20,node_name:'G'},
 {node_id:3,parent_id:2,node_type:'WELL',well_id:30,node_name:'W'},
 {node_id:4,parent_id:3,node_type:'WELLBORE',wellbore_id:40,node_name:'WB'},
 {node_id:5,parent_id:4,node_type:'SURVEY',node_name:'V'},
 {node_id:6,parent_id:2,node_type:'WELL',well_id:31,node_name:'archived',status:'ARCHIVED'}]
 let option=connectorScopeOptions(nodes)[0]
 for(const [type,id,key] of [['BLOCK',10,'blockId'],['WELL_GROUP',20,'wellGroupId'],['WELL',30,'wellId'],['WELLBORE',40,'wellboreId']]){
  assert.equal(option.value,`${type}:${id}`);assert.deepEqual(connectorScopeParams(option.value),{[key]:id})
  if(option.children){assert.equal(option.children.length,1);option=option.children[0]}
 }
 assert.deepEqual(connectorScopeParams(null),{})
 for(const value of ['WELL:1 OR 1=1','BLOCK:0','WELLBORE:NaN'])assert.deepEqual(connectorScopeParams(value),{})
})
test('batch operations use the owning group for every selected connector',()=>{
 assert.deepEqual([...connectorGroups([{record_key:'1',well_group_id:71},{record_key:'2',well_group_id:95},{record_key:'3',well_group_id:71}],12)],[[71,['1','3']],[95,['2']]])
 assert.throws(()=>connectorGroups([{record_key:'1'}],null))
})
