export const deviationPlanes=[{key:'horizontal',label:'水平面'},{key:'vertical',label:'垂直剖面'},{key:'normal',label:'法平面'}]
export function predictionAssessment(raw={}){
 const {planes,...windows}=raw
 return {rodLengthM:9,controlRods:1,trendRods:3,controlMode:'RODS',trendMode:'RODS',controlLengthM:9,trendLengthM:27,enabledWindows:['ZERO','NC','NP'],displayWindows:['NP'],...windows}
}
export function updatePredictionWindows(raw,key,values){
 if(!['enabledWindows','displayWindows'].includes(key)||!values.length)throw new Error('至少选择一个预测范围和一个展示范围')
 const settings=predictionAssessment(raw),next={...settings,[key]:[...values]}
 if(key==='enabledWindows'){
  next.displayWindows=settings.displayWindows.filter(value=>values.includes(value))
  if(!next.displayWindows.length)next.displayWindows=[['NP','NC','ZERO'].find(value=>values.includes(value))]
 }
 if(!next.displayWindows.every(value=>next.enabledWindows.includes(value)))throw new Error('展示范围必须包含在启用的预测范围内')
 return next
}
export function predictionDistances(prediction={}){
 const s=predictionAssessment(prediction.trajectoryAssessment)
 return {zero:Number(prediction.sensorOffsetM??10),control:s.controlMode==='METRES'?Number(s.controlLengthM):Number(s.controlRods)*Number(s.rodLengthM),trend:s.trendMode==='METRES'?Number(s.trendLengthM):Number(s.trendRods)*Number(s.rodLengthM)}
}

export function replanningDeviation(raw={}){return {planes:Object.fromEntries(deviationPlanes.map(({key})=>[key,{enabled:key==='normal',thresholdM:5,...raw.planes?.[key]}]))}}
