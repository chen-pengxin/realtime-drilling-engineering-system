<template>
 <DrillingPageFrame title="防碰评价">
  <el-alert v-if="t.referenceKind.value==='DESIGN'" title="钻前防碰：使用待钻井设计轨迹评价；当前没有实钻数据，不生成姿态预测" type="info" :closable="false" />
  <el-alert v-if="displayNetwork?.topology_warnings?.length" :title="displayNetwork.topology_warnings.map(w=>w.reason).join('；')" type="warning" :closable="false"/><el-alert v-if="evaluationWarning" :title="evaluationWarning" type="warning" :closable="false"/><el-alert v-if="automaticError" :title="automaticError" type="error" :closable="false"/><el-alert v-if="t.dataError.value" :title="t.dataError.value" type="warning" :closable="false" />
  <EngineeringWorkspace ref="workspace" task-type="anticollision" :title="t.title.value" :well-label="t.bore.value?t.label(t.bore.value):''" :datum="t.detail.value?.reference?.depth_datum" :trajectories="displayTrajectories" :target-points="t.targetPoints.value" :target-mds="t.targetPoints.value.map(p=>Number(p.md))" :default-hidden="['design']" :show-targets="false" :show-start-point="false" :has-result="!!displayNetwork" :inputs-loading="t.inputsLoading.value" :nearest-pair="nearestPair" :risk-segments="displayNetwork?.risk_segments||[]" :risk-label="displayNetwork?.operational_risk_level" :minimum-sf="displayNetwork?.minimum_sf" :minimum-centerline-distance="displayNetwork?.min_distance" @save="saveSettings" @rename="t.rename" @history="t.showHistory" @export="handleExport" @refresh="t.loadBores" @connection-portal="router.push({path:'/drilling/basic/realtime-data',query:{tab:'connectors',wellGroupId:t.wellGroupId.value,returnTo:'anticollision'}})">
   <template #input><el-collapse v-model="sections">

    <el-collapse-item title="参与扫描的邻井" name="neighbors">
      <NeighborSelector :well-group-id="t.wellGroupId.value" :saving="t.neighborSaving.value" v-model="t.neighbors.value" @change="t.loadNeighborDetails" @save="t.saveNeighbors" @linked="t.loadDetail()"/>
    </el-collapse-item>
    <el-collapse-item title="扫描设置" name="scan"><el-alert v-if="taskSettings.error.value" :title="taskSettings.error.value" type="error" :closable="false"/><el-form label-position="top"><el-form-item label="扫描方法"><el-select v-model="scanMethod"><el-option label="三项扫描" value="all"/><el-option label="最近距离扫描" value="closest"/><el-option label="法面扫描" value="normal_plane"/><el-option label="水平面扫描" value="horizontal_plane"/></el-select></el-form-item><el-form-item label="最大扫描点间距"><QuantityInput quantity="scanStep" canonical-unit="m" v-model="scanStep" :min="0.1" :max="100" :step="0.5"/></el-form-item><el-form-item label="增量影响起点测深（可选）"><el-input-number v-model="fromMd" :min="0" :controls="false" clearable/></el-form-item><el-form-item label="增量影响终点测深（可选）"><el-input-number v-model="toMd" :min="0" :controls="false" clearable/></el-form-item></el-form><el-button :loading="taskSettings.saving.value" :disabled="!taskSettings.ready.value" @click="saveSettings">保存任务配置</el-button><el-button type="primary" icon="Search" :loading="t.busy.value" :disabled="!referenceEligible||!t.detail.value||!t.selectedNeighbors.value.length" @click="scan()">执行防碰扫描</el-button></el-collapse-item>
    <el-collapse-item title="误差模型与评价规则" name="rules"><el-descriptions :column="1" border><el-descriptions-item v-if="sfParameterKeys.includes('k')" label="不确定度扩展系数 K">{{t.configForm.algorithmDefaults.errorModel.k}}</el-descriptions-item><el-descriptions-item label="轨道不确定性模型">{{errorModelName(t.configForm.algorithmDefaults.errorModel.modelVersion)}}</el-descriptions-item><el-descriptions-item label="分离系数计算公式"><SeparationFactorFormula :model="t.configForm.algorithmDefaults.errorModel" compact/></el-descriptions-item><el-descriptions-item label="评价方法">井间距法和分离系数法</el-descriptions-item><el-descriptions-item label="轨迹计算模型">最小曲率法</el-descriptions-item></el-descriptions><el-button link type="primary" @click="router.push('/drilling/basic/config?tab=errorModel')">修改工程配置</el-button></el-collapse-item>
   </el-collapse></template>
   <template #solutions><el-collapse :model-value="['summary','cache']"><el-collapse-item title="全井网结果" name="summary"><div class="live-status"><el-tag :type="autoRefresh?'success':'info'">{{autoRefresh?'监听数据源更新':'数据跟随已暂停'}}</el-tag><span v-if="lastAutoRefresh">最近更新 {{lastAutoRefresh}}</span><el-switch v-model="autoRefresh" active-text="自动更新" /></div><el-descriptions :column="1" border><el-descriptions-item label="状态">{{displayNetwork?.input_is_current===false?'历史结果待核验':({COMPLETED:'评价完成',INCOMPLETE:'评价未完成'}[displayNetwork?.status]||'未扫描')}}</el-descriptions-item><el-descriptions-item label="参与邻井">{{displayNetwork?.neighbor_count??'—'}}</el-descriptions-item><el-descriptions-item label="详细计算">{{displayNetwork?.candidate_count??'—'}}</el-descriptions-item><el-descriptions-item label="粗筛排除">{{displayNetwork?.prefiltered_count??'—'}}</el-descriptions-item><el-descriptions-item label="最小中心距">{{fmt(displayNetwork?.min_distance)}} m</el-descriptions-item><el-descriptions-item label="最小 SF">{{fmt(displayNetwork?.minimum_sf)}}</el-descriptions-item><el-descriptions-item label="算法耗时"><span :class="{'sla-breach':timingSummary.algorithm>5}">{{formatCollisionSeconds(timingSummary.algorithm)}}</span></el-descriptions-item><el-descriptions-item label="端到端耗时"><span :class="{'sla-breach':timingSummary.total>5}">{{formatCollisionSeconds(timingSummary.total)}}</span></el-descriptions-item><el-descriptions-item label="计时范围">{{timingSummary.scope}}</el-descriptions-item></el-descriptions></el-collapse-item><el-collapse-item title="耗时明细" name="timing"><el-descriptions :column="1" border><el-descriptions-item v-for="stage in timingSummary.stages" :key="stage.label" :label="stage.label">{{formatCollisionSeconds(stage.seconds)}}</el-descriptions-item><el-descriptions-item label="本次页面更新">{{formatCollisionSeconds(pageUpdateSeconds)}}</el-descriptions-item></el-descriptions><p class="hint">页面更新时间为本次请求至页面数据更新，不替代后台计算的端到端耗时。</p></el-collapse-item><el-collapse-item title="增量计算记录" name="cache"><p>复用 {{displayNetwork?.incremental?.reused_blocks??0}} 块；重算 {{displayNetwork?.incremental?.recomputed_blocks??0}} 块</p><p class="hint">{{displayNetwork?.incremental?.dependency_checked?'增量依赖已校验':['COMPLETED','INCOMPLETE'].includes(displayNetwork?.status)?'计算已结束':'等待计算'}}</p></el-collapse-item></el-collapse></template>
   <template #collision="viewSettings"><CollisionResults :profile-cache="detailProfileCache" :selection="viewSettings.selection" @scan-select="viewSettings.selectScan($event)" @visibility-change="viewSettings.setHidden($event)" :loading="t.busy.value" :network="displayNetwork" :neighbors="t.neighbors.value" :trajectories="displayTrajectories" :hidden="viewSettings.hidden" :grid="viewSettings.grid" :legend="viewSettings.legend" :thresholds="threshold" :alarms="alarms" @acknowledge="ack" @resolve="resolve"/></template>
   <template #table><el-table :data="t.detail.value?.stations||[]" height="100%" border><el-table-column v-for="(label,key) in columns" :key="key" :prop="key" :label="label" min-width="110"/></el-table></template>
   <template #context><el-collapse :model-value="['source']"><el-collapse-item title="版本与来源" name="source"><el-descriptions :column="1" size="small"><el-descriptions-item label="评价版本">{{t.versionId.value||'—'}}</el-descriptions-item><el-descriptions-item label="设计版本">{{t.design.value?.survey_version_id||'—'}}</el-descriptions-item><el-descriptions-item label="坐标系">{{coordinateReferenceLabel(t.detail.value?.reference)}}</el-descriptions-item><el-descriptions-item label="有效邻井">{{t.selectedNeighbors.value.length}}</el-descriptions-item></el-descriptions></el-collapse-item></el-collapse></template>
   <template #bottom><div class="rules">SF 红色 ≤ {{threshold.redSf}}；橙色 ≤ {{threshold.orangeSf}}；黄色 ≤ {{threshold.yellowSf}}；中心距红线 {{threshold.redDistance}} m。{{displayNetwork?.failed_pairs?.length?`${displayNetwork.failed_pairs.length} 个井对失败，评价不完整`:''}}</div></template>
  </EngineeringWorkspace>
  <div v-if="exportNetwork" class="collision-export-renderer" aria-hidden="true">
   <CollisionResults report-mode ref="exportRenderer" :network="exportNetwork" :neighbors="exportNeighbors" :trajectories="exportTrajectories" :thresholds="exportThresholds"/>
  </div>
  <TaskHistoryDialog :state="t.historyState" title="防碰任务历史" :well-label="t.bore.value?t.label(t.bore.value):''" @view="viewHistory"/>
  <ResizableDialog v-model="historyResultOpen" title="防碰历史结果" destroy-on-close width="min(1200px,calc(100vw - 24px))" append-to-body>
    <div v-loading="historyResultLoading" class="history-result">
      <p>{{historyResultMeta?.title}} · {{historyResultMeta?.created_at}}</p>
      <el-alert v-if="historyResultError" :title="historyResultError" type="error" :closable="false"/>
      <CollisionResults v-if="historyNetwork" :network="historyNetwork" :neighbors="historyNeighbors" :trajectories="historyTrajectories" :thresholds="historyThresholds" :hidden="historyHidden" @visibility-change="historyHidden=$event"/>
    </div>
  </ResizableDialog>
 </DrillingPageFrame>
</template>
<script setup>
import {evaluationNotice,collisionFailureNotice} from '@/utils/collisionRiskDisplay'
import ResizableDialog from '@/components/ResizableDialog.vue'
import TaskHistoryDialog from '../../layout/TaskHistoryDialog.vue'
import {parseHistoryValue,requireHistoryScope,historicalCollisionPoints} from '@/utils/taskHistory'
import {computed,ref,watch,nextTick,onMounted,onBeforeUnmount,onActivated,onDeactivated} from 'vue'
import {coordinateReferenceLabel} from '@/utils/wellboreHierarchy'
import {useRouter} from 'vue-router'
import {ElMessage} from 'element-plus'
import request from '@/utils/request'
import {isDrillingTarget} from '@/utils/drillingTarget'
import {ensureCollision} from '@/api/drillingAutomation'
import {scanAntiCollisionNetwork,listCollisionAlarms,acknowledgeCollisionAlarm,resolveCollisionAlarm,collisionDailyReportRange,exportDrillingReport,exportSurvey} from '@/api/drilling'
import {boreVersions,boreNeighbors,taskHistoryDetail,trajectoryVersion,downloadBlob} from '@/api/drillingRegistry'
import {useTrajectoryVisibility} from '../../composables/useTrajectoryVisibility'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'
import NeighborSelector from '../../layout/NeighborSelector.vue'
import CollisionResults from '../../layout/CollisionResults.vue'
import SeparationFactorFormula from '../../layout/SeparationFactorFormula.vue'
import {useTaskSettings} from '../../composables/useTaskSettings'
import {useTrajectoryTask} from '../../composables/useTrajectoryTask'
import {errorModelName,separationFactorParameterKeys} from '@/utils/engineeringErrorModels'
import {collisionTiming,formatCollisionSeconds,collisionDeliveryKey,acceptsCollisionDelivery} from '@/utils/collisionTiming'
const t=useTrajectoryTask('anticollision'),router=useRouter(),workspace=ref(),sections=ref(['well','neighbors','scan']),fromMd=ref(),toMd=ref(),alarms=ref([]),autoRefreshing=ref(false),lastAutoRefresh=ref('')
const automaticError=ref('')
watch(()=>[t.wellGroupId.value,t.boreId.value,t.versionId.value],()=>{automaticError.value=''})
const pageUpdateSeconds=ref(null),timingSummary=computed(()=>collisionTiming(displayNetwork.value))
const network=t.result,noNeighbors=ref(false),displayNetwork=computed(()=>noNeighbors.value?null:network.value),evaluationWarning=computed(()=>displayNetwork.value?.input_is_current===false?evaluationNotice({network:displayNetwork.value}):''),displayTrajectories=t.baseTrajectories,threshold=computed(()=>t.configForm.algorithmDefaults.thresholds),nearestPair=computed(()=>displayNetwork.value?.nearest_pair?{reference:displayNetwork.value.nearest_pair.reference_point,neighbor:displayNetwork.value.nearest_pair.neighbor_point,risk_level:displayNetwork.value.nearest_pair.risk_level,neighbor_well_id:displayNetwork.value.nearest_pair.neighbor_well_id,neighbor_survey_version_id:displayNetwork.value.nearest_pair.neighbor_survey_version_id}:null)
const detailProfileCache={key:null,pairs:null}
function releaseDetailProfiles(){detailProfileCache.key=null;detailProfileCache.pairs=null}
watch([t.wellGroupId,t.boreId,t.versionId],()=>{noNeighbors.value=false})
watch([t.wellGroupId,t.boreId,()=>network.value?.task_id],releaseDetailProfiles,{flush:'sync'})
watch(network,value=>{if(value?.status==='COMPLETED'&&value.input_is_current!==false&&!value.failed_pairs?.length)automaticError.value=''})
const sfParameterKeys=computed(()=>separationFactorParameterKeys(t.configForm.algorithmDefaults.errorModel))
const referenceEligible=computed(()=>t.detail.value?.reference?.evaluation_eligibility!=='BLOCKED')
const columns={md:'测深（m）',inclination:'井斜角（°）',azimuth:'网格方位角（°）',tvd:'垂深（m）',north:'北坐标（m）',east:'东坐标（m）'},fmt=v=>v==null?'—':Number(v).toFixed(3)
const taskSettings=useTaskSettings('anticollision',{wellGroupId:t.wellGroupId,boreId:t.boreId,defaults:computed(()=>({scanStep:t.configForm.algorithmDefaults.scanStep||1,scanMethod:t.configForm.algorithmDefaults.errorModel.distanceMethod||'all',autoRefresh:true}))})
const setting=key=>computed({get:()=>taskSettings.settings.value[key],set:value=>{taskSettings.settings.value[key]=value}})
const scanStep=setting('scanStep'),scanMethod=setting('scanMethod'),autoRefresh=setting('autoRefresh')
async function saveSettings(){try{await taskSettings.save();ElMessage.success('任务配置已保存')}catch(e){ElMessage.error(e.message)}}
function scanIdentity(){return JSON.stringify([t.wellGroupId.value,t.boreId.value,t.versionId.value,t.selectedNeighbors.value.map(n=>[Number(n.wellbore_id),Number(n.survey_version_id)]).sort((a,b)=>a[0]-b[0]),t.configForm.algorithmDefaults.errorModel,t.configForm.algorithmDefaults.thresholds,scanStep.value,scanMethod.value])}
let completedScanKey='',lastAttempt=0
async function scan(background=false){if(!taskSettings.ready.value){ElMessage.warning(taskSettings.error.value||'任务配置尚未读取完成');return}const pageStarted=performance.now();const issue=t.inputIssue();if(issue){ElMessage.warning(issue);return}if(!t.selectedNeighbors.value.length)return;t.busy.value=true;try{await taskSettings.save();const key=scanIdentity();lastAttempt=Date.now();const response=await scanAntiCollisionNetwork({well_group_id:t.wellGroupId.value,...t.referencePayload(),step:scanStep.value,mode:'BOTH',error_model:{...t.errorModelPayload(),distance_method:scanMethod.value},thresholds:t.thresholdsPayload(),incremental_from_md:fromMd.value??null,incremental_to_md:toMd.value??null});if(key!==scanIdentity())return;noNeighbors.value=false;network.value=response;await nextTick();await workspace.value?.whenRendered?.();pageUpdateSeconds.value=(performance.now()-pageStarted)/1000;completedScanKey=key;alarms.value=await listCollisionAlarms(t.wellGroupId.value,'ACTIVE');await t.loadHistory();if(!background)ElMessage[network.value.status==='COMPLETED'?'success':'warning'](network.value.status==='COMPLETED'?'防碰扫描完成':'部分井对计算失败，请查看详情')}catch(e){if(!background)ElMessage.error(e.message||'扫描失败');else automaticError.value=e.message||'自动防碰扫描失败'}finally{t.busy.value=false}}
function localDate(){const now=new Date();return `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`}
function safeExportName(value){return String(value||'防碰评价').replace(/[\\/:*?"<>|]/g,'_')}
const exportNetwork=ref(null),exportRenderer=ref(),exportNeighbors=ref([]),exportTrajectories=ref([]),exportThresholds=ref({}),exportBusy=ref(false)
async function collisionReportPayload(daily){
 // Freeze the selected evaluation and its input versions before any asynchronous reads.
 const base=JSON.parse(JSON.stringify(displayNetwork.value)),field=t.wellGroupId.value,boreId=t.boreId.value,version=t.versionId.value
 const neighbors=JSON.parse(JSON.stringify(t.selectedNeighbors.value)),wellbore={...t.bore.value},reference={...t.detail.value?.reference},thresholds={...threshold.value,...base.thresholds}
 const actual=t.referenceKind.value==='ACTUAL',day=localDate()
 const coveredVersion=base.covered_survey_version_id??base.reference_survey_version_id
 if(coveredVersion!=null&&Number(coveredVersion)!==Number(version))throw Error('评价结果与当前测斜版本不一致，请刷新评价后再导出')
 let trajectory=JSON.parse(JSON.stringify(t.detail.value?.stations||[]))
 const tracks=JSON.parse(JSON.stringify(displayTrajectories.value)).filter(track=>track.points?.length&&(!actual||track.id!=='design'))
 const summaries=base.results||base.pairs||[],pairs=new Array(summaries.length);let cursor=0
 async function worker(){
  while(cursor<summaries.length){
   const index=cursor++,pair=summaries[index]
   if(Array.isArray(pair.profile)){pairs[index]=pair;continue}
   const data=await request({url:`/api/drilling/well-groups/${field}/automation/collision-profile`,params:{taskId:base.task_id,surveyVersionId:pair.neighbor_survey_version_id,chart:true}})
   if(Array.isArray(data.profile_columns)&&Array.isArray(data.profile_values)){
    const columns=data.profile_columns
    pairs[index]={...pair,profile:data.profile_values.map(row=>Object.fromEntries(columns.map((key,i)=>[key,row[i]])))}
   }else if(Array.isArray(data.profile))pairs[index]={...pair,...data}
   else throw Error('防碰扫描明细读取失败')
  }
 }
 const rangeRequest=daily&&actual?collisionDailyReportRange(field,boreId,version,day):Promise.resolve(null)
 const [dailyData]=await Promise.all([rangeRequest,Promise.all(Array.from({length:Math.min(3,summaries.length)},worker))])
 let range={}
 if(daily){
  const from=dailyData?.fromMd,to=dailyData?.toMd,hasRange=dailyData?.pointCount>0&&from!=null&&to!=null&&Number.isFinite(Number(from))&&Number.isFinite(Number(to))
  range={date:dailyData?.date||day,from_md:hasRange?from:null,to_md:hasRange?to:null,point_count:Number(dailyData?.pointCount||0),daily_coverage:hasRange?'OBSERVED':actual?'NO_OBSERVATIONS':'DESIGN'}
  for(let i=0;i<pairs.length;i++)pairs[i]={...pairs[i],profile:hasRange?pairs[i].profile.filter(p=>p.md!=null&&Number(p.md)>=from&&Number(p.md)<=to):[]}
  const observed=new Set((dailyData?.stationMds||[]).map(Number))
  trajectory=hasRange?trajectory.filter(p=>observed.size?observed.has(Number(p.md)):Number(p.md)>=from&&Number(p.md)<=to):[]
 }
 const payload={...base,...range,report_content_version:1,results:pairs,report_scope:daily?'ANTI_COLLISION_DAILY_REPORT':'ANTI_COLLISION_NETWORK_REPORT',reference_version:version,wellbore,neighbors,reference,trajectory,thresholds,report_trajectories:tracks}
 exportNeighbors.value=neighbors;exportTrajectories.value=tracks;exportThresholds.value=thresholds;exportNetwork.value=payload
 await nextTick()
 Object.assign(payload,await exportRenderer.value.reportSnapshot())
 // Keep the scan values required by the office tables; covariance and pair geometry stay in the stored evaluation.
 payload.results=pairs.map(pair=>({neighbor_well_id:pair.neighbor_well_id,neighbor_survey_version_id:pair.neighbor_survey_version_id,neighbor_wellbore_id:pair.neighbor_wellbore_id,neighbor_name:pair.neighbor_name,profile:pair.profile.map(p=>({md:p.md,neighbor_md:p.neighbor_md,center_distance:p.center_distance,sf:p.sf??p.operating_sf,risk_level:p.risk_level,distance_method:p.distance_method}))}))
 delete payload.pairs;delete payload.collision_evaluation;delete payload.profile;delete payload.evaluation_profile
 return {field,payload}
}
async function handleExport({format}={}){
 if(format==='bundle'||/^(status|daily)-(xlsx|pdf|docx)$/.test(format)){
  if(exportBusy.value)return
  if(!displayNetwork.value){ElMessage.warning('请先生成防碰评价结果');return}
  exportBusy.value=true
  try{
   const daily=format.startsWith('daily-'),fileFormat=format==='bundle'?'bundle':format.split('-')[1]
   const {field,payload}=await collisionReportPayload(daily)
   const title=daily?`${payload.date} 防碰日报`:'防碰状态报表'
   const blob=await exportDrillingReport({well_group_id:field,title,format:fileFormat,payload})
   downloadBlob(blob,`${safeExportName(payload.wellbore.well_name||t.title.value)}_${title}.${fileFormat==='bundle'?'zip':fileFormat}`)
   ElMessage.success('防碰报表已生成')
  }catch(e){console.error('防碰报表导出失败',e);ElMessage.error(e.message||'防碰报表导出失败')}
  finally{exportNetwork.value=null;exportBusy.value=false}
  return
 }
  if(format==='csv'||format==='witsml'){
    const stations=t.detail.value?.stations||[]
    if(!stations.length){ElMessage.warning('当前井眼没有可导出的测斜数据');return}
    try{
      const blob=await exportSurvey({well_group_id:t.wellGroupId.value,stations,format})
      downloadBlob(blob,`${safeExportName(t.bore.value?.well_name||t.title.value)}_测斜轨道.${format}`)
    }catch(e){ElMessage.error(e.message||'轨道数据导出失败')}
  }
}
let active=true,deliveredNetwork=''
async function refreshCollisionVersion(){
  if(!active||!taskSettings.ready.value||!autoRefresh.value||autoRefreshing.value||t.busy.value||t.inputsLoading.value||!t.wellGroupId.value||!t.boreId.value||!t.versionId.value)return
  autoRefreshing.value=true
  const field=t.wellGroupId.value,bore=t.boreId.value,pageStarted=performance.now(),saveVersion=t.neighborSaveVersion()
  const current=()=>field===t.wellGroupId.value&&bore===t.boreId.value&&saveVersion===t.neighborSaveVersion()
  try{
    const [rows,links]=await Promise.all([boreVersions(field,bore,t.referenceKind.value,{silentError:true}),boreNeighbors(field,bore,{silentError:true})])
    if(!current()||t.neighbors.value.some(n=>n.selection_dirty))return
    const latest=(rows||[]).find(row=>Number(row.is_current)||Number(row.is_active))||(rows||[])[0]
    const identity=items=>JSON.stringify(items.map(n=>[Number(n.wellbore_id),Number(n.survey_version_id),!!n.included,n.version_policy,!!n.relationship_confirmed,n.usable!==false,n.coordinate_compatible!==false,n.quality_status,n.source_review_status]).sort((a,b)=>a[0]-b[0]))
    if(identity(links)!==identity(t.neighbors.value)){t.neighbors.value=links.map(n=>({...n,selection_dirty:false}));await t.loadNeighborDetails()}
    if(!current()||t.neighbors.value.some(n=>n.selection_dirty))return
    if(latest&&Number(latest.survey_version_id)!==Number(t.versionId.value)){
      const oldMax=Number(t.detail.value?.stations?.at(-1)?.md)
      t.versionId.value=latest.survey_version_id
      await t.loadDetail({preserve:true})
      if(!current())return
      const summary=t.detail.value?.revision_summary||{}
      fromMd.value=Number.isFinite(Number(summary.from_md))?Number(summary.from_md):Number.isFinite(oldMax)?oldMax:null
      toMd.value=Number.isFinite(Number(summary.to_md))?Number(summary.to_md):null
    }
    const saved=await request({url:`/api/drilling/well-groups/${field}/automation/latest`,params:{wellboreId:bore,knownTaskId:network.value?.task_id,includePredicted:false,includeProfiles:false},silentError:true})
    if(!current()||t.neighbors.value.some(n=>n.selection_dirty))return
    noNeighbors.value=saved.evaluation_state==='NO_NEIGHBORS'
    if(!t.busy.value&&Number(saved.survey_version_id)===Number(t.versionId.value)&&acceptsCollisionDelivery(network.value,saved.network)){
      const identity=JSON.stringify([field,bore,collisionDeliveryKey(saved.network)])
      if(identity!==deliveredNetwork||!network.value){
        const isNewTask=Number(saved.network.task_id)!==Number(network.value?.task_id)
        network.value=saved.network.results_unchanged?{...saved.network,results:network.value?.results||[]}:saved.network
        deliveredNetwork=identity
        await nextTick();if(isNewTask)pageUpdateSeconds.value=(performance.now()-pageStarted)/1000
        const [,currentAlarms]=await Promise.all([t.loadHistory(),listCollisionAlarms(field,'ACTIVE')])
        if(current())alarms.value=currentAlarms
      }
    }
    if(t.configForm.algorithmDefaults.automation?.enabled!==false){
      if(isDrillingTarget(t.bore.value)&&(['NOT_SCHEDULED','REVIEW_REQUIRED'].includes(saved.evaluation_state)||saved.repair_recommended)&&!t.neighbors.value.some(n=>n.selection_dirty))
        await ensureCollision(field,bore)
      if(!current()||t.neighbors.value.some(n=>n.selection_dirty))return
      automaticError.value=collisionFailureNotice({...saved,network:network.value})
      lastAutoRefresh.value=new Date().toLocaleTimeString();return
    }
    automaticError.value='后台自动评价已关闭，可点击执行防碰扫描进行手动计算'
    lastAutoRefresh.value=new Date().toLocaleTimeString()
  }catch(e){if(current())automaticError.value=e.message||'读取自动防碰数据失败'}
  finally{
    autoRefreshing.value=false
    if(saveVersion!==t.neighborSaveVersion())refreshCollisionVersion()
  }
}
watch(()=>[t.inputsLoading.value,t.versionId.value,t.selectedNeighbors.value.map(n=>n.survey_version_id).join(','),t.configForm.algorithmDefaults.errorModel],()=>refreshCollisionVersion(),{deep:true})
watch([taskSettings.ready,scanMethod,scanStep],()=>refreshCollisionVersion())
watch(autoRefresh,value=>{if(value)refreshCollisionVersion()})
function onSurveyUpdated(event){if(!event?.detail?.wellGroupId||Number(event.detail.wellGroupId)===Number(t.wellGroupId.value))refreshCollisionVersion()}
onMounted(()=>{window.addEventListener('drilling-survey-updated',onSurveyUpdated);window.addEventListener('drilling-survey-version-changed',onSurveyUpdated);window.addEventListener('drilling-automation-updated',onSurveyUpdated)})
onActivated(()=>{active=true;refreshCollisionVersion()})
onDeactivated(()=>{releaseDetailProfiles();active=false})
onBeforeUnmount(()=>{releaseDetailProfiles();active=false;window.removeEventListener('drilling-survey-updated',onSurveyUpdated);window.removeEventListener('drilling-survey-version-changed',onSurveyUpdated);window.removeEventListener('drilling-automation-updated',onSurveyUpdated)})
async function ack(row){await acknowledgeCollisionAlarm(row.alarm_id);alarms.value=await listCollisionAlarms(t.wellGroupId.value,'ACTIVE')}
async function resolve(row){await resolveCollisionAlarm(row.alarm_id);alarms.value=await listCollisionAlarms(t.wellGroupId.value,'ACTIVE')}
const historyResultOpen=ref(false),historyResultLoading=ref(false),historyResultError=ref(''),historyResultMeta=ref(null),historyNetwork=ref(null),historyNeighbors=ref([]),historyTrajectories=ref([]),historyThresholds=ref({}),historyHidden=useTrajectoryVisibility(historyTrajectories)
let historySerial=0
watch(()=>[t.wellGroupId.value,t.boreId.value],()=>{historySerial++;historyResultOpen.value=false;historyResultLoading.value=false;historyNetwork.value=null})
onBeforeUnmount(()=>historySerial++)
async function viewHistory(row){
  const field=t.wellGroupId.value,bore=t.boreId.value,run=++historySerial
  const valid=()=>run===historySerial&&field===t.wellGroupId.value&&bore===t.boreId.value
  t.historyOpen.value=false;historyResultOpen.value=true;historyResultLoading.value=true;historyResultError.value='';historyNetwork.value=null;historyNeighbors.value=[];historyTrajectories.value=[];historyHidden.value=[];historyResultMeta.value=row
  try{
    const stored=await taskHistoryDetail(field,row.record_key,bore)
    if(!valid())return
    requireHistoryScope(stored.summary,field,bore,'COLLISION')
    const data=parseHistoryValue(stored.record?.result_summary_json)
    if(!data||!Object.keys(data).length)throw Error(stored.record?.error_message||'该任务未保存防碰结果')
    historyNetwork.value=data
    const input=parseHistoryValue(stored.snapshot?.input_json)||{},config=parseHistoryValue(stored.snapshot?.config_snapshot_json)||{}
    historyThresholds.value=input.thresholds||config.defaults?.thresholds||input.defaults?.thresholds||config.algorithmDefaults?.thresholds||config.thresholds||{}
    historyNeighbors.value=(stored.surveys||[]).filter(v=>v.role==='NEIGHBOR')
    const surveys=stored.surveys?.length?stored.surveys:[{survey_version_id:stored.record.reference_survey_version_id,role:'REFERENCE'}]
    const tracks=await Promise.allSettled(surveys.map(async v=>{
      const detail=await trajectoryVersion(field,v.survey_version_id,stored.record.reference_survey_version_id)
      const points=v.role==='REFERENCE'?historicalCollisionPoints(detail,input):detail.plot_stations||detail.stations
      return {id:v.role==='REFERENCE'?'actual':`bore-${v.wellbore_id}`,well_id:detail.well_id,wellbore_id:detail.wellbore_id,survey_version_id:v.survey_version_id,kind:v.role==='REFERENCE'?(detail.trajectory_kind||'ACTUAL'):'NEIGHBOR',trajectory_kind:detail.trajectory_kind,reference:detail.reference,label:[v.well_name,v.wellbore_name].filter(Boolean).join(' / ')||`井眼 ${detail.wellbore_id}`,points}
    }))
    if(!valid())return
    historyTrajectories.value=tracks.filter(r=>r.status==='fulfilled').map(r=>r.value)
    if(tracks.some(r=>r.status==='rejected'))historyResultError.value='部分历史轨迹无法读取，已保存的评价结果仍可查看'
  }catch(e){if(valid())historyResultError.value=e.message||'防碰历史结果读取失败'}
  finally{if(valid())historyResultLoading.value=false}
}
</script>
<style scoped>.history-result{min-height:240px}.el-select,.el-input-number{width:100%}.hint{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6}.rules{padding:0 14px 10px;font-size:12px}.live-status{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;color:var(--el-text-color-secondary);font-size:12px}.live-status .el-switch{margin-left:auto}.sla-breach{color:var(--el-color-danger);font-weight:600}</style>

<style scoped>
.collision-export-renderer{position:fixed;left:-16000px;top:0;width:1400px;background:white;pointer-events:none}
</style>
