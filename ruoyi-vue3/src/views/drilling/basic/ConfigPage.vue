<template>
  <DrillingPageFrame title="工程参数管理" :show-field="false">
    <section class="config-layout">
      <div class="panel"><div class="panel-title"><span>工程统一参数 v{{ currentConfig?.engineering_config_version || '—' }}</span><el-button v-if="configTab!=='runtime'" type="primary" :loading="saving" @click="save">保存当前栏目</el-button></div>
        <el-form :model="configForm" label-position="top" class="config-form">
          <el-tabs v-model="configTab">
          <el-tab-pane label="防碰评价与误差模型" name="1">
            <details open class="parameter-group" id="separationFactor"><summary>模型与扫描设置</summary><div class="config-section"><div class="field-grid model-selection-grid">
              <el-form-item label="不确定性模型类别"><el-select v-model="modelClass"><el-option label="标准" value="standard"/><el-option label="简化" value="simplified"/></el-select></el-form-item>
              <el-form-item label="不确定性模型"><el-select :model-value="configForm.algorithmDefaults.errorModel.modelVersion" @change="changeModel"><el-option v-for="m in categoryModels" :key="m.name" :label="errorModelName(m.name)" :value="m.name"/></el-select></el-form-item>
              <el-form-item label="井筒中心距计算"><el-select v-model="configForm.algorithmDefaults.errorModel.distanceMethod"><el-option v-for="(label,key) in distanceMethodNames" :key="key" :value="key" :label="key==='all'?'三项扫描（组合）':label"/></el-select></el-form-item>
              <el-form-item label="扫描步长"><QuantityInput quantity="scanStep" canonical-unit="m" v-model="configForm.algorithmDefaults.scanStep" :min="0.1" :step="0.5"/></el-form-item>
              <el-form-item label="分离系数计算方法"><el-select v-model="configForm.algorithmDefaults.errorModel.sfCalculationMethod"><el-option value="auto" :label="`按不确定性模型推荐：${sfCalculationMethodNames[recommendedMethod]}`"/><el-option v-for="(label,key) in sfCalculationMethodNames" :key="key" :value="key" :label="label" :disabled="!sfCompatibility.methods.includes(key)"/></el-select></el-form-item>
              <el-form-item label="分离系数公式模型"><el-select v-model="configForm.algorithmDefaults.errorModel.sfFormulaModel"><el-option value="auto" :label="`按模型与方法推荐：${separationFormulaNames[recommendedFormula]}`"/><el-option v-for="option in sfFormulaOptions" :key="option.value" :label="sfCompatibility.method==='oriented'&&option.value==='sfe'?'SFe：井眼半径修正模型（定向变体）':option.label" :value="option.value" :disabled="!sfCompatibility.formulas.includes(option.value)"/></el-select></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('k')" :label="errorParameterLabel('k')"><el-input-number v-model="configForm.algorithmDefaults.errorModel.k" :min="0.01" :step="0.1"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('referenceDiameterM')" label="正钻井缺测备用直径"><QuantityInput quantity="referenceDiameterM" v-model="configForm.algorithmDefaults.errorModel.referenceDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('neighborDiameterM')" label="邻井缺测备用直径"><QuantityInput quantity="neighborDiameterM" v-model="configForm.algorithmDefaults.errorModel.neighborDiameterM" :min="0" :precision="4" :step="0.01"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('radiiMarginM')" :label="errorParameterLabel('radiiMarginM').replace(/[（(].*[）)]$/,'')"><QuantityInput quantity="radiiMarginM" v-model="configForm.algorithmDefaults.errorModel.radiiMarginM" :min="0" :step="0.1"/></el-form-item>
              <el-form-item v-if="sfParameterKeys.includes('sigmaPaM')" :label="errorParameterLabel('sigmaPaM').replace(/[（(].*[）)]$/,'')"><QuantityInput quantity="sigmaPaM" v-model="configForm.algorithmDefaults.errorModel.sigmaPaM" :min="0" :step="0.01"/></el-form-item>
            </div><p v-if="sfParameterKeys.includes('referenceDiameterM')" class="parameter-help">按两口井各自的配对测深调用实测井径；测量范围外或缺测时使用备用直径。</p><el-alert v-if="!sfCompatibility.valid" title="当前不确定性模型、分离系数方法与公式不匹配，请选择可用选项。" type="warning" :closable="false"/><SeparationFactorFormula v-else :model="effectiveSf" selected-only /></div></details>
            <details open class="parameter-group"><summary>默认误差参数</summary><div v-if="propagationBasis !== undefined" class="config-section"><el-form-item v-if="propagationBasis !== undefined" label="不确定性传播方法"><el-select v-model="propagationBasis"><el-option v-for="(label,key) in parameterChoices.propagation_basis" :key="key" :value="key" :label="label"/></el-select></el-form-item></div><ErrorModelSettings v-model="configForm.algorithmDefaults.errorModel.settings" :exclude="['propagation_basis']"/></details>
            <details class="parameter-group" id="scanPrecision"><summary>邻井搜索与扫描精度</summary><div class="config-section">
              <details open class="parameter-group" id="automaticScreening"><summary>自动初筛</summary>
                <p class="parameter-help">轨迹插值固定使用最小曲率法，按测深分段建立含位置不确定性的包络。使用 KD 树检索候选段，三维方法同时按统一基准下的垂深区间筛选。</p>
                <div class="field-grid automatic-screening-grid">
                  <el-form-item label="自动初筛方法"><el-select v-model="configForm.algorithmDefaults.neighborScreeningMethod"><el-option v-for="option in neighborScreeningMethods" :key="option.value" :value="option.value" :label="option.label"/></el-select></el-form-item>
                  <el-form-item label="自动初筛外扩范围"><QuantityInput quantity="neighborSearchMarginM" canonical-unit="m" v-model="configForm.algorithmDefaults.neighborSearchMarginM" :min="0" :step="50"/></el-form-item>
                  <el-form-item label="测深分段长度"><QuantityInput quantity="neighborScreeningSegmentLengthM" canonical-unit="m" v-model="configForm.algorithmDefaults.neighborScreeningSegmentLengthM" :min="1" :max="1000" :step="10"/></el-form-item>
                </div><p class="parameter-help">外扩范围作用于误差包络之外，同时保留可能达到风险阈值的井段。水平面 AABB 不按垂深排除井段；不同井的测深区间不直接比较。新数据到达时复用未变化的包络和扫描结果。</p>
              </details>
              <details class="parameter-group" id="manualScreening"><summary>手动初筛</summary><div class="field-grid">
                <el-form-item label="手动初筛范围"><QuantityInput quantity="neighborManualSearchRadiusM" canonical-unit="m" v-model="configForm.algorithmDefaults.neighborManualSearchRadiusM" :min="0" :step="100"/></el-form-item>
              </div><p class="parameter-help">按整条轨迹水平包围盒之间的距离列出可选邻井。可在邻井列表中手动纳入或排除；手动排除不会被自动初筛覆盖。</p></details>
              <details class="parameter-group" id="geometryPrecision"><summary>扫描精度</summary><div class="field-grid">
                <el-form-item :label="errorParameterLabel('curveToleranceM').replace(/[（(].*[）)]$/,'')"><QuantityInput quantity="curveToleranceM" v-model="configForm.algorithmDefaults.errorModel.curveToleranceM" :min="0.00001" :step="0.001"/></el-form-item>
              </div><p class="parameter-help">弦高误差限控制最小曲率圆弧离散时的最大允许几何偏差，实际用于轨迹加密和初筛包络外扩。数值越小，离散点通常越多、计算量越大。扫描步长在“模型与扫描设置”中配置。</p></details>
            </div></details>
            <details :open="['2','riskThresholds'].includes(route.query.tab)" class="parameter-group" id="riskThresholds"><summary>风险阈值</summary><div class="config-section"><div class="field-grid">
              <el-form-item label="红色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.redSf" :min="0"/></el-form-item>
              <el-form-item label="橙色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.orangeSf" :min="0"/></el-form-item>
              <el-form-item label="黄色分离系数上限"><el-input-number v-model="configForm.algorithmDefaults.thresholds.yellowSf" :min="0"/></el-form-item>
              <el-form-item label="红色井筒中心距上限"><QuantityInput quantity="redDistance" canonical-unit="m" v-model="configForm.algorithmDefaults.thresholds.redDistance" :min="0"/></el-form-item>
            </div><p class="parameter-help">井筒中心距小于或等于红色上限时，直接判为红色；其余按分离系数上限由红、橙、黄依次判级，超过黄色上限为蓝色。</p></div></details>
          </el-tab-pane>
          <el-tab-pane label="单位配置" name="units"><QuantityUnitSettings v-model="configForm.algorithmDefaults.quantityUnits"/></el-tab-pane>
          <el-tab-pane label="地磁参考" name="geomagnetic"><details open class="parameter-group"><summary>地磁参考</summary><div class="config-section"><GeomagneticSettings v-model="configForm.algorithmDefaults.geomagneticReference"/></div></details></el-tab-pane>
          <el-tab-pane label="轨迹再规划" name="planning"><PlanningScenarioEditor v-model="configForm.algorithmDefaults.planning" :catalog="catalog"/></el-tab-pane>
          <el-tab-pane label="下步规划" name="nextControl">
            <details open class="parameter-group"><summary>规划井段与导向参数</summary><div class="config-section"><div class="field-grid">
              <el-form-item label="单根长度（m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.singleLengthM" :min="3" :max="20" :step="0.5" :precision="2"/></el-form-item>
              <el-form-item label="每立根单根数"><el-input-number v-model="configForm.algorithmDefaults.nextControl.singlesPerStand" :min="1" :max="4" :step="1" :precision="0"/></el-form-item>
              <el-form-item label="默认规划立根数"><el-input-number v-model="configForm.algorithmDefaults.nextControl.defaultStandCount" :min="1" :max="6" :step="1" :precision="0"/></el-form-item>
              <el-form-item label="默认规划进尺（m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.defaultForecastLengthM" :min="0.01" :max="180" :step="1" :precision="2"/></el-form-item>
              <el-form-item label="滑动钻进造斜率（°/30 m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.slideBuildRateDegPer30m" :min="0.01" :max="30" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="复合钻进造斜率（°/30 m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.rotaryBuildRateDegPer30m" :min="-10" :max="10" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="连续滑动进尺上限（m，0 为不限）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.maxContinuousSlideM" :min="0" :max="500" :step="1" :precision="2"/></el-form-item>
            </div></div></details>
            <details open class="parameter-group"><summary>求解约束</summary><div class="config-section"><div class="field-grid">
              <el-form-item label="狗腿度上限（°/30 m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.maxDoglegDegPer30m" :min="0.01" :max="30" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="造斜率下限（°/30 m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.minBuildRateDegPer30m" :min="-30" :max="30" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="造斜率上限（°/30 m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.maxBuildRateDegPer30m" :min="-30" :max="30" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="终点井斜角容差（°）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.inclinationToleranceDeg" :min="0" :max="180" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="终点方位角容差（°）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.azimuthToleranceDeg" :min="0" :max="180" :step="0.1" :precision="2"/></el-form-item>
              <el-form-item label="最小允许分离系数"><el-input-number v-model="configForm.algorithmDefaults.nextControl.minimumSf" :min="0.001" :max="100" :step="0.1" :precision="3"/></el-form-item>
              <el-form-item label="最小允许中心距（m）"><el-input-number v-model="configForm.algorithmDefaults.nextControl.minimumCenterDistanceM" :min="0.001" :max="1000" :step="0.1" :precision="3"/></el-form-item>
            </div></div></details>
          </el-tab-pane>
          <el-tab-pane label="工程闭环配置" name="4">
            <AutomationTriggerSettings v-model="configForm.algorithmDefaults.automation" v-model:prediction="configForm.algorithmDefaults.prediction" v-model:planning="configForm.algorithmDefaults.planning" :models="models" :templates="templates">
              <template #custom-training-source><CustomTrainingSource v-if="configTab==='4'&&wellGroupId" :key="wellGroupId" :well-group-id="wellGroupId" :templates="trainingTemplates" :well-group-name="wellGroups.find(f=>Number(f.well_group_id)===Number(wellGroupId))?.well_group_name"/></template>
            </AutomationTriggerSettings>
          </el-tab-pane>
          <el-tab-pane label="轨迹可视化" name="visualization"><details open class="parameter-group"><summary>轨迹可视化</summary><div class="config-section visualization-config"><TrajectoryStyleSettings v-model="configForm.algorithmDefaults.visualization" :trajectories="parameterBores" engineering /><el-form-item label="误差椭球颜色"><div class="ellipsoid-color"><input type="color" aria-label="选择误差椭球颜色" :value="ellipsoidColor" @input="setEllipsoidColor($event.target.value)"/><el-input :model-value="ellipsoidColorInput" @update:model-value="setEllipsoidColor" aria-label="误差椭球颜色值" placeholder="#dc2626" maxlength="7"/></div></el-form-item></div></details></el-tab-pane>
          <el-tab-pane v-if="checkPermi(['system:config:list'])" label="系统运行配置" name="runtime"><RuntimeConfiguration v-if="configTab==='runtime'"/></el-tab-pane>
          </el-tabs>
        </el-form>
      </div>
      <div class="panel"><div class="panel-title"><span>工程参数历史</span><el-button v-if="versions.some(row=>String(row.status)!=='0')" v-hasPermi="['drilling:wellGroup:config']" type="danger" plain :loading="pruning" @click="pruneHistory">删除全部历史版本</el-button></div><el-table :data="versions"><el-table-column prop="config_version" label="版本" width="80"/><el-table-column label="状态" width="100"><template #default="s">{{String(s.row.status)==='0'?'当前版本':'历史版本'}}</template></el-table-column><el-table-column prop="create_time" label="创建时间" min-width="160"/><el-table-column label="操作" width="100"><template #default="s"><el-button v-if="String(s.row.status)!=='0'" link type="primary" @click="activate(s.row.config_version)">启用本栏目</el-button></template></el-table-column></el-table></div>
    </section>
  </DrillingPageFrame>
</template>

<script setup>
import {modelCategory,distanceMethodNames,separationFormulaNames,sfCalculationMethodNames,separationFactorParameterKeys,resolveSeparationDefaults,separationCompatibility,parameterChoices} from '@/utils/engineeringErrorModels'

import { engineeringConfigPatch, otherEngineeringDrafts } from '@/utils/engineeringConfigPatch'
import RuntimeConfiguration from './RuntimeConfiguration.vue'
import { checkPermi } from '@/utils/permission'
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { neighborScreeningMethods } from '@/utils/neighborScreening'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { activateEngineeringConfig, deleteEngineeringConfigHistory, patchEngineeringConfig, listEngineeringConfigs, listTrainingTemplates } from '@/api/drillingWellGroup'
import { listModels } from '@/api/drilling'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import TrajectoryStyleSettings from '../layout/TrajectoryStyleSettings.vue'
import PlanningScenarioEditor from '../layout/PlanningScenarioEditor.vue'
import {engineCatalog,listWellbores} from '@/api/drillingRegistry'
import ErrorModelSettings from '../layout/ErrorModelSettings.vue'
import SeparationFactorFormula from '../layout/SeparationFactorFormula.vue'
import AutomationTriggerSettings from './AutomationTriggerSettings.vue'
import CustomTrainingSource from '../tasks/prediction/CustomTrainingSource.vue'
import GeomagneticSettings from '../layout/GeomagneticSettings.vue'
import QuantityUnitSettings from '../layout/QuantityUnitSettings.vue'
import {errorModelName,errorParameterLabel} from '@/utils/engineeringErrorModels'
import { useDrillingContext } from '../composables/useDrillingContext'
let savedDefaults={}
const catalog=ref({models:[],algorithms:['SLSQP'],sf_methods:[]})
const route=useRoute()
const effectiveSf=computed(()=>resolveSeparationDefaults(configForm.algorithmDefaults.errorModel,catalog.value.sf_defaults))
const recommendedMethod=computed(()=>resolveSeparationDefaults({...configForm.algorithmDefaults.errorModel,sfCalculationMethod:'auto'},catalog.value.sf_defaults).sfCalculationMethod)
const recommendedFormula=computed(()=>resolveSeparationDefaults({...configForm.algorithmDefaults.errorModel,sfFormulaModel:'auto'},catalog.value.sf_defaults).sfFormulaModel)
const sfCompatibility=computed(()=>separationCompatibility(configForm.algorithmDefaults.errorModel,catalog.value.sf_defaults))
const sfParameterKeys=computed(()=>sfCompatibility.value.valid?separationFactorParameterKeys(effectiveSf.value):[])
const propagationBasis=computed({get:()=>configForm.algorithmDefaults.errorModel.settings?.uncertainty_model?.propagation_basis,set:value=>{configForm.algorithmDefaults.errorModel.settings.uncertainty_model.propagation_basis=value}})
const sfFormulaOptions=Object.entries(separationFormulaNames).map(([value,label])=>({value,label}))
const modelClass=computed({get:()=>modelCategory(configForm.algorithmDefaults.errorModel.modelVersion),set:category=>{const first=catalog.value.models.find(m=>modelCategory(m.name)===category);if(first)changeModel(first.name)}})
const categoryModels=computed(()=>catalog.value.models.filter(m=>modelCategory(m.name)===modelClass.value))
function changeModel(name){const model=catalog.value.models.find(m=>m.name===name);if(model){configForm.algorithmDefaults.errorModel.modelVersion=name;configForm.algorithmDefaults.errorModel.mode=name==='md_scalar_radius'?'NATIVE_RADIUS':'ISCWSA';configForm.algorithmDefaults.errorModel.settings=JSON.parse(JSON.stringify(model.settings))}}
const { wellGroups,wellGroupId, currentConfig, configForm:sharedConfigForm, loadEngineeringConfig, loadWellGroups, loadWellGroupContext } = useDrillingContext();
const configForm=reactive(JSON.parse(JSON.stringify(sharedConfigForm)))
const versions=ref([]); const pruning=ref(false); const models=ref([]); const templates=ref([]); const saving=ref(false); const configTab=ref(['4','visualization','runtime','nextControl'].includes(route.query.tab)?route.query.tab:'1')
watch(()=>configForm.algorithmDefaults.errorModel.sfFormulaModel,value=>{
  if(!value)configForm.algorithmDefaults.errorModel.sfFormulaModel='auto'
},{immediate:true,flush:'sync'})
const ellipsoidColorInput=computed(()=>configForm.algorithmDefaults.visualization.ellipsoidColor??configForm.algorithmDefaults.errorModel.ellipsoidColor??'#dc2626')
const ellipsoidColor=computed(()=>/^#[0-9a-f]{6}$/i.test(ellipsoidColorInput.value)?ellipsoidColorInput.value:'#dc2626')
function setEllipsoidColor(value){configForm.algorithmDefaults.visualization.ellipsoidColor=value}
const trainingTemplates=computed(()=>templates.value.filter(t=>{try{return (typeof t.hyperparam_schema_json==='string'?JSON.parse(t.hyperparam_schema_json||'{}'):t.hyperparam_schema_json||{}).capability!=='INFERENCE'}catch{return true}}))
async function load(){await loadEngineeringConfig();const [configResult,modelResult,templateResult]=await Promise.allSettled([listEngineeringConfigs(),wellGroupId.value?listModels(wellGroupId.value):Promise.resolve({models:[]}),wellGroupId.value?listTrainingTemplates(wellGroupId.value):Promise.resolve([])]);if(configResult.status==='fulfilled')versions.value=configResult.value||[];if(modelResult.status==='fulfilled')models.value=modelResult.value?.models||[];if(templateResult.status==='fulfilled')templates.value=templateResult.value||[];Object.assign(configForm,JSON.parse(JSON.stringify(sharedConfigForm)));await nextTick();savedDefaults=JSON.parse(JSON.stringify(configForm.algorithmDefaults))}
async function save(){
  if(!currentConfig.value?.engineering_config_version){ElMessage.warning('工程参数版本尚未读取完成，请刷新后重试');return}
  if(configTab.value==='1'&&!sfCompatibility.value.valid){ElMessage.warning('请先选择适用的分离系数计算方法和公式模型');return}
  const patch=engineeringConfigPatch(savedDefaults,configForm.algorithmDefaults,configTab.value)
  if(!Object.keys(patch).length){ElMessage.info('当前栏目没有修改');return}
  const drafts=otherEngineeringDrafts(savedDefaults,JSON.parse(JSON.stringify(configForm.algorithmDefaults)),configTab.value)
  saving.value=true
  try{
    await patchEngineeringConfig({section:configTab.value,engineeringConfigVersion:currentConfig.value.engineering_config_version,algorithmDefaultsPatch:patch})
    await loadWellGroupContext();await load();Object.assign(configForm.algorithmDefaults,drafts);ElMessage.success('当前栏目配置已保存')
  }catch(e){ElMessage.error(e.message||'配置保存失败')}finally{saving.value=false}
}
async function pruneHistory(){
  try{await ElMessageBox.confirm('永久删除当前版本以外的全部工程参数历史。当前参数与业务记录中的配置快照将保留。','删除工程参数历史',{type:'warning',confirmButtonText:'永久删除',cancelButtonText:'取消'})}catch{return}
  pruning.value=true
  try{
    const result=await deleteEngineeringConfigHistory()
    versions.value=await listEngineeringConfigs()
    ElMessage.success(`已删除 ${result.removed_versions} 个历史版本`)
  }catch(e){ElMessage.error(e.message||'删除历史版本失败')}finally{pruning.value=false}
}
async function activate(version){const drafts=otherEngineeringDrafts(savedDefaults,JSON.parse(JSON.stringify(configForm.algorithmDefaults)),configTab.value);try{await activateEngineeringConfig(version,configTab.value);await loadWellGroupContext();await load();Object.assign(configForm.algorithmDefaults,drafts);ElMessage.success(`已启用本栏目配置 v${version}`)}catch(e){ElMessage.error(e.message||'配置启用失败')}}
const parameterBores=ref([])
watch(wellGroups,async rows=>{const results=await Promise.allSettled(rows.map(async f=>(await listWellbores(f.well_group_id)).map(b=>({...b,access_well_group_id:f.well_group_id}))));const unique=new Map();for(const result of results)if(result.status==='fulfilled')for(const b of result.value)if(!unique.has(b.wellbore_id))unique.set(b.wellbore_id,b);parameterBores.value=[...unique.values()]},{immediate:true})
watch(wellGroupId,load);watch(()=>route.query.tab,value=>{if(['errorModel','separationFactor','2','riskThresholds'].includes(value))configTab.value='1';if(['4','visualization','runtime','nextControl'].includes(value))configTab.value=value});onMounted(async()=>{try{catalog.value=await engineCatalog()}catch(e){ElMessage.error('读取引擎配置失败：'+e.message)}await loadWellGroups();await load()})
</script>

<style scoped>.config-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}.panel{padding:16px;border:1px solid var(--el-border-color-light);background:var(--el-bg-color);min-width:0}.panel-title{display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;color:var(--el-text-color-primary);font-weight:600;margin-bottom:14px}.config-form{min-width:0}.config-form :deep(.el-form-item__label){height:auto;line-height:1.5;white-space:normal}.config-form :deep(.el-collapse-item__header){height:auto;min-height:44px;line-height:1.5;padding-block:8px}.config-form :deep(.el-tabs__nav-wrap){max-width:100%}.config-section{padding:14px 0;border-top:1px solid var(--el-border-color-light)}.config-section:first-child{border-top:0;padding-top:0}.config-section h3,.config-section h4{margin:0 0 12px;color:var(--el-text-color-primary)}.config-section h4{font-size:12px;color:var(--el-text-color-regular)}.parameter-help{margin:6px 0 0;font-size:12px;line-height:1.6;color:var(--el-text-color-regular)}.field-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 16px}.field-grid :deep(.el-input-number),.field-grid :deep(.el-select),.field-grid :deep(.el-input){width:100%}.field-grid :deep(.el-tag){white-space:nowrap}@media(max-width:1200px){.field-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:900px){.config-layout{grid-template-columns:1fr}.field-grid{grid-template-columns:minmax(0,1fr)}}
</style>

<style scoped>.parameter-group{border:1px solid var(--el-border-color-light);border-radius:4px;padding:0 14px;margin-bottom:12px}.parameter-group>summary{padding:12px 0;cursor:pointer;font-weight:600;color:var(--el-text-color-primary)}.parameter-group[open]>summary{border-bottom:1px solid var(--el-border-color-lighter);margin-bottom:12px}.visualization-config{max-width:560px}</style>

<style scoped>.parameter-group>.field-grid,.parameter-group>.parameter-fields{margin-top:14px}.parameter-group .constraint-editor{margin:10px 0 14px}.constraint-summary{line-height:1.6}.solver-selection{grid-column:1/-1;max-width:620px}.ellipsoid-color{display:flex;align-items:center;gap:8px;width:100%}.ellipsoid-color input[type=color]{flex:0 0 42px;width:42px;height:32px;padding:2px;border:1px solid var(--el-border-color);border-radius:4px;cursor:pointer}</style>
