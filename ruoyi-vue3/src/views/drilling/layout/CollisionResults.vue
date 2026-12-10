<template>
 <div class="collision-results">
  <el-descriptions :column="2" border>
   <el-descriptions-item label="状态">{{loading?'正在计算':network?.input_is_current===false?'历史结果待核验':({COMPLETED:'评价完成',INCOMPLETE:'评价未完成'}[network?.status]||'未执行')}}</el-descriptions-item>
   <el-descriptions-item label="评价方法">井间距法 + 分离系数法</el-descriptions-item>
   <el-descriptions-item label="最小中心距">{{lengthText(network?.min_distance??network?.minimum_distance)}}</el-descriptions-item>
   <el-descriptions-item label="最小 SF">{{fmt(network?.minimum_sf)}}</el-descriptions-item>
   <el-descriptions-item v-if="branchPairs.length" label="分支井处理" :span="2"><p v-for="pair in branchPairs" :key="pairKey(pair)">{{name(pair)}}：{{pair.branch_evaluation.status==='VERIFIED_SHARED_PREFIX'?`${pair.branch_evaluation.evidence_kind==='IDENTICAL_CONFIRMED_SURVEY_HISTORY'?'依据原件完全一致的测斜历史核验公共段':'依据原件分支关系核验公共段'} 测深 ${lengthText(pair.branch_evaluation.from_md)}～${lengthText(pair.branch_evaluation.through_md)}，仅排除公共段之间的自身比较；连接点和分支回靠仍按风险阈值评价`:pair.branch_evaluation.reason}}</p></el-descriptions-item>
  </el-descriptions>
  <el-table v-if="methodRows.length" :data="methodRows.slice((methodPage-1)*10,methodPage*10)" border max-height="330" class="method-summary" aria-label="各扫描方法最小距离及井深">
   <el-table-column prop="neighbor_name" label="邻井 / 井眼" min-width="150"/>
   <el-table-column label="扫描方法" width="120"><template #default="s">{{distanceMethodNames[s.row.method]}}</template></el-table-column>
   <el-table-column label="状态" width="110"><template #default="s">{{s.row.status==='NO_INTERSECTION'?'无有效交点':'已完成'}}</template></el-table-column>
   <QuantityColumn prop="min_distance" label="最小中心距（m）" width="145"/>
   <QuantityColumn prop="reference_md" label="正钻井测深（m）" width="145"/>
   <QuantityColumn prop="neighbor_md" label="邻井测深（m）" width="145"/>
   <el-table-column label="最小 SF" width="100"><template #default="s">{{fmt(s.row.sf)}}</template></el-table-column>
  </el-table>
  <pagination v-if="methodRows.length>10" v-model:page="methodPage" :limit="10" :total="methodRows.length" layout="total, prev, pager, next"/>
  <el-collapse v-model="openSections" @change="refreshCharts">
   <el-collapse-item title="井轨道防碰扫描数据" name="scan">
    <el-table v-loading="tableLoading" :data="scanRows" :row-class-name="({row})=>selectedScan&&Number(row.md)===selectedScan.md&&scanPairKey({...row,scan_method:row.distance_method})===selectedScan.pair_key?'selected-scan-row':''" highlight-current-row @row-click="selectTableRow" border stripe max-height="360" style="width:100%;min-width:0" empty-text="暂无防碰扫描数据">
     <el-table-column label="序号" fixed="left" width="72" align="center"><template #default="s">{{(scanPage-1)*scanLimit+s.$index+1}}</template></el-table-column>
     <el-table-column prop="neighbor_name" label="井号 / 井眼" fixed="left" min-width="180" show-overflow-tooltip/>
     <el-table-column label="扫描方法" width="120"><template #default="s">{{distanceMethodNames[s.row.distance_method||'closest']}}</template></el-table-column>
     <QuantityColumn prop="md" label="本井测深（m）" width="125"/>
     <QuantityColumn prop="neighbor_md" label="邻井测深（m）" width="145"/>
     <QuantityColumn prop="center_distance" label="两井间中心距离（m）" width="165"/>
     <el-table-column prop="sf" label="分离系数" width="110"><template #default="s">{{fmt(s.row.sf)}}</template></el-table-column>
     <el-table-column prop="risk_level" label="风险等级" width="100"><template #default="s"><el-tag size="small" :style="riskStyle(s.row.risk_level)">{{riskName(s.row.risk_level)}}</el-tag></template></el-table-column>
    </el-table>
    <pagination v-if="filteredScanTotal" v-model:page="scanPage" v-model:limit="scanLimit" :total="filteredScanTotal" :page-sizes="[20,50,100]" />
   </el-collapse-item>
   <el-collapse-item title="邻井防碰安全系数示意图" name="sf">
    <div class="chart-toolbar"><span>邻井 / 井眼 {{rows.length}} 个</span><span v-if="profileLoading">正在读取曲线</span></div>
    <div v-if="chartPairs.length" class="threshold-legend"><span v-for="entry in thresholdEntries" :key="entry.label"><i :style="{borderColor:entry.color}" />{{entry.label}} SF = {{entry.value}}</span></div>
    <div v-if="chartPairs.length" ref="sfChart" class="curve-chart" aria-label="邻井防碰安全系数示意图"/>
    <el-empty v-else :description="profileLoading?'正在读取安全系数曲线':'暂无安全系数曲线'" :image-size="48" />
    <el-alert v-if="chartError" :title="chartError" type="error" :closable="false" />
   </el-collapse-item>
   <el-collapse-item title="安全圆柱防碰扫描图" name="cylinder">
    <SafetyCylinderScan v-if="chartPairs.length" :pairs="chartPairs" :pair-label="scanName" :trajectories="trajectories" :selection="selectedScan" :thresholds="thresholds" :hidden="hidden" :grid="grid" :legend="legend" @select="selectScan" @visibility-change="emit('visibility-change',$event)"/>
    <el-empty v-else :description="profileLoading?'正在读取扫描数据':'暂无安全圆柱扫描数据'" :image-size="48"/>
   </el-collapse-item>
   <el-collapse-item title="防碰井网水平投影图" name="projection">
    <TrajectoryPlot v-if="rows.length" class="projection-chart" aria-label="防碰井网水平投影图" :trajectories="trajectories" :hidden="hidden" :grid="grid" :legend="legend" :markers="false" :selection="selectedScan" @point-select="selectTrajectoryPoint" :risk-segments="network?.risk_segments||[]" view="horizontal" @visibility-change="emit('visibility-change',$event)"/>
    <el-empty v-else description="执行防碰扫描后显示水平投影" :image-size="48" />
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
import SafetyCylinderScan from './SafetyCylinderScan.vue'
import {distanceMethodNames} from '@/utils/engineeringErrorModels'
import {provideTrajectoryLink} from '../composables/useTrajectoryLink'
import {scanPairKey,scanSelection,nearestScanRow} from '@/utils/collisionScanGeometry'
import {referenceFocusPoint} from '@/utils/trajectoryFocus'
import {loadPlotly,chartPalette,plotConfig} from '@/utils/plotlyRuntime'
import {riskColors,riskLabels} from '@/utils/trajectoryColors'
import {legendVisibility} from '@/utils/trajectoryRendering'
import {neighborCurveColor} from '@/utils/neighborCurveColors'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import {createPlotScheduler} from '@/utils/plotScheduler'
provideTrajectoryLink({reuse:true})
const props=defineProps({loading:Boolean,network:Object,selection:Object,neighbors:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},thresholds:{type:Object,default:()=>({})},alarms:{type:Array,default:()=>[]}})
const thresholdEntries=computed(()=>[['危险界限','#dc2626',props.thresholds.redSf??props.thresholds.red_sf],['警告界限','#ea580c',props.thresholds.orangeSf??props.thresholds.orange_sf],['关注界限','#ca8a04',props.thresholds.yellowSf??props.thresholds.yellow_sf]].filter(([, ,v])=>v!=null&&Number.isFinite(Number(v))).map(([label,color,value])=>({label,color,value})))
const openSections=ref(['scan','sf','cylinder','projection'])
const methodPage=ref(1),scanPage=ref(1),scanLimit=ref(20),sfChart=ref(),chartError=ref('');let P,disposed=false,revision=0,resizeObserver
const emit=defineEmits(['visibility-change','scan-select'])
const localSelection=ref(null),selectedScan=computed(()=>props.selection===undefined?localSelection.value:props.selection)
function selectScan(selection){if(!selection)return;const value={...selection};localSelection.value=value;emit('scan-select',value);refreshCharts()}
function selectTableRow(row){const pair=chartPairs.value.find(p=>scanPairKey(p)===scanPairKey({...row,scan_method:row.distance_method}))||rows.value.find(p=>scanPairKey(p)===scanPairKey({...row,scan_method:row.distance_method}));if(pair)selectScan(scanSelection(pair,row))}
function selectTrajectoryPoint(point){
 const pair=chartPairs.value.find(p=>String(p.neighbor_survey_version_id)===String(point.survey_version_id))||chartPairs.value.find(p=>scanPairKey(p)===selectedScan.value?.pair_key)||chartPairs.value[0]
 if(!pair)return
 const profile=point.role==='NEIGHBOR'?(pair.profile||[]).map(r=>({...r,md:r.neighbor_md,_source:r})):pair.profile
 const row=nearestScanRow(profile,point.md);if(row)selectScan(scanSelection(pair,row._source||row))
}


const {configForm,wellGroupId}=useDrillingContext(),unitPolicy=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const lengthUnit=computed(()=>unitLabel(displayUnit('length',unitPolicy.value)))
const length=value=>value==null?null:displayQuantity(Number(value),'length',unitPolicy.value)
const lengthText=value=>`${fmt(length(value))} ${lengthUnit.value}`
const rows=computed(()=>props.network?.results||props.network?.pairs||[])
const methodRows=computed(()=>rows.value.flatMap(pair=>(pair.scan_methods||[{method:pair.error_model?.distance_method||'closest',status:'COMPLETED',min_distance:pair.min_distance,reference_md:pair.reference_md,neighbor_md:pair.neighbor_md,sf:pair.sf}]).map(method=>({...method,neighbor_name:name(pair)}))))
const branchPairs=computed(()=>rows.value.filter(p=>['VERIFIED_SHARED_PREFIX','UNCONFIRMED_SHARED_PREFIX'].includes(p.branch_evaluation?.status)))
const pairKey=p=>String(p.neighbor_survey_version_id??p.neighbor_well_id??p.wellbore_id??'pair')
const loadedPairs=ref([]),remoteRows=ref([]),remoteTotal=ref(0)
const profileLoading=ref(false),tableLoading=ref(false)
const remote=computed(()=>!!props.network?.task_id&&rows.value.some(p=>Array.isArray(p.profile_blocks)))
const scanName=pair=>`${name(pair)} · ${distanceMethodNames[pair.scan_method]||''}`
const chartPairs=computed(()=>(remote.value?loadedPairs.value:rows.value).flatMap(pair=>{const methods=[...new Set((pair.profile||[]).map(r=>r.distance_method||'closest'))];return methods.map(method=>({...pair,scan_method:method,profile:pair.profile.filter(r=>(r.distance_method||'closest')===method)}))}).filter(p=>p.profile?.length))
function initializeSelection(pairs){if(!pairs.length)return;const previous=selectedScan.value,pair=pairs.find(p=>scanPairKey(p)===previous?.pair_key)||pairs[0];const row=previous?nearestScanRow(pair.profile,previous.md):(pair.profile||[]).reduce((best,r)=>!best||(r.sf??r.operating_sf)!=null&&Number(r.sf??r.operating_sf)<Number(best.sf??best.operating_sf??Infinity)?r:best,null);if(row)selectScan(scanSelection(pair,row))}
watch(chartPairs,initializeSelection)
let detailRequest=0,tableRequest=0
async function loadProfiles(){
 const current=++detailRequest;loadedPairs.value=[];profileLoading.value=false;chartError.value=''
 if(!remote.value||disposed)return
 const taskId=props.network.task_id,field=wellGroupId.value,summaries=[...rows.value],results=new Array(summaries.length);let cursor=0,failed=0
 profileLoading.value=true
 const valid=()=>current===detailRequest&&!disposed
 async function worker(){
  while(valid()&&cursor<summaries.length){
   const index=cursor++,summary=summaries[index]
   try{const pair=await request({url:`/api/drilling/well-groups/${field}/automation/collision-profile`,params:{taskId,surveyVersionId:summary.neighbor_survey_version_id},silentError:true});if(valid())results[index]={...summary,...pair}}
   catch{if(valid())failed++}
  }
 }
 await Promise.all(Array.from({length:Math.min(3,summaries.length)},worker))
 if(valid()){loadedPairs.value=results.filter(Boolean);profileLoading.value=false;if(failed)chartError.value=`${failed} 个井眼的安全系数曲线读取失败`;refreshCharts()}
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
const name=p=>{if(p.neighbor_name)return p.neighbor_name;if(p.scope==='REFERENCE')return '正钻井眼';const n=neighborForScan(props.neighbors,p);return n?`${n.well_code||n.well_name||'邻井'} / ${n.wellbore_name||n.wellbore_code||''}`:`邻井 ${p.neighbor_well_id||''}`}
const reportProfiles=computed(()=>rows.value.map(pair=>{
 const profile=Array.isArray(pair.profile)?pair.profile:[]
 const center=profile.filter(row=>Number.isFinite(Number(row.center_distance))&&Number(row.center_distance)<=Number(props.thresholds.redDistance??props.thresholds.red_distance??5))
 const sf=profile.filter(row=>Number.isFinite(Number(row.sf??row.operating_sf))&&Number(row.sf??row.operating_sf)<=Number(props.thresholds.redSf??props.thresholds.red_sf??1.5))
 const selected=[...center,...sf]
 if(!center.length&&profile.length)selected.push(profile.reduce((a,b)=>Number(b.center_distance)<Number(a.center_distance)?b:a,profile[0]))
 if(!sf.length&&profile.length)selected.push(profile.reduce((a,b)=>Number(b.sf??b.operating_sf)<Number(a.sf??a.operating_sf)?b:a,profile[0]))
 const seen=new Set();return {...pair,profile:selected.filter(row=>{const key=`${row.md}|${row.neighbor_md}|${row.distance_method}`;if(seen.has(key))return false;seen.add(key);return true})}
}))
const filteredScanTotal=computed(()=>remote.value?remoteTotal.value:reportProfiles.value.reduce((total,pair)=>total+(pair.profile?.length||0),0))
// Slice profiles before creating table rows: a full-field scan can contain
// hundreds of thousands of points, but only one page belongs in the DOM.
const scanRows=computed(()=>{
 if(remote.value)return remoteRows.value
 const start=(scanPage.value-1)*scanLimit.value,end=start+scanLimit.value,result=[];let offset=0
 for(const pair of reportProfiles.value){const profile=pair.profile||[],next=offset+profile.length;if(next>start&&offset<end)for(const row of profile.slice(Math.max(0,start-offset),Math.min(profile.length,end-offset)))result.push({...row,neighbor_survey_version_id:pair.neighbor_survey_version_id,neighbor_well_id:pair.neighbor_well_id,neighbor_name:name(pair)});offset=next;if(offset>=end)break}
 return result
})
function focusProfile(){
 const target=referenceFocusPoint(props.trajectories),el=sfChart.value,profile=chartPairs.value.flatMap(pair=>pair.profile||[])
 if(!P||!target||!el?._fullLayout||!profile.length)return
 const local=profile.filter(r=>Math.abs(r.md-target.md)<=50)
 if(!local.length)return
 const values=local.map(r=>Number(r.sf??r.operating_sf)).filter(Number.isFinite)
 if(!values.length)return
 const lo=Math.min(...values),hi=Math.max(...values),pad=Math.max(.1,(hi-lo)*.1)
 P.relayout(el,{'xaxis.range':[length(target.md-50),length(target.md+50)],'yaxis.range':[Math.max(0,lo-pad),hi+pad]})
}
async function renderCharts(){
 const pairs=chartPairs.value,sfTarget=sfChart.value,current=revision;if(!pairs.length||!sfTarget)return
 const valid=()=>!disposed&&current===revision&&sfTarget.isConnected
 try{P=P||await loadPlotly();if(!valid())return;const palette=chartPalette()
  const shapes=[]
  for(const {value,color} of thresholdEntries.value)shapes.push({type:'line',x0:0,x1:1,xref:'paper',y0:Number(value),y1:Number(value),line:{color,dash:'dash',width:1}})
  if(selectedScan.value)shapes.push({type:'line',xref:'x',yref:'paper',x0:length(selectedScan.value.md),x1:length(selectedScan.value.md),y0:0,y1:1,line:{color:'#0d9488',dash:'dot',width:2}})
  const sfTraces=pairs.map((pair,index)=>{
   const profile=pair.profile||[],track=props.trajectories.find(t=>String(t.survey_version_id)===String(pair.neighbor_survey_version_id))
   return {visible:track&&props.hidden.includes(String(track.id))?'legendonly':true,x:profile.map(r=>length(r.md)),y:profile.map(r=>(r.sf??r.operating_sf)==null?null:Number(r.sf??r.operating_sf)),name:`${name(pair)} · ${distanceMethodNames[pair.scan_method]||''}`,uid:scanPairKey(pair),type:'scatter',mode:profile.length===1?'lines+markers':'lines',line:{color:neighborCurveColor(index),width:2.2},customdata:profile.map(r=>[length(r.neighbor_md),length(r.center_distance),r.risk_level,scanPairKey(pair),r.md]),hovertemplate:`测深 %{x:.2f} ${lengthUnit.value}<br>分离系数 %{y:.3f}<br>邻井测深 %{customdata[0]:.2f} ${lengthUnit.value}<br>中心距 %{customdata[1]:.3f} ${lengthUnit.value}<extra>%{fullData.name}</extra>`}
  })
  await P.react(sfTarget,sfTraces,{paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{color:palette.text,size:11},xaxis:{title:{text:`测深（${lengthUnit.value}）`,standoff:14},automargin:true,showgrid:props.grid,gridcolor:palette.border},yaxis:{title:{text:'分离系数',standoff:12},automargin:true,showgrid:props.grid,gridcolor:palette.border, rangemode:'tozero'},shapes,showlegend:props.legend,legend:{orientation:'h',y:-.25,yanchor:'top',itemclick:'toggle',itemdoubleclick:'toggleothers'},uirevision:`${props.network?.task_id||'collision'}-${lengthUnit.value}`,margin:{l:65,r:25,t:20,b:110}},{...plotConfig,modeBarButtons:[['toImage'],['zoom2d','pan2d','zoomIn2d','zoomOut2d',{name:'聚焦局部',icon:P.Icons.zoom_plus,click:focusProfile},{name:'重置全井视图',icon:P.Icons.home||P.Icons.autoscale,click:()=>P.relayout(sfTarget,{'xaxis.autorange':true,'yaxis.autorange':true})}]]})
  if(!valid()){P.purge(sfTarget);return}
  sfTarget.removeAllListeners?.('plotly_click');sfTarget.on('plotly_click',event=>{const data=event.points?.[0]?.customdata,pair=pairs.find(p=>scanPairKey(p)===data?.[3]);if(pair){const row=nearestScanRow(pair.profile,data[4]);selectScan(scanSelection(pair,row))}})

  sfTarget.removeAllListeners?.('plotly_legendclick');sfTarget.removeAllListeners?.('plotly_legenddoubleclick')
  const toggle=(event,isolate)=>{const pair=pairs[event.curveNumber],track=props.trajectories.find(t=>String(t.survey_version_id)===String(pair?.neighbor_survey_version_id));if(!track)return;const ids=[String(track.id)];if(isolate)for(const t of props.trajectories)if(t.kind!=='NEIGHBOR')ids.push(String(t.id));emit('visibility-change',legendVisibility(props.hidden,ids,isolate,props.trajectories.map(t=>String(t.id))));return false}
  sfTarget.on('plotly_legendclick',event=>toggle(event,false));sfTarget.on('plotly_legenddoubleclick',event=>toggle(event,true))
  resizeObserver?.disconnect()
  resizeObserver=new ResizeObserver(()=>{for(const element of [sfChart.value])if(!disposed&&element?.clientWidth&&element?._fullLayout)P.Plots.resize(element)})
  resizeObserver.observe(sfTarget)
 }catch(e){if(!disposed)chartError.value='防碰图形加载失败：'+e.message}
}
const renderer=createPlotScheduler(async()=>{await nextTick();if(!disposed)await renderCharts()},{onError:e=>{chartError.value='防碰图形加载失败：'+e.message}})
function refreshCharts(){renderer.request()}
watch(()=>props.network,()=>{scanPage.value=1;localSelection.value=null;loadProfiles();refreshCharts()},{immediate:true})
watch([()=>props.network?.task_id,scanPage,scanLimit],loadScanPage,{immediate:true})
watch([chartPairs,()=>props.trajectories,()=>props.hidden,()=>props.grid,()=>props.legend,()=>props.thresholds],refreshCharts)
watch(()=>props.selection,refreshCharts)
watch(unitPolicy,refreshCharts,{deep:true})
onMounted(()=>{initializeSelection(chartPairs.value);refreshCharts()})
function releaseCharts(){disposed=true;revision++;detailRequest++;tableRequest++;loadedPairs.value=[];remoteRows.value=[];resizeObserver?.disconnect();if(P){if(sfChart.value?._fullLayout)P.purge(sfChart.value);}}
onActivated(()=>{disposed=false;loadProfiles();loadScanPage();refreshCharts()})
onDeactivated(releaseCharts)
onBeforeUnmount(()=>{renderer.dispose();releaseCharts()})
</script>
<style scoped>
.collision-results :deep(.selected-scan-row){--el-table-tr-bg-color:var(--el-color-primary-light-9)}.collision-results{min-width:0;max-width:100%;width:100%}.threshold-legend{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;padding:4px 0}.threshold-legend span{display:inline-flex;align-items:center;gap:6px}.threshold-legend i{width:24px;border-top:2px dashed}.collision-results :deep(.el-table .cell){overflow-wrap:anywhere;white-space:normal}.collision-results :deep(.pagination-container){height:auto;min-height:42px;overflow-x:auto}.chart-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;color:var(--el-text-color-secondary)}.curve-chart{height:420px;min-width:0}.projection-chart{height:320px;min-width:0}.el-collapse{margin-top:12px}.el-select{max-width:100%}
</style>
