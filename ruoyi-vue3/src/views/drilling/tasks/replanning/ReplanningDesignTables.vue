<template>
  <section class="design-tables">
    <section data-testid="planning-profile-table">
      <h3>井剖面设计表</h3>
      <el-table :data="tables.profile" border max-height="360" empty-text="生成方案后显示井剖面设计表">
        <el-table-column prop="sequence" label="序号" width="64" />
        <el-table-column v-for="column in profileColumns" :key="column.key" :label="column.label" :min-width="column.width||105" align="center">
          <template #default="{row}">{{ column.key==='remark' ? row.remark : number(row[column.key]) }}</template>
        </el-table-column>
      </el-table>
    </section>
    <section data-testid="planning-detail-table">
      <h3>井轨道设计明细表</h3>
      <el-table :data="detailRows" border max-height="520" empty-text="生成方案后显示井轨道设计明细表">
        <el-table-column prop="sequence" label="序号" width="64" />
        <el-table-column v-for="column in detailColumns" :key="column.key" :label="column.label" :min-width="column.width||105" align="center">
          <template #default="{row}">{{ display(row,column.key) }}</template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="tables.details.length>50" v-model:current-page="detailPage" v-model:page-size="detailPageSize" :total="tables.details.length" :page-sizes="[50,100,200]" layout="total, sizes, prev, pager, next, jumper" @size-change="detailPage=1" />
    </section>
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {planningSegmentAt,replanningDesignTables} from '@/utils/replanningTables'
const props=defineProps({result:Object,reference:{type:Object,default:()=>({})},targetMds:{type:Array,default:()=>[]}})
const tables=computed(()=>replanningDesignTables(props.result,{reference:props.reference,targetMds:props.targetMds}))
const detailPage=ref(1),detailPageSize=ref(50)
const detailRows=computed(()=>tables.value.details.slice((detailPage.value-1)*detailPageSize.value,detailPage.value*detailPageSize.value))
watch(()=>props.result,()=>{detailPage.value=1})
const profileColumns=[{key:'remark',label:'站点',width:120},{key:'md',label:'测深\nm'},{key:'inclination',label:'井斜角\n°'},{key:'azimuth',label:'方位角\n°'},{key:'tvd',label:'垂深\nm'},{key:'north',label:'北坐标\nm'},{key:'east',label:'东坐标\nm'},{key:'apparent_horizontal_length',label:'视平长\nm'},{key:'dogleg',label:'狗腿度\n°/30m',width:135}]
const detailColumns=[...profileColumns.filter(column=>column.key!=='remark'),{key:'toolface',label:'工具面角（°）'},{key:'slide',label:'滑动比例'},{key:'composite',label:'复合比例'},{key:'remark',label:'备注',width:180},{key:'constraint',label:'约束状态'}]
const number=value=>value!==null&&value!==undefined&&value!==''&&Number.isFinite(Number(value))?Number(value).toFixed(2):'—'
function display(row,key){
  if(key==='remark')return row.remark||'—'
  const segment=planningSegmentAt(props.result?.segments||[],row)||{}
  if(key==='constraint'){const state=segment.constraint_status||segment.constraintStatus;return ({PASS:'通过',FAIL:'未通过',FAILED:'未通过',VIOLATED:'未通过',UNVERIFIED:'核验未完成'}[state]||state||'—')}
  if(key==='slide'||key==='composite'){const value=key==='slide'?segment.sliding_ratio:segment.composite_ratio;return value==null?'—':`${(Number(value)*100).toFixed(1)}%`}
  if(key==='toolface')return number(row.toolface??segment.start_toolface_deg??segment.toolface)
  return number(row[key])
}
</script>
<style scoped>
.design-tables{display:grid;gap:24px;min-width:0}.design-tables section{min-width:0}.design-tables h3{text-align:center;font-size:16px;margin:8px 0 14px;font-weight:600}.design-tables :deep(th .cell){white-space:pre-line;line-height:1.6}.design-tables :deep(td .cell){font-variant-numeric:tabular-nums}.design-tables :deep(.el-table){width:100%}.design-tables .el-pagination{margin-top:12px;display:flex;flex-wrap:wrap;gap:6px;justify-content:flex-end}
</style>
