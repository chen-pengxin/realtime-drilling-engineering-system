import test from 'node:test'
import assert from 'node:assert/strict'
import {initialSourceState,sourceConfirmation,sourceDatasets,sourceImportCategories,parsedSourceRole,neighborOptionLabel,normalizeSourceIdentity} from '../src/utils/sourceImport.js'

test('legacy identities normalize at the input boundary without changing raw evidence',()=>{
 const input={well_group:' ',site:'井组A',administrative_location:'盐池',northing:100,offset_north:3,rows:[['site','A']]}
 const result=normalizeSourceIdentity(input)
 assert.deepEqual(result,{well_group:'井组A',location:'盐池',northing:100,offset_north:3,rows:[['site','A']]})
 assert.equal(input.site,'井组A')
 assert.deepEqual(normalizeSourceIdentity(result),result)
})

test('conflicting source labels remain evidence for review',()=>{
 const result=normalizeSourceIdentity({well_group:'井场A',site:'井场B'})
 assert.equal(result.well_group,'井场A');assert.equal(Object.hasOwn(result,'site'),false)
 assert.deepEqual(result.field_alias_conflicts,[{field:'well_group',canonical_value:'井场A',source_key:'site',source_value:'井场B'}])
 assert.deepEqual(normalizeSourceIdentity(result),result)
})

test('confirmation sends one canonical field name and no redundant site alias',()=>{
 const row={role:'TRAJECTORY_DATA',reviewData:{},displayName:'测斜',editionNo:1,fileState:'ACTIVE'}
 const request=sourceConfirmation(row,{block:'区块A',well_group:'井组A',well:'井1',wellbore:'主井眼'})
 assert.equal(request.well_group,'井组A')
 assert.equal(Object.hasOwn(request,'site'),false)
 assert.equal(Object.hasOwn(request,'field'),false)
})

test('a new prototype remains a draft while unchanged file state is retained',()=>{
 const row={reviewData:{metadata:{engineering:{phase:'PROTOTYPE'}}}}
 assert.equal(initialSourceState(row,{file_usage_state:'ACTIVE',file_unchanged:false}),'DRAFT')
 assert.equal(initialSourceState(row,{file_usage_state:'ACTIVE',file_unchanged:true}),'ACTIVE')
})
test('confirmation preserves source revision, file edition and neighbor edits separately',()=>{
 const row={reviewData:{metadata:{engineering:{outcome_name:'F-2 rev#2',series_name:'F-2',business_revision:'rev#2',phase:'PLAN'}}},role:'ENGINEERING_REPORT',kind:'DESIGN',displayName:'F-2_工程设计_7',editionNo:7,fileState:'ACTIVE',revisionReason:'修订'}
 const payload=sourceConfirmation(row,{block:'15/9',well_group:'Volve F',well:'F-2',wellbore:'F-2',neighbor_candidates:['F-1 B'],neighbors_edited:true})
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
  assert.deepEqual(result[0],{...survey,label:'实际轨迹测斜数据'})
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


test('design nodes and detailed stations use the system category names',()=>{
 const items=sourceDatasets({metadata:{engineering_tables:{locators:{design_nodes:'table:3'}}},extractions:[{extraction_id:1,locator:'table:3',kind:'DESIGN'},{extraction_id:2,locator:'table:4',kind:'DESIGN'}]})
 assert.deepEqual(items.map(i=>i.label),['设计轨道节点数据','设计轨道详细数据'])
})
test('one original sends every selected business purpose',()=>{
 const row={role:'PRODUCTION_DATA',roles:['PRODUCTION_DATA','TRAJECTORY_DATA'],reviewData:{},displayName:'日报',editionNo:1,fileState:'ACTIVE'}
 const request=sourceConfirmation(row,{block:'区块A',well_group:'井场A',well:'井1',wellbore:'主井眼'})
 assert.deepEqual(request.document_roles,['PRODUCTION_DATA','TRAJECTORY_DATA'])
})
test('neighbor labels distinguish common main-bore names',()=>{
 const a={block_name:'区块A',well_group_name:'井场A',well_name:'井1',wellbore_name:'主井眼'}
 const b={...a,well_name:'井2'}
 assert.equal(neighborOptionLabel(a),'区块A / 井场A / 井1 / 主井眼')
 assert.notEqual(neighborOptionLabel(a),neighborOptionLabel(b))
})


test('independent MWD tables use the system parameter category',()=>{
 const result=sourceDatasets({metadata:{business_measurements:{catalogue:[{locator:'sheet:仪器记录',name:'随钻测量数据',point_count:12}]}}})
 assert.equal(result[0].label,'钻井参数数据')
 assert.equal(result[0].source_table_name,'随钻测量数据')
})

test('well history imports both full surveys and activates one source per wellbore',()=>{
 const reviewData={extractions:[
  {extraction_id:5,kind:'ACTUAL',locator:'table:1:header:1',row_count:295,reference:{survey_source:'SURVEY_RECORD',survey_source_label:'测斜记录 · 无线随钻',source_tables:['table:1','table:2']}},
  {extraction_id:6,kind:'ACTUAL',locator:'table:3:log-survey',row_count:35,reference:{survey_source:'DRILLING_LOG',survey_source_label:'钻井日志 · 测斜点'}}
 ],metadata:{business_measurements:{catalogue:[{locator:'table:2',point_count:38}]}}}
 const tables=sourceDatasets(reviewData)
 assert.deepEqual(tables.map(t=>t.label),['测斜记录 · 无线随钻','钻井日志 · 测斜点'])
 const reviewItems=tables.map(t=>({selected_extraction_id:t.extraction_id,reference:t.reference,block:'F',well_group:'01',well:'测试井',wellbore:'主井眼'}))
 const row={reviewItems,reviewData,fileState:'ACTIVE',role:'WELL_SUMMARY'}
 const confirmed=()=>reviewItems.map(entry=>sourceConfirmation(row,entry,true))
 assert.deepEqual(confirmed().map(x=>x.activate_trajectory),[true,false])
 row.currentSurveyId=6
 assert.deepEqual(confirmed().map(x=>x.activate_trajectory),[false,true])
 assert.deepEqual(confirmed().map(x=>x.outcome_name),tables.map(t=>t.label))
 reviewItems[0].wellbore='侧钻'
 assert.deepEqual(confirmed().map(x=>x.activate_trajectory),[true,true])
 row.fileState='DRAFT'
 assert.deepEqual(confirmed().map(x=>x.activate_trajectory),[false,false])
})

test('a complete simulation snapshot is explicit and unrelated imports stay automatic',()=>{
 const form={block:'F',well_group:'01',well:'测试井',wellbore:'主井眼'}
 const row={fileState:'ACTIVE',role:'TRAJECTORY_DATA'}
 assert.equal(sourceConfirmation(row,form).full_snapshot,undefined)
 assert.equal(sourceConfirmation(row,{...form,full_snapshot:true}).full_snapshot,true)
})


test('confirmation lists each parsed trajectory table once and keeps separate business records',()=>{
 const metadata={engineering_tables:{locators:{design_nodes:'nodes'}}}
 const review={metadata,import_categories:[{key:'design_nodes',count:11},{key:'targets',count:6},{key:'borehole_diameters',count:92}],
   extractions:[{extraction_id:1,locator:'nodes',kind:'DESIGN',row_count:11},{extraction_id:2,locator:'detail',kind:'DESIGN',row_count:119}]}
 assert.deepEqual(sourceImportCategories(review),[
   {key:'targets',label:'靶区数据',count:6},{key:'borehole_diameters',label:'井径',count:92},
   {key:'trajectories',label:'轨迹版本',count:null}
 ])
 assert.deepEqual(sourceDatasets(review).map(({label,row_count})=>[label,row_count]),[['设计轨道节点数据',11],['设计轨道详细数据',119]])
})
