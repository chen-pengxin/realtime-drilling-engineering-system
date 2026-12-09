<template>
 <div class="collision-results">
  <el-descriptions :column="2" border>
   <el-descriptions-item label="状态">{{loading?'正在计算':network?.input_is_current===false?'历史结果待核验':({COMPLETED:'评价完成',INCOMPLETE:'评价未完成'}[network?.status]||'未执行')}}</el-descriptions-item>
   <el-descriptions-item label="评价方法">井间距法 + 分离系数法</el-descriptions-item>
   <el-descriptions-item label="最小中心距">{{lengthText(network?.min_distance??network?.minimum_distance)}}</el-descriptions-item>
   <el-descriptions-item label="最小 SF">{{fmt(network?.minimum_sf)}}</el-descriptions-item>
   <el-descriptions-item v-if="branchPairs.length" label="分支井处理" :span="2"><p v-for="pair in branchPairs" :key="pairKey(pair)">{{name(pair)}}：{{pair.branch_evaluation.status==='VERIFIED_SHARED_PREFIX'?`${pair.branch_evaluation.evidence_kind==='IDENTICAL_CONFIRMED_SURVEY_HISTORY'?'依据原件完全一致的测斜历史核验公共段':'依据原件分支关系核验公共段'} 测深 ${lengthText(pair.branch_evaluation.from_md)}～${lengthText(pair.branch_evaluation.through_md)}，仅排除公共段之间的自身比较；连接点和分支回靠仍按风险阈值评价`:pair.branch_evaluation.reason}}</p></el-descriptions-item>
  </el-descriptions>
  <el-collapse :model-value="['scan','sf','projection']" @change="refreshCharts">
   <el-collapse-item title="井轨道防碰扫描数据" name="scan">
    <el-table v-loading="tableLoading" :data="scanRows" border stripe max-height="360" style="width:100%;min-width:0" empty-text="暂无防碰扫描数据">
     <el-table-column label="序号" fixed="left" width="72" align="center"><template #default="s">{{(scanPage-1)*scanLimit+s.$index+1}}</template></el-table-column>
     <el-table-column prop="neighbor_name" label="井号 / 井眼" fixed="left" min-width="180" show-overflow-tooltip/>
     <QuantityColumn prop="md" label="本井测深（m）" width="125"/>
     <QuantityColumn prop="neighbor_md" label="邻井测深（m）" width="145"/>
     <QuantityColumn prop="center_distance" label="两井间中心距离（m）" width="165"/>
     <QuantityColumn prop="horizontal_distance" label="水平投影距（m）" width="145"/>
     <QuantityColumn prop="normal_distance" label="法面投影距（m）" width="145"/>
     <QuantityColumn prop="distance_d" label="公式距离 D（m）" width="145"/>
     <QuantityColumn prop="reference_radius" label="本井 r₁（m）" width="125"/>
     <QuantityColumn prop="neighbor_radius" label="邻井 r₂（m）" width="125"/>
     <QuantityColumn prop="error_envelope_radius" label="误差包络（m）" width="130"/>
     <QuantityColumn prop="net_distance" label="净距（m）" width="110"/>
     <el-table-column prop="sf" label="分离系数" width="110"><template #default="s">{{fmt(s.row.sf)}}</template></el-table-column>
     <el-table-column prop="risk_level" label="风险等级" width="100"><template #default="s"><el-tag size="small" :style="riskStyle(s.row.risk_level)">{{riskName(s.row.risk_level)}}</el-tag></template></el-table-column>
    </el-table>
    <pagination v-if="filteredScanTotal" v-model:page="scanPage" v-model:limit="scanLimit" :total="filteredScanTotal" :page-sizes="[20,50,100]" />
   </el-collapse-item>
   <el-collapse-item title="邻井防碰安全系数示意图" name="sf">
    <div class="chart-toolbar"><el-select v-model="selectedId" placeholder="选择邻井 / 井眼" style="min-width:240px"><el-option v-for="p in rows" :key="pairKey(p)" :label="name(p)" :value="pairKey(p)"/></el-select><span v-if="selectedPair">最小 SF {{fmt(selectedPair.sf)}}，中心距 {{lengthText(selectedPair.min_distance)}}</span></div>
    <div v-if="selectedPair?.profile?.length" class="threshold-legend"><span v-for="entry in thresholdEntries" :key="entry.label"><i :style="{borderColor:entry.color}" />{{entry.label}} SF = {{entry.value}}</span></div>
    <div v-if="selectedPair?.profile?.length" ref="sfChart" class="curve-chart" aria-label="邻井防碰安全系数示意图"/>
    <el-empty v-else :description="profileLoading?'正在读取安全系数曲线':'暂无安全系数曲线'" :image-size="48" />
    <el-alert v-if="chartError" :title="chartError" type="error" :closable="false" />
   </el-collapse-item>
   <el-collapse-item title="防碰井网水平投影图" name="projection">
    <TrajectoryPlot v-if="selectedPair" class="projection-chart" aria-label="防碰井网水平投影图" :trajectories="trajectories" :hidden="hidden" :grid="grid" :legend="legend" :markers="false" :risk-segments="network?.risk_segments||[]" view="horizontal" @visibility-change="emit('visibility-change',$event)"/>
    <el-empty v-else description="执行防碰扫描并选择邻井后显示水平投影" :image-size="48" />
   </el-collapse-item>
  </el-collapse>
 </div>
</template>
<script setup>
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {neighborForScan} from '@/utils/neighborSelection'
import request from '@/utils/request'
import {ref,computed,watch,nextTick,onMounted,onBeforeUnmount,onActivated,onDeactivated} from 'vue'
import {referenceFocusPoint,centeredRange} from '@/utils/trajectoryFocus'
import {loadPlotly,chartPalette,plotConfig} from '@/utils/plotlyRuntime'
import {riskColors,riskLabels,trajectoryColors} from '@/utils/trajectoryColors'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import {createPlotScheduler} from '@/utils/plotScheduler'
const props=defineProps({loading:Boolean,network:Object,neighbors:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},thresholds:{type:Object,default:()=>({})},alarms:{type:Array,default:()=>[]}})
const thresholdEntries=computed(()=>[['危险界限','#dc2626',props.thresholds.redSf??props.thresholds.red_sf],['警告界限','#ea580c',props.thresholds.orangeSf??props.thresholds.orange_sf],['关注界限','#ca8a04',props.thresholds.yellowSf??props.thresholds.yellow_sf]].filter(([, ,v])=>v!=null&&Number.isFinite(Number(v))).map(([label,color,value])=>({label,color,value})))
const scanPage=ref(1),scanLimit=ref(20),selectedId=ref(),sfChart=ref(),chartError=ref('');let P,disposed=false,revision=0,resizeObserver
const emit=defineEmits(['visibility-change'])
const {configForm,wellGroupId}=useDrillingContext(),unitPolicy=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const lengthUnit=computed(()=>unitLabel(displayUnit('length',unitPolicy.value)))
const length=value=>value==null?null:displayQuantity(Number(value),'length',unitPolicy.value)
const lengthText=value=>`${fmt(length(value))} ${lengthUnit.value}`
const rows=computed(()=>props.network?.results||props.network?.pairs||[])
const branchPairs=computed(()=>rows.value.filter(p=>['VERIFIED_SHARED_PREFIX','UNCONFIRMED_SHARED_PREFIX'].includes(p.branch_evaluation?.status)))
const pairKey=p=>String(p.neighbor_survey_version_id??p.neighbor_well_id??p.wellbore_id??'pair')
const loadedPair=ref(null),remoteRows=ref([]),remoteTotal=ref(0)
const profileLoading=ref(false),tableLoading=ref(false)
const selectedSummary=computed(()=>rows.value.find(p=>pairKey(p)===String(selectedId.value))||rows.value[0])
const selectedPair=computed(()=>loadedPair.value&&pairKey(loadedPair.value)===pairKey(selectedSummary.value||{})?loadedPair.value:selectedSummary.value)
const remote=computed(()=>!!props.network?.task_id&&rows.value.some(p=>Array.isArray(p.profile_blocks)))
let detailRequest=0,tableRequest=0
async function loadSelectedProfile(){
 const revision=++detailRequest;loadedPair.value=null;profileLoading.value=false
 if(!remote.value||!selectedSummary.value||disposed)return
 profileLoading.value=true
 try{const pair=await request({url:`/api/drilling/well-groups/${wellGroupId.value}/automation/collision-profile`,params:{taskId:props.network.task_id,surveyVersionId:selectedSummary.value.neighbor_survey_version_id},silentError:true});if(revision===detailRequest&&!disposed)loadedPair.value=pair}
 catch(error){if(revision===detailRequest&&!disposed)chartError.value=error.message||'防碰明细读取失败'}
 finally{if(revision===detailRequest)profileLoading.value=false}
}
async function loadScanPage(){
 const revision=++tableRequest
 if(!remote.value||disposed)return
 tableLoading.value=true
 try{const data=await request({url:`/api/drilling/well-groups/${wellGroupId.value}/automation/collision-rows`,params:{taskId:props.network.task_id,page:scanPage.value,limit:scanLimit.value},silentError:true});if(revision===tableRequest&&!disposed){remoteRows.value=data.rows.map(row=>({...row,neighbor_name:name(row)}));remoteTotal.value=data.total}}
 catch(error){if(revision===tableRequest&&!disposed)chartError.value=error.message||'防碰扫描表读取失败'}
 finally{if(revision===tableRequest)tableLoading.value=false}
}
const fmt=(v,precision=3)=>v==null||!Number.isFinite(Number(v))?'—':Number(v).toFixed(precision)
const riskName=v=>riskLabels[v]||({GREEN:'安全'}[v]||v||'—')
const riskStyle=v=>({color:riskColors[v]||riskColors.BLUE,borderColor:riskColors[v]||riskColors.BLUE})
const name=p=>{if(p.scope==='REFERENCE')return '正钻井眼';const n=neighborForScan(props.neighbors,p);return n?`${n.well_code||n.well_name||'邻井'} / ${n.wellbore_name||n.wellbore_code||''}`:`邻井 ${p.neighbor_well_id||''}`}
const scanTotal=computed(()=>rows.value.reduce((total,pair)=>total+(pair.profile?.length||0),0))
const reportProfiles=computed(()=>rows.value.map(pair=>{
 const profile=Array.isArray(pair.profile)?pair.profile:[]
 const center=profile.filter(row=>Number.isFinite(Number(row.center_distance))&&Number(row.center_distance)<=5)
 const sf=profile.filter(row=>Number.isFinite(Number(row.sf??row.operating_sf))&&Number(row.sf??row.operating_sf)<=1.5)
 const selected=[...center,...sf]
 if(!center.length&&profile.length)selected.push(profile.reduce((a,b)=>Number(b.center_distance)<Number(a.center_distance)?b:a,profile[0]))
 if(!sf.length&&profile.length)selected.push(profile.reduce((a,b)=>Number(b.sf??b.operating_sf)<Number(a.sf??a.operating_sf)?b:a,profile[0]))
 const seen=new Set();return {...pair,profile:selected.filter(row=>{const key=`${row.md}|${row.neighbor_md}`;if(seen.has(key))return false;seen.add(key);return true})}
}))
const filteredScanTotal=computed(()=>remote.value?remoteTotal.value:reportProfiles.value.reduce((total,pair)=>total+(pair.profile?.length||0),0))
// Slice profiles before creating table rows: a full-field scan can contain
// hundreds of thousands of points, but only one page belongs in the DOM.
const scanRows=computed(()=>{
 if(remote.value)return remoteRows.value
 const start=(scanPage.value-1)*scanLimit.value,end=start+scanLimit.value,result=[];let offset=0
 for(const pair of reportProfiles.value){const profile=pair.profile||[],next=offset+profile.length;if(next>start&&offset<end)for(const row of profile.slice(Math.max(0,start-offset),Math.min(profile.length,end-offset)))result.push({...row,neighbor_name:name(pair)});offset=next;if(offset>=end)break}
 return result
})
function matchingTrajectories(pair){
 const visible=props.trajectories.filter((t,i)=>!props.hidden.includes(String(t.id??i))&&(t.points||[]).length)
 const selectedNeighbor=neighborForScan(props.neighbors,pair||{})
 const neighbor=visible.find(t=>String(t.survey_version_id)===String(pair?.neighbor_survey_version_id))||visible.find(t=>selectedNeighbor&&String(t.wellbore_id)===String(selectedNeighbor.wellbore_id))
 const planned=props.trajectories.some(t=>String(t.kind).toUpperCase()==='PLANNED')
 const reference=planned?visible.find(t=>String(t.kind).toUpperCase()==='PLANNED'):visible.find(t=>String(t.kind).toUpperCase()==='ACTUAL'&&t.role!=='NEIGHBOR')
 return {reference,neighbor}
}
function focusProfile(){
 const target=referenceFocusPoint(props.trajectories),el=sfChart.value,profile=selectedPair.value?.profile||[]
 if(!P||!target||!el?._fullLayout||!profile.length)return
 const row=profile.reduce((best,row)=>Math.abs(row.md-target.md)<Math.abs(best.md-target.md)?row:best)
 const local=profile.filter(r=>Math.abs(r.md-target.md)<=50)
 if(!local.length)return
 const values=local.map(r=>Number(r.sf??r.operating_sf)).filter(Number.isFinite)
 if(!values.length)return
 const lo=Math.min(...values),hi=Math.max(...values),pad=Math.max(.1,(hi-lo)*.1)
 P.relayout(el,{'xaxis.range':[length(target.md-50),length(target.md+50)],'yaxis.range':[Math.max(0,lo-pad),hi+pad]})
}
async function renderCharts(){
 const pair=selectedPair.value,sfTarget=sfChart.value,current=revision;if(!pair||!sfTarget)return
 const valid=()=>!disposed&&current===revision&&sfTarget.isConnected
 try{P=P||await loadPlotly();if(!valid())return;const palette=chartPalette(),profile=pair.profile||[]
  const shapes=[]
  for(const {value,color} of thresholdEntries.value)shapes.push({type:'line',x0:0,x1:1,xref:'paper',y0:Number(value),y1:Number(value),line:{color,dash:'dash',width:1}})
  const {reference,neighbor}=matchingTrajectories(pair),planned=props.trajectories.some(t=>String(t.kind).toUpperCase()==='PLANNED')
  const referenceLabel=reference?.label||(planned?'再规划段':'正钻井实钻轨迹')
  const sfTraces=[{x:profile.map(r=>length(r.md)),y:profile.map(r=>(r.sf??r.operating_sf)==null?null:Number(r.sf??r.operating_sf)),name:'分离系数',type:'scatter',mode:'lines',line:{color:trajectoryColors.ACTUAL,width:2.2},customdata:profile.map(r=>[length(r.neighbor_md),length(r.center_distance),r.risk_level]),hovertemplate:`${referenceLabel}<br>测深 %{x:.2f} ${lengthUnit.value}<br>分离系数 %{y:.3f}<br>邻井测深 %{customdata[0]:.2f} ${lengthUnit.value}<br>中心距 %{customdata[1]:.3f} ${lengthUnit.value}<extra></extra>`}]
  await P.react(sfTarget,sfTraces,{paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{color:palette.text,size:11},xaxis:{title:{text:`测深（${lengthUnit.value}）`,standoff:14},automargin:true,showgrid:props.grid,gridcolor:palette.border},yaxis:{title:{text:'分离系数',standoff:12},automargin:true,showgrid:props.grid,gridcolor:palette.border, rangemode:'tozero'},shapes,showlegend:props.legend,legend:{orientation:'h',y:1.02,yanchor:'bottom',maxheight:45},margin:{l:65,r:25,t:48,b:70}},{...plotConfig,modeBarButtons:[['toImage'],['zoom2d','pan2d','zoomIn2d','zoomOut2d',{name:'聚焦局部',icon:P.Icons.zoom_plus,click:focusProfile},{name:'重置全井视图',icon:P.Icons.home||P.Icons.autoscale,click:()=>P.relayout(sfTarget,{'xaxis.autorange':true,'yaxis.autorange':true})}]]})
  if(!valid()){P.purge(sfTarget);return}
  chartError.value=''
  resizeObserver?.disconnect()
  resizeObserver=new ResizeObserver(()=>{for(const element of [sfChart.value])if(!disposed&&element?.clientWidth&&element?._fullLayout)P.Plots.resize(element)})
  resizeObserver.observe(sfTarget)
 }catch(e){if(!disposed)chartError.value='防碰图形加载失败：'+e.message}
}
const renderer=createPlotScheduler(async()=>{await nextTick();if(!disposed)await renderCharts()},{onError:e=>{chartError.value='防碰图形加载失败：'+e.message}})
function refreshCharts(){renderer.request()}
watch(()=>props.network,()=>{selectedId.value=rows.value[0]?pairKey(rows.value[0]):undefined;scanPage.value=1;refreshCharts()},{immediate:true})
watch([()=>props.network?.task_id,selectedId],loadSelectedProfile,{immediate:true})
watch([()=>props.network?.task_id,scanPage,scanLimit],loadScanPage,{immediate:true})
watch([selectedPair,()=>props.trajectories,()=>props.hidden,()=>props.grid,()=>props.legend,()=>props.thresholds],refreshCharts)
watch(unitPolicy,refreshCharts,{deep:true})
onMounted(refreshCharts)
function releaseCharts(){disposed=true;revision++;detailRequest++;tableRequest++;loadedPair.value=null;remoteRows.value=[];resizeObserver?.disconnect();if(P){if(sfChart.value?._fullLayout)P.purge(sfChart.value);}}
onActivated(()=>{disposed=false;loadSelectedProfile();loadScanPage();refreshCharts()})
onDeactivated(releaseCharts)
onBeforeUnmount(()=>{renderer.dispose();releaseCharts()})
</script>
<style scoped>
.collision-results{min-width:0;max-width:100%;width:100%}.threshold-legend{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;padding:4px 0}.threshold-legend span{display:inline-flex;align-items:center;gap:6px}.threshold-legend i{width:24px;border-top:2px dashed}.collision-results :deep(.el-table .cell){overflow-wrap:anywhere;white-space:normal}.collision-results :deep(.pagination-container){height:auto;min-height:42px;overflow-x:auto}.chart-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;color:var(--el-text-color-secondary)}.curve-chart,.projection-chart{height:320px;min-width:0}.el-collapse{margin-top:12px}.el-select{max-width:100%}
</style>
