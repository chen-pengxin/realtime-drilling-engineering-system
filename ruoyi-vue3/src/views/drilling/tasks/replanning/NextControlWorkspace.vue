<template>
  <DrillingPageFrame title="下步控制">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <EngineeringWorkspace ref="workspace" task-type="replanning" title="下步控制" table-label="下步规划表"
      :well-label="wellLabel" :inputs-loading="loading" :has-result="!!result" :trajectories="trajectories"
      :show-task-actions="false" :show-risk-footer="false" :show-targets="false" @refresh="refresh">
      <template #toolbar><el-button text icon="Refresh" :loading="loading" @click="refresh">刷新轨迹</el-button></template>
      <template #input>
        <el-alert v-if="inputIssue" :title="inputIssue" type="info" :closable="false" />
        <el-form label-position="top" class="control-form" :disabled="loading || busy">
          <el-form-item v-for="field in fields" :key="field.key" :label="field.label">
            <el-input-number v-model="form[field.key]" :min="field.min" :max="field.max"
              :step="field.step" :precision="field.precision" controls-position="right" :placeholder="field.placeholder" />
          </el-form-item>
          <p>规划进尺留空时计算前方一个立柱。连续滑动上限为 0 时不限。</p>
          <el-button type="primary" :disabled="!!inputIssue || loading || !actual || !design" :loading="busy" @click="solve">生成下步规划</el-button>
        </el-form>
      </template>
      <template #solutions>
        <el-descriptions v-if="result" :column="1" border>
          <el-descriptions-item label="规划进尺">{{ number(result.summary.total_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="滑动 / 复合进尺">{{ number(result.summary.slide_length_m) }} / {{ number(result.summary.composite_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="导向约束">{{ result.summary.constraints_satisfied ? '通过' : '未通过' }}</el-descriptions-item>
          <el-descriptions-item label="轨迹最大偏差">{{ number(result.summary.max_deviation_3d_m) }} m</el-descriptions-item>
        </el-descriptions>
        <el-empty v-else description="暂无下步规划结果" :image-size="50" />
      </template>
      <template #table>
        <div class="control-table">
          <el-alert v-if="result" :title="result.summary.constraints_satisfied ? '待复核：确认防碰和现场约束后使用' : '导向约束未通过，请调整参数后重新生成'" :type="result.summary.constraints_satisfied ? 'info' : 'warning'" :closable="false" show-icon />
          <el-table :data="result?.single_instructions || []" border empty-text="暂无下步规划结果">
            <el-table-column prop="stand_index" label="立柱" width="70" />
            <el-table-column prop="single_index" label="单根" width="70" />
            <el-table-column label="井段测深（m）" min-width="172"><template #default="{row}">{{ number(row.start_md) }} – {{ number(row.end_md) }}</template></el-table-column>
            <el-table-column label="进尺（m）" min-width="90"><template #default="{row}">{{ number(row.length_m) }}</template></el-table-column>
            <el-table-column prop="drilling_mode" label="钻进方式" min-width="90" />
            <el-table-column label="工具面角（°）" min-width="112"><template #default="{row}">{{ row.mode_code===1 ? number(row.toolface_deg) : '—' }}</template></el-table-column>
          </el-table>
        </div>
      </template>
      <template #context>
        <el-descriptions :column="1" border>
          <el-descriptions-item label="实钻版本">{{ actual ? `v${actual.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="生效设计">{{ design ? `v${design.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="起算测深">{{ lastStation ? `${number(lastStation.md)} m` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="再规划参考">使用工程师复核并发布后的设计版本</el-descriptions-item>
        </el-descriptions>
      </template>
    </EngineeringWorkspace>
  </DrillingPageFrame>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { listWellbores, trajectoryVersion } from '@/api/drillingRegistry'
import { calculateNextControl } from '@/api/drilling'
import { isDrillingTarget } from '@/utils/drillingTarget'
import { liveRequestMessage } from '@/utils/liveDrillingSelection'
import { trajectoryColors } from '@/utils/trajectoryColors'
import { useDrillingContext } from '../../composables/useDrillingContext'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'

const fields = [
  { key: 'single_length_m', label: '单根长度（m）', min: 3, max: 20, step: 0.1, precision: 2, initial: 9 },
  { key: 'singles_per_stand', label: '每立柱单根数', min: 1, max: 4, step: 1, precision: 0, initial: 3 },
  { key: 'forecast_length_m', label: '规划进尺（m）', min: 0.01, max: 180, step: 1, precision: 2, placeholder: '一个立柱' },
  { key: 'max_dogleg_deg_per_30m', label: '滑动造斜率（°/30 m）', min: 0.01, max: 30, step: 0.1, precision: 2, initial: 6 },
  { key: 'rotary_dogleg_deg_per_30m', label: '复合漂移狗腿度（°/30 m）', min: 0, max: 10, step: 0.1, precision: 2, initial: 0 },
  { key: 'rotary_toolface_deg', label: '复合漂移方向（°）', min: 0, max: 359.99, step: 1, precision: 2, initial: 0 },
  { key: 'max_continuous_slide_m', label: '连续滑动上限（m）', min: 0, max: 500, step: 1, precision: 2, initial: 27 },
]
const form = reactive(Object.fromEntries(fields.map(f => [f.key, f.initial])))
const { wellGroupId, selectedWellboreId } = useDrillingContext()
const workspace = ref(), loading = ref(false), busy = ref(false), error = ref('')
const bore = shallowRef(), actual = shallowRef(), design = shallowRef(), result = shallowRef()
let read, run
const wellLabel = computed(() => [bore.value?.well_name, bore.value?.wellbore_name].filter(Boolean).join(' / '))
const lastStation = computed(() => actual.value?.stations?.at(-1))
const inputIssue = computed(() => {
  if (loading.value || !bore.value) return ''
  if (!isDrillingTarget(bore.value)) return '仅正钻井眼可生成下步规划'
  if (actual.value?.quality_status !== 'READY' || design.value?.quality_status !== 'READY') return '须具备有效实钻测斜及已发布设计'
  return ''
})
const number = value => value == null ? '—' : Number(value).toFixed(2)
const trajectories = computed(() => [
  ...(lastStation.value ? [{ id: 'actual', kind: 'ACTUAL', label: '实钻轨迹', points: actual.value.plot_stations || actual.value.stations, focusPoint: lastStation.value, color: trajectoryColors.ACTUAL }] : []),
  ...(design.value?.stations?.length ? [{ id: 'design', kind: 'DESIGN', label: '生效设计', points: design.value.plot_stations || design.value.stations, color: trajectoryColors.DESIGN }] : []),
  ...(result.value?.simulated_trajectory?.length ? [{ id: 'next-control', kind: 'PLANNED', label: '下步模拟轨迹', points: result.value.simulated_trajectory, color: trajectoryColors.PLANNED }] : []),
])

function clearRun() { run?.abort(); run = null; busy.value = false; result.value = null }
async function refresh() {
  read?.abort(); clearRun()
  bore.value = actual.value = design.value = undefined
  error.value = ''; loading.value = false
  const group = wellGroupId.value, id = selectedWellboreId.value
  if (!group || !id) return
  const controller = read = new AbortController()
  const options = { signal: controller.signal, silentError: true }
  loading.value = true
  try {
    const rows = await listWellbores(group, options)
    if (controller.signal.aborted) return
    const selected = rows.find(row => Number(row.wellbore_id) === Number(id))
    if (!selected) throw new Error('井眼不属于当前井组')
    bore.value = selected
    if (!isDrillingTarget(selected) || !selected.actual_version_id || !selected.design_version_id) return
    const [a, d] = await Promise.all([
      trajectoryVersion(group, selected.actual_version_id, undefined, options),
      trajectoryVersion(group, selected.design_version_id, selected.actual_version_id, options),
    ])
    if (!controller.signal.aborted) { actual.value = a; design.value = d }
  } catch (e) {
    if (!controller.signal.aborted) error.value = liveRequestMessage(e, '轨迹读取失败')
  } finally { if (!controller.signal.aborted) loading.value = false }
}
async function solve() {
  clearRun(); error.value = ''
  if (fields.some(f => f.key !== 'forecast_length_m' && !Number.isFinite(form[f.key]))) {
    error.value = '请填写完整的导向参数'; return
  }
  const controller = run = new AbortController()
  busy.value = true
  try {
    const response = await calculateNextControl({ ...form, well_group_id: Number(wellGroupId.value),
      wellbore_id: Number(selectedWellboreId.value), actual_survey_version_id: actual.value.survey_version_id,
      design_survey_version_id: design.value.survey_version_id }, controller.signal)
    if (controller.signal.aborted) return
    result.value = response
    await nextTick()
    if (!controller.signal.aborted && workspace.value) { workspace.value.view = 'table'; workspace.value.leftTab = 'solutions' }
  } catch (e) {
    if (!controller.signal.aborted) error.value = liveRequestMessage(e, '下步规划计算失败')
  } finally { if (!controller.signal.aborted) busy.value = false }
}
function onUpdate(event) {
  if (event.detail?.inputsChanged && Number(event.detail.wellGroupId) === Number(wellGroupId.value)) refresh()
}
watch([wellGroupId, selectedWellboreId], refresh, { immediate: true })
watch(form, clearRun)
window.addEventListener('drilling-automation-updated', onUpdate)
onBeforeUnmount(() => { read?.abort(); clearRun(); window.removeEventListener('drilling-automation-updated', onUpdate) })
</script>

<style scoped>
.control-form { padding-top: 12px; }
.control-form p { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.5; }
.control-form :deep(.el-input-number) { width: 100%; }
.control-table { padding: 12px; display: grid; gap: 12px; }
</style>
