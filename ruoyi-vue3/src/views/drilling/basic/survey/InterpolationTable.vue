<template>
  <aside class="interpolation-panel">
    <div class="interpolation-header">
      <div>
        <h3>最小曲率插值轨迹</h3>
        <p>{{ trajectoryLabel }} · {{ rows.length }} 点</p>
      </div>
      <el-button size="small" icon="Download" :disabled="!rows.length" @click="exportCsv">导出 CSV</el-button>
    </div>
    <el-form class="sampling-controls" inline @submit.prevent>
      <el-form-item label="起点类型"><el-select v-model="axis" style="width:100px"><el-option label="MD" value="MD"/><el-option label="TVD" value="TVD"/></el-select></el-form-item>
      <el-form-item :label="`起始${axis}（m）`"><el-input-number v-model="start" :min="axis==='MD'?minimumMd:minimumTvd" :max="axis==='MD'?maximumMd:maximumTvd" :precision="3" :controls="false"/></el-form-item>
      <el-form-item label="插值间距（m）"><el-input-number v-model="step" :min="0.001" :max="100" :precision="3" :step="1" :controls="false"/></el-form-item>
      <el-button type="primary" size="small" :loading="loading" :disabled="!canGenerate" @click="generate">生成插值表</el-button>
    </el-form>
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
import { computed,ref,watch } from 'vue'
import { downloadBlob } from '@/api/drillingRegistry'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  trajectory: { type: Object, default: null },
  wellGroupId: { type: Number, default: null },
  loading: { type: Boolean, default: false }
})
const emit=defineEmits(['generate'])
const axis=ref('MD'),start=ref(0),step=ref(10)
const minimumMd=computed(()=>Number(props.rows[0]?.md??0)),maximumMd=computed(()=>Number(props.rows.at(-1)?.md??0))
const minimumTvd=computed(()=>Math.min(...props.rows.map(r=>Number(r.tvd)).filter(Number.isFinite)))
const maximumTvd=computed(()=>Math.max(...props.rows.map(r=>Number(r.tvd)).filter(Number.isFinite)))
const startMinimum=computed(()=>axis.value==='MD'?minimumMd.value:minimumTvd.value)
const startMaximum=computed(()=>axis.value==='MD'?maximumMd.value:maximumTvd.value)
const canGenerate=computed(()=>props.rows.length>=2&&Number.isFinite(Number(start.value))&&Number(start.value)>=startMinimum.value&&Number(start.value)<=startMaximum.value&&Number.isFinite(Number(step.value))&&Number(step.value)>=0.001&&Number(step.value)<=100)
watch(()=>[props.trajectory?.survey_version_id,props.rows[0]?.md],()=>{start.value=minimumMd.value;step.value=10},{immediate:true})
watch(axis,()=>{start.value=axis.value==='MD'?minimumMd.value:minimumTvd.value})
function generate(){if(canGenerate.value)emit('generate',{axis:axis.value,start:Number(start.value),step:Number(step.value)})}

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
.sampling-controls{display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-bottom:4px}.sampling-controls :deep(.el-form-item){margin:0 4px 6px 0}.interpolation-header{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:44px;margin-bottom:8px}
.interpolation-header h3{margin:0 0 4px;font-size:15px;font-weight:600;line-height:1.3;color:var(--el-text-color-primary)}
.interpolation-header p{margin:0;font-size:12px;line-height:1.4;color:var(--el-text-color-secondary)}
.interpolation-table-wrap{flex:1;min-height:0;overflow:hidden}
.interpolation-panel :deep(.el-table){width:100%}
.interpolation-panel :deep(.el-table .cell){padding-left:4px;padding-right:4px;white-space:nowrap;font-variant-numeric:tabular-nums}
</style>
