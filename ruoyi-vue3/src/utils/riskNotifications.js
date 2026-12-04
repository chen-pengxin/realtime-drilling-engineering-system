const labels={RED:'危险',ORANGE:'警告',YELLOW:'关注',BLUE:'安全'}
const transitions={INITIAL:'首次发现',UPGRADE:'风险升级',DOWNGRADE:'风险降级',RESOLVED:'风险解除'}
export function notificationKind(row){
 if(['PREDICTED_COLLISION','DESIGN_COLLISION_NOTICE'].includes(row.alarm_code)||row.neighbor_trajectory_kind&&row.neighbor_trajectory_kind!=='ACTUAL')return 'NOTICE'
 return (row.evaluation_scope||row.source||'ACTUAL')==='ACTUAL'?'ALARM':'NOTICE'
}
export function riskNotificationBatch(items=[]){
 const groups=new Map()
 for(const row of items){
  const key=`${row.reference_wellbore_id}|${row.neighbor_wellbore_id}|${row.evaluation_scope||row.source||notificationKind(row)}|${row.neighbor_trajectory_kind||''}`
  const group=groups.get(key)||{...row,notificationIds:[],changes:[]}
  group.notificationIds.push(row.notification_id)
  group.changes.push(transitions[row.transition_type]||'状态变化')
  if(Number(row.notification_id)>=Number(group.notification_id))Object.assign(group,row)
  groups.set(key,group)
 }
 return [...groups.values()].map(row=>({...row,kind:notificationKind(row),levelLabel:labels[row.current_level]||row.current_level,changes:[...new Set(row.changes)]}))
}
export function batchHasActualAlarm(rows){return rows.some(r=>notificationKind(r)==='ALARM'&&r.transition_type!=='RESOLVED'&&r.latest_status!=='RESOLVED')}
