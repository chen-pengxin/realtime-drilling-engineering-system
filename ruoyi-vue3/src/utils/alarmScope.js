// Positions are nested ends of one continuous interval, rather than isolated samples.
export const alarmPositions=[{value:'MEASURED',label:'测点位置'},{value:'BIT',label:'延拓钻头位置'},{value:'NC',label:'未来 Nc 位置'},{value:'NP',label:'未来 Np 位置'}]
export const alarmLevels=['YELLOW','ORANGE','RED']
export const alarmTransitions=['INITIAL','UPGRADE','DOWNGRADE','RESOLVED']
const defaultTransitions=['INITIAL','UPGRADE']
const defaultRules=()=>alarmPositions.flatMap(position=>alarmLevels.map(level=>({position:position.value,level,popup:true,sound:true,autoReplan:level!=='YELLOW',message:''})))
export function normalizeAlarmPolicy(policy={}){
 const level=alarmLevels.includes(policy.alarmMinimumLevel)?policy.alarmMinimumLevel:'YELLOW'
 const transitions=Array.isArray(policy.alarmTransitions)?[...new Set(policy.alarmTransitions.filter(value=>alarmTransitions.includes(value)))]:defaultTransitions
 const rules=new Map(defaultRules().map(row=>[`${row.position}/${row.level}`,row]))
 if(Array.isArray(policy.alarmRules))for(const row of policy.alarmRules){
  if(!row||!alarmPositions.some(position=>position.value===row.position)||!alarmLevels.includes(row.level))continue
  const key=`${row.position}/${row.level}`
  rules.set(key,{...rules.get(key),...row,message:String(row.message??'').slice(0,500)})
 }
 const normalized={...policy};delete normalized.replanningCollisionPosition
 return {replanningSfThreshold:1.8,replanningNpSfThreshold:1.5,replanningCenterDistanceM:5,replanningDeviationEnabled:true,replanningTriggerMode:'FIRST_CROSSING',alarmNpSfThreshold:1.5,...normalized,alarmMinimumLevel:level,alarmTransitions:transitions,alarmRules:[...rules.values()]}
}
export function normalizeAlarmTone(value){return ['TRIPLE','DOUBLE','LOW'].includes(value)?value:'TRIPLE'}
export function alarmSelection(policy={}){
 const raw=policy.alarmPositions
 if(raw!==undefined){if(!Array.isArray(raw)||new Set(raw).size!==raw.length||raw.some(v=>!alarmPositions.some(p=>p.value===v)))throw Error('报警位置选项无效')}
 const selected=raw??(policy.alarmSources?.includes('PREDICTED')?['NP']:policy.alarmSources?.includes('ACTUAL')?['MEASURED']:policy.alarmSources?[]:['NP'])
 const end=Math.max(-1,...selected.map(v=>alarmPositions.findIndex(p=>p.value===v)))
 return alarmPositions.slice(0,end+1).map(p=>p.value)
}
export function toggleAlarmPosition(policy,position,checked){
 const index=alarmPositions.findIndex(p=>p.value===position)
 if(index<0)throw Error('报警位置选项无效')
 const selected=alarmSelection(policy),last=checked?Math.max(index,selected.length-1):Math.min(index-1,selected.length-1)
 const positions=alarmPositions.slice(0,last+1).map(p=>p.value)
 return {...policy,alarmPositions:positions,alarmSources:positions.length>1?['ACTUAL','PREDICTED']:positions.length?['ACTUAL']:[]}
}
