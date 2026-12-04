// Display-only simplification in canonical metres. Calculation/source stations
// remain intact. Retain exact endpoints, nodes, targets and risk boundaries.
export function simplifyTrajectory(points,tolerance=.02,requiredMds=[]){
  if(points.length<3)return points
  const required=new Set(requiredMds.map(Number)),keep=new Set([0,points.length-1])
  points.forEach((p,i)=>{
    const segment=p.segment_id??p.segment,previous=i>0?(points[i-1].segment_id??points[i-1].segment):undefined
    if(required.has(Number(p.md))||p.is_key_node||p.key_node||p.segment_endpoint||p.is_segment_endpoint||String(p.node_type||'').toUpperCase().includes('NODE')||segment!=null&&(i===0||segment!==previous||i===points.length-1))keep.add(i)
  })
  const anchors=[...keep].sort((a,b)=>a-b),stack=anchors.slice(1).map((end,i)=>[anchors[i],end]),limit=tolerance*tolerance
  const xyz=p=>[Number(p.north),Number(p.east),Number(p.tvd)]
  while(stack.length){const [start,end]=stack.pop(),a=xyz(points[start]),b=xyz(points[end]),v=b.map((x,k)=>x-a[k]),length=v.reduce((s,x)=>s+x*x,0);let max=limit,index=-1
    for(let i=start+1;i<end;i++){const p=xyz(points[i]),u=length?Math.max(0,Math.min(1,p.reduce((s,x,k)=>s+(x-a[k])*v[k],0)/length)):0,d=p.reduce((s,x,k)=>s+(x-a[k]-u*v[k])**2,0);if(!Number.isFinite(d))return points;if(d>max){max=d;index=i}}
    if(index>=0){keep.add(index);stack.push([start,index],[index,end])}
  }
  return [...keep].sort((a,b)=>a-b).map(i=>points[i])
}

export function legendVisibility(hidden,ids,isolate=false,allIds=[]){
  const selected=new Set(ids.map(String)),current=new Set(hidden.map(String))
  if(isolate)return allIds.filter(id=>!selected.has(String(id))).map(String)
  const hide=ids.some(id=>!current.has(String(id)))
  for(const id of ids)hide?current.add(String(id)):current.delete(String(id))
  return [...current]
}

// One WebGL draw call per style for neighbour lines, instead of per well.
// Null separators preserve individual wells; hover retains each well's name.
export function batchNeighborTraces(traces){
  const result=[],groups=new Map()
  for(const trace of traces){
    if(!trace._neighbor||trace.mode!=='lines'){result.push(trace);continue}
    const key=JSON.stringify([trace.line,trace.opacity,trace.visible]),previous=groups.get(key)
    if(!previous){const first={...trace,_trajectoryIds:[...trace._trajectoryIds]};groups.set(key,first);result.push(first);continue}
    for(const axis of ['x','y','z','customdata'])if(previous[axis])previous[axis].push(null,...trace[axis])
    previous._trajectoryIds.push(...trace._trajectoryIds)
    previous.name=`邻井轨迹（${previous._trajectoryIds.length} 口）`
  }
  return result
}
