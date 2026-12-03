<template>
 <div class="prediction-range-settings">
  <h4>预测范围</h4>
  <div class="field-grid">
   <el-form-item label="N₀ 零长段长度"><QuantityInput quantity="sensorOffsetM" canonical-unit="m" :model-value="modelValue.sensorOffsetM" @update:model-value="updateZero" :min="3" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="单根长度"><QuantityInput quantity="rodLengthM" canonical-unit="m" :model-value="settings.rodLengthM" @update:model-value="value=>updateSetting('rodLengthM',value)" :min="0.1" :max="30" :controls="false"/></el-form-item>
   <el-form-item label="N꜀ 轨迹控制范围（根）"><el-input-number :key="`control:${settings.trendRods}`" :model-value="settings.controlRods" @update:model-value="value=>updateSetting('controlRods',value)" :min="1" :max="settings.trendRods" :precision="0" :controls="false"/></el-form-item>
   <el-form-item label="Nₚ 趋势判断范围（根）"><el-input-number :key="`trend:${settings.controlRods}`" :model-value="settings.trendRods" @update:model-value="value=>updateSetting('trendRods',value)" :min="settings.controlRods" :max="100" :precision="0" :controls="false"/></el-form-item>
  </div>
  <p>从最新测斜点预测至钻头零长段末端，再从钻头位置向前预测。控制范围为{{length(distances.control)}}，趋势判断终点位于钻头前方{{length(distances.trend)}}；N꜀不能大于Nₚ，趋势预测长度不得超过{{length(1000)}}。</p>

 </div>
</template>
<script setup>
import {computed} from 'vue'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {predictionDistances,predictionAssessment} from '@/utils/predictionAssessment'
const props=defineProps({modelValue:{type:Object,required:true}})
const {configForm}=useDrillingContext()
const length=value=>`${Number(displayQuantity(value,'length',configForm.algorithmDefaults.quantityUnits).toPrecision(8))} ${unitLabel(displayUnit('length',configForm.algorithmDefaults.quantityUnits))}`
const emit=defineEmits(['update:modelValue'])
const settings=computed(()=>predictionAssessment(props.modelValue.trajectoryAssessment))
const distances=computed(()=>predictionDistances(props.modelValue))
function updateZero(value){emit('update:modelValue',{...props.modelValue,sensorOffsetM:value})}
function updateSetting(key,value){emit('update:modelValue',{...props.modelValue,trajectoryAssessment:{...settings.value,[key]:value}})}
</script>
<style scoped>
.prediction-range-settings{min-width:0}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 16px}.field-grid :deep(.el-input-number){width:100%}.plane-limits :deep(.el-input-number){max-width:100%;width:100%}.prediction-range-settings h4{margin:14px 0 12px}.prediction-range-settings p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}
</style>
