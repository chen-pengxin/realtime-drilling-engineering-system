export const deviationPlanes=[{key:'horizontal',label:'水平面'},{key:'vertical',label:'垂直剖面'},{key:'normal',label:'法平面'}]
export function predictionAssessment(raw={}){
 const {planes,...windows}=raw
 return {rodLengthM:9,controlRods:1,trendRods:3,...windows}
}
export function predictionDistances(prediction={}){
 const s=predictionAssessment(prediction.trajectoryAssessment)
 return {zero:Number(prediction.sensorOffsetM??10),control:Number(s.controlRods)*Number(s.rodLengthM),trend:Number(s.trendRods)*Number(s.rodLengthM)}
}

export function replanningDeviation(raw={}){return {planes:Object.fromEntries(deviationPlanes.map(({key})=>[key,{enabled:key==='normal',thresholdM:5,...raw.planes?.[key]}]))}}
