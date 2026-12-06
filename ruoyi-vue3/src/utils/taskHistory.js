export function parseHistoryValue(value) {
  if(typeof value!=='string')return value
  try{return JSON.parse(value)}catch{return null}
}

export function requireHistoryScope(row,fieldId,wellboreId,type) {
  if(!fieldId||!wellboreId||Number(row?.field_id)!==Number(fieldId)||Number(row?.wellbore_id)!==Number(wellboreId)||row?.record_type!==type)
    throw Error('该历史任务不属于当前井眼或任务类型')
}
