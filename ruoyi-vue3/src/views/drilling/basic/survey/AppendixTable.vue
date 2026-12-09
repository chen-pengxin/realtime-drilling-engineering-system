<template>
  <section class="appendix-table">
    <h3 v-if="showTitle && title">{{ title }}</h3><p v-if="calculation" class="calculation">计算方法：最小曲率法</p>
    <el-table :data="pageRows" border :max-height="height" :empty-text="'暂无数据'">
      <el-table-column v-if="showIndex" type="index" label="序号" width="64" class-name="appendix-index" :index="i=>indexOffset+(page-1)*pageSize+i+1" />
      <template v-for="column in displayColumns" :key="column.key||column.label">
        <el-table-column v-if="column.children" :label="column.label" align="center">
          <el-table-column v-for="child in column.children" :key="child.key" :label="child.label" :width="child.width" align="center"><template #default="s">{{ formatValue(s.row,child) }}</template></el-table-column>
        </el-table-column>
        <el-table-column v-else :label="column.label" :width="column.width" align="center"><template #default="s">{{ formatValue(s.row,column) }}</template></el-table-column>
      </template>
      <el-table-column v-if="actions" label="操作" width="120" align="center"><template #default="s"><el-button link type="primary" :disabled="!editable(s.row)" @click="$emit('edit',s.row,sourceIndex(s.row,(page-1)*pageSize+s.$index))">修改</el-button><el-button link type="danger" :disabled="!editable(s.row)" @click="$emit('delete',s.row,sourceIndex(s.row,(page-1)*pageSize+s.$index))">删除</el-button></template></el-table-column>
    </el-table>
    <div class="appendix-notes"><p v-for="note in notes" :key="note">{{ note }}</p></div>
    <pagination v-if="paginate && rows.length>20" v-model:page="page" v-model:limit="pageSize" :total="rows.length" :page-sizes="[20,50,100]" />
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {engineeringLabel} from '@/utils/engineeringLabels'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {fieldDimension,displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
const props=defineProps({paginate:{type:Boolean,default:true},indexOffset:{type:Number,default:0},rows:{type:Array,default:()=>[]},columns:Array,title:String,showTitle:{type:Boolean,default:true},notes:{type:Array,default:()=>[]},calculation:Boolean,showIndex:{type:Boolean,default:true},actions:Boolean,editable:{type:Function,default:()=>true},height:{type:Number,default:490}})
defineEmits(['edit','delete']);const page=ref(1),pageSize=ref(20)
const {configForm}=useDrillingContext(),units=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const transform=c=>c.children?{...c,label:engineeringLabel(c.label),children:c.children.map(transform)}:{...c,label:engineeringLabel(c.unit&&fieldDimension(c.key)?c.label.split('\n')[0]+'\n'+unitLabel(displayUnit(c.key,units.value)):c.label)}
const displayColumns=computed(()=>(props.columns||[]).map(transform))
function formatValue(row,column){const value=row[column.key];if(column.formatter)return column.formatter(value,row);return format(!row._display_units&&column.unit&&typeof value==='number'&&fieldDimension(column.key)?displayQuantity(value,column.key,units.value):value)}
function sourceIndex(row,fallback){return Number.isInteger(Number(row?._source_index))?Number(row._source_index):fallback}
const pageRows=computed(()=>!props.paginate?props.rows:props.rows.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch(()=>props.rows,()=>{page.value=1})
function format(v){if(v==null||v==='')return '—';if(typeof v==='number')return Number.isFinite(v)?v.toFixed(3):'—';return ({DESIGN:'设计',ACTUAL:'实钻',CONFLICT:'来源冲突',SLIDING:'滑动钻进',COMPOSITE:'复合钻进',GRID_NORTH:'网格北',TRUE_NORTH:'真北',MAGNETIC_NORTH:'磁北'}[v]||v)}
</script>
<style scoped>
.appendix-table{min-width:0}.appendix-table h3{text-align:center;font-size:17px;font-weight:600;margin:12px 0 16px;color:var(--el-text-color-primary)}.calculation{text-align:right;font-size:13px;margin:0 12px 8px}.appendix-table :deep(.el-table th .cell){white-space:pre-line;line-height:1.6;padding:6px 5px}.appendix-table :deep(.el-table td .cell){font-variant-numeric:tabular-nums;white-space:pre-wrap;line-height:1.6}.appendix-table :deep(.el-table th){background:var(--el-fill-color-light);font-weight:600;color:var(--el-text-color-primary)}.appendix-notes{border:1px solid var(--el-border-color-lighter);border-top:0;padding:0 12px;text-align:left;font-size:12px;line-height:1.8}.appendix-notes p{margin:6px 0}
.appendix-table :deep(.el-table .appendix-index .cell){white-space:nowrap;padding-left:4px;padding-right:4px;text-align:center}
</style>
