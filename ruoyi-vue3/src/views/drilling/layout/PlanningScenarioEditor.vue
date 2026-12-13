<template>
  <div class="scenario-editor">
    <details open><summary>井口起算默认设置</summary><div class="fields">
      <el-form-item label="启用井口默认组合"><el-switch v-model="modelValue.surfaceDefaults.enabled"/></el-form-item>
      <el-form-item label="首段直井"><el-switch v-model="modelValue.surfaceDefaults.initialVerticalEnabled"/></el-form-item>
      <el-form-item label="首直井段最小长度"><QuantityInput quantity="length" canonical-unit="m" v-model="modelValue.surfaceDefaults.initialVerticalMinimumM" :min=".1"/></el-form-item>
      <el-form-item label="井口规划默认段长上限"><QuantityInput quantity="length" canonical-unit="m" v-model="modelValue.surfaceDefaults.maxSegmentLengthM" :min=".1"/></el-form-item>
      <el-form-item label="默认轨迹组合"><el-select v-model="modelValue.surfaceDefaults.trajectoryMode"><el-option v-for="(label,value) in modes" :key="value" :label="label" :value="value"/></el-select></el-form-item>
      <el-form-item label="默认段数"><el-select v-model="modelValue.surfaceDefaults.segmentCount"><el-option v-for="n in [3,4,5]" :key="n" :label="`${n}段`" :value="n"/></el-select></el-form-item>
      <el-form-item label="按靶区类型选择末段"><el-switch v-model="modelValue.surfaceDefaults.followTargetType"/></el-form-item>
      <el-form-item label="圆形 / 球形靶点末段"><el-select v-model="modelValue.surfaceDefaults.roundTargetLastSegment"><el-option label="直线" value="straight"/><el-option label="圆弧" value="arc"/></el-select></el-form-item>
      <el-form-item label="盒体首靶点接入段"><el-select v-model="modelValue.surfaceDefaults.boxFirstTargetLastSegment"><el-option label="圆弧" value="arc"/><el-option label="直线" value="straight"/></el-select></el-form-item>
    </div><p>300 m 只用于从井口出发的首直井段，其他直线段仍使用各自段长约束。这里是可修改的默认值，任务页面仍可修改段型与段数。</p></details>
    <el-form-item label="再规划原因"><el-select v-model="scene"><el-option v-for="s in planningScenes" :key="s.value" :label="s.label" :value="s.value"/></el-select></el-form-item>
    <details open><summary>算法配置</summary><div class="fields">
      <el-form-item label="求解算法"><el-select v-model="p.solver"><el-option label="全部并行" value="ALL"/><el-option v-for="s in catalog.algorithms" :key="s" :label="s" :value="s"/></el-select></el-form-item>
      <el-form-item label="最大迭代次数"><el-input-number v-model="p.maxIterations" :min="1" :max="5000"/></el-form-item>
      <el-form-item label="最长等待时间"><QuantityInput quantity="realtimeBudgetSeconds" canonical-unit="s" v-model="p.realtimeBudgetSeconds" :min="1"/></el-form-item>
      <el-form-item v-if="scene==='COLLISION'" label="绕障段型选择"><el-select :model-value="p.nativeOptions.bypass_layout_selection||'MANUAL'" @update:model-value="v=>p.nativeOptions.bypass_layout_selection=v"><el-option label="按d₂自动选择三段圆弧组合" value="D2"/><el-option label="手动指定" value="MANUAL"/></el-select><p v-if="p.nativeOptions.bypass_layout_selection==='D2'">d₂≥20 m采用圆弧—直线—圆弧；d₂＜20 m采用圆弧—圆弧—圆弧。d₂为首靶点切线到有限邻井轨迹的最近距离。</p></el-form-item>
      <el-form-item label="轨迹段组合"><el-select v-model="p.nativeOptions.trajectory_mode"><el-option v-for="(label,value) in modes" :key="value" :label="label" :value="value"/></el-select></el-form-item>
      <el-form-item label="轨迹段数"><el-select v-model="p.nativeOptions.n_segments"><el-option v-for="n in [1,2,3,4,5]" :key="n" :label="`${n}段`" :value="n"/></el-select></el-form-item>
      <el-form-item label="圆弧模型"><el-select v-model="p.nativeOptions.arc_segment_model"><el-option label="最小曲率平面圆弧" value="minimum_curvature"/><el-option label="恒工具面空间曲线" value="constant_toolface"/></el-select></el-form-item>
    </div><ParameterFields v-model="solverOptions"/></details>
    <details open><summary>目标点约束</summary><div class="fields">
      <el-form-item label="自定义目标坐标"><el-switch :model-value="!!p.target" @update:model-value="v=>{if(v)p.target={north:0,east:0,tvd:0};else delete p.target}"/></el-form-item><template v-if="p.target"><el-form-item v-for="(label,axis) in {north:'目标北坐标',east:'目标东坐标',tvd:'目标垂深'}" :key="axis" :label="label"><QuantityInput quantity="length" v-model="p.target[axis]" :controls="false"/></el-form-item><el-form-item label="终端井斜角"><QuantityInput quantity="inclination" canonical-unit="deg" v-model="p.target.inclination" :min="0" :max="179.999"/></el-form-item><el-form-item label="终端方位角"><QuantityInput quantity="azimuth" canonical-unit="deg" v-model="p.target.azimuth" :min="0" :max="359.999"/></el-form-item></template><el-form-item label="位置容差"><QuantityInput quantity="targetToleranceM" canonical-unit="m" v-model="p.targetToleranceM" :min=".01"/></el-form-item>
      <StandardGeometrySettings :model-value="p.nativeOptions" section="target"/>
      <el-form-item label="约束终端姿态"><el-switch v-model="p.targetConstraints.constrainAttitude"/></el-form-item>
      <el-form-item label="终端井斜角容差"><QuantityInput quantity="inclinationToleranceDeg" canonical-unit="deg" v-model="p.targetConstraints.inclinationToleranceDeg" :min=".001"/></el-form-item>
      <el-form-item label="终端方位角容差"><QuantityInput quantity="azimuthToleranceDeg" canonical-unit="deg" v-model="p.targetConstraints.azimuthToleranceDeg" :min=".001"/></el-form-item>
    </div><ParameterFields v-model="targetOptions"/></details>
    <details open><summary>防碰约束</summary><div class="fields">
      <StandardGeometrySettings :model-value="p.nativeOptions" section="obstacles"/>
      <el-form-item label="邻井范围"><el-select v-model="p.neighborMode"><el-option label="当前选择的邻井" value="SELECTED"/><el-option label="全部已关联邻井" value="ALL_ASSOCIATED"/></el-select></el-form-item>
      <el-form-item label="最低分离系数"><el-input-number v-model="p.minimumSf" :min=".01" :step=".1"/></el-form-item>
      <el-form-item label="最小中心距"><QuantityInput quantity="length" canonical-unit="m" v-model="p.nativeOptions.centerline_min_distance_m" :min=".1"/></el-form-item>
    </div><ParameterFields v-model="collisionOptions"/></details>
    <details open><summary>滑动 / 复合钻进</summary><DrillingResponseSettings v-model:sliding="p.slidingCurvatureDegPer30m" v-model:composite="p.compositeCurvatureDegPer30m"/></details>
    <details open><summary>其他工程约束</summary><div class="fields">
      <el-form-item label="最大井斜角变化率"><el-switch :model-value="p.maxInclinationRateDegPer30m!=null" @update:model-value="v=>p.maxInclinationRateDegPer30m=v?defaultChangeRateForScene(scene):null"/><QuantityInput quantity="maxInclinationRateDegPer30m" canonical-unit="deg/30m" v-if="p.maxInclinationRateDegPer30m!=null" v-model="p.maxInclinationRateDegPer30m" :min=".01"/></el-form-item>
      <el-form-item label="最大方位角变化率"><el-switch :model-value="p.maxAzimuthRateDegPer30m!=null" @update:model-value="v=>p.maxAzimuthRateDegPer30m=v?defaultChangeRateForScene(scene):null"/><QuantityInput quantity="maxAzimuthRateDegPer30m" canonical-unit="deg/30m" v-if="p.maxAzimuthRateDegPer30m!=null" v-model="p.maxAzimuthRateDegPer30m" :min=".01"/></el-form-item>
      <el-form-item label="最大工具面角变化"><QuantityInput quantity="maxToolfaceChangeDeg" canonical-unit="deg" v-model="p.maxToolfaceChangeDeg" :min="0" :max="360"/></el-form-item>
    </div><SegmentConstraints v-model="p.segmentBounds" v-model:mode="p.constraintMode" :trajectory-mode="p.nativeOptions.trajectory_mode" :count="p.nativeOptions.n_segments" v-model:min-length="p.minSegmentLength" v-model:max-length="p.maxSegmentLength" v-model:min-dls="p.minDoglegDegPer30m" v-model:max-dls="p.maxDoglegDegPer30m"/><ParameterFields v-model="otherOptions"/></details>
  </div>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {planningScenes,sceneProfiles,defaultChangeRateForScene} from '@/utils/replanningScenarios'
import DrillingResponseSettings from './DrillingResponseSettings.vue'
import SegmentConstraints from './SegmentConstraints.vue'
import StandardGeometrySettings from './StandardGeometrySettings.vue'
import ParameterFields from './ParameterFields.vue'
const props=defineProps({modelValue:{type:Object,required:true},catalog:{type:Object,default:()=>({algorithms:['SLSQP']})}})
const scene=ref('DEVIATION'),modes={arc:'圆弧','arc-straight':'圆弧—直线','straight-arc':'直线—圆弧'}
watch(()=>props.modelValue,value=>{value.scenarios=sceneProfiles(value)},{immediate:true})
const p=computed(()=>props.modelValue.scenarios[scene.value])
const targetKeys=['optimization_target_radius_m']
const collisionKeys=['optimization_sf_buffer','centerline_buffer_m','centerline_optimization_buffer_m']
const samplingKeys=['planned_survey_max_step_m','optimization_offset_scan_step_m','optimization_cells_per_segment']
const standardKeys=['bypass_layout_selection','target_position_method','target_plane_inclination_deg','target_plane_azimuth_deg','target_deviation_limits_m','collision_scene_method','obstacle_cylinders']
const legacyMoved=[...targetKeys,...collisionKeys,...samplingKeys]
const solverOptions=computed({get:()=>Object.fromEntries(Object.entries(p.value.nativeOptions.solver||{}).filter(([key])=>!['maxiter',...legacyMoved].includes(key))),set:value=>p.value.nativeOptions.solver={...p.value.nativeOptions.solver,...value}})
function optionGroup(keys){return computed({get:()=>Object.fromEntries(keys.filter(key=>p.value.nativeOptions[key]!==undefined||p.value.nativeOptions.solver?.[key]!==undefined).map(key=>[key,p.value.nativeOptions[key]??p.value.nativeOptions.solver[key]])),set:value=>{Object.assign(p.value.nativeOptions,value);for(const [key,v] of Object.entries(value))if(key in (p.value.nativeOptions.solver||{}))p.value.nativeOptions.solver[key]=v}})}
const targetOptions=optionGroup(targetKeys),collisionOptions=optionGroup(collisionKeys)
const otherOptions=computed({get:()=>({...Object.fromEntries(Object.entries(p.value.nativeOptions).filter(([key])=>!['solver','trajectory_mode','n_segments','arc_segment_model','centerline_min_distance_m',...targetKeys,...collisionKeys,...standardKeys].includes(key))),...Object.fromEntries(samplingKeys.filter(key=>p.value.nativeOptions[key]===undefined&&p.value.nativeOptions.solver?.[key]!==undefined).map(key=>[key,p.value.nativeOptions.solver[key]]))}),set:value=>{Object.assign(p.value.nativeOptions,value);for(const [key,v] of Object.entries(value))if(key in (p.value.nativeOptions.solver||{}))p.value.nativeOptions.solver[key]=v}})
</script>
<style scoped>.scenario-editor{min-width:0}details{border:1px solid var(--el-border-color-light);padding:12px;margin-bottom:12px}summary{cursor:pointer;font-weight:600;margin-bottom:12px}.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 16px}.fields :deep(.el-input-number),.fields :deep(.el-select){width:100%}</style>
