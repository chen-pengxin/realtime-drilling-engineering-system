<template>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="pose-error" />
  <el-alert v-if="!loadingTargets && !targetBores.length" :title="noDrillingTargetMessage" type="info" show-icon :closable="false" class="pose-error" />
  <el-alert v-if="viewingHistory" :title="`正在查看历史结果：${boreLabel(selectedBore)}（只读）`" type="info" :closable="false" class="pose-error" />
  <div class="pose-workspace">
    <aside class="pose-panel">
      <header class="pose-panel-header"><h3>预测输入</h3></header>
      <div class="pose-panel-body">
        <el-form label-position="top">
          <el-form-item :label="viewingHistory?'历史井眼（只读）':'正钻井眼'"><div v-if="viewingHistory">{{boreLabel(selectedBore)}}</div><WellboreSelect v-else v-model="boreId" :rows="targetBores" @change="changeWell" /></el-form-item>
          <el-form-item label="测斜数据版本"><el-select v-model="versionId" :disabled="viewingHistory" @change="changeVersion"><el-option v-for="version in versions" :key="version.survey_version_id" :value="version.survey_version_id" :label="`v${version.version_no} · MD ${formatNumber(version.max_md, 1)}`" /></el-select></el-form-item>
          <el-form-item label="向前预测距离"><QuantityInput quantity="length" canonical-unit="m" :model-value="predictionRange.trend" :controls="false" disabled /><router-link to="/drilling/basic/config?tab=4">工程闭环配置</router-link></el-form-item>
          <el-form-item label="推理设备"><el-select v-model="form.device" @change="clearPrediction"><el-option label="自动选择" value="auto"/><el-option label="CPU" value="cpu"/><el-option label="GPU 0" value="cuda:0"/></el-select></el-form-item>
          <el-form-item label="实时跟随"><el-switch v-model="autoFollow" :disabled="!targetEligible || viewingHistory" active-text="跟随最新测斜版本" /></el-form-item>
          <el-button type="primary" :loading="busy" :disabled="!targetEligible || viewingHistory || !latest || !modelReady" style="width:100%" @click="runPrediction">运行轨迹预测</el-button>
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
        <el-descriptions-item label="当前井斜">{{ formatNumber(latest?.inclination) }} °</el-descriptions-item>
        <el-descriptions-item label="当前方位">{{ formatNumber(latest?.azimuth) }} °</el-descriptions-item>
        <el-descriptions-item label="预测终点 MD">{{ formatNumber(predicted.at(-1)?.md,1) }} m</el-descriptions-item>
      </el-descriptions>
      <el-alert v-if="targetEligible && !viewingHistory && !modelReady" title="预测模型尚未配置" type="info" :closable="false" class="pose-error">请先在模型仓库启用模型。</el-alert>
      <section class="pose-panel pose-view">
        <div class="pose-panel-header"><h3>预测结果</h3><div><el-button icon="Setting" @click="settingsOpen=true">视图设置</el-button><el-button :disabled="!predicted.length" @click="exportResults">导出预测 CSV</el-button></div></div>
        <div class="pose-legend"><span><i :style="{background:actualStyle.color,opacity:actualStyle.opacity}"></i>实测轨迹</span><span><i :style="{background:predictedStyle.color,opacity:predictedStyle.opacity}"></i>模型预测</span><span>坐标 N / E / TVD · m</span></div>
        <el-tabs v-model="activeView">
          <el-tab-pane label="3D 轨迹" name="3d"><div v-if="activeView==='3d'" class="pose-scene"><TrajectoryPlot :camera="sceneCamera" @camera-change="onSceneCamera" v-if="trajectories.length" :trajectories="trajectories" :hidden="hidden" @visibility-change="hidden=$event" :grid="grid" :legend="legend" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :azimuth="azimuth" view="3d"/><el-empty v-else description="暂无井眼轨迹" class="pose-empty" /></div></el-tab-pane>
          <el-tab-pane label="2D 投影" name="2d"><div v-if="activeView==='2d' && measured.length" class="pose-projections"><TrajectoryPlot :camera="sceneCamera" @camera-change="onSceneCamera" v-for="view in ['vertical','horizontal']" :key="view" :view="view" :trajectories="trajectories" :hidden="hidden" @visibility-change="hidden=$event" :grid="grid" :legend="legend" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :azimuth="azimuth" /></div><div v-else-if="activeView==='2d'" class="pose-empty">暂无测斜数据</div></el-tab-pane>
          <el-tab-pane label="姿态趋势" name="attitude"><PredictionPlots v-if="activeView==='attitude' && measured.length" :wellbore="selectedBore" :measured="measured" :predicted="predicted" :grid="grid" :legend="legend" @visibility-change="hidden=$event" :hidden="hidden" attitude/><div v-else-if="activeView==='attitude'" class="pose-empty">暂无姿态数据</div></el-tab-pane>
          <el-tab-pane label="预测轨迹表" name="table"><div class="pose-table"><el-table empty-text="未生成预测结果" :data="predicted" max-height="520"><el-table-column v-for="column in columns" :key="column.key" :label="column.label" min-width="100"><template #default="{row}">{{ formatNumber(row[column.key]) }}</template></el-table-column></el-table></div></el-tab-pane>
          <el-tab-pane label="预测历史" name="history"><div class="pose-table"><el-table :data="history" max-height="520"><el-table-column prop="well_name" label="井" min-width="140"/><el-table-column prop="wellbore_name" label="井眼" min-width="110"/><el-table-column prop="create_time" label="时间" min-width="160"/><el-table-column prop="model_version" label="模型版本" width="100"/><el-table-column prop="prediction_step" label="预测距离（m）" width="130"/><el-table-column prop="status" label="状态" min-width="150"/><el-table-column label="结果" width="80"><template #default="{row}"><el-button link type="primary" @click="showHistory(row)">查看</el-button></template></el-table-column></el-table></div></el-tab-pane>
        </el-tabs>
        <div class="pose-result-strip"><div><small>当前姿态 · 井斜 / 方位</small><b>{{task?.result?.zero_length_pose?`${formatNumber(task.result.zero_length_pose.inclination)}° / ${formatNumber(task.result.zero_length_pose.azimuth)}°`:'— / —'}}</b></div><div><small>控制范围 {{predictionRange.control}} m · 井斜 / 方位</small><b>{{ attitudeAt(predictionRange.control) }}</b></div><div><small>趋势范围 {{predictionRange.trend}} m · 井斜 / 方位</small><b>{{ attitudeAt(predictionRange.trend) }}</b></div><div><small>预测来源</small><b>{{ predicted.length ? '训练模型' : '等待模型结果' }}</b><em>{{ task?.created_at || '未运行' }}</em></div></div>
      </section>
    </section>
    <aside class="pose-context">
      <section class="pose-panel"><header class="pose-panel-header"><h3>当前模型</h3><el-tag :type="modelReady?'success':'info'">{{ modelReady?'已启用':'待配置' }}</el-tag></header><div class="pose-panel-body"><el-form-item v-if="builtinSelected && builtin" label="模型版本"><el-select :model-value="builtin.active_version" @change="switchBuiltinVersion"><el-option v-for="item in builtin.versions" :key="item.version" :value="item.version" :label="item.version + (item.status==='ACTIVE'?'（当前）':item.status==='CANDIDATE'?'（待核对）':'（历史）')"/></el-select></el-form-item><p v-if="builtinSelected">增量训练：{{learningStatus(builtinTraining.status)}}<span v-if="builtinTraining.message"> · {{builtinTraining.message}}</span></p><dl class="pose-facts"><div><dt>模型</dt><dd>{{ activeModel?.model_name || '—' }}</dd></div><div><dt>版本</dt><dd>{{ activeModel ? (builtinSelected?activeModel.version_no:'v'+activeModel.version_no) : '—' }}</dd></div><div><dt>推理设备</dt><dd>{{ form.device }}</dd></div><div><dt>预测步长</dt><dd>{{ form.step }} m</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>位置与数据来源</h3></header><div class="pose-panel-body"><dl class="pose-facts"><div v-for="axis in ['north','east','tvd']" :key="axis"><dt>{{ axis==='north'?'N':axis==='east'?'E':'TVD' }}</dt><dd>{{ formatNumber(latest?.[axis]) }} m</dd></div><div><dt>测斜版本</dt><dd>{{ currentVersion ? 'v'+currentVersion.version_no : '—' }}</dd></div><div><dt>数据源</dt><dd>{{ currentVersion?.source_format || '实测测斜' }}</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>模型评估与导向结果</h3></header><div class="pose-panel-body"><dl class="pose-facts"><div><dt>工具面（°）</dt><dd>{{formatNumber(task?.result?.toolface_deg)}}</dd></div><div><dt>滑动 / 复合比例</dt><dd>{{formatNumber(task?.result?.sliding_ratio)}} / {{formatNumber(task?.result?.composite_ratio)}}</dd></div><div><dt>评估指标</dt><dd>{{task?.result?.metrics?JSON.stringify(task.result.metrics):'—'}}</dd></div></dl></div></section>
      <section class="pose-panel"><header class="pose-panel-header"><h3>自动增量更新</h3><el-tag :type="learningPolicy?.enabled?'success':'info'">{{ learningPolicy?.enabled?'已开启':'未开启' }}</el-tag></header><div class="pose-panel-body"><dl class="pose-facts"><div><dt>状态</dt><dd>{{ learningStatus(learningState?.status) }}</dd></div><div><dt>新增样本</dt><dd>{{ learningState?.newSamples ?? 0 }} / {{ learningPolicy?.minimumNewSamples ?? 10 }}</dd></div><div><dt>已训练至</dt><dd>{{ formatNumber(learningState?.trainedThroughMd,1) }} m</dd></div></dl><el-alert v-if="learningState?.activationBlockedReason" :title="learningState.activationBlockedReason" type="warning" :closable="false"/><p v-if="learningState?.error" class="pose-muted">{{ learningState.error }}</p></div></section>
    </aside>
  </div>
  <el-drawer v-model="settingsOpen" title="可视化设置" size="min(340px, 100vw)"><TrajectoryViewSettings :trajectories="trajectories" v-model:hidden="hidden" v-model:markers="markers" v-model:show-targets="showTargets" v-model:show-start-point="showStartPoint" v-model:grid="grid" v-model:legend="legend" v-model:azimuth="azimuth" /></el-drawer>
  <footer class="pose-bottom"><span>当前井 <b>{{ currentWell?.well_code || '—' }}</b></span><span>实测站点 <b>{{ measured.length }}</b> · 预测站点 <b>{{ predicted.length }}</b></span><span>数据刷新 <b>{{ updatedAt }}</b></span></footer>
</template>
<script setup>
const sceneCamera=ref(null)
function onSceneCamera(event){sceneCamera.value=event.camera;azimuth.value=event.azimuth}
import {predictionDistances} from '@/utils/predictionAssessment'
import WellboreSelect from '@/views/drilling/layout/WellboreSelect.vue'
import { computed, onMounted, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listModels, listPredictionTasks, startPrediction } from '@/api/drilling'
import { listWellbores,boreVersions,trajectoryVersion } from '@/api/drillingRegistry'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import PredictionPlots from './PredictionPlots.vue'
import { useDrillingContext } from '../../composables/useDrillingContext'
import { decode, downloadBlob, formatNumber, getIncrementalLearning, learningStatus,readBuiltinPredictionModels,activateBuiltinPredictionModel } from './api'
import {trajectoryIdentity} from '@/utils/wellboreHierarchy'
import {drillingTargets,noDrillingTargetMessage} from '@/utils/drillingTarget'
import TrajectoryViewSettings from '../../layout/TrajectoryViewSettings.vue'
import {provideTrajectoryAppearance} from '../../composables/useTrajectoryAppearance'
const { fieldId, wells, configForm, loadFields, loadFieldContext } = useDrillingContext()
const bores=ref([]),boreId=ref(null),measuredPlot=ref([]),wellId=ref(null), versionId=ref(null), versions=ref([]), measured=ref([]), task=ref(null), models=ref([]), history=ref([]), learning=ref(null)
const boreLabel=b=>[b?.block_name,b?.field_name,b?.well_name||b?.well_code,b?.wellbore_name||b?.wellbore_code].filter(Boolean).join(' / ')
const busy=ref(false), error=ref(''), autoFollow=ref(true), showMeasured=ref(true), showPredicted=ref(true), activeView=ref('3d'), updatedAt=ref('—')
const viewingHistory=ref(false),loadingTargets=ref(true)
const form=reactive({step:9,device:'auto'})
let disposed=false, generation=0, refreshGeneration=0, timer, mounted=false, refreshing=false, following=false, lastAutomaticInput=''
const settingsOpen=ref(false),appearance=provideTrajectoryAppearance('prediction')
const hidden=ref([]),markers=ref(false),showTargets=ref(false),showStartPoint=ref(false),grid=ref(true),legend=ref(true),azimuth=ref(0)
const selectedBore=computed(()=>bores.value.find(b=>Number(b.wellbore_id)===Number(boreId.value))||{})
const targetBores=computed(()=>drillingTargets(bores.value,fieldId.value))
const targetEligible=computed(()=>targetBores.value.some(b=>Number(b.wellbore_id)===Number(boreId.value)))
const actualStyle=computed(()=>appearance.styleFor({...trajectoryIdentity(selectedBore.value),kind:'ACTUAL'}))
const predictedStyle=computed(()=>appearance.styleFor({...trajectoryIdentity(selectedBore.value),kind:'PREDICTED'}))
const currentWell=computed(()=>wells.value.find(row=>Number(row.well_id)===Number(wellId.value)))
const currentVersion=computed(()=>versions.value.find(row=>Number(row.survey_version_id)===Number(versionId.value)))
const latest=computed(()=>measured.value.at(-1))
const predictionRange=computed(()=>predictionDistances(configForm.algorithmDefaults.prediction))
watch(()=>predictionRange.value.trend,value=>{form.step=value;clearPrediction()},{immediate:true})
const builtin=ref(null)
const builtinTraining=computed(()=>builtin.value?.training?.[String(boreId.value)]||{})
const builtinSelected=computed(()=>configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1')
const learningPolicy=computed(()=>builtinSelected.value?{enabled:configForm.algorithmDefaults.prediction.autoIncrementalTraining,minimumNewSamples:configForm.algorithmDefaults.prediction.minimumNewSamples}:learning.value?.policy)
const learningState=computed(()=>builtinSelected.value?{...builtinTraining.value,newSamples:builtinTraining.value.new_samples,trainedThroughMd:builtinTraining.value.new_observed_through_md}:learning.value?.state)
const activeModel=computed(()=>builtinSelected.value?(builtin.value?{model_version_id:builtin.value.active_version,model_name:'钻头姿态预测模型',version_no:builtin.value.active_version}:null):models.value.find(row=>Number(row.model_version_id)===Number(configForm.algorithmDefaults.prediction.modelVersionId)))
const modelReady=computed(()=>Boolean(activeModel.value && (builtinSelected.value || configForm.algorithmDefaults.prediction.templateRuntimePath)))
const predicted=computed(()=>{const result=task.value?.result;return result?.predicted_stations || (result?.predicted_pose?[result.predicted_pose]:[])})
const trajectories=computed(()=>{const lines=[];if(measured.value.length>1)lines.push({...trajectoryIdentity(selectedBore.value),id:'measured',kind:'ACTUAL',label:'实测井眼轨迹',points:measuredPlot.value.length?measuredPlot.value:measured.value});if(predicted.value.length)lines.push({...trajectoryIdentity(selectedBore.value),id:'predicted',kind:'PREDICTED',label:'模型预测轨迹',points:[...measured.value.slice(-1),...predicted.value]});return lines})
function updateLayers(){hidden.value=[...hidden.value.filter(id=>!['measured','predicted'].includes(id)),...(!showMeasured.value?['measured']:[]),...(!showPredicted.value?['predicted']:[])]}
watch(hidden,value=>{showMeasured.value=!value.includes('measured');showPredicted.value=!value.includes('predicted')})
const columns=[{key:'md',label:'MD（m）'},{key:'inclination',label:'井斜（°）'},{key:'azimuth',label:'方位（°）'},{key:'north',label:'N（m）'},{key:'east',label:'E（m）'},{key:'tvd',label:'TVD（m）'}]
function clearPrediction() {
  generation++
  task.value=null
  error.value=''
  lastAutomaticInput=''
}
function attitudeAt(step) {
  const baseMd=task.value?.result?.bit_md ?? latest.value?.md
  const row=predicted.value.find(row=>Math.abs(Number(row.md)-Number(baseMd)-step)<0.01)
  return row?`${formatNumber(row.inclination)}° / ${formatNumber(row.azimuth)}°`:'— / —'
}
async function loadHistory() {
  const id=fieldId.value
  const rows=await listPredictionTasks(id)||[]
  if(!disposed&&id===fieldId.value) history.value=rows
}
async function changeWell() {
  clearPrediction()
  viewingHistory.value=false
  const run=generation, id=fieldId.value
  measured.value=[];measuredPlot.value=[];versions.value=[];versionId.value=null;wellId.value=null
  const selected=targetBores.value.find(b=>Number(b.wellbore_id)===Number(boreId.value))
  if(!selected)return
  wellId.value=selected.well_id
  const rows=await boreVersions(id,selected.wellbore_id,'ACTUAL')||[]
  if(run!==generation) return
  versions.value=rows
  versionId.value=(rows.find(row=>Number(row.is_active)===1)||rows[0])?.survey_version_id||null
  await changeVersion()
  // Loading the workspace must finish before inference, so status polling
  // remains able to invalidate a slow prediction when the bore completes.
  if(autoFollow.value) void runAutomaticPrediction()
}
async function changeVersion() {
  clearPrediction()
  const run=generation
  measured.value=[];measuredPlot.value=[]
  if(!versionId.value) return
  const detail=await trajectoryVersion(fieldId.value,versionId.value)
  if(run!==generation) return
  measuredPlot.value=detail.plot_stations||[]
  measured.value=[...(detail.stations||[])].sort((a,b)=>Number(a.md)-Number(b.md))
  updatedAt.value=new Date().toLocaleTimeString('zh-CN')
}
async function runPrediction() {
  if(disposed||busy.value||!targetEligible.value||viewingHistory.value||!latest.value||!modelReady.value) return
  const run=generation
  busy.value=true; error.value='';task.value=null
  try {
    const result=await startPrediction({field_id:fieldId.value,well_id:wellId.value,survey_version_id:versionId.value,prediction_step:form.step,device:form.device,input_summary:{source:'prediction-workspace'}})
    if(disposed||run!==generation||!targetEligible.value||viewingHistory.value) return
    task.value=result
    if(result.status!=='SUCCEEDED') error.value=result.result?.message||'模型未返回预测结果'
    await loadHistory()
  } catch(e) {
    if(!disposed&&run===generation){task.value=null;error.value=e.response?.data?.detail||e.response?.data?.message||e.response?.data?.msg||e.message||'预测失败，请检查模型适配器'}
  } finally { busy.value=false }
}
async function runAutomaticPrediction() {
  if(!autoFollow.value||viewingHistory.value||!targetEligible.value||busy.value||!latest.value||!modelReady.value) return
  const signature=[fieldId.value,wellId.value,versionId.value,activeModel.value.model_version_id,configForm.algorithmDefaults.prediction.templateRuntimePath,form.step,form.device].join(':')
  if(signature===lastAutomaticInput) return
  lastAutomaticInput=signature
  await runPrediction()
}
async function refresh() {
  if(!fieldId.value) return
  const request=++refreshGeneration, id=fieldId.value
  refreshing=true
  try {
    await loadFieldContext()
    const [modelRows,learningData,builtinData]=await Promise.all([listModels(id).catch(()=>({models:[]})),getIncrementalLearning(id).catch(()=>null),builtinSelected.value?readBuiltinPredictionModels().catch(()=>null):Promise.resolve(null)])
    if(request!==refreshGeneration||id!==fieldId.value) return
    models.value=modelRows.models||[]; learning.value=learningData;builtin.value=builtinData;if(builtinSelected.value&&!builtinData)error.value='预测模型服务暂时不可用，实钻数据可正常查看'
    const rows=await listWellbores(id)
    if(disposed||request!==refreshGeneration||id!==fieldId.value)return
    bores.value=rows;loadingTargets.value=false
    if(!targetEligible.value)boreId.value=targetBores.value.find(b=>b.actual_version_id)?.wellbore_id||targetBores.value[0]?.wellbore_id||null
    await loadHistory()
    await changeWell()
  } catch(e) { if(request===refreshGeneration) error.value=e.message||'加载预测工作区失败' }
  finally { if(request===refreshGeneration){refreshing=false;loadingTargets.value=false} }
}
async function follow() {
  if(disposed||refreshing||following||!fieldId.value) return
  following=true
  const id=fieldId.value, well=wellId.value, run=generation
  const modelBefore=activeModel.value?.model_version_id
  const scriptBefore=configForm.algorithmDefaults.prediction.templateRuntimePath
  try {
    const available=await listWellbores(id)
    if(disposed||id!==fieldId.value||run!==generation)return
    bores.value=available
    // Status refresh also runs while inference is pending or follow is off.
    // A completion invalidates that inference's generation before it returns.
    if(!viewingHistory.value&&!targetEligible.value){
      boreId.value=targetBores.value.find(b=>b.actual_version_id)?.wellbore_id||targetBores.value[0]?.wellbore_id||null
      await changeWell();return
    }
    if(!autoFollow.value||viewingHistory.value||busy.value||!targetEligible.value||!wellId.value)return
    const [rows,learningData,modelRows,builtinData]=await Promise.all([boreVersions(id,boreId.value,'ACTUAL'),getIncrementalLearning(id).catch(()=>null),listModels(id).catch(()=>({models:[]})),builtinSelected.value?readBuiltinPredictionModels().catch(()=>null):Promise.resolve(null)])
    await loadFieldContext()
    if(id!==fieldId.value||well!==wellId.value||run!==generation) return
    learning.value=learningData; models.value=modelRows.models||[];builtin.value=builtinData
    const current=rows.find(row=>Number(row.is_active)===1)||rows[0]
    if(current&&Number(current.survey_version_id)!==Number(versionId.value)) {
      versions.value=rows; versionId.value=current.survey_version_id
      await changeVersion()
    } else if(modelBefore!==activeModel.value?.model_version_id||scriptBefore!==configForm.algorithmDefaults.prediction.templateRuntimePath) clearPrediction()
    await runAutomaticPrediction()
  } catch(e) { if(id===fieldId.value) error.value=e.message||'实时预测刷新失败' }
  finally { following=false }
}
async function showHistory(row) {
  const stored=decode(row.result_json)
  if(!stored.result?.predicted_pose&&!stored.result?.predicted_stations) { ElMessage.info(stored.result?.message||'该记录没有预测轨迹'); return }
  autoFollow.value=false;viewingHistory.value=true
  clearPrediction()
  const run=generation,id=fieldId.value
  const detail=await trajectoryVersion(id,row.survey_version_id)
  if(disposed||run!==generation||id!==fieldId.value)return
  boreId.value=detail.wellbore_id;wellId.value=detail.well_id
  versions.value=await boreVersions(id,detail.wellbore_id,'ACTUAL')||[]
  if(disposed||run!==generation||id!==fieldId.value)return
  versionId.value=row.survey_version_id
  await changeVersion()
  if(disposed||id!==fieldId.value||Number(versionId.value)!==Number(row.survey_version_id)||!viewingHistory.value)return
  task.value=stored; activeView.value='3d'
}
async function switchBuiltinVersion(version){
 try{await ElMessageBox.confirm('确认切换姿态预测模型版本？历史预测记录仍保留原版本。','切换模型版本',{type:'warning',confirmButtonText:'确认',cancelButtonText:'取消'});builtin.value=await activateBuiltinPredictionModel(version);clearPrediction();await runAutomaticPrediction()}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'模型版本切换失败')}
}
function exportResults(){const keys=columns.map(item=>item.key);const text='\ufeff'+keys.join(',')+'\n'+predicted.value.map(row=>keys.map(key=>row[key]??'').join(',')).join('\n');downloadBlob(new Blob([text],{type:'text/csv;charset=utf-8'}),'井眼轨迹预测.csv')}
watch(fieldId,()=>{clearPrediction();viewingHistory.value=false;loadingTargets.value=true;bores.value=[];measured.value=[];measuredPlot.value=[];versions.value=[];history.value=[];boreId.value=null;wellId.value=null;versionId.value=null;if(mounted)refresh()})
onMounted(async()=>{try{if(!fieldId.value||!wells.value.length)await loadFields();if(disposed)return;form.step=predictionRange.value.trend;form.device=configForm.algorithmDefaults.prediction.device||'auto';mounted=true;await refresh();if(disposed)return;timer=window.setInterval(follow,15000)}catch(e){error.value=e.message||'工作区初始化失败'}})
onBeforeUnmount(()=>{disposed=true;mounted=false;generation++;refreshGeneration++;window.clearInterval(timer)})
</script>
