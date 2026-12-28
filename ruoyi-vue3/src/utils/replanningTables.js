import {sortMd,standardRows} from './appendixTables.js'

const finite=value=>value!==null&&value!==undefined&&value!==''&&Number.isFinite(Number(value))
const sameDepth=(a,b)=>Math.abs(Number(a)-Number(b))<1e-4
const note=row=>String(row?.remark||row?.station_name||row?.source_label||'').trim().replace(/^\d+$/, '')
const arc=segment=>!['straight','直线'].includes(String(segment?.type||'').toLowerCase())

export function planningSegmentAt(segments,row){
  return segments.find(s=>Number(s.segment??s.segment_no)===Number(row.segment))
    ||segments.find(s=>finite(s.start_md)&&finite(s.end_md)&&Number(row.md)>=Number(s.start_md)-1e-4&&Number(row.md)<=Number(s.end_md)+1e-4)
}

export function planningDrillingFields(segments,row){const s=planningSegmentAt(segments,row)||{};return {toolface:row.toolface??row.toolface_deg??s.start_toolface_deg??s.toolface_deg??s.toolface,sliding_ratio:row.sliding_ratio??s.sliding_ratio,composite_ratio:row.composite_ratio??s.composite_ratio}}

function endStation(segment,start,end){
  if(!arc(segment))return '稳斜完'
  const first=Number(start.inclination),last=Number(end.inclination)
  if(!Number.isFinite(first)||!Number.isFinite(last))return '调整完'
  const turn=Math.abs(((Number(end.azimuth)-Number(start.azimuth)+540)%360)-180)
  if(last<1e-4&&first>1e-4)return '调整完'
  if(first>1e-4&&last>1e-4&&turn>1e-3)return Math.abs(last-first)<1e-3?'扭方位完':'调整完'
  if(last>first+1e-3)return '增斜完'
  if(last<first-1e-3)return '降斜完'
  return turn>1e-3?'扭方位完':'调整完'
}

/** Both tables are views of the same selected result; never borrow another plan's nodes. */
export function replanningDesignTables(result,options={}){
  const source=sortMd(result?.trajectory||[]).filter(row=>finite(row.md))
  if(!source.length)return {profile:[],details:[]}
  const segments=[...(result.segments||[])].sort((a,b)=>Number(a.start_md)-Number(b.start_md))
  const nodes=new Map(),pointAt=md=>source.find(row=>sameDepth(row.md,md))
  const setNode=(md,label)=>{const point=pointAt(md);if(point)nodes.set(Number(point.md),label)}
  for(const segment of segments){
    const start=pointAt(segment.start_md),end=pointAt(segment.end_md)
    if(!start||!end)continue
    setNode(end.md,endStation(segment,start,end))
    if(arc(segment)&&Math.abs(Number(start.inclination))<1e-4&&Number(end.inclination)>1e-4)setNode(start.md,'造斜点')
  }
  for(const row of source){
    if(row.is_key_node||/^(井口|稳斜完|扭方位完|调整完|造斜点|增斜完|降斜完|靶点|井底|规划起点)$/.test(note(row)))setNode(row.md,note(row))
  }
  for(const md of options.targetMds||[]){if(finite(md)&&!nodes.has(Number(md)))setNode(md,'靶点')}
  const first=source[0],last=source.at(-1)
  if(!note(first))setNode(first.md,sameDepth(first.md,0)?'井口':'规划起点')
  if(!note(last))setNode(last.md,'井底')
  for(const row of result.design_nodes||[]){if(finite(row.md)&&note(row))setNode(row.md,note(row))}
  const normalized=standardRows(source,options.reference||{},options.sourceOffsets===true)
  const end=normalized.at(-1),direction=finite(options.sectionAzimuth)?Number(options.sectionAzimuth):Math.atan2(Number(end.east),Number(end.north))*180/Math.PI
  const radians=direction*Math.PI/180
  const details=normalized.map((row,index)=>{
    const original=source[index]
    // Source station descriptions take precedence over inferred boundary names.
    const remark=note(original)||nodes.get(Number(row.md))||''
    const projected=finite(row.north)&&finite(row.east)?Number(row.north)*Math.cos(radians)+Number(row.east)*Math.sin(radians):undefined
    return {...row,sequence:index+1,remark,dogleg:original.dogleg_deg_per_30m??row.dogleg,
      apparent_horizontal_length:original.apparent_horizontal_length??projected}
  })
  return {details,profile:details.filter(row=>nodes.has(Number(row.md))).map((row,index)=>({...row,...planningDrillingFields(segments,row),sequence:index+1}))}
}
