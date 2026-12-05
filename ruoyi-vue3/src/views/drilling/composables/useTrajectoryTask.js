import {selectedWellbore} from '@/utils/engineeringSelection'
import {trajectoryIdentity,wellboresInField,engineeringName} from '@/utils/wellboreHierarchy'
import {computed,ref,shallowRef,watch,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {useRoute} from 'vue-router'
import {mergeWorkspaceDraft,workspaceLink,sharedWorkspace} from '@/utils/workspaceDraft'
import {listWellbores,boreVersions,trajectoryVersion,boreNeighbors,registry,downloadBlob,taskHistory,taskHistoryDetail} from '@/api/drillingRegistry'
import {useDrillingContext} from './useDrillingContext'
import {exportDrillingReport} from '@/api/drilling'
import {trajectoryColors} from '@/utils/trajectoryColors'
import {listTargets,listTrajectoryTargetPoints} from '@/api/engineeringLibrary'
import {bindTrajectoryTargets} from '@/utils/trajectoryTargets'
import {isEvaluationNeighbor,neighborChanges,hasIncompatibleNeighborSelection} from '@/utils/neighborSelection'
import {liveRequestMessage as readRequestMessage} from '@/utils/liveDrillingSelection'
import {isPlanningTarget,noPlanningTargetMessage,evaluationTrajectoryKind,drillingStageNotice} from '@/utils/drillingTarget'
import {latestUpdateQueue} from '@/utils/drillingUpdates'

export function useTrajectoryTask(task){
  const context=useDrillingContext(),route=useRoute(),bores=ref([]),boreId=ref(),versions=ref([]),versionId=ref(),detail=shallowRef(),design=shallowRef(),neighbors=ref([]),neighborDetails=shallowRef([]),busy=ref(false),result=shallowRef(),title=ref(task==='anticollision'?'防碰评价':'轨迹再规划'),historyOpen=ref(false),history=ref([])
  const workspaceDraft=ref(null),historySnapshot=shallowRef(null)
  const targetPoints=ref([]),designTargets=ref([])
  let targetSerial=0
  watch(detail,async value=>{
    const current=++targetSerial;targetPoints.value=[]
    if(!value?.wellbore_id||!value?.survey_version_id)return
    try{const kind=value.trajectory_kind||'ACTUAL',points=kind==='DESIGN'?await listTargets(context.fieldId.value,value.wellbore_id):await listTrajectoryTargetPoints(context.fieldId.value,value.wellbore_id,value.survey_version_id);if(!disposed&&current===targetSerial)targetPoints.value=bindTrajectoryTargets(kind,points||[])}
    catch(e){if(!disposed&&current===targetSerial)loadError.value='靶点读取失败：'+readRequestMessage(e)}
  })
  const listLoading=ref(false),versionLoading=ref(false),neighborLoading=ref(false),neighborRelationsLoaded=ref(false),loadError=ref(''),neighborError=ref('')
  const inputsLoading=computed(()=>listLoading.value||versionLoading.value||neighborLoading.value)
  const dataError=computed(()=>loadError.value||neighborError.value||(hasIncompatibleNeighborSelection(neighbors.value)?'已选邻井坐标基准不一致，请调整邻井关系':''))
  const silent={silentError:true},settled=promise=>promise.then(value=>({value}),error=>({error}))
  let serial=0,versionSerial=0,neighborSerial=0,disposed=false,hydrating=false,pendingSourceUpdate=null
  let designTargetSerial=0
  watch([context.fieldId,boreId],async([field,bore])=>{
    const current=++designTargetSerial;designTargets.value=[]
    if(!field||!bore)return
    try{const rows=await listTargets(field,bore);if(!disposed&&current===designTargetSerial)designTargets.value=bindTrajectoryTargets('DESIGN',rows||[])}
    catch(e){if(!disposed&&current===designTargetSerial)loadError.value='靶区读取失败：'+readRequestMessage(e)}
  })
  const parse=value=>typeof value==='string'?JSON.parse(value):value
  const bore=computed(()=>bores.value.find(b=>b.wellbore_id===boreId.value)),selectedVersion=computed(()=>versions.value.find(v=>v.survey_version_id===versionId.value))
  const targetBores=computed(()=>task==='replanning'?bores.value.filter(isPlanningTarget):bores.value)
  const targetEligible=computed(()=>task!=='replanning'||isPlanningTarget(bore.value))
  const targetNotice=computed(()=>task==='replanning'&&!listLoading.value?(!targetEligible.value&&bore.value?'当前井眼已结束施工，不参与再规划。可查看历史结果或作为防碰邻井。':!targetBores.value.length?noPlanningTargetMessage:''):'')
  const stageNotice=computed(()=>drillingStageNotice(bores.value))
  const referenceKind=computed(()=>['anticollision','replanning'].includes(task)?evaluationTrajectoryKind(bore.value):'ACTUAL')
  const humanName=engineeringName
  const wellLabel=b=>humanName(b?.well_name)||`井 ${humanName(b?.well_code)||'未命名'}`
  const wellboreLabel=b=>{const name=humanName(b?.wellbore_name||b?.wellbore_code);return name||'主井眼'}
  const label=b=>[humanName(b?.block_name)||'未注明区块',humanName(b?.field_name)||'未注明井场',wellLabel(b),wellboreLabel(b)].filter((part,index,all)=>part&&part!==all[index-1]).join(' / ')
  // Keep the task selector aligned with the engineering tree.  IDs are used
  // as option values while labels stay readable and never expose source
  // directory aliases.
  const wellboreOptions=computed(()=>{
    const blocks=new Map()
    for(const row of targetBores.value){
      if(String(row.well_code||'').startsWith('__ARCHIVED_ALIAS_'))continue
      const blockKey=String(row.block_id||'block'),fieldKey=String(row.field_id||'field'),wellKey=String(row.well_id)
      if(!blocks.has(blockKey))blocks.set(blockKey,{value:blockKey,label:humanName(row.block_name)||'未注明区块',children:new Map()})
      const block=blocks.get(blockKey)
      if(!block.children.has(fieldKey))block.children.set(fieldKey,{value:fieldKey,label:humanName(row.field_name)||'未注明井场',children:new Map()})
      const field=block.children.get(fieldKey)
      if(!field.children.has(wellKey))field.children.set(wellKey,{value:wellKey,label:wellLabel(row),children:[]})
      field.children.get(wellKey).children.push({value:String(row.wellbore_id),label:wellboreLabel(row)})
    }
    return [...blocks.values()].map(block=>({...block,children:[...block.children.values()].map(field=>({...field,children:[...field.children.values()]}))}))
  })
  const borePath=computed({
    get(){const row=bore.value;return row?[String(row.block_id||'block'),String(row.field_id||'field'),String(row.well_id),String(row.wellbore_id)]:[]},
    set(path){boreId.value=Array.isArray(path)&&path.length?Number(path[path.length-1]):undefined}
  })
  const selectedNeighbors=computed(()=>neighbors.value.filter(isEvaluationNeighbor))
  const baseTrajectories=computed(()=>[
    ...(detail.value?.stations?.length?[{...trajectoryIdentity(bore.value),id:'actual',survey_version_id:detail.value.survey_version_id,kind:detail.value.trajectory_kind||'ACTUAL',reference:detail.value.reference,focusPoint:detail.value.stations.at(-1),targetPoints:targetPoints.value,label:detail.value.trajectory_kind==='DESIGN'?'待钻设计轨迹':'实钻轨迹',versionLabel:`${label(bore.value)} · v${detail.value.version_no}`,points:detail.value.plot_stations||detail.value.stations,color:trajectoryColors[detail.value.trajectory_kind||'ACTUAL']}]:[]),
    ...(design.value?.stations?.length&&detail.value?.trajectory_kind!=='DESIGN'?[{...trajectoryIdentity(bore.value),id:'design',survey_version_id:design.value.survey_version_id,kind:'DESIGN',reference:design.value.reference,targetPoints:designTargets.value,label:'原始设计方案',versionLabel:`v${design.value.version_no}`,points:design.value.plot_stations||design.value.stations,color:trajectoryColors.DESIGN}]:[]),
    ...neighborDetails.value.map(v=>({...trajectoryIdentity(neighbors.value.find(n=>n.survey_version_id===v.survey_version_id)),id:`bore-${v.wellbore_id}`,kind:'NEIGHBOR',survey_version_id:v.survey_version_id,trajectory_kind:v.trajectory_kind||'ACTUAL',targetPoints:[],label:label(neighbors.value.find(n=>n.survey_version_id===v.survey_version_id)||{}),versionLabel:`v${v.version_no}`,points:v.plot_stations||v.stations,color:trajectoryColors.NEIGHBOR}))
  ])
  async function loadBores(){
    const p=context.fieldId.value,n=++serial;versionSerial++;neighborSerial++
    pendingSourceUpdate=null
    bores.value=[];versions.value=[];detail.value=null;design.value=null;result.value=null;neighbors.value=[];neighborDetails.value=[];workspaceDraft.value=null;historySnapshot.value=null;history.value=[]
    title.value=task==='anticollision'?'防碰评价':'轨迹再规划'
    loadError.value='';neighborError.value='';neighborRelationsLoaded.value=false;versionLoading.value=false;neighborLoading.value=false;listLoading.value=!!p
    if(!p)return
    loadHistoryForField(p)
    try{
      const savedRequest=settled(registry(p,`/workspace/${task}`,'get',undefined,undefined,silent))
      const available=await listWellbores(p,silent)
      if(disposed||n!==serial)return
      const rows=wellboresInField(available,p)
      bores.value=rows
      const savedResult=await savedRequest
      if(disposed||n!==serial)return
      listLoading.value=false
      const saved=savedResult.value
      let draft={}
      try{draft=parse(saved?.payload_json)||saved?.payload||{}}catch{ /* An unreadable saved draft cannot replace the current survey. */ }
      const shared=sharedWorkspace(route.query)
      if(shared)draft={...draft,...shared,surveyVersionId:Number(route.query.surveyVersionId)||draft.surveyVersionId,wellboreId:Number(route.query.wellboreId)||draft.wellboreId}
      const chosen=selectedWellbore(rows,context.selectedWellboreId.value,p)||(!context.selectedWellboreId.value&&route.query.wellboreId?selectedWellbore(rows,route.query.wellboreId,p):undefined)
      // Suppress only the synchronous assignment. Subsequent user selections
      // must load immediately, including while this first request is pending.
      hydrating=true;boreId.value=chosen?.wellbore_id;hydrating=false
      context.activeWellboreId.value=chosen?.wellbore_id||null
      if(chosen?.wellbore_id)localStorage.setItem('drilling.activeWellboreId',String(chosen.wellbore_id))
      title.value=shared?.title||saved?.title||(task==='anticollision'?'防碰评价':'轨迹再规划')
      const alert=route.query.alert==='collision'
      await loadVersions(alert?{surveyVersionId:route.query.referenceVersionId}:route.query.surveyVersionId?{surveyVersionId:Number(route.query.surveyVersionId)}:chosen?.wellbore_id===draft.wellboreId?draft:null)
      if(!disposed&&n===serial&&chosen?.wellbore_id===boreId.value)workspaceDraft.value=alert?null:draft
    }catch(e){if(n===serial&&!disposed)loadError.value=readRequestMessage(e,'井眼读取失败')}
    finally{if(n===serial&&!disposed){listLoading.value=false;if(pendingSourceUpdate){const update=pendingSourceUpdate;pendingSourceUpdate=null;sourceUpdates.push(update)}}}
  }
  async function loadVersions(draft){
    const p=context.fieldId.value,b=boreId.value,n=++versionSerial
    const valid=()=>!disposed&&n===versionSerial&&p===context.fieldId.value&&b===boreId.value
    neighborSerial++;versions.value=[];versionId.value=null;detail.value=null;design.value=null;result.value=null;historySnapshot.value=null;neighbors.value=[];neighborDetails.value=[]
    loadError.value='';neighborError.value='';neighborRelationsLoaded.value=false;versionLoading.value=!!(p&&b&&(task!=='replanning'||targetEligible.value));neighborLoading.value=false
    if(!p||!b||(task==='replanning'&&!targetEligible.value))return
    const designRequest=settled(boreVersions(p,b,'DESIGN',silent))
    const linksRequest=settled(boreNeighbors(p,b,silent))
    try{
      const vs=await boreVersions(p,b,referenceKind.value,silent)
      if(!valid())return
      versions.value=vs
      const current=vs.find(v=>Number(v.survey_version_id)===Number(draft?.surveyVersionId))||vs.find(v=>Number(v.is_active))||vs[0]
      versionId.value=current?.survey_version_id
      if(current){
        const row=await trajectoryVersion(p,current.survey_version_id,undefined,silent)
        if(!valid())return
        detail.value=row
      }
      versionLoading.value=false
      // Show the measured version before either auxiliary request completes.
      await Promise.all([
        loadCurrentDesign(p,designRequest,valid),
        loadNeighborRelations(linksRequest)
      ])
    }catch(e){if(valid())loadError.value='评价轨迹读取失败：'+readRequestMessage(e)}
    finally{if(valid())versionLoading.value=false}
  }
  async function loadCurrentDesign(p,request,valid){
    const response=await request
    if(!valid())return
    if(detail.value?.trajectory_kind==='DESIGN'){design.value=task==='replanning'?detail.value:null;return}
    if(response.error){loadError.value='设计版本读取失败：'+readRequestMessage(response.error);return}
    const selected=response.value.find(v=>Number(v.is_active))||response.value[0]
    await loadDesign(p,selected,valid)
  }
  async function loadDesign(p,selected,valid){
    if(!selected){if(valid())design.value=null;return}
    try{
      const target=detail.value?.quality_status==='READY'&&selected.quality_status==='READY'?versionId.value:undefined
      const row=await trajectoryVersion(p,selected.survey_version_id,target,silent)
      if(valid())design.value=row
    }catch(e){if(valid()){design.value=null;loadError.value='设计轨道读取失败：'+readRequestMessage(e)}}
  }
  async function loadDetail(options={}){
    const n=++versionSerial,p=context.fieldId.value,b=boreId.value,v=versionId.value
    const valid=()=>!disposed&&n===versionSerial&&p===context.fieldId.value&&b===boreId.value&&v===versionId.value
    neighborSerial++;if(!options.preserve){detail.value=null;design.value=null;neighborDetails.value=[];neighbors.value=[]}result.value=null;historySnapshot.value=null;loadError.value='';neighborError.value=''
    neighborRelationsLoaded.value=false;versionLoading.value=!!(p&&v);neighborLoading.value=false
    if(!p||!v)return
    const linksRequest=settled(boreNeighbors(p,b,silent))
    const designRequest=settled(boreVersions(p,b,'DESIGN',silent))
    try{
      const row=await trajectoryVersion(p,v,undefined,silent)
      if(!valid())return
      detail.value=row
      versionLoading.value=false
      await Promise.all([loadCurrentDesign(p,designRequest,valid),loadNeighborRelations(linksRequest)])
    }catch(e){if(valid())loadError.value='实钻轨迹读取失败：'+readRequestMessage(e)}
    finally{if(valid())versionLoading.value=false}
  }
  async function readNeighborDetails(p,v,valid){
    const rows=await Promise.all(selectedNeighbors.value.map(x=>settled(trajectoryVersion(p,x.survey_version_id,v,silent))))
    if(!valid())return
    neighborDetails.value=rows.filter(row=>!row.error).map(row=>row.value)
    if(rows.some(row=>row.error))neighborError.value='部分邻井轨迹读取失败，请刷新重试'
  }
  async function loadNeighborRelations(request){
    const n=++neighborSerial,p=context.fieldId.value,b=boreId.value,v=versionId.value
    const valid=()=>!disposed&&n===neighborSerial&&p===context.fieldId.value&&b===boreId.value&&v===versionId.value
    neighborLoading.value=true;neighborRelationsLoaded.value=false;neighborError.value='';neighborDetails.value=[]
    try{
      const response=await request
      if(!valid())return
      if(response.error){neighborError.value='邻井关系读取失败：'+readRequestMessage(response.error);return}
      neighbors.value=response.value.map(row=>({...row,selection_dirty:false}))
      neighborRelationsLoaded.value=true
      await readNeighborDetails(p,v,valid)
    }finally{if(valid())neighborLoading.value=false}
  }
  async function loadNeighborDetails(){
    const n=++neighborSerial,p=context.fieldId.value,b=boreId.value,v=versionId.value
    const valid=()=>!disposed&&n===neighborSerial&&p===context.fieldId.value&&b===boreId.value&&v===versionId.value
    neighborLoading.value=true;neighborDetails.value=[];result.value=null
    // A failed discovery must be retried before an empty selection is usable.
    if(!neighborRelationsLoaded.value){
      return loadNeighborRelations(settled(boreNeighbors(p,b,silent)))
    }
    neighborError.value=''
    try{await readNeighborDetails(p,v,valid)}finally{if(valid())neighborLoading.value=false}
  }
  function inputIssue(){
    if(inputsLoading.value)return '轨迹数据正在加载'
    if(!targetEligible.value)return targetNotice.value||'仅正钻井眼可执行预测和再规划'
    if(task==='replanning'&&historySnapshot.value)return '历史结果仅供查看，请刷新并选择正钻井眼后再规划'
    if(!detail.value)return '请选择实钻轨迹版本'
    if(detail.value.reference?.evaluation_eligibility==='BLOCKED')return detail.value.reference.evaluation_message||'请确认实钻版本的坐标基准'
    if(neighborError.value)return neighborError.value
    if(!neighborRelationsLoaded.value)return '邻井关系尚未读取'
    if(neighbors.value.some(row=>row.selection_dirty))return '请先保存邻井关系'
    if(hasIncompatibleNeighborSelection(neighbors.value))return '已选邻井坐标基准不一致，请调整邻井关系'
    return ''
  }
  async function saveNeighbors(){
    const changes=neighborChanges(neighbors.value)
    if(!changes.length)return
    if(changes.some(n=>n.versionPolicy==='PINNED'&&n.included&&!n.pinnedVersionId))return ElMessage.warning('请选择固定版本')
    const p=context.fieldId.value,b=boreId.value
    try{
      await registry(p,`/wellbores/${b}/neighbors`,'put',changes,undefined,silent)
      const rows=await boreNeighbors(p,b,silent)
      if(disposed||p!==context.fieldId.value||b!==boreId.value)return
      neighbors.value=rows.map(r=>({...r,selection_dirty:false}));result.value=null;neighborError.value='';neighborRelationsLoaded.value=true
      await loadNeighborDetails()
      window.dispatchEvent(new CustomEvent('drilling-neighbors-changed',{detail:{fieldId:p,wellboreId:b}}))
      ElMessage.success('邻井关系已保存')
    }catch(e){if(!disposed&&p===context.fieldId.value&&b===boreId.value)ElMessage.error(readRequestMessage(e,'保存失败'))}
  }
  async function save(payload={}){
    if(inputsLoading.value||!context.fieldId.value||!boreId.value||!versionId.value)throw new Error('请等待井眼和测斜版本加载完成后保存')
    let existing={};try{existing=parse(workspaceDraft.value?.payload_json)||workspaceDraft.value?.payload||workspaceDraft.value||{}}catch{}
    const merged=mergeWorkspaceDraft(existing,{wellboreId:boreId.value,surveyVersionId:versionId.value,neighbors:selectedNeighbors.value.map(n=>({wellboreId:n.wellbore_id,versionId:n.survey_version_id})),...payload})
    await registry(context.fieldId.value,`/workspace/${task}`,'put',{title:title.value,payload:merged});workspaceDraft.value=merged;ElMessage.success('工作方案已保存')}
  async function rename(){try{const {value}=await ElMessageBox.prompt('请输入方案名称','重命名',{inputValue:title.value,inputValidator:v=>v.trim().length>0&&v.trim().length<=128||'名称为1～128字'});const name=value.trim();await registry(context.fieldId.value,`/workspace/${task}`,'put',{title:name,payload:{}});title.value=name;ElMessage.success('方案名称已修改')}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message)}}
  async function share(payload={},recordKey=''){
    try{
      await save(payload)
      const url=workspaceLink(window.location.href,{fieldId:context.fieldId.value,wellboreId:boreId.value,surveyVersionId:versionId.value,recordKey,title:title.value,draft:workspaceDraft.value})
      if(!navigator.clipboard?.writeText){await ElMessageBox.prompt('复制此方案链接','共享方案',{inputValue:url,confirmButtonText:'关闭',showCancelButton:false});return}
      await navigator.clipboard.writeText(url);ElMessage.success('方案链接已复制')
    }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'共享失败')}
  }
  async function loadHistoryForField(field=context.fieldId.value){
    if(!field){history.value=[];return []}
    try{
      const response=await taskHistory(field,task,bore.value?.well_id)
      const rows=response?.rows||response?.data?.rows||[]
      if(field===context.fieldId.value)history.value=rows
      return rows
    }catch(e){ElMessage.error(e.message||'任务历史读取失败');return []}
  }
  async function showHistory(){historyOpen.value=true;await loadHistoryForField()}
  async function restoreHistory(row){
    busy.value=true
    try{
      const p=context.fieldId.value,n=++versionSerial;neighborSerial++
      const stored=await taskHistoryDetail(p,row.record_key),record=stored.record||{},snapshot=parse(stored.snapshot?.input_json)||{}
      const data=parse(record.result_summary_json||record.result_json)
      if(!data||!Object.keys(data).length)throw Error('此任务未保存可展示的结果')
      const v=snapshot.reference_survey_version_id||snapshot.current_survey_version_id||record.reference_survey_version_id||record.current_survey_version_id
      if(!v)throw Error('历史任务缺少输入版本，不能以当前数据替代历史')
      const reference=await trajectoryVersion(p,v)
      const [vs,ns,nds]=await Promise.all([boreVersions(p,reference.wellbore_id,reference.trajectory_kind||'ACTUAL'),boreNeighbors(p,reference.wellbore_id),Promise.all((snapshot.neighbors||snapshot.obstacle_versions||snapshot.input_versions?.filter(v=>v.role==='NEIGHBOR')||[]).map(x=>trajectoryVersion(p,x.survey_version_id,v)))])
      if(disposed||n!==versionSerial||p!==context.fieldId.value)return
      hydrating=true;boreId.value=reference.wellbore_id;hydrating=false
      versions.value=vs;versionId.value=Number(v);detail.value=reference;design.value=null;loadError.value='';neighborError.value='';neighborRelationsLoaded.value=true;versionLoading.value=false;neighborLoading.value=false
      neighbors.value=ns.map(x=>{const exact=nds.find(d=>Number(d.wellbore_id)===Number(x.wellbore_id));return {...x,included:!!exact,survey_version_id:exact?.survey_version_id||x.survey_version_id,version_policy:exact?'PINNED':x.version_policy}})
      neighborDetails.value=nds;historySnapshot.value={...stored,input:snapshot};result.value=data;historyOpen.value=false
      return historySnapshot.value
    }catch(e){ElMessage.error(e.message||'历史任务读取失败')}finally{busy.value=false;hydrating=false}
  }
  async function exportReport(format='bundle',sections){if(!result.value)return;const blob=await exportDrillingReport({field_id:context.fieldId.value,title:title.value,format,payload:{...result.value,report_sections:sections,reference_version:versionId.value,wellbore:bore.value,neighbors:selectedNeighbors.value}});downloadBlob(blob,`${title.value}.${format==='bundle'?'zip':format}`)}
  function referencePayload(){const issue=inputIssue();if(issue)throw Error(issue);return {reference_well_id:detail.value.well_id,reference_survey_version_id:versionId.value,neighbors:selectedNeighbors.value.map(n=>({well_id:n.well_id,survey_version_id:n.survey_version_id}))}}
  async function refreshSourceInputs(update={}){
    if(listLoading.value){pendingSourceUpdate=update;return}
    if(!context.fieldId.value||historySnapshot.value)return
    const p=context.fieldId.value,n=serial,b=boreId.value
    const valid=()=>!disposed&&p===context.fieldId.value&&n===serial&&b===boreId.value
    try{
      const rows=await listWellbores(p,silent)
      if(!valid())return
      const next=wellboresInField(rows,p)
      if(JSON.stringify(next)!==JSON.stringify(bores.value))bores.value=next
      if(boreId.value&&!targetEligible.value&&!historySnapshot.value)boreId.value=undefined
      if(!boreId.value&&context.selectedWellboreId.value){await loadBores();return}
      const latest=referenceKind.value==='DESIGN'?bore.value?.design_version_id:bore.value?.actual_version_id
      if(latest&&Number(latest)!==Number(versionId.value)){
        const vs=await boreVersions(p,boreId.value,referenceKind.value,silent)
        if(!valid())return
        versions.value=vs;versionId.value=latest;await loadDetail({preserve:true})
      }else if(boreId.value&&(update.inputsChanged||update.configurationChanged)){
        if(referenceKind.value==='ACTUAL'&&Number(bore.value?.design_version_id||0)!==Number(design.value?.survey_version_id||0)){
          await loadCurrentDesign(p,settled(boreVersions(p,boreId.value,'DESIGN',silent)),valid)
          if(!valid())return
        }
        const links=await boreNeighbors(p,boreId.value,silent)
        if(!valid()||neighbors.value.some(n=>n.selection_dirty))return
        const current=neighbors.value.map(({selection_dirty,...row})=>row)
        if(JSON.stringify(links)!==JSON.stringify(current))await loadNeighborRelations(Promise.resolve({value:links}))
      }
    }catch(e){if(valid())loadError.value='新数据读取失败：'+readRequestMessage(e)}
  }
  const sourceUpdates=latestUpdateQueue(refreshSourceInputs)
  function onSourceUpdate(event){if(Number(event.detail?.fieldId)===Number(context.fieldId.value))sourceUpdates.push(event.detail)}
  window.addEventListener('drilling-automation-updated',onSourceUpdate)
  watch([context.fieldId,context.selectedWellboreId],loadBores,{immediate:true});watch(boreId,(value)=>{context.activeWellboreId.value=value||null;if(value)localStorage.setItem('drilling.activeWellboreId',String(value));else localStorage.removeItem('drilling.activeWellboreId');if(!hydrating)loadVersions()},{flush:'sync'})
  onBeforeUnmount(()=>{disposed=true;serial++;versionSerial++;neighborSerial++;sourceUpdates.close();window.removeEventListener('drilling-automation-updated',onSourceUpdate)})
  return {...context,bores,boreId,bore,borePath,wellboreOptions,targetEligible,targetNotice,stageNotice,referenceKind,versions,versionId,detail,design,targetPoints,designTargets,neighbors,selectedNeighbors,neighborDetails,baseTrajectories,busy,result,title,historyOpen,history,workspaceDraft,historySnapshot,label,selectedVersion,inputsLoading,dataError,inputIssue,loadBores,loadDetail,loadNeighborDetails,saveNeighbors,save,share,rename,showHistory,loadHistory:loadHistoryForField,restoreHistory,exportReport,referencePayload}
}
export function input(v){const rows=v.stations||[],p=rows[0]||{};return {stations:rows.map(r=>({md:r.md,inclination:r.inclination,azimuth:r.azimuth})),origin_north:Number(p.north||0),origin_east:Number(p.east||0),origin_tvd:Number(p.tvd||0)}}
