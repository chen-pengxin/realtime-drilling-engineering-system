<template>
  <section>
    <el-tabs v-if="category==='tools'" v-model="toolTab"><el-tab-pane v-for="tab in toolTabs" :key="tab[0]" :label="tab[1]" :name="tab[0]"/></el-tabs>
    <div v-if="category==='tools'" class="stage-filter"><span>资料阶段</span><el-radio-group v-model="stageFilter" size="small"><el-radio-button label="ALL">全部</el-radio-button><el-radio-button label="DESIGN">设计阶段</el-radio-button><el-radio-button label="ACTUAL">实钻阶段</el-radio-button></el-radio-group></div>
    <div class="equipment-toolbar"><b>{{equipmentLabels[group]}}</b><div><el-button v-if="writable" icon="Plus" @click="edit(null,-1)">新增</el-button><el-button :disabled="!rows.length" icon="Download" @click="exportRows">导出 CSV</el-button></div></div>
    <el-alert v-if="conflictCount" :title="`${conflictCount} 条记录存在来源冲突，请核对后保存。`" type="warning" :closable="false" show-icon class="merge-alert"/>
    <AppendixTable :columns="displayColumns" :rows="displayRows" :actions="writable" @edit="edit" @delete="remove"/>
    <template v-if="group==='bha_runs'"><section v-for="(run,i) in displayRows" :key="i" class="bha-components"><h4>{{run.data_role==='DESIGN'?'设计':'实钻'}}组合 {{run.combination_no||i+1}} · 井段 {{run.from_md}}～{{run.to_md}} m · {{run.purpose||run.combination_type}}</h4><AppendixTable :columns="componentColumns" :rows="run.components||[]"/></section></template>
    <ResizableDialog v-model="opened" :title="`${index<0?'新增':'修改'}${equipmentLabels[group]}`" width="min(1100px,calc(100vw - 32px))" append-to-body :close-on-click-modal="false">
      <el-alert v-if="Object.keys(form._conflicts||{}).length" type="warning" :closable="false"><template #title>来源冲突</template><p v-for="(values,key) in form._conflicts" :key="key">{{fieldLabel(key)}}：{{values.map(v=>typeof v==='object'?JSON.stringify(v):v).join(' / ')}}</p></el-alert>
      <el-form label-position="top" class="equipment-form"><el-form-item v-for="c in flatColumns(columns)" :key="c.key" :label="c.label"><el-select v-if="c.key==='data_role'" v-model="form[c.key]"><el-option value="DESIGN" label="设计阶段"/><el-option value="ACTUAL" label="实钻阶段"/></el-select><el-select v-else-if="group==='drilling_logs'&&c.key==='drilling_mode'" v-model="form[c.key]"><el-option value="SLIDING" label="滑动钻进"/><el-option value="COMPOSITE" label="复合钻进"/></el-select><el-select v-else-if="group==='motors'&&c.key==='outer_diameter_mm'" v-model="form[c.key]" filterable @change="applyMotorSpecification"><el-option v-for="d in motorDiameters" :key="d" :value="d" :label="`${d} mm`"/></el-select><el-select v-else-if="group==='motors'&&['upper_connection','lower_connection'].includes(c.key)" v-model="form[c.key]" filterable allow-create><el-option v-for="option in motorConnections(form.outer_diameter_mm)[c.key==='upper_connection'?'upper':'lower']" :key="option" :value="option" :label="option"/></el-select><el-input v-else-if="c.text" v-model="form[c.key]"/><el-input-number v-else v-model="form[c.key]" :controls="false" :precision="3"/></el-form-item></el-form>
      <template v-if="group==='bha_runs'"><h4>钻具明细</h4><el-button @click="form.components.push({})">添加钻具</el-button><el-table :data="form.components" border><el-table-column v-for="c in componentColumns" :key="c.key" :label="c.label" :min-width="c.width"><template #default="{row}"><el-input v-if="c.text" v-model="row[c.key]"/><el-input-number v-else v-model="row[c.key]" :controls="false" :precision="3"/></template></el-table-column><el-table-column width="75"><template #default="{$index}"><el-button link type="danger" @click="form.components.splice($index,1)">移除</el-button></template></el-table-column></el-table></template>
      <template #footer><el-button @click="opened=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存</el-button></template>
    </ResizableDialog>
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import request from '@/utils/request'
import ResizableDialog from '@/components/ResizableDialog.vue'
import AppendixTable from './AppendixTable.vue'
import {equipmentLabels,equipmentColumns,engineeringDisplayColumns,toolGroupTabs,componentColumns,flatColumns,motorDiameters,motorConnections} from './equipmentColumns'
const props=defineProps({wellGroupId:Number,boreId:Number,category:String,equipment:Object,revision:String,writable:Boolean})
const emit=defineEmits(['saved'])
const toolTab=ref('bha_runs'),stageFilter=ref('ALL'),opened=ref(false),saving=ref(false),form=ref({}),index=ref(-1)
const toolTabs=toolGroupTabs
const group=computed(()=>props.category==='tools'?toolTab.value:props.category),columns=computed(()=>equipmentColumns[group.value]||[]),rows=computed(()=>props.equipment?.[group.value]||[])
const displayRows=computed(()=>rows.value.map((row,_rowIndex)=>({...row,data_role:role(row.data_role),_rowIndex})).filter(row=>stageFilter.value==='ALL'||row.data_role===stageFilter.value))
const conflictCount=computed(()=>rows.value.filter(r=>Object.keys(r._conflicts||{}).length).length),displayColumns=computed(()=>engineeringDisplayColumns(group.value,displayRows.value))
function fieldLabel(key){return flatColumns(columns.value).find(c=>c.key===key)?.label||Object.values(equipmentColumns).flatMap(flatColumns).find(c=>c.key===key)?.label||key}
function role(value){return value==='DESIGN'?'DESIGN':'ACTUAL'}
function edit(row,i){index.value=Number.isInteger(row?._rowIndex)?row._rowIndex:i;form.value=JSON.parse(JSON.stringify(row||{}));delete form.value._rowIndex;if(group.value==='bha_runs')form.value.components||=[];if(['bha_runs','stabilizers','motors','bits'].includes(group.value))form.value.data_role=role(form.value.data_role);opened.value=true}
function applyMotorSpecification(d){const spec=motorConnections(d);if(!form.value.upper_connection&&spec.upper.length===1)form.value.upper_connection=spec.upper[0];if(!form.value.lower_connection&&spec.lower.length===1)form.value.lower_connection=spec.lower[0];if(!form.value.hole_size_in)form.value.hole_size_in=spec.hole}
async function persist(values){saving.value=true;try{const data=await request({url:`/api/drilling/well-groups/${props.wellGroupId}/library/wellbores/${props.boreId}/engineering-data/${group.value}`,method:'put',data:{rows:values,expectedRevision:props.revision}});emit('saved',data);opened.value=false;ElMessage.success('工程数据已保存')}catch(e){ElMessage.error(e.message||'工程数据保存失败')}finally{saving.value=false}}
function save(){delete form.value._conflicts;delete form.value._merge_status;delete form.value._rowIndex;const values=JSON.parse(JSON.stringify(rows.value));if(index.value<0)values.push(form.value);else values[index.value]=form.value;return persist(values)}
async function remove(row,i){const rawIndex=Number.isInteger(row?._rowIndex)?row._rowIndex:i;try{await ElMessageBox.confirm('确认删除此条工程数据？','删除数据',{type:'warning'});await persist(rows.value.filter((_,j)=>j!==rawIndex))}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message)}}
function exportRows(){const cols=flatColumns(displayColumns.value),quote=v=>'"'+String(v!=null&&typeof v==='object'?JSON.stringify(v):v??'').replaceAll('"','""')+'"',csv='\ufeff'+[cols.map(c=>c.label),...rows.value.map(r=>cols.map(c=>c.formatter?c.formatter(r[c.key],r):r[c.key]))].map(r=>r.map(quote).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=equipmentLabels[group.value]+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
watch(()=>[props.boreId,group.value],()=>{opened.value=false;stageFilter.value='ALL'})
</script>
<style scoped>.merge-alert{margin-bottom:12px}.stage-filter{display:flex;align-items:center;gap:14px;margin:0 0 12px;color:var(--el-text-color-secondary)}.equipment-toolbar{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}.equipment-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:0 20px}.equipment-form :deep(.el-input-number){width:100%}.bha-components{margin-top:20px}</style>
