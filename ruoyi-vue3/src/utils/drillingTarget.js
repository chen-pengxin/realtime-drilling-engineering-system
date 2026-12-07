import {wellboresInWellGroup} from './wellboreHierarchy.js'
import {selectionStatus} from './engineeringSelection.js'

export function isDrillingTarget(row) {
  return selectionStatus(row)==='DRILLING' && !['COMPLETED','ABANDONED','ARCHIVED'].includes(row.well_status)
}

export function drillingTargets(rows,wellGroupId) {
  return wellboresInWellGroup(rows,wellGroupId).filter(isDrillingTarget)
}

export function evaluationTrajectoryKind(row) {
  return row?.design_version_id && (selectionStatus(row)==='PLANNED'||!row.actual_version_id)?'DESIGN':'ACTUAL'
}

export function drillingStageNotice(rows=[]) {
  const planned=rows.filter(row=>evaluationTrajectoryKind(row)==='DESIGN').length
  return planned?`${planned} 个井眼使用设计轨迹，可进行钻前防碰；可调整设计；开钻并接入有效实钻数据后参与预测。`:''
}

export const noDrillingTargetMessage='当前井场没有正钻井眼，无需轨迹预测。待钻设计可在再规划页面调整，已完钻井眼可查看历史结果并作为防碰邻井。'

export function isPlanningTarget(row){
  return isDrillingTarget(row)||!!(row?.design_version_id&&!row?.actual_version_id
    &&selectionStatus(row)==='PLANNED'
    &&!['COMPLETED','ABANDONED','ARCHIVED'].includes(row.well_status))
}
export const noPlanningTargetMessage='当前井场没有正钻井眼或可调整的待钻设计井眼。已完钻井眼可查看历史结果。'
