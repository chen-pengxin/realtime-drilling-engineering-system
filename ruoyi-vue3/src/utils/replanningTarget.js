const axes=['north','east','tvd']
const finite=value=>value!==null&&value!==undefined&&value!==''&&Number.isFinite(Number(value))
const position=row=>axes.map(k=>Number(row[k]))
const distance=(a,b)=>Math.hypot(...position(a).map((v,i)=>v-position(b)[i]))
export function constrainedDesignTarget(row){
 const g=row.geometry||row
 if([row,g].some(item=>['requires_constraint','constraint_enabled','is_constrained','constrained'].some(k=>item[k]===false||item[k]===0)))return false
 return !/终止点|水平段终点|不约束|无需约束|不参与.*约束/.test([row.target_name,row.name,row.remark,g.name,g.remark].filter(Boolean).join(' '))
}
export function designProgress(point,stations=[]){
 if(!point||!axes.every(k=>finite(point[k])))return null
 const rows=stations.filter(row=>axes.every(k=>finite(row[k]))&&finite(row.md)).slice().sort((a,b)=>a.md-b.md)
 let best=null
 for(let i=1;i<rows.length;i++){
  const a=position(rows[i-1]),b=position(rows[i]),p=position(point),v=b.map((x,j)=>x-a[j]),d=p.map((x,j)=>x-a[j])
  const length=v.reduce((sum,x)=>sum+x*x,0)
  const t=length?Math.max(0,Math.min(1,d.reduce((sum,x,j)=>sum+x*v[j],0)/length)):0
  const error=Math.hypot(...p.map((x,j)=>x-a[j]-t*v[j]))
  const md=Number(rows[i-1].md)+t*(rows[i].md-rows[i-1].md)
  if(!best||error**2<best.distance**2-1e-8)best={md,distance:error}
 }
 return best
}
export function nearestUpcomingTarget(start,stations=[],targets=[]){
 if(!start||!axes.every(k=>finite(start[k])))return null
 const progress=designProgress(start,stations)?.md??(finite(start.md)?Number(start.md):0)
 const rows=targets.length?targets:stations.filter(row=>/靶/.test(row.remark||row.source_label||''))
 const candidates=rows.filter(constrainedDesignTarget).map(row=>{
  const g=row.geometry||{},point={...g,...row}
  if(!axes.every(k=>finite(point[k])))return null
  const projected=designProgress(point,stations)
  const md=finite(point.md)?Number(point.md):projected?.md
  if(md!=null&&md<=progress+1e-6)return null
  // Pose belongs to this target's design station, never to the final station.
  const station=stations.filter(p=>finite(p.md)&&md!=null).reduce((best,p)=>!best||Math.abs(p.md-md)<Math.abs(best.md-md)?p:best,null)
  return {...station,...point,md,target_design_md:md,progress_md:progress,distance_m:distance(start,point)}
 }).filter(Boolean).sort((a,b)=>a.distance_m-b.distance_m||(a.target_design_md??0)-(b.target_design_md??0))
 if(candidates.length)return candidates[0]
 // Legacy single-target designs without a target table retain their endpoint.
 if(!rows.length){const end=stations.at(-1);if(end&&Number(end.md)>progress+1e-6&&constrainedDesignTarget(end))return {...end,target_name:'设计终点',target_design_md:Number(end.md),progress_md:progress,distance_m:distance(start,end)}}
 return null
}
