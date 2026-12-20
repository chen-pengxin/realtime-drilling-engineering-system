<template>
  <DrillingPageFrame title="下步控制">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <EngineeringWorkspace ref="workspace" task-type="replanning" title="下步控制" table-label="下步规划表"
      :well-label="wellLabel" :inputs-loading="loading" :has-result="!!result" :trajectories="trajectories"
      :show-task-actions="false" :show-risk-footer="false" :show-targets="false" @refresh="refresh">
      <template #toolbar><el-button text icon="Refresh" :loading="loading" @click="refresh">刷新轨迹</el-button></template>
      <template #input>
        <el-alert v-if="inputIssue" :title="inputIssue" type="info" :closable="false" show-icon />
        <el-form label-position="top" class="control-form" :disabled="loading || busy">
          <section class="form-section" aria-labelledby="interval-heading">
            <div class="section-heading"><h3 id="interval-heading">井段与钻具</h3><el-button text size="small" @click="resetDefaults">恢复默认值</el-button></div>
            <el-form-item label="单根长度" for="next-control-single-length">
              <el-input-number id="next-control-single-length" v-model="form.single_length_m" :min="3" :max="20" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
              <div class="field-help">按钻杆单根长度拆分规划井段。</div>
            </el-form-item>
            <el-form-item label="每立柱单根数" for="next-control-singles-per-stand">
              <el-input-number id="next-control-singles-per-stand" v-model="form.singles_per_stand" :min="1" :max="4" :step="1" :precision="0" controls-position="right" />
              <span class="field-help">留空规划进尺时，按一立柱计算。</span>
            </el-form-item>
            <el-form-item label="规划进尺" for="next-control-forecast-length">
              <el-input-number id="next-control-forecast-length" v-model="form.forecast_length_m" :min="0.01" :max="180" :step="1" :precision="2" controls-position="right" placeholder="按一立柱" />
              <span class="unit">m</span>
              <div class="field-help">不填写时按一立柱（{{ number(form.single_length_m * form.singles_per_stand) }} m）规划。</div>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="steering-heading">
            <div class="section-heading"><h3 id="steering-heading">导向参数</h3></div>
            <el-form-item label="滑动钻进造斜率" for="next-control-slide-dls">
              <el-input-number id="next-control-slide-dls" v-model="form.max_dogleg_deg_per_30m" :min="0.01" :max="30" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
              <div class="field-help">滑动钻进时按高边工具面方向计算。</div>
            </el-form-item>
            <el-form-item label="复合钻进狗腿度" for="next-control-rotary-dls">
              <el-input-number id="next-control-rotary-dls" v-model="form.rotary_dogleg_deg_per_30m" :min="0" :max="10" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            <el-form-item label="复合钻进等效工具面角" for="next-control-rotary-toolface" :class="{'field-disabled': !form.rotary_dogleg_deg_per_30m}">
              <el-input-number id="next-control-rotary-toolface" v-model="form.rotary_toolface_deg" :min="0" :max="359.99" :step="1" :precision="2" controls-position="right" :disabled="!form.rotary_dogleg_deg_per_30m" />
              <span class="unit">°</span>
              <div class="field-help">仅用于复合段轨迹模型；不表示现场工具面指令。0°为高边，90°为右侧。</div>
            </el-form-item>
          </section>

          <section class="form-section" aria-labelledby="limits-heading">
            <div class="section-heading"><h3 id="limits-heading">滑动限制</h3></div>
            <el-form-item label="最大连续滑动进尺" for="next-control-slide-limit">
              <el-input-number id="next-control-slide-limit" v-model="form.max_continuous_slide_m" :min="0" :max="500" :step="1" :precision="2" controls-position="right" />
              <span class="unit">m</span>
              <div class="field-help">设为 0 表示不限制连续滑动进尺。</div>
            </el-form-item>
          </section>
          <el-alert v-if="resultStale" title="输入参数已更改，当前结果基于上次参数；请重新生成后使用。" type="warning" :closable="false" show-icon />
          <el-button class="solve-button" type="primary" :disabled="!!inputIssue || loading || !actual || !design" :loading="busy" @click="solve">{{ resultStale ? '重新生成下步规划' : '生成下步规划' }}</el-button>
        </el-form>
      </template>
      <template #solutions>
        <el-alert v-if="resultStale" title="参数已更改，以下为上次计算结果，请重新生成。" type="warning" :closable="false" show-icon />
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

const defaults = { single_length_m: 9, singles_per_stand: 3, forecast_length_m: undefined, max_dogleg_deg_per_30m: 6, rotary_dogleg_deg_per_30m: 0, rotary_toolface_deg: 0, max_continuous_slide_m: 27 }
const form = reactive({ ...defaults })
const resultStale = ref(false)
function resetDefaults() { Object.assign(form, defaults) }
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
  ...(!resultStale.value && result.value?.simulated_trajectory?.length ? [{ id: 'next-control', kind: 'PLANNED', label: '下步模拟轨迹', points: result.value.simulated_trajectory, color: trajectoryColors.PLANNED }] : []),
])

function clearRun() { run?.abort(); run = null; busy.value = false; result.value = null; resultStale.value = false }
function invalidateResult() { if (result.value) resultStale.value = true }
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
  if ([form.single_length_m, form.singles_per_stand, form.max_dogleg_deg_per_30m, form.rotary_dogleg_deg_per_30m, form.max_continuous_slide_m].some(value => !Number.isFinite(value)) || (form.forecast_length_m != null && !Number.isFinite(form.forecast_length_m))) {
    error.value = '请检查井段、导向参数和滑动限制'; return
  }
  const controller = run = new AbortController()
  busy.value = true
  try {
    const response = await calculateNextControl({ ...form, well_group_id: Number(wellGroupId.value),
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
watch(form, invalidateResult)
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
.field-help { width: 100%; margin-top: 3px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.field-disabled { opacity: .65; }
.solve-button { width: 100%; margin-top: 12px; }
.control-table { padding: 12px; display: grid; gap: 12px; }
</style>
