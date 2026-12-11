export const engineeringConfigSections={
  '1':['errorModel','thresholds','scanStep','neighborSearchMarginM','neighborManualSearchRadiusM','neighborScreeningMethod','neighborScreeningSegmentLengthM'],
  units:['quantityUnits'],geomagnetic:['geomagneticReference'],planning:['planning'],
  '4':['automation','prediction'],visualization:['visualization'],prediction:['prediction']
}
const plain=value=>value!==null&&typeof value==='object'&&!Array.isArray(value)
function difference(before,after){
  if(JSON.stringify(before)===JSON.stringify(after))return undefined
  if(!plain(before)||!plain(after))return after
  const patch={}
  for(const [key,value] of Object.entries(after)){
    const changed=key==='settings'?(JSON.stringify(before[key])===JSON.stringify(value)?undefined:value):difference(before[key],value)
    if(changed!==undefined)patch[key]=changed
  }
  return Object.keys(patch).length?patch:undefined
}
export function engineeringConfigPatch(before,after,section){
  const keys=engineeringConfigSections[section]
  if(!keys)throw Error('未知配置栏目')
  return difference(Object.fromEntries(keys.map(key=>[key,before[key]])),Object.fromEntries(keys.map(key=>[key,after[key]])))||{}
}
export function otherEngineeringDrafts(before,after,section){
  const excluded=new Set(engineeringConfigSections[section]||[])
  return Object.fromEntries(Object.keys(after).filter(key=>!excluded.has(key)&&JSON.stringify(before[key])!==JSON.stringify(after[key])).map(key=>[key,structuredClone(after[key])]))
}
