<template>
  <section class="mdb-tables" v-loading="loading">
    <div class="mdb-toolbar"><h3>MDB 源数据</h3><el-button size="small" @click="loadTables">刷新</el-button></div>
    <el-empty v-if="!tables.length" description="暂无 MDB 源表" :image-size="60"/>
    <template v-else>
      <el-form-item label="源表"><el-select v-model="selectedId" aria-label="MDB 源表" filterable @change="selectTable">
        <el-option v-for="table in tables" :key="table.table_id" :value="table.table_id" :label="`${table.file_name} / ${table.table_name}`"/>
      </el-select></el-form-item>
      <p v-if="selected">已读取 {{ selected.read_row_count }} / {{ selected.source_row_count }} 行 · 字段 {{ columns.length }} 个</p>
      <el-table :data="rows" v-loading="rowLoading" border max-height="420" empty-text="此表暂无记录">
        <el-table-column prop="source_row" label="源行" width="75"/>
        <el-table-column label="记录类别" width="120"><template #default="{row}">{{ statuses[row.projection_status] || row.projection_status }}</template></el-table-column>
        <el-table-column v-for="field in columns" :key="field" :label="field" min-width="110" show-overflow-tooltip><template #default="{row}">{{ row.values[field] ?? '—' }}</template></el-table-column>
        <el-table-column label="原值" width="80" fixed="right"><template #default="{row}"><el-button link type="primary" @click="original=row">详情</el-button></template></el-table-column>
      </el-table>
      <div class="mdb-toolbar"><el-button size="small" :disabled="rowLoading || history.length===0" @click="previous">上一页</el-button><el-button size="small" :disabled="rowLoading || !hasMore" @click="next">下一页</el-button></div>
    </template>
    <el-dialog :model-value="!!original" title="MDB 源记录" append-to-body @update:model-value="value=>{if(!value)original=null}"><pre class="mdb-original">{{ JSON.stringify(original?.values,null,2) }}</pre></el-dialog>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { connectorMdbRows, connectorMdbTables } from '@/api/drillingCenters'

const props=defineProps({wellGroupId:[Number,String],connectorId:[Number,String]})
const tables=ref([]),selectedId=ref(null),rows=ref([]),history=ref([]),hasMore=ref(false),original=ref(null)
const loading=ref(false),rowLoading=ref(false)
const selected=computed(()=>tables.value.find(table=>table.table_id===selectedId.value))
const columns=computed(()=>decode(selected.value?.columns_json,[]))
const statuses={SOURCE:'源记录',SURVEY_SOURCE:'测斜来源',MEASUREMENT:'测量数据',DRILLING_TIME:'钻速或钻时',UNIT_REQUIRED:'待确认源单位'}
let rowRevision=0,after=0
function decode(value,fallback){return typeof value==='string'?JSON.parse(value):value ?? fallback}
async function loadRows(continuation){
  const revision=++rowRevision
  rowLoading.value=true
  try{
    const page=await connectorMdbRows(props.wellGroupId,props.connectorId,selectedId.value,continuation)
    if(rowRevision!==revision)return false
    rows.value=page.rows.map(row=>({...row,values:decode(row.values_json,{})}))
    hasMore.value=page.hasMore
    after=continuation
    return true
  }finally{if(rowRevision===revision)rowLoading.value=false}
}
async function selectTable(){history.value=[];rows.value=[];hasMore.value=false;if(selectedId.value!=null)await loadRows(0)}
async function loadTables(){
  loading.value=true
  try{
    tables.value=await connectorMdbTables(props.wellGroupId,props.connectorId)
    if(!selected.value)selectedId.value=tables.value.find(table=>table.source_row_count>0)?.table_id ?? tables.value[0]?.table_id ?? null
    await selectTable()
  }finally{loading.value=false}
}
async function next(){const prior=after;if(await loadRows(rows.value.at(-1).raw_id))history.value.push(prior)}
async function previous(){if(await loadRows(history.value.at(-1)))history.value.pop()}
onMounted(loadTables)
</script>

<style scoped>
.mdb-tables {margin:16px 0}
.mdb-toolbar {display:flex;align-items:center;gap:8px;margin:8px 0}
.mdb-toolbar h3 {margin:0 auto 0 0}
.mdb-original {max-height:55vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
</style>
