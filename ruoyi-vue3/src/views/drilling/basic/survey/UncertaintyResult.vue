<template>
  <details class="uncertainty-result" @toggle="onToggle"><summary>误差传播结果与误差椭球</summary>
    <el-button :loading="loading" @click="load">计算当前参数</el-button>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <template v-if="result">
      <p>首测点 MD {{result.tie_on_md}} m；放大系数 K = {{result.k}}；计算耗时 {{Number(result.timings?.uncertainty_ms||0).toFixed(1)}} ms</p>
      <el-table :data="pageRows" border size="small" max-height="310" highlight-current-row @current-change="draw">
        <el-table-column v-for="[key,label] in columns" :key="key" :prop="key" :label="label" min-width="118"><template #default="s">{{format(s.row[key])}}</template></el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" :page-size="50" :total="result.records.length" layout="total,prev,pager,next"/>
      <div ref="chart" class="uncertainty-chart" aria-label="所选测点误差椭球" />
    </template>
  </details>
</template>
<script setup>
import {ref,computed,nextTick,onBeforeUnmount} from 'vue'
import Plotly from 'plotly.js-dist-min'
Plotly.register({moduleType:'locale',name:'zh-cn',dictionary:{'Download plot as a PNG':'下载图像','Zoom':'缩放','Pan':'平移','Orbital rotation':'自由旋转','Turntable rotation':'水平旋转','Reset camera to default':'恢复默认视角','Reset camera to last save':'恢复已保存视角'},format:{days:['星期日','星期一','星期二','星期三','星期四','星期五','星期六'],shortDays:['日','一','二','三','四','五','六'],months:['一月','二月','三月','四月','五月','六月','七月','八月','九月','十月','十一月','十二月'],shortMonths:['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月'],date:'%Y-%m-%d'}})
Plotly.setPlotConfig({locale:'zh-cn'})
import {registry} from '@/api/drillingRegistry'
import {trajectoryColors} from '@/utils/trajectoryColors'
const props=defineProps({fieldId:Number,versionId:Number,settings:Object})
const result=ref(),loading=ref(false),error=ref(''),page=ref(1),chart=ref()
const columns=computed(()=>[['md','MD（m）'],['radius_m','不确定半径（m）'],...(result.value?.records?.some(r=>r.source_radius_m!=null)?[['source_radius_m','源文件误差半径（m）']]:[]),['semi_major','长半轴（m）'],['semi_middle','中半轴（m）'],['semi_minor','短半轴（m）'],['sigma_n','北向标准差（m）'],['sigma_e','东向标准差（m）'],['sigma_t','垂向标准差（m）'],['cov_nn','Cnn（m²）'],['cov_ne','Cne（m²）'],['cov_nt','Cnt（m²）'],['cov_ee','Cee（m²）'],['cov_et','Cet（m²）'],['cov_tt','Ctt（m²）']])
const pageRows=computed(()=>result.value?.records?.slice((page.value-1)*50,page.value*50)||[])
const format=value=>value==null?'—':Number(value).toFixed(4)
async function load(){loading.value=true;error.value='';try{result.value=await registry(props.fieldId,`/versions/${props.versionId}/uncertainty`,'post',{settings:props.settings});page.value=1;await nextTick();draw(result.value.records.at(-1))}catch(e){error.value=e.message}finally{loading.value=false}}
function onToggle(e){if(e.target.open&&!result.value)load()}
function draw(row){
  if(!row||!chart.value)return
  const records=result.value.records||[], traces=[]
  const trajectory=records.filter(p=>[p.north,p.east,p.tvd].every(v=>Number.isFinite(Number(v))))
  if(trajectory.length>1){
    traces.push({type:'scatter3d',mode:'lines',name:'完整实测轨迹',x:trajectory.map(p=>Number(p.north)),y:trajectory.map(p=>Number(p.east)),z:trajectory.map(p=>Number(p.tvd)),line:{color:trajectoryColors.ACTUAL,width:2.2},customdata:trajectory.map(p=>[p.md]),hovertemplate:'完整轨迹<br>MD %{customdata[0]:.2f} m<extra></extra>'})
  }
  const center=[Number(row.north)||0,Number(row.east)||0,Number(row.tvd)||0]
  traces.push({type:'scatter3d',mode:'markers',name:`选中测点 MD ${row.md} m`,x:[center[0]],y:[center[1]],z:[center[2]],marker:{size:6,color:'#dc2626'},hovertemplate:'选中测点<br>MD %{text:.2f} m<extra></extra>',text:[Number(row.md)]})
  const axes=[row.semi_major,row.semi_middle,row.semi_minor],basis=row.eigenvectors||[[1,0,0],[0,1,0],[0,0,1]]
  if(axes[0]==null)axes.fill(row.radius_m)
  for(const [a,b] of [[0,1],[0,2],[1,2]]){
    const points=Array.from({length:81},(_,i)=>{const t=i*Math.PI/40;return [0,1,2].map(d=>center[d]+result.value.k*(axes[a]*Math.cos(t)*basis[d][a]+axes[b]*Math.sin(t)*basis[d][b]))})
    traces.push({type:'scatter3d',mode:'lines',name:'误差椭球边界',x:points.map(p=>p[0]),y:points.map(p=>p[1]),z:points.map(p=>p[2]),line:{color:'#dc2626',width:3},showlegend:a===0&&b===1})
  }
  Plotly.react(chart.value,traces,{title:{text:`MD ${row.md} m · 误差椭球与整轨关系`,font:{size:13}},margin:{t:40,b:0,l:0,r:0},showlegend:true,legend:{orientation:'h'},scene:{aspectmode:'data',camera:{eye:{x:2,y:2,z:1.2}},xaxis:{title:{text:'北向（m）'}},yaxis:{title:{text:'东向（m）'}},zaxis:{title:{text:'垂向（m）'},autorange:'reversed'}}},{responsive:true,displaylogo:false})
}
onBeforeUnmount(()=>{if(chart.value)Plotly.purge(chart.value)})
</script>
<style scoped>.uncertainty-result{width:100%;margin:12px 0;padding:0 12px;border:1px solid var(--el-border-color-light)}summary{cursor:pointer;padding:12px 0;font-weight:600}.uncertainty-chart{height:320px}.uncertainty-result p{font-size:12px;line-height:1.6}</style>
