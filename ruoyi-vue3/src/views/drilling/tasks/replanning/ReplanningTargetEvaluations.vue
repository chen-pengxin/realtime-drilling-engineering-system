<template>
  <el-divider content-position="left">靶区评价</el-divider>
  <el-table :data="rows ?? []" border empty-text=" ">
    <el-table-column prop="target_name" label="靶区名称" min-width="150" />
    <el-table-column label="靶体类型" width="125">
      <template #default="{ row }">{{ shapeLabel(row.target_type) }}</template>
    </el-table-column>
    <el-table-column label="评价依据" min-width="210">
      <template #default="{ row }">{{ basis(row) }}</template>
    </el-table-column>
    <el-table-column label="评价结果" width="125">
      <template #default="{ row }"><el-tag v-if="verdict(row)" :type="verdictType(row)">{{ verdict(row) }}</el-tag></template>
    </el-table-column>
    <el-table-column label="入靶点测深（m）" width="145">
      <template #default="{ row }">{{ metric(row.entry?.md) }}</template>
    </el-table-column>
    <el-table-column label="入靶点坐标（N/E/TVD，m）" min-width="275">
      <template #default="{ row }">{{ coordinates(row.entry) }}</template>
    </el-table-column>
    <el-table-column label="靶平面内靶心距（m）" width="150">
      <template #default="{ row }">{{ metric(row.target_center_distance_m) }}</template>
    </el-table-column>
    <el-table-column label="横向偏差（m）" width="130">
      <template #default="{ row }">{{ metric(row.target_lateral_offset_m) }}</template>
    </el-table-column>
    <el-table-column label="上下偏差（m）" width="130">
      <template #default="{ row }">{{ metric(row.target_vertical_offset_m) }}</template>
    </el-table-column>
    <el-table-column label="入靶精度（%）" width="125">
      <template #default="{ row }">{{ metric(row.circle_accuracy_percent) }}</template>
    </el-table-column>
    <el-table-column label="上下方向中靶概率（%）" width="175">
      <template #default="{ row }">{{ metric(row.target_box_probability == null ? null : row.target_box_probability * 100) }}</template>
    </el-table-column>
    <el-table-column label="前向延伸（m）" width="135">
      <template #default="{ row }">{{ metric(row.entry?.tangent_extension_m, 4) }}</template>
    </el-table-column>
  </el-table>
</template>

<script setup>
import {targetShapeLabel,targetEvaluationBasis} from '@/utils/targetRegions'

defineProps({ rows: Array })

function metric(value, digits = 2) {
  return value != null && value !== '' && Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : ''
}
function coordinates(entry) {
  const values = [entry?.north, entry?.east, entry?.tvd].map(value => metric(value))
  return values.some(Boolean) ? values.join(' / ') : ''
}
function shapeLabel(value) {
  return targetShapeLabel(value)
}
function basis(row) {
  return targetEvaluationBasis(row.target_type)
}
function verdict(row) {
  if (row.status === 'ERROR') return '评价失败'
  if (row.status === 'NO_ENTRY') return row.target_type === 'BOX' ? '未找到盒体中心截面交点' : '未找到靶面交点'
  if (row.entered === true) return '已入靶'
  if (row.entered === false) return '未入靶'
  return ''
}
function verdictType(row) {
  if (row.status === 'ERROR' || row.entered === false || row.status === 'NO_ENTRY') return 'danger'
  return 'success'
}
</script>
