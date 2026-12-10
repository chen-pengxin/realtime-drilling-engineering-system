<template>
 <section class="safety-cylinder-scan">
  <div class="scan-controls">
   <el-checkbox v-model="showLabels">测深标注</el-checkbox>
   <span>正钻井测深 {{text(current?.md)}} {{lengthUnit}}</span>
   <el-button size="small" :disabled="index<=0" @click="selectIndex(index-1)">上一扫描点</el-button>
   <el-button size="small" :disabled="index>=profile.length-1" @click="selectIndex(index+1)">下一扫描点</el-button>
   <el-button size="small" @click="resetView">全井视图</el-button>
  </div>
  <el-slider v-if="profile.length>1" :model-value="index" :max="profile.length-1" :format-tooltip="i=>`${text(profile[i]?.md)} ${lengthUnit}`" aria-label="扫描测深位置" @update:model-value="selectIndex"/>
  <div class="scan-summary" aria-live="polite">邻井测深 {{text(current?.neighbor_md)}} {{lengthUnit}} · 中心距 {{text(current?.center_distance)}} {{lengthUnit}} · SF {{number(current?.sf??current?.operating_sf)}} · {{riskLabels[current?.risk_level]||'未评价'}}</div>
  <div class="scan-linked-views">
   <div><h4>安全圆柱扫描（工具面极坐标）</h4><span class="radial-unit">径向距离（{{lengthUnit}}）</span><div ref="chart" class="cylinder-chart" aria-label="安全圆柱防碰扫描图"/><el-empty v-if="!offset" description="扫描数据缺少坐标或轨迹方向，无法绘制安全圆柱扫描" :image-size="40"/></div>
   <div><h4>三维井间位置</h4><TrajectoryPlot ref="scene" class="scan-scene" :trajectories="trajectories" :hidden="hidden" :grid="grid" :legend="legend" :markers="false" :selection="selection" @point-select="selectFromScene" @visibility-change="emit('visibility-change',$event)"/></div>
  </div>
  <div class="scan-axis-key">0° 高边／网格北 · 90° 右侧 · 标注：正钻井测深（{{lengthUnit}}）</div>
  <el-alert v-if="error" :title="error" type="error" :closable="false"/>
 </section>
</template>
<script setup>
import {ref,computed,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import {scanPairKey,nearestScanRow,scanSelection,scanFrame,cylinderOffset,cylinderCurve,cylinderLabelIndices} from '@/utils/collisionScanGeometry'
import {loadPlotly,chartPalette,plotConfig} from '@/utils/plotlyRuntime'
import {neighborCurveColor} from '@/utils/neighborCurveColors'
import {legendVisibility} from '@/utils/trajectoryRendering'
import {riskColors,riskLabels} from '@/utils/trajectoryColors'
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {useDrillingContext} from '../composables/useDrillingContext'
import {createPlotScheduler} from '@/utils/plotScheduler'
const props=defineProps({pairs:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},selection:Object,thresholds:{type:Object,default:()=>({})},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},pairLabel:{type:Function,required:true}})
const emit=defineEmits(['select','visibility-change']),chart=ref(),scene=ref(),error=ref(''),showLabels=ref(true)
const {configForm}=useDrillingContext(),units=computed(()=>configForm.algorithmDefaults.quantityUnits||{}),lengthUnit=computed(()=>unitLabel(displayUnit('length',units.value)))
const length=v=>v==null?null:displayQuantity(Number(v),'length',units.value),number=v=>v==null||!Number.isFinite(Number(v))?'—':(Math.abs(Number(v))<.0005?0:Number(v)).toFixed(3),text=v=>number(length(v))
const activeKey=computed(()=>props.pairs.some(p=>scanPairKey(p)===props.selection?.pair_key)?props.selection.pair_key:scanPairKey(props.pairs[0]))
const pair=computed(()=>props.pairs.find(p=>scanPairKey(p)===activeKey.value)),profile=computed(()=>pair.value?.profile||[])
const current=computed(()=>nearestScanRow(profile.value,props.selection?.md)??profile.value[0]),index=computed(()=>Math.max(0,profile.value.indexOf(current.value)))
const frame=computed(()=>scanFrame(props.trajectories,current.value?.md)),offset=computed(()=>cylinderOffset(current.value,frame.value))
function selectIndex(i){const row=profile.value[Math.round(i)];if(row)emit('select',scanSelection(pair.value,row))}

function selectFromScene(point){const p=props.pairs.find(p=>String(p.neighbor_survey_version_id)===String(point.survey_version_id))||pair.value;const row=nearestScanRow(p?.profile,point.role==='NEIGHBOR'?current.value?.md:point.md);if(point.role==='NEIGHBOR'&&p){let best=null,d=Infinity;for(const r of p.profile||[]){const distance=Math.abs(Number(r.neighbor_md)-point.md);if(distance<d){best=r;d=distance}}if(best)emit('select',scanSelection(p,best))}else if(row)emit('select',scanSelection(p,row))}
function resetView(){scene.value?.resetFullView();if(P&&chart.value?._fullLayout)P.relayout(chart.value,{'polar.radialaxis.autorange':true})}
const curves=computed(()=>new Map(props.pairs.map(p=>[scanPairKey(p),cylinderCurve(p.profile,props.trajectories)])))
let P,disposed=false,observer
async function draw(){
 const target=chart.value;if(!target||disposed)return
 try{P=P||await loadPlotly();if(disposed||!target.isConnected)return
 const palette=chartPalette(),traces=[]
 const pointTraces=[]
 for(const p of props.pairs){
  const track=props.trajectories.find(t=>String(t.survey_version_id)===String(p.neighbor_survey_version_id)),hidden=track&&props.hidden.includes(String(track.id))
  const curve=curves.value.get(scanPairKey(p)),color=neighborCurveColor(props.pairs.indexOf(p))
  const labels=cylinderLabelIndices(curve)
  traces.push({type:'scatterpolar',mode:showLabels.value?'lines+markers+text':'lines+markers',name:props.pairLabel(p),uid:scanPairKey(p),visible:hidden?'legendonly':true,
   r:curve.map(v=>v?length(v.radius):null),theta:curve.map(v=>v?.angle??null),connectgaps:false,
   text:curve.map((v,i)=>v&&labels.has(i)?text(v.row.md):''),textposition:props.pairs.indexOf(p)%2?'bottom left':'top right',textfont:{size:10,color},
   marker:{size:3,color:curve.map(v=>riskColors[v?.row.risk_level]||color)},line:{color,width:scanPairKey(p)===activeKey.value?2.5:1.7},
   customdata:curve.map(v=>v?{...scanSelection(p,v.row),display_md:length(v.row.md),display_neighbor_md:length(v.row.neighbor_md),display_distance:length(v.row.center_distance)}:null),
   hovertemplate:`%{fullData.name}<br>工具面角 %{theta:.2f}°<br>法面投影距离 %{r:.3f} ${lengthUnit.value}<br>正钻井测深 %{customdata.display_md:.2f} ${lengthUnit.value}<br>邻井测深 %{customdata.display_neighbor_md:.2f} ${lengthUnit.value}<br>中心距 %{customdata.display_distance:.3f} ${lengthUnit.value}<br>SF %{customdata.sf:.3f}<extra></extra>`})
  const row=nearestScanRow(p.profile,current.value?.md),v=cylinderOffset(row,scanFrame(props.trajectories,row?.md))
  if(v&&!hidden)pointTraces.push({type:'scatterpolar',mode:'markers',name:props.pairLabel(p)+' · 选中测深',showlegend:false,r:[length(Math.hypot(v.right,v.high))],theta:[(Math.atan2(v.right,v.high)*180/Math.PI+360)%360],marker:{size:scanPairKey(p)===activeKey.value?13:8,color:riskColors[row.risk_level]||color,line:{color:palette.text,width:1.5}},customdata:[scanSelection(p,row)],hovertemplate:`%{fullData.name}<br>法面投影距离 %{r:.3f} ${lengthUnit.value}<extra></extra>`})
 }
 // The centre follows the reference trajectory at every station. Each complete
 // curve is a travelling-cylinder locus, rather than a single cross-section.
 traces.push(...pointTraces,{type:'scatterpolar',mode:'markers',name:'正钻井中心',r:[0],theta:[0],marker:{size:8,symbol:'cross',color:'#2563eb'},hoverinfo:'name'})
 await P.react(target,traces,{paper_bgcolor:palette.background,font:{color:palette.text,size:11},margin:{l:45,r:45,t:25,b:105},polar:{bgcolor:palette.background,radialaxis:{rangemode:'tozero',angle:225,gridcolor:props.grid?'#a8c9e5':'rgba(0,0,0,0)',linecolor:'#6b91b3',nticks:10},angularaxis:{direction:'clockwise',rotation:90,dtick:10,gridcolor:props.grid?'#a8c9e5':'rgba(0,0,0,0)',linecolor:'#6b91b3',ticksuffix:'°'}},showlegend:props.legend,legend:{orientation:'h',y:-.12,font:{size:10}},uirevision:`cylinder-${lengthUnit.value}`},{...plotConfig,modeBarButtonsToRemove:['select2d','lasso2d']})
 if(disposed)return
 target.removeAllListeners?.('plotly_click');target.on('plotly_click',event=>{const selection=event.points?.[0]?.customdata;if(selection?.pair_key)emit('select',selection)})
 target.removeAllListeners?.('plotly_legendclick');target.removeAllListeners?.('plotly_legenddoubleclick')
 const toggle=(event,isolate)=>{const p=props.pairs[event.curveNumber],track=props.trajectories.find(t=>String(t.survey_version_id)===String(p?.neighbor_survey_version_id));if(!track)return;const ids=[String(track.id)];if(isolate)for(const t of props.trajectories)if(t.kind!=='NEIGHBOR')ids.push(String(t.id));emit('visibility-change',legendVisibility(props.hidden,ids,isolate,props.trajectories.map(t=>String(t.id))));return false}
 target.removeAllListeners?.('plotly_afterplot');target.on('plotly_afterplot',avoidLabelOverlap)
 target.on('plotly_legendclick',event=>toggle(event,false));target.on('plotly_legenddoubleclick',event=>toggle(event,true))
 avoidLabelOverlap()
 error.value=''
 }catch(e){if(!disposed)error.value='安全圆柱扫描图加载失败：'+e.message}
}
function avoidLabelOverlap(){
 const target=chart.value;if(!target)return
 const boxes=[...target.querySelectorAll('.angularaxistick text,.radialaxistick text')].map(e=>e.getBoundingClientRect())
 for(const label of target.querySelectorAll('.polarlayer .textpoint text')){
  label.style.visibility='';if(!label.textContent)continue
  const r=label.getBoundingClientRect()
  if(!r.width||!r.height)continue
  if(boxes.some(b=>r.left<b.right+5&&r.right>b.left-5&&r.top<b.bottom+4&&r.bottom>b.top-4))label.style.visibility='hidden'
  else boxes.push(r)
 }
}
const renderer=createPlotScheduler(async()=>{await nextTick();await draw()})
watch(()=>[props.pairs,props.selection,props.trajectories,props.hidden,props.thresholds,props.grid,props.legend,units.value,showLabels.value],renderer.request,{deep:false})
watch(units,renderer.request,{deep:true})
onMounted(()=>{renderer.request();observer=new ResizeObserver(()=>{if(!disposed&&chart.value?.clientWidth&&chart.value?._fullLayout)P?.Plots.resize(chart.value)});observer.observe(chart.value)})
onBeforeUnmount(()=>{disposed=true;renderer.dispose();observer?.disconnect();if(chart.value?._fullLayout)P?.purge(chart.value)})
</script>
<style scoped>
.scan-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.scan-controls .el-select{width:230px}.scan-summary{font-size:12px;margin:8px 0;color:var(--el-text-color-regular)}.scan-linked-views{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:12px}.scan-linked-views>div{min-width:0;position:relative}.cylinder-chart{height:auto;aspect-ratio:1/1;min-height:440px}.scan-scene{height:540px}.radial-unit{font-size:12px;color:var(--el-text-color-secondary)}h4{font-size:13px;margin:8px 0}.scan-axis-key{font-size:12px;line-height:1.7;color:var(--el-text-color-secondary)}@media(max-width:1100px){.scan-linked-views{grid-template-columns:minmax(0,1fr)}}
</style>
