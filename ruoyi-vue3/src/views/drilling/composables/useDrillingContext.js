import {alarmSelection,normalizeAlarmPolicy,normalizeAlarmTone} from '@/utils/alarmScope'
import {unitDefaults} from '@/utils/engineeringUnits'
import {predictionAssessment,replanningDeviation} from '@/utils/predictionAssessment'
import { computed, reactive, ref } from 'vue'
import { listDrillingWellGroups, getCurrentEngineeringConfig, listWells, listWellGroupFiles } from '@/api/drillingWellGroup'

// 工程上下文只使用井场作为业务范围。
const wellGroups = ref([])
const wellGroupId = ref(Number(localStorage.getItem('drilling.wellGroupId')) || null)
// The confirmation gate is scoped to the engineering object currently being
// evaluated.  Keep the selected wellbore in the shared context so changing a
// wellbore can re-check once, while opening a project/file page cannot.
const activeWellboreId = ref(Number(localStorage.getItem('drilling.activeWellboreId')) || null)
const liveWellboreId = ref(null)
const selectedWellboreId = ref(null)
const wellboreStatus = ref('')
const currentConfig = ref(null)
const wells = ref([])
const wellGroupFiles = ref([])
const loading = ref(false)
let contextRequest = 0
let wellGroupsRequest = null
let wellGroupsRequestKey = ''

import {sceneProfiles} from '@/utils/replanningScenarios'
import nativeDefaults from './native-defaults.json'
import { normalizeTrajectoryStyles } from '@/utils/trajectoryStyles'
import { effectiveSeparationMethod } from '@/utils/engineeringErrorModels'
const defaults=()=>({...JSON.parse(JSON.stringify(nativeDefaults)),automation:{...normalizeAlarmPolicy({...nativeDefaults.automation,replanningDeviationEnabled:true,alarmPositions:alarmSelection(nativeDefaults.automation)})},prediction:{...nativeDefaults.prediction,alarmTone:normalizeAlarmTone(nativeDefaults.prediction.alarmTone),trajectoryAssessment:predictionAssessment()},planning:{...nativeDefaults.planning,deviation:replanningDeviation()},quantityUnits:unitDefaults()})

const configForm = reactive({
  engineeringConfigVersion:null, coordinateSystem: 'LOCAL_ENU', northReference: 'GRID_NORTH', lengthUnit: 'm', angleUnit: 'deg', tvdPositive: 'D',
  originNorth: 0, originEast: 0, originTvd: 0, magneticDeclination: 0, meridianConvergence: 0, algorithmDefaults: defaults()
})

const currentWellGroupName = computed(() => wellGroups.value.find(item => Number(item.well_group_id) === Number(wellGroupId.value))?.well_group_name || '')

function mergeDefaults(raw) {
  const base = defaults()
  let parsed = raw
  try { if (typeof raw === 'string') parsed = JSON.parse(raw) } catch (_) { parsed = null }
  if (!parsed) return base
  const model=parsed.errorModel?.settings ? parsed.errorModel : base.errorModel
  const errorModel={...base.errorModel,...model}
  errorModel.sfMethod=effectiveSeparationMethod(errorModel)
  const automationInput={...base.automation,...parsed.automation}
  const alarmPositions=Array.isArray(automationInput.alarmPositions)?alarmSelection(automationInput):alarmSelection({...automationInput,alarmPositions:undefined})
  const automation=normalizeAlarmPolicy({...automationInput,alarmPositions})
  const prediction={...base.prediction,...parsed.prediction,alarmTone:normalizeAlarmTone(parsed.prediction?.alarmTone??base.prediction.alarmTone),trajectoryAssessment:predictionAssessment(parsed.prediction?.trajectoryAssessment)}
  return {...base,...parsed, quantityUnits:{...base.quantityUnits,...parsed.quantityUnits},automation, geomagneticReference:{source:'local',model:parsed.geomagneticReference?.model||'auto',cacheTtlSeconds:Number(parsed.geomagneticReference?.cacheTtlSeconds??86400)}, visualization:normalizeTrajectoryStyles(parsed.visualization || base.visualization), reference:{...base.reference,...parsed.reference}, thresholds:{...base.thresholds,...parsed.thresholds},errorModel,planning:{...base.planning,...parsed.planning,deviation:replanningDeviation(parsed.planning?.deviation??{planes:parsed.prediction?.trajectoryAssessment?.planes}),scenarios:sceneProfiles({...base.planning,...parsed.planning,scenarios:parsed.planning?.scenarios}),nativeOptions:{...base.planning.nativeOptions,...parsed.planning?.nativeOptions}},prediction}

}

async function loadEngineeringConfig(){
  const config=await getCurrentEngineeringConfig()
  currentConfig.value=config
  configForm.engineeringConfigVersion=config.engineering_config_version
  const next=mergeDefaults(config.algorithm_defaults_json)
  if(JSON.stringify(configForm.algorithmDefaults)!==JSON.stringify(next))configForm.algorithmDefaults=next
  return config
}

async function loadWellGroups(options = {}) {
  const key = options.basicOnly ? 'basic' : 'full'
  if (wellGroupsRequest && wellGroupsRequestKey === key) return wellGroupsRequest
  wellGroupsRequestKey = key
  wellGroupsRequest = (async () => {
    wellGroups.value = await listDrillingWellGroups() || []
    if (!wellGroups.value.some(item => Number(item.well_group_id) === Number(wellGroupId.value))) wellGroupId.value = wellGroups.value[0]?.well_group_id || null
    if (wellGroupId.value) await loadWellGroupContext(options)
    else { wells.value = []; currentConfig.value = null; wellGroupFiles.value = [] }
  })().finally(() => {
    if (wellGroupsRequestKey === key) { wellGroupsRequest = null; wellGroupsRequestKey = '' }
  })
  return wellGroupsRequest
}

async function loadWellGroupContext(options = {}) {
  if (!wellGroupId.value) return
  const selectedWellGroupId = wellGroupId.value
  const requestId = ++contextRequest
  localStorage.setItem('drilling.wellGroupId', String(wellGroupId.value))
  loading.value = true
  try {
    if (options.basicOnly) {
      const wellRows = await listWells(selectedWellGroupId)
      if (requestId === contextRequest && selectedWellGroupId === wellGroupId.value) wells.value = wellRows || []
      return
    }
    const [config, wellRows, files, templateFiles] = await Promise.all([
      getCurrentEngineeringConfig(), listWells(selectedWellGroupId), listWellGroupFiles(selectedWellGroupId), listWellGroupFiles(selectedWellGroupId, { templates: true })
    ])
    if (requestId !== contextRequest || selectedWellGroupId !== wellGroupId.value) return
    currentConfig.value = config
    wells.value = wellRows || []
    wellGroupFiles.value = [...(files || []), ...(templateFiles || [])]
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

function selectWellGroup(value, options = {}) {
  wellGroupId.value = value
  if (!options.preserveWellbore) selectedWellboreId.value = null
  activeWellboreId.value = null
  liveWellboreId.value = null
  localStorage.removeItem('drilling.activeWellboreId')
  return loadWellGroupContext(options)
}

function errorModelPayload(model = configForm.algorithmDefaults.errorModel) {
  return { mode:model.mode, model_version:model.modelVersion, k:Number(model.k), sf_method:effectiveSeparationMethod(model), sf_calculation_method:model.sfCalculationMethod||'traditional', sf_formula_model:model.sfFormulaModel||'sfwpts', distance_method:model.distanceMethod||'all', radius_method:model.radiusMethod||'auto', reference_diameter_m:Number(model.referenceDiameterM||0), neighbor_diameter_m:Number(model.neighborDiameterM||0), settings:model.settings, radii_margin_m:Number(model.radiiMarginM), sigma_pa_m:Number(model.sigmaPaM), curve_tolerance_m:Number(model.curveToleranceM) }
}

function thresholdsPayload() {
  const t = configForm.algorithmDefaults.thresholds
  return { red_sf: Number(t.redSf), orange_sf: Number(t.orangeSf), yellow_sf: Number(t.yellowSf), red_distance: Number(t.redDistance), error_net_ratio_orange: Number(t.errorNetRatioOrange), error_net_ratio_yellow: Number(t.errorNetRatioYellow) }
}

export function useDrillingContext() {
  return { wellGroups, wellGroupId, activeWellboreId, liveWellboreId, selectedWellboreId, wellboreStatus, currentConfig, wells, wellGroupFiles, loading, configForm, currentWellGroupName, defaults, loadEngineeringConfig, loadWellGroups, loadWellGroupContext, selectWellGroup, errorModelPayload, thresholdsPayload }
}
