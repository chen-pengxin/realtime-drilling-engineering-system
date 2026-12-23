<template>
  <ResizableDialog v-model="open" title="轨迹可视化" width="min(1580px,calc(100vw - 32px))" append-to-body destroy-on-close>
    <div class="visual-toolbar"><span>{{ engineeringPath }}</span><div class="visual-actions"><el-button icon="Setting" @click="openSettings">可视化设置</el-button><el-button icon="DataAnalysis" :disabled="!primary?.survey_version_id" @click="uncertaintyOpen=true">误差椭球</el-button></div></div>
    <el-tabs v-model="visualView" @tab-change="resize">
      <el-tab-pane label="3D" name="3d"><div class="visual-layout" v-loading="loading"><div class="visual-chart"><div class="three-canvas"><TrajectoryPlot ref="threePlot" :trajectories="plotTrajectories" :hidden="hidden" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :legend="legend" view="3d" :grid="grid" /></div></div><InterpolationTable :rows="interpolationRows" :trajectory="primary" :well-group-id="contextWellGroupId" :loading="loading" @generate="generateInterpolation" /></div></el-tab-pane>
      <el-tab-pane label="平面" name="plane"><div class="visual-layout" v-loading="loading"><div class="visual-chart"><div class="plane-canvases"><section><h4>垂直剖面</h4><TrajectoryPlot ref="verticalPlot" :trajectories="plotTrajectories" :hidden="hidden" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :legend="legend" view="vertical" :azimuth="azimuth" :grid="grid" /></section><section><h4>水平投影</h4><TrajectoryPlot ref="horizontalPlot" :trajectories="plotTrajectories" :hidden="hidden" :markers="markers" :show-targets="showTargets" :show-start-point="showStartPoint" :legend="legend" view="horizontal" :azimuth="azimuth" :grid="grid" /></section></div></div><InterpolationTable :rows="interpolationRows" :trajectory="primary" :well-group-id="contextWellGroupId" :loading="loading" @generate="generateInterpolation" /></div></el-tab-pane>
    </el-tabs>
    <template #footer><el-button @click="open=false">关闭</el-button></template>
  </ResizableDialog>
  <el-drawer v-model="settingsOpen" title="可视化设置" size="410px" append-to-body>
    <el-form label-position="top"><el-form-item label="显示轨迹"><el-tree-select v-model="selectedVersionIds" :data="selectionTree" node-key="value" show-checkbox multiple collapse-tags collapse-tags-tooltip :render-after-expand="false" filterable placeholder="区块 → 井组 → 井 → 井眼 → 轨迹类别 → 版本" style="width:100%" @change="loadSelectedTrajectories" /></el-form-item><el-form-item label="三维网格"><el-switch v-model="grid"/></el-form-item><el-form-item label="图例"><el-switch v-model="legend"/></el-form-item><el-form-item label="设计关键节点"><el-switch v-model="markers"/></el-form-item><el-form-item label="显示靶点"><el-switch v-model="showTargets"/></el-form-item><el-form-item label="显示起始点"><el-switch v-model="showStartPoint"/></el-form-item><el-form-item label="垂直剖面方位角"><QuantityInput quantity="azimuth" canonical-unit="deg" v-model="azimuth" :min="0" :max="360" :controls="false"/></el-form-item></el-form>
    <TrajectoryVisibility v-model="hidden" :trajectories="plotTrajectories" />
    <TrajectoryStyleSettings :trajectories="plotTrajectories"/>
  </el-drawer>
  <ResizableDialog v-model="uncertaintyOpen" title="轨迹误差椭球" width="min(1120px, calc(100vw - 32px))" append-to-body destroy-on-close>
    <UncertaintyResult v-if="primary?.survey_version_id" :well-group-id="contextWellGroupId" :version-id="primary.survey_version_id" />
    <template #footer><el-button @click="uncertaintyOpen=false">关闭</el-button></template>
  </ResizableDialog>
  <SurveyImportDialog ref="importDialog" :well-group-id="contextWellGroupId" :bore="bore" :kind="kind" :table-role="tableRole" :versions="sameKind" :default-reference="{}" @saved="saved" />
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {computed,nextTick,ref} from 'vue'
import {ElMessage} from 'element-plus'
import {trajectoryVersion,trajectoryInterpolation,boreNeighbors,boreVersions} from '@/api/drillingRegistry'
import {listTargets,listTrajectoryTargetPoints} from '@/api/engineeringLibrary'
import {bindTrajectoryTargets} from '@/utils/trajectoryTargets'
import {trajectoryIdentity,wellboreTree,wellboreName} from '@/utils/wellboreHierarchy'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import TrajectoryStyleSettings from '../../layout/TrajectoryStyleSettings.vue'
import TrajectoryVisibility from '../../layout/TrajectoryVisibility.vue'
import SurveyImportDialog from './SurveyImportDialog.vue'
import UncertaintyResult from './UncertaintyResult.vue'
import InterpolationTable from './InterpolationTable.vue'
const props=defineProps({wellGroupId:Number,node:Object,tableRole:String,engineeringPath:String,wellbores:{type:Array,default:()=>[]},versions:{type:Array,default:()=>[]},targetPoints:{type:Array,default:()=>[]},writableWellboreIds:{type:Array,default:()=>[]},canReadFiles:Boolean})
const emit=defineEmits(['saved'])
const open=ref(false),settingsOpen=ref(false),uncertaintyOpen=ref(false),loading=ref(false),visualView=ref('3d'),grid=ref(true),legend=ref(true),markers=ref(true),showTargets=ref(true),showStartPoint=ref(false),azimuth=ref(0),kind=ref('ACTUAL'),contextWellGroupId=ref(null),contextNode=ref(null),contextVersions=ref([]),primary=ref(null),detail=ref(null),importDialog=ref(),threePlot=ref(),verticalPlot=ref(),horizontalPlot=ref(),available=ref([]),selectedVersionIds=ref([]),plotTrajectories=ref([]),hidden=ref([])
const sameKind=computed(()=>contextVersions.value.filter(v=>v.trajectory_kind===kind.value))
const interpolationRows=ref([])
const bore=computed(()=>({...contextNode.value,...primary.value,wellbore_id:primary.value?.wellbore_id||contextNode.value?.wellbore_id,wellbore_name:wellboreName({...contextNode.value,...primary.value,wellbore_name:primary.value?.wellbore_name||contextNode.value?.wellbore_name||contextNode.value?.node_name,wellbore_code:primary.value?.wellbore_code||contextNode.value?.wellbore_code||contextNode.value?.node_code}),engineering_path:props.engineeringPath}))
const selectionTree=computed(()=>{
 const tree=wellboreTree(available.value)
 function children(nodes){for(const n of nodes){if(n.row){const boreId=Number(n.value);const entries=available.value.filter(v=>Number(v.wellbore_id)===boreId);n.value=`bore:${boreId}`;n.children=['ACTUAL','DESIGN'].map(k=>({value:`kind:${n.value}:${k}`,label:k==='ACTUAL'?'实测测斜':'设计轨道',children:entries.filter(v=>v.trajectory_kind===k).map(v=>({value:String(v.survey_version_id),label:`v${v.version_no}${Number(v.is_current??v.is_active)?'（当前）':''}`}))})).filter(k=>k.children.length);delete n.row}else if(n.children)children(n.children)}}children(tree);return tree
})
let ticket=0,availableLoaded=false
const cache=new Map()
function capture(){contextWellGroupId.value=props.wellGroupId;contextNode.value={...props.node};contextVersions.value=props.versions.map(v=>({...v}));}
function identity(v){return {...props.wellbores.find(b=>Number(b.wellbore_id)===Number(v.wellbore_id)),...v}}
async function targetPointsFor(v){
 const boreId=v.wellbore_id||contextNode.value?.wellbore_id
 const rows=v.trajectory_kind==='DESIGN'?await listTargets(contextWellGroupId.value,boreId):await listTrajectoryTargetPoints(contextWellGroupId.value,boreId,v.survey_version_id)
 return bindTrajectoryTargets(v.trajectory_kind,rows||[])
}
async function show(row){capture();ticket++;availableLoaded=false;cache.clear();primary.value={...row};detail.value=null;interpolationRows.value=[];kind.value=row.trajectory_kind;selectedVersionIds.value=[String(row.survey_version_id)];available.value=contextVersions.value.map(identity);plotTrajectories.value=[];hidden.value=[];markers.value=true;showTargets.value=true;showStartPoint.value=false;uncertaintyOpen.value=false;settingsOpen.value=false;visualView.value='3d';open.value=true;await loadSelectedTrajectories();azimuth.value=Number(detail.value?.reference?.vertical_section_azimuth||0)}
async function generateInterpolation({axis,start,step}){if(!primary.value?.survey_version_id)return;loading.value=true;try{const result=await trajectoryInterpolation(contextWellGroupId.value,primary.value.survey_version_id,{axis,start,step});interpolationRows.value=result.stations||[];ElMessage.success(`已生成 ${interpolationRows.value.length} 个最小曲率插值点`)}catch(e){ElMessage.error(e.response?.data?.msg||e.message||'插值表生成失败')}finally{loading.value=false}}
async function openSettings(){settingsOpen.value=true;if(availableLoaded)return;loading.value=true;const current=ticket;try{
 const neighbors=await boreNeighbors(contextWellGroupId.value,bore.value.wellbore_id)
 const groups=await Promise.all((neighbors||[]).filter(n=>n.included!==false&&Number(n.included??1)!==0&&n.usable!==false).map(async n=>{
  const id=Number(n.wellbore_id||n.neighbor_wellbore_id),base=props.wellbores.find(b=>Number(b.wellbore_id)===id)||n
  const [actual,design]=await Promise.all(['ACTUAL','DESIGN'].map(k=>boreVersions(contextWellGroupId.value,id,k)))
  return [...(actual||[]),...(design||[])].map(v=>({...base,...v,wellbore_id:id,well_group_id:base.well_group_id||contextWellGroupId.value,trajectory_kind:v.trajectory_kind||((actual||[]).includes(v)?'ACTUAL':'DESIGN')}))
 }))
 if(current===ticket){available.value=[...new Map([...available.value,...groups.flat()].map(v=>[String(v.survey_version_id),v])).values()];availableLoaded=true}
 }catch(e){ElMessage.error(e.message||'读取邻井版本失败')}finally{if(current===ticket)loading.value=false}}
async function loadSelectedTrajectories(){const current=++ticket;loading.value=true;try{
  const rows=await Promise.all(selectedVersionIds.value.map(async id=>{
  const v=available.value.find(x=>String(x.survey_version_id)===String(id));if(!v)return null
  const key=`${primary.value.survey_version_id}:${id}`;let d=cache.get(key)
  if(!d){d=await trajectoryVersion(contextWellGroupId.value,Number(id),Number(primary.value.survey_version_id));cache.set(key,d)}
  if(Number(id)===Number(primary.value.survey_version_id))detail.value=d
  const neighbor=Number(v.wellbore_id)!==Number(primary.value.wellbore_id),type=v.trajectory_kind,targetPoints=await targetPointsFor(v)
  return {...trajectoryIdentity(v),id:`${neighbor?'neighbor':'reference'}-${id}`,kind:neighbor?'NEIGHBOR':type,trajectory_kind:type,label:`${v.well_name||v.well_code||''} / ${wellboreName(v)} · ${type==='DESIGN'?'设计':'实钻'} v${v.version_no}`,reference:d.reference,points:d.plot_stations||d.stations||[],targetPoints,key_mds:d.reference?.design_nodes?.map(p=>p.md)||[]}
 }))
 if(current===ticket){plotTrajectories.value=rows.filter(Boolean);interpolationRows.value=detail.value?.plot_stations||detail.value?.stations||[]}
 }catch(e){ElMessage.error(e.message||'轨迹加载失败')}finally{if(current===ticket)loading.value=false}}
async function resize(){await nextTick();threePlot.value?.resize();verticalPlot.value?.resize();horizontalPlot.value?.resize()}
async function startImport(value,mode='AUTO',row=null){capture();primary.value=row||contextVersions.value.filter(v=>v.trajectory_kind===value).sort((a,b)=>Number(b.is_current)-Number(a.is_current)||Number(b.version_no)-Number(a.version_no))[0]||null;kind.value=value;await nextTick();if(!bore.value.wellbore_id)return ElMessage.warning('请选择井眼');importDialog.value.show(mode,row)}
function saved(v){emit('saved',v)}
defineExpose({show,startImport})
</script>
<style scoped>
.visual-toolbar{display:flex;justify-content:space-between;gap:16px;align-items:center;margin-bottom:12px;font-size:13px}.visual-actions{display:flex;gap:8px;flex-wrap:wrap}.visual-layout{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(360px,1fr);gap:14px;height:min(64vh,650px);min-height:380px}.visual-chart{min-width:0;height:100%}.three-canvas{height:100%;min-height:380px}.plane-canvases{display:grid;grid-template-columns:1fr 1fr;gap:12px;height:100%;min-height:380px}.plane-canvases section{min-width:0;height:100%}.plane-canvases h4{margin:0;height:26px;text-align:center}.plane-canvases .trajectory-plot{height:calc(100% - 26px)}@media(max-width:980px){.visual-layout{display:block;height:auto}.visual-chart{height:min(64vh,600px);min-height:380px}.visual-layout :deep(.interpolation-panel){height:430px;margin-top:12px}}@media(max-width:800px){.plane-canvases{grid-template-columns:1fr;height:720px}.plane-canvases section{height:350px}}
</style>
