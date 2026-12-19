<template>
  <div class="next-control-panel">
    <el-alert title="下步控制方案为待确认建议，不会下发到钻机。" type="info" :closable="false" />
    <el-form label-position="top" class="control-form">
      <el-divider content-position="left">当前钻头状态</el-divider>
      <div class="form-grid">
        <el-form-item label="当前 MD（m）"><el-input-number v-model="form.current_md" :min="0" :precision="3" /></el-form-item>
        <el-form-item label="控制终点 MD（m）"><el-input-number v-model="form.control_end_md" :min="0.001" :precision="3" /></el-form-item>
        <el-form-item label="实测井斜（°）"><el-input-number v-model="form.measured_inclination_deg" :min="0" :max="180" :precision="2" /></el-form-item>
        <el-form-item label="实测方位（°）"><el-input-number v-model="form.measured_azimuth_deg" :min="0" :max="359.99" :precision="2" /></el-form-item>
      </div>
      <el-divider content-position="left">钻时参数及钻具</el-divider>
      <div class="form-grid">
        <el-form-item label="钻压（kN）"><el-input-number v-model="form.drilling_parameters.weight_on_bit_kn" :min="0" :precision="2" /></el-form-item>
        <el-form-item label="转速（r/min）"><el-input-number v-model="form.drilling_parameters.rotary_speed_rpm" :min="0" :precision="1" /></el-form-item>
        <el-form-item label="排量（L/min）"><el-input-number v-model="form.drilling_parameters.flow_rate_lpm" :min="0" :precision="1" /></el-form-item>
        <el-form-item label="泵压（MPa）"><el-input-number v-model="form.drilling_parameters.pump_pressure_mpa" :min="0" :precision="2" /></el-form-item>
        <el-form-item label="当前导向模式"><el-select v-model="form.drilling_parameters.mode"><el-option label="滑动" value="SLIDE"/><el-option label="复合" value="ROTARY"/></el-select></el-form-item>
        <el-form-item v-if="form.drilling_parameters.mode==='SLIDE'" label="当前工具面角（°）"><el-input-number v-model="form.drilling_parameters.toolface_deg" :min="0" :max="359.99" :precision="1" /></el-form-item>
        <el-form-item label="螺杆规格"><el-input v-model="form.motor.specification" placeholder="填写规格型号" /></el-form-item>
        <el-form-item label="弯角（°）"><el-input-number v-model="form.motor.bend_angle_deg" :min="0" :max="5" :precision="2" /></el-form-item>
        <el-form-item label="地层倾角（°，可选）"><el-input-number v-model="form.formation_dip_deg" :min="0" :max="90" :precision="2" /></el-form-item>
        <el-form-item label="地层倾向（°，可选）"><el-input-number v-model="form.formation_dip_azimuth_deg" :min="0" :max="359.99" :precision="2" /></el-form-item>
      </div>
      <el-divider content-position="left">预测窗口内控制井段</el-divider>
      <el-table :data="form.segments" border size="small">
        <el-table-column label="起始 MD（m）" min-width="150"><template #default="{row}"><el-input-number v-model="row.start_md" :min="0" :precision="3"/></template></el-table-column>
        <el-table-column label="终止 MD（m）" min-width="150"><template #default="{row}"><el-input-number v-model="row.end_md" :min="0" :precision="3"/></template></el-table-column>
        <el-table-column label="钻进方式" min-width="130"><template #default="{row}"><el-select v-model="row.mode"><el-option label="滑动" value="SLIDE"/><el-option label="复合" value="ROTARY"/></el-select></template></el-table-column>
        <el-table-column label="工具面角（°）" min-width="150"><template #default="{row}"><el-input-number v-if="row.mode==='SLIDE'" v-model="row.toolface_deg" :min="0" :max="359.99" :precision="1"/><span v-else>—</span></template></el-table-column>
        <el-table-column label="操作" width="90"><template #default="{ $index }"><el-button link type="danger" @click="form.segments.splice($index,1)">删除</el-button></template></el-table-column>
      </el-table>
      <div class="segment-actions"><el-button @click="addSegment">增加控制井段</el-button><el-button type="primary" :loading="loading" @click="generate">生成下步控制</el-button></div>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="result">
      <el-divider content-position="left">下一步动作</el-divider>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="状态">待工程师确认</el-descriptions-item>
        <el-descriptions-item label="井段">{{ result.next_control.start_md }}–{{ result.next_control.end_md }} m</el-descriptions-item>
        <el-descriptions-item label="钻进方式">{{ result.next_control.mode==='SLIDE'?'滑动':'复合' }}</el-descriptions-item>
        <el-descriptions-item label="工具面角">{{ result.next_control.toolface_deg==null?'—':`${result.next_control.toolface_deg}°` }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="result.schedule" border size="small" style="margin-top:14px"><el-table-column prop="start_md" label="起始 MD（m）"/><el-table-column prop="end_md" label="终止 MD（m）"/><el-table-column label="钻进方式"><template #default="{row}">{{row.mode==='SLIDE'?'滑动':'复合'}}</template></el-table-column><el-table-column label="工具面角（°）"><template #default="{row}">{{row.toolface_deg??'—'}}</template></el-table-column></el-table>
    </template>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import request from '@/utils/request'

const props = defineProps({ currentStation: { type: Object, default: null }, wellboreId: { type: Number, default: null }, surveyVersionId: { type: Number, default: null } })
const loading = ref(false), error = ref(''), result = ref(null)
const form = reactive({ current_md: 0, control_end_md: 9, measured_inclination_deg: 0, measured_azimuth_deg: 0, drilling_parameters: { weight_on_bit_kn: 0, rotary_speed_rpm: 0, flow_rate_lpm: 0, pump_pressure_mpa: 0, mode: 'ROTARY', toolface_deg: null }, motor: { specification: '', bend_angle_deg: 0 }, formation_dip_deg: null, formation_dip_azimuth_deg: null, model_basis: 'ENGINEER_PROPOSED', segments: [{ start_md: 0, end_md: 9, mode: 'ROTARY', toolface_deg: null }] })
watch(() => props.currentStation, value => { if (!value) return; form.current_md = Number(value.md)||0; form.control_end_md = form.current_md + 9; form.measured_inclination_deg=Number(value.inclination)||0; form.measured_azimuth_deg=Number(value.azimuth)||0; form.segments=[{start_md:form.current_md,end_md:form.control_end_md,mode:form.drilling_parameters.mode,toolface_deg:form.drilling_parameters.mode==='SLIDE'?form.drilling_parameters.toolface_deg:null}] }, { immediate:true, deep:true })
watch(() => form.drilling_parameters.mode, mode => { form.drilling_parameters.toolface_deg = mode === 'SLIDE' ? (form.drilling_parameters.toolface_deg ?? 0) : null })
function addSegment(){const last=form.segments.at(-1);form.segments.push({start_md:last?.end_md??form.current_md,end_md:(last?.end_md??form.current_md)+9,mode:'ROTARY',toolface_deg:null});form.control_end_md=form.segments.at(-1).end_md}
async function generate(){error.value='';result.value=null;loading.value=true;try{const body={...JSON.parse(JSON.stringify(form)),wellbore_id:props.wellboreId,source_survey_version_id:props.surveyVersionId};if(body.formation_dip_deg==null&&body.formation_dip_azimuth_deg==null){delete body.formation_dip_deg;delete body.formation_dip_azimuth_deg}result.value=await request({url:`${import.meta.env.VITE_NEXT_CONTROL_API_URL||''}/api/next-control/plan`,method:'post',data:body,timeout:30000})}catch(e){error.value=e.response?.data?.detail||e.message||'下步控制方案生成失败'}finally{loading.value=false}}
</script>

<style scoped>
.next-control-panel{padding:16px;overflow:auto}.control-form{margin-top:16px}.form-grid{display:grid;grid-template-columns:repeat(2,minmax(220px,1fr));gap:0 16px}.form-grid :deep(.el-input-number),.form-grid :deep(.el-select),.form-grid :deep(.el-input){width:100%}.segment-actions{display:flex;gap:10px;margin:12px 0 20px}@media(max-width:720px){.form-grid{grid-template-columns:1fr}}
</style>
