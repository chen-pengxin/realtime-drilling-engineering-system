<template>
  <CenterList ref="list" title="告警记录" module="alerts" :types="types" :severities="options(['YELLOW','ORANGE','RED'])" :statuses="[{value:'OPEN',label:'未确认'},{value:'ACKNOWLEDGED',label:'已确认'}]" status-label="通知状态" :action-width="260">
    <template #toolbar="{selected,wellGroupId,reload}">
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:alerts:ack']" type="primary" plain icon="Check" :disabled="!selected.length||busy" @click="act(wellGroupId,'ack',selected,reload)">批量确认</el-button></el-col>
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:alerts:resolve']" type="success" plain icon="CircleCheck" :disabled="!selected.length||busy" @click="act(wellGroupId,'resolve',selected,reload)">批量解除</el-button></el-col>
    </template>
    <el-table-column prop="title" label="告警内容" min-width="250" show-overflow-tooltip />
    <el-table-column prop="wellbore_name" label="井眼名" min-width="120" />
    <el-table-column prop="record_type" label="报警类型" min-width="140"><template #default="{row}">{{ alarmTypes[row.record_type]||row.record_type }}</template></el-table-column>
    <el-table-column prop="severity" label="等级" width="90" sortable="custom"><template #default="{row}"><el-tag :type="statusType(row.severity)">{{ label(row.severity) }}</el-tag></template></el-table-column>
    <el-table-column label="触发内容" min-width="220"><template #default="{row}">{{[row.popup_requested?'报警弹窗':null,row.sound_requested?'声音提醒':null,row.replanning_job_id?'触发自动再规划':null].filter(Boolean).join('、')||'仅记录'}}</template></el-table-column>
    <el-table-column prop="data_source" label="数据来源" min-width="220" show-overflow-tooltip><template #default="{row}">{{row.data_source||'历史记录未保存来源说明'}}</template></el-table-column>
    <el-table-column label="实际触发条件信息" min-width="360" show-overflow-tooltip><template #default="{row}">{{triggerConditions(row.rule_snapshot_json)}}</template></el-table-column>
    <el-table-column prop="status" label="通知状态" width="110" sortable="custom"><template #default="{row}">{{ label(row.status) }}</template></el-table-column>
    <el-table-column label="自动化处理内容">
      <el-table-column label="处理状态" width="110"><template #default="{row}">{{({PENDING:'待处理',PROCESSING:'正在处理',DONE:'已处理'})[row.processing_state]||'待处理'}}</template></el-table-column>
      <el-table-column label="处理结果" width="125"><template #default="{row}"><el-button v-if="row.processing_state==='PROCESSING'" size="small" disabled>等待</el-button><el-button v-else-if="user.allowedModules.includes('replanning')" size="small" type="primary" link @click="replan(row,row.well_group_id)">{{row.processing_state==='DONE'?'去查看':'去处理'}}</el-button></template></el-table-column>
      <el-table-column label="解决完成时间" min-width="174"><template #default="{row}">{{formatTime(row.processing_finished_at)}}</template></el-table-column>
    </el-table-column>
    <template #actions="{row,wellGroupId,reload}">
      <el-button link type="primary" @click="detail=row">详情</el-button>
      <el-button v-if="row.status==='OPEN'" v-hasPermi="['drilling:alerts:ack']" link type="primary" :disabled="busy" @click="act(wellGroupId,'ack',[row],reload)">确认</el-button>
      <el-button v-if="row.alarm_status!=='RESOLVED'" v-hasPermi="['drilling:alerts:resolve']" link type="success" :disabled="busy" @click="act(wellGroupId,'resolve',[row],reload)">解除告警</el-button>

    </template>
  </CenterList>
  <ResizableDialog :model-value="!!detail" title="告警详情" width="800px" class="drilling-dialog" @close="detail=null"><RecordDetails v-if="detail" :value="detail" /><template #footer><el-button @click="detail=null">关闭</el-button></template></ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {useDrillingContext} from '../../composables/useDrillingContext'
import {useRouter} from 'vue-router'
import {ElMessage,ElMessageBox} from 'element-plus'
import useUserStore from '@/store/modules/user'
import {centerAction} from '@/api/drillingCenters'
import CenterList from '../shared/CenterList.vue'
import RecordDetails from '../shared/RecordDetails.vue'
import {triggerConditions} from '@/utils/incidentConditions'
import {label,options,statusType,formatTime} from '../shared/labels'
const list=ref(),detail=ref(null),busy=ref(false),router=useRouter(),user=useUserStore()
const alarmTypes={PREDICTED_COLLISION:'预测轨迹防碰提示',ACTUAL_COLLISION:'实钻轨迹防碰提示',DEVIATION_REPLANNING:'偏离再规划提示'}
const types=Object.entries(alarmTypes).map(([value,label])=>({value,label}))
async function act(wellGroupId,action,rows,reload){try{await ElMessageBox.confirm(`确认${action==='ack'?'确认':'解除'}所选 ${rows.length} 条告警？`,'操作确认',{type:'warning'});busy.value=true;await centerAction('alerts',wellGroupId,action,{ids:rows.map(x=>x.record_key)});ElMessage.success('操作成功');await reload()}catch(e){if(!['cancel','close'].includes(e))console.error(e)}finally{busy.value=false}}
const context=useDrillingContext()
async function replan(row,wellGroupId){
 if(row.processing_state==='PROCESSING')return
 if(Number(context.wellGroupId.value)!==Number(wellGroupId))await context.selectWellGroup(Number(wellGroupId))
 context.selectedWellboreId.value=Number(row.reference_wellbore_id)
 await router.push({path:'/drilling/tasks/replanning',query:{wellGroupId,wellId:row.well_id,wellboreId:row.reference_wellbore_id,alarmId:row.record_id,planRecordKey:row.processing_record_key||undefined,view:row.processing_state==='DONE'?'solutions':'input'}})
}
function refreshNotifications(event){if(Number(event.detail?.wellGroupId)===Number(context.wellGroupId.value))list.value?.load()}
function refreshProcessing(event){if(event.detail?.resultsChanged)refreshNotifications(event)}
onMounted(()=>{window.addEventListener('drilling-notifications-read',refreshNotifications);window.addEventListener('drilling-automation-updated',refreshProcessing)})
onBeforeUnmount(()=>{window.removeEventListener('drilling-notifications-read',refreshNotifications);window.removeEventListener('drilling-automation-updated',refreshProcessing)})
</script>
