import {computed,ref,toValue,watch} from 'vue'

export function useTrajectoryVisibility(trajectories,defaultHidden=[]){
  const defaults=new Set(defaultHidden.map(String)),hidden=ref([...defaults]),choices=new Map()
  const tracks=computed(()=>(toValue(trajectories)||[]).map(track=>{
    const id=String(track.id),kind=String(track.kind||'').toUpperCase(),source=String(track.trajectory_kind||'').toUpperCase()
    return {id,key:`${track.wellbore_id??track.well_id??id}:${kind}:${source}`,hideInitially:defaults.has(id)||(kind==='NEIGHBOR'&&source==='DESIGN')}
  }))
  let applying=false,previousIds=new Set()
  watch(hidden,value=>{
    if(applying)return
    const ids=new Set(value.map(String))
    for(const track of tracks.value)choices.set(track.key,!ids.has(track.id))
  },{flush:'sync'})
  watch(tracks,rows=>{
    const currentIds=new Set(rows.map(track=>track.id))
    const next=new Set(hidden.value.filter(id=>!previousIds.has(id)||currentIds.has(id)))
    for(const track of rows){
      if(!choices.has(track.key))choices.set(track.key,!track.hideInitially)
      if(choices.get(track.key))next.delete(track.id)
      else next.add(track.id)
    }
    previousIds=currentIds
    if(next.size===hidden.value.length&&hidden.value.every(id=>next.has(id)))return
    applying=true
    try{hidden.value=[...next]}finally{applying=false}
  },{immediate:true,flush:'sync'})
  return hidden
}
