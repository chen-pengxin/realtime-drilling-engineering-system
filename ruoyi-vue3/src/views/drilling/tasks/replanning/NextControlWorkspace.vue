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
            <div class="engineering-basis">单根长度 {{ number(form.single_length_m) }} m（预测工程参数）· 立柱按 {{ form.singles_per_stand }} 根折算（项目当前无立柱配置项）</div>
            <el-form-item label="进尺单位">
              <el-radio-group v-model="lengthMode" aria-label="规划进尺单位">
                <el-radio-button value="stands">立柱数</el-radio-button>
                <el-radio-button value="meters">米数</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="lengthMode === 'stands'" label="规划立柱数" for="next-control-stand-count">
              <el-input-number id="next-control-stand-count" v-model="standCount" :min="1" :max="Math.floor(180 / standLengthM)" :step="1" :precision="0" controls-position="right" />
              <span class="unit">立柱</span>
            </el-form-item>
            <el-form-item v-else label="规划进尺" for="next-control-forecast-length">
              <el-input-number id="next-control-forecast-length" v-model="meterLength" :min="0.01" :max="180" :step="1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
            </el-form-item>
            <div class="field-help">本次规划 {{ number(forecastLengthM) }} m，算法按单根离散计算；单次上限 180 m。</div>
          </section>

          <section class="form-section" aria-labelledby="steering-heading">
            <div class="section-heading"><h3 id="steering-heading">导向参数</h3></div>
            <el-form-item label="滑动钻进曲率（造斜率）" for="next-control-slide-dls">
              <el-input-number id="next-control-slide-dls" v-model="form.max_dogleg_deg_per_30m" :min="0.01" :max="30" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
              <div class="field-help">滑动钻进时按高边工具面方向计算。</div>
            </el-form-item>
            <el-form-item label="复合钻进曲率" for="next-control-rotary-dls">
              <el-input-number id="next-control-rotary-dls" v-model="form.rotary_dogleg_deg_per_30m" :min="0" :max="10" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            <el-form-item label="复合钻进等效工具面角" for="next-control-rotary-toolface" :class="{'field-disabled': !form.rotary_dogleg_deg_per_30m}">
              <el-input-number id="next-control-rotary-toolface" v-model="form.rotary_toolface_deg" :min="0" :max="359.99" :step="1" :precision="2" controls-position="right" :disabled="!form.rotary_dogleg_deg_per_30m" />
              <span class="unit">°</span>
              <div class="field-help">复合曲率大于 0 时作为轨迹模型方向（高边基准）；不表示现场工具面指令。没有实测或设计依据时请勿用 0 代替。</div>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="limits-heading">
            <div class="section-heading"><h3 id="limits-heading">滑动限制</h3></div>
            <el-form-item label="连续滑动进尺上限">
              <el-switch v-model="slideLimitEnabled" active-text="启用" inactive-text="不限" />
            </el-form-item>
            <el-form-item v-if="slideLimitEnabled" label="最大连续滑动进尺" for="next-control-slide-limit">
              <el-input-number id="next-control-slide-limit" v-model="form.max_continuous_slide_m" :min="0.1" :max="500" :step="1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
              <div class="field-help">约束本次规划中连续滑动段的累计进尺；按现场要求设置，不使用固定默认值。</div>
            </el-form-item>
            <el-form-item label="轨迹最大偏差允许值" for="next-control-deviation-limit">
              <el-input-number id="next-control-deviation-limit" v-model="form.max_deviation_m" :min="0.1" :max="100" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
              <div class="field-help">结果校核阈值；当前算法生成候选后校核，不参与候选搜索。</div>
            </el-form-item>
          </section>
          <el-alert v-if="resultStale" title="输入参数已更改，当前结果基于上次参数；请重新生成后使用。" type="warning" :closable="false" show-icon />
          <el-button class="solve-button" type="primary" :disabled="!!inputIssue || loading || !actual || !design" :loading="busy" @click="solve">{{ resultStale ? '重新生成下步规划' : '生成下步规划' }}</el-button>
        </el-form>
      </template>
      <template #solutions>
        <el-alert v-if="result && result.summary.max_deviation_3d_m > form.max_deviation_m" :title="`轨迹最大偏差 ${number(result.summary.max_deviation_3d_m)} m，超过允许值 ${number(form.max_deviation_m)} m；结果校核未通过。`" type="error" :closable="false" show-icon />
        <el-alert v-if="resultStale" title="参数已更改，以下为上次计算结果，请重新生成。" type="warning" :closable="false" show-icon />
        <el-descriptions v-if="result" :column="1" border>
          <el-descriptions-item label="规划进尺">{{ number(result.summary.total_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="滑动 / 复合进尺">{{ number(result.summary.slide_length_m) }} / {{ number(result.summary.composite_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="连续滑动限制">{{ slideLimitEnabled ? (result.summary.constraints_satisfied ? '算法约束通过' : '算法约束未通过') : '未启用' }}</el-descriptions-item>
          <el-descriptions-item label="最大轨迹偏差校核">{{ number(result.summary.max_deviation_3d_m) }} / {{ number(form.max_deviation_m) }} m · {{ result.summary.max_deviation_3d_m <= form.max_deviation_m ? '通过' : '未通过' }}</el-descriptions-item>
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
        <el-alert :title="workflowStatus" :type="workflowType" :closable="false" show-icon />
        <el-descriptions :column="1" border class="context-details">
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
import { getCurrentEngineeringConfig } from '@/api/drillingWellGroup'
import request from '@/utils/request'
import { calculateNextControl } from '@/api/drilling'
import { isDrillingTarget } from '@/utils/drillingTarget'
import { liveRequestMessage } from '@/utils/liveDrillingSelection'
import { trajectoryColors } from '@/utils/trajectoryColors'
import { useDrillingContext } from '../../composables/useDrillingContext'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'

const defaults = { single_length_m: 9, singles_per_stand: 3, forecast_length_m: 27, max_dogleg_deg_per_30m: 6, rotary_dogleg_deg_per_30m: null, rotary_toolface_deg: 0, max_continuous_slide_m: 0, max_deviation_m: 10 }
const form = reactive({ ...defaults })
const lengthMode = ref('stands'), standCount = ref(1), meterLength = ref(27), slideLimitEnabled = ref(false), evaluation = shallowRef()
const standLengthM = computed(() => form.single_length_m * form.singles_per_stand)
const forecastLengthM = computed(() => lengthMode.value === 'stands' ? standCount.value * standLengthM.value : meterLength.value)
const workflowStatus = computed(() => { const p=evaluation.value?.prediction, state=evaluation.value?.evaluation_state; return `预测：${p?.input_is_current ? '当前版本已有结果' : '无当前版本结果'}；防碰评价：${state==='CURRENT' ? '当前版本已完成' : state==='NO_NEIGHBORS' ? '无邻井' : state==='RUNNING'||state==='QUEUED' ? '计算中' : '需刷新或完成评价'}。下步规划使用实钻与已发布设计生成，结果仍须防碰及现场复核。` })
const workflowType = computed(() => evaluation.value?.evaluation_state === 'CURRENT' || evaluation.value?.evaluation_state === 'NO_NEIGHBORS' ? 'success' : 'warning')
const resultStale = ref(false)
function resetDefaults() {
  Object.assign(form, defaults)
  lengthMode.value = 'stands'; standCount.value = 1; meterLength.value = standLengthM.value; slideLimitEnabled.value = false
}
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
  if (!Number.isFinite(forecastLengthM.value) || forecastLengthM.value <= 0 || forecastLengthM.value > 180) return '规划进尺须大于 0 且不超过 180 m'
  if (form.rotary_dogleg_deg_per_30m == null) return '请按当前钻具与实钻资料填写复合钻进曲率；无复合曲率时明确填写 0'
  return ''
})
const number = value => value == null ? '—' : Number(value).toFixed(2)
const trajectories = computed(() => [
  ...(lastStation.value ? [{ id: 'actual', kind: 'ACTUAL', label: '实钻轨迹', points: actual.value.plot_stations || actual.value.stations, focusPoint: lastStation.value, color: trajectoryColors.ACTUAL }] : []),
  ...(design.value?.stations?.length ? [{ id: 'design', kind: 'DESIGN', label: '生效设计', points: design.value.plot_stations || design.value.stations, color: trajectoryColors.DESIGN }] : []),
  ...(!resultStale.value && result.value?.simulated_trajectory?.length ? [{ id: 'next-control', kind: 'PLANNED', label: '下步模拟轨迹', points: result.value.simulated_trajectory, color: trajectoryColors.PLANNED }] : []),
])

function clearRun() { run?.abort(); run = null; busy.value = false; result.value = null; resultStale.value = false }
function invalidateResult() { if (result.value) resultStale.value = true }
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
    try {
      const config = await getCurrentEngineeringConfig()
      const defaultsJson = config?.algorithm_defaults_json || {}
      const rodLength = Number(defaultsJson.prediction?.rodLengthM)
      if (Number.isFinite(rodLength) && rodLength >= 3 && rodLength <= 20) form.single_length_m = rodLength
    } catch { /* Keep the displayed system default when engineering configuration is unavailable. */ }
    // The repository has no engineering setting for singles per stand. Keep the
    // conventional three-single conversion visible and never ask per-run input.
    form.singles_per_stand = 3
    standCount.value = 1
    meterLength.value = standLengthM.value
    form.forecast_length_m = standLengthM.value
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
  clearRun(); error.value = ''
  if ([form.single_length_m, form.singles_per_stand, form.max_dogleg_deg_per_30m, form.rotary_dogleg_deg_per_30m, (slideLimitEnabled.value ? form.max_continuous_slide_m : 0), form.max_deviation_m, forecastLengthM.value].some(value => !Number.isFinite(value)) || (form.forecast_length_m != null && !Number.isFinite(form.forecast_length_m))) {
    error.value = '请检查规划井段、曲率、约束范围'; return
  }
  const controller = run = new AbortController()
  busy.value = true
  try {
    const response = await calculateNextControl({ ...form, forecast_length_m: forecastLengthM.value, max_continuous_slide_m: slideLimitEnabled.value ? form.max_continuous_slide_m : 0, well_group_id: Number(wellGroupId.value),
      wellbore_id: Number(selectedWellboreId.value), actual_survey_version_id: actual.value.survey_version_id,
      design_survey_version_id: design.value.survey_version_id }, controller.signal)
    if (controller.signal.aborted) return
    result.value = response
    resultStale.value = false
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
watch([form, lengthMode, standCount, meterLength, slideLimitEnabled], invalidateResult, { deep: true })
window.addEventListener('drilling-automation-updated', onUpdate)
onBeforeUnmount(() => { read?.abort(); clearRun(); window.removeEventListener('drilling-automation-updated', onUpdate) })
</script>

<style scoped>
.engineering-basis { margin: 0 0 12px; padding: 8px 10px; color: var(--el-text-color-secondary); background: var(--el-fill-color-light); border-radius: 4px; font-size: 12px; }
.context-details { margin-top: 10px; }
.control-form { padding: 12px 2px 20px; }
.form-section { padding: 14px 12px 4px; margin-bottom: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.section-heading h3 { margin: 0; font-size: 14px; font-weight: 600; color: var(--el-text-color-primary); }
.control-form :deep(.el-input-number) { width: calc(100% - 38px); }
.unit { margin-left: 8px; color: var(--el-text-color-secondary); white-space: nowrap; }
.field-help { width: 100%; margin-top: 3px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.field-disabled { opacity: .65; }
.solve-button { width: 100%; margin-top: 12px; }
.control-table { padding: 12px; display: grid; gap: 12px; }
</style>
