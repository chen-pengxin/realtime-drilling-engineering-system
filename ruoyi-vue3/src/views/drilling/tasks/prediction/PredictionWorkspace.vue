<template>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="pose-error" />
  <el-alert v-if="!loadingTargets && !targetBores.length" :title="noDrillingTargetMessage" type="info" show-icon :closable="false" class="pose-error" />
  <el-alert v-if="predictionPending || predictionStale" :title="predictionPending?'正在等待对应版本的预测结果；上次结果暂供参考':'当前展示上一输入版本的预测，仅供参考；最新输入尚无可用预测结果'" type="info" :closable="false" class="pose-error" />
  <el-alert v-if="!loadingTargets && boreId && !targetEligible" title="当前井眼不参与轨迹预测：设计井可在再规划页面调整，已钻井可查看历史结果。" type="info" :closable="false" class="pose-error" />
  <el-alert v-if="stageNotice" :title="stageNotice" type="info" :closable="false" class="pose-error" />
  <div class="pose-workspace">
    <aside class="pose-panel">
      <header class="pose-panel-header"><h3>预测输入</h3></header>
      <div class="pose-panel-body">
        <el-form label-position="top">
          <el-alert v-if="taskSettings.error.value" :title="taskSettings.error.value" type="error" :closable="false"/><PredictionRangeSettings v-model="predictionConfig"/><el-button :loading="taskSettings.saving.value" :disabled="!taskSettings.ready.value" @click="saveTaskSettings">保存任务配置</el-button><el-form-item label="向前预测距离"><QuantityInput quantity="length" canonical-unit="m" :model-value="predictionRange.active" :controls="false" disabled /></el-form-item>
          <el-form-item label="推理设备"><el-select v-model="form.device" @change="clearPrediction"><el-option label="自动选择" value="auto"/><el-option label="CPU" value="cpu"/><el-option label="GPU 0" value="cuda:0"/></el-select></el-form-item>
          <el-form-item label="实时跟随"><el-switch v-model="autoFollow" :disabled="!targetEligible" active-text="跟随最新测斜版本" /></el-form-item>
          <el-button type="primary" :loading="busy" :disabled="!targetEligible || !latest || !modelReady" style="width:100%" @click="runPrediction">运行轨迹预测</el-button>
          <el-button :disabled="busy" style="width:100%;margin:10px 0 0" @click="refresh">刷新实测数据</el-button>
        </el-form>
        <el-divider />
        <div class="pose-title-small">显示图层</div>
        <div class="pose-display-options"><el-checkbox v-model="showMeasured" @change="updateLayers">实测井眼轨迹</el-checkbox><el-checkbox v-model="showPredicted" @change="updateLayers">预测轨迹</el-checkbox></div>
        <el-divider />

        <router-link :to="{ name:'DrillingPredictionModels' }"><el-button link type="primary">模型管理</el-button></router-link>
      </div>
    </aside>
    <section>
      <el-descriptions class="prediction-summary" :column="2" border>
        <el-descriptions-item label="当前测深">{{ formatNumber(latest?.md,1) }} m</el-descriptions-item>
        <el-descriptions-item label="当前井斜角">{{ formatNumber(latest?.inclination) }} °</el-descriptions-item>
        <el-descriptions-item label="当前方位角">{{ formatNumber(latest?.azimuth) }} °</el-descriptions-item>
        <el-descriptions-item label="预测终点测深">{{ formatNumber(predicted.at(-1)?.md,1) }} m</el-descriptions-item>
      </el-descriptions>
      <el-alert v-if="targetEligible && !modelReady" title="预测模型尚未配置" type="info" :closable="false" class="pose-error">请先在模型仓库启用模型。</el-alert>
      <section class="pose-panel pose-view">
        <div class="pose-panel-header"><h3>预测结果</h3><div class="pose-result-actions"><el-select v-if="displayChoices.length>1" v-model="displayWindow" size="small" aria-label="预测轨迹展示范围"><el-option v-for="window in displayChoices" :key="window" :label="windowLabels[window]" :value="window"/></el-select><el-button icon="Clock" @click="openPredictionHistory">历史</el-button><el-button icon="Setting" @click="settingsOpen=true">视图设置</el-button><el-button :disabled="!predicted.length" @click="exportResults">导出预测 CSV</el-button></div></div>
        <div class="pose-legend"><span><i :style="{background:actualStyle.color,opacity:actualStyle.opacity}"></i>实测轨迹</span><span><i :style="{background:predictedStyle.color,opacity:predictedStyle.opacity}"></i>模型预测</span><span>北坐标 / 东坐标 / 垂深 · m</span></div>
        <el-tabs v-model="activeView">
          <el-tab-pane label="3D 轨迹" name="3d"><div v-if="activeView==='3d'" class="pose-scene"><TrajectoryPlot :selection="selectedTrajectoryPoint" @point-select="selectTrajectoryPoint" :camera="sceneCamera" @camera-change="onSceneCamera" v-if="trajectories.length" :trajectories="trajectories" :hidden="hidden" @visibility-change="hidden=$event" :grid="grid" :legend="legend" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :azimuth="azimuth" view="3d"/><el-empty v-else description="暂无井眼轨迹" class="pose-empty" /></div></el-tab-pane>
          <el-tab-pane label="2D 投影" name="2d"><div v-if="activeView==='2d' && measured.length" class="pose-projections"><TrajectoryPlot :selection="selectedTrajectoryPoint" @point-select="selectTrajectoryPoint" :camera="sceneCamera" @camera-change="onSceneCamera" v-for="view in ['vertical','horizontal']" :key="view" :view="view" :trajectories="trajectories" :hidden="hidden" @visibility-change="hidden=$event" :grid="grid" :legend="legend" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :azimuth="azimuth" /></div><div v-else-if="activeView==='2d'" class="pose-empty">暂无测斜数据</div></el-tab-pane>
          <el-tab-pane label="姿态趋势" name="attitude"><PredictionPlots v-if="activeView==='attitude' && measured.length" :wellbore="selectedBore" :measured="measured" :predicted="predicted" :grid="grid" :legend="legend" @visibility-change="hidden=$event" :hidden="hidden" attitude/><div v-else-if="activeView==='attitude'" class="pose-empty">暂无姿态数据</div></el-tab-pane>
          <el-tab-pane label="预测轨迹表" name="table"><div class="pose-table"><el-table empty-text="未生成预测结果" :data="predicted" max-height="520"><el-table-column v-for="column in columns" :key="column.key" :label="column.label" min-width="100"><template #default="{row}">{{ formatNumber(row[column.key]) }}</template></el-table-column></el-table></div></el-tab-pane>

        </el-tabs>
        <div class="pose-result-strip"><div><small>当前姿态 · 井斜 / 方位</small><b>{{task?.result?.zero_length_pose?`${formatNumber(task.result.zero_length_pose.inclination)}° / ${formatNumber(task.result.zero_length_pose.azimuth)}°`:'— / —'}}</b></div><div v-if="(predictionWindowConfig.enabledWindows||['ZERO','NC','NP']).includes('NC')"><small>N꜀ 控制范围 {{predictionRange.control}} m · 井斜 / 方位</small><b>{{ attitudeAt(predictionRange.control) }}</b></div><div v-if="(predictionWindowConfig.enabledWindows||['ZERO','NC','NP']).includes('NP')"><small>Nₚ 趋势范围 {{predictionRange.trend}} m · 井斜 / 方位</small><b>{{ attitudeAt(predictionRange.trend) }}</b></div><div><small>预测来源</small><b>{{ predicted.length ? '训练模型' : '等待模型结果' }}</b><em>{{ task?.created_at || (predicted.length?'已生成预测':'未运行') }}</em></div></div>
      </section>
    </section>
    <aside class="pose-context">
      <section class="pose-panel"><header class="pose-panel-header"><h3>当前模型</h3><el-tag :type="modelReady?'success':'info'">{{ modelReady?'已启用':'待配置' }}</el-tag></header><div class="pose-panel-body"><router-link to="/drilling/tasks/prediction/models">模型仓库</router-link><p v-if="builtinSelected">增量训练：{{learningStatus(builtinTraining.status)}}<span v-if="builtinTraining.message"> · {{builtinTraining.message}}</span></p><dl class="pose-facts"><div><dt>模型</dt><dd>{{ activeModel?.model_name || '—' }}</dd></div><div><dt>版本</dt><dd>{{ activeModel ? (builtinSelected?activeModel.version_no:'v'+activeModel.version_no) : '—' }}</dd></div><div><dt>推理设备</dt><dd>{{ form.device }}</dd></div><div><dt>预测范围</dt><dd>{{ form.step }} m</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>位置与数据来源</h3></header><div class="pose-panel-body"><dl class="pose-facts"><div v-for="axis in ['north','east','tvd']" :key="axis"><dt>{{ axis==='north'?'北坐标':axis==='east'?'东坐标':'垂深' }}</dt><dd>{{ formatNumber(latest?.[axis]) }} m</dd></div><div><dt>测斜版本</dt><dd>{{ currentVersion ? 'v'+currentVersion.version_no : '—' }}</dd></div><div><dt>数据源</dt><dd>{{ currentVersion?.source_format || '实测测斜' }}</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>模型评估与导向结果</h3></header><div class="pose-panel-body"><dl class="pose-facts"><div><dt>工具面角（°）</dt><dd>{{formatNumber(task?.result?.toolface_deg)}}</dd></div><div><dt>滑动 / 复合比例</dt><dd>{{formatNumber(task?.result?.sliding_ratio)}} / {{formatNumber(task?.result?.composite_ratio)}}</dd></div><div><dt>评估指标</dt><dd>{{task?.result?.metrics?JSON.stringify(task.result.metrics):'—'}}</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>自动增量更新</h3><el-tag :type="learningPolicy?.enabled?'success':'info'">{{ learningPolicy?.enabled?'已开启':'未开启' }}</el-tag></header><div class="pose-panel-body"><dl class="pose-facts"><div><dt>状态</dt><dd>{{ learningStatus(learningState?.status) }}</dd></div><div><dt>新增样本</dt><dd>{{ learningState?.newSamples ?? 0 }} / {{ learningPolicy?.minimumNewSamples ?? 10000 }}</dd></div><div><dt>已训练至</dt><dd>{{ formatNumber(learningState?.trainedThroughMd,1) }} m</dd></div></dl><el-alert v-if="learningState?.activationBlockedReason" :title="learningState.activationBlockedReason" type="warning" :closable="false"/><p v-if="learningState?.error" class="pose-muted">{{ learningState.error }}</p></div></section>
    </aside>
  </div>
  <el-drawer v-model="settingsOpen" title="可视化设置" size="min(340px, 100vw)"><TrajectoryViewSettings :trajectories="trajectories" v-model:hidden="hidden" v-model:markers="markers" v-model:show-targets="showTargets" v-model:show-start-point="showStartPoint" v-model:grid="grid" v-model:legend="legend" v-model:azimuth="azimuth" /></el-drawer>
  <TaskHistoryDialog :state="historyState" title="预测任务历史" :well-label="boreLabel(selectedBore)" @view="showHistory"/>
  <ResizableDialog v-model="historyResultOpen" title="预测历史结果" destroy-on-close width="min(1200px,calc(100vw - 24px))" append-to-body>
    <div v-loading="historyResultLoading" style="min-height:240px">
      <el-alert v-if="historyResultError" :title="historyResultError" type="error" :closable="false"/>
      <PredictionHistoryResult v-if="historyResult" :key="historyResultMeta.record_key" :meta="historyResultMeta" :record="historyRecord" :result="historyResult" :reference="historyReference"/>
    </div>
  </ResizableDialog>
  <footer class="pose-bottom"><span>当前井 <b>{{ currentWell?.well_code || '—' }}</b></span><span>实测站点 <b>{{ measured.length }}</b> · 预测站点 <b>{{ predicted.length }}</b></span><span>数据刷新 <b>{{ updatedAt }}</b></span></footer>
</template>
<script setup>
const sceneCamera=ref(null)
function onSceneCamera(event){sceneCamera.value=event.camera;azimuth.value=event.azimuth}
import ResizableDialog from '@/components/ResizableDialog.vue'
import TaskHistoryDialog from '../../layout/TaskHistoryDialog.vue'
import PredictionHistoryResult from './PredictionHistoryResult.vue'
import {useTaskHistory} from '../../composables/useTaskHistory'
import {useTrajectoryVisibility} from '../../composables/useTrajectoryVisibility'
import {parseHistoryValue,requireHistoryScope} from '@/utils/taskHistory'
import {useTaskSettings} from '../../composables/useTaskSettings'
import PredictionRangeSettings from '../../basic/PredictionRangeSettings.vue'
import {predictionDistances} from '@/utils/predictionAssessment'
import { computed, onMounted, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { listModels, startPrediction } from '@/api/drilling'
import request from '@/utils/request'
import {latestUpdateQueue} from '@/utils/drillingUpdates'
import { listWellbores,boreVersions,trajectoryVersion,boreNeighbors,taskHistory,taskHistoryDetail } from '@/api/drillingRegistry'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import PredictionPlots from './PredictionPlots.vue'
import { useDrillingContext } from '../../composables/useDrillingContext'
import { decode, downloadBlob, formatNumber, getIncrementalLearning, learningStatus,readBuiltinPredictionModels } from './api'
import {isEvaluationNeighbor} from '@/utils/neighborSelection'
import {trajectoryIdentity} from '@/utils/wellboreHierarchy'
import {drillingTargets,noDrillingTargetMessage,drillingStageNotice} from '@/utils/drillingTarget'
import TrajectoryViewSettings from '../../layout/TrajectoryViewSettings.vue'
import {provideTrajectoryAppearance} from '../../composables/useTrajectoryAppearance'
import {provideTrajectoryLink} from '../../composables/useTrajectoryLink'
const viewLink=provideTrajectoryLink(),selectedTrajectoryPoint=ref(null)
function selectTrajectoryPoint(event){if(event.point)selectedTrajectoryPoint.value={md:event.md,reference:event.point,reference_survey_version_id:event.survey_version_id}}
const { wellGroupId, selectedWellboreId, wells, configForm, loadWellGroups, loadWellGroupContext } = useDrillingContext()
const neighborTracks=ref([]),referenceFrame=ref(null)
const bores=ref([]),boreId=ref(null),measuredPlot=ref([]),wellId=ref(null), versionId=ref(null), versions=ref([]), measured=ref([]), task=ref(null), models=ref([]), learning=ref(null)
const boreLabel=b=>[b?.block_name,b?.well_group_name,b?.well_name||b?.well_code,b?.wellbore_name||b?.wellbore_code].filter(Boolean).join(' / ')
const busy=ref(false), error=ref(''), autoFollow=ref(true), showMeasured=ref(true), showPredicted=ref(true), activeView=ref('3d'), updatedAt=ref('—')
const loadingTargets=ref(true)
const form=reactive({step:9,device:'auto'})
let disposed=false, generation=0, refreshGeneration=0, mounted=false, refreshing=false,automaticPredictionId=null,pendingSourceUpdate=null
const predictionPending=ref(false)
const settingsOpen=ref(false),appearance=provideTrajectoryAppearance('prediction')
const markers=ref(false),showTargets=ref(false),showStartPoint=ref(false),grid=ref(true),legend=ref(true),azimuth=ref(0)
watch(()=>viewLink.state.value?.azimuth,value=>{if(value!=null)azimuth.value=value})
watch([wellGroupId,selectedWellboreId,versionId],()=>{viewLink.state.value=null;selectedTrajectoryPoint.value=null;sceneCamera.value=null})
const selectedBore=computed(()=>bores.value.find(b=>Number(b.wellbore_id)===Number(boreId.value))||{})
const targetBores=computed(()=>drillingTargets(bores.value,wellGroupId.value))
const stageNotice=computed(()=>drillingStageNotice(bores.value))
const targetEligible=computed(()=>targetBores.value.some(b=>Number(b.wellbore_id)===Number(boreId.value)))
const actualStyle=computed(()=>appearance.styleFor({...trajectoryIdentity(selectedBore.value),kind:'ACTUAL'}))
const predictedStyle=computed(()=>appearance.styleFor({...trajectoryIdentity(selectedBore.value),kind:'PREDICTED'}))
const currentWell=computed(()=>wells.value.find(row=>Number(row.well_id)===Number(wellId.value)))
const currentVersion=computed(()=>versions.value.find(row=>Number(row.survey_version_id)===Number(versionId.value)))
const latest=computed(()=>measured.value.at(-1))
const windowLabels={ZERO:'N₀ 零长段',NC:'N꜀ 段轨迹',NP:'Nₚ 段趋势'}
const taskSettings=useTaskSettings('prediction',{wellGroupId,boreId,defaults:computed(()=>({prediction:JSON.parse(JSON.stringify(Object.fromEntries(['sensorOffsetM','sensorOffsetSource','trajectoryAssessment'].map(key=>[key,configForm.algorithmDefaults.prediction[key]])))),device:configForm.algorithmDefaults.prediction.device||'auto',autoFollow:true,displayWindow:'NP'}))})
const predictionConfig=computed({get:()=>({...configForm.algorithmDefaults.prediction,...taskSettings.settings.value.prediction}),set:value=>{taskSettings.settings.value.prediction=Object.fromEntries(['sensorOffsetM','sensorOffsetSource','trajectoryAssessment'].map(key=>[key,value[key]]));clearPrediction()}})
watch(taskSettings.ready,ready=>{if(ready){form.device=taskSettings.settings.value.device;autoFollow.value=taskSettings.settings.value.autoFollow;displayWindow.value=taskSettings.settings.value.displayWindow;if(autoFollow.value)loadCurrentPrediction().catch(e=>{error.value=e.message})}})
async function saveTaskSettings(){try{await taskSettings.save();ElMessage.success('任务配置已保存')}catch(e){ElMessage.error(e.message)}}
const predictionWindowConfig=computed(()=>predictionConfig.value.trajectoryAssessment||{})
const displayChoices=computed(()=>predictionWindowConfig.value.displayWindows?.length?predictionWindowConfig.value.displayWindows:['NP'])
const displayWindow=ref('NP')
watch([()=>form.device,autoFollow,displayWindow],()=>{if(taskSettings.ready.value)Object.assign(taskSettings.settings.value,{device:form.device,autoFollow:autoFollow.value,displayWindow:displayWindow.value})})
watch(displayChoices,choices=>{if(!choices.includes(displayWindow.value))displayWindow.value=choices.includes('NP')?'NP':choices.includes('NC')?'NC':'ZERO'},{immediate:true})
const predictionRange=computed(()=>{const d=predictionDistances({...predictionConfig.value,...(task.value?.result?.sensor_offset_m!=null?{sensorOffsetM:task.value.result.sensor_offset_m}:{})});const enabled=predictionWindowConfig.value.enabledWindows||['ZERO','NC','NP'];return {...d,active:enabled.includes('NP')?d.trend:enabled.includes('NC')?d.control:0}})
watch(()=>predictionRange.value.active,value=>{form.step=value;clearPrediction()},{immediate:true})
const historyState=useTaskHistory(wellGroupId,boreId,'PREDICTION',taskHistory)
const {loadHistory,showHistory:openPredictionHistory}=historyState
const builtin=ref(null)
const builtinTraining=computed(()=>builtin.value?.training?.[String(boreId.value)]||{})
const builtinSelected=computed(()=>configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1')
const learningPolicy=computed(()=>builtinSelected.value?{enabled:configForm.algorithmDefaults.prediction.autoIncrementalTraining,minimumNewSamples:configForm.algorithmDefaults.prediction.minimumNewSamples??10000}:learning.value?.policy)
const learningState=computed(()=>builtinSelected.value?{...builtinTraining.value,newSamples:builtinTraining.value.new_samples,trainedThroughMd:builtinTraining.value.new_observed_through_md??builtinTraining.value.through_md}:learning.value?.state)
const activeModel=computed(()=>builtinSelected.value?(builtin.value?{model_version_id:builtin.value.active_version,model_name:'钻头姿态预测模型',version_no:builtin.value.active_version}:null):models.value.find(row=>Number(row.model_version_id)===Number(configForm.algorithmDefaults.prediction.modelVersionId)))
const modelReady=computed(()=>Boolean(activeModel.value && (builtinSelected.value || configForm.algorithmDefaults.prediction.templateRuntimePath)))
const predicted=computed(()=>{const result=task.value?.result,rows=result?.predicted_stations || (result?.predicted_pose?[result.predicted_pose]:[]);const end=displayWindow.value==='ZERO'?0:displayWindow.value==='NC'?predictionRange.value.control:predictionRange.value.trend;const bit=Number(result?.bit_md??(latest.value?.md??0)+predictionRange.value.zero);return rows.filter(row=>Number(row.md??bit+Number(row.prediction_distance_m??0))<=bit+end+1e-6)})
const predictionStale=computed(()=>Boolean(task.value&&Number(task.value.survey_version_id)!==Number(versionId.value)))
const trajectories=computed(()=>{const lines=[];if(measured.value.length>1)lines.push({...trajectoryIdentity(selectedBore.value),id:'measured',kind:'ACTUAL',reference:referenceFrame.value,focusPoint:latest.value,label:'实测井眼轨迹',points:measuredPlot.value.length?measuredPlot.value:measured.value});if(predicted.value.length)lines.push({...trajectoryIdentity(selectedBore.value),id:'predicted',kind:'PREDICTED',label:'模型预测轨迹',points:[...measured.value.slice(-1),...predicted.value]});return [...lines,...neighborTracks.value]})
const hidden=useTrajectoryVisibility(trajectories)
function updateLayers(){hidden.value=[...hidden.value.filter(id=>!['measured','predicted'].includes(id)),...(!showMeasured.value?['measured']:[]),...(!showPredicted.value?['predicted']:[])]}
watch(hidden,value=>{showMeasured.value=!value.includes('measured');showPredicted.value=!value.includes('predicted')})
const columns=[{key:'md',label:'测深（m）'},{key:'inclination',label:'井斜角（°）'},{key:'azimuth',label:'方位角（°）'},{key:'north',label:'北坐标（m）'},{key:'east',label:'东坐标（m）'},{key:'tvd',label:'垂深（m）'}]
function clearPrediction() {
  generation++
  task.value=null
  automaticPredictionId=null
  error.value=''
  predictionPending.value=false
}
function attitudeAt(step) {
  const baseMd=task.value?.result?.bit_md ?? latest.value?.md
  const row=predicted.value.find(row=>Math.abs(Number(row.md)-Number(baseMd)-step)<0.01)
  return row?`${formatNumber(row.inclination)}° / ${formatNumber(row.azimuth)}°`:'— / —'
}
async function changeWell() {
  clearPrediction()
  const run=generation, id=wellGroupId.value
  measured.value=[];measuredPlot.value=[];neighborTracks.value=[];referenceFrame.value=null;versions.value=[];versionId.value=null;wellId.value=null
  const selected=targetBores.value.find(b=>Number(b.wellbore_id)===Number(boreId.value))
  if(!selected)return
  wellId.value=selected.well_id
  const rows=await boreVersions(id,selected.wellbore_id,'ACTUAL')||[]
  if(run!==generation) return
  versions.value=rows
  versionId.value=(rows.find(row=>Number(row.is_active)===1)||rows[0])?.survey_version_id||null
  await changeVersion()
  if(autoFollow.value) await loadCurrentPrediction()
}
async function changeVersion() {
  const run=++generation
  if(!versionId.value) return
  const detail=await trajectoryVersion(wellGroupId.value,versionId.value)
  if(run!==generation) return
  referenceFrame.value=detail.reference
  measuredPlot.value=detail.plot_stations||[]
  measured.value=[...(detail.stations||[])].sort((a,b)=>Number(a.md)-Number(b.md))
  await loadNeighbors(run)
  updatedAt.value=new Date().toLocaleTimeString('zh-CN')
}
async function loadNeighbors(run=generation){
  const field=wellGroupId.value,bore=boreId.value,version=versionId.value
  if(!field||!bore||!version){neighborTracks.value=[];return}
  const links=await boreNeighbors(field,bore)
  const selected=links.filter(isEvaluationNeighbor)
  const rows=await Promise.all(selected.map(n=>trajectoryVersion(field,n.survey_version_id,version)))
  if(disposed||run!==generation||field!==wellGroupId.value||bore!==boreId.value||version!==versionId.value)return
  neighborTracks.value=rows.map((v,i)=>({...trajectoryIdentity(selected[i]),id:`neighbor-${v.wellbore_id}`,kind:'NEIGHBOR',trajectory_kind:v.trajectory_kind,label:selected[i].wellbore_name||selected[i].well_name,survey_version_id:v.survey_version_id,points:v.plot_stations||v.stations}))
}
async function runPrediction() {
  if(disposed||busy.value||!taskSettings.ready.value||!targetEligible.value||!latest.value||!modelReady.value) return
  const run=generation
  busy.value=true; error.value='';predictionPending.value=true
  try {
    await taskSettings.save()
    const result=await startPrediction({well_group_id:wellGroupId.value,well_id:wellId.value,survey_version_id:versionId.value,prediction_step:form.step,prediction_configuration:predictionConfig.value,device:form.device,input_summary:{source:'prediction-workspace'}})
    if(disposed||run!==generation||!targetEligible.value) return
    task.value=result;predictionPending.value=false
    if(result.status!=='SUCCEEDED') error.value=result.result?.message||'模型未返回预测结果'
    await loadHistory()
  } catch(e) {
    if(!disposed&&run===generation){predictionPending.value=false;error.value=e.response?.data?.detail||e.response?.data?.message||e.response?.data?.msg||e.message||'预测失败，请检查模型适配器'}
  } finally { busy.value=false }
}
function canonicalSettings(value){return JSON.stringify(value,(_,item)=>item&&typeof item==='object'&&!Array.isArray(item)?Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b))):item)}
const customPredictionSettings=computed(()=>canonicalSettings(predictionConfig.value)!==canonicalSettings(configForm.algorithmDefaults.prediction))
async function loadCurrentPrediction() {
  if(disposed||!targetEligible.value||!versionId.value||!taskSettings.ready.value)return
  if(customPredictionSettings.value)return
  const id=wellGroupId.value,bore=boreId.value,version=versionId.value,run=generation
  const saved=await request({url:`/api/drilling/well-groups/${id}/automation/latest`,params:{wellboreId:bore,includeProfiles:false},silentError:true})
  if(disposed||id!==wellGroupId.value||bore!==boreId.value||version!==versionId.value||run!==generation)return
  const next=saved.prediction
  if(next?.input_is_current!==false&&next?.status==='SUCCEEDED'&&Number(next.survey_version_id)===Number(version)){
    // A manual run also publishes a result event. That event must not
    // replace the new manual result with the already displayed worker task.
    if(next.task_id!==automaticPredictionId||!task.value||predictionStale.value){
      if(JSON.stringify(task.value)!==JSON.stringify(next))task.value=next
    }
    automaticPredictionId=next.task_id
    predictionPending.value=false;error.value=''
  }else{
    const job=(saved.jobs||[]).find(j=>j.stage==='PREDICTION')
    const waiting=['QUEUED','PENDING','DISPATCHED','RUNNING','RETRY'].includes(job?.status)
    predictionPending.value=waiting
    if(job&&!waiting&&job.status!=='SUCCEEDED')error.value=job.error_message||decode(job.result_json).message||'当前数据尚无可用预测结果，请检查模型与自动化配置'
  }
}
async function refresh() {
  if(!wellGroupId.value) return
  const request=++refreshGeneration, id=wellGroupId.value
  pendingSourceUpdate=null
  refreshing=true
  try {
    await loadWellGroupContext()
    const [modelRows,learningData,builtinData]=await Promise.all([listModels(id).catch(()=>({models:[]})),getIncrementalLearning(id).catch(()=>null),builtinSelected.value?readBuiltinPredictionModels().catch(()=>null):Promise.resolve(null)])
    if(request!==refreshGeneration||id!==wellGroupId.value) return
    models.value=modelRows.models||[]; learning.value=learningData;builtin.value=builtinData;if(builtinSelected.value&&!builtinData)error.value='预测模型服务暂时不可用，实钻数据可正常查看'
    const rows=await listWellbores(id)
    if(disposed||request!==refreshGeneration||id!==wellGroupId.value)return
    bores.value=rows;loadingTargets.value=false
    boreId.value=selectedWellboreId.value||null
    await loadHistory()
    await changeWell()
  } catch(e) { if(request===refreshGeneration) error.value=e.message||'加载预测工作区失败' }
  finally { if(request===refreshGeneration){refreshing=false;loadingTargets.value=false;if(pendingSourceUpdate){const update=pendingSourceUpdate;pendingSourceUpdate=null;sourceUpdates.push(update)}} }
}
async function follow(update={}) {
  if(disposed||!wellGroupId.value)return
  if(refreshing){pendingSourceUpdate=update;return}
  const id=wellGroupId.value,before=boreId.value
  const available=await listWellbores(id)
  if(disposed||id!==wellGroupId.value||before!==boreId.value)return
  if(JSON.stringify(available)!==JSON.stringify(bores.value))bores.value=available
  if(!targetEligible.value){
    boreId.value=selectedWellboreId.value||null
    if(before!==boreId.value||measured.value.length)await changeWell()
    return
  }
  if(!autoFollow.value||!targetEligible.value)return
  if(update.configurationChanged){
    clearPrediction()
    const [modelRows,learningData,builtinData]=await Promise.all([listModels(id),getIncrementalLearning(id).catch(()=>null),builtinSelected.value?readBuiltinPredictionModels().catch(()=>null):null])
    if(disposed||id!==wellGroupId.value)return
    models.value=modelRows.models||[];learning.value=learningData;builtin.value=builtinData
  }
  const current=selectedBore.value.actual_version_id
  let versionChanged=false
  if(current&&Number(current)!==Number(versionId.value)){
    versions.value=await boreVersions(id,boreId.value,'ACTUAL')||[]
    if(disposed||id!==wellGroupId.value||before!==boreId.value)return
    versionId.value=current;predictionPending.value=true;versionChanged=true
    await changeVersion()
  }
  if(update.inputsChanged||update.configurationChanged)await loadNeighbors()
  if(customPredictionSettings.value&&versionChanged)await runPrediction()
  else await loadCurrentPrediction()
  if(update.resultsChanged)await loadHistory()
}
const sourceUpdates=latestUpdateQueue(follow,e=>{if(!disposed)error.value=e.message||'新数据读取失败'})
function onSourceUpdate(event){
  const update=event.detail||{}
  if(Number(update.wellGroupId)===Number(wellGroupId.value))sourceUpdates.push(update)
}
watch(autoFollow,value=>{if(value)sourceUpdates.push({inputsChanged:true,resultsChanged:true})})
const historyResultOpen=ref(false),historyResultLoading=ref(false),historyResultError=ref(''),historyResult=ref(null),historyResultMeta=ref(null),historyRecord=ref(null),historyReference=ref(null)
let historySerial=0
watch([wellGroupId,selectedWellboreId],()=>{historySerial++;historyResultOpen.value=false;historyResult.value=null;historyResultLoading.value=false})
async function showHistory(row) {
  const field=wellGroupId.value,bore=boreId.value,run=++historySerial
  const valid=()=>!disposed&&run===historySerial&&field===wellGroupId.value&&bore===boreId.value
  historyState.historyOpen.value=false;historyResultOpen.value=true;historyResultLoading.value=true;historyResultError.value='';historyResult.value=null;historyResultMeta.value=row
  try{
    const stored=await taskHistoryDetail(field,row.record_key,bore)
    if(!valid())return
    requireHistoryScope(stored.summary,field,bore,'PREDICTION')
    const record=stored.record||{},data=parseHistoryValue(record.result_json),prediction=data?.result
    if(!prediction?.predicted_pose&&!prediction?.predicted_stations?.length)throw Error(prediction?.message||record.error_message||'该任务未保存预测轨迹')
    const reference=await trajectoryVersion(field,record.survey_version_id)
    if(!valid())return
    historyRecord.value=record;historyReference.value=reference;historyResult.value=prediction
  }catch(e){if(valid())historyResultError.value=e.message||'预测历史结果读取失败'}
  finally{if(valid())historyResultLoading.value=false}
}

function exportResults(){const keys=columns.map(item=>item.key);const text='\ufeff'+keys.join(',')+'\n'+predicted.value.map(row=>keys.map(key=>row[key]??'').join(',')).join('\n');downloadBlob(new Blob([text],{type:'text/csv;charset=utf-8'}),'井眼轨迹预测.csv')}
watch([wellGroupId,selectedWellboreId],()=>{clearPrediction();loadingTargets.value=true;bores.value=[];measured.value=[];measuredPlot.value=[];neighborTracks.value=[];referenceFrame.value=null;versions.value=[];boreId.value=null;wellId.value=null;versionId.value=null;if(mounted)refresh()})
onMounted(async()=>{window.addEventListener('drilling-automation-updated',onSourceUpdate);window.addEventListener('drilling-survey-updated',onSourceUpdate);window.addEventListener('drilling-survey-version-changed',onSourceUpdate);try{if(!wellGroupId.value||!wells.value.length)await loadWellGroups();if(disposed)return;mounted=true;await refresh();if(disposed)return}catch(e){error.value=e.message||'工作区初始化失败'}})
onBeforeUnmount(()=>{disposed=true;mounted=false;generation++;refreshGeneration++;sourceUpdates.close();window.removeEventListener('drilling-automation-updated',onSourceUpdate);window.removeEventListener('drilling-survey-updated',onSourceUpdate);window.removeEventListener('drilling-survey-version-changed',onSourceUpdate)})
</script>
