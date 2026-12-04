import {wellboresInField} from './wellboreHierarchy.js'

export function isDrillingTarget(row) {
  return row?.engineering_status==='DRILLING' && !['COMPLETED','ABANDONED','ARCHIVED'].includes(row.well_status)
}

export function drillingTargets(rows,fieldId) {
  return wellboresInField(rows,fieldId).filter(isDrillingTarget)
}

export function evaluationTrajectoryKind(row) {
  return row?.design_version_id && (['PLANNED','UNPLANNED'].includes(row.engineering_status)||!row.actual_version_id)?'DESIGN':'ACTUAL'
}

export function drillingStageNotice(rows=[]) {
  const planned=rows.filter(row=>evaluationTrajectoryKind(row)==='DESIGN').length
  return planned?`${planned} 个井眼使用设计轨迹，可进行钻前防碰；开钻并接入有效实钻数据后参与预测和再规划。`:''
}

export const noDrillingTargetMessage='当前井场没有正钻井眼，无需预测和再规划。已完钻井眼可查看历史结果并作为防碰邻井。'
