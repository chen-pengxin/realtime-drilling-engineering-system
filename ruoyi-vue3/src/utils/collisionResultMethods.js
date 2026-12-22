import {distanceMethodNames,sfCalculationMethodNames,separationFormulaNames} from './engineeringErrorModels.js'

const choices={distance_method:distanceMethodNames,sf_calculation_method:sfCalculationMethodNames,sf_formula_model:separationFormulaNames}
const valid=(key,value)=>typeof value==='string'&&Object.hasOwn(choices[key],value)

// Historical auto settings cannot be resolved using today's engineering defaults.
export function collisionResultMethods(network,applied,loadedPairs=[]){
 const pairs=network?.results||network?.pairs||[]
 const summaries=network?.nearest_pair?[...pairs,network.nearest_pair]:pairs
 const methods={},mixed=new Set(),observed=new Set()
 for(const key of Object.keys(choices)){
  if(valid(key,network?.[key])){methods[key]=network[key];continue}
  const saved=new Set()
  if(valid(key,network?.error_model?.[key]))saved.add(network.error_model[key])
  for(const pair of summaries){
   const selected=valid(key,pair.error_model?.[key])?pair.error_model[key]:pair[key]
   if(valid(key,selected))saved.add(selected)
  }
  if(saved.size===1)methods[key]=saved.values().next().value
  else if(saved.size>1)mixed.add(key)
  else if(valid(key,applied?.[key]))methods[key]=applied[key]
 }
 if(!methods.distance_method&&!mixed.has('distance_method')){
  const add=method=>{if(method!=='all'&&valid('distance_method',method))observed.add(method)}
  for(const list of [summaries,loadedPairs])for(const pair of list){
   for(const scan of pair.scan_methods||[])add(scan.method)
   if(observed.size<2)for(const row of pair.profile||[]){add(row.distance_method);if(observed.size>1)break}
  }
  // The only supported selection with multiple distance relations is `all`.
  if(observed.size>1)methods.distance_method='all'
 }
 return {methods,mixed,observed}
}

export function collisionResultMethodLabel(network,selection,key){
 const value=selection.methods[key]
 if(key==='sf_formula_model'&&value==='sfe'&&network?.sf_policy_version&&selection.methods.sf_calculation_method==='oriented')return 'SFe：井眼半径修正模型（定向变体）'
 if(value)return choices[key][value]
 if(!network)return '—'
 if(selection.mixed.has(key))return '随井对变化'
 if(key==='distance_method'&&selection.observed.size===1)return `已记录：${distanceMethodNames[selection.observed.values().next().value]}`
 return '历史配置无法核验'
}
