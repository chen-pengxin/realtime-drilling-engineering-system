<template>
  <el-collapse v-model="sections">
    <el-collapse-item title="轨迹显示" name="tracks"><TrajectoryVisibility v-model="hidden" :trajectories="trajectories" /></el-collapse-item>
    <el-collapse-item title="轨迹样式" name="styles"><TrajectoryStyleSettings :trajectories="trajectories" /></el-collapse-item>
    <el-collapse-item title="显示设置" name="display">
      <div class="display-options"><el-checkbox v-model="markers">设计关键节点圆点</el-checkbox><el-checkbox v-model="showTargets">显示靶点</el-checkbox><el-checkbox v-model="showStartPoint">显示起始点</el-checkbox><el-checkbox v-model="grid">坐标网格</el-checkbox><el-checkbox v-model="legend">图例</el-checkbox></div>
      <el-form label-position="top"><el-form-item label="垂直剖面方位角"><QuantityInput quantity="azimuth" canonical-unit="deg" v-model="azimuth" :min="0" :max="360" :precision="2" /></el-form-item></el-form>
    </el-collapse-item>
    <slot />
  </el-collapse>
</template>
<script setup>
import {ref} from 'vue'
import TrajectoryVisibility from './TrajectoryVisibility.vue'
import TrajectoryStyleSettings from './TrajectoryStyleSettings.vue'
defineProps({trajectories:{type:Array,default:()=>[]}})
const sections=ref(['tracks','display'])
const hidden=defineModel('hidden'),markers=defineModel('markers'),showTargets=defineModel('showTargets'),showStartPoint=defineModel('showStartPoint'),grid=defineModel('grid'),legend=defineModel('legend'),azimuth=defineModel('azimuth')
</script>
<style scoped>.display-options{display:flex;flex-direction:column}.display-options .el-checkbox{margin:0}.el-form{margin-top:12px}</style>
