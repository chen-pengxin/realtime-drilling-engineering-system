// Positions are nested ends of one continuous interval, rather than isolated samples.
export const alarmPositions=[{value:'MEASURED',label:'测点位置'},{value:'BIT',label:'延拓钻头位置'},{value:'NC',label:'未来 Nc 位置'},{value:'NP',label:'未来 Np 位置'}]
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
