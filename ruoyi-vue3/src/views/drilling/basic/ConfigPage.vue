<template>
  <DrillingPageFrame title="工程参数管理" :show-field="false">
    <el-alert v-if="!fieldId" title="暂无可配置的工程范围" type="warning" :closable="false" />
    <section v-else class="config-layout">
      <div class="panel"><div class="panel-title"><span>工程统一参数 v{{ currentConfig?.engineering_config_version || '—' }}</span><el-button type="primary" :loading="saving" @click="save">保存为当前默认版本</el-button></div>
        <el-form :model="configForm" label-position="top" class="config-form">
          <el-tabs v-model="configTab">
          <el-tab-pane label="防碰评价与误差模型" name="1"><details open class="parameter-group"><summary>防碰评价与误差模型</summary><div class="config-section"><div class="field-grid">
            <el-form-item v-if="sfParameterKeys.includes('k')" label="不确定性放大系数 K"><el-input-number v-model="configForm.algorithmDefaults.errorModel.k" :min="0.01" :step="0.1" /></el-form-item>
            <el-form-item label="轨道不确定性模型类别"><el-select v-model="modelClass"><el-option label="标准" value="standard"/><el-option label="简化" value="simplified"/></el-select></el-form-item><el-form-item label="轨道不确定性模型"><el-select :model-value="configForm.algorithmDefaults.errorModel.modelVersion" @change="changeModel"><el-option v-for="m in categoryModels" :key="m.name" :label="errorModelName(m.name)" :value="m.name" /></el-select></el-form-item>
            <el-form-item label="中心距关系"><el-select v-model="configForm.algorithmDefaults.errorModel.distanceMethod"><el-option v-for="(label,key) in distanceMethodNames" :key="key" :value="key" :label="label"/></el-select></el-form-item>
            <el-form-item label="不确定性半径计算方法"><el-select v-model="configForm.algorithmDefaults.errorModel.radiusMethod"><el-option v-for="(label,key) in radiusMethodNames" :key="key" :value="key" :label="label"/></el-select></el-form-item>
            <el-form-item label="正钻井井径（m）"><el-input-number v-model="configForm.algorithmDefaults.errorModel.referenceDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
            <el-form-item label="邻井井径（m）"><el-input-number v-model="configForm.algorithmDefaults.errorModel.neighborDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
            <el-form-item label="误差椭球指示颜色"><div class="ellipsoid-color"><input type="color" aria-label="选择误差椭球颜色" :value="ellipsoidColor" @input="configForm.algorithmDefaults.errorModel.ellipsoidColor=$event.target.value"/><el-input v-model="configForm.algorithmDefaults.errorModel.ellipsoidColor" aria-label="误差椭球颜色值" placeholder="#dc2626" maxlength="7"/></div></el-form-item>
            <el-form-item label="扫描步长（m）"><el-input-number v-model="configForm.algorithmDefaults.scanStep" :min="0.1" :step="0.5"/></el-form-item><el-form-item label="评价方式"><el-tag type="success">井间距法 / 分离系数法</el-tag></el-form-item>
            <el-form-item class="formula-field" label="分离系数计算公式"><el-select v-model="configForm.algorithmDefaults.errorModel.sfMethod" class="mb12"><el-option label="两井不确定半径相加" value="major_axis_sum"/><el-option v-if="configForm.algorithmDefaults.errorModel.sfMethod==='directional_sum'" label="两井不确定半径相加（兼容既有配置）" value="directional_sum"/><el-option label="独立不确定半径均方根" value="project_rss"/></el-select><div class="formula-readonly"><code>{{ sfFormula?.formula || '—' }}</code><span>{{ sfFormula?.definition || '—' }}</span></div></el-form-item>
            <el-form-item v-if="sfParameterKeys.includes('radiiMarginM')" label="附加净距裕量（m）"><el-input-number v-model="configForm.algorithmDefaults.errorModel.radiiMarginM" :min="0" :step="0.1" /></el-form-item>
            <el-form-item v-if="sfParameterKeys.includes('sigmaPaM')" label="附加位置标准差 σpa（m）"><el-input-number v-model="configForm.algorithmDefaults.errorModel.sigmaPaM" :min="0" :step="0.01" /></el-form-item>
            <el-form-item label="曲线离散几何容差（m）"><el-input-number v-model="configForm.algorithmDefaults.errorModel.curveToleranceM" :min="0.00001" :step="0.001" /></el-form-item>
          </div>
          <details open class="parameter-group"><summary>新版本默认误差参数</summary><ErrorModelSettings v-model="configForm.algorithmDefaults.errorModel.settings" /></details>

          </div></details></el-tab-pane>
          <el-tab-pane label="地磁参考" name="geomagnetic"><details open class="parameter-group"><summary>地磁参考</summary><div class="config-section"><GeomagneticSettings v-model="configForm.algorithmDefaults.geomagneticReference"/></div></details></el-tab-pane>
          <el-tab-pane label="风险阈值" name="2"><details open class="parameter-group"><summary>风险阈值</summary><div class="config-section"><div class="field-grid"><el-form-item label="自动邻井外扩距离（m）"><el-input-number v-model="configForm.algorithmDefaults.neighborSearchMarginM" :min="0" :step="50" /></el-form-item><el-form-item label="手动邻井搜索距离（m）"><el-input-number v-model="configForm.algorithmDefaults.neighborManualSearchRadiusM" :min="0" :step="100" /></el-form-item><el-form-item label="红色 SF"><el-input-number v-model="configForm.algorithmDefaults.thresholds.redSf" :min="0"/></el-form-item><el-form-item label="橙色 SF"><el-input-number v-model="configForm.algorithmDefaults.thresholds.orangeSf" :min="0"/></el-form-item><el-form-item label="黄色 SF"><el-input-number v-model="configForm.algorithmDefaults.thresholds.yellowSf" :min="0"/></el-form-item><el-form-item label="红色中心距（m）"><el-input-number v-model="configForm.algorithmDefaults.thresholds.redDistance" :min="0"/></el-form-item><el-form-item label="误差净比橙色"><el-input-number v-model="configForm.algorithmDefaults.thresholds.errorNetRatioOrange" :min="0"/></el-form-item><el-form-item label="误差净比黄色"><el-input-number v-model="configForm.algorithmDefaults.thresholds.errorNetRatioYellow" :min="0"/></el-form-item></div></div></details></el-tab-pane>
          <el-tab-pane label="轨迹再规划" name="3">
            <details open class="parameter-group"><summary>轨迹模型</summary><div class="field-grid">
              <el-form-item label="轨迹段组合"><el-select v-model="planning.nativeOptions.trajectory_mode"><el-option v-for="mode in catalog.trajectory_modes" :key="mode" :label="({arc:'圆弧','arc-straight':'圆弧—直线','straight-arc':'直线—圆弧'}[mode]||mode)" :value="mode"/></el-select></el-form-item>
              <el-form-item label="圆弧段计算模型"><el-select v-model="planning.nativeOptions.arc_segment_model"><el-option v-for="model in (catalog.arc_segment_models||['minimum_curvature','constant_toolface'])" :key="model" :label="({minimum_curvature:'最小曲率平面圆弧',constant_toolface:'恒工具面恒曲率空间曲线'}[model]||model)" :value="model"/></el-select></el-form-item>
              <el-form-item label="轨迹段数"><el-select v-model="planning.nativeOptions.n_segments"><el-option v-for="count in catalog.segment_counts" :key="count" :label="`${count} 段`" :value="count"/></el-select></el-form-item>
            </div></details>
            <details open class="parameter-group"><summary>几何与分段约束</summary><div class="field-grid"><el-form-item label="最大工具面变化（°）"><el-input-number v-model="planning.maxToolfaceChangeDeg" :min="0" :max="360"/></el-form-item></div><ParameterFields v-model="geometrySettings"/><SegmentConstraints v-model="planning.segmentBounds" v-model:mode="planning.constraintMode" :trajectory-mode="planning.nativeOptions.trajectory_mode" :count="planning.nativeOptions.n_segments" v-model:min-length="planning.minSegmentLength" v-model:max-length="planning.maxSegmentLength" v-model:min-dls="planning.minDoglegDegPer30m" v-model:max-dls="planning.maxDoglegDegPer30m" /></details>
            <details open class="parameter-group"><summary>目标与防碰约束</summary><div class="field-grid">
              <el-form-item label="碰撞约束"><span class="constraint-summary">分离系数与中心距联合约束</span></el-form-item>
              <el-form-item label="最低分离系数 SF"><el-input-number v-model="planning.minimumSf" :min="0.01" :step="0.1"/></el-form-item>
              <el-form-item label="最小中心距（m）"><el-input-number v-model="planning.nativeOptions.centerline_min_distance_m" :min="0.1" :step="0.1"/></el-form-item>
              <el-form-item label="目标位置容差（m）"><el-input-number v-model="planning.targetToleranceM" :min="0.01" :step="0.1"/></el-form-item>
            </div><ParameterFields v-model="targetSolverSettings" /></details>
            <details open class="parameter-group"><summary>求解与停止条件</summary><div class="field-grid">
              <el-form-item label="求解算法" class="solver-selection"><el-select v-model="planning.solver"><el-option label="全部并行（SLSQP、trust-constr、COBYLA、COBYQA）" value="ALL"/><el-option v-for="solver in catalog.algorithms" :key="solver" :label="solverLabel(solver)" :value="solver"/></el-select></el-form-item>
              <el-form-item label="通用最大迭代次数"><el-input-number v-model="planning.maxIterations" :min="1" :max="5000"/></el-form-item>
              <el-form-item label="最长等待时间（秒）"><el-input-number v-model="planning.realtimeBudgetSeconds" :min="1"/></el-form-item>
            </div><ParameterFields v-model="searchSolverSettings"/><details v-if="Object.keys(otherSolverSettings).length" class="parameter-group"><summary>各算法专用收敛参数</summary><ParameterFields v-model="otherSolverSettings"/></details></details>
            <details open class="parameter-group"><summary>采样与防碰核算</summary><h4>轨迹与防碰扫描</h4><ParameterFields v-model="validationSamplingSettings"/><h4>优化器内部离散</h4><ParameterFields v-model="samplingSolverSettings"/></details>
            <details v-if="Object.keys(otherNativeSettings).length" class="parameter-group"><summary>其他算法约束</summary><ParameterFields v-model="otherNativeSettings"/></details>
          </el-tab-pane>
          <el-tab-pane label="实时姿态预测与报警" name="4"><details open class="parameter-group"><summary>后台自动处理</summary><div class="field-grid">
<el-form-item label="启用后台自动闭环"><el-switch v-model="configForm.algorithmDefaults.automation.enabled"/></el-form-item>
<el-form-item label="新数据自动防碰评价"><el-switch v-model="configForm.algorithmDefaults.automation.collisionEnabled"/></el-form-item>
<el-form-item label="新数据自动姿态预测"><el-switch v-model="configForm.algorithmDefaults.automation.predictionEnabled"/></el-form-item>
<el-form-item label="风险触发自动再规划"><el-switch v-model="configForm.algorithmDefaults.automation.replanningEnabled"/></el-form-item>
<el-form-item label="自动再规划最低风险等级"><el-select v-model="configForm.algorithmDefaults.automation.replanningMinimumLevel"><el-option label="黄色及以上" value="YELLOW"/><el-option label="橙色及以上" value="ORANGE"/><el-option label="红色" value="RED"/></el-select></el-form-item>
<el-form-item label="自动再规划最短间隔（s）"><el-input-number v-model="configForm.algorithmDefaults.automation.replanningCooldownSeconds" :min="0" :max="86400" :precision="0"/></el-form-item><el-form-item label="失败重试次数"><el-input-number v-model="configForm.algorithmDefaults.automation.maxRetries" :min="0" :max="20" :precision="0"/></el-form-item>
</div><p>后台处理不依赖页面打开。自动再规划生成候选方案并保存防碰设计，不自动切换正式设计。增量训练策略在模型仓库中配置，只有验证通过才可自动启用新模型。</p></details>
<details class="parameter-group" @toggle="e=>e.target.open&&loadAutomationJobs()"><summary>后台任务状态</summary><el-button @click="loadAutomationJobs">刷新</el-button><el-table :data="automationJobs" max-height="340" border empty-text="暂无后台任务"><el-table-column prop="well_name" label="井" min-width="100"/><el-table-column prop="wellbore_name" label="井眼" min-width="100"/><el-table-column label="处理阶段" min-width="110"><template #default="{row}">{{automationStage[row.stage]||row.stage}}</template></el-table-column><el-table-column label="状态" min-width="120"><template #default="{row}">{{automationState[row.status]||row.status}}</template></el-table-column><el-table-column prop="attempts" label="尝试次数" width="90"/><el-table-column label="说明" min-width="260"><template #default="{row}">{{row.error_message||automationMessage(row)}}</template></el-table-column></el-table></details><details open class="parameter-group"><summary>实时姿态预测与报警</summary><div class="config-section"><div class="field-grid"><el-form-item label="预测步长（m）"><el-input-number v-model="configForm.algorithmDefaults.prediction.predictionStep" :min="0.1" :max="1000" :step="1"/></el-form-item><el-form-item label="训练模型版本"><el-select v-model="configForm.algorithmDefaults.prediction.modelVersionId" clearable filterable placeholder="未配置模型时不生成预测" @clear="configForm.algorithmDefaults.prediction.modelVersionId=null"><el-option v-for="model in models" :key="model.model_version_id" :label="`${model.model_name} · v${model.version_no}`" :value="model.model_version_id"/></el-select></el-form-item><el-form-item label="姿态推理模板"><el-select v-model="configForm.algorithmDefaults.prediction.templateRuntimePath" clearable filterable placeholder="请选择推理适配器"><el-option v-for="template in templates" :key="template.template_id" :label="`${template.template_name} · ${template.runtime_path}`" :value="template.runtime_path"/></el-select></el-form-item><el-form-item label="推理设备"><el-select v-model="configForm.algorithmDefaults.prediction.device"><el-option label="自动" value="auto"/><el-option label="CPU" value="cpu"/><el-option label="GPU 0" value="cuda:0"/></el-select></el-form-item><el-form-item label="预测推理时限（s）"><el-input-number v-model="configForm.algorithmDefaults.prediction.timeoutSeconds" :min="1" :max="300"/></el-form-item><el-form-item label="模型失败处理"><el-tag>不生成预测点，仅评价实测轨迹</el-tag></el-form-item><el-form-item label="弹窗报警"><el-switch v-model="configForm.algorithmDefaults.prediction.popupAlarmEnabled"/></el-form-item><el-form-item label="声音报警"><el-switch v-model="configForm.algorithmDefaults.prediction.soundAlarmEnabled"/></el-form-item><el-form-item label="最低报警等级"><el-select v-model="configForm.algorithmDefaults.prediction.alertMinimumLevel"><el-option label="黄色及以上" value="YELLOW"/><el-option label="橙色及以上" value="ORANGE"/><el-option label="红色" value="RED"/></el-select></el-form-item></div><el-alert v-if="!models.length || !templates.length" title="训练模型或推理模板尚未登记" type="info" :closable="false">请在模型仓库登记模型与推理适配器。</el-alert></div></details></el-tab-pane>
          <el-tab-pane label="轨迹可视化" name="visualization"><details open class="parameter-group"><summary>轨迹可视化</summary><div class="config-section visualization-config"><TrajectoryStyleSettings v-model="configForm.algorithmDefaults.visualization" :trajectories="parameterBores" engineering /></div></details></el-tab-pane>
          <el-tab-pane label="井眼参数" name="versions"><details open class="parameter-group"><summary>井眼参数</summary><div class="config-section">
            <el-form-item label="井眼"><el-cascader v-model="parameterPath" :options="wellboreTree(parameterBores)" :props="{emitPath:true}" filterable clearable placeholder="区块 / 井场 / 井 / 井眼" style="width:100%" /></el-form-item>
            <el-table :data="parameterVersions" border empty-text="请选择井眼"><el-table-column label="类型" width="90"><template #default="{row}">{{row.trajectory_kind==='ACTUAL'?'实钻':'设计'}}</template></el-table-column><el-table-column prop="version_no" label="版本" width="75"/><el-table-column prop="label" label="名称" min-width="160"/><el-table-column label="操作" width="140"><template #default="{row}"><el-button link type="primary" @click="showParameter(row)">坐标与误差参数</el-button></template></el-table-column></el-table>
          </div></details></el-tab-pane>
          </el-tabs>
        </el-form>
      </div>
      <div class="panel"><div class="panel-title">工程参数历史</div><el-table :data="versions"><el-table-column prop="config_version" label="版本" width="80"/><el-table-column prop="status" label="状态" width="80"/><el-table-column prop="create_time" label="创建时间" min-width="160"/><el-table-column label="操作" width="100"><template #default="s"><el-button v-if="String(s.row.status)!=='0'" link type="primary" @click="activate(s.row.config_version)">启用</el-button></template></el-table-column></el-table></div>
    </section>
    <SurveyParametersDialog ref="parameterData" :field-id="parameterFieldId" :current-version-id="currentParameterVersionId" @saved="loadParameterVersions" />
  </DrillingPageFrame>
</template>

<script setup>
import {modelCategory,radiusMethodNames,distanceMethodNames} from '@/utils/engineeringErrorModels'

import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'
import { activateFieldConfig, createFieldConfig, getCurrentFieldConfig, listFieldConfigs, listTrainingTemplates } from '@/api/drillingField'
import { listModels } from '@/api/drilling'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import TrajectoryStyleSettings from '../layout/TrajectoryStyleSettings.vue'
import SegmentConstraints from '../layout/SegmentConstraints.vue'
import ParameterFields from '../layout/ParameterFields.vue'
import {engineCatalog,listWellbores,boreVersions,trajectoryVersion} from '@/api/drillingRegistry'
import ErrorModelSettings from '../layout/ErrorModelSettings.vue'
import GeomagneticSettings from '../layout/GeomagneticSettings.vue'
import SurveyParametersDialog from './survey/SurveyParametersDialog.vue'
import {wellboreTree} from '@/utils/wellboreHierarchy'
import {errorModelName,separationFactorDetails,separationFactorParameterKeys} from '@/utils/engineeringErrorModels'
import { useDrillingContext } from '../composables/useDrillingContext'
const catalog=ref({models:[],algorithms:['SLSQP'],sf_methods:[]})
const route=useRoute()
const scalarModel=computed(()=>configForm.algorithmDefaults.errorModel.settings?.uncertainty_model?.type==='md_scalar_radius')
const sfFormula=computed(()=>separationFactorDetails(configForm.algorithmDefaults.errorModel)),settingsJson=ref('')
const sfParameterKeys=computed(()=>separationFactorParameterKeys(configForm.algorithmDefaults.errorModel))
function syncSettingsJson(){settingsJson.value=JSON.stringify(configForm.algorithmDefaults.errorModel.settings,null,2)}
function applySettingsJson(value){try{const s=JSON.parse(value);if(!catalog.value.models.some(m=>m.name===s.uncertainty_model?.type))throw Error('请选择支持的轨道不确定性模型');configForm.algorithmDefaults.errorModel.settings=s;configForm.algorithmDefaults.errorModel.modelVersion=s.uncertainty_model.type;syncSettingsJson()}catch(e){ElMessage.error('模型配置无效：'+e.message)}}
const modelClass=computed({get:()=>modelCategory(configForm.algorithmDefaults.errorModel.modelVersion),set:category=>{const first=catalog.value.models.find(m=>modelCategory(m.name)===category);if(first)changeModel(first.name)}})
const categoryModels=computed(()=>catalog.value.models.filter(m=>modelCategory(m.name)===modelClass.value))
function changeModel(name){const model=catalog.value.models.find(m=>m.name===name);if(model){configForm.algorithmDefaults.errorModel.modelVersion=name;configForm.algorithmDefaults.errorModel.mode=name==='md_scalar_radius'?'NATIVE_RADIUS':'ISCWSA';configForm.algorithmDefaults.errorModel.settings=JSON.parse(JSON.stringify(model.settings));syncSettingsJson()}}
const { fields,fieldId, currentConfig, configForm, loadFields, loadFieldContext } = useDrillingContext(); const versions=ref([]); const models=ref([]); const templates=ref([]); const saving=ref(false); const configTab=ref(['versions','visualization'].includes(route.query.tab)?route.query.tab:'1')
const ellipsoidColor=computed(()=>/^#[0-9a-f]{6}$/i.test(configForm.algorithmDefaults.errorModel.ellipsoidColor||'')?configForm.algorithmDefaults.errorModel.ellipsoidColor:'#dc2626')
const automationJobs=ref([])
const automationStage={PREPARE:'绑定版本',COLLISION:'实钻防碰',PREDICTION:'姿态预测',PREDICTED_COLLISION:'预测防碰',REPLANNING:'自动再规划',LEARNING:'训练调度'}
const automationState={QUEUED:'等待处理',RUNNING:'处理中',SUCCEEDED:'已完成',RETRY:'等待重试',FAILED:'失败，需检查',INCOMPLETE:'部分井对评价失败',WAITING_CONFIGURATION:'等待参数确认',WAITING_MODEL:'等待模型配置',WAITING_TARGET:'等待设计目标',SUPERSEDED:'已被新版本替代',NO_NEIGHBORS:'无有效邻井',DISABLED:'已停用'}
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
const solverLabels={ALL:'全部并行（SLSQP、trust-constr、COBYLA、COBYQA）',SLSQP:'SLSQP','trust-constr':'trust-constr',COBYLA:'COBYLA',COBYQA:'COBYQA'}
const solverLabel=value=>solverLabels[value]||value
async function load(){if(!fieldId.value)return;const [configResult,modelResult,templateResult]=await Promise.allSettled([listFieldConfigs(fieldId.value),listModels(fieldId.value),listTrainingTemplates(fieldId.value)]);if(configResult.status==='fulfilled')versions.value=configResult.value||[];if(modelResult.status==='fulfilled')models.value=modelResult.value?.models||[];if(templateResult.status==='fulfilled')templates.value=templateResult.value||[];await getCurrentFieldConfig(fieldId.value)}
async function save(){if(!fieldId.value)return;if(!/^#[0-9a-f]{6}$/i.test(configForm.algorithmDefaults.errorModel.ellipsoidColor||'')){ElMessage.warning('椭球颜色请填写六位十六进制颜色，例如 #dc2626');return}const prediction=configForm.algorithmDefaults.prediction;if(prediction.modelVersionId&&!prediction.templateRuntimePath){ElMessage.warning('选择训练模型版本后，还需要选择姿态推理模板');return}if(!currentConfig.value?.engineering_config_version){ElMessage.warning('工程参数版本尚未读取完成，请刷新后重试');return}saving.value=true;try{
  // Keep one project-level wait setting authoritative. The legacy aliases are
  // written with the same value so an older gateway cannot reintroduce a
  // shorter hidden deadline.
  const planning={...(configForm.algorithmDefaults.planning||{})}
  const wait=Number(planning.realtimeBudgetSeconds||planning.taskTimeoutSeconds||30)
  planning.nativeOptions={...planning.nativeOptions,solver:{...planning.nativeOptions?.solver,maxiter:planning.maxIterations}}
  planning.realtimeBudgetSeconds=wait
  planning.realtimeExecutionTimeoutSeconds=wait
  planning.taskTimeoutSeconds=wait
  const algorithmDefaults={...configForm.algorithmDefaults,planning}
  await createFieldConfig(fieldId.value,{...configForm,engineeringConfigVersion:currentConfig.value?.engineering_config_version,algorithmDefaults});await loadFieldContext();await load();ElMessage.success('新工程参数版本已保存并设为当前默认')}catch(e){ElMessage.error(e.message||'配置保存失败')}finally{saving.value=false}}
async function activate(version){try{await activateFieldConfig(fieldId.value,version);await loadFieldContext();await load();ElMessage.success(`已启用配置 v${version}`)}catch(e){ElMessage.error(e.message||'配置启用失败')}}
const parameterBores=ref([]),parameterPath=ref([]),parameterVersions=ref([]),parameterData=ref()
const parameterBore=computed(()=>parameterBores.value.find(row=>Number(row.wellbore_id)===Number(parameterPath.value.at(-1))))
const parameterFieldId=computed(()=>Number(parameterBore.value?.access_field_id||parameterBore.value?.field_id)||fieldId.value)
const currentParameterVersionId=computed(()=>parameterVersions.value.find(row=>Number(row.is_current||row.is_active))?.survey_version_id)
let parameterSerial=0
async function loadParameterVersions(){const request=++parameterSerial;parameterVersions.value=[];if(!parameterBore.value)return;const rows=await boreVersions(parameterFieldId.value,parameterBore.value.wellbore_id,'');if(request===parameterSerial)parameterVersions.value=rows}
async function showParameter(row){try{const detail=await trajectoryVersion(parameterFieldId.value,row.survey_version_id);parameterData.value?.show(detail)}catch(e){ElMessage.error(e.message||'读取坐标与误差参数失败')}}
watch(parameterPath,()=>loadParameterVersions().catch(e=>ElMessage.error(e.message)))
watch(fields,async rows=>{const results=await Promise.allSettled(rows.map(async f=>(await listWellbores(f.field_id)).map(b=>({...b,access_field_id:f.field_id}))));const unique=new Map();for(const result of results)if(result.status==='fulfilled')for(const b of result.value)if(!unique.has(b.wellbore_id))unique.set(b.wellbore_id,b);parameterBores.value=[...unique.values()]},{immediate:true})
watch(fieldId,async()=>{await load();syncSettingsJson()});watch(()=>configForm.algorithmDefaults.errorModel.settings,syncSettingsJson,{deep:true});watch(()=>route.query.tab,value=>{if(value==='errorModel')configTab.value='1';if(['versions','visualization'].includes(value))configTab.value=value});onMounted(async()=>{try{catalog.value=await engineCatalog()}catch(e){ElMessage.error('读取引擎配置失败：'+e.message)}await loadFields();await load();syncSettingsJson()})
</script>

<style scoped>.config-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}.panel{padding:16px;border:1px solid var(--el-border-color-light);background:var(--el-bg-color);min-width:0}.panel-title{display:flex;justify-content:space-between;color:var(--el-text-color-primary);font-weight:600;margin-bottom:14px}.config-form{min-width:0}.config-form :deep(.el-form-item__label){height:auto;line-height:1.5;white-space:normal}.config-form :deep(.el-collapse-item__header){height:auto;min-height:44px;line-height:1.5;padding-block:8px}.config-form :deep(.el-tabs__nav-wrap){max-width:100%}.config-section{padding:14px 0;border-top:1px solid var(--el-border-color-light)}.config-section:first-child{border-top:0;padding-top:0}.config-section h3,.config-section h4{margin:0 0 12px;color:var(--el-text-color-primary)}.config-section h4{font-size:12px;color:var(--el-text-color-regular)}.formula-field{grid-column:1/-1}.formula-readonly{display:flex;flex-direction:column;gap:6px;width:100%;padding:10px 12px;border:1px solid var(--el-border-color);background:var(--el-fill-color-lighter);line-height:1.6}.formula-readonly code{font-size:14px;color:var(--el-text-color-primary);white-space:normal;overflow-wrap:anywhere}.formula-readonly span{font-size:12px;color:var(--el-text-color-regular)}.field-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 16px}.field-grid :deep(.el-input-number),.field-grid :deep(.el-select),.field-grid :deep(.el-input){width:100%}.field-grid :deep(.el-tag){white-space:nowrap}@media(max-width:1200px){.field-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:900px){.config-layout{grid-template-columns:1fr}.field-grid{grid-template-columns:1fr}}
</style>

<style scoped>.parameter-group{border:1px solid var(--el-border-color-light);border-radius:4px;padding:0 14px;margin-bottom:12px}.parameter-group>summary{padding:12px 0;cursor:pointer;font-weight:600;color:var(--el-text-color-primary)}.parameter-group[open]>summary{border-bottom:1px solid var(--el-border-color-lighter);margin-bottom:12px}.mb12{margin-bottom:12px;width:100%}.visualization-config{max-width:560px}</style>

<style scoped>.parameter-group>.field-grid,.parameter-group>.parameter-fields{margin-top:14px}.parameter-group .constraint-editor{margin:10px 0 14px}.constraint-summary{line-height:1.6}.solver-selection{grid-column:1/-1;max-width:620px}.ellipsoid-color{display:flex;align-items:center;gap:8px;width:100%}.ellipsoid-color input[type=color]{flex:0 0 42px;width:42px;height:32px;padding:2px;border:1px solid var(--el-border-color);border-radius:4px;cursor:pointer}</style>
