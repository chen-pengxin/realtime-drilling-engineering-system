<template>
  <details class="uncertainty-result" @toggle="onToggle"><summary>误差传播结果与误差椭球</summary>
    <el-button :loading="loading" @click="load">计算当前参数</el-button><el-button v-if="selectedPoint" @click="selectedPoint=null;draw()">全轨迹椭球</el-button>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <template v-if="result">
      <p>首测点 测深 {{result.tie_on_md}} m；放大系数 K = {{result.k}}；计算耗时 {{Number(result.timings?.uncertainty_ms||0).toFixed(1)}} ms</p>
      <el-table :data="pageRows" border size="small" max-height="310" highlight-current-row @current-change="selectPoint">
        <el-table-column v-for="[key,label] in columns" :key="key" :prop="key" :label="label" min-width="118"><template #default="s">{{format(s.row[key])}}</template></el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" :page-size="50" :total="result.records.length" layout="total,prev,pager,next"/>
      <p aria-live="polite">{{selectedPoint?`仅显示 测深 ${selectedPoint.md} m 测点的椭球，保留完整轨迹`:`全轨迹展示：${result.records.length} 个测点的误差椭球`}}</p>
      <div ref="chart" class="uncertainty-chart" aria-label="所选测点误差椭球" />
    </template>
  </details>
</template>
<script setup>
import {ref,shallowRef,computed,nextTick,onBeforeUnmount,watch} from 'vue'
import {loadPlotly,plotConfig} from '@/utils/plotlyRuntime'
import {createPlotScheduler} from '@/utils/plotScheduler'
import {registry} from '@/api/drillingRegistry'
import {trajectoryColors} from '@/utils/trajectoryColors'
const props=defineProps({wellGroupId:Number,versionId:Number,settings:Object,modelVersion:String})
import {useDrillingContext} from '../../composables/useDrillingContext'
const {configForm}=useDrillingContext()
const selectedPoint=ref(null)
let resizeObserver,Plotly,disposed=false,revision=0
const renderer=createPlotScheduler(renderChart,{onError:e=>{error.value=e.message}})
const result=shallowRef(),loading=ref(false),error=ref(''),page=ref(1),chart=ref()
const ellipsoidColor=computed(()=>configForm.algorithmDefaults.visualization?.ellipsoidColor||configForm.algorithmDefaults.errorModel.ellipsoidColor||'#dc2626')
const columns=computed(()=>[['md','测深（m）'],['radius_m','不确定半径（m）'],...(result.value?.records?.some(r=>r.source_radius_m!=null)?[['source_radius_m','源文件误差半径（m）']]:[]),['semi_major','长半轴（m）'],['semi_middle','中半轴（m）'],['semi_minor','短半轴（m）'],['sigma_n','北向标准差（m）'],['sigma_e','东向标准差（m）'],['sigma_t','垂向标准差（m）'],['cov_nn','Cnn（m²）'],['cov_ne','Cne（m²）'],['cov_nt','Cnt（m²）'],['cov_ee','Cee（m²）'],['cov_et','Cet（m²）'],['cov_tt','Ctt（m²）']])
const pageRows=computed(()=>result.value?.records?.slice((page.value-1)*50,page.value*50)||[])
const format=value=>value==null?'—':Number(value).toFixed(4)
async function load(){loading.value=true;error.value='';try{const response=await registry(props.wellGroupId,`/versions/${props.versionId}/uncertainty`,'post',{settings:props.settings,model_version:props.modelVersion});if(disposed)return;result.value=response;page.value=1;await nextTick();selectedPoint.value=null;draw()}catch(e){error.value=e.message}finally{loading.value=false}}
function onToggle(e){if(e.target.open&&!result.value)load()}
function selectPoint(row){selectedPoint.value=row;draw()}
function draw(){renderer.request()}
async function renderChart(){
  if(disposed||!result.value||!chart.value)return
  const current=revision,target=chart.value
  Plotly=await loadPlotly()
  if(disposed||current!==revision||!target.isConnected)return
  const row=selectedPoint.value,color=ellipsoidColor.value
  const records=result.value.records||[], traces=[]
  const trajectory=records.filter(p=>[p.north,p.east,p.tvd].every(v=>Number.isFinite(Number(v))))
  if(trajectory.length>1){
    traces.push({type:'scatter3d',mode:'lines',name:'完整实测轨迹',x:trajectory.map(p=>Number(p.north)),y:trajectory.map(p=>Number(p.east)),z:trajectory.map(p=>Number(p.tvd)),line:{color:trajectoryColors.ACTUAL,width:2.2},customdata:trajectory.map(p=>[p.md]),hovertemplate:'完整轨迹<br>测深 %{customdata[0]:.2f} m<extra></extra>'})
  }
  const ellipsoids=row?[row]:trajectory
  if(row){const center=[row.north,row.east,row.tvd].map(Number);traces.push({type:'scatter3d',mode:'markers',name:`选中测点 测深 ${row.md} m`,x:[center[0]],y:[center[1]],z:[center[2]],marker:{size:6,color},hovertemplate:'选中测点<br>测深 %{text:.2f} m<extra></extra>',text:[Number(row.md)]})}
  // Keep every station, but batch disconnected rings into three GPU traces.
  // Thousands of individual Plotly trace objects made the whole-trajectory
  // mode slow even though the actual number of vertices was manageable.
  for(const [ring,[a,b]] of [[0,1],[0,2],[1,2]].entries()){
    const x=[],y=[],z=[],customdata=[]
    for(const station of ellipsoids){
      const center=[station.north,station.east,station.tvd].map(v=>Number(v)||0),axes=[station.semi_major,station.semi_middle,station.semi_minor],basis=station.eigenvectors||[[1,0,0],[0,1,0],[0,0,1]]
      if(axes[0]==null)axes.fill(station.radius_m)
      for(let i=0;i<=80;i++){const angle=i*Math.PI/40,p=[0,1,2].map(d=>center[d]+result.value.k*(axes[a]*Math.cos(angle)*basis[d][a]+axes[b]*Math.sin(angle)*basis[d][b]));x.push(p[0]);y.push(p[1]);z.push(p[2]);customdata.push(station.md)}
      x.push(null);y.push(null);z.push(null);customdata.push(null)
    }
    traces.push({type:'scatter3d',mode:'lines',name:row?`误差椭球 · 测深 ${row.md}`:`全轨迹误差椭球（${ellipsoids.length} 个测点）`,x,y,z,customdata,line:{color,width:2},showlegend:ring===0,hovertemplate:'误差椭球<br>测深 %{customdata:.2f} m<extra></extra>'})
  }
  const spans=['north','east','tvd'].map(key=>{const values=trajectory.map(p=>Number(p[key]));return Math.max(1,values.reduce((a,b)=>Math.max(a,b),-Infinity)-values.reduce((a,b)=>Math.min(a,b),Infinity))}),longest=Math.max(...spans)
  resizeObserver?.disconnect();resizeObserver=new ResizeObserver(()=>{if(chart.value?._fullLayout)Plotly.Plots.resize(chart.value)});resizeObserver.observe(chart.value)
  await Plotly.react(target,traces,{title:{text:row?`测深 ${row.md} m · 误差椭球与整轨关系`:'全轨迹误差椭球',font:{size:13}},margin:{t:40,b:0,l:0,r:0},showlegend:true,legend:{orientation:'h'},scene:{aspectmode:'manual',aspectratio:{x:spans[0]/longest,y:spans[1]/longest,z:spans[2]/longest},camera:{eye:{x:1.35,y:1.35,z:.8}},xaxis:{title:{text:'北向（m）'}},yaxis:{title:{text:'东向（m）'}},zaxis:{title:{text:'垂向（m）'},autorange:'reversed'}}},plotConfig)
  if(disposed||current!==revision||!target.isConnected)Plotly.purge(target)
}
watch(ellipsoidColor,()=>draw())
watch(()=>props.modelVersion,()=>{result.value=null;selectedPoint.value=null;revision++})
onBeforeUnmount(()=>{disposed=true;revision++;renderer.dispose();resizeObserver?.disconnect();if(Plotly&&chart.value)Plotly.purge(chart.value)})
</script>
<style scoped>.uncertainty-result{width:100%;margin:12px 0;padding:0 12px;border:1px solid var(--el-border-color-light)}summary{cursor:pointer;padding:12px 0;font-weight:600}.uncertainty-chart{height:440px;min-height:300px;resize:both;overflow:auto;max-width:100%}.uncertainty-result p{font-size:12px;line-height:1.6}</style>
