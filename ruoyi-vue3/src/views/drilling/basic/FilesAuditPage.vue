<template>
  <DrillingPageFrame title="文件与操作记录">
    <el-tabs v-model="activeTab">
      <el-tab-pane v-if="canFiles" label="系统文件" name="files">
        <el-form inline @submit.prevent="load">
          <el-form-item label="文件类别"><el-select v-model="category" style="width:160px"><el-option v-for="item in categories" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item>
          <el-form-item label="文件名称"><el-input v-model="search" clearable placeholder="请输入文件名称" /></el-form-item>
          <el-form-item><el-button type="primary" icon="Search" @click="load">搜索</el-button><el-button icon="Refresh" @click="category='ALL';search='';load()">重置</el-button></el-form-item>
        </el-form>
        <div class="drilling-toolbar"><el-button type="primary" plain icon="Upload" :disabled="!wellGroupId" @click="fileInput?.click()">上传文件</el-button><input ref="fileInput" hidden type="file" @change="upload" /></div>
        <el-table :data="visibleFiles" v-loading="loading">
          <el-table-column label="系统名称" min-width="240" show-overflow-tooltip><template #default="{row}"><el-button link type="primary" @click="detail=row">{{ fileDisplayName(row) }}</el-button></template></el-table-column>
          <el-table-column label="类别" width="100"><template #default="{row}">{{ categoryName(row.file_category) }}</template></el-table-column>
          <el-table-column label="模板" width="80"><template #default="{row}"><el-tag :type="row.is_template==='1'?'success':'info'">{{ row.is_template==='1'?'是':'否' }}</el-tag></template></el-table-column>
          <el-table-column prop="version_no" label="版本" width="80" />
          <el-table-column label="大小" width="110"><template #default="{row}">{{ fileSize(row.file_size) }}</template></el-table-column>
          <el-table-column prop="create_time" label="上传时间" min-width="170" />
          <el-table-column label="操作" width="300" fixed="right"><template #default="{row}"><el-button v-hasPermi="['drilling:file:upload']" link type="primary" @click="editFileDisplayName(wellGroupId,row,load)">修改系统名称</el-button><el-button link type="primary" icon="Download" @click="download(row)">下载</el-button><el-button link type="danger" icon="Delete" @click="remove(row)">归档</el-button></template></el-table-column>
        </el-table>
      </el-tab-pane>
      <el-tab-pane v-if="canFiles" label="文件操作记录" name="audit">
        <div class="drilling-toolbar"><el-button icon="Refresh" @click="loadAudit">刷新</el-button></div>
        <el-table :data="auditRows"><el-table-column type="index" label="序号" width="80" /><el-table-column prop="action" label="动作" width="150" /><el-table-column prop="resource_type" label="资源" width="150" /><el-table-column prop="resource_id" label="资源编号" width="110" /><el-table-column prop="detail_json" label="详情" min-width="260" show-overflow-tooltip /><el-table-column prop="create_time" label="时间" min-width="170" /></el-table>
      </el-tab-pane>
      <el-tab-pane v-if="user.allowedModules.includes('history')" label="任务历史" name="history" lazy><EmbeddedDrilling><TaskHistory /></EmbeddedDrilling></el-tab-pane>
      <el-tab-pane v-if="user.allowedModules.includes('reports')" label="报告归档" name="reports" lazy><EmbeddedDrilling><ReportArchive /></EmbeddedDrilling></el-tab-pane>
    </el-tabs>
    <ResizableDialog :model-value="Boolean(detail)" title="文件详情" width="620px" class="drilling-dialog" @close="detail=null">
      <el-descriptions v-if="detail" :column="1" border><el-descriptions-item label="系统名称">{{ fileDisplayName(detail) }}</el-descriptions-item><el-descriptions-item label="原始文件名">{{ detail.original_name }}</el-descriptions-item><el-descriptions-item label="类别">{{ categoryName(detail.file_category) }}</el-descriptions-item><el-descriptions-item label="大小">{{ fileSize(detail.file_size) }}</el-descriptions-item><el-descriptions-item label="版本">{{ detail.version_no }}</el-descriptions-item><el-descriptions-item label="SHA-256"><span style="overflow-wrap:anywhere">{{ detail.sha256 }}</span></el-descriptions-item><el-descriptions-item label="上传时间">{{ detail.create_time }}</el-descriptions-item></el-descriptions>
      <template #footer><el-button @click="detail=null">关 闭</el-button></template>
    </ResizableDialog>
  </DrillingPageFrame>
</template>

<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {defineAsyncComponent} from 'vue'
import useUserStore from '@/store/modules/user'
import EmbeddedDrilling from '../layout/EmbeddedDrilling.vue'
import {useManagementTabs} from '../composables/useManagementTabs'
const TaskHistory=defineAsyncComponent(()=>import('../centers/history/index.vue'))
const ReportArchive=defineAsyncComponent(()=>import('../centers/reports/index.vue'))
const user=useUserStore(),canFiles=computed(()=>user.allowedModules.includes('files'))
const {active:activeTab}=useManagementTabs([{name:'files',label:'系统文件'},{name:'audit',module:'files',label:'文件操作记录'},{name:'history',label:'任务历史'},{name:'reports',label:'报告归档'}])

import { computed, onMounted, ref, watch } from 'vue'
import { fileDisplayName } from '@/utils/fileNames'
import { editFileDisplayName } from '../composables/fileDisplayName'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deleteWellGroupFile, downloadWellGroupFile, listWellGroupLogs, listWellGroupFiles, uploadWellGroupFile } from '@/api/drillingWellGroup'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import { useDrillingContext } from '../composables/useDrillingContext'
const detail=ref(null)
const search=ref(''), loading=ref(false)
const visibleFiles=computed(()=>files.value.filter(row=>`${fileDisplayName(row)} ${row.original_name||''}`.toLowerCase().includes(search.value.trim().toLowerCase())))
const categoryName=value=>categories.find(item=>item.value===value)?.label||value
const fileSize=value=>Number(value)>=1048576?`${(Number(value)/1048576).toFixed(1)} MB`:Number(value)>=1024?`${(Number(value)/1024).toFixed(1)} KB`:`${Number(value)||0} B`
const { wellGroupId, loadWellGroups }=useDrillingContext();const files=ref([]);const auditRows=ref([]);const category=ref('ALL');const fileInput=ref(null);const categories=[{value:'ALL',label:'全部'},{value:'DATASET',label:'数据集'},{value:'SURVEY',label:'测斜'},{value:'TEMPLATE',label:'模板'},{value:'MODEL',label:'模型'},{value:'REPORT',label:'报告'},{value:'OTHER',label:'其他'}]
async function load(){
  files.value=[]
  if(!wellGroupId.value||!canFiles.value)return
  loading.value=true
  try {
    const query=category.value==='ALL'?{}:{category:category.value}
    const [regular,templates]=await Promise.all([listWellGroupFiles(wellGroupId.value,query),category.value==='ALL'||category.value==='TEMPLATE'?listWellGroupFiles(wellGroupId.value,{...query,templates:true}):Promise.resolve([])])
    files.value=[...new Map([...(regular||[]),...(templates||[])].map(row=>[row.file_id,row])).values()]
  } finally { loading.value=false }
}
async function loadAudit(){if(wellGroupId.value&&canFiles.value)auditRows.value=await listWellGroupLogs(wellGroupId.value)||[]}
async function upload(e){const file=e.target.files?.[0];e.target.value='';if(!file||!wellGroupId.value)return;try{const isTemplate=category.value==='TEMPLATE';if(isTemplate&&!file.name.toLowerCase().endsWith('.py'))throw new Error('训练模板必须是 .py 文件');const form=new FormData();form.append('file',file);form.append('category',category.value==='ALL'?'OTHER':category.value);form.append('template',String(isTemplate));await uploadWellGroupFile(wellGroupId.value,form);await load();ElMessage.success('文件已上传')}catch(err){ElMessage.error(err.message||'上传失败')}}
async function download(row){const blob=await downloadWellGroupFile(wellGroupId.value,row.file_id);const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=row.original_name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
async function remove(row){try{await ElMessageBox.confirm(`确认归档文件“${row.original_name}”吗？`,'归档确认',{type:'warning'});await deleteWellGroupFile(wellGroupId.value,row.file_id);await load();ElMessage.success('文件已归档')}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'归档失败')}}
watch([wellGroupId,category],async()=>{await load();await loadAudit();await Promise.resolve()});onMounted(async()=>{if(!wellGroupId.value)await loadWellGroups();await load();await loadAudit();await Promise.resolve()})
</script>

<style scoped>.panel{padding:16px;border:1px solid var(--el-border-color-light);background:var(--el-bg-color)}.panel-title{display:flex;justify-content:space-between;align-items:center;color:var(--el-text-color-primary);font-weight:600;margin-bottom:14px}.panel-title .el-button{margin-left:8px}.audit{margin-top:14px}.reference-note{margin-bottom:16px}.field-tag{margin:2px 5px 2px 0}.source-note{white-space:normal;line-height:1.5;margin:3px 0}.reference-preview-frame{width:100%;height:min(76vh,820px);border:0;background:#fff}
</style>
