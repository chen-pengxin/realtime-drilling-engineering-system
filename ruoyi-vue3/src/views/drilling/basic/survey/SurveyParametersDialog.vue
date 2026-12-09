<template>
  <ResizableDialog v-model="open" title="井眼统一轨道误差参数" width="min(980px, calc(100vw - 24px))" append-to-body :close-on-click-modal="false" :before-close="close">
    <el-alert title="此误差参数统一用于该井眼的实钻轨迹和设计轨迹；测斜工具及来源记录仍保留在各轨迹版本中。" type="info" :closable="false" />
    <el-form label-width="150px" :disabled="saving" style="margin-top:16px">
      <el-form-item label="轨道不确定性模型" required><el-input :model-value="errorModelName(profile.model_version)" readonly /></el-form-item>
      <ErrorModelSettings v-model="profile.settings" />
      <UncertaintyResult v-if="open && versionId" :key="versionId" :well-group-id="wellGroupId" :version-id="versionId" :settings="profile.settings" />
      <el-form-item label="修订原因" required><el-input v-model="note" type="textarea" maxlength="500" show-word-limit /></el-form-item>
      <el-checkbox v-model="checked">已核对并确认该井眼统一误差参数</el-checkbox>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" style="margin-top:12px" />
    <template #footer><el-button :disabled="saving" @click="open=false">取消</el-button><el-button type="primary" :disabled="!checked" :loading="saving" @click="save">保存井眼统一参数</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {registry} from '@/api/drillingRegistry'
import {errorModelName} from '@/utils/engineeringErrorModels'
import ErrorModelSettings from '../../layout/ErrorModelSettings.vue'
import UncertaintyResult from './UncertaintyResult.vue'

const props=defineProps({wellGroupId:Number}),emit=defineEmits(['saved'])
const open=ref(false),saving=ref(false),loading=ref(false),checked=ref(false),note=ref(''),error=ref(''),profile=ref({settings:{}})
let wellboreId=null,versionId=ref(null)
const copy=value=>JSON.parse(JSON.stringify(value??{}))
async function show(bore,previewVersionId=null){
  wellboreId=bore;versionId.value=previewVersionId;open.value=true;loading.value=true;checked.value=false;note.value='';error.value=''
  try{const response=await registry(props.wellGroupId,`/wellbores/${bore}/trajectory-uncertainty`);profile.value=copy(response.uncertainty)}
  catch(e){error.value=e.message||'井眼误差参数读取失败'}finally{loading.value=false}
}
watch(profile,()=>checked.value=false,{deep:true})
function close(done){if(!saving.value)done()}
async function save(){
  if(!checked.value||!note.value.trim()){error.value='请填写修订原因并确认误差参数';return}
  saving.value=true;error.value=''
  try{
    const result=await registry(props.wellGroupId,`/wellbores/${wellboreId}/trajectory-uncertainty`,'put',{uncertainty:{...profile.value,confirmed:true},note:note.value.trim()})
    profile.value=copy(result.uncertainty);open.value=false;ElMessage.success(result.duplicate?'井眼统一参数未变化':'井眼统一误差参数已保存');emit('saved',result)
  }catch(e){error.value=e.message||'井眼误差参数保存失败'}finally{saving.value=false}
}
defineExpose({show})
</script>
<style scoped>.el-alert{margin-bottom:12px}</style>
