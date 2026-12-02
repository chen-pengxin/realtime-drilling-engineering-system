<template>
  <DrillingPageFrame title="工程参数管理" :show-field="false">
    <el-alert v-if="!fieldId" title="暂无可配置的工程范围" type="warning" :closable="false" />
    <section v-else class="config-layout">
      <div class="panel"><div class="panel-title"><span>工程统一参数 v{{ currentConfig?.engineering_config_version || '—' }}</span><el-button type="primary" :loading="saving" @click="save">保存为当前默认版本</el-button></div>
        <el-form :model="configForm" label-position="top" class="config-form">
          <el-tabs v-model="configTab">
          <el-tab-pane label="防碰评价与误差模型" name="1">
            <details open class="parameter-group"><summary>模型与扫描设置</summary><div class="config-section"><div class="field-grid model-selection-grid">
              <el-form-item label="不确定性模型类别"><el-select v-model="modelClass"><el-option label="标准" value="standard"/><el-option label="简化" value="simplified"/></el-select></el-form-item>
              <el-form-item label="不确定性模型"><el-select :model-value="configForm.algorithmDefaults.errorModel.modelVersion" @change="changeModel"><el-option v-for="m in categoryModels" :key="m.name" :label="errorModelName(m.name)" :value="m.name"/></el-select></el-form-item>
              <el-form-item label="不确定模型计算方法"><el-select v-model="configForm.algorithmDefaults.errorModel.radiusMethod"><el-option v-for="(label,key) in radiusMethodNames" :key="key" :value="key" :label="label"/></el-select></el-form-item>
              <el-form-item label="井筒中心距计算"><el-select v-model="configForm.algorithmDefaults.errorModel.distanceMethod"><el-option v-for="(label,key) in distanceMethodNames" :key="key" :value="key" :label="label"/></el-select></el-form-item>
              <el-form-item label="扫描步长（m）"><el-input-number v-model="configForm.algorithmDefaults.scanStep" :min="0.1" :step="0.5"/></el-form-item>
              <el-form-item label="误差椭球颜色"><div class="ellipsoid-color"><input type="color" aria-label="选择误差椭球颜色" :value="ellipsoidColor" @input="configForm.algorithmDefaults.errorModel.ellipsoidColor=$event.target.value"/><el-input v-model="configForm.algorithmDefaults.errorModel.ellipsoidColor" aria-label="误差椭球颜色值" placeholder="#dc2626" maxlength="7"/></div></el-form-item>
            </div></div></details>
            <details open class="parameter-group"><summary>默认误差参数</summary><ErrorModelSettings v-model="configForm.algorithmDefaults.errorModel.settings"/></details>
            <details :open="route.query.tab==='separationFactor'" class="parameter-group" id="separationFactor"><summary>分离系数计算公式</summary><div class="config-section"><div class="field-grid">
              <el-form-item class="formula-field" label="分离系数组合方法"><el-select v-model="sfMethodSelection" :disabled="sfFormulaLocked" class="mb12"><el-option v-for="option in sfMethodOptions" :key="option.value" :label="option.label" :value="option.value"/></el-select><p v-if="sfFormulaLocked" class="parameter-help">由“按各井误差模型确定”自动设置；如需自定义，先在模型与扫描设置中选择具体计算方法。</p></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('k')" :label="errorParameterLabel('k')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.k" :min="0.01" :step="0.1"/></el-form-item>
              <el-form-item :label="errorParameterLabel('referenceDiameterM')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.referenceDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
              <el-form-item :label="errorParameterLabel('neighborDiameterM')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.neighborDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('radiiMarginM')" :label="errorParameterLabel('radiiMarginM')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.radiiMarginM" :min="0" :step="0.1"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('sigmaPaM')" :label="errorParameterLabel('sigmaPaM')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.sigmaPaM" :min="0" :step="0.01"/></el-form-item>
            </div><SeparationFactorFormula :model="configForm.algorithmDefaults.errorModel"/></div></details>
            <details class="parameter-group" id="scanPrecision"><summary>邻井搜索与扫描精度</summary><div class="config-section">
              <details open class="parameter-group" id="automaticScreening"><summary>自动初筛</summary>
                <p class="parameter-help">轨迹插值固定使用最小曲率法，按测深分段建立含位置不确定性的包络。使用 KD 树检索候选段，三维方法同时按统一基准下的垂深区间筛选。</p>
                <div class="field-grid automatic-screening-grid">
                  <el-form-item label="自动初筛方法"><el-select v-model="configForm.algorithmDefaults.neighborScreeningMethod"><el-option v-for="option in neighborScreeningMethods" :key="option.value" :value="option.value" :label="option.label"/></el-select></el-form-item>
                  <el-form-item label="自动初筛外扩范围（m）"><el-input-number v-model="configForm.algorithmDefaults.neighborSearchMarginM" :min="0" :step="50"/></el-form-item>
                  <el-form-item label="测深分段长度（m）"><el-input-number v-model="configForm.algorithmDefaults.neighborScreeningSegmentLengthM" :min="1" :max="1000" :step="10"/></el-form-item>
                </div><p class="parameter-help">外扩范围作用于误差包络之外，同时保留可能达到风险阈值的井段。水平面 AABB 不按垂深排除井段；不同井的测深区间不直接比较。新数据到达时复用未变化的包络和扫描结果。</p>
              </details>
              <details class="parameter-group" id="manualScreening"><summary>手动初筛</summary><div class="field-grid">
                <el-form-item label="手动初筛范围（m）"><el-input-number v-model="configForm.algorithmDefaults.neighborManualSearchRadiusM" :min="0" :step="100"/></el-form-item>
              </div><p class="parameter-help">按整条轨迹水平包围盒之间的距离列出可选邻井。可在邻井列表中手动纳入或排除；手动排除不会被自动初筛覆盖。</p></details>
              <details class="parameter-group" id="geometryPrecision"><summary>扫描精度</summary><div class="field-grid">
                <el-form-item :label="errorParameterLabel('curveToleranceM')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.curveToleranceM" :min="0.00001" :step="0.001"/></el-form-item>
              </div><p class="parameter-help">弦高误差限控制最小曲率圆弧离散时的最大允许几何偏差，实际用于轨迹加密和初筛包络外扩。数值越小，离散点通常越多、计算量越大。扫描步长在“模型与扫描设置”中配置。</p></details>
            </div></details>
            <details :open="['2','riskThresholds'].includes(route.query.tab)" class="parameter-group" id="riskThresholds"><summary>风险阈值</summary><div class="config-section"><div class="field-grid">
              <el-form-item label="红色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.redSf" :min="0"/></el-form-item>
              <el-form-item label="橙色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.orangeSf" :min="0"/></el-form-item>
              <el-form-item label="黄色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.yellowSf" :min="0"/></el-form-item>
              <el-form-item label="红色井筒中心距上限（m）"><el-input-number v-model="configForm.algorithmDefaults.thresholds.redDistance" :min="0"/></el-form-item>
            </div><p class="parameter-help">井筒中心距小于或等于红色上限时，直接判为红色；其余按分离系数上限由红、橙、黄依次判级，超过黄色上限为蓝色。</p></div></details>
          </el-tab-pane>
          <el-tab-pane label="地磁参考" name="geomagnetic"><details open class="parameter-group"><summary>地磁参考</summary><div class="config-section"><GeomagneticSettings v-model="configForm.algorithmDefaults.geomagneticReference"/></div></details></el-tab-pane>
          <el-tab-pane label="轨迹再规划" name="planning"><PlanningScenarioEditor v-model="configForm.algorithmDefaults.planning" :catalog="catalog"/></el-tab-pane>
          <el-tab-pane label="工程闭环配置" name="4"><AutomationTriggerSettings v-model="configForm.algorithmDefaults.automation" @training="openTrainingSettings" />
<IncrementalLearningDialog v-model="trainingVisible" :field-id="fieldId" :policy="trainingPolicy" :templates="trainingTemplates" :field-name="fields.find(f=>Number(f.field_id)===Number(fieldId))?.field_name" @saved="trainingSaved" />
<details class="parameter-group" @toggle="e=>e.target.open&&loadAutomationJobs()"><summary>后台任务状态</summary><el-button @click="loadAutomationJobs">刷新</el-button><el-table :data="automationJobs" max-height="340" border empty-text="暂无后台任务"><el-table-column prop="well_name" label="井" min-width="100"/><el-table-column prop="wellbore_name" label="井眼" min-width="100"/><el-table-column label="处理阶段" min-width="110"><template #default="{row}">{{automationStage[row.stage]||row.stage}}</template></el-table-column><el-table-column label="状态" min-width="120"><template #default="{row}">{{automationState[row.status]||row.status}}</template></el-table-column><el-table-column prop="attempts" label="尝试次数" width="90"/><el-table-column label="说明" min-width="260"><template #default="{row}">{{row.error_message||automationMessage(row)}}</template></el-table-column></el-table></details><details open class="parameter-group"><summary>工程闭环配置</summary><div class="config-section"><div class="field-grid"><el-form-item label="预测步长（m）"><el-input-number v-model="configForm.algorithmDefaults.prediction.predictionStep" :min="0.1" :max="1000" :step="1"/></el-form-item><el-form-item label="预测模型来源"><el-select v-model="configForm.algorithmDefaults.prediction.modelSource"><el-option label="钻头姿态预测模型" value="ATTITUDE_V1"/><el-option label="模型仓库中的模型" value="CUSTOM"/></el-select></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" label="测斜传感器距钻头（m）"><el-input-number v-model="configForm.algorithmDefaults.prediction.sensorOffsetM" :min="3" :max="30"/></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" label="自动增量训练"><el-switch v-model="configForm.algorithmDefaults.prediction.autoIncrementalTraining"/></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" label="训练所需新增测点"><el-input-number v-model="configForm.algorithmDefaults.prediction.minimumNewSamples" :min="10" :max="10000"/></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" label="训练检查间隔（s）"><el-input-number v-model="configForm.algorithmDefaults.prediction.trainingIntervalSeconds" :min="10" :max="86400"/></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource!=='ATTITUDE_V1'" label="训练模型版本"><el-select v-model="configForm.algorithmDefaults.prediction.modelVersionId" :disabled="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" clearable filterable placeholder="未配置模型时不生成预测" @clear="configForm.algorithmDefaults.prediction.modelVersionId=null"><el-option v-for="model in models" :key="model.model_version_id" :label="`${model.model_name} · v${model.version_no}`" :value="model.model_version_id"/></el-select></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource!=='ATTITUDE_V1'" label="姿态推理模板"><el-select v-model="configForm.algorithmDefaults.prediction.templateRuntimePath" :disabled="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" clearable filterable placeholder="请选择推理适配器"><el-option v-for="template in templates" :key="template.template_id" :label="`${template.template_name} · ${template.runtime_path}`" :value="template.runtime_path"/></el-select></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'" label="模型版本"><router-link to="/drilling/tasks/prediction/overview">查看当前版本与历史版本</router-link></el-form-item><el-form-item label="推理设备"><el-select v-model="configForm.algorithmDefaults.prediction.device" :disabled="configForm.algorithmDefaults.prediction.modelSource==='ATTITUDE_V1'"><el-option label="自动" value="auto"/><el-option label="CPU" value="cpu"/><el-option label="GPU 0" value="cuda:0"/></el-select></el-form-item><el-form-item v-if="configForm.algorithmDefaults.prediction.modelSource!=='ATTITUDE_V1'" label="预测推理时限（s）"><el-input-number v-model="configForm.algorithmDefaults.prediction.timeoutSeconds" :min="1" :max="300"/></el-form-item><el-form-item label="模型异常处理"><el-tag>不生成预测点，仅评价实测轨迹</el-tag></el-form-item><el-form-item label="弹窗报警"><el-switch v-model="configForm.algorithmDefaults.prediction.popupAlarmEnabled"/></el-form-item><el-form-item label="声音报警"><el-switch v-model="configForm.algorithmDefaults.prediction.soundAlarmEnabled"/></el-form-item><el-form-item label="最低报警等级"><el-select v-model="configForm.algorithmDefaults.prediction.alertMinimumLevel"><el-option label="黄色及以上" value="YELLOW"/><el-option label="橙色及以上" value="ORANGE"/><el-option label="红色" value="RED"/></el-select></el-form-item></div><el-alert v-if="configForm.algorithmDefaults.prediction.modelSource!=='ATTITUDE_V1' && (!models.length || !templates.length)" title="训练模型或推理模板尚未登记" type="info" :closable="false">请在模型仓库登记模型与推理适配器。</el-alert></div></details></el-tab-pane>
          <el-tab-pane label="轨迹可视化" name="visualization"><details open class="parameter-group"><summary>轨迹可视化</summary><div class="config-section visualization-config"><TrajectoryStyleSettings v-model="configForm.algorithmDefaults.visualization" :trajectories="parameterBores" engineering /></div></details></el-tab-pane>
          </el-tabs>
        </el-form>
      </div>
      <div class="panel"><div class="panel-title">工程参数历史</div><el-table :data="versions"><el-table-column prop="config_version" label="版本" width="80"/><el-table-column prop="status" label="状态" width="80"/><el-table-column prop="create_time" label="创建时间" min-width="160"/><el-table-column label="操作" width="100"><template #default="s"><el-button v-if="String(s.row.status)!=='0'" link type="primary" @click="activate(s.row.config_version)">启用</el-button></template></el-table-column></el-table></div>
    </section>
  </DrillingPageFrame>
</template>

<script setup>
import {modelCategory,radiusMethodNames,distanceMethodNames,separationMethodNames,separationFormulaLocked,effectiveSeparationMethod,recommendedSeparationMethod} from '@/utils/engineeringErrorModels'

import { computed, onMounted, ref, watch } from 'vue'
import { neighborScreeningMethods } from '@/utils/neighborScreening'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'
import { activateFieldConfig, createFieldConfig, getCurrentFieldConfig, listFieldConfigs, listTrainingTemplates } from '@/api/drillingField'
import { listModels } from '@/api/drilling'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import TrajectoryStyleSettings from '../layout/TrajectoryStyleSettings.vue'
import PlanningScenarioEditor from '../layout/PlanningScenarioEditor.vue'
import SegmentConstraints from '../layout/SegmentConstraints.vue'
import ParameterFields from '../layout/ParameterFields.vue'
import {engineCatalog,listWellbores} from '@/api/drillingRegistry'
import ErrorModelSettings from '../layout/ErrorModelSettings.vue'
import SeparationFactorFormula from '../layout/SeparationFactorFormula.vue'
import AutomationTriggerSettings from './AutomationTriggerSettings.vue'
import IncrementalLearningDialog from '../tasks/prediction/IncrementalLearningDialog.vue'
import {getIncrementalLearning} from '../tasks/prediction/api'
import GeomagneticSettings from '../layout/GeomagneticSettings.vue'
import {errorModelName,errorParameterLabel,separationFactorParameterKeys} from '@/utils/engineeringErrorModels'
import { useDrillingContext } from '../composables/useDrillingContext'
const catalog=ref({models:[],algorithms:['SLSQP'],sf_methods:[]})
const route=useRoute()
const scalarModel=computed(()=>configForm.algorithmDefaults.errorModel.settings?.uncertainty_model?.type==='md_scalar_radius')
const settingsJson=ref('')
const sfParameterKeys=computed(()=>separationFactorParameterKeys(configForm.algorithmDefaults.errorModel))
const sfFormulaLocked=computed(()=>separationFormulaLocked(configForm.algorithmDefaults.errorModel))
const sfMethodSelection=computed({get:()=>effectiveSeparationMethod(configForm.algorithmDefaults.errorModel),set:value=>{if(!sfFormulaLocked.value)configForm.algorithmDefaults.errorModel.sfMethod=value}})
const sfMethodOptions=computed(()=>{const value=sfMethodSelection.value==='project_rss'?recommendedSeparationMethod(configForm.algorithmDefaults.errorModel):sfMethodSelection.value;return [{value,label:separationMethodNames.major_axis_sum},{value:'project_rss',label:separationMethodNames.project_rss}]})
function syncSettingsJson(){settingsJson.value=JSON.stringify(configForm.algorithmDefaults.errorModel.settings,null,2)}
function applySettingsJson(value){try{const s=JSON.parse(value);if(!catalog.value.models.some(m=>m.name===s.uncertainty_model?.type))throw Error('请选择支持的轨道不确定性模型');configForm.algorithmDefaults.errorModel.settings=s;configForm.algorithmDefaults.errorModel.modelVersion=s.uncertainty_model.type;syncSettingsJson()}catch(e){ElMessage.error('模型配置无效：'+e.message)}}
const modelClass=computed({get:()=>modelCategory(configForm.algorithmDefaults.errorModel.modelVersion),set:category=>{const first=catalog.value.models.find(m=>modelCategory(m.name)===category);if(first)changeModel(first.name)}})
const categoryModels=computed(()=>catalog.value.models.filter(m=>modelCategory(m.name)===modelClass.value))
function changeModel(name){const model=catalog.value.models.find(m=>m.name===name);if(model){configForm.algorithmDefaults.errorModel.modelVersion=name;configForm.algorithmDefaults.errorModel.mode=name==='md_scalar_radius'?'NATIVE_RADIUS':'ISCWSA';configForm.algorithmDefaults.errorModel.settings=JSON.parse(JSON.stringify(model.settings));syncSettingsJson()}}
const { fields,fieldId, currentConfig, configForm, loadFields, loadFieldContext } = useDrillingContext(); const versions=ref([]); const models=ref([]); const templates=ref([]); const saving=ref(false); const configTab=ref(route.query.tab==='visualization'?'visualization':'1')
watch(()=>[configForm.algorithmDefaults.errorModel.radiusMethod,configForm.algorithmDefaults.errorModel.modelVersion,configForm.algorithmDefaults.errorModel.settings?.uncertainty_model?.type,configForm.algorithmDefaults.errorModel.sfMethod],(value,previous)=>{
  const model=configForm.algorithmDefaults.errorModel
  if(separationFormulaLocked(model)){
    const method=effectiveSeparationMethod(model)
    if(model.sfMethod!==method)model.sfMethod=method
  }else if(previous&&value[0]!==previous[0])model.sfMethod=recommendedSeparationMethod(model)
},{immediate:true,flush:'sync'})
const ellipsoidColor=computed(()=>/^#[0-9a-f]{6}$/i.test(configForm.algorithmDefaults.errorModel.ellipsoidColor||'')?configForm.algorithmDefaults.errorModel.ellipsoidColor:'#dc2626')
const trainingVisible=ref(false),trainingPolicy=ref({})
const trainingTemplates=computed(()=>templates.value.filter(t=>{try{return (typeof t.hyperparam_schema_json==='string'?JSON.parse(t.hyperparam_schema_json||'{}'):t.hyperparam_schema_json||{}).capability!=='INFERENCE'}catch{return true}}))
async function openTrainingSettings(){try{const result=await getIncrementalLearning(fieldId.value);trainingPolicy.value=result.policy||{};trainingVisible.value=true}catch(e){ElMessage.error(e.message||'增量训练策略读取失败')}}
function trainingSaved(result){trainingPolicy.value=result.policy||{}}
const automationJobs=ref([])
const automationStage={PREPARE:'绑定版本',COLLISION:'实钻防碰',PREDICTION:'姿态预测',PREDICTED_COLLISION:'预测防碰',REPLANNING:'自动再规划',LEARNING:'训练调度'}
const automationState={NOT_REQUIRED:'无需再规划',QUEUED:'等待处理',RUNNING:'处理中',SUCCEEDED:'已完成',RETRY:'等待重试',FAILED:'失败，需检查',INCOMPLETE:'部分井对评价失败',WAITING_CONFIGURATION:'等待参数确认',WAITING_MODEL:'等待模型配置',WAITING_TARGET:'等待设计目标',SUPERSEDED:'已被新版本替代',NO_NEIGHBORS:'无有效邻井',DISABLED:'已停用',WAITING_TRIGGER:'未达到触发条件',LAGGING:'快照已计算，等待最新数据',NO_SOLUTION:'未得到可用方案'}
function automationMessage(row){try{return JSON.parse(row.result_json||'{}').message||''}catch{return ''}}
async function loadAutomationJobs(){if(!fieldId.value)return;try{automationJobs.value=await request({url:`/api/drilling/fields/${fieldId.value}/automation/status`})}catch(e){ElMessage.error(e.message||'后台任务状态读取失败')}}
const planning=computed(()=>configForm.algorithmDefaults.planning)
const geometryKeys=['inclination_bounds_deg','max_segment_bend_deg']
const targetSolverKeys=['optimization_target_radius_m','optimization_sf_buffer','centerline_buffer_m','centerline_optimization_buffer_m']
const searchSolverKeys=['initial_search_attempts','optimization_starts','feasibility_max_nfev','max_function_evaluations','retain_feasible_iterates','random_seed']
const validationSamplingKeys=['planned_survey_max_step_m','optimization_cells_per_segment','optimization_offset_scan_step_m','scan_stations_per_arc','collision_cells_per_arc']
const samplingSolverKeys=['planned_survey_interval_m','planned_survey_max_step_m','optimization_offset_scan_step_m','optimization_cells_per_segment','scan_stations_per_arc']
function nativeSubset(keys,solver=false){return computed({get:()=>Object.fromEntries(Object.entries(solver?planning.value.nativeOptions.solver||{}:planning.value.nativeOptions).filter(([key])=>keys.includes(key))),set:value=>{if(solver)planning.value.nativeOptions.solver={...planning.value.nativeOptions.solver,...value};else planning.value.nativeOptions={...planning.value.nativeOptions,...value}}})}
const validationSamplingSettings=nativeSubset(validationSamplingKeys)
const geometrySettings=nativeSubset(geometryKeys),targetSolverSettings=nativeSubset(targetSolverKeys,true),searchSolverSettings=nativeSubset(searchSolverKeys,true),samplingSolverSettings=nativeSubset(samplingSolverKeys,true)
const otherSolverSettings=computed({get:()=>Object.fromEntries(Object.entries(planning.value.nativeOptions.solver||{}).filter(([key])=>![...targetSolverKeys,...searchSolverKeys,...samplingSolverKeys,'max_seconds_per_run','maxiter'].includes(key))),set:value=>{planning.value.nativeOptions.solver={...planning.value.nativeOptions.solver,...value}}})
const otherNativeSettings=computed({get:()=>Object.fromEntries(Object.entries(planning.value.nativeOptions).filter(([key])=>![...geometryKeys,...validationSamplingKeys,'trajectory_mode','n_segments','arc_segment_model','centerline_min_distance_m','solver'].includes(key))),set:value=>{planning.value.nativeOptions={...planning.value.nativeOptions,...value}}})
const solverLabels={ALL:'全部并行',SLSQP:'SLSQP','trust-constr':'trust-constr',COBYLA:'COBYLA',COBYQA:'COBYQA',SLSQP_ECI:'SLSQP-ECI'}
const solverLabel=value=>solverLabels[value]||value
async function load(){if(!fieldId.value)return;const [configResult,modelResult,templateResult]=await Promise.allSettled([listFieldConfigs(fieldId.value),listModels(fieldId.value),listTrainingTemplates(fieldId.value)]);if(configResult.status==='fulfilled')versions.value=configResult.value||[];if(modelResult.status==='fulfilled')models.value=modelResult.value?.models||[];if(templateResult.status==='fulfilled')templates.value=templateResult.value||[];await getCurrentFieldConfig(fieldId.value)}
async function save(){if(!fieldId.value)return;if(!/^#[0-9a-f]{6}$/i.test(configForm.algorithmDefaults.errorModel.ellipsoidColor||'')){ElMessage.warning('椭球颜色请填写六位十六进制颜色，例如 #dc2626');return}const prediction=configForm.algorithmDefaults.prediction;if(prediction.modelSource!=='ATTITUDE_V1'&&prediction.modelVersionId&&!prediction.templateRuntimePath){ElMessage.warning('选择训练模型版本后，还需要选择姿态推理模板');return}if(!currentConfig.value?.engineering_config_version){ElMessage.warning('工程参数版本尚未读取完成，请刷新后重试');return}saving.value=true;try{
  // Keep one project-level wait setting authoritative. The legacy aliases are
  // written with the same value so an older gateway cannot reintroduce a
  // shorter hidden deadline.
  const planning={...(configForm.algorithmDefaults.planning||{})}
  const wait=Number(planning.realtimeBudgetSeconds||planning.taskTimeoutSeconds||30)
  planning.nativeOptions={...planning.nativeOptions,solver:{...planning.nativeOptions?.solver,maxiter:planning.maxIterations}}
  planning.realtimeBudgetSeconds=wait
  planning.realtimeExecutionTimeoutSeconds=wait
  planning.taskTimeoutSeconds=wait
  for(const p of Object.values(planning.scenarios||{})){
    const sceneWait=Number(p.realtimeBudgetSeconds??p.taskTimeoutSeconds??30)
    p.nativeOptions={...p.nativeOptions,solver:{...p.nativeOptions?.solver,maxiter:p.maxIterations}}
    p.realtimeBudgetSeconds=sceneWait;p.realtimeExecutionTimeoutSeconds=sceneWait;p.taskTimeoutSeconds=sceneWait
  }
  const errorModel={...configForm.algorithmDefaults.errorModel,sfMethod:effectiveSeparationMethod(configForm.algorithmDefaults.errorModel)}
  const algorithmDefaults={...configForm.algorithmDefaults,errorModel,planning}
  await createFieldConfig(fieldId.value,{...configForm,engineeringConfigVersion:currentConfig.value?.engineering_config_version,algorithmDefaults});await loadFieldContext();await load();ElMessage.success('新工程参数版本已保存并设为当前默认')}catch(e){ElMessage.error(e.message||'配置保存失败')}finally{saving.value=false}}
async function activate(version){try{await activateFieldConfig(fieldId.value,version);await loadFieldContext();await load();ElMessage.success(`已启用配置 v${version}`)}catch(e){ElMessage.error(e.message||'配置启用失败')}}
const parameterBores=ref([])
watch(fields,async rows=>{const results=await Promise.allSettled(rows.map(async f=>(await listWellbores(f.field_id)).map(b=>({...b,access_field_id:f.field_id}))));const unique=new Map();for(const result of results)if(result.status==='fulfilled')for(const b of result.value)if(!unique.has(b.wellbore_id))unique.set(b.wellbore_id,b);parameterBores.value=[...unique.values()]},{immediate:true})
watch(fieldId,async()=>{await load();syncSettingsJson()});watch(()=>configForm.algorithmDefaults.errorModel.settings,syncSettingsJson,{deep:true});watch(()=>route.query.tab,value=>{if(['errorModel','separationFactor','2','riskThresholds'].includes(value))configTab.value='1';if(value==='visualization')configTab.value=value});onMounted(async()=>{try{catalog.value=await engineCatalog()}catch(e){ElMessage.error('读取引擎配置失败：'+e.message)}await loadFields();await load();syncSettingsJson()})
</script>

<style scoped>.config-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}.panel{padding:16px;border:1px solid var(--el-border-color-light);background:var(--el-bg-color);min-width:0}.panel-title{display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;color:var(--el-text-color-primary);font-weight:600;margin-bottom:14px}.config-form{min-width:0}.config-form :deep(.el-form-item__label){height:auto;line-height:1.5;white-space:normal}.config-form :deep(.el-collapse-item__header){height:auto;min-height:44px;line-height:1.5;padding-block:8px}.config-form :deep(.el-tabs__nav-wrap){max-width:100%}.config-section{padding:14px 0;border-top:1px solid var(--el-border-color-light)}.config-section:first-child{border-top:0;padding-top:0}.config-section h3,.config-section h4{margin:0 0 12px;color:var(--el-text-color-primary)}.config-section h4{font-size:12px;color:var(--el-text-color-regular)}.formula-field{grid-column:1/-1;min-width:0}.formula-field :deep(.el-form-item__content){min-width:0;max-width:100%}.parameter-help{margin:6px 0 0;font-size:12px;line-height:1.6;color:var(--el-text-color-regular)}.field-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 16px}.field-grid :deep(.el-input-number),.field-grid :deep(.el-select),.field-grid :deep(.el-input){width:100%}.field-grid :deep(.el-tag){white-space:nowrap}@media(max-width:1200px){.field-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:900px){.config-layout{grid-template-columns:1fr}.field-grid{grid-template-columns:minmax(0,1fr)}}
</style>

<style scoped>.parameter-group{border:1px solid var(--el-border-color-light);border-radius:4px;padding:0 14px;margin-bottom:12px}.parameter-group>summary{padding:12px 0;cursor:pointer;font-weight:600;color:var(--el-text-color-primary)}.parameter-group[open]>summary{border-bottom:1px solid var(--el-border-color-lighter);margin-bottom:12px}.mb12{margin-bottom:12px;width:100%}.visualization-config{max-width:560px}</style>

<style scoped>.parameter-group>.field-grid,.parameter-group>.parameter-fields{margin-top:14px}.parameter-group .constraint-editor{margin:10px 0 14px}.constraint-summary{line-height:1.6}.solver-selection{grid-column:1/-1;max-width:620px}.ellipsoid-color{display:flex;align-items:center;gap:8px;width:100%}.ellipsoid-color input[type=color]{flex:0 0 42px;width:42px;height:32px;padding:2px;border:1px solid var(--el-border-color);border-radius:4px;cursor:pointer}</style>
