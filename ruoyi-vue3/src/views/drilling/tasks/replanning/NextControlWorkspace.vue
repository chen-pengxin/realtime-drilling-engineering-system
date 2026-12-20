<template>
  <DrillingPageFrame title="下步控制">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <EngineeringWorkspace ref="workspace" task-type="replanning" title="下步控制" table-label="下步规划表"
      :well-label="wellLabel" :inputs-loading="loading" :has-result="!!result" :trajectories="trajectories"
      :show-task-actions="false" :show-risk-footer="false" :show-targets="false" @refresh="refresh">
      <template #toolbar><el-button text icon="Refresh" :loading="loading" @click="refresh">刷新轨迹</el-button></template>
      <template #input>
        <el-alert v-if="inputIssue" :title="inputIssue" type="info" :closable="false" show-icon />
        <el-form label-position="top" class="control-form">
          <section class="form-section" aria-labelledby="interval-heading">
            <div class="section-heading"><h3 id="interval-heading">规划井段</h3><el-button text size="small" @click="resetDefaults">恢复默认值</el-button></div>
            <el-form-item label="进尺单位">
              <el-radio-group v-model="lengthMode" aria-label="规划进尺单位">
                <el-radio-button value="stands">立根数</el-radio-button>
                <el-radio-button value="meters">米数</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="lengthMode === 'stands'" label="规划立根数" for="next-control-stand-count">
              <el-input-number id="next-control-stand-count" v-model="standCount" :min="1" :max="Math.floor(180 / standLengthM)" :step="1" :precision="0" controls-position="right" />
              <span class="unit">立根</span>
            </el-form-item>
            <el-form-item v-else label="规划进尺" for="next-control-forecast-length">
              <el-input-number id="next-control-forecast-length" v-model="meterLength" :min="0.01" :max="180" :step="1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="steering-heading">
            <div class="section-heading"><h3 id="steering-heading">导向参数</h3></div>
            <el-form-item label="滑动钻进造斜率" for="next-control-slide-dls">
              <el-input-number id="next-control-slide-dls" v-model="form.max_dogleg_deg_per_30m" :min="0.01" :max="30" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            <el-form-item label="复合钻进造斜率" for="next-control-rotary-dls">
              <el-input-number id="next-control-rotary-dls" v-model="form.rotary_dogleg_deg_per_30m" :min="0" :max="10" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            <el-form-item v-if="form.rotary_dogleg_deg_per_30m > 0" label="复合钻进曲率方向（高边基准）" for="next-control-rotary-toolface">
              <el-input-number id="next-control-rotary-toolface" v-model="form.rotary_toolface_deg" :min="0" :max="359.99" :step="1" :precision="2" controls-position="right" />
              <span class="unit">°</span>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="limits-heading">
            <div class="section-heading"><h3 id="limits-heading">求解约束</h3></div>
            <el-form-item label="连续滑动进尺上限" for="next-control-slide-limit-enabled">
              <el-switch id="next-control-slide-limit-enabled" v-model="slideLimitEnabled" active-text="启用" inactive-text="不限" />
            </el-form-item>
            <el-form-item v-if="slideLimitEnabled" label="上限值" for="next-control-slide-limit">
              <el-input-number id="next-control-slide-limit" v-model="form.max_continuous_slide_m" :min="0.1" :max="500" :step="1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="checks-heading">
            <div class="section-heading"><h3 id="checks-heading">结果校核</h3></div>
            <el-form-item label="轨迹最大偏差允许值" for="next-control-deviation-limit">
              <el-input-number id="next-control-deviation-limit" v-model="form.max_deviation_m" :min="0.1" :max="100" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
            </el-form-item>
          </section>
          <el-alert v-if="resultStale" title="参数已更改，请重新生成下步规划" type="warning" :closable="false" show-icon />
          <el-button class="solve-button" type="primary" :disabled="!!inputIssue || loading || !actual || !design" :loading="busy" @click="solve">{{ resultStale ? '重新生成下步规划' : '生成下步规划' }}</el-button>
        </el-form>
      </template>
      <template #solutions>
        <el-alert v-if="resultStale" title="上次规划结果" type="warning" :closable="false" show-icon />
        <el-descriptions v-if="result" :column="1" border>
          <el-descriptions-item label="规划进尺">{{ number(result.summary.total_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="滑动 / 复合进尺">{{ number(result.summary.slide_length_m) }} / {{ number(result.summary.composite_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="最长连续滑动进尺">{{ number(result.summary.max_single_slide_m, 3) }} m</el-descriptions-item>
          <el-descriptions-item label="连续滑动进尺上限">{{ resultInputs.max_continuous_slide_m ? `${number(resultInputs.max_continuous_slide_m)} m` : '不限' }}</el-descriptions-item>
          <el-descriptions-item label="求解约束"><el-tag :type="result.summary.constraints_satisfied ? 'success' : 'danger'">{{ result.summary.constraints_satisfied ? '通过' : '未通过' }}</el-tag></el-descriptions-item>
          <el-descriptions-item label="轨迹最大偏差">{{ number(result.summary.max_deviation_3d_m, 4) }} m</el-descriptions-item>
          <el-descriptions-item label="轨迹最大偏差允许值">{{ number(resultInputs.max_deviation_m) }} m</el-descriptions-item>
          <el-descriptions-item label="轨迹偏差校核"><el-tag :type="deviationPassed ? 'success' : 'danger'">{{ deviationPassed ? '通过' : '未通过' }}</el-tag></el-descriptions-item>
        </el-descriptions>
        <el-empty v-else description="暂无下步规划结果" :image-size="50" />
      </template>
      <template #table>
        <div class="control-table">
          <el-alert v-if="resultStale" title="上次规划结果" type="warning" :closable="false" show-icon />
          <el-alert v-else-if="result && !result.summary.constraints_satisfied" title="求解约束未通过" type="error" :closable="false" show-icon />
          <el-alert v-else-if="result && !deviationPassed" title="轨迹偏差校核未通过" type="warning" :closable="false" show-icon />
          <el-alert v-if="result" title="规划轨迹防碰复核：未执行" type="info" :closable="false" show-icon />
          <el-table :data="result?.single_instructions || []" border empty-text="暂无下步规划结果">
            <el-table-column prop="stand_index" label="立根" width="70" />
            <el-table-column prop="single_index" label="单根" width="70" />
            <el-table-column label="井段测深（m）" min-width="172"><template #default="{row}">{{ number(row.start_md) }} – {{ number(row.end_md) }}</template></el-table-column>
            <el-table-column label="进尺（m）" min-width="90"><template #default="{row}">{{ number(row.length_m) }}</template></el-table-column>
            <el-table-column label="钻进方式" min-width="105"><template #default="{row}">{{ row.mode_code === 1 ? '滑动钻进' : '复合钻进' }}</template></el-table-column>
            <el-table-column label="工具面角（°）" min-width="125"><template #default="{row}">{{ row.mode_code === 1 ? number(row.toolface_deg) : '' }}</template></el-table-column>
          </el-table>
        </div>
      </template>
      <template #context>
        <el-descriptions :column="1" border>
          <el-descriptions-item label="预测状态">{{ predictionStatus }}</el-descriptions-item>
          <el-descriptions-item label="防碰评价状态">{{ evaluationStatus }}</el-descriptions-item>
          <el-descriptions-item label="实钻版本">{{ actual ? `v${actual.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="设计版本">{{ design ? `v${design.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="起算测深">{{ lastStation ? `${number(lastStation.md)} m` : '—' }}</el-descriptions-item>
        </el-descriptions>
      </template>
    </EngineeringWorkspace>
  </DrillingPageFrame>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { listWellbores, trajectoryVersion } from '@/api/drillingRegistry'
import { getCurrentEngineeringConfig } from '@/api/drillingWellGroup'
import request from '@/utils/request'
import { calculateNextControl } from '@/api/drilling'
import { isDrillingTarget } from '@/utils/drillingTarget'
import { liveRequestMessage } from '@/utils/liveDrillingSelection'
import { trajectoryColors } from '@/utils/trajectoryColors'
import { useDrillingContext } from '../../composables/useDrillingContext'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'

const defaults = { single_length_m: 9, singles_per_stand: 3, max_dogleg_deg_per_30m: 6, rotary_dogleg_deg_per_30m: null, rotary_toolface_deg: null, max_continuous_slide_m: null, max_deviation_m: 10 }
const form = reactive({ ...defaults })
const lengthMode = ref('stands'), standCount = ref(1), meterLength = ref(27), slideLimitEnabled = ref(false), evaluation = shallowRef()
const standLengthM = computed(() => form.single_length_m * form.singles_per_stand)
const forecastLengthM = computed(() => lengthMode.value === 'stands' ? standCount.value * standLengthM.value : meterLength.value)
const predictionStatus = computed(() => evaluation.value?.prediction?.input_is_current ? '当前版本已有结果' : '无当前版本结果')
const evaluationStatus = computed(() => ({ CURRENT: '当前版本已完成', NO_NEIGHBORS: '无邻井', RUNNING: '计算中', QUEUED: '排队中' })[evaluation.value?.evaluation_state] || '待评价')
const planningInputs = computed(() => ({
  ...form,
  forecast_length_m: forecastLengthM.value,
  rotary_toolface_deg: form.rotary_dogleg_deg_per_30m > 0 ? form.rotary_toolface_deg : 0,
  max_continuous_slide_m: slideLimitEnabled.value ? form.max_continuous_slide_m : 0,
}))
function resetDefaults() {
  Object.assign(form, { ...defaults, single_length_m: form.single_length_m })
  lengthMode.value = 'stands'; standCount.value = 1; meterLength.value = standLengthM.value; slideLimitEnabled.value = false
}
const { wellGroupId, selectedWellboreId } = useDrillingContext()
const workspace = ref(), loading = ref(false), busy = ref(false), error = ref('')
const bore = shallowRef(), actual = shallowRef(), design = shallowRef(), completed = shallowRef()
const result = computed(() => completed.value?.response)
const resultInputs = computed(() => completed.value?.inputs)
const resultStale = computed(() => !!resultInputs.value && Object.keys(resultInputs.value).some(key => resultInputs.value[key] !== planningInputs.value[key]))
const deviationPassed = computed(() => !!result.value && result.value.summary.max_deviation_3d_m <= resultInputs.value.max_deviation_m)
let read, run
const wellLabel = computed(() => [bore.value?.well_name, bore.value?.wellbore_name].filter(Boolean).join(' / '))
const lastStation = computed(() => actual.value?.stations?.at(-1))
const inRange = (value, min, max) => Number.isFinite(value) && value >= min && value <= max
const inputIssue = computed(() => {
  if (loading.value || !bore.value) return ''
  if (!isDrillingTarget(bore.value)) return '仅正钻井眼可生成下步规划'
  if (actual.value?.quality_status !== 'READY' || design.value?.quality_status !== 'READY') return '须具备有效实钻测斜及已发布的设计轨迹'
  if (lengthMode.value === 'stands' && (!Number.isInteger(standCount.value) || standCount.value < 1)) return '请填写规划立根数'
  if (!inRange(forecastLengthM.value, 0.01, 180)) return '规划进尺须在 0.01～180 m 之间'
  if (!inRange(form.max_dogleg_deg_per_30m, 0.01, 30)) return '请填写滑动钻进造斜率（0.01～30 °/30 m）'
  if (!inRange(form.rotary_dogleg_deg_per_30m, 0, 10)) return '请填写复合钻进造斜率（0～10 °/30 m）'
  if (form.rotary_dogleg_deg_per_30m > 0 && !inRange(form.rotary_toolface_deg, 0, 359.99)) return '请填写复合钻进曲率方向（0～359.99°）'
  if (slideLimitEnabled.value && !inRange(form.max_continuous_slide_m, 0.1, 500)) return '请填写连续滑动进尺上限（0.1～500 m）'
  if (!inRange(form.max_deviation_m, 0.1, 100)) return '请填写轨迹最大偏差允许值（0.1～100 m）'
  return ''
})
const number = (value, digits = 2) => value == null ? '—' : Number(value).toFixed(digits)
const trajectories = computed(() => [
  ...(lastStation.value ? [{ id: 'actual', kind: 'ACTUAL', label: '实钻轨迹', points: actual.value.plot_stations || actual.value.stations, focusPoint: lastStation.value, color: trajectoryColors.ACTUAL }] : []),
  ...(design.value?.stations?.length ? [{ id: 'design', kind: 'DESIGN', label: '设计轨迹', points: design.value.plot_stations || design.value.stations, color: trajectoryColors.DESIGN }] : []),
  ...(!resultStale.value && result.value?.simulated_trajectory?.length ? [{ id: 'next-control', kind: 'PLANNED', label: '下步规划轨迹', points: result.value.simulated_trajectory, color: trajectoryColors.PLANNED }] : []),
])

function clearRun() { run?.abort(); run = null; busy.value = false; completed.value = undefined }
async function refresh() {
  read?.abort(); clearRun()
  bore.value = actual.value = design.value = undefined
  evaluation.value = undefined
  error.value = ''; loading.value = false
  const group = wellGroupId.value, id = selectedWellboreId.value
  if (!group || !id) return
  const controller = read = new AbortController()
  const options = { signal: controller.signal, silentError: true }
  loading.value = true
  try {
    const rows = await listWellbores(group, options)
    if (controller.signal.aborted) return
    form.single_length_m = defaults.single_length_m
    try {
      const config = await getCurrentEngineeringConfig()
      if (controller.signal.aborted) return
      const defaultsJson = config?.algorithm_defaults_json || {}
      const rodLength = Number(defaultsJson.prediction?.rodLengthM)
      if (Number.isFinite(rodLength) && rodLength >= 3 && rodLength <= 20) form.single_length_m = rodLength
    } catch { /* Keep the system default when engineering configuration is unavailable. */ }
    standCount.value = 1
    meterLength.value = standLengthM.value
    if (controller.signal.aborted) return
    const selected = rows.find(row => Number(row.wellbore_id) === Number(id))
    if (!selected) throw new Error('井眼不属于当前井组')
    bore.value = selected
    if (!isDrillingTarget(selected) || !selected.actual_version_id || !selected.design_version_id) return
    const [a, d, latest] = await Promise.all([
      trajectoryVersion(group, selected.actual_version_id, undefined, options),
      trajectoryVersion(group, selected.design_version_id, selected.actual_version_id, options),
      request({ url: `/api/drilling/well-groups/${group}/automation/latest`, params: { wellboreId: id, includeProfiles: false }, silentError: true }).catch(() => undefined),
    ])
    if (!controller.signal.aborted) { actual.value = a; design.value = d; evaluation.value = latest }
  } catch (e) {
    if (!controller.signal.aborted) error.value = liveRequestMessage(e, '轨迹读取失败')
  } finally { if (!controller.signal.aborted) loading.value = false }
}
async function solve() {
  if (inputIssue.value || busy.value || loading.value || !actual.value || !design.value) return
  clearRun(); error.value = ''
  const { max_deviation_m, ...solverInputs } = planningInputs.value
  const controller = run = new AbortController()
  busy.value = true
  try {
    const response = await calculateNextControl({ ...solverInputs, well_group_id: Number(wellGroupId.value),
      wellbore_id: Number(selectedWellboreId.value), actual_survey_version_id: actual.value.survey_version_id,
      design_survey_version_id: design.value.survey_version_id }, controller.signal)
    if (controller.signal.aborted) return
    completed.value = { response, inputs: { ...solverInputs, max_deviation_m } }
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
window.addEventListener('drilling-automation-updated', onUpdate)
onBeforeUnmount(() => { read?.abort(); clearRun(); window.removeEventListener('drilling-automation-updated', onUpdate) })
</script>

<style scoped>
.control-form { padding: 12px 2px 20px; }
.form-section { padding: 14px 12px 4px; margin-bottom: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.section-heading h3 { margin: 0; font-size: 14px; font-weight: 600; color: var(--el-text-color-primary); }
.control-form :deep(.el-input-number) { width: calc(100% - 38px); }
.unit { margin-left: 8px; color: var(--el-text-color-secondary); white-space: nowrap; }
.solve-button { width: 100%; margin-top: 12px; }
.control-table { padding: 12px; display: grid; gap: 12px; }
</style>
