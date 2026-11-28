<template>
 <div class="collision-results">
  <el-descriptions :column="2" border>
   <el-descriptions-item label="状态">{{loading?'正在计算':({COMPLETED:'评价完成',INCOMPLETE:'评价未完成'}[network?.status]||'未执行')}}</el-descriptions-item>
   <el-descriptions-item label="评价方法">井间距法 + 分离系数法</el-descriptions-item>
   <el-descriptions-item label="最小中心距">{{fmt(network?.min_distance??network?.minimum_distance)}} m</el-descriptions-item>
   <el-descriptions-item label="最小 SF">{{fmt(network?.minimum_sf)}}</el-descriptions-item>
  </el-descriptions>
  <el-collapse :model-value="['scan','sf','projection']" @change="refreshCharts">
   <el-collapse-item title="井轨道防碰扫描数据" name="scan">
    <el-table :data="scanRows" border stripe max-height="360" style="min-width:1420px" empty-text="暂无防碰扫描数据">
     <el-table-column label="序号" width="72" align="center"><template #default="s">{{(scanPage-1)*scanLimit+s.$index+1}}</template></el-table-column>
     <el-table-column prop="neighbor_name" label="井号 / 井眼" min-width="180"/>
     <el-table-column prop="md" label="本井井深（m）" width="125"><template #default="s">{{fmt(s.row.md,2)}}</template></el-table-column>
     <el-table-column prop="neighbor_md" label="邻井钻井井深（m）" width="145"><template #default="s">{{fmt(s.row.neighbor_md,2)}}</template></el-table-column>
     <el-table-column prop="center_distance" label="两井间中心距离（m）" width="165"><template #default="s">{{fmt(s.row.center_distance,2)}}</template></el-table-column>
     <el-table-column prop="horizontal_distance" label="水平投影距（m）" width="145"><template #default="s">{{fmt(s.row.horizontal_distance,2)}}</template></el-table-column>
     <el-table-column prop="normal_distance" label="法面投影距（m）" width="145"><template #default="s">{{fmt(s.row.normal_distance,2)}}</template></el-table-column>
     <el-table-column prop="distance_d" label="公式距离 D（m）" width="145"><template #default="s">{{fmt(s.row.distance_d,2)}}</template></el-table-column>
     <el-table-column prop="reference_radius" label="本井 r₁（m）" width="125"><template #default="s">{{fmt(s.row.reference_radius,2)}}</template></el-table-column>
     <el-table-column prop="neighbor_radius" label="邻井 r₂（m）" width="125"><template #default="s">{{fmt(s.row.neighbor_radius,2)}}</template></el-table-column>
     <el-table-column prop="error_envelope_radius" label="误差包络（m）" width="130"><template #default="s">{{fmt(s.row.error_envelope_radius,2)}}</template></el-table-column>
     <el-table-column prop="net_distance" label="净距（m）" width="110"><template #default="s">{{fmt(s.row.net_distance,2)}}</template></el-table-column>
     <el-table-column prop="sf" label="分离系数" width="110"><template #default="s">{{fmt(s.row.sf)}}</template></el-table-column>
     <el-table-column prop="risk_level" label="风险等级" width="100"><template #default="s"><el-tag size="small" :style="riskStyle(s.row.risk_level)">{{riskName(s.row.risk_level)}}</el-tag></template></el-table-column>
    </el-table>
    <pagination v-if="filteredScanTotal" v-model:page="scanPage" v-model:limit="scanLimit" :total="filteredScanTotal" :page-sizes="[20,50,100]" />
   </el-collapse-item>
   <el-collapse-item title="邻井防碰安全系数示意图" name="sf">
    <div class="chart-toolbar"><el-select v-model="selectedId" placeholder="选择邻井 / 井眼" style="min-width:240px"><el-option v-for="p in rows" :key="pairKey(p)" :label="name(p)" :value="pairKey(p)"/></el-select><span v-if="selectedPair">最小 SF {{fmt(selectedPair.sf)}}，中心距 {{fmt(selectedPair.min_distance)}} m</span></div>
    <div v-if="selectedPair?.profile?.length" ref="sfChart" class="curve-chart" aria-label="邻井防碰安全系数示意图"/>
    <el-empty v-else description="执行防碰扫描后显示安全系数曲线" :image-size="48" />
    <el-alert v-if="chartError" :title="chartError" type="error" :closable="false" />
   </el-collapse-item>
   <el-collapse-item title="邻井防碰水平投影图" name="projection">
    <div v-if="selectedPair" ref="projectionChart" class="projection-chart" aria-label="邻井防碰水平投影图"/>
    <el-empty v-else description="执行防碰扫描并选择邻井后显示水平投影" :image-size="48" />
   </el-collapse-item>
  </el-collapse>
 </div>
</template>
<script setup>
import {ref,computed,watch,nextTick,onMounted,onBeforeUnmount,onActivated,onDeactivated} from 'vue'
import {loadPlotly,chartPalette,plotConfig} from '@/utils/plotlyRuntime'
import {riskColors,riskLabels,trajectoryColors} from '@/utils/trajectoryColors'
import useTrajectoryAppearance from '@/store/modules/trajectoryAppearance'
import {createPlotScheduler} from '@/utils/plotScheduler'
const props=defineProps({loading:Boolean,network:Object,neighbors:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},thresholds:{type:Object,default:()=>({})},alarms:{type:Array,default:()=>[]}})
const scanPage=ref(1),scanLimit=ref(20),selectedId=ref(),sfChart=ref(),projectionChart=ref(),chartError=ref('');let P,disposed=false,revision=0,resizeObserver
const appearance=useTrajectoryAppearance()
const rows=computed(()=>props.network?.results||props.network?.pairs||[])
const pairKey=p=>String(p.neighbor_survey_version_id??p.neighbor_well_id??p.wellbore_id??'pair')
const selectedPair=computed(()=>rows.value.find(p=>pairKey(p)===String(selectedId.value))||rows.value[0])
const fmt=(v,precision=3)=>v==null||!Number.isFinite(Number(v))?'—':Number(v).toFixed(precision)
const riskName=v=>riskLabels[v]||({GREEN:'安全'}[v]||v||'—')
const riskStyle=v=>({color:riskColors[v]||riskColors.BLUE,borderColor:riskColors[v]||riskColors.BLUE})
const name=p=>{if(p.scope==='REFERENCE')return '正钻井眼';const n=props.neighbors.find(n=>String(n.survey_version_id)===String(p.neighbor_survey_version_id)||String(n.well_id)===String(p.neighbor_well_id)||String(n.wellbore_id)===String(p.neighbor_well_id));return n?`${n.well_code||n.well_name||'邻井'} / ${n.wellbore_name||n.wellbore_code||''}`:`邻井 ${p.neighbor_well_id||''}`}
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
const filteredScanTotal=computed(()=>reportProfiles.value.reduce((total,pair)=>total+(pair.profile?.length||0),0))
// Slice profiles before creating table rows: a full-field scan can contain
// hundreds of thousands of points, but only one page belongs in the DOM.
const scanRows=computed(()=>{
 const start=(scanPage.value-1)*scanLimit.value,end=start+scanLimit.value,result=[];let offset=0
 for(const pair of reportProfiles.value){const profile=pair.profile||[],next=offset+profile.length;if(next>start&&offset<end)for(const row of profile.slice(Math.max(0,start-offset),Math.min(profile.length,end-offset)))result.push({...row,neighbor_name:name(pair)});offset=next;if(offset>=end)break}
 return result
})
function point(p){return Array.isArray(p)?{north:p[0],east:p[1],tvd:p[2]}:p||{}}
function matchingTrajectories(pair){
 const visible=props.trajectories.filter((t,i)=>!props.hidden.includes(String(t.id??i))&&(t.points||[]).length)
 const selectedNeighbor=props.neighbors.find(n=>String(n.survey_version_id)===String(pair?.neighbor_survey_version_id)||String(n.well_id)===String(pair?.neighbor_well_id)||String(n.wellbore_id)===String(pair?.wellbore_id))
 const neighbor=visible.find(t=>String(t.survey_version_id)===String(pair?.neighbor_survey_version_id))||visible.find(t=>selectedNeighbor&&String(t.wellbore_id)===String(selectedNeighbor.wellbore_id))
 const planned=props.trajectories.some(t=>String(t.kind).toUpperCase()==='PLANNED')
 const reference=planned?visible.find(t=>String(t.kind).toUpperCase()==='PLANNED'):visible.find(t=>String(t.kind).toUpperCase()==='ACTUAL'&&t.role!=='NEIGHBOR')
 return {reference,neighbor}
}
async function renderCharts(){
 const pair=selectedPair.value,sfTarget=sfChart.value,projectionTarget=projectionChart.value,current=revision;if(!pair||!sfTarget||!projectionTarget)return
 const valid=()=>!disposed&&current===revision&&sfTarget.isConnected&&projectionTarget.isConnected
 try{P=P||await loadPlotly();if(!valid())return;const palette=chartPalette(),profile=pair.profile||[]
  const threshold=props.thresholds||{},shapes=[]
  for(const [value,color,label] of [[threshold.redSf??threshold.red_sf,'#dc2626','危险界限'],[threshold.orangeSf??threshold.orange_sf,'#ea580c','警告界限'],[threshold.yellowSf??threshold.yellow_sf,'#ca8a04','关注界限']])if(Number.isFinite(Number(value)))shapes.push({type:'line',x0:0,x1:1,xref:'paper',y0:Number(value),y1:Number(value),line:{color,dash:'dash',width:1},label:{text:label,font:{size:10}}})
  const {reference,neighbor}=matchingTrajectories(pair),planned=props.trajectories.some(t=>String(t.kind).toUpperCase()==='PLANNED')
  const referenceLabel=reference?.label||(planned?'再规划段':'正钻井实钻轨迹')
  const neighborLabel=name(pair)
  const sfTraces=[{x:profile.map(r=>Number(r.md)),y:profile.map(r=>(r.sf??r.operating_sf)==null?null:Number(r.sf??r.operating_sf)),name:`${neighborLabel} · 分离系数`,type:'scatter',mode:'lines',line:{color:trajectoryColors.ACTUAL,width:2.2},customdata:profile.map(r=>[r.neighbor_md,r.center_distance,r.risk_level]),hovertemplate:`${referenceLabel}<br>井深 MD %{x:.2f} m<br>分离系数 %{y:.3f}<br>邻井 MD %{customdata[0]:.2f} m<br>中心距 %{customdata[1]:.3f} m<extra></extra>`}]
  await P.react(sfTarget,sfTraces,{paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{color:palette.text,size:11},xaxis:{title:{text:'井深 MD（m）'},showgrid:props.grid,gridcolor:palette.border},yaxis:{title:{text:'分离系数'},showgrid:props.grid,gridcolor:palette.border, rangemode:'tozero'},shapes,showlegend:props.legend,legend:{orientation:'h'},margin:{l:60,r:25,t:20,b:55}},plotConfig)
  if(!valid()){P.purge(sfTarget);return}
  const traces=[],origin=point(reference?.points?.[0]||{})
  for(const [trajectory,label,fallback] of [[reference,planned?'再规划段':'正钻井实钻轨迹',trajectoryColors.ACTUAL],[neighbor,'邻井实钻轨迹',trajectoryColors.NEIGHBOR]])if(trajectory){const pts=trajectory.points.map(point),style=appearance.styleFor(trajectory);traces.push({type:'scatter',mode:'lines',name:label,x:pts.map(p=>Number(p.east)-Number(origin.east||0)),y:pts.map(p=>Number(p.north)-Number(origin.north||0)),opacity:style.opacity,line:{color:style.color||fallback,width:style.width||2.2,dash:style.dash||'solid'},customdata:pts.map(p=>[p.md]),hovertemplate:`${label}<br>MD %{customdata[0]:.2f} m<br>东向偏移 %{x:.2f} m<br>北向偏移 %{y:.2f} m<extra></extra>`})}
  const rp=point(pair.reference_point),np=point(pair.neighbor_point);if(!traces.length&&Number.isFinite(Number(rp.east))&&Number.isFinite(Number(np.east)))traces.push({type:'scatter',mode:'lines+markers',name:'最近中心距',x:[rp.east,np.east].map(value=>value-Number(origin.east||0)),y:[rp.north,np.north].map(value=>value-Number(origin.north||0)),line:{color:trajectoryColors.ACTUAL,width:2.2,dash:'dash'},marker:{color:trajectoryColors.ACTUAL,size:6}})
  await P.react(projectionTarget,traces,{paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{color:palette.text,size:11},xaxis:{title:{text:'西（−）/东（+）（m）'},showgrid:props.grid,gridcolor:palette.border,zeroline:true},yaxis:{title:{text:'南（−）/北（+）（m）'},showgrid:props.grid,gridcolor:palette.border,zeroline:true,scaleanchor:'x',scaleratio:1},showlegend:props.legend,legend:{orientation:'h'},margin:{l:65,r:25,t:20,b:55}},plotConfig)
  if(!valid()){P.purge(sfTarget);P.purge(projectionTarget);return}
  chartError.value=''
  resizeObserver?.disconnect()
  resizeObserver=new ResizeObserver(()=>{for(const element of [sfChart.value,projectionChart.value])if(!disposed&&element?.clientWidth&&element?._fullLayout)P.Plots.resize(element)})
  resizeObserver.observe(sfTarget);resizeObserver.observe(projectionTarget)
 }catch(e){if(!disposed)chartError.value='防碰图形加载失败：'+e.message}
}
const renderer=createPlotScheduler(async()=>{await nextTick();if(!disposed)await renderCharts()},{onError:e=>{chartError.value='防碰图形加载失败：'+e.message}})
function refreshCharts(){renderer.request()}
watch(()=>props.network,()=>{selectedId.value=rows.value[0]?pairKey(rows.value[0]):undefined;scanPage.value=1;refreshCharts()},{immediate:true})
watch([selectedPair,()=>props.trajectories,()=>props.hidden,()=>props.grid,()=>props.legend,()=>props.thresholds,()=>appearance.preferences,()=>appearance.engineeringStyles],refreshCharts)
onMounted(refreshCharts)
function releaseCharts(){disposed=true;revision++;resizeObserver?.disconnect();if(P){if(sfChart.value?._fullLayout)P.purge(sfChart.value);if(projectionChart.value?._fullLayout)P.purge(projectionChart.value)}}
onActivated(()=>{disposed=false;refreshCharts()})
onDeactivated(releaseCharts)
onBeforeUnmount(()=>{renderer.dispose();releaseCharts()})
</script>
<style scoped>
.collision-results{min-width:0}.chart-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;color:var(--el-text-color-secondary)}.curve-chart,.projection-chart{height:320px;min-width:0}.el-collapse{margin-top:12px}.el-select{max-width:100%}
</style>
