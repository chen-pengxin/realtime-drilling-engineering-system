export const engineeringConfigSections={
  '1':['errorModel','thresholds','scanStep','neighborSearchMarginM','neighborManualSearchRadiusM','neighborScreeningMethod','neighborScreeningSegmentLengthM'],
  units:['quantityUnits'],geomagnetic:['geomagneticReference'],planning:['planning'],nextControl:['nextControl'],
  '4':['automation','prediction'],visualization:['visualization'],prediction:['prediction']
}
const plain=value=>value!==null&&typeof value==='object'&&!Array.isArray(value)
function difference(before,after,path,removed){
  if(JSON.stringify(before)===JSON.stringify(after))return undefined
  if(!plain(before)||!plain(after))return after
  const patch={}
  for(const key of Object.keys(before))if(!(key in after))removed.push([...path,key])
  for(const [key,value] of Object.entries(after)){
    const changed=difference(before[key],value,[...path,key],removed)
    if(changed!==undefined)patch[key]=changed
  }
  return Object.keys(patch).length?patch:undefined
}
export function engineeringConfigPatch(before,after,section){
  const keys=engineeringConfigSections[section]
  if(!keys)throw Error('未知配置栏目')
  const selected=value=>Object.fromEntries(keys.filter(key=>value[key]!==undefined).map(key=>[key,value[key]]))
  const removed=[]
  const patch=difference(selected(before),selected(after),[],removed)||{}
  if(removed.length)patch.$remove=removed
  return patch
}
export function otherEngineeringDrafts(before,after,section){
  const excluded=new Set(engineeringConfigSections[section]||[])
  return Object.fromEntries(Object.keys(after).filter(key=>!excluded.has(key)&&JSON.stringify(before[key])!==JSON.stringify(after[key])).map(key=>[key,structuredClone(after[key])]))
}
