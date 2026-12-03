<template>
 <div class="quantity-input"><el-input-number v-bind="inputAttrs" :key="`${unit}:${disabled}`" :model-value="displayValue" :min="displayMin" :max="displayMax" :step="displayStep" :disabled="disabled" :controls="false" @update:model-value="changed"/><span class="quantity-unit">{{unitLabel(unit)}}</span></div>
</template>
<script setup>
import {computed,useAttrs} from 'vue'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {displayUnit,canonicalUnits,fieldDimension,convertUnits,unitLabel} from '@/utils/engineeringUnits'
defineOptions({inheritAttrs:false})
const props=defineProps({modelValue:{type:Number,default:null},quantity:{type:String,required:true},canonicalUnit:{type:String,default:null},min:{type:Number,default:-Infinity},max:{type:Number,default:Infinity},step:{type:Number,default:1},disabled:Boolean}),emit=defineEmits(['update:modelValue'])
const attrs=useAttrs(),{configForm}=useDrillingContext(),policy=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const dimension=computed(()=>fieldDimension(props.quantity)||props.quantity),unit=computed(()=>displayUnit(props.quantity,policy.value))
const convert=value=>Number.isFinite(value)?convertUnits(value,dimension.value,props.canonicalUnit||canonicalUnits[dimension.value],unit.value,policy.value):value
const displayValue=computed(()=>props.modelValue==null?null:Number(convert(props.modelValue).toPrecision(10))),displayMin=computed(()=>convert(props.min)),displayMax=computed(()=>convert(props.max)),displayStep=computed(()=>Math.abs(convert(props.step)-convert(0)))
const inputAttrs=computed(()=>{const {precision,...rest}=attrs;return rest})
function changed(value){emit('update:modelValue',value==null?value:convertUnits(value,dimension.value,unit.value,props.canonicalUnit||canonicalUnits[dimension.value],policy.value))}
</script>
<style scoped>.quantity-input{display:flex;align-items:center;gap:7px;min-width:0;width:100%}.quantity-input :deep(.el-input-number){flex:1;min-width:0;width:100%}.quantity-unit{font-size:12px;white-space:nowrap;color:var(--el-text-color-secondary)}</style>
