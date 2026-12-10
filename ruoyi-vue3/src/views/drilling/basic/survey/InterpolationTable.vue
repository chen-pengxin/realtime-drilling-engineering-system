<template>
  <aside class="interpolation-panel">
    <div class="interpolation-header">
      <div>
        <h3>最小曲率插值轨迹</h3>
        <p>{{ trajectoryLabel }} · 与图中一致的最小曲率插值点 · {{ rows.length }} 点</p>
      </div>
      <el-button size="small" icon="Download" :disabled="!rows.length" @click="exportCsv">导出 CSV</el-button>
    </div>
    <div class="interpolation-table-wrap">
      <el-table :data="rows" height="100%" border size="small" empty-text="暂无插值轨迹数据">
        <el-table-column type="index" label="序号" width="58" align="center" />
        <el-table-column label="测深（m）" min-width="90" align="right"><template #default="scope">{{ format(scope.row.md) }}</template></el-table-column>
        <el-table-column label="井斜角（°）" min-width="92" align="right"><template #default="scope">{{ format(scope.row.inclination) }}</template></el-table-column>
        <el-table-column label="方位角（°）" min-width="92" align="right"><template #default="scope">{{ format(scope.row.azimuth) }}</template></el-table-column>
        <el-table-column label="北坐标（m）" min-width="100" align="right"><template #default="scope">{{ format(scope.row.north) }}</template></el-table-column>
        <el-table-column label="东坐标（m）" min-width="100" align="right"><template #default="scope">{{ format(scope.row.east) }}</template></el-table-column>
        <el-table-column label="垂深（m）" min-width="92" align="right"><template #default="scope">{{ format(scope.row.tvd) }}</template></el-table-column>
      </el-table>
    </div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import { downloadBlob } from '@/api/drillingRegistry'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  trajectory: { type: Object, default: null }
})

const trajectoryLabel = computed(() => {
  const row = props.trajectory || {}
  const kind = row.trajectory_kind === 'DESIGN' ? '设计轨道' : '实钻测斜'
  const well = row.well_name || row.well_code || row.wellbore_name || '当前轨迹'
  return `${well} · ${kind} v${row.version_no || 1}`
})

const columns = [
  { key: 'md', label: '测深（m）' },
  { key: 'inclination', label: '井斜角（°）' },
  { key: 'azimuth', label: '方位角（°）' },
  { key: 'north', label: '北坐标（m）' },
  { key: 'east', label: '东坐标（m）' },
  { key: 'tvd', label: '垂深（m）' }
]

function format(value) {
  if (value == null || value === '') return '—'
  const number = Number(value)
  return Number.isFinite(number) ? number.toFixed(3) : '—'
}

function csvCell(value) {
  const text = value == null ? '' : String(value)
  return `"${text.replaceAll('"', '""')}"`
}

function exportCsv() {
  if (!props.rows.length) return
  const lines = [
    ['序号', ...columns.map(column => column.label)],
    ...props.rows.map((row, index) => [index + 1, ...columns.map(column => row[column.key])])
  ]
  const csv = '\ufeff' + lines.map(line => line.map(csvCell).join(',')).join('\r\n')
  const well = props.trajectory?.well_code || props.trajectory?.well_name || '轨迹'
  const filename = `${String(well).replace(/[\\/:*?"<>|]/g, '_')}_最小曲率插值轨迹.csv`
  downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), filename)
}
</script>

<style scoped>
.interpolation-panel{display:flex;flex-direction:column;min-width:0;min-height:0;height:100%;border:1px solid var(--el-border-color);border-radius:4px;padding:10px;background:var(--el-bg-color)}
.interpolation-header{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:44px;margin-bottom:8px}
.interpolation-header h3{margin:0 0 4px;font-size:15px;font-weight:600;line-height:1.3;color:var(--el-text-color-primary)}
.interpolation-header p{margin:0;font-size:12px;line-height:1.4;color:var(--el-text-color-secondary)}
.interpolation-table-wrap{flex:1;min-height:0;overflow:hidden}
.interpolation-panel :deep(.el-table){width:100%}
.interpolation-panel :deep(.el-table .cell){padding-left:4px;padding-right:4px;white-space:nowrap;font-variant-numeric:tabular-nums}
</style>
