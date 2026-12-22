<template>
 <div class="collision-results">
  <el-descriptions :column="2" border>
   <el-descriptions-item label="状态">{{loading?'正在计算':network?.input_is_current===false?'历史结果待核验':({COMPLETED:'评价完成',INCOMPLETE:'评价未完成'}[network?.status]||'未执行')}}</el-descriptions-item>
   <el-descriptions-item label="井筒中心距计算">{{methodLabel('distance_method')}}</el-descriptions-item>
   <el-descriptions-item label="分离系数计算方法">{{methodLabel('sf_calculation_method')}}</el-descriptions-item>
   <el-descriptions-item label="分离系数公式模型">{{methodLabel('sf_formula_model')}}</el-descriptions-item>
   <el-descriptions-item label="最小中心距">{{lengthText(network?.min_distance??network?.minimum_distance)}}</el-descriptions-item>
   <el-descriptions-item label="最小 SF">{{separationValueText(network?.minimum_sf,network?.sf_status)}}</el-descriptions-item>
   <el-descriptions-item v-if="branchPairs.length" label="分支井处理" :span="2"><p v-for="pair in branchPairs" :key="pairKey(pair)">{{name(pair)}}：{{pair.branch_evaluation.status==='VERIFIED_SHARED_PREFIX'?`${pair.branch_evaluation.evidence_kind==='IDENTICAL_CONFIRMED_SURVEY_HISTORY'?'依据原件完全一致的测斜历史核验公共段':'依据原件分支关系核验公共段'} 测深 ${lengthText(pair.branch_evaluation.from_md)}～${lengthText(pair.branch_evaluation.through_md)}，仅排除公共段之间的自身比较；连接点和分支回靠仍按风险阈值评价`:pair.branch_evaluation.reason}}</p></el-descriptions-item>
  </el-descriptions>
  <el-collapse v-model="openSections" @change="refreshCharts">
   <el-collapse-item v-if="!reportMode" title="井轨道防碰扫描数据" name="scan">
    <el-table v-loading="tableLoading" :data="scanRows" :row-class-name="({row})=>selectedScan&&Number(row.md)===selectedScan.md&&scanPairKey({...row,scan_method:row.distance_method||'closest'})===selectedScan.pair_key?'selected-scan-row':''" highlight-current-row @row-click="selectTableRow" border stripe max-height="360" style="width:100%;min-width:0" empty-text="暂无防碰扫描数据">
     <el-table-column label="序号" fixed="left" width="72" align="center"><template #default="s">{{(scanPage-1)*scanLimit+s.$index+1}}</template></el-table-column>
     <el-table-column prop="neighbor_name" label="井号 / 井眼" fixed="left" min-width="180" show-overflow-tooltip/>
     <el-table-column label="扫描方法" width="120"><template #default="s">{{distanceMethodNames[s.row.distance_method]||'—'}}</template></el-table-column>
     <QuantityColumn prop="md" label="本井测深（m）" width="125"/>
     <QuantityColumn prop="neighbor_md" label="邻井测深（m）" width="145"/>
     <QuantityColumn prop="center_distance" label="两井间中心距离（m）" width="165"/>
     <el-table-column v-if="hasDiameter" label="正钻井井径" width="145"><template #default="{row}">{{diameterText(row,'reference')}}</template></el-table-column>
     <el-table-column v-if="hasDiameter" label="邻井井径" width="145"><template #default="{row}">{{diameterText(row,'neighbor')}}</template></el-table-column>
     <el-table-column prop="sf" label="分离系数" min-width="145"><template #default="s">{{separationValueText(s.row.sf,s.row.sf_status)}}</template></el-table-column>
     <QuantityColumn v-if="methodSelection.methods.sf_calculation_method==='ellipsoid_distance'" prop="sf_ellipsoid_clearance_m" quantity="center_distance" label="椭球最小间距（m）" width="155"/>
     <el-table-column prop="risk_level" label="风险等级" width="100"><template #default="s"><el-tag size="small" :style="riskStyle(s.row.risk_level)">{{riskName(s.row.risk_level)}}</el-tag></template></el-table-column>
    </el-table>
    <pagination v-if="filteredScanTotal" v-model:page="scanPage" v-model:limit="scanLimit" :total="filteredScanTotal" :page-sizes="[20,50,100]" />
    <el-alert v-if="tableError" :title="tableError" type="error" :closable="false" />
   </el-collapse-item>
   <el-collapse-item title="邻井防碰安全系数示意图" name="sf">
    <div class="chart-toolbar"><span>邻井 / 井眼 {{rows.length}} 个</span><span v-if="profileLoading">正在读取曲线</span></div>
    <div v-if="chartPairs.length" class="threshold-legend"><span v-for="entry in thresholdEntries" :key="entry.label"><i :style="{borderColor:entry.color}" />{{entry.label}} SF = {{entry.value}}</span></div>
    <div v-if="chartPairs.length" ref="sfChart" class="curve-chart" aria-label="邻井防碰安全系数示意图"/>
    <el-empty v-else :description="profileLoading?'正在读取安全系数曲线':'暂无安全系数曲线'" :image-size="48" />
    <el-alert v-if="chartError" :title="chartError" type="error" :closable="false" />
   </el-collapse-item>
   <el-collapse-item v-if="!reportMode" title="安全圆柱防碰扫描图" name="cylinder">
    <div v-if="chartPairs.length" ref="cylinderRegion" :class="{'cylinder-placeholder':!cylinderVisible}">
    <SafetyCylinderScan v-if="cylinderVisible" :pairs="chartPairs" :pair-label="scanName" :trajectories="trajectories" :selection="selectedScan" :thresholds="thresholds" :hidden="hidden" :grid="grid" :legend="legend" @select="selectScan" @visibility-change="emit('visibility-change',$event)"/>
    </div>
    <el-empty v-else :description="profileLoading?'正在读取扫描数据':'暂无安全圆柱扫描数据'" :image-size="48"/>
   </el-collapse-item>
   <SafetyCylinderScan v-if="reportMode&&chartPairs.length" ref="reportCylinder" report-mode :pairs="chartPairs" :pair-label="scanName" :trajectories="trajectories" :thresholds="thresholds"/>
   <el-collapse-item title="防碰井网水平投影图" name="projection">
    <TrajectoryPlot ref="projectionChart" v-if="rows.length||(reportMode&&trajectories.length)" class="projection-chart" aria-label="防碰井网水平投影图" :trajectories="trajectories" :hidden="hidden" :grid="grid" :legend="legend" :markers="false" :selection="selectedScan" :risk-segments="network?.risk_segments||[]" view="horizontal" @visibility-change="emit('visibility-change',$event)"/>
    <el-empty v-else description="执行防碰扫描后显示水平投影" :image-size="48" />
   </el-collapse-item>
  </el-collapse>
 </div>
</template>
<script setup>
import {collisionReportImage} from '@/utils/collisionReportImage'
import {needsStoredCollisionProfile} from '@/utils/collisionProfile'
import {collisionResultMethods,collisionResultMethodLabel} from '@/utils/collisionResultMethods'
import {displayQuantityConverter,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {neighborForScan} from '@/utils/neighborSelection'
import request from '@/utils/request'
import {ref,shallowRef,toRaw,computed,watch,nextTick,onMounted,onBeforeUnmount,onActivated,onDeactivated} from 'vue'
import SafetyCylinderScan from './SafetyCylinderScan.vue'
import {separationValueText,distanceMethodNames} from '@/utils/engineeringErrorModels'
import {provideTrajectoryLink} from '../composables/useTrajectoryLink'
import {scanPairKey,scanSelection,nearestScanRow} from '@/utils/collisionScanGeometry'
import {referenceFocusPoint} from '@/utils/trajectoryFocus'
import {loadPlotly,chartPalette,plotConfig,cartesianDragButtons,defaultCartesianDragMode} from '@/utils/plotlyRuntime'
import {riskColors,riskLabels} from '@/utils/trajectoryColors'
import {legendVisibility} from '@/utils/trajectoryRendering'
import {neighborCurveColor} from '@/utils/neighborCurveColors'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import {createPlotScheduler} from '@/utils/plotScheduler'
provideTrajectoryLink({reuse:true})
const props=defineProps({reportMode:Boolean,loading:Boolean,network:Object,selection:Object,profileCache:Object,neighbors:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},thresholds:{type:Object,default:()=>({})}})
const hasDiameter=computed(()=>['sfe','sfwpts'].includes(methodSelection.value.methods.sf_formula_model)&&scanRows.value.some(row=>row.reference_diameter_m!=null||row.neighbor_diameter_m!=null))
const diameterText=(row,side)=>row[side+'_diameter_m']==null?'—':`${Number(row[side+'_diameter_m']).toFixed(4)} m · ${row[side+'_diameter_source']==='MEASURED_PROFILE'?'实测曲线':'备用'}`
const thresholdEntries=computed(()=>[['危险界限','#dc2626',props.thresholds.redSf??props.thresholds.red_sf],['警告界限','#ea580c',props.thresholds.orangeSf??props.thresholds.orange_sf],['关注界限','#ca8a04',props.thresholds.yellowSf??props.thresholds.yellow_sf]].filter(([, ,v])=>v!=null&&Number.isFinite(Number(v))).map(([label,color,value])=>({label,color,value})))
const openSections=ref(['scan'])
const cylinderRegion=ref(),cylinderVisible=ref(false),active=ref(true)
watch([cylinderRegion,()=>openSections.value.includes('cylinder'),active],([region,open,isActive],_,clean)=>{
 if(!region||!open||!isActive){cylinderVisible.value=false;return}
 const observer=new IntersectionObserver(entries=>{
  if(entries.some(entry=>entry.isIntersecting)){cylinderVisible.value=true;observer.disconnect()}
 },{rootMargin:'180px'})
 observer.observe(region);clean(()=>observer.disconnect())
},{flush:'post'})
const projectionChart=ref(),reportCylinder=ref(),scanPage=ref(1),scanLimit=ref(20),sfChart=ref(),chartError=ref('');let P,disposed=false,revision=0,resizeObserver
const emit=defineEmits(['visibility-change','scan-select'])
const localSelection=ref(null),selectedScan=computed(()=>props.selection===undefined?localSelection.value:props.selection)
function selectScan(selection){if(!selection)return;const value={...selection};localSelection.value=value;emit('scan-select',value);refreshCharts()}
function selectTableRow(row){
 const scan_method=row.distance_method||'closest',key=scanPairKey({...row,scan_method})
 const pair=chartPairs.value.find(p=>scanPairKey(p)===key)||rows.value.find(p=>scanPairKey(p)===scanPairKey(row))
 if(pair)selectScan(scanSelection({...pair,scan_method},row))
}

const {configForm,wellGroupId}=useDrillingContext(),unitPolicy=computed(()=>configForm.algorithmDefaults.quantityUnits||{})
const lengthUnit=computed(()=>unitLabel(displayUnit('length',unitPolicy.value)))
const lengthConverter=computed(()=>displayQuantityConverter('length',unitPolicy.value))
const length=value=>value==null?null:lengthConverter.value(Number(value))
const lengthText=value=>`${fmt(length(value))} ${lengthUnit.value}`
const rows=computed(()=>props.network?.results||props.network?.pairs||[])
const branchPairs=computed(()=>rows.value.filter(p=>['VERIFIED_SHARED_PREFIX','UNCONFIRMED_SHARED_PREFIX'].includes(p.branch_evaluation?.status)))
const pairKey=p=>String(p.neighbor_survey_version_id??p.neighbor_well_id??p.wellbore_id??'pair')
const loadedPairs=shallowRef([]),remoteRows=shallowRef([]),remoteTotal=ref(0)
const methodSelection=computed(()=>collisionResultMethods(props.network,undefined,loadedPairs.value))
const methodLabel=key=>collisionResultMethodLabel(props.network,methodSelection.value,key)
const profileLoading=ref(false),tableLoading=ref(false),tableError=ref('')
// Export supplies a complete frozen profile, optionally restricted to the daily MD interval.
const remote=computed(()=>!props.reportMode&&!!props.network?.task_id&&rows.value.some(needsStoredCollisionProfile))
// Metadata updates (for example the timing) do not change a stored task's profiles.
const taskKey=computed(()=>active.value&&remote.value?`${wellGroupId.value}/${props.network.task_id}`:null)
const detailKey=computed(()=>taskKey.value&&(props.reportMode||openSections.value.includes('sf')||openSections.value.includes('cylinder'))?taskKey.value:null)
const scanName=pair=>`${name(pair)} · ${distanceMethodNames[pair.scan_method]||''}`
const chartPairs=computed(()=>(remote.value?loadedPairs.value:rows.value).flatMap(value=>{
 const pair=toRaw(value),methods=new Map()
 for(const row of pair.profile||[]){
  const method=row.distance_method||'closest'
  if(!methods.has(method))methods.set(method,[])
  methods.get(method).push(row)
 }
 return Array.from(methods,([scan_method,profile])=>({...pair,scan_method,profile}))
}))
function initializeSelection(pairs){const previous=selectedScan.value;if(!previous)return;const pair=pairs.find(p=>scanPairKey(p)===previous.pair_key),row=pair&&nearestScanRow(pair.profile,previous.md);if(row)selectScan(scanSelection(pair,row))}
watch(chartPairs,initializeSelection)
watch(detailKey,async(key,_,clean)=>{
 loadedPairs.value=[];profileLoading.value=!!key;chartError.value=''
 if(!key)return
 const cache=props.profileCache
 if(cache?.key===key){loadedPairs.value=cache.pairs;profileLoading.value=false;return}
 const controller=new AbortController();clean(()=>controller.abort())
 const {signal}=controller,[field,taskId]=key.split('/'),summaries=rows.value,results=new Array(summaries.length);let cursor=0,failed=0
 async function worker(){
  while(!signal.aborted&&cursor<summaries.length){
   const index=cursor++,summary=toRaw(summaries[index])
   try{
    if(Array.isArray(summary.profile)&&!needsStoredCollisionProfile(summary)){results[index]=summary;continue}
    const data=await request({url:`/api/drilling/well-groups/${field}/automation/collision-profile`,params:{taskId,surveyVersionId:summary.neighbor_survey_version_id,chart:true},signal,silentError:true})
    if(signal.aborted)continue
    const {profile_columns:columns,profile_values:values,profile}=data
    if(Array.isArray(columns)&&Array.isArray(values)){
     results[index]={...summary,profile:values.map(row=>{
      const point={};for(let i=0;i<columns.length;i++)point[columns[i]]=row[i];return point
     })}
    }else if(Array.isArray(profile))results[index]={...summary,...data}
    else throw Error('防碰曲线数据无效')
   }catch{if(!signal.aborted)failed++}
  }
 }
 await Promise.all(Array.from({length:Math.min(3,summaries.length)},worker))
 if(!signal.aborted){
  loadedPairs.value=results.filter(Boolean);profileLoading.value=false
  if(failed)chartError.value=`${failed} 个井眼的安全系数曲线读取失败`
  // Reopening the same task can reuse its projected rows. Keep only one
  // task in this workspace; exceptionally large results are not retained.
  else if(cache&&results.reduce((n,pair)=>n+(pair.profile?.length||0),0)<=500000){cache.key=key;cache.pairs=results}
 }
},{immediate:true})
watch(()=>remote.value?detailKey.value:props.network,()=>{scanPage.value=1;localSelection.value=null})
watch([taskKey,scanPage,scanLimit],async([key,page,limit],[previous],clean)=>{
 tableLoading.value=!!key;tableError.value='';remoteRows.value=[]
 if(key!==previous)remoteTotal.value=0
 if(!key)return
 const controller=new AbortController();clean(()=>controller.abort())
 const {signal}=controller,[field,taskId]=key.split('/')
 try{
  const data=await request({url:`/api/drilling/well-groups/${field}/automation/collision-rows`,params:{taskId,page,limit},signal,silentError:true})
  if(!signal.aborted){remoteRows.value=data.rows.map(row=>({...row,neighbor_name:name(row)}));remoteTotal.value=data.total}
 }catch(error){if(!signal.aborted)tableError.value=error.message||'防碰扫描表读取失败'}
 finally{if(!signal.aborted)tableLoading.value=false}
},{immediate:true})
const fmt=(v,precision=3)=>v==null||!Number.isFinite(Number(v))?'—':Number(v).toFixed(precision)
const riskName=v=>riskLabels[v]||({GREEN:'安全'}[v]||v||'—')
const riskStyle=v=>({color:riskColors[v]||riskColors.BLUE,borderColor:riskColors[v]||riskColors.BLUE})
const name=p=>{if(p.neighbor_name)return p.neighbor_name;if(p.scope==='REFERENCE')return '正钻井眼';const n=neighborForScan(props.neighbors,p);return n?`${n.well_code||n.well_name||'邻井'} / ${n.wellbore_name||n.wellbore_code||''}`:`邻井 ${p.neighbor_well_id||''}`}
const reportProfiles=computed(()=>(remote.value?loadedPairs.value:rows.value).map(pair=>{
 const methods=new Map()
 for(const row of pair.profile||[]){
  const key=props.reportMode?(row.distance_method||'closest'):''
  if(!methods.has(key))methods.set(key,[])
  methods.get(key).push(row)
 }
 const centerLimit=Number(props.thresholds.redDistance??props.thresholds.red_distance??5),sfLimit=Number(props.thresholds.yellowSf??props.thresholds.yellow_sf??2.5)
 const selected=[],seen=new Set(),add=row=>{const key=`${row.md}|${row.neighbor_md}|${row.distance_method}`;if(!seen.has(key)){seen.add(key);selected.push(row)}}
 for(const profile of methods.values()){
  let nearest=null,lowest=null
  const centers=[],factors=[]
  for(const row of profile){
   const distance=row.center_distance,sf=row.sf??row.operating_sf
   if(distance!=null&&Number.isFinite(Number(distance))){if(distance<=centerLimit)centers.push(row);if(!nearest||Number(distance)<Number(nearest.center_distance))nearest=row}
   if(sf!=null&&Number.isFinite(Number(sf))){if(sf<=sfLimit)factors.push(row);if(!lowest||Number(sf)<Number(lowest.sf??lowest.operating_sf))lowest=row}
  }
  for(const row of centers)add(row)
  for(const row of factors)add(row)
  if(!centers.length&&nearest)add(nearest)
  if(!factors.length&&lowest)add(lowest)
 }
 return {...pair,profile:selected}
}))
async function reportSnapshot(scanSourceRows){
 await nextTick();await renderer.whenIdle();await projectionChart.value?.whenRendered?.()
 if(profileLoading.value||chartError.value)throw Error(chartError.value||'防碰曲线尚未读取完成')
 const images={}
 if(sfChart.value?._fullLayout&&sfTraces.value.some(trace=>trace.y.some(Number.isFinite)))images.sf=await collisionReportImage(P,sfChart.value)
 const cylinder=await reportCylinder.value?.imageData()
 if(cylinder)images.cylinder=cylinder
 if(projectionChart.value&&props.trajectories.some(track=>track.points?.length))images.horizontal=await projectionChart.value.imageData('png',{collisionReport:true})
 const sourceRows=Array.isArray(scanSourceRows)?scanSourceRows:reportProfiles.value.flatMap(pair=>pair.profile.map(row=>({...row,neighbor_name:name(pair)})))
 const scan_rows=sourceRows.map((row,index)=>({sequence:index+1,neighbor_name:row.neighbor_name||name(row),distance_method:row.distance_method||'closest',md:row.md,neighbor_md:row.neighbor_md,center_distance:row.center_distance,sf:row.sf??row.operating_sf,risk_level:row.risk_level??row.operating_risk_level}))
 const fields=['md','neighbor_md','center_distance'],policy=unitPolicy.value
 const convert=fields.map(key=>displayQuantityConverter(key,policy))
 return {report_images:images,report_length_unit:lengthUnit.value,report_column_units:Object.fromEntries(fields.map(key=>[key,unitLabel(displayUnit(key,policy))])),report_scan_rows:scan_rows.map(row=>({...row,md:convert[0](row.md??null),neighbor_md:convert[1](row.neighbor_md??null),center_distance:convert[2](row.center_distance??null)}))}
}
defineExpose({reportSnapshot})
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
 const target=referenceFocusPoint(props.trajectories),el=sfChart.value
 if(!P||!target||!el?._fullLayout)return
 let lo=Infinity,hi=-Infinity
 for(const {profile} of chartPairs.value)for(const row of profile){
  const value=row.sf??row.operating_sf
  if(Math.abs(row.md-target.md)>50||value==null||!Number.isFinite(Number(value)))continue
  lo=Math.min(lo,Number(value));hi=Math.max(hi,Number(value))
 }
 if(!Number.isFinite(lo))return
 const pad=Math.max(.1,(hi-lo)*.1)
 P.relayout(el,{'xaxis.range':[length(target.md-50),length(target.md+50)],'yaxis.range':[Math.max(0,lo-pad),hi+pad]})
}
const sfTraces=computed(()=>{
 const tracks=new Map(props.trajectories.map(t=>[String(t.survey_version_id),t]))
 return chartPairs.value.map((pair,index)=>{
   const profile=pair.profile||[],track=tracks.get(String(pair.neighbor_survey_version_id))
   return {visible:track&&props.hidden.includes(String(track.id))?'legendonly':true,x:profile.map(r=>length(r.md)),y:profile.map(r=>(r.sf??r.operating_sf)==null?null:Number(r.sf??r.operating_sf)),name:`${name(pair)} · ${distanceMethodNames[pair.scan_method]||''}`,uid:scanPairKey(pair),type:'scatter',mode:profile.length===1?'lines+markers':'lines',line:{color:neighborCurveColor(index),width:2.2},customdata:profile.map(r=>[length(r.neighbor_md),length(r.center_distance)]),hovertemplate:`测深 %{x:.2f} ${lengthUnit.value}<br>分离系数 %{y:.3f}<br>邻井测深 %{customdata[0]:.2f} ${lengthUnit.value}<br>中心距 %{customdata[1]:.3f} ${lengthUnit.value}<extra>%{fullData.name}</extra>`}
  })
})
let sfRenderState
async function renderCharts(){
 const pairs=chartPairs.value,sfTarget=sfChart.value,current=revision;if(!pairs.length||!sfTarget)return
 const valid=()=>!disposed&&current===revision&&sfTarget.isConnected
 try{P=P||await loadPlotly();if(!valid())return;const palette=chartPalette()
  const shapes=[]
  for(const {value,color} of thresholdEntries.value)shapes.push({type:'line',x0:0,x1:1,xref:'paper',y0:Number(value),y1:Number(value),line:{color,dash:'dash',width:1}})
  const md=selectedScan.value?.md
  if(md!=null)shapes.push({type:'line',xref:'x',yref:'paper',x0:length(md),x1:length(md),y0:0,y1:1,line:{color:'#0d9488',dash:'dot',width:2}})
  const traces=sfTraces.value,options=[sfTarget,traces,props.grid,props.legend,thresholdEntries.value,palette.background,palette.text,palette.border,props.network?.task_id,lengthUnit.value]
  if(sfRenderState?.options.every((value,index)=>value===options[index])&&sfTarget._fullLayout){
   if(sfRenderState.md!==md){await P.relayout(sfTarget,{shapes});sfRenderState.md=md}
   return
  }
  await P.react(sfTarget,traces,{dragmode:sfTarget.layout?.dragmode??defaultCartesianDragMode,meta:sfTarget.layout?.meta,paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{color:palette.text,size:11},xaxis:{title:{text:`测深（${lengthUnit.value}）`,standoff:14},automargin:true,showgrid:props.grid,gridcolor:palette.border},yaxis:{title:{text:'分离系数',standoff:12},automargin:true,showgrid:props.grid,gridcolor:palette.border, rangemode:'tozero'},shapes,showlegend:props.legend,legend:{orientation:'h',y:-.25,yanchor:'top',itemclick:'toggle',itemdoubleclick:'toggleothers'},uirevision:`${props.network?.task_id||'collision'}-${lengthUnit.value}`,margin:{l:65,r:25,t:20,b:110}},{...plotConfig,modeBarButtons:[['toImage'],[...cartesianDragButtons(P),'zoomIn2d','zoomOut2d',{name:'聚焦局部',icon:P.Icons.zoom_plus,click:focusProfile},{name:'重置全井视图',icon:P.Icons.home||P.Icons.autoscale,click:()=>P.relayout(sfTarget,{'xaxis.autorange':true,'yaxis.autorange':true})}]]})
  if(!valid()){if(sfTarget._fullLayout)P.purge(sfTarget);return}
  sfRenderState={options,md}
  sfTarget.removeAllListeners?.('plotly_click');sfTarget.on('plotly_click',event=>{const point=event.points?.[0],pair=pairs[point?.curveNumber];if(pair)selectScan(scanSelection(pair,pair.profile[point.pointNumber]))})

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
watch([chartPairs,()=>props.trajectories,()=>props.hidden,()=>props.grid,()=>props.legend,()=>props.thresholds],refreshCharts)
watch(()=>props.selection,refreshCharts)
watch(unitPolicy,refreshCharts,{deep:true})
watch(sfChart,(target,previous)=>{if(previous&&previous!==target){sfRenderState=undefined;resizeObserver?.disconnect();if(previous._fullLayout)P?.purge(previous)}},{flush:'post'})
onMounted(()=>{initializeSelection(chartPairs.value);refreshCharts()})
function releaseCharts(){disposed=true;active.value=false;cylinderVisible.value=false;sfRenderState=undefined;revision++;resizeObserver?.disconnect();if(sfChart.value?._fullLayout)P?.purge(sfChart.value)}
onActivated(()=>{disposed=false;active.value=true;refreshCharts()})
onDeactivated(releaseCharts)
onBeforeUnmount(()=>{renderer.dispose();releaseCharts()})
</script>
<style scoped>
.collision-results :deep(.selected-scan-row){--el-table-tr-bg-color:var(--el-color-primary-light-9)}.collision-results{min-width:0;max-width:100%;width:100%}.threshold-legend{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;padding:4px 0}.threshold-legend span{display:inline-flex;align-items:center;gap:6px}.threshold-legend i{width:24px;border-top:2px dashed}.collision-results :deep(.el-table .cell){overflow-wrap:anywhere;white-space:normal}.collision-results :deep(.pagination-container){height:auto;min-height:42px;overflow-x:auto}.chart-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;color:var(--el-text-color-secondary)}.cylinder-placeholder{min-height:500px}.curve-chart{height:420px;min-width:0}.projection-chart{height:320px;min-width:0}.el-collapse{margin-top:12px}.el-select{max-width:100%}
</style>
