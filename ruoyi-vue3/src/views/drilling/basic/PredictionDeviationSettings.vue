<template>
 <div class="prediction-deviation-settings">
  <h4>预测范围</h4>
  <div class="field-grid">
   <el-form-item label="N₀ 零长段长度（m）"><el-input-number :model-value="modelValue.sensorOffsetM" @update:model-value="updateZero" :min="3" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="单根长度（m）"><el-input-number :model-value="settings.rodLengthM" @update:model-value="value=>updateSetting('rodLengthM',value)" :min="0.1" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="N꜀ 轨迹控制范围（根）"><el-input-number :key="`control:${settings.trendRods}`" :model-value="settings.controlRods" @update:model-value="value=>updateSetting('controlRods',value)" :min="1" :max="settings.trendRods" :precision="0" :controls="false"/></el-form-item>
   <el-form-item label="Nₚ 趋势判断范围（根）"><el-input-number :key="`trend:${settings.controlRods}`" :model-value="settings.trendRods" @update:model-value="value=>updateSetting('trendRods',value)" :min="settings.controlRods" :max="100" :precision="0" :controls="false"/></el-form-item>
  </div>
  <p>从最新测斜点预测至钻头零长段末端，再从钻头位置向前预测。控制范围为{{distances.control}} m，趋势判断终点位于钻头前方{{distances.trend}} m；N꜀不能大于Nₚ，趋势预测长度不得超过1000 m。</p>
  <h4>Nₚ单根范围偏离判断</h4>
  <el-table :data="deviationPlanes" border class="plane-limits">
   <el-table-column label="参与判断" width="105"><template #default="s"><el-checkbox :model-value="settings.planes[s.row.key].enabled" @update:model-value="value=>updatePlane(s.row.key,{enabled:value})" :aria-label="`使用${s.row.label}偏差判断`"/></template></el-table-column>
   <el-table-column prop="label" label="平面" min-width="115"/>
   <el-table-column label="允许偏差" min-width="150"><template #default="s"><el-input-number :key="`${s.row.key}:${settings.planes[s.row.key].enabled}`" :model-value="settings.planes[s.row.key].thresholdM" @update:model-value="value=>updatePlane(s.row.key,{thresholdM:value})" :min="0.001" :max="10000" :controls="false" :disabled="!settings.planes[s.row.key].enabled"/></template></el-table-column>
   <el-table-column label="单位" width="70"><template #default>m</template></el-table-column>
  </el-table>
  <p>逐个将Nₚ单根末端的预测点与同测深设计点比较。水平面按北、东坐标差判断；垂直剖面采用对应设计点方位；法平面垂直于对应设计点的轨迹切线。任一勾选平面在任一单根末端超过对应允许值时，识别需要调整的场景；未勾选的平面不参与判断。可按直井段、水平段等实际需要选择平面。</p>
  <p>同时检查从最新实测点、经过零长段至Nₚ终点的完整预测井段。途中发现防碰风险时，优先采用绕障场景。未勾选任何平面时，仅依据防碰风险判断；数据或评价不完整时等待补齐。</p>
 </div>
</template>
<script setup>
import {computed} from 'vue'
import {deviationPlanes,predictionDistances,predictionAssessment} from '@/utils/predictionAssessment'
const props=defineProps({modelValue:{type:Object,required:true}})
const emit=defineEmits(['update:modelValue'])
const settings=computed(()=>predictionAssessment(props.modelValue.trajectoryAssessment))
const distances=computed(()=>predictionDistances(props.modelValue))
function updateZero(value){emit('update:modelValue',{...props.modelValue,sensorOffsetM:value})}
function updateSetting(key,value){emit('update:modelValue',{...props.modelValue,trajectoryAssessment:{...settings.value,[key]:value}})}
function updatePlane(key,patch){updateSetting('planes',{...settings.value.planes,[key]:{...settings.value.planes[key],...patch}})}
</script>
<style scoped>
.prediction-deviation-settings{min-width:0}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 16px}.field-grid :deep(.el-input-number){width:100%}.plane-limits :deep(.el-input-number){max-width:100%;width:100%}.prediction-deviation-settings h4{margin:14px 0 12px}.prediction-deviation-settings p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}
</style>
