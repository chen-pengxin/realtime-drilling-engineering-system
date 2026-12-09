<template>
  <CenterList ref="list" title="数据异常日志" module="quality" :types="[{value:'CONNECTOR',label:'连接器异常'},{value:'DATA',label:'数据异常'}]" :statuses="options(['ISOLATED','ACKNOWLEDGED','RESOLVED','IGNORED'])" :action-width="160">
    <template #toolbar="{selected,wellGroupId,reload}">
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:quality:check']" plain icon="Refresh" :disabled="!wellGroupId" :loading="checking" @click="check(wellGroupId,reload)">刷新异常检查</el-button></el-col>
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:quality:resolve']" plain icon="Check" :disabled="!selected.length||busy" @click="ack(selected,wellGroupId,reload)">确认已阅</el-button></el-col>
    </template>
    <el-table-column prop="title" label="异常内容" min-width="230" show-overflow-tooltip />
    <el-table-column prop="wellbore_path" label="井眼层级信息" min-width="300" show-overflow-tooltip />
    <el-table-column prop="record_type" label="异常类型" width="120"><template #default="{row}">{{row.record_type==='CONNECTOR'?'连接器异常':'数据异常'}}</template></el-table-column>
    <el-table-column label="异常具体内容" min-width="300" show-overflow-tooltip><template #default="{row}">{{row.data_issue_type?`${dataTypes[row.data_issue_type]}：`:''}}{{row.issue_detail}}</template></el-table-column>
    <el-table-column prop="processing_action" label="异常处理措施" min-width="300" show-overflow-tooltip />
    <el-table-column prop="status" label="状态" width="110" sortable="custom"><template #default="{row}">{{row.status==='ACKNOWLEDGED'?'已阅':label(row.status)}}</template></el-table-column>
    <template #actions="{row,wellGroupId,reload}"><el-button link type="primary" @click="detail=row">详情</el-button><el-button v-if="row.status==='ISOLATED'" v-hasPermi="['drilling:quality:resolve']" link type="primary" :disabled="busy" @click="ack([row],wellGroupId,reload)">确认已阅</el-button></template>
  </CenterList>
  <ResizableDialog :model-value="!!detail" title="数据异常详情" width="850px" @close="detail=null"><RecordDetails v-if="detail" :value="detail" /></ResizableDialog>
</template>
<script setup>
import {ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import ResizableDialog from '@/components/ResizableDialog.vue'
import {centerAction} from '@/api/drillingCenters'
import CenterList from '../shared/CenterList.vue'
import RecordDetails from '../shared/RecordDetails.vue'
import {label,options} from '../shared/labels'
const dataTypes={OUT_OF_ORDER:"乱序",DUPLICATE:"重复",MISSING:"缺项",INVALID:"非法值"}
const list=ref(),detail=ref(null),checking=ref(false),busy=ref(false)
async function check(id,reload){checking.value=true;try{await centerAction('quality',id,'check');await reload()}finally{checking.value=false}}
async function ack(rows,id,reload){try{await ElMessageBox.confirm('确认已阅读所选异常记录？此操作仅更新阅读状态，系统处理措施保持原记录。','确认已阅');busy.value=true;await centerAction('quality',id,'resolve',{ids:rows.map(x=>x.record_key),status:'ACKNOWLEDGED'});await reload();ElMessage.success('已确认阅读')}catch(e){if(!['cancel','close'].includes(e))ElMessage.error(e.message||'操作失败')}finally{busy.value=false}}
</script>
