<template>
  <section class="sf-formula" :class="{'sf-formula--compact':compact}" aria-label="分离系数公式与参数说明">
    <div v-for="item in visibleFormulas" :key="item.key" class="sf-equation" :class="{'sf-equation--selected':item.selected}">
      <span class="sf-equation__label">{{item.label}}<b v-if="item.selected">当前公式</b></span>
      <div class="sf-equation__math" role="img" :aria-label="item.text" v-html="item.mathml" />
    </div>
    <details class="sf-symbols" :open="!compact">
      <summary>符号与参数</summary>
      <div class="sf-symbols__scroll" tabindex="0" aria-label="公式符号、参数名称与当前值">
        <table>
          <caption class="sr-only">分离系数公式符号、专业名称、单位、当前值与定义</caption>
          <thead><tr><th scope="col">符号</th><th scope="col">参数名称</th><th scope="col">单位</th><th scope="col">当前值 / 来源</th><th scope="col">定义</th></tr></thead>
          <tbody><tr v-for="item in details.parameters" :key="item.symbol"><th scope="row"><span role="img" :aria-label="item.symbol" v-html="item.symbolMathml" /></th><td>{{item.name}}</td><td>{{item.unit}}</td><td>{{item.value}}</td><td>{{item.meaning}}</td></tr></tbody>
        </table>
      </div>
      <p v-for="note in details.notes" :key="note" class="sf-note">{{note}}</p>
    </details>
  </section>
</template>
<script setup>
import { computed } from 'vue'
import { separationFactorDetails } from '@/utils/engineeringErrorModels'
import { useDrillingContext } from '@/views/drilling/composables/useDrillingContext'
import { displayQuantity,displayUnit,unitLabel,fieldDimension } from '@/utils/engineeringUnits'
const props=defineProps({model:{type:Object,default:()=>({})},compact:{type:Boolean,default:false},selectedOnly:Boolean})
const {configForm}=useDrillingContext()
const details=computed(()=>{
  const details=separationFactorDetails(props.model),units=configForm.algorithmDefaults.quantityUnits
  details.parameters=details.parameters.map(item=>{
    const key=fieldDimension(item.key)?item.key:item.unit==='m'?'length':item.unit==='m²'?'area':null
    if(!key)return item
    const value=typeof item.value==='number'?Number(displayQuantity(item.value,key,units).toPrecision(10)):item.value
    return {...item,value,unit:unitLabel(displayUnit(key,units))}
  })
  return details
})
const visibleFormulas=computed(()=>props.selectedOnly?details.value.formulas.filter(item=>item.selected):details.value.formulas)
</script>
<style scoped>
.sf-formula{box-sizing:border-box;width:100%;min-width:0;padding:12px 14px;border:1px solid var(--el-border-color-light);background:var(--el-fill-color-lighter);color:var(--el-text-color-primary)}
.sf-equation{display:flex;align-items:center;gap:16px;min-width:0;padding:6px 8px}.sf-equation--selected{background:var(--el-color-primary-light-9)}.sf-equation__label{flex:0 0 145px;font-size:13px;color:var(--el-text-color-regular)}.sf-equation__label b{display:block;margin-top:3px;color:var(--el-color-primary);font-size:11px;font-weight:600}
.sf-equation__math{flex:1;min-width:0;overflow-x:auto;overflow-y:hidden;padding:6px 2px;font-size:19px;line-height:1.5}.sf-equation__math :deep(math){width:max-content;min-width:0;margin:0;font-family:'Cambria Math','STIX Two Math','Times New Roman',serif}
.sf-symbols{margin-top:8px;padding-top:10px;border-top:1px solid var(--el-border-color-light)}.sf-symbols>summary{cursor:pointer;font-size:13px;font-weight:600;line-height:1.6}
.sf-symbols__scroll{overflow:auto;max-height:520px;margin-top:10px}.sf-symbols table{width:100%;min-width:660px;border-collapse:collapse;background:var(--el-bg-color);font-size:12px;line-height:1.6;text-align:left}
.sf-symbols th,.sf-symbols td{padding:8px 10px;border:1px solid var(--el-border-color-light);vertical-align:top}.sf-symbols thead th{position:sticky;top:0;background:var(--el-fill-color-light);z-index:1;white-space:nowrap}.sf-symbols tbody th{white-space:nowrap;font-family:'Cambria Math','Times New Roman',serif;font-size:14px;font-weight:400}.sf-symbols td:nth-child(2){min-width:125px}.sf-symbols td:nth-child(4){min-width:85px}.sf-symbols td:last-child{min-width:225px}
.sf-symbols :deep(math){display:inline-block;margin:0;text-align:left}
.sf-note{margin:8px 0 0;color:var(--el-text-color-regular);font-size:12px;line-height:1.7}.sf-formula--compact{padding:8px}.sf-formula--compact .sf-equation{display:block}.sf-formula--compact .sf-equation__math{font-size:17px}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
@media(max-width:700px){.sf-equation{display:block}.sf-equation__label{display:block}.sf-equation__math{font-size:17px}.sf-formula{padding:10px}}
</style>
