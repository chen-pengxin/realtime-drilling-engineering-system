<template>
 <div class="prediction-range-settings">
  <h4>预测范围</h4>
  <div class="field-grid">
   <el-form-item label="启用预测范围" class="wide"><el-checkbox-group :model-value="enabledWindows" @update:model-value="updateWindows('enabledWindows',$event)"><el-checkbox value="ZERO">N₀ 零长段</el-checkbox><el-checkbox value="NC">N꜀ 段轨迹</el-checkbox><el-checkbox value="NP">Nₚ 段趋势</el-checkbox></el-checkbox-group></el-form-item>
   <el-form-item label="零长段来源"><el-select :model-value="modelValue.sensorOffsetSource||'BHA'" @update:model-value="value=>$emit('update:modelValue',{...modelValue,sensorOffsetSource:value})"><el-option label="当前井段钻具组合" value="BHA"/><el-option label="手动配置" value="MANUAL"/></el-select></el-form-item>
   <el-form-item :label="modelValue.sensorOffsetSource==='MANUAL'?'N₀ 零长段长度':'N₀ 零长段长度（钻具组合／默认值）'"><QuantityInput quantity="sensorOffsetM" canonical-unit="m" :model-value="effectiveZero" @update:model-value="updateZero" :min="3" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="单根长度"><QuantityInput quantity="rodLengthM" canonical-unit="m" :model-value="settings.rodLengthM" @update:model-value="value=>updateSetting('rodLengthM',value)" :min="0.1" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="N꜀ 轨迹控制单位"><el-select :model-value="settings.controlMode" @update:model-value="value=>updateSetting('controlMode',value)"><el-option label="单根数" value="RODS"/><el-option label="长度（m）" value="METRES"/></el-select></el-form-item>
   <el-form-item :label="settings.controlMode==='RODS'?'N꜀ 轨迹控制范围（根）':'N꜀ 轨迹控制长度（m）'"><el-input-number :key="`control:${settings.trendRods}:${settings.trendMode}`" :model-value="settings.controlMode==='RODS'?settings.controlRods:settings.controlLengthM" @update:model-value="value=>updateSetting(settings.controlMode==='RODS'?'controlRods':'controlLengthM',value)" :min="settings.controlMode==='RODS'?1:0.1" :max="settings.controlMode==='RODS'?(settings.trendMode==='RODS'?settings.trendRods:100):1000" :precision="settings.controlMode==='RODS'?0:2" :controls="false"/></el-form-item>
   <el-form-item label="Nₚ 趋势判断单位"><el-select :model-value="settings.trendMode" @update:model-value="value=>updateSetting('trendMode',value)"><el-option label="单根数" value="RODS"/><el-option label="长度（m）" value="METRES"/></el-select></el-form-item>
   <el-form-item :label="settings.trendMode==='RODS'?'Nₚ 趋势判断范围（根）':'Nₚ 趋势判断长度（m）'"><el-input-number :key="`trend:${settings.controlRods}:${settings.controlMode}`" :model-value="settings.trendMode==='RODS'?settings.trendRods:settings.trendLengthM" @update:model-value="value=>updateSetting(settings.trendMode==='RODS'?'trendRods':'trendLengthM',value)" :min="settings.trendMode==='RODS'?(settings.controlMode==='RODS'?settings.controlRods:1):0.1" :max="settings.trendMode==='RODS'?100:1000" :precision="settings.trendMode==='RODS'?0:2" :controls="false"/></el-form-item>
   <el-form-item label="预测图默认展示"><el-checkbox-group :model-value="displayWindows" @update:model-value="updateWindows('displayWindows',$event)"><el-checkbox value="ZERO" :disabled="!enabledWindows.includes('ZERO')">N₀</el-checkbox><el-checkbox value="NC" :disabled="!enabledWindows.includes('NC')">N꜀</el-checkbox><el-checkbox value="NP" :disabled="!enabledWindows.includes('NP')">Nₚ</el-checkbox></el-checkbox-group></el-form-item>
  </div>
  <p v-if="activeBha&&modelValue.sensorOffsetSource!=='MANUAL'">当前组合 {{activeBha.combination_no}} · 使用井段 {{activeBha.from_md}}～{{activeBha.to_md}} m</p>
  <p v-if="modelValue.sensorOffsetSource!=='MANUAL'">按井眼当前使用井段的钻具组合读取测斜传感器距钻头距离；未登记时使用默认值。</p>
  <p>从最新测斜点预测至钻头零长段末端，再从钻头位置向前预测。控制范围为{{length(distances.control)}}，趋势判断终点位于钻头前方{{length(distances.trend)}}；N꜀不能大于Nₚ，趋势预测长度不得超过{{length(1000)}}。</p>

 </div>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {predictionDistances,predictionAssessment,updatePredictionWindows} from '@/utils/predictionAssessment'
import {ElMessage} from 'element-plus'
const props=defineProps({modelValue:{type:Object,required:true}})
import {engineeringTableData} from '@/api/engineeringLibrary'
const {configForm,wellGroupId,selectedWellboreId}=useDrillingContext()
const activeBha=ref(null)
let equipmentRead=0
watch([wellGroupId,selectedWellboreId],async([field,bore])=>{const run=++equipmentRead;activeBha.value=null;if(!field||!bore)return;try{const data=await engineeringTableData(field,bore);if(run!==equipmentRead)return;activeBha.value=[...(data.equipment?.bha_runs||[])].filter(row=>row.data_role!=='DESIGN'&&!Object.keys(row._conflicts||{}).length&&row.from_md!=null&&row.to_md!=null).sort((a,b)=>b.from_md-a.from_md).find(row=>data.drilled_md>=row.from_md&&data.drilled_md<=row.to_md)||null}catch{}},{immediate:true})
const effectiveZero=computed(()=>props.modelValue.sensorOffsetSource!=='MANUAL'&&activeBha.value?.sensor_offset_m!=null?activeBha.value.sensor_offset_m:props.modelValue.sensorOffsetM)
const length=value=>`${Number(displayQuantity(value,'length',configForm.algorithmDefaults.quantityUnits).toPrecision(8))} ${unitLabel(displayUnit('length',configForm.algorithmDefaults.quantityUnits))}`
const emit=defineEmits(['update:modelValue'])
const settings=computed(()=>predictionAssessment(props.modelValue.trajectoryAssessment))
const distances=computed(()=>predictionDistances(props.modelValue))
const enabledWindows=computed(()=>Array.isArray(settings.value.enabledWindows)?settings.value.enabledWindows:['ZERO','NC','NP'])
const displayWindows=computed(()=>Array.isArray(settings.value.displayWindows)?settings.value.displayWindows:['NP'])
function updateZero(value){emit('update:modelValue',{...props.modelValue,sensorOffsetSource:'MANUAL',sensorOffsetM:value})}
function updateSetting(key,value){emit('update:modelValue',{...props.modelValue,trajectoryAssessment:{...settings.value,[key]:value}})}
function updateWindows(key,value){try{emit('update:modelValue',{...props.modelValue,trajectoryAssessment:updatePredictionWindows(settings.value,key,value)})}catch(error){ElMessage.warning(error.message)}}
</script>
<style scoped>
.prediction-range-settings{min-width:0}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 16px}.field-grid :deep(.el-input-number){width:100%}.plane-limits :deep(.el-input-number){max-width:100%;width:100%}.prediction-range-settings h4{margin:14px 0 12px}.prediction-range-settings p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}
</style>
