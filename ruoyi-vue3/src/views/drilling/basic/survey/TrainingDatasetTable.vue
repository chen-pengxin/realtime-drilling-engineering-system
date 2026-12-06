<template>
  <section class="content-section training-dataset-section">
    <div class="section-toolbar">
      <div><b>模型训练数据生成表</b><span class="dataset-status">{{ statusLabel }} · {{ dataset.total || 0 }} 行 · 可用 {{ dataset.valid_total || 0 }} 行 · 间距 1 m</span></div>
      <div><el-button icon="Download" :disabled="loading||!filteredRows.length" @click="download">下载 CSV</el-button><el-button icon="Refresh" :loading="loading" @click="$emit('refresh')">生成/刷新</el-button></div>
    </div>
    <el-alert v-if="dataset.status==='INSUFFICIENT_SURVEY'" title="当前实钻测斜有效测点少于两个，无法生成训练数据" type="warning" :closable="false"/>
    <el-alert v-else-if="dataset.status==='ERROR'" title="训练数据读取失败，请重试" type="error" :closable="false"/>
    <template v-else>
      <el-alert v-if="dataset.excluded_total" :title="`有 ${dataset.excluded_total} 行数据存在冲突，已排除出可用训练数据。请查看清洗说明。`" type="warning" :closable="false"/>
      <el-alert v-if="dataset.null_total" :title="`有 ${dataset.null_total} 行含空项，空项保留，允许下载。`" type="info" :closable="false"/>
      <el-radio-group v-model="filter" class="dataset-filter"><el-radio-button value="ALL">全部数据</el-radio-button><el-radio-button value="VALID">可用训练数据</el-radio-button><el-radio-button value="EXCLUDED">待核对数据</el-radio-button></el-radio-group>
      <el-table :data="pageRows" v-loading="loading" border height="560">
        <el-table-column v-for="column in columns" :key="column.key" :label="column.label" :min-width="column.width" show-overflow-tooltip><template #default="{row}">{{ display(row,column.key) }}</template></el-table-column>
      </el-table>
      <pagination v-if="filteredRows.length" v-model:page="page" v-model:limit="pageSize" :total="filteredRows.length" :page-sizes="[20,50,100]"/>
    </template>
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {trainingDatasetColumns as columns} from './equipmentColumns'
import {trainingCell,trainingDatasetCsv} from './trainingDatasetExport'
const props=defineProps({dataset:{type:Object,required:true},loading:Boolean})
defineEmits(['refresh'])
const page=ref(1),pageSize=ref(20),filter=ref('ALL')
const statusLabel=computed(()=>({READY:'已生成',READY_WITH_GAPS:'已生成（含空项）',INCOMPLETE:'存在冲突',INSUFFICIENT_SURVEY:'实钻测点不足',ERROR:'读取失败'}[props.dataset.status]||'正在读取'))
const filteredRows=computed(()=>(props.dataset.rows||[]).filter(row=>filter.value==='ALL'||(filter.value==='VALID'?row.training_eligible:!row.training_eligible)))
const pageRows=computed(()=>filteredRows.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value))
watch([()=>props.dataset,filter],()=>{page.value=1})
function display(row,key){
  const value=row[key];if(value==null||value==='')return '—'
  return typeof value==='number'?(key==='index'?value:value.toFixed(3)):String(trainingCell(row,key))
}
function download(){
 const blob=new Blob([trainingDatasetCsv(filteredRows.value)],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a')
 a.href=url;a.download=`模型训练数据_v${props.dataset.version_id||'未编号'}_${{ALL:'全部',VALID:'可用',EXCLUDED:'待核对'}[filter.value]}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
</script>
<style scoped>
.section-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px}.dataset-status{margin-left:16px;font-size:13px;color:var(--el-text-color-secondary)}.dataset-filter{margin:12px 0}.training-dataset-section{min-width:0}.training-dataset-section :deep(.el-table th .cell){white-space:normal;line-height:1.6}.training-dataset-section :deep(.el-table td .cell){font-variant-numeric:tabular-nums}
</style>
