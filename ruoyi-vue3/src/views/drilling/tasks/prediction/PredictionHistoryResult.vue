<template>
  <el-descriptions :column="3" border>
    <el-descriptions-item label="任务">{{meta.title}}</el-descriptions-item>
    <el-descriptions-item label="时间">{{meta.created_at}}</el-descriptions-item>
    <el-descriptions-item label="状态">{{meta.status}}</el-descriptions-item>
    <el-descriptions-item label="输入测斜版本">{{record.survey_version_id}}</el-descriptions-item>
    <el-descriptions-item label="模型版本">{{record.model_version||'—'}}</el-descriptions-item>
    <el-descriptions-item label="预测距离">{{record.prediction_step??'—'}} m</el-descriptions-item>
  </el-descriptions>
  <el-tabs v-model="view">
    <el-tab-pane label="3D 轨迹" name="3d"><div v-if="view==='3d'" class="history-scene"><TrajectoryPlot :selection="selectedTrajectoryPoint" @point-select="selectTrajectoryPoint" :trajectories="trajectories" :camera="camera" :azimuth="azimuth" :hidden="hidden" @visibility-change="hidden=$event" @camera-change="onCamera"/></div></el-tab-pane>
    <el-tab-pane label="2D 投影" name="2d"><div v-if="view==='2d'" class="history-projections"><TrajectoryPlot :selection="selectedTrajectoryPoint" @point-select="selectTrajectoryPoint" v-for="projection in ['vertical','horizontal']" :key="projection" :view="projection" :trajectories="trajectories" :camera="camera" :azimuth="azimuth" :hidden="hidden" @visibility-change="hidden=$event" @camera-change="onCamera"/></div></el-tab-pane>
    <el-tab-pane label="姿态趋势" name="attitude"><div v-if="view==='attitude'" class="history-scene"><PredictionPlots :wellbore="reference" :measured="reference.stations||[]" :predicted="predicted" :hidden="hidden" @visibility-change="hidden=$event" attitude/></div></el-tab-pane>
    <el-tab-pane label="预测轨迹表" name="table"><el-table :data="predicted" max-height="520" border><el-table-column v-for="(label,key) in columns" :key="key" :label="label" min-width="110"><template #default="{row}">{{formatNumber(row[key])}}</template></el-table-column></el-table></el-tab-pane>
  </el-tabs>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {provideTrajectoryLink} from '../../composables/useTrajectoryLink'
import TrajectoryPlot from '@/components/TrajectoryPlot'
import PredictionPlots from './PredictionPlots.vue'
import {formatNumber} from './api'
import {trajectoryIdentity} from '@/utils/wellboreHierarchy'
const props=defineProps({meta:Object,record:Object,result:Object,reference:Object})
const view=ref('3d'),hidden=ref([]),camera=ref(null),azimuth=ref(0)
const viewLink=provideTrajectoryLink(),selectedTrajectoryPoint=ref(null)
watch(()=>viewLink.state.value?.azimuth,value=>{if(value!=null)azimuth.value=value})
function selectTrajectoryPoint(event){if(event.point)selectedTrajectoryPoint.value={md:event.md,reference:event.point,reference_survey_version_id:event.survey_version_id}}
function onCamera(event){camera.value=event.camera;azimuth.value=event.azimuth}
const predicted=computed(()=>props.result.predicted_stations||(props.result.predicted_pose?[props.result.predicted_pose]:[]))
const trajectories=computed(()=>[
  {...trajectoryIdentity(props.reference),id:'measured',kind:'ACTUAL',label:'历史实测轨迹',points:props.reference.plot_stations||props.reference.stations||[]},
  {...trajectoryIdentity(props.reference),id:'predicted',kind:'PREDICTED',label:'历史预测轨迹',points:[...(props.reference.stations||[]).slice(-1),...predicted.value]}
])
const columns={md:'测深（m）',inclination:'井斜角（°）',azimuth:'方位角（°）',north:'北坐标（m）',east:'东坐标（m）',tvd:'垂深（m）'}
</script>
<style scoped>.history-scene,.history-projections{height:480px;min-width:0}.history-projections{display:grid;grid-template-columns:1fr 1fr;gap:12px}</style>
