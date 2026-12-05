<template>
  <section class="drilling-page-frame" :class="embedded?'drilling-embedded':'app-container'">
    <h1 class="sr-only">{{ title }}</h1>
    <el-form v-if="showField&&!embedded&&(!basicOnly||showBasicField)" inline class="drilling-field-search">
      <template v-if="usesWellbore">
        <el-form-item label="井眼状态"><el-select :model-value="wellboreStatus" placeholder="请选择" clearable style="width:150px" @update:model-value="changeStatus"><el-option v-for="state in wellboreStates" :key="state.value" :value="state.value" :label="state.label" /></el-select></el-form-item>
        <el-form-item label="井眼" class="engineering-wellbore"><WellboreSelect :model-value="selectedWellboreId" :rows="selectableBores" :disabled="!wellboreStatus || catalogLoading" @change="chooseWellbore" /></el-form-item>
      </template>
      <el-form-item v-else label="工程井场"><el-cascader v-model="fieldPath" :options="fieldOptions" filterable :props="{emitPath:true}" placeholder="区块 / 井场" style="width:320px" /></el-form-item>
    </el-form>
    <!-- Engineering pages expose the block/field/well/wellbore hierarchy. -->
    <el-alert v-if="catalogError" :title="catalogError" type="warning" :closable="false" />
    <main class="drilling-content"><el-empty v-if="usesWellbore&&!embedded&&!selectedWellboreId" :description="wellboreStatus&&!catalogLoading&&!selectableBores.length?'当前状态下没有可选井眼':'请选择井眼状态和井眼'" /><slot v-else /></main>
  </section>
</template>
<script setup>
import { computed, inject, onMounted, onActivated, ref } from 'vue'
import { catalogTree } from '@/api/engineeringLibrary'
import { catalogWellbores, selectionStatus, wellboreStates } from '@/utils/engineeringSelection'
import WellboreSelect from './WellboreSelect.vue'
import { useRoute } from 'vue-router'
import { moduleForPath } from '@/security/access'
import { useDrillingContext } from '../composables/useDrillingContext'
import './drilling.css'
const props=defineProps({title:{type:String,required:true},showField:{type:Boolean,default:true},basicContext:{type:Boolean,default:false},showBasicField:{type:Boolean,default:false}})
const embedded=inject('drillingEmbedded',false)
const route=useRoute()
const basicOnly=computed(()=>props.basicContext||['alerts','versions','history','reports','connectors'].includes(moduleForPath(route.path,route.query)))
const {fields,fieldId,selectedWellboreId,wellboreStatus,currentConfig,loadFields,loadFieldContext,selectField}=useDrillingContext()
const usesWellbore=computed(()=>['realtime','anticollision','replanning','prediction'].includes(moduleForPath(route.path,route.query)))
const catalogRows=ref([]),catalogLoading=ref(false),catalogError=ref('')
let catalogRequest=null,initialized=false
const selectableBores=computed(()=>wellboreStatus.value?catalogRows.value.filter(row=>selectionStatus(row)===wellboreStatus.value):[])
async function reloadCatalog(){
  if(catalogRequest)return catalogRequest
  catalogLoading.value=true
  catalogRequest=(async()=>{
    try{
      catalogRows.value=catalogWellbores(await catalogTree()||[]);catalogError.value=''
      const selected=catalogRows.value.find(row=>Number(row.wellbore_id)===Number(selectedWellboreId.value))
      if(selected)wellboreStatus.value=selectionStatus(selected)
      else if(selectedWellboreId.value)selectedWellboreId.value=null
    }catch{catalogError.value='井眼目录读取失败，请刷新页面重试'}
    finally{catalogLoading.value=false;catalogRequest=null}
  })()
  return catalogRequest
}
function changeStatus(value){wellboreStatus.value=value||'';selectedWellboreId.value=null}
async function chooseWellbore(id){
  const row=selectableBores.value.find(row=>Number(row.wellbore_id)===Number(id))
  selectedWellboreId.value=row?.wellbore_id||null
  if(row&&Number(row.field_id)!==Number(fieldId.value)){
    try{await selectField(Number(row.field_id),{preserveWellbore:true})}catch{catalogError.value='井眼工程配置读取失败，请重新选择井眼'}
  }
}
const fieldOptions=computed(()=>{
  const blocks=new Map()
  for(const f of fields.value){
    const id=String(f.block_id)
    if(!blocks.has(id))blocks.set(id,{value:id,label:f.block_name||'未注明区块',children:[]})
    blocks.get(id).children.push({value:Number(f.field_id),label:f.field_name})
  }
  return [...blocks.values()]
})
const fieldPath=computed({get(){const f=fields.value.find(f=>Number(f.field_id)===Number(fieldId.value));return f?[String(f.block_id),Number(f.field_id)]:[]},set(value){if(value?.length===2)selectField(Number(value[1])).catch(()=>{})}})
onMounted(async()=>{
  if(!props.showField||embedded)return
  if(usesWellbore.value){
    await reloadCatalog()
    const linked=catalogRows.value.find(row=>Number(row.wellbore_id)===Number(route.query.wellboreId))
    if(linked){wellboreStatus.value=selectionStatus(linked);await chooseWellbore(linked.wellbore_id)}
  }
  if(basicOnly.value||!fields.value.length)await loadFields({basicOnly:basicOnly.value})
  if(route.query.fieldId&&fields.value.some(field=>Number(field.field_id)===Number(route.query.fieldId))&&Number(fieldId.value)!==Number(route.query.fieldId))await selectField(Number(route.query.fieldId))
  else if(fieldId.value&&Number(currentConfig.value?.field_id)!==Number(fieldId.value))await loadFieldContext()
  initialized=true
})
onActivated(()=>{if(initialized&&usesWellbore.value&&!embedded)reloadCatalog()})
</script>
<style scoped>.engineering-wellbore{width:min(580px,100%)}.engineering-wellbore :deep(.el-form-item__content){min-width:0}</style>
