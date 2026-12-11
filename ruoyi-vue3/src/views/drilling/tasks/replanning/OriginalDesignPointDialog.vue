<template>
  <ResizableDialog v-model="open" title="从原始设计方案选点" width="min(1100px, calc(100vw - 32px))" append-to-body :close-on-click-modal="false">
    <p>点击原始设计轨迹或设计测点，核对后设为再规划目标点。</p>
    <div class="point-toolbar">
      <span>原始设计 v{{design?.version_no||'—'}}</span>
      <QuantityInput v-model="locateMd" quantity="md" canonical-unit="m" aria-label="定位原始设计测深" :controls="false"/>
      <el-button :disabled="locateMd==null||!stations.length" @click="locate">定位测深</el-button>
    </div>
    <TrajectoryPlot v-if="open" class="design-picker-plot" :trajectories="tracks" selectable :markers="true" :selection="selected?{md:selected.md}:null" @point-select="select($event.station)"/>
    <p v-if="selected" role="status">已选测深 {{format(selected.md)}} m；北坐标 {{format(selected.north)}} m，东坐标 {{format(selected.east)}} m，垂深 {{format(selected.tvd)}} m；井斜 {{format(selected.inclination)}}°，方位 {{format(selected.azimuth)}}°。</p>
    <el-table :data="pageRows" highlight-current-row row-key="md" max-height="250" @row-click="select">
      <QuantityColumn v-for="column in columns" :key="column.key" :prop="column.key" :label="column.label" min-width="125"/>
      <el-table-column label="操作" width="115"><template #default="{row}"><el-button link type="primary" @click.stop="select(row)">{{selected?.md===Number(row.md)?'已选择':'选为目标'}}</el-button></template></el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" :page-size="50" :total="stations.length" layout="total, prev, pager, next, jumper"/>
    <template #footer><el-button @click="open=false">取消</el-button><el-button type="primary" :disabled="!selected" @click="confirm">确定目标点</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import ResizableDialog from '@/components/ResizableDialog.vue'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import {designPointAt,nearestDesignPoint} from '@/utils/designPointSelection'
const props=defineProps({design:Object}),emit=defineEmits(['select'])
const open=ref(false),page=ref(1),selected=ref(null),locateMd=ref(null)
const stations=computed(()=>props.design?.stations||[])
const tracks=computed(()=>stations.value.length?[{id:'original-design-picker',label:'原始设计方案',kind:'DESIGN',survey_version_id:props.design?.survey_version_id,reference:props.design?.reference||{},points:stations.value}]:[])
const pageRows=computed(()=>stations.value.slice((page.value-1)*50,page.value*50))
const columns=[{key:'md',label:'测深（m）'},{key:'north',label:'北坐标（m）'},{key:'east',label:'东坐标（m）'},{key:'tvd',label:'垂深（m）'},{key:'inclination',label:'井斜角（°）'},{key:'azimuth',label:'方位角（°）'}]
const format=value=>Number(value).toFixed(3)
function select(row){selected.value=designPointAt(stations.value,row?.md)}
function locate(){const point=nearestDesignPoint(stations.value,locateMd.value);if(point){select(point);page.value=Math.floor(stations.value.findIndex(row=>Number(row.md)===point.md)/50)+1}}
function show(){selected.value=null;locateMd.value=null;page.value=1;open.value=true}
function confirm(){if(!selected.value)return;emit('select',{...selected.value,survey_version_id:props.design.survey_version_id});open.value=false}
watch(()=>props.design?.survey_version_id,()=>{open.value=false;selected.value=null})
defineExpose({show})
</script>
<style scoped>
.point-toolbar{display:flex;align-items:center;gap:12px;margin-bottom:12px}.point-toolbar .el-input-number{max-width:210px}.design-picker-plot{height:330px}.el-pagination{margin-top:12px}
</style>
