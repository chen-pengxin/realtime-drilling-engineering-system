<template><el-table-column v-bind="$attrs" :prop="prop" :label="labelWithUnit"><template #default="scope">{{format(scope.row[prop],scope.row._display_units)}}</template></el-table-column></template>
<script setup>
import {computed} from 'vue'
import {engineeringLabel} from '@/utils/engineeringLabels'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
defineOptions({inheritAttrs:false})
const props=defineProps({prop:{type:String,required:true},quantity:String,label:String}),{configForm}=useDrillingContext()
const key=computed(()=>props.quantity||props.prop),units=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const labelWithUnit=computed(()=>`${engineeringLabel(props.label||props.prop).replace(/[（(][^()（）]+[）)]$/,'')}（${unitLabel(displayUnit(key.value,units.value))}）`)
function format(value,displayed){if(value==null||value==='')return '—';const number=displayed?Number(value):displayQuantity(Number(value),key.value,units.value);return Number.isFinite(number)?Number(number.toPrecision(10)).toString():'—'}
</script>
