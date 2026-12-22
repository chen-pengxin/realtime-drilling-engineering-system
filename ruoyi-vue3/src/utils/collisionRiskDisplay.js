const rank={BLUE:1,YELLOW:2,ORANGE:3,RED:4}

export function combinedRiskLevel(actual,predicted){
 const levels=[actual,predicted].filter(level=>rank[level])
 const highest=levels.sort((a,b)=>rank[b]-rank[a])[0]
 if(highest&&highest!=='BLUE')return highest
 if(!rank[actual]||(predicted!=null&&!rank[predicted]))return 'UNKNOWN'
 return highest||'UNKNOWN'
}

/** A future-window conclusion requires a complete, applicable evaluation. */
export function predictedNetworkRisk(network,currentMd){
 if(!network||network.status!=='COMPLETED'||network.input_is_current===false||network.failed_pairs?.length||currentMd==null||!Number.isFinite(Number(currentMd)))return null
 const rows=[];let unknown=false
 for(const pair of network.results||[]){
  const future=(pair.profile||pair.evaluation_profile||[]).filter(row=>Number(row.md)>Number(currentMd)+1e-6)
  for(const point of future){
   const level=String(point.operating_risk_level||point.risk_level||'UNKNOWN').toUpperCase()
   if(!rank[level]){unknown=true;continue}
   const number=value=>value!=null&&Number.isFinite(Number(value))?Number(value):null
   rows.push({level,rank:rank[level]-1,neighborWellId:pair.neighbor_well_id,predictedMd:Number(point.md),distance:number(point.center_distance??point.min_distance),sf:number(point.operating_sf??point.sf),referencePoint:point.reference_point,neighborPoint:point.neighbor_point,pair})
  }
 }
 const highest=rows.sort((a,b)=>b.rank-a.rank||(a.sf??Infinity)-(b.sf??Infinity))[0]||null
 return unknown&&highest?.level==='BLUE'?null:highest
}

// One risk envelope for every projection and MD band, independent of pair order.
export function mergeRiskSegments(input=[]){
 const segments=input.filter(s=>rank[s.risk_level]&&Number.isFinite(Number(s.start_md))&&Number.isFinite(Number(s.end_md))&&Number(s.end_md)>=Number(s.start_md)).map(s=>({...s,start_md:Number(s.start_md),end_md:Number(s.end_md)}))
 const boundaries=[...new Set(segments.flatMap(s=>[s.start_md,s.end_md]))].sort((a,b)=>a-b),result=[]
 for(let i=1;i<boundaries.length;i++){
  const start=boundaries[i-1],end=boundaries[i],middle=(start+end)/2
  const active=segments.filter(s=>s.start_md<=middle&&s.end_md>=middle).sort((a,b)=>rank[b.risk_level]-rank[a.risk_level])
  if(!active.length)continue
  const level=active[0].risk_level,last=result.at(-1)
  if(last&&last.risk_level===level&&last.end_md===start)last.end_md=end
  else result.push({start_md:start,end_md:end,risk_level:level})
 }
 for(const s of segments.filter(s=>s.start_md===s.end_md))if(!result.some(r=>r.start_md<=s.start_md&&r.end_md>=s.end_md&&rank[r.risk_level]>=rank[s.risk_level]))result.push({...s})
 // Highest priority singleton points are painted last at exact boundaries.
 return result.sort((a,b)=>rank[a.risk_level]-rank[b.risk_level]||a.start_md-b.start_md)
}

export function insertRiskBoundaries(points,segments){
 const values=[...new Set(segments.flatMap(s=>[s.start_md,s.end_md]))].filter(Number.isFinite).sort((a,b)=>a-b)
 if(points.length<2||!values.length)return points
 const output=[],first=Number(points[0].md),last=Number(points.at(-1).md)
 let cursor=0
 for(let i=0;i<points.length;i++){
  const p=points[i],next=points[i+1];output.push(p)
  if(!next)break
  while(cursor<values.length&&values[cursor]<=Number(p.md))cursor++
  while(cursor<values.length&&values[cursor]<Number(next.md)){
   const md=values[cursor++]
   if(md<=first||md>=last)continue
   const fraction=(md-Number(p.md))/(Number(next.md)-Number(p.md)),extra={md}
   for(const key of ['north','east','tvd','inclination'])extra[key]=Number(p[key])+(Number(next[key])-Number(p[key]))*fraction
   extra.azimuth=(Number(p.azimuth)+(((Number(next.azimuth)-Number(p.azimuth)+540)%360)-180)*fraction+360)%360
   output.push(extra)
  }
 }
 return output
}

export function evaluationNotice(saved={}){
 const state=saved.evaluation_state||saved.network?.evaluation_state
 if(state==='NO_NEIGHBORS')return ''
 return ({RUNNING:'最新防碰任务正在计算',QUEUED:'最新防碰任务已排队',FAILED:'最新防碰任务未完成，请在防碰评价页面查看原因',REVIEW_REQUIRED:'历史防碰结果不适用于当前输入，等待自动补评',NOT_SCHEDULED:'当前没有防碰任务，请检查自动评价设置和输入条件'})[state]||'当前防碰结果待核验'
}

export function collisionFailureNotice(saved={}){
 const network=saved.network||{}
 if(network.input_is_current!==false&&network.status==='COMPLETED'&&!network.failed_pairs?.length)return ''
 if(['RUNNING','QUEUED','NO_NEIGHBORS'].includes(saved.evaluation_state||network.evaluation_state))return ''
 const failures=network.failed_pairs||[]
 if(failures.length){
  const reasons=[...new Set(failures.map(pair=>pair.reason).filter(Boolean))]
  return `${failures.length} 个井对评价未完成${reasons.length?'：'+reasons.join('；'):''}`
 }
 const failed=(saved.jobs||[]).find(job=>['PREPARE','COLLISION'].includes(job.stage)&&['FAILED','INCOMPLETE','WAITING_CONFIGURATION','WAITING_APPROVAL','WAITING_INPUT','WAITING_NEIGHBORS'].includes(job.status))
 if(!failed)return ''
 let result=failed.result_json
 if(typeof result==='string'){try{result=JSON.parse(result)}catch{result=null}}
 return failed.error_message||result?.message||'防碰任务未完成，请检查输入及工程配置'
}
