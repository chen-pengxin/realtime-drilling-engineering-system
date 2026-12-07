<template>
  <ResizableDialog v-model="open" title="修订测量参数" width="min(980px, calc(100vw - 24px))" append-to-body :close-on-click-modal="false" :before-close="close">
    <el-form label-width="140px" :disabled="saving">
      <el-row :gutter="20"><el-col :span="12"><el-form-item label="测斜工具" required><el-input v-model="tool.name" maxlength="120" /></el-form-item></el-col><el-col :span="12"><el-form-item label="工具型号 / 代码"><el-input v-model="tool.code" maxlength="120" /></el-form-item></el-col><el-col :span="12"><el-form-item label="仪器编号"><el-input v-model="tool.serial_number" maxlength="120" /></el-form-item></el-col><el-col :span="12"><el-form-item label="标定日期"><el-input v-model="tool.calibration_date" maxlength="120" /></el-form-item></el-col></el-row>
      <el-row :gutter="20"><el-col :span="12"><el-form-item label="子午线收敛角（°）"><el-input-number v-model="bearingReference.meridian_convergence" :min="-180" :max="180" :precision="6" :controls="false" placeholder="未记录" /></el-form-item></el-col><el-col :span="12"><el-form-item label="磁偏角（°）"><el-input-number v-model="bearingReference.magnetic_declination" :min="-180" :max="180" :precision="6" :controls="false" placeholder="未记录" /></el-form-item></el-col></el-row>
      <el-form-item label="轨道不确定性模型" required><el-input :model-value="errorModelName(profile.model_version)" readonly /></el-form-item>
      <el-form-item v-if="['iscwsa','iscwsa_rev0'].includes(profile.model_version)" label="地磁参考日期"><div class="geomagnetic-query"><el-date-picker v-model="referenceDate" type="date" value-format="YYYY-MM-DD" placeholder="选择参考日期" /><el-button :loading="queryingReference" :disabled="!referenceDate" @click="lookupReference">按井位查询地磁参考</el-button></div></el-form-item>
      <ErrorModelSettings v-model="profile.settings" />
      <details v-if="sourceProgram.length || sourceTerms.length" class="source-error-budget"><summary>来源文件中的测量分段与工具误差项</summary>
        <el-table v-if="sourceProgram.length" :data="sourceProgram" border size="small" max-height="220"><el-table-column prop="from_md" label="起始测深（m）" min-width="130"/><el-table-column prop="to_md" label="终止测深（m）" min-width="130"/><el-table-column prop="tool_name" label="测量工具" min-width="240"/></el-table>
        <el-table v-if="sourceTerms.length" :data="sourceTerms" border size="small" max-height="260"><el-table-column prop="term_name" label="误差项" min-width="160"/><el-table-column prop="c_value" label="参数值" min-width="100"/><el-table-column prop="c_units" label="源单位" min-width="100"/><el-table-column prop="c_formula" label="源权重公式" min-width="220"/><el-table-column prop="vector_type" label="误差轴代码" min-width="110"/><el-table-column prop="tie_type" label="相关性代码" min-width="110"/><el-table-column prop="survey_tool_id" label="工具标识" min-width="120"/></el-table>
      </details>
      <UncertaintyResult v-if="open && version" :key="version" :well-group-id="wellGroupId" :version-id="version" :settings="profile.settings"/>
      <el-form-item label="修订原因" required><el-input v-model="note" type="textarea" maxlength="500" show-word-limit /></el-form-item>
      <el-form-item label="启用新版本"><el-switch v-model="activate" /></el-form-item>
      <el-checkbox v-model="checked">已核对本版本全井段的测斜工具及误差参数</el-checkbox>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" style="margin-top:12px" />
    <template #footer><el-button :disabled="saving" @click="open=false">取消</el-button><el-button type="primary" :disabled="!checked" :loading="saving" @click="save">保存为新版本</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {registry,engineCatalog} from '@/api/drillingRegistry'
import {errorModelName} from '@/utils/engineeringErrorModels'
import ErrorModelSettings from '../../layout/ErrorModelSettings.vue'
import UncertaintyResult from './UncertaintyResult.vue'
import {withGeomagneticReference} from '@/utils/geomagneticReference'
const props=defineProps({wellGroupId:Number,currentVersionId:Number}),emit=defineEmits(['saved'])
const open=ref(false),saving=ref(false),checked=ref(false),note=ref(''),error=ref(''),activate=ref(true),tool=ref({}),profile=ref({settings:{}}),catalog=ref({models:[]})
const bearingReference=ref({})
const referenceDate=ref(null),queryingReference=ref(false)
const sourceProgram=ref([]),sourceTerms=ref([])
let version
const copy=value=>JSON.parse(JSON.stringify(value))
async function show(detail){version=detail.survey_version_id;bearingReference.value={meridian_convergence:detail.reference?.meridian_convergence??null,magnetic_declination:detail.reference?.magnetic_declination??null};tool.value=copy(detail.reference?.survey_tool||{});sourceProgram.value=copy(detail.reference?.survey_tool_program||[]);sourceTerms.value=copy(detail.reference?.source_tool_error_terms||[]);const effective=detail.effective_uncertainty;profile.value={model_version:effective.model_version,settings:copy(effective.settings),parameter_source:'MANUAL'};const date=detail.reference?.magnetic_sample_date||detail.reference?.survey_date||'';referenceDate.value=/^\d{4}-\d{2}-\d{2}$/.test(date)?date:/^\d{2}\.\d{2}\.\d{4}$/.test(date)?date.split('.').reverse().join('-'):null;note.value='';error.value='';activate.value=true;checked.value=false;open.value=true;try{catalog.value=await engineCatalog()}catch(e){error.value=e.message}}
async function lookupReference(){queryingReference.value=true;error.value='';try{const result=await registry(props.wellGroupId,`/versions/${version}/geomagnetic-reference`,'post',{date:referenceDate.value});profile.value={...profile.value,settings:withGeomagneticReference(profile.value.settings,result),parameter_source:'MANUAL'};tool.value={...tool.value,geomagnetic_reference:result};ElMessage.success('地磁参考已填入当前误差参数，请核对后保存')}catch(e){error.value=e.message}finally{queryingReference.value=false}}
function selectModel(name){const model=catalog.value.models.find(m=>m.name===name);if(model)profile.value={model_version:name,settings:copy(model.settings),parameter_source:'MANUAL'}}
watch([tool,profile,bearingReference],()=>checked.value=false,{deep:true})
function close(done){if(!saving.value)done()}
async function save(){if(!checked.value||!tool.value.name?.trim()||!note.value.trim()){error.value='请填写工具名称、修订原因并确认参数';return}const field=props.wellGroupId,original=version;saving.value=true;error.value='';try{const result=await registry(field,`/versions/${original}/measurement-parameters`,'post',{reference:bearingReference.value,surveyTool:tool.value,uncertainty:{...profile.value,confirmed:true},note:note.value,activate:activate.value,expectedCurrentVersionId:props.currentVersionId});open.value=false;ElMessage.success(result.duplicate?'参数未变化':'测量参数已保存为新版本');window.dispatchEvent(new CustomEvent('drilling-survey-version-changed',{detail:{wellGroupId:field}}));emit('saved',result)}catch(e){error.value=e.message}finally{saving.value=false}}
defineExpose({show})
</script>
<style scoped>.geomagnetic-query{display:flex;flex-wrap:wrap;gap:8px;align-items:center;width:100%}.geomagnetic-query :deep(.el-date-editor){max-width:190px}</style>
