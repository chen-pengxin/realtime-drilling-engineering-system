<template>
  <ResizableDialog v-model="open" title="解析与清洗后的数据" width="min(1120px, calc(100vw - 32px))" append-to-body>
    <div v-loading="loading" class="parsed-business-data">
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-empty v-else-if="!loading && !datasets.length" description="未识别到系统所需业务数据" />
      <el-alert v-for="(item,index) in diagnostics" :key="index" :title="item.message || '此文件有解析项需要核对'" type="warning" :closable="false" show-icon />
      <el-collapse v-model="expanded" @change="openChanged">
        <el-collapse-item v-for="item in datasets" :key="item.key" :name="item.key" :title="`${item.title}（${item.total}条）`">
          <div v-loading="cache[item.key]?.loading" class="dataset-content">
            <el-alert v-if="cache[item.key]?.columns?.some(c=>c.key==='coordinate_type')" title="坐标值类型分为绝对坐标和相对井口位移；坐标参考系、指北方向与深度基准分别记录。" type="info" :closable="false"/>
            <details class="unit-definitions"><summary>字段单位</summary><el-table :data="cache[item.key]?.columns || []" border max-height="190"><el-table-column prop="name" label="变量名称" min-width="160"/><el-table-column prop="sourceUnit" label="原文单位" min-width="130"/><el-table-column prop="unit" label="系统显示单位" min-width="130"/></el-table></details>
            <template v-if="equipmentColumns[item.key]">
              <AppendixTable :columns="engineeringDisplayColumns(item.key,cache[item.key]?.rows||[])" :rows="cache[item.key]?.rows||[]" :paginate="false" :index-offset="((cache[item.key]?.pageNum||1)-1)*(cache[item.key]?.pageSize||20)" :height="420" :actions="cache[item.key]?.editable===true" @edit="editRow(item.key,$event)" @delete="deleteRow(item.key,$event)"/>
              <template v-if="item.key==='bha_runs'"><section v-for="(run,index) in cache[item.key]?.rows||[]" :key="index"><h4>组合 {{run.combination_no||index+1}}</h4><AppendixTable :columns="componentColumns" :rows="run.components||[]" :paginate="false" :actions="cache[item.key]?.editable===true" @edit="editRow(`components:${run._source_index}`,$event,componentColumns)" @delete="deleteRow(`components:${run._source_index}`,$event)"/></section></template>
            </template>
            <el-table v-else :data="cache[item.key]?.rows || []" border max-height="420" class="dataset-table">
              <el-table-column label="序号" width="70"><template #default="scope">{{ ((cache[item.key]?.pageNum || 1)-1)*(cache[item.key]?.pageSize || 20)+scope.$index+1 }}</template></el-table-column>
              <el-table-column v-for="column in cache[item.key]?.columns || []" :key="column.key" :prop="column.key" :label="column.label" min-width="155" show-overflow-tooltip><template #default="scope">{{ format(scope.row[column.key],column.key,column.unit,scope.row) }}</template></el-table-column>
              <el-table-column v-if="cache[item.key]?.editable" label="操作" width="150" fixed="right"><template #default="scope"><el-button link type="primary" @click="editRow(item.key,scope.row)">修改</el-button><el-button link type="danger" :disabled="scope.row._is_wellhead" @click="deleteRow(item.key,scope.row)">删除</el-button></template></el-table-column>
            </el-table>
            <el-pagination v-if="cache[item.key]" v-model:current-page="cache[item.key].pageNum" v-model:page-size="cache[item.key].pageSize" :page-sizes="[20,50,100]" layout="total, sizes, prev, pager, next, jumper" :total="item.total" @current-change="load(item.key)" @size-change="sizeChanged(item.key)" />
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
    <template #footer><el-button @click="open=false">关闭</el-button></template>
  </ResizableDialog>
  <ResizableDialog v-model="editOpen" title="修改解析数据" width="min(760px, calc(100vw - 32px))" append-to-body>
    <el-form v-if="editRowForm" label-position="top" class="edit-row-form">
      <el-form-item v-for="field in editRowForm.fields" :key="field.key" :label="field.label">
        <el-input v-model="field.value" :type="field.multiline?'textarea':'text'" :rows="field.multiline?3:1" :placeholder="field.type==='number'?'请输入数值':''" />
      </el-form-item>
    </el-form>
    <template #footer><el-button @click="editOpen=false">取消</el-button><el-button type="primary" :loading="savingRow" @click="saveRow">保存</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import {ref} from 'vue'
import {equipmentColumns,componentColumns,engineeringDisplayColumns} from './equipmentColumns'
import AppendixTable from './AppendixTable.vue'
import ResizableDialog from '@/components/ResizableDialog.vue'
import {cleanedSourceData,updateParsedRow,deleteParsedRow} from '@/api/drillingRegistry'
import {ElMessage,ElMessageBox} from 'element-plus'
const emit=defineEmits(['changed'])
const open=ref(false),loading=ref(false),error=ref(''),diagnostics=ref([]),datasets=ref([]),expanded=ref([]),cache=ref({})
const editOpen=ref(false),editRowForm=ref(null),savingRow=ref(false)
let wellGroupId,sourceId,serial=0
const format=(value,key,unit,row)=>unit==='多种单位（按行查看）'?`${value} ${row?._units?.[key]||'未声明'}`:value==null?'—':({GRID_NORTH:'网格北',TRUE_NORTH:'真北',MAGNETIC_NORTH:'磁北',ACTIVE:'启用',DRAFT:'草稿',FORBIDDEN:'禁用',ABSOLUTE:'绝对坐标',RELATIVE:'相对井口位移',RECTANGLE:'矩形靶窗',CIRCLE:'圆形靶窗',SPHERE:'球形靶体',BOX:'盒体靶'}[value]|| (typeof value==='object'?JSON.stringify(value):String(value)))
async function show(field,source){
  wellGroupId=field;sourceId=source;const request=++serial;open.value=true;loading.value=true;error.value='';diagnostics.value=[];datasets.value=[];expanded.value=[];cache.value={}
  try{const result=await cleanedSourceData(field,source);if(request!==serial)return;diagnostics.value=result.diagnostics||[];datasets.value=result.datasets;expanded.value=result.selected?[result.selected]:[];if(result.selected)cache.value[result.selected]={...result,loading:false}}
  catch(e){if(request===serial)error.value=e.response?.data?.msg||e.message||'读取解析数据失败'}finally{if(request===serial)loading.value=false}
}
async function load(key){
  const request=serial,state=cache.value[key]||{pageNum:1,pageSize:20};cache.value[key]={...state,loading:true}
  try{const result=await cleanedSourceData(wellGroupId,sourceId,{dataset:key,pageNum:state.pageNum,pageSize:state.pageSize});if(request===serial)cache.value[key]={...result,loading:false}}
  catch(e){if(request===serial){cache.value[key].loading=false;error.value=e.response?.data?.msg||e.message||'读取解析数据失败'}}
}
function sizeChanged(key){cache.value[key].pageNum=1;load(key)}
function editRow(dataset,row,overrideColumns=null){
  const baseDataset=dataset.startsWith('components:')?'bha_runs':dataset,state=cache.value[baseDataset];if(!state?.editable)return
  const fields=(overrideColumns||state.columns||[]).filter(column=>column.key&&!column.key.startsWith('_')&&row[column.key]!=null&&['string','number','boolean'].includes(typeof row[column.key])).map(column=>({key:column.key,label:column.label||column.name||column.key,type:typeof row[column.key],multiline:typeof row[column.key]==='string'&&row[column.key].length>120,value:String(row[column.key])}))
  if(dataset==='targets'&&!fields.some(field=>field.key==='name'))fields.unshift({key:'name',label:'名称',type:'string',value:String(row.name||'')})
  editRowForm.value={dataset,rowIndex:Number(row._source_index),original:row,fields};editOpen.value=true
}
function castField(field){if(field.value==='')return null;if(field.type==='number'){const value=Number(field.value);if(!Number.isFinite(value))throw Error(`${field.label} 必须为有效数值`);return value}if(field.type==='boolean')return ['true','1','是'].includes(field.value.toLowerCase());return field.value}
async function saveRow(){const form=editRowForm.value;if(!form)return;savingRow.value=true;try{const fields={};for(const field of form.fields)fields[field.key]=castField(field);await updateParsedRow(wellGroupId,sourceId,form.dataset,form.rowIndex,fields);editOpen.value=false;ElMessage.success('解析数据已修改');emit('changed');await load(form.dataset.startsWith('components:')?'bha_runs':form.dataset)}catch(e){error.value=e.response?.data?.msg||e.message||'修改失败'}finally{savingRow.value=false}}
async function deleteRow(dataset,row){try{await ElMessageBox.confirm('删除后仅从本次解析缓存中移除此行，原始文件不会改变。','删除解析数据',{type:'warning',confirmButtonText:'删除',cancelButtonText:'取消'});await deleteParsedRow(wellGroupId,sourceId,dataset,Number(row._source_index));ElMessage.success('解析数据已删除');emit('changed');await load(dataset.startsWith('components:')?'bha_runs':dataset)}catch(e){if(e!=='cancel'&&e!=='close')error.value=e.response?.data?.msg||e.message||'删除失败'}}
function openChanged(keys){for(const key of keys)if(!cache.value[key])load(key)}
defineExpose({show})
</script>
<style scoped>
.parsed-business-data{min-height:150px;min-width:0}.dataset-content{min-width:0;max-width:100%;overflow-x:auto}.dataset-table{width:100%}.unit-definitions{margin-bottom:12px}.unit-definitions summary{cursor:pointer;margin-bottom:8px}.dataset-content .el-pagination{margin-top:14px;flex-wrap:wrap;gap:8px;justify-content:flex-end}.parsed-business-data :deep(.el-collapse-item__header){height:auto;min-height:44px;line-height:1.6;padding:10px 0;overflow-wrap:anywhere}
.edit-row-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 16px}.edit-row-form :deep(.el-form-item){min-width:0}
</style>
