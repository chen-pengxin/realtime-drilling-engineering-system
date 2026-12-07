export function parseHistoryValue(value) {
  if(typeof value!=='string')return value
  try{return JSON.parse(value)}catch{return null}
}

export function requireHistoryScope(row,wellGroupId,wellboreId,type) {
  if(!wellGroupId||!wellboreId||Number(row?.well_group_id)!==Number(wellGroupId)||Number(row?.wellbore_id)!==Number(wellboreId)||row?.record_type!==type)
    throw Error('该历史任务不属于当前井眼或任务类型')
}

export function historicalCollisionPoints(version,input={}) {
  const measured=version.plot_stations||version.stations||[]
  let extension=input.predicted_extension
  if(!Array.isArray(extension)) {
    const literal=input.reference?.stations||[]
    const first=literal.findIndex(point=>point.predicted===true)
    extension=first<0?[]:literal.slice(Math.max(0,first-1))
  }
  if(!extension.length)return measured
  if(extension.some(point=>['md','north','east','tvd'].some(key=>point[key]==null||!Number.isFinite(Number(point[key])))))
    throw Error('历史预测延伸段的测深或坐标不完整')
  const points=[...new Map(extension.map(point=>[Number(point.md),point])).values()].sort((a,b)=>Number(a.md)-Number(b.md))
  const start=Number(points[0].md)
  return [...measured.filter(point=>Number(point.md)<start),...points]
}
