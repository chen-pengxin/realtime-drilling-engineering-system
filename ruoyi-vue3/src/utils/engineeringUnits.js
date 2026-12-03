export function doglegInterval(units={}){
 const base=Number(units.doglegIntervalM??30)
 if(!Number.isFinite(base)||base<=0||base>10000)throw Error('狗腿度显示基长须大于0且不超过10000m')
 return base
}
export const doglegUnit=(units={})=>`°/${doglegInterval(units)}m`
export const displayRate=(value,units={})=>value==null?value:Number(value)*doglegInterval(units)/30
export const canonicalRate=(value,units={})=>value==null?value:Number(value)*30/doglegInterval(units)
export function canonicalTrajectoryRates(row,units={}){
 const result={...row}
 for(const key of ['dogleg','build_rate','turn_rate'])if(result[key]!=null)result[key]=canonicalRate(result[key],units)
 return result
}
