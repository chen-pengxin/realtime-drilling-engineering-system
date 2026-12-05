import {alarmSelection} from '@/utils/alarmScope'
import {unitDefaults} from '@/utils/engineeringUnits'
import {predictionAssessment,replanningDeviation} from '@/utils/predictionAssessment'
import { computed, reactive, ref } from 'vue'
import { listDrillingFields, getCurrentFieldConfig, listWells, listFieldFiles } from '@/api/drillingField'

// 工程上下文只使用井场作为业务范围。
const fields = ref([])
const fieldId = ref(Number(localStorage.getItem('drilling.fieldId')) || null)
// The confirmation gate is scoped to the engineering object currently being
// evaluated.  Keep the selected wellbore in the shared context so changing a
// wellbore can re-check once, while opening a project/file page cannot.
const activeWellboreId = ref(Number(localStorage.getItem('drilling.activeWellboreId')) || null)
const liveWellboreId = ref(null)
const selectedWellboreId = ref(null)
const wellboreStatus = ref('')
const currentConfig = ref(null)
const wells = ref([])
const fieldFiles = ref([])
const loading = ref(false)
let contextRequest = 0
let fieldsRequest = null
let fieldsRequestKey = ''

import {sceneProfiles} from '@/utils/replanningScenarios'
import nativeDefaults from './native-defaults.json'
import { normalizeTrajectoryStyles } from '@/utils/trajectoryStyles'
import { effectiveSeparationMethod } from '@/utils/engineeringErrorModels'
const defaults=()=>({...JSON.parse(JSON.stringify(nativeDefaults)),automation:{...nativeDefaults.automation,replanningDeviationEnabled:true,alarmPositions:alarmSelection(nativeDefaults.automation)},prediction:{...nativeDefaults.prediction,trajectoryAssessment:predictionAssessment()},planning:{...nativeDefaults.planning,deviation:replanningDeviation()},quantityUnits:unitDefaults()})

const configForm = reactive({
  engineeringConfigVersion:null, coordinateSystem: 'LOCAL_ENU', northReference: 'GRID_NORTH', lengthUnit: 'm', angleUnit: 'deg', tvdPositive: 'D',
  originNorth: 0, originEast: 0, originTvd: 0, magneticDeclination: 0, meridianConvergence: 0, algorithmDefaults: defaults()
})

const currentFieldName = computed(() => fields.value.find(item => Number(item.field_id) === Number(fieldId.value))?.field_name || '')

function mergeDefaults(raw) {
  const base = defaults()
  let parsed = raw
  try { if (typeof raw === 'string') parsed = JSON.parse(raw) } catch (_) { parsed = null }
  if (!parsed) return base
  const model=parsed.errorModel?.settings ? parsed.errorModel : base.errorModel
  const errorModel={...base.errorModel,...model}
  errorModel.sfMethod=effectiveSeparationMethod(errorModel)
  return {...base,...parsed, quantityUnits:{...base.quantityUnits,...parsed.quantityUnits},automation:{...base.automation,...parsed.automation,alarmPositions:alarmSelection(parsed.automation||{})}, geomagneticReference:{source:'local',model:parsed.geomagneticReference?.model||'auto',cacheTtlSeconds:Number(parsed.geomagneticReference?.cacheTtlSeconds??86400)}, visualization:normalizeTrajectoryStyles(parsed.visualization || base.visualization), reference:{...base.reference,...parsed.reference}, thresholds:{...base.thresholds,...parsed.thresholds},errorModel,planning:{...base.planning,...parsed.planning,deviation:replanningDeviation(parsed.planning?.deviation??{planes:parsed.prediction?.trajectoryAssessment?.planes}),scenarios:sceneProfiles({...base.planning,...parsed.planning,scenarios:parsed.planning?.scenarios}),nativeOptions:{...base.planning.nativeOptions,...parsed.planning?.nativeOptions}},prediction:{...base.prediction,...parsed.prediction,trajectoryAssessment:predictionAssessment(parsed.prediction?.trajectoryAssessment)}}

}

async function loadFields(options = {}) {
  const key = options.basicOnly ? 'basic' : 'full'
  if (fieldsRequest && fieldsRequestKey === key) return fieldsRequest
  fieldsRequestKey = key
  fieldsRequest = (async () => {
    fields.value = await listDrillingFields() || []
    if (!fields.value.some(item => Number(item.field_id) === Number(fieldId.value))) fieldId.value = fields.value[0]?.field_id || null
    if (fieldId.value) await loadFieldContext(options)
    else { wells.value = []; currentConfig.value = null; fieldFiles.value = [] }
  })().finally(() => {
    if (fieldsRequestKey === key) { fieldsRequest = null; fieldsRequestKey = '' }
  })
  return fieldsRequest
}

async function loadFieldContext(options = {}) {
  if (!fieldId.value) return
  const selectedFieldId = fieldId.value
  const requestId = ++contextRequest
  localStorage.setItem('drilling.fieldId', String(fieldId.value))
  loading.value = true
  try {
    if (options.basicOnly) {
      const wellRows = await listWells(selectedFieldId)
      if (requestId === contextRequest && selectedFieldId === fieldId.value) wells.value = wellRows || []
      return
    }
    const [config, wellRows, files, templateFiles] = await Promise.all([
      getCurrentFieldConfig(selectedFieldId), listWells(selectedFieldId), listFieldFiles(selectedFieldId), listFieldFiles(selectedFieldId, { templates: true })
    ])
    if (requestId !== contextRequest || selectedFieldId !== fieldId.value) return
    currentConfig.value = config
    wells.value = wellRows || []
    fieldFiles.value = [...(files || []), ...(templateFiles || [])]
    const nextDefaults=mergeDefaults(config.algorithm_defaults_json || config.config_json)
    Object.assign(configForm, {
      engineeringConfigVersion: config.engineering_config_version, coordinateSystem: config.coordinate_system, northReference: config.north_reference, lengthUnit: config.length_unit,
      angleUnit: config.angle_unit, tvdPositive: config.tvd_positive, originNorth: Number(config.origin_north || 0),
      originEast: Number(config.origin_east || 0), originTvd: Number(config.origin_tvd || 0),
      magneticDeclination: Number(config.magnetic_declination || 0), meridianConvergence: Number(config.meridian_convergence || 0),
      ...(JSON.stringify(configForm.algorithmDefaults)===JSON.stringify(nextDefaults)?{}:{algorithmDefaults:nextDefaults})
    })
  } finally { if (requestId === contextRequest) loading.value = false }
}

function selectField(value, options = {}) {
  fieldId.value = value
  if (!options.preserveWellbore) selectedWellboreId.value = null
  activeWellboreId.value = null
  liveWellboreId.value = null
  localStorage.removeItem('drilling.activeWellboreId')
  return loadFieldContext(options)
}

function errorModelPayload(model = configForm.algorithmDefaults.errorModel) {
  return { mode:model.mode, model_version:model.modelVersion, k:Number(model.k), sf_method:effectiveSeparationMethod(model), distance_method:model.distanceMethod||'closest', radius_method:model.radiusMethod||'auto', reference_diameter_m:Number(model.referenceDiameterM||0), neighbor_diameter_m:Number(model.neighborDiameterM||0), settings:model.settings, radii_margin_m:Number(model.radiiMarginM), sigma_pa_m:Number(model.sigmaPaM), curve_tolerance_m:Number(model.curveToleranceM) }
}

function thresholdsPayload() {
  const t = configForm.algorithmDefaults.thresholds
  return { red_sf: Number(t.redSf), orange_sf: Number(t.orangeSf), yellow_sf: Number(t.yellowSf), red_distance: Number(t.redDistance), error_net_ratio_orange: Number(t.errorNetRatioOrange), error_net_ratio_yellow: Number(t.errorNetRatioYellow) }
}

export function useDrillingContext() {
  return { fields, fieldId, activeWellboreId, liveWellboreId, selectedWellboreId, wellboreStatus, currentConfig, wells, fieldFiles, loading, configForm, currentFieldName, defaults, loadFields, loadFieldContext, selectField, errorModelPayload, thresholdsPayload }
}
