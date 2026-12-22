<template>
  <ResizableDialog v-model="open" title="井眼统一轨道误差参数" width="min(980px, calc(100vw - 24px))" append-to-body :close-on-click-modal="false" :before-close="close">
    <el-alert title="此误差参数统一用于该井眼的实钻轨迹和设计轨迹；测斜工具及来源记录仍保留在各轨迹版本中。" type="info" :closable="false" />
    <el-form label-width="150px" :disabled="saving || loading" style="margin-top:16px">
      <el-form-item label="参数来源"><el-radio-group v-model="inherit" @change="sourceChanged"><el-radio value="inherited">继承工程默认</el-radio><el-radio value="wellbore">井眼单独配置</el-radio></el-radio-group></el-form-item>
      <el-form-item label="不确定性模型类别"><el-select v-model="category" :disabled="inherit==='inherited'"><el-option label="标准" value="standard"/><el-option label="简化" value="simplified"/></el-select></el-form-item>
      <el-form-item label="轨道不确定性模型" required><el-select :model-value="profile.model_version" :disabled="inherit==='inherited'" @change="changeModel"><el-option v-for="entry in candidates" :key="entry.name" :label="errorModelName(entry.name)" :value="entry.name" /></el-select></el-form-item>
      <fieldset class="model-fields" :disabled="inherit==='inherited'" :inert="inherit==='inherited'"><ErrorModelSettings v-model="profile.settings" :disabled="inherit==='inherited'" /></fieldset>
      <UncertaintyResult v-if="open && versionId" :key="versionId" :well-group-id="wellGroupId" :version-id="versionId" :settings="profile.settings" :model-version="profile.model_version" />
      <el-form-item label="修订原因" required><el-input v-model="note" type="textarea" maxlength="500" show-word-limit /></el-form-item>
      <el-checkbox v-model="checked">已核对并确认该井眼统一误差参数</el-checkbox>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" style="margin-top:12px" />
    <template #footer><el-button :disabled="saving" @click="open=false">取消</el-button><el-button type="primary" :disabled="!checked || loading || (inherit==='wellbore' && !profile.model_version)" :loading="saving" @click="save">保存井眼统一参数</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {computed,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {engineCatalog,registry} from '@/api/drillingRegistry'
import {errorModelName,modelCategory} from '@/utils/engineeringErrorModels'
import ErrorModelSettings from '../../layout/ErrorModelSettings.vue'
import UncertaintyResult from './UncertaintyResult.vue'

const props=defineProps({wellGroupId:Number}),emit=defineEmits(['saved'])
const open=ref(false),saving=ref(false),loading=ref(false),checked=ref(false),note=ref(''),error=ref(''),profile=ref({settings:{}})
import {useDrillingContext} from '../../composables/useDrillingContext'
const {configForm}=useDrillingContext()
const inherit=ref('inherited'),models=ref([]),engineeringDefault=ref(null)
const inherited=()=>copy(engineeringDefault.value||{model_version:configForm.algorithmDefaults.errorModel.modelVersion,settings:configForm.algorithmDefaults.errorModel.settings})
const category=computed({get:()=>modelCategory(profile.value.model_version),set:value=>{const first=models.value.find(model=>modelCategory(model.name)===value);if(first)changeModel(first.name)}})
const candidates=computed(()=>{
  const choices=models.value.filter(model=>modelCategory(model.name)===category.value)
  return profile.value.model_version&&!choices.some(model=>model.name===profile.value.model_version)?[...choices,{name:profile.value.model_version}]:choices
})
function changeModel(name){const model=models.value.find(item=>item.name===name);if(model&&name!==profile.value.model_version)profile.value={model_version:name,settings:copy(model.settings)}}
function sourceChanged(){checked.value=false;if(inherit.value==='inherited')profile.value=inherited()}
let wellboreId=null,versionId=ref(null),requestSerial=0
const copy=value=>JSON.parse(JSON.stringify(value??{}))
async function show(bore,previewVersionId=null){
  const serial=++requestSerial;wellboreId=bore;versionId.value=previewVersionId;profile.value={settings:{}};open.value=true;loading.value=true;checked.value=false;note.value='';error.value=''
  try{const [response,catalog]=await Promise.all([registry(props.wellGroupId,`/wellbores/${bore}/trajectory-uncertainty`),engineCatalog()]);if(serial!==requestSerial)return;models.value=catalog.models||[];engineeringDefault.value=response.engineering_default||(response.configured?null:response.uncertainty);inherit.value=response.configured?'wellbore':'inherited';profile.value=copy(response.uncertainty)}
  catch(e){if(serial===requestSerial)error.value=e.message||'井眼误差参数读取失败'}finally{if(serial===requestSerial)loading.value=false}
}
watch(profile,()=>checked.value=false,{deep:true})
function close(done){if(!saving.value)done()}
async function save(){
  if(!checked.value||!note.value.trim()){error.value='请填写修订原因并确认误差参数';return}
  saving.value=true;error.value=''
  try{
    const result=await registry(props.wellGroupId,`/wellbores/${wellboreId}/trajectory-uncertainty`,'put',{uncertainty:{...profile.value,confirmed:true},inherit_engineering_default:inherit.value==='inherited',note:note.value.trim()})
    profile.value=copy(result.uncertainty);open.value=false;ElMessage.success(result.duplicate?'井眼统一参数未变化':'井眼统一误差参数已保存');emit('saved',result)
  }catch(e){error.value=e.message||'井眼误差参数保存失败'}finally{saving.value=false}
}
defineExpose({show})
</script>
<style scoped>.el-alert{margin-bottom:12px}.model-fields{border:0;margin:0;padding:0;min-width:0}</style>
