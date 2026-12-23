<template>
  <DrillingPageFrame title="下步控制">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <EngineeringWorkspace ref="workspace" task-type="replanning" title="下步控制" table-label="下步规划表" context-title="当前井眼"
      :well-label="wellLabel" :inputs-loading="loading" :has-result="!!result" :trajectories="trajectories"
      :show-task-actions="false" :show-risk-footer="false" :show-targets="false" @refresh="refresh">
      <template #toolbar>
        <el-button text icon="Refresh" :loading="loading" @click="refresh">刷新轨迹</el-button>
        <el-button text icon="Clock" :disabled="!selectedWellboreId" @click="historyState.showHistory">历史结果</el-button>
        <el-dropdown trigger="click" :disabled="!result" @command="exportResult">
          <el-button text icon="Download" :disabled="!result">导出<el-icon><ArrowDown /></el-icon></el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="bundle" :disabled="!result">下步规划报告 ZIP</el-dropdown-item>
              <el-dropdown-item command="docx" :disabled="!result">下步规划报告 Word</el-dropdown-item>
              <el-dropdown-item command="pdf" :disabled="!result">下步规划报告 PDF</el-dropdown-item>
              <el-dropdown-item command="xlsx" :disabled="!result">下步规划报告 Excel</el-dropdown-item>
              <el-dropdown-item divided command="csv" :disabled="!result">轨道表 CSV</el-dropdown-item>
              <el-dropdown-item command="witsml" :disabled="!result">轨道 WITSML</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </template>
      <template #input>
        <el-form label-position="top" class="control-form">
          <section class="form-section">
            <div class="section-heading">
              <button id="interval-heading" class="section-toggle" type="button" :aria-expanded="!collapsed.interval" aria-controls="interval-fields" @click="toggleSection('interval')">
                <span class="section-chevron" :class="{ 'is-collapsed': collapsed.interval }" aria-hidden="true"></span><span>规划井段</span>
              </button>
              <el-button text size="small" @click.stop="resetDefaults">恢复默认值</el-button>
            </div>
            <div v-show="!collapsed.interval" id="interval-fields">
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
            </div>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <button id="steering-heading" class="section-toggle" type="button" :aria-expanded="!collapsed.steering" aria-controls="steering-fields" @click="toggleSection('steering')">
                <span class="section-chevron" :class="{ 'is-collapsed': collapsed.steering }" aria-hidden="true"></span><span>导向参数</span>
              </button>
            </div>
            <div v-show="!collapsed.steering" id="steering-fields">
            <el-form-item label="滑动钻进造斜率" for="next-control-slide-dls">
              <el-input-number id="next-control-slide-dls" v-model="form.max_dogleg_deg_per_30m" :min="0.01" :max="30" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            <el-form-item label="复合钻进造斜率" for="next-control-rotary-dls">
              <el-input-number id="next-control-rotary-dls" v-model="form.rotary_dogleg_deg_per_30m" :min="-10" :max="10" :step="0.1" :precision="2" controls-position="right" />
              <span class="unit">°/30 m</span>
            </el-form-item>
            </div>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <button id="obstacles-heading" class="section-toggle" type="button" :aria-expanded="!collapsed.obstacles" aria-controls="obstacles-fields" @click="toggleSection('obstacles')">
                <span class="section-chevron" :class="{ 'is-collapsed': collapsed.obstacles }" aria-hidden="true"></span><span>防碰约束</span>
              </button>
            </div>
            <div v-show="!collapsed.obstacles" id="obstacles-fields">
              <el-form-item label="扫描方法">
                <el-select v-model="scanMethod" class="full-width">
                  <el-option label="三项扫描" value="all" />
                  <el-option label="最近距离扫描" value="closest" />
                  <el-option label="法面扫描" value="normal_plane" />
                  <el-option label="水平面扫描" value="horizontal_plane" />
                </el-select>
              </el-form-item>
              <StandardGeometrySettings :model-value="standardOptions" section="obstacles" />
              <el-form-item label="防碰约束"><el-tag type="success">分离系数 + 中心距联合约束</el-tag></el-form-item>
              <div class="two-fields">
                <el-form-item label="场景 SF 下限">
                  <el-input-number v-model="limits.minimum_sf" :min="0.01" :step="0.1" :precision="3" controls-position="right" />
                </el-form-item>
                <el-form-item label="场景最小中心距">
                  <el-input-number v-model="limits.minimum_distance_m" :min="0.1" :step="0.1" :precision="3" controls-position="right" />
                  <span class="unit">m</span>
                </el-form-item>
              </div>
              <el-form-item label="参与规划的邻井">
                <NeighborSelector :well-group-id="wellGroupId" :saving="neighborSaving" v-model="neighbors" @change="onNeighborChange" @save="saveNeighbors" @linked="reloadNeighbors" />
              </el-form-item>
            </div>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <button id="engineering-heading" class="section-toggle" type="button" :aria-expanded="!collapsed.engineering" aria-controls="engineering-fields" @click="toggleSection('engineering')">
                <span class="section-chevron" :class="{ 'is-collapsed': collapsed.engineering }" aria-hidden="true"></span><span>工程约束</span>
              </button>
            </div>
            <div v-show="!collapsed.engineering" id="engineering-fields">
              <el-form-item v-for="field in engineeringLimitFields" :key="field.key" :label="field.label" :for="`next-control-${field.key}`">
                <el-input-number :id="`next-control-${field.key}`" v-model="limits[field.key]" :min="field.min" :max="field.max" :step="0.1" :precision="3" controls-position="right" />
                <span v-if="field.unit" class="unit">{{ field.unit }}</span>
              </el-form-item>
              <el-form-item label="连续滑动进尺上限" for="next-control-slide-limit-enabled">
                <el-switch id="next-control-slide-limit-enabled" v-model="slideLimitEnabled" active-text="启用" inactive-text="不限" />
              </el-form-item>
              <el-form-item v-if="slideLimitEnabled" label="最大连续滑动进尺" for="next-control-slide-limit">
                <el-input-number id="next-control-slide-limit" v-model="form.max_continuous_slide_m" :min="0.1" :max="500" :step="1" :precision="2" controls-position="right" />
                <span class="unit">m</span>
              </el-form-item>
            </div>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <button id="objective-heading" class="section-toggle" type="button" :aria-expanded="!collapsed.objective" aria-controls="objective-fields" @click="toggleSection('objective')">
                <span class="section-chevron" :class="{ 'is-collapsed': collapsed.objective }" aria-hidden="true"></span><span>优化目标</span>
              </button>
              <el-button text size="small" @click.stop="resetObjectiveWeights">恢复默认权重</el-button>
            </div>
            <div v-show="!collapsed.objective" id="objective-fields" class="objective-settings">
              <div class="objective-overview" role="math" aria-label="总目标函数 J 等于七项加权代价之和">
                <span class="objective-total-symbol">J</span><span>=</span>
                <span v-for="(field, index) in objectiveWeightFields" :key="field.key" class="objective-sum-term">
                  <span>J<sub>{{ field.index }}</sub></span><span v-if="index < objectiveWeightFields.length - 1" class="objective-plus">+</span>
                </span>
              </div>
              <p class="objective-overview-caption">总目标值由以下七项代价相加得到；每项均由对应权重乘以该项计算值。</p>
              <div class="objective-weight-list">
                <section v-for="field in objectiveWeightFields" :key="field.key" class="objective-weight-card">
                  <el-form-item :label="field.label" :for="`next-control-${field.key}`">
                    <el-input-number :id="`next-control-${field.key}`" v-model="objectiveWeights[field.key]" :min="0" :max="1000" :step="0.1" :precision="3" controls-position="right" />
                  </el-form-item>
                  <div class="objective-term-formula" role="math" :aria-label="`${field.label}对应的计算公式`">
                    <span class="objective-term-name">J<sub>{{ field.index }}</sub></span><span>=</span>
                    <span class="objective-weight-symbol">w<sub>{{ field.index }}</sub></span><span>×</span>
                    <span v-if="field.key === 'path_position'">Σ<sub>k=1</sub><sup>N</sup> ‖r<sub>k</sub> − r<sub>ref</sub>(m<sub>k</sub>)‖<sup>2</sup></span>
                    <span v-else-if="field.key === 'terminal_position'">‖r<sub>N</sub> − r<sub>ref</sub>(m<sub>N</sub>)‖<sup>2</sup></span>
                    <span v-else-if="field.key === 'path_inclination'">Σ<sub>k=1</sub><sup>N</sup> (α<sub>k</sub> − α<sub>ref</sub>(m<sub>k</sub>))<sup>2</sup></span>
                    <span v-else-if="field.key === 'path_direction'">Σ<sub>k=1</sub><sup>N</sup> ‖t<sub>k</sub> − t<sub>ref</sub>(m<sub>k</sub>)‖<sup>2</sup></span>
                    <span v-else-if="field.key === 'terminal_direction'">‖t<sub>N</sub> − t<sub>ref</sub>(m<sub>N</sub>)‖<sup>2</sup></span>
                    <span v-else-if="field.key === 'sliding'">Σ<sub>i∈滑动单根</sub> L<sub>i</sub> / L<sub>单根</sub></span>
                    <span v-else>0.02 × Σ<sub>(i−1,i)∈连续滑动单根</sub> wrap(Δtf<sub>i</sub>)<sup>2</sup></span>
                  </div>
                  <p class="objective-term-meaning">计算意义：{{ field.meaning }}</p>
                  <p v-if="field.key === 'toolface_smoothness'" class="objective-term-note">Δtf<sub>i</sub> = wrap(tf<sub>i</sub> − tf<sub>i−1</sub>)；wrap 将角度差折算到 [−π, π]。</p>
                </section>
              </div>
              <p class="objective-legend"><strong>符号：</strong>r 为位置向量；α 为井斜角；t 为由井斜角和方位角确定的单位切向量；ref 表示设计轨道在相同测深处的插值值；m<sub>k</sub> 为第 k 个计算点的测深；N 为规划段内的计算点数。角度按弧度参与代价计算，L<sub>i</sub> 为第 i 个滑动单根长度。</p>
            </div>
          </section>

          <el-alert v-if="inputIssue" :title="inputIssue" type="info" :closable="false" show-icon />
          <el-button class="solve-button" type="primary" :disabled="!!inputIssue || loading" :loading="busy" @click="solve">生成下步规划</el-button>
        </el-form>
      </template>
      <template #solutions>
        <el-descriptions v-if="result?.summary" :column="1" border>
          <el-descriptions-item label="规划进尺">{{ number(result.summary.total_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="滑动 / 复合进尺">{{ number(result.summary.slide_length_m) }} / {{ number(result.summary.composite_length_m) }} m</el-descriptions-item>
          <el-descriptions-item label="最长连续滑动进尺">{{ number(result.summary.max_single_slide_m, 3) }} m</el-descriptions-item>
          <el-descriptions-item label="终点井斜角偏差">{{ number(result.summary.end_inc_error_deg, 3) }}°</el-descriptions-item>
          <el-descriptions-item label="终点方位角偏差">{{ number(result.summary.end_azi_error_deg, 3) }}°</el-descriptions-item>
          <el-descriptions-item label="求解约束"><el-tag type="success">通过</el-tag></el-descriptions-item>
        </el-descriptions>
        <el-descriptions v-if="result?.summary?.objective_components" :column="1" border class="objective-results" title="目标函数代价值">
          <el-descriptions-item label="井眼位置偏差">{{ number(result.summary.objective_components.path_position, 4) }}</el-descriptions-item>
          <el-descriptions-item label="终点位置偏差">{{ number(result.summary.objective_components.terminal_position, 4) }}</el-descriptions-item>
          <el-descriptions-item label="井斜角偏差">{{ number(result.summary.objective_components.path_inclination, 4) }}</el-descriptions-item>
          <el-descriptions-item label="沿程方向偏差">{{ number(result.summary.objective_components.path_direction, 4) }}</el-descriptions-item>
          <el-descriptions-item label="终点方向偏差">{{ number(result.summary.objective_components.terminal_direction, 4) }}</el-descriptions-item>
          <el-descriptions-item label="滑动钻进代价">{{ number(result.summary.objective_components.sliding, 4) }}</el-descriptions-item>
          <el-descriptions-item label="工具面变化代价">{{ number(result.summary.objective_components.toolface_smoothness, 4) }}</el-descriptions-item>
          <el-descriptions-item label="目标函数总值"><strong>{{ number(result.summary.objective_components.total, 4) }}</strong></el-descriptions-item>
        </el-descriptions>
        <el-empty v-else-if="!response" description="暂无下步规划结果" :image-size="50" />
        <el-descriptions v-if="collision" :column="1" border class="collision-results">
          <el-descriptions-item label="防碰复核">{{ collisionLabel }}</el-descriptions-item>
          <el-descriptions-item label="复核邻井数">{{ collision.neighbor_count }}</el-descriptions-item>
          <el-descriptions-item label="最小分离系数">{{ sfText }}</el-descriptions-item>
          <el-descriptions-item label="最小中心距">{{ collision.min_distance == null ? '—' : `${number(collision.min_distance, 3)} m` }}</el-descriptions-item>
        </el-descriptions>
      </template>
      <template #table>
        <div class="control-table">
          <el-alert v-if="response && !result" :title="response.message || '未生成下步规划'" type="warning" :closable="false" show-icon />
          <div v-if="result" class="table-actions">
            <el-radio-group v-model="tableMode" size="small" aria-label="下步规划表">
              <el-radio-button value="singles">逐单根</el-radio-button>
              <el-radio-button value="intervals">合并井段</el-radio-button>
            </el-radio-group>
          </div>
          <el-table :key="tableMode" :data="tableRows" border empty-text="暂无下步规划结果">
            <el-table-column v-if="tableMode === 'singles'" prop="stand_index" label="立根" width="68" />
            <el-table-column v-if="tableMode === 'singles'" prop="single_index" label="单根" width="68" />
            <el-table-column v-else prop="single_count" label="单根数" min-width="80" />
            <el-table-column label="井段测深（m）" min-width="172"><template #default="{row}">{{ number(row.start_md) }} – {{ number(row.end_md) }}</template></el-table-column>
            <el-table-column label="进尺（m）" min-width="90"><template #default="{row}">{{ number(row.length_m) }}</template></el-table-column>
            <el-table-column label="钻进方式" min-width="105"><template #default="{row}">{{ row.mode_code === 1 ? '滑动钻进' : '复合钻进' }}</template></el-table-column>
            <el-table-column :label="tableMode === 'singles' ? '工具面角（°）' : '平均工具面角（°）'" min-width="135"><template #default="{row}">{{ row.mode_code === 1 ? number(tableMode === 'singles' ? row.toolface_deg : row.mean_toolface_deg) : '' }}</template></el-table-column>
          </el-table>
        </div>
      </template>
      <template #context>
        <el-descriptions :column="1" border>
          <el-descriptions-item label="预测状态">{{ predictionStatus }}</el-descriptions-item>
          <el-descriptions-item label="防碰评价状态">{{ evaluationStatus }}</el-descriptions-item>
          <el-descriptions-item label="实钻轨迹版本">{{ actual ? `v${actual.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="设计轨迹版本">{{ design ? `v${design.version_no}` : '—' }}</el-descriptions-item>
          <el-descriptions-item label="当前测点测深">{{ lastStation ? `${number(lastStation.md)} m` : '—' }}</el-descriptions-item>
        </el-descriptions>
      </template>
    </EngineeringWorkspace>
    <TaskHistoryDialog :state="historyState" title="下步控制历史" :well-label="wellLabel" @view="viewHistory" />
  </DrillingPageFrame>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { boreNeighbors, downloadBlob, listWellbores, registry, taskHistory, taskHistoryDetail, trajectoryVersion } from '@/api/drillingRegistry'
import request from '@/utils/request'
import { calculateNextControl, exportDrillingReport, exportSurvey, getNextControlSettings } from '@/api/drilling'
import { isDrillingTarget } from '@/utils/drillingTarget'
import { liveRequestMessage } from '@/utils/liveDrillingSelection'
import { trajectoryColors } from '@/utils/trajectoryColors'
import { useDrillingContext } from '../../composables/useDrillingContext'
import StandardGeometrySettings from '../../layout/StandardGeometrySettings.vue'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'
import TaskHistoryDialog from '../../layout/TaskHistoryDialog.vue'
import { useTaskHistory } from '../../composables/useTaskHistory'
import NeighborSelector from '../../layout/NeighborSelector.vue'
import { hasIncompatibleNeighborSelection, neighborChanges } from '@/utils/neighborSelection'

const collapsed = reactive({ interval: false, steering: false, obstacles: false, engineering: false, objective: false })
function toggleSection(key) { collapsed[key] = !collapsed[key] }
const engineeringLimitFields = [
  { key: 'max_dls', label: '狗腿度上限', min: 0.01, max: 30, unit: '°/30 m' },
  { key: 'min_build', label: '造斜率下限', min: -30, max: 30, unit: '°/30 m' },
  { key: 'max_build', label: '造斜率上限', min: -30, max: 30, unit: '°/30 m' },
]
const defaultObjectiveWeights = {
  path_position: 1, terminal_position: 2.5, path_inclination: 5, path_direction: 7.5,
  terminal_direction: 12.5, sliding: 0.2, toolface_smoothness: 1,
}
const objectiveWeightFields = [
  { key: 'path_position', index: 1, label: '路径位置偏差权重', meaning: '计算规划轨迹各计算点与设计轨道在相同测深处的位置差异，控制沿程位置贴合程度。' },
  { key: 'terminal_position', index: 2, label: '终点位置偏差权重', meaning: '计算规划终点与设计轨道对应终点的位置差异，控制规划窗口出口的位置。' },
  { key: 'path_inclination', index: 3, label: '路径井斜偏差权重', meaning: '计算各计算点井斜角与设计轨道对应井斜角的差异，控制沿程井斜变化。' },
  { key: 'path_direction', index: 4, label: '路径方向偏差权重', meaning: '计算各计算点单位切向量与设计轨道对应切向量的差异，控制轨迹的空间方向。' },
  { key: 'terminal_direction', index: 5, label: '终点方向偏差权重', meaning: '计算规划终点切向量与设计轨道对应终点切向量的差异，保证规划段末端方向衔接。' },
  { key: 'sliding', index: 6, label: '滑动钻进代价权重', meaning: '统计规划段内滑动钻进单根的长度占比，滑动进尺越多，该项代价越大。' },
  { key: 'toolface_smoothness', index: 7, label: '工具面变化代价权重', meaning: '计算连续滑动单根之间的工具面变化，抑制工具面突变，使滑动控制更平滑。' },
]
const form = reactive({ max_dogleg_deg_per_30m: null, rotary_dogleg_deg_per_30m: null, max_continuous_slide_m: null })
const limits = reactive({})
const objectiveWeights = reactive({ ...defaultObjectiveWeights })
const standardOptions = reactive({ collision_scene_method: 'PREDICTED_INTERVAL_RISK', obstacle_cylinders: [] })
const scanMethod = ref('all')
const lengthMode = ref('stands'), standCount = ref(1), meterLength = ref(27), slideLimitEnabled = ref(false)
const { wellGroupId, selectedWellboreId } = useDrillingContext()
const historyState = useTaskHistory(wellGroupId, selectedWellboreId, 'NEXT_CONTROL', taskHistory)
const workspace = ref(), loading = ref(false), busy = ref(false), neighborSaving = ref(false), error = ref(''), tableMode = ref('singles')
const settings = shallowRef(), evaluation = shallowRef(), bore = shallowRef(), actual = shallowRef(), design = shallowRef()
const neighbors = ref([]), response = shallowRef()
const result = computed(() => response.value?.status === 'SUCCEEDED' && response.value?.summary?.constraints_satisfied ? response.value : undefined)
const collision = computed(() => response.value?.collision_check)
const collisionLabel = computed(() => ({ PASSED: '通过', FAILED: '未通过', NO_NEIGHBORS: '无邻井' })[collision.value?.status] || '—')
const sfText = computed(() => ({ UNBOUNDED: '∞', ELLIPSOIDS_OVERLAP: '误差椭球重叠', ELLIPSOIDS_TOUCH: '误差椭球相切' })[collision.value?.sf_status] || number(collision.value?.minimum_sf, 3))
const tableRows = computed(() => (tableMode.value === 'singles' ? result.value?.single_instructions : result.value?.slide_sheet) || [])
const standLengthM = computed(() => (settings.value?.single_length_m || 9) * (settings.value?.singles_per_stand || 3))
const forecastLengthM = computed(() => lengthMode.value === 'stands' ? standCount.value * standLengthM.value : meterLength.value)
const neighborIds = computed(() => neighbors.value
  .filter(item => item.survey_version_id != null && item.included && item.usable && !item.selection_dirty)
  .map(item => Number(item.survey_version_id)))
const predictionStatus = computed(() => evaluation.value?.prediction?.input_is_current ? '当前版本已有结果' : '无当前版本结果')
const evaluationStatus = computed(() => ({ CURRENT: '当前版本已完成', NO_NEIGHBORS: '无邻井', RUNNING: '计算中', QUEUED: '排队中' })[evaluation.value?.evaluation_state] || '待评价')
const wellLabel = computed(() => [bore.value?.well_name, bore.value?.wellbore_name].filter(Boolean).join(' / '))
const actualPoints = computed(() => actual.value?.plot_stations || actual.value?.stations)
const designPoints = computed(() => design.value?.plot_stations || design.value?.stations)
const lastStation = computed(() => actualPoints.value?.at(-1))
const inRange = (value, min, max = Infinity) => Number.isFinite(value) && value >= min && value <= max
const inputIssue = computed(() => {
  if (loading.value) return ''
  if (!wellGroupId.value) return '请选择工程井组'
  if (!settings.value) return '工程参数不可用'
  if (!bore.value) return '请选择正钻井眼'
  if (!isDrillingTarget(bore.value)) return '仅正钻井眼可生成下步规划'
  if (actual.value?.quality_status !== 'READY' || design.value?.quality_status !== 'READY') return '须具备有效实钻测斜及已发布的设计轨迹'
  if (neighborSaving.value) return '邻井关系正在保存'
  if (neighbors.value.some(item => item.selection_dirty)) return '请先保存邻井关系'
  if (hasIncompatibleNeighborSelection(neighbors.value)) return '已选邻井坐标基准不一致，请调整邻井关系'
  if (neighbors.value.some(item => (item.included || item.requested_included) && !item.usable)) return '已选邻井无可用轨迹'
  if (lengthMode.value === 'stands' && (!Number.isInteger(standCount.value) || standCount.value < 1)) return '请填写规划立根数'
  if (!inRange(forecastLengthM.value, 0.01, 180)) return '规划进尺须在 0.01～180 m 之间'
  if (!inRange(form.max_dogleg_deg_per_30m, 0.01, 30)) return '请填写滑动钻进造斜率（0.01～30 °/30 m）'
  if (!inRange(form.rotary_dogleg_deg_per_30m, -10, 10)) return '请填写复合钻进造斜率（−10～10 °/30 m）'
  for (const field of engineeringLimitFields) if (!inRange(limits[field.key], field.min, field.max)) return `请填写有效的${field.label}`
  if (!inRange(limits.minimum_sf, 0.01) || !inRange(limits.minimum_distance_m, 0.1)) return '请填写有效的场景 SF 下限和最小中心距'
  for (const field of objectiveWeightFields) if (!inRange(objectiveWeights[field.key], 0, 1000)) return `请填写有效的${field.label}`
  if (limits.min_build > limits.max_build) return '造斜率下限不得高于上限'
  if (slideLimitEnabled.value && !inRange(form.max_continuous_slide_m, 0.1, 500)) return '请填写连续滑动进尺上限（0.1～500 m）'
  return ''
})
const number = (value, digits = 2) => value == null ? '—' : Number(value).toFixed(digits)
const trajectories = computed(() => [
  ...(lastStation.value ? [{ id: 'actual', kind: 'ACTUAL', label: '实钻轨迹', points: actualPoints.value, focusPoint: lastStation.value, color: trajectoryColors.ACTUAL }] : []),
  ...(designPoints.value?.length ? [{ id: 'design', kind: 'DESIGN', label: '设计轨迹', points: designPoints.value, color: trajectoryColors.DESIGN }] : []),
  ...(result.value?.simulated_trajectory?.length ? [{ id: 'next-control', kind: 'PLANNED', label: '下步规划轨迹', points: result.value.simulated_trajectory, color: trajectoryColors.PLANNED }] : []),
])

let read, run
function clearRun() { run?.abort(); run = null; busy.value = false; response.value = undefined }
function parseJson(value) {
  if (value == null || typeof value !== 'string') return value
  try { return JSON.parse(value) } catch { return undefined }
}
async function restoreLatestResult(group, wellboreId, actualVersionId, designVersionId, signal) {
  const history = await taskHistory(group, 'next-control', wellboreId, { pageNum: 1, pageSize: 1, sort: 'created_at', order: 'desc' }, { signal, silentError: true })
  const row = history?.rows?.[0]
  if (!row?.record_key || signal.aborted) return false
  const detail = await taskHistoryDetail(group, row.record_key, wellboreId, { signal, silentError: true })
  if (signal.aborted) return false
  const detailData = detail?.data || detail
  const snapshot = Array.isArray(detailData?.snapshot) ? detailData.snapshot[0] : detailData?.snapshot
  const saved = parseJson(snapshot?.result_json)
  const sources = saved?.sources || {}
  if (!saved || saved.status !== 'SUCCEEDED' || Number(sources.actual_survey_version_id) !== Number(actualVersionId)
      || Number(sources.design_survey_version_id) !== Number(designVersionId)) return false
  response.value = saved
  return true
}
async function viewHistory(row) {
  try {
    const detail = await taskHistoryDetail(wellGroupId.value, row.record_key, selectedWellboreId.value)
    const detailData = detail?.data || detail
    const snapshot = Array.isArray(detailData?.snapshot) ? detailData.snapshot[0] : detailData?.snapshot
    const saved = parseJson(snapshot?.result_json)
    if (!saved) throw new Error('历史结果内容不可用')
    response.value = saved
    historyState.historyOpen.value = false
    await nextTick()
    if (workspace.value) { workspace.value.view = 'table'; workspace.value.leftTab = 'solutions' }
  } catch (e) {
    ElMessage.error(e.message || '历史结果读取失败')
  }
}
function resetDefaults(preserveResult = false) {
  if (!settings.value) return
  const defaults = settings.value
  Object.assign(form, { max_dogleg_deg_per_30m: defaults.max_dogleg_deg_per_30m,
    rotary_dogleg_deg_per_30m: defaults.rotary_dogleg_deg_per_30m ?? null,
    max_continuous_slide_m: defaults.max_continuous_slide_m })
  Object.assign(limits, defaults.engineering_limits)
  Object.assign(objectiveWeights, defaults.objective_weights || defaults.objective_weight_defaults || defaultObjectiveWeights)
  scanMethod.value = defaults.scan_method || 'all'
  standardOptions.collision_scene_method = defaults.collision_scene_method || 'PREDICTED_INTERVAL_RISK'
  lengthMode.value = defaults.default_length_mode?.toLowerCase() === 'meters' ? 'meters' : 'stands'; standCount.value = Math.max(1, Number(defaults.default_stand_count) || 1); meterLength.value = Number(defaults.default_forecast_length_m) || standCount.value * standLengthM.value
  slideLimitEnabled.value = form.max_continuous_slide_m > 0
  if (!preserveResult) clearRun()
}
function resetObjectiveWeights() {
  Object.assign(objectiveWeights, settings.value?.objective_weight_defaults || defaultObjectiveWeights)
  clearRun()
}
async function refresh() {
  read?.abort()
  run?.abort(); run = null; busy.value = false
  error.value = ''
  const group = wellGroupId.value, id = selectedWellboreId.value
  if (!group) { response.value = undefined; return }
  const controller = read = new AbortController()
  const options = { signal: controller.signal, silentError: true }
  loading.value = true
  try {
    const [config, rows] = await Promise.all([getNextControlSettings(group, controller.signal), id ? listWellbores(group, options) : []])
    if (controller.signal.aborted) return
    settings.value = config
    resetDefaults(true)
    if (!id) {
      bore.value = actual.value = design.value = evaluation.value = undefined
      neighbors.value = []; response.value = undefined
      return
    }
    const selected = rows.find(row => Number(row.wellbore_id) === Number(id))
    if (!selected) throw new Error('井眼不属于当前井组')
    if (!isDrillingTarget(selected) || !selected.actual_version_id || !selected.design_version_id) {
      bore.value = selected
      actual.value = design.value = evaluation.value = undefined
      neighbors.value = []; response.value = undefined
      return
    }
    const [a, d, latest, candidates] = await Promise.all([
      trajectoryVersion(group, selected.actual_version_id, undefined, options),
      trajectoryVersion(group, selected.design_version_id, selected.actual_version_id, options),
      request({ url: `/api/drilling/well-groups/${group}/automation/latest`, params: { wellboreId: id, includeProfiles: false }, ...options }).catch(() => undefined),
      boreNeighbors(group, id, options),
    ])
    if (controller.signal.aborted) return
    bore.value = selected; actual.value = a; design.value = d; evaluation.value = latest; neighbors.value = candidates.map(row => ({ ...row, selection_dirty: false }))
    const restored = await restoreLatestResult(group, id, a.survey_version_id, d.survey_version_id, controller.signal)
    if (!restored && !controller.signal.aborted) response.value = undefined
  } catch (e) {
    if (!controller.signal.aborted) error.value = liveRequestMessage(e, '下步规划数据读取失败')
  } finally { if (!controller.signal.aborted) loading.value = false }
}
function onNeighborChange() {
  clearRun()
}

async function reloadNeighbors() {
  const group = wellGroupId.value
  const id = selectedWellboreId.value
  if (!group || !id) return
  try {
    const rows = await boreNeighbors(group, id, { silentError: true })
    if (Number(selectedWellboreId.value) !== Number(id) || Number(wellGroupId.value) !== Number(group)) return
    neighbors.value = rows.map(row => ({ ...row, selection_dirty: false }))
    clearRun()
  } catch (e) {
    error.value = liveRequestMessage(e, '邻井关系读取失败')
  }
}

async function saveNeighbors() {
  if (neighborSaving.value) return
  const changes = neighborChanges(neighbors.value)
  if (!changes.length) return
  const group = wellGroupId.value
  const id = selectedWellboreId.value
  if (!group || !id) return
  neighborSaving.value = true
  let persisted = false
  try {
    await registry(group, `/wellbores/${id}/neighbors`, 'put', changes, undefined, { silentError: true, headers: { repeatSubmit: false } })
    persisted = true
    await reloadNeighbors()
    window.dispatchEvent(new CustomEvent('drilling-neighbors-changed', { detail: { wellGroupId: group, wellboreId: id } }))
    ElMessage.success('邻井关系已保存')
  } catch (e) {
    ElMessage.error(persisted ? `邻井关系已写入，回读失败：${liveRequestMessage(e)}` : liveRequestMessage(e, '保存失败'))
  } finally {
    neighborSaving.value = false
  }
}

const planningInputs = computed(() => ({
  well_group_id: Number(wellGroupId.value),
  ...(lengthMode.value === 'stands' ? { stand_count: standCount.value } : { forecast_length_m: meterLength.value }),
  max_dogleg_deg_per_30m: form.max_dogleg_deg_per_30m, rotary_dogleg_deg_per_30m: form.rotary_dogleg_deg_per_30m,
  max_continuous_slide_m: slideLimitEnabled.value ? form.max_continuous_slide_m : 0, engineering_limits: { ...limits },
  scan_method: scanMethod.value, collision_scene_method: standardOptions.collision_scene_method,
  objective_weights: { ...objectiveWeights },
  wellbore_id: Number(selectedWellboreId.value),
  actual_survey_version_id: actual.value?.survey_version_id, design_survey_version_id: design.value?.survey_version_id,
  neighbor_version_ids: [...neighborIds.value],
}))
async function solve() {
  if (inputIssue.value || busy.value || loading.value) return
  clearRun(); error.value = ''; tableMode.value = 'singles'
  const controller = run = new AbortController()
  busy.value = true
  try {
    const data = await calculateNextControl(planningInputs.value, controller.signal)
    if (controller.signal.aborted) return
    response.value = data
    await nextTick()
    if (!controller.signal.aborted && workspace.value) { workspace.value.view = 'table'; workspace.value.leftTab = 'solutions' }
  } catch (e) {
    if (!controller.signal.aborted) error.value = liveRequestMessage(e, '下步规划计算失败')
  } finally { if (!controller.signal.aborted) busy.value = false }
}
async function exportResult(format) {
  const value = result.value
  if (!value) return
  const stations = value.simulated_trajectory || []
  try {
    if (format === 'csv' || format === 'witsml') {
      const blob = await exportSurvey({ well_group_id: Number(wellGroupId.value), stations, format })
      downloadBlob(blob, `next-control-${selectedWellboreId.value}.${format}`)
      return
    }
    const detailRows = (value.single_instructions || []).map((row, index) => ({
      ...row,
      sequence: row.step ?? index + 1,
      md: row.end_md,
      inclination: row.end_inclination,
      azimuth: row.end_azimuth,
      north: row.end_north,
      east: row.end_east,
      tvd: row.end_tvd,
      remark: `${row.drilling_mode || ''}${row.mode_code === 1 && row.toolface_deg != null ? `，工具面角 ${number(row.toolface_deg, 1)}°` : ''}`,
      toolface: row.toolface_deg,
      sliding_ratio: row.sliding_ratio,
      composite_ratio: 1 - Number(row.sliding_ratio || 0),
    }))
    const payload = {
      ...value,
      ...(value.summary || {}),
      report_scope: 'TRAJECTORY_PLANNING_REPORT',
      trajectory: stations,
      planning_profile: stations.map((row, index) => ({ ...row, sequence: index + 1, remark: index === 0 ? '规划起点' : '' })),
      planning_details: detailRows,
      segments: (value.slide_sheet || []).map(row => ({ ...row, segment_no: row.sequence, segment_length: row.length_m,
        dogleg_deg_per_30m: row.mode_code === 1 ? value.parameters?.max_dogleg_deg_per_30m : value.parameters?.rotary_dogleg_deg_per_30m })),
      reference: actual.value?.reference || {},
      wellbore: { wellbore_id: Number(selectedWellboreId.value), well_name: bore.value?.well_name, wellbore_name: bore.value?.wellbore_name },
      collision_evaluation: value.collision_check || { status: 'NO_NEIGHBORS', neighbor_count: 0, pairs: [] },
      report_sections: ['trajectory', 'constraints', 'collision', 'sources'],
      input_versions: [actual.value?.survey_version_id, design.value?.survey_version_id, ...neighborIds.value].filter(Boolean),
    }
    const blob = await exportDrillingReport({
      well_group_id: Number(wellGroupId.value),
      title: `${bore.value?.well_name || '井眼'}下步规划方案`,
      format,
      payload,
    })
    const safeWellName = String(bore.value?.well_name || '井眼').replace(/[\/:*?"<>|]/g, '_')
    downloadBlob(blob, `${safeWellName}_工程设计_下步规划.${format === 'bundle' ? 'zip' : format}`)
    ElMessage.success('报告已生成并开始下载')
  } catch (e) {
    ElMessage.error(e.message || '导出失败')
  }
}
function onUpdate(event) {
  if (event.detail?.inputsChanged && Number(event.detail.wellGroupId) === Number(wellGroupId.value)) refresh()
}
watch(planningInputs, clearRun, { flush: 'sync' })
watch([wellGroupId, selectedWellboreId], refresh, { immediate: true })
window.addEventListener('drilling-automation-updated', onUpdate)
onBeforeUnmount(() => { read?.abort(); clearRun(); window.removeEventListener('drilling-automation-updated', onUpdate) })
</script>
<style scoped>
.control-form { padding: 12px 2px 20px; }
.form-section { padding: 14px 12px 4px; margin-bottom: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.section-toggle { display: inline-flex; align-items: center; gap: 8px; padding: 0; border: 0; background: none; color: var(--el-text-color-primary); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
.section-toggle:focus-visible { outline: 2px solid var(--el-color-primary); outline-offset: 3px; border-radius: 2px; }
.section-chevron { width: 7px; height: 7px; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(45deg) translateY(-2px); transition: transform .15s ease; }
.section-chevron.is-collapsed { transform: rotate(-45deg); }
.control-form :deep(.el-input-number) { flex: 1 1 120px; min-width: 120px; }
.full-width { width: 100%; }
.table-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.table-actions :deep(.el-button + .el-button) { margin-left: 0; }
.collision-results { margin-top: 12px; }
.objective-results { margin-top: 12px; }
.objective-overview { display: flex; align-items: baseline; flex-wrap: wrap; gap: 5px; padding: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-light); color: var(--el-text-color-primary); font-family: Georgia, "Times New Roman", serif; font-size: 19px; line-height: 1.6; }
.objective-total-symbol { font-size: 24px; font-style: italic; font-weight: 600; }
.objective-sum-term { display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.objective-plus { color: var(--el-text-color-secondary); }
.objective-overview-caption { margin: 8px 0 12px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.objective-weight-list { display: grid; gap: 10px; }
.objective-weight-card { padding: 10px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-bg-color); }
.objective-weight-card :deep(.el-form-item) { margin-bottom: 8px; }
.objective-weight-card :deep(.el-form-item__label) { font-weight: 600; }
.objective-term-formula { display: flex; align-items: baseline; flex-wrap: wrap; gap: 5px; padding: 9px 10px; border-radius: 4px; background: var(--el-fill-color-light); color: var(--el-text-color-primary); font-family: Georgia, "Times New Roman", serif; font-size: 16px; line-height: 1.8; overflow-wrap: anywhere; }
.objective-term-name, .objective-weight-symbol { font-style: italic; }
.objective-weight-symbol { color: var(--el-color-primary); font-weight: 700; }
.objective-term-meaning, .objective-term-note, .objective-legend { margin: 7px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.65; }
.objective-legend { padding: 10px 12px; border-left: 3px solid var(--el-border-color); }
.unit { margin-left: 8px; color: var(--el-text-color-secondary); white-space: nowrap; }
.solve-button { width: 100%; margin-top: 12px; }
.control-table { padding: 12px; display: grid; gap: 12px; }
</style>
