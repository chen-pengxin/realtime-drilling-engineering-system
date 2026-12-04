import {wellboresInField} from './wellboreHierarchy.js'

export function isDrillingTarget(row) {
  return row?.engineering_status==='DRILLING' && !['COMPLETED','ABANDONED','ARCHIVED'].includes(row.well_status)
}

export function drillingTargets(rows,fieldId) {
  return wellboresInField(rows,fieldId).filter(isDrillingTarget)
}

export const noDrillingTargetMessage='当前井场没有正钻井眼，无需预测和再规划。已完钻井眼可查看历史结果并作为防碰邻井。'
