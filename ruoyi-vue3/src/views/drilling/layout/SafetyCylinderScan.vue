<template>
 <section class="safety-cylinder-scan">
  <div v-if="!reportMode" class="scan-controls">
   <el-checkbox v-model="showLabels">测深标注</el-checkbox>
   <span>正钻井测深 {{text(current?.md)}} {{lengthUnit}}</span>
   <el-button size="small" :disabled="index<=0" @click="selectIndex(index-1)">上一扫描点</el-button>
   <el-button size="small" :disabled="index>=profile.length-1" @click="selectIndex(index+1)">下一扫描点</el-button>
   <el-button size="small" @click="resetView">全井视图</el-button>
  </div>
  <el-slider v-if="!reportMode&&profile.length>1" :model-value="index" :max="profile.length-1" :format-tooltip="i=>`${text(profile[i]?.md)} ${lengthUnit}`" aria-label="扫描测深位置" @update:model-value="selectIndex"/>
  <div v-if="!reportMode" class="scan-summary" aria-live="polite">邻井测深 {{text(current?.neighbor_md)}} {{lengthUnit}} · 中心距 {{text(current?.center_distance)}} {{lengthUnit}} · SF {{number(current?.sf??current?.operating_sf)}} · {{riskLabels[current?.risk_level]||'未评价'}}</div>
  <div class="scan-linked-views">
   <div><h4>安全圆柱扫描（工具面极坐标）</h4><span class="radial-unit">径向距离（{{lengthUnit}}）</span><div ref="chart" class="cylinder-chart" aria-label="安全圆柱防碰扫描图"/><el-empty v-if="!reportMode&&!hasGeometry" description="扫描数据缺少坐标或轨迹方向，无法绘制安全圆柱扫描" :image-size="40"/></div>
  </div>
  <div class="scan-axis-key">0° 高边／网格北 · 90° 右侧 · 标注：正钻井测深（{{lengthUnit}}）</div>
  <el-alert v-if="error" :title="error" type="error" :closable="false"/>
 </section>
</template>
<script setup>
import {ref,computed,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {scanPairKey,nearestScanRow,scanSelection,scanFrame,cylinderOffset,cylinderCurve,cylinderLabelIndices} from '@/utils/collisionScanGeometry'
import {collisionReportImage} from '@/utils/collisionReportImage'
import {loadPlotly,chartPalette,plotConfig} from '@/utils/plotlyRuntime'
import {neighborCurveColor} from '@/utils/neighborCurveColors'
import {legendVisibility} from '@/utils/trajectoryRendering'
import {riskColors,riskLabels} from '@/utils/trajectoryColors'
import {displayQuantityConverter,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {useDrillingContext} from '../composables/useDrillingContext'
import {createPlotScheduler} from '@/utils/plotScheduler'
const props=defineProps({reportMode:Boolean,pairs:{type:Array,default:()=>[]},trajectories:{type:Array,default:()=>[]},selection:Object,thresholds:{type:Object,default:()=>({})},hidden:{type:Array,default:()=>[]},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},pairLabel:{type:Function,required:true}})
const emit=defineEmits(['select','visibility-change']),chart=ref(),error=ref(''),showLabels=ref(true)
const {configForm}=useDrillingContext(),units=computed(()=>configForm.algorithmDefaults.quantityUnits||{}),lengthUnit=computed(()=>unitLabel(displayUnit('length',units.value)))
const lengthConverter=computed(()=>displayQuantityConverter('length',units.value))
const length=v=>v==null?null:lengthConverter.value(Number(v)),number=v=>v==null||!Number.isFinite(Number(v))?'—':(Math.abs(Number(v))<.0005?0:Number(v)).toFixed(3),text=v=>number(length(v))
const activeKey=computed(()=>props.pairs.some(p=>scanPairKey(p)===props.selection?.pair_key)?props.selection.pair_key:scanPairKey(props.pairs[0]))
const pair=computed(()=>props.pairs.find(p=>scanPairKey(p)===activeKey.value)),profile=computed(()=>pair.value?.profile||[])
const current=computed(()=>nearestScanRow(profile.value,props.selection?.md)??profile.value[0]),index=computed(()=>Math.max(0,profile.value.indexOf(current.value)))
function selectIndex(i){const row=profile.value[Math.round(i)];if(row)emit('select',scanSelection(pair.value,row))}

function resetView(){if(P&&chart.value?._fullLayout)P.relayout(chart.value,{'polar.radialaxis.autorange':true})}
function zoomRadial(factor){
 const target=chart.value,axis=target?._fullLayout?.polar?.radialaxis
 if(!axis||!Number.isFinite(axis.range?.[1]))return
 const current=Number(axis.range[1]),maxRange=Math.max(extentRadius.value*8,1e-8)
 const next=Math.min(maxRange,Math.max(Math.max(extentRadius.value/200,1e-8), current*factor))
 return P.relayout(target,{'polar.radialaxis.range':[0,next],'polar.radialaxis.autorange':false})
}
let wheelFrame, wheelDelta=0
function wheelZoom(event){
 if(!event.deltaY||!chart.value?.contains(event.target))return
 event.preventDefault()
 wheelDelta+=event.deltaY*(event.deltaMode===1?16:event.deltaMode===2?120:1)
 if(wheelFrame==null)wheelFrame=requestAnimationFrame(()=>{
  const delta=Math.max(-350,Math.min(350,wheelDelta));wheelDelta=0;wheelFrame=null
  zoomRadial(Math.exp(delta*.0025))
 })
}
const curves=computed(()=>{
 const prepared=[]
 // The three scan methods share most MDs and the same reference normal frame.
 const frames=new Map(),frameFor=md=>{
  if(!frames.has(md))frames.set(md,scanFrame(props.trajectories,md))
  return frames.get(md)
 }
 for(const [i,pair] of props.pairs.entries()){
  const key=scanPairKey(pair),color=neighborCurveColor(i),curve=cylinderCurve(pair.profile,props.trajectories,frameFor)
  const r=[],theta=[],colors=[],hoverData=[];let maxRadius=0
  for(const v of curve){
   const radius=v?length(v.radius):null
   if(radius!=null)maxRadius=Math.max(maxRadius,radius)
   r.push(radius);theta.push(v?.angle??null)
   colors.push(riskColors[v?.row.risk_level]||color)
   if(!props.reportMode)hoverData.push(v?[length(v.row.md),length(v.row.neighbor_md),length(v.row.center_distance),v.row.sf??v.row.operating_sf]:null)
  }
  const labels=[...cylinderLabelIndices(curve)]
  prepared.push({key,pair,color,r,theta,maxRadius,hoverData,colors,labels,labelText:labels.map(index=>text(pair.profile[index].md)),textposition:i%2?'bottom left':'top right'})
 }
 return prepared
})
const hasGeometry=computed(()=>curves.value.some(curve=>curve.r.some(r=>r!=null)))
const extentRadius=computed(()=>curves.value.reduce((max,curve)=>Math.max(max,curve.maxRadius),0))
let P,disposed=false,observer,webgl
function supportsWebGL(){
 if(webgl!==undefined)return webgl
 const canvas=document.createElement('canvas'),gl=canvas.getContext('webgl')
 webgl=Boolean(gl);gl?.getExtension('WEBGL_lose_context')?.loseContext()
 return webgl
}
function cylinderPlot(allowWebGL){
 const palette=chartPalette(),traces=[],pointTraces=[],labelTraces=[]
 const trackByVersion=new Map(props.trajectories.map(t=>[String(t.survey_version_id),t]))
 const prepared=curves.value,useWebGL=allowWebGL&&prepared.reduce((total,curve)=>total+curve.r.length,0)>5000&&supportsWebGL()
 for(const curve of prepared){
  const {pair:p,key,color,r,theta,labels,labelText,textposition,hoverData,colors}=curve
  const track=trackByVersion.get(String(p.neighbor_survey_version_id)),hidden=track&&props.hidden.includes(String(track.id)),visible=hidden?'legendonly':true
  traces.push({type:useWebGL?'scatterpolargl':'scatterpolar',mode:'lines+markers',name:props.pairLabel(p),uid:key,visible,
   r,theta,connectgaps:false,
   marker:{size:3,color:colors},line:{color,width:key===activeKey.value?2.5:1.7},
   customdata:props.reportMode?undefined:hoverData,
   hovertemplate:`%{fullData.name}<br>工具面角 %{theta:.2f}°<br>法面投影距离 %{r:.3f} ${lengthUnit.value}<br>正钻井测深 %{customdata[0]:.2f} ${lengthUnit.value}<br>邻井测深 %{customdata[1]:.2f} ${lengthUnit.value}<br>中心距 %{customdata[2]:.3f} ${lengthUnit.value}<br>SF %{customdata[3]:.3f}<extra></extra>`})
  if(showLabels.value&&!hidden&&labels.length)labelTraces.push({type:'scatterpolar',mode:'text',name:props.pairLabel(p),uid:`${key}-labels`,showlegend:false,hoverinfo:'skip',
   r:labels.map(index=>r[index]),theta:labels.map(index=>theta[index]),text:labelText,textposition,textfont:{size:10,color}})
  const row=props.reportMode?null:nearestScanRow(p.profile,current.value?.md),v=row&&cylinderOffset(row,scanFrame(props.trajectories,row.md))
  if(v&&!hidden)pointTraces.push({type:'scatterpolar',mode:'markers',name:props.pairLabel(p)+' · 选中测深',showlegend:false,r:[length(Math.hypot(v.right,v.high))],theta:[(Math.atan2(v.right,v.high)*180/Math.PI+360)%360],marker:{size:key===activeKey.value?13:8,color:riskColors[row.risk_level]||color,line:{color:palette.text,width:1.5}},customdata:[scanSelection(p,row)],hovertemplate:`%{fullData.name}<br>法面投影距离 %{r:.3f} ${lengthUnit.value}<extra></extra>`})
 }
 // The centre follows the reference trajectory at every station. Each complete
 // curve is a travelling-cylinder locus, rather than a single cross-section.
 traces.push(...labelTraces,...pointTraces,{type:'scatterpolar',mode:'markers',name:'正钻井中心',r:[0],theta:[0],marker:{size:8,symbol:'cross',color:'#2563eb'},hoverinfo:'name'})
 return {data:traces,layout:{paper_bgcolor:palette.background,font:{color:palette.text,size:11},margin:{l:45,r:45,t:25,b:105},polar:{bgcolor:palette.background,radialaxis:{rangemode:'tozero',angle:225,gridcolor:props.grid?'#a8c9e5':'rgba(0,0,0,0)',linecolor:'#6b91b3',nticks:10},angularaxis:{direction:'clockwise',rotation:90,dtick:10,gridcolor:props.grid?'#a8c9e5':'rgba(0,0,0,0)',linecolor:'#6b91b3',ticksuffix:'°'}},showlegend:props.legend,legend:{orientation:'h',y:-.12,font:{size:10}},uirevision:`cylinder-${lengthUnit.value}`}}
}
async function draw(){
 const target=chart.value;if(!target||disposed||props.reportMode)return
 try{P=P||await loadPlotly();if(disposed||!target.isConnected)return
 const {data,layout}=cylinderPlot(true),prepared=curves.value
 await P.react(target,data,layout,{...plotConfig,scrollZoom:false,modeBarButtons:[['toImage'],[
  {name:'放大',icon:P.Icons.zoom_plus,click:()=>zoomRadial(.75)},
  {name:'缩小',icon:P.Icons.zoom_minus,click:()=>zoomRadial(1/.75)},
  {name:'重置全井视图',icon:P.Icons.home||P.Icons.autoscale,click:resetView}
 ]]})
 if(disposed||!target.isConnected){if(target._fullLayout)P.purge(target);return}
 target.removeAllListeners?.('plotly_click');target.on('plotly_click',event=>{
  const point=event.points?.[0],pair=prepared[point?.curveNumber]?.pair
  const selection=pair?scanSelection(pair,pair.profile[point.pointNumber]):point?.customdata
  if(selection?.pair_key)emit('select',selection)
 })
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
defineExpose({async imageData(){
 if(props.reportMode){
  if(!hasGeometry.value)return null
  const plotly=await loadPlotly()
  return collisionReportImage(plotly,cylinderPlot(false),{polar:true})
 }
 await renderer.whenIdle()
 if(error.value)throw Error(error.value)
 return hasGeometry.value&&chart.value?._fullLayout?collisionReportImage(P,chart.value,{polar:true}):null
}})
onMounted(()=>{if(props.reportMode)return;renderer.request();chart.value.addEventListener('wheel',wheelZoom,{passive:false,capture:true});observer=new ResizeObserver(()=>{if(!disposed&&chart.value?.clientWidth&&chart.value?._fullLayout)P?.Plots.resize(chart.value)});observer.observe(chart.value)})
onBeforeUnmount(()=>{disposed=true;chart.value?.removeEventListener('wheel',wheelZoom,true);if(wheelFrame!=null)cancelAnimationFrame(wheelFrame);renderer.dispose();observer?.disconnect();if(chart.value?._fullLayout)P?.purge(chart.value)})
</script>
<style scoped>
.scan-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.scan-controls .el-select{width:230px}.scan-summary{font-size:12px;margin:8px 0;color:var(--el-text-color-regular)}.scan-linked-views{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:12px}.scan-linked-views>div{min-width:0;position:relative}.cylinder-chart{height:auto;aspect-ratio:1/1;min-height:440px}.scan-scene{height:540px}.radial-unit{font-size:12px;color:var(--el-text-color-secondary)}h4{font-size:13px;margin:8px 0}.scan-axis-key{font-size:12px;line-height:1.7;color:var(--el-text-color-secondary)}@media(max-width:1100px){.scan-linked-views{grid-template-columns:minmax(0,1fr)}}
</style>
