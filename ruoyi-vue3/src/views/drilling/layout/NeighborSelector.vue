<template>
  <div class="neighbor-picker">
    <div class="neighbor-summary"><span>已选 {{selectedRows.length}} / {{selectableRows.length}}</span><span>搜索范围 {{modelValue[0]?.manual_search_radius_m??3000}} m</span></div>
    <div class="drilling-toolbar"><el-button link type="primary" :disabled="saving||!selectableRows.length" @click="all(true)">全选</el-button><el-button link :disabled="saving||!selectedRows.length" @click="all(false)">清空</el-button><el-button link :disabled="saving||!candidateRows.length" @click="automatic">恢复自动选择</el-button><el-button v-hasPermi="['drilling:well:add']" link type="primary" :disabled="saving||!wellGroupId||hasChanges" @click="showReferences">引用已有邻井</el-button></div>
    <el-tree v-if="treeData.length" ref="treeRef" :data="treeData" node-key="id" show-checkbox :default-checked-keys="selectedKeys" :default-expanded-keys="expandedKeys" @node-expand="data=>expandedKeys=[...new Set([...expandedKeys,data.id])]" @node-collapse="data=>expandedKeys=expandedKeys.filter(id=>id!==data.id)" :props="treeProps" empty-text="当前范围没有可参与评价的邻井" @check="checkChange">
      <template #default="{data}"><span class="tree-label">{{data.label}}</span><span v-if="data.row" class="tree-meta"><span v-if="data.row.horizontal_box_distance_m!=null" class="neighbor-distance">{{Math.round(data.row.horizontal_box_distance_m)}} m</span><el-tag v-if="!data.row.usable" size="small" type="info">{{data.row.coordinate_compatible===false?'坐标基准不一致':data.row.within_search_range===false?'超出范围':'版本不可用'}}</el-tag><el-tag v-else-if="data.row.selection_dirty" size="small" type="warning">未保存</el-tag><el-tag v-else-if="data.row.relationship_source==='AUTO'" size="small" type="success">自动</el-tag><el-button v-if="!data.row.usable&&data.row.requested_included" link type="danger" :disabled="saving" @click.stop="excludeUnavailable(data.row)">取消选择</el-button></span></template>
    </el-tree>
    <el-empty v-else :image-size="48" description="范围内无邻井" />
    <el-button icon="DocumentChecked" :disabled="saving||!hasChanges" :loading="saving" @click="$emit('save')">保存邻井关系</el-button>
    <ResizableDialog v-model="referencesOpen" title="引用已有邻井" aria-label="引用已有邻井" width="760px" append-to-body :close-on-click-modal="false">
      <el-input v-model="referenceKeyword" placeholder="搜索井号、井名、井眼" clearable />
      <el-alert v-if="referenceError" :title="referenceError" type="error" :closable="false" />
      <el-table v-loading="referencesLoading" :data="visibleReferences" row-key="wellbore_id" border max-height="400">
        <el-table-column prop="well_code" label="井号" min-width="180" />
        <el-table-column prop="well_name" label="井名" min-width="200" />
        <el-table-column prop="wellbore_code" label="井眼" min-width="180" />
        <el-table-column label="操作" width="80" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="!!linkingReference" :loading="linkingReference===row.wellbore_id" @click="linkReference(row)">引用</el-button></template></el-table-column>
      </el-table>
      <pagination v-if="filteredReferences.length>10" v-model:page="referencePage" v-model:limit="referenceLimit" :total="filteredReferences.length" />
      <template #footer><el-button :disabled="!!linkingReference" @click="referencesOpen=false">关闭</el-button></template>
    </ResizableDialog>
  </div>
</template>
<script setup>
import {computed,nextTick,ref,watch} from 'vue'
import {setNeighborIncluded,restoreAutomaticNeighbors} from '@/utils/neighborSelection'
import {engineeringName as cleanName} from '@/utils/wellboreHierarchy'
import {registry} from '@/api/drillingRegistry'
import ResizableDialog from '@/components/ResizableDialog.vue'
const props=defineProps({wellGroupId:Number,saving:Boolean,modelValue:{type:Array,default:()=>[]}}),emit=defineEmits(['change','save','linked']),treeRef=ref(),expandedKeys=ref([])
const referencesOpen=ref(false),referencesLoading=ref(false),referenceError=ref(''),referenceKeyword=ref(''),references=ref([]),referencePage=ref(1),referenceLimit=ref(10),linkingReference=ref(null)
const filteredReferences=computed(()=>{const word=referenceKeyword.value.trim().toLowerCase();return references.value.filter(row=>!word||[row.well_code,row.well_name,row.wellbore_code].some(value=>String(value||'').toLowerCase().includes(word)))})
const visibleReferences=computed(()=>filteredReferences.value.slice((referencePage.value-1)*referenceLimit.value,referencePage.value*referenceLimit.value))
watch(referenceKeyword,()=>{referencePage.value=1})
watch(()=>props.wellGroupId,()=>{referencesOpen.value=false;references.value=[]})
async function showReferences(){
  const groupId=props.wellGroupId
  referencesOpen.value=true;referencesLoading.value=true;referenceError.value='';references.value=[];referenceKeyword.value='';referencePage.value=1
  try{const rows=await registry(groupId,'/available-wellbores');if(props.wellGroupId===groupId)references.value=rows}
  catch(e){if(props.wellGroupId===groupId)referenceError.value=e.message||'可引用井眼读取失败'}
  finally{referencesLoading.value=false}
}
async function linkReference(row){
  const groupId=props.wellGroupId
  if(linkingReference.value||!groupId)return
  linkingReference.value=row.wellbore_id;referenceError.value=''
  try{
    await registry(groupId,`/wellbores/${row.wellbore_id}/link`,'post')
    if(props.wellGroupId===groupId){referencesOpen.value=false;emit('linked')}
  }catch(e){if(props.wellGroupId===groupId)referenceError.value=e.message||'邻井引用失败'}
  finally{linkingReference.value=null}
}
const treeProps={label:'label',children:'children',disabled:'disabled'}
const candidateRows=computed(()=>props.modelValue.filter(r=>r.survey_version_id))
const selectableRows=computed(()=>candidateRows.value.filter(r=>r.usable))
const selectedRows=computed(()=>selectableRows.value.filter(r=>r.included))
const selectedKeys=computed(()=>selectedRows.value.map(r=>String(r.wellbore_id)))
const hasChanges=computed(()=>props.modelValue.some(r=>r.selection_dirty))
const treeData=computed(()=>{
  const blocks=new Map()
  for(const row of candidateRows.value){
    const blockKey=String(row.block_id||row.block_name||'block'),fieldKey=String(row.well_group_id||row.well_group_name||'well_group'),wellKey=String(row.well_id)
    if(!blocks.has(blockKey))blocks.set(blockKey,{id:`block:${blockKey}`,label:cleanName(row.block_name)||'未注明区块',children:new Map()})
    const block=blocks.get(blockKey)
    if(!block.children.has(fieldKey))block.children.set(fieldKey,{id:`well_group:${fieldKey}`,label:cleanName(row.well_group_name)||'未注明井组',children:new Map()})
    const well_group=block.children.get(fieldKey)
    if(!well_group.children.has(wellKey))well_group.children.set(wellKey,{id:`well:${wellKey}`,label:cleanName(row.well_name)||`井 ${cleanName(row.well_code)||'未命名'}`,children:[]})
    well_group.children.get(wellKey).children.push({id:String(row.wellbore_id),label:wellboreName(row),disabled:props.saving||!row.usable,row})
  }
  return [...blocks.values()].map(block=>({...block,children:[...block.children.values()].map(well_group=>({...well_group,children:[...well_group.children.values()]}))}))
})
function syncTree(){nextTick(()=>treeRef.value?.setCheckedKeys(selectedKeys.value))}
watch(selectedKeys,syncTree,{immediate:true})
function wellboreName(row){return cleanName(row.wellbore_name||row.wellbore_code)||'主井眼'}
function checkChange(data,state){if(props.saving)return;const selected=new Set(state.checkedKeys.map(String));selectableRows.value.forEach(row=>setNeighborIncluded(row,selected.has(String(row.wellbore_id))));emit('change')}
function excludeUnavailable(row){setNeighborIncluded(row,false);syncTree();emit('change')}
function all(value){selectableRows.value.forEach(row=>setNeighborIncluded(row,value));syncTree();emit('change')}
function automatic(){restoreAutomaticNeighbors(candidateRows.value);syncTree();emit('change')}
</script>
<style scoped>
.neighbor-picker{display:grid;gap:8px}.neighbor-summary{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;font-size:12px;color:var(--el-text-color-regular)}.neighbor-picker :deep(.el-tree){max-height:260px;overflow:auto;border:1px solid var(--el-border-color-lighter);padding:6px}.neighbor-picker :deep(.el-tree-node__content){height:auto;min-height:30px;flex-wrap:wrap;padding-block:3px}.tree-label{min-width:0;overflow-wrap:anywhere;font-size:13px}.tree-meta{display:flex;align-items:center;flex-wrap:wrap;gap:4px;margin-left:6px}.neighbor-distance{font-size:12px;color:var(--el-text-color-regular)}
</style>
