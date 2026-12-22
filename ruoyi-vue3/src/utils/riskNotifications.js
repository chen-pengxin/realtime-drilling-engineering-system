const labels={RED:'危险',ORANGE:'警告',YELLOW:'关注',BLUE:'安全'}
const transitions={INITIAL:'首次发现',UPGRADE:'风险升级',DOWNGRADE:'风险降级',RESOLVED:'风险解除'}
export function notificationKind(row){
 if(row.alarm_code==='DEVIATION_REPLANNING')return 'REPLANNING'
 if(['PREDICTED_COLLISION','DESIGN_COLLISION_NOTICE'].includes(row.alarm_code)||row.neighbor_trajectory_kind&&row.neighbor_trajectory_kind!=='ACTUAL')return 'NOTICE'
 return (row.evaluation_scope||row.source||'ACTUAL')==='ACTUAL'?'ALARM':'NOTICE'
}
export function notificationTitle(row){
 if(notificationKind(row)==='REPLANNING')return '偏离再规划提示'
 if(notificationKind(row)==='ALARM')return '实钻防碰报警'
 if(row.alarm_code==='PREDICTED_COLLISION'&&row.avoidance_md!=null&&row.latest_status!=='RESOLVED')return '预测防碰 · 绕障提醒'
 return row.alarm_code==='DESIGN_COLLISION_NOTICE'?'设计防碰提示':'预测防碰提示'
}
export function notificationLocation(row){
 const scope=row.well_group_name?`${row.well_group_name} · `:''
 const reference=row.reference_name||row.reference_wellbore_id||'未提供'
 if(notificationKind(row)==='REPLANNING')return `${scope}井眼：${reference}`
 return `${scope}参考井眼：${reference}；邻井眼：${row.neighbor_name||row.neighbor_wellbore_id||'未提供'}`
}
export function riskNotificationBatch(items=[]){
 const groups=new Map()
 for(const row of items){
  const key=`${row.well_group_id||''}|${notificationKind(row)}|${row.reference_wellbore_id}|${row.neighbor_wellbore_id}|${row.evaluation_scope||row.source||notificationKind(row)}|${row.neighbor_trajectory_kind||''}`
  const group=groups.get(key)||{...row,notificationIds:[],changes:[]}
  group.notificationIds.push(row.notification_id)
  group.changes.push(transitions[row.transition_type]||'状态变化')
  if(Number(row.notification_id)>=Number(group.notification_id)){
   // Optional hit locations from an older grade cannot describe a later notice.
   if(row.avoidance_md==null)delete group.avoidance_md
   Object.assign(group,row)
  }
  groups.set(key,group)
 }
 return [...groups.values()].map(row=>({...row,kind:notificationKind(row),levelLabel:labels[row.current_level]||row.current_level,changes:[...new Set(row.changes)]}))
}
export function batchHasActualAlarm(rows){return rows.some(r=>notificationKind(r)==='ALARM'&&r.transition_type!=='RESOLVED'&&r.latest_status!=='RESOLVED')}
