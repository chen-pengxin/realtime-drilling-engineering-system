<template>
  <section class="custom-training-source" v-loading="loading">
    <el-alert v-if="error" :title="error" type="error" :closable="false" class="pose-error"/>

    <div class="training-source-fields">
      <el-form-item v-if="wellGroupName" label="所属井组"><el-input :model-value="wellGroupName" readonly /></el-form-item>
      <div class="training-source-grid">
        <el-form-item label="启用此井组训练数据源"><el-switch v-model="form.enabled"/></el-form-item>
        <el-form-item label="实测数据来源井眼"><WellboreSelect v-model="form.wellboreId" :rows="bores" @change="form.wellId=bores.find(b=>Number(b.wellbore_id)===Number($event))?.well_id" /></el-form-item>
        <el-form-item label="增量更新适配器"><el-select v-model="form.templateId" placeholder="支持继续训练的模型脚本"><el-option v-for="item in templates" :key="item.template_id" :value="item.template_id" :label="item.template_name"/></el-select></el-form-item>
        <el-form-item label="实测窗口长度（点）"><el-input-number v-model="form.windowSize" :min="2" :max="10000" :precision="0"/></el-form-item>
        <el-form-item label="每次更新轮数（Epoch）"><el-input-number v-model="form.epochs" :min="1" :max="1000" :precision="0"/></el-form-item>
        <el-form-item label="学习率"><el-input-number v-model="form.learningRate" :min="0.00000001" :max="1" :step="0.00001" :precision="8"/></el-form-item>
        <el-form-item label="批大小（Batch size）"><el-input-number v-model="form.batchSize" :min="1" :max="4096" :precision="0"/></el-form-item>
        <el-form-item label="验证集比例"><el-input-number v-model="form.validationRatio" :min="0" :max="0.5" :step="0.05" :precision="2"/></el-form-item>
        <el-form-item label="历史样本回放比例"><el-input-number v-model="form.replayRatio" :min="0" :max="0.9" :step="0.05" :precision="2"/></el-form-item>
        <el-form-item label="验证集损失上限"><el-input-number v-model="form.maximumValidationLoss" :min="0" :max="1e12" :step="0.1"/></el-form-item><el-form-item label="相对原模型允许退化倍数"><el-input-number v-model="form.maximumRegressionRatio" :min="1" :max="10" :step="0.01"/></el-form-item><el-form-item label="更新设备"><el-select v-model="form.device"><el-option label="自动选择" value="auto"/><el-option label="CPU" value="cpu"/><el-option label="GPU 0" value="cuda:0"/></el-select></el-form-item>
      </div>
      <p class="pose-muted">实测窗口长度控制每次训练用点数。训练按上方的全局触发条件调度。</p>
    </div>
    <el-button type="primary" :loading="saving" :disabled="loading||!ready" @click="save">保存训练数据源</el-button>
  </section>
</template>
<script setup>
import WellboreSelect from '@/views/drilling/layout/WellboreSelect.vue'
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getIncrementalLearning, saveIncrementalLearning } from './api'
import { listWellbores } from '@/api/drillingRegistry'
const props=defineProps({wellGroupId:[Number,String],wellGroupName:String,templates:Array})
const loading=ref(false),ready=ref(false),saving=ref(false),error=ref(''),bores=ref([])
const form=reactive({})
watch(()=>props.wellGroupId,async (field,_,onCleanup)=>{
  ready.value=false;error.value='';bores.value=[]
  if(!field)return
  let canceled=false
  onCleanup(()=>{canceled=true})
  loading.value=true
  try{
    const [result,rows]=await Promise.all([getIncrementalLearning(field),listWellbores(field)])
    if(canceled)return
    Object.assign(form,result.sourcePolicy||result.policy||{})
    bores.value=rows
    if(!form.wellboreId){const matches=rows.filter(b=>Number(b.well_id)===Number(form.wellId));if(matches.length===1)form.wellboreId=matches[0].wellbore_id}
    ready.value=true
  }catch(e){if(!canceled)error.value=e.message||'训练数据源读取失败'}
  finally{if(!canceled)loading.value=false}
},{immediate:true})
async function save(){
  if(form.enabled&&(!form.wellboreId||!form.templateId)){error.value='请选择实测数据来源井眼与增量更新适配器';return}
  const field=props.wellGroupId
  saving.value=true;error.value=''
  try{await saveIncrementalLearning(field,{...form});ElMessage.success('训练数据源已保存')}
  catch(e){if(field===props.wellGroupId)error.value=e.message||'训练数据源保存失败'}
  finally{saving.value=false}
}
</script>
<style scoped>
.training-source-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 16px}.training-source-grid :deep(.el-select),.training-source-grid :deep(.el-input-number){width:100%}.custom-training-source{padding:10px 0}
</style>
