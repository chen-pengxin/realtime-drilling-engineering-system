import {doglegUnit,displayRow,displayUnit,unitLabel,fieldDimension} from './engineeringUnits.js'
const c=(key,label,unit='',width=112)=>({key,label:label+(unit?'\n'+unit:''),unit,width})
export const basicColumns=[
  {label:'工程信息',children:[c('project_name','项目名称'),c('operator_name','施工单位'),c('engineer','工程师'),c('well_type','井型'),c('well_category','井别'),c('location','地理位置', '', 220),c('structural_position','构造位置', '', 220),c('design_depth_m','设计测深','m'),c('design_tvd_m','设计垂深','m'),c('actual_depth_m','完井测深','m')]},
  {label:'参考系统',children:[c('coordinate_system','大地坐标系'),c('north_reference','指北方向'),c('depth_datum','深度基准')]},
  {label:'井口与井底坐标',children:[c('elevation','地面海拔','m'),c('kelly_bushing_elevation_m','补心海拔','m'),c('north','井口纵坐标 X','m'),c('east','井口横坐标 Y','m'),c('well_bottom_north','井底纵坐标 X','m'),c('well_bottom_east','井底横坐标 Y','m')]},
  {label:'相关数据',children:[c('meridian_convergence','子午线收敛角','(°)'),c('magnetic_declination','磁偏角','(°)'),c('kelly_height','补心距','m'),c('pocket_length','口袋长度','m')]}
]
export const targetColumns=[c('target_name','靶区名称','',150),{label:'靶心坐标',children:[c('elevation','海拔高度','m'),c('north','北坐标 N','m'),c('east','东坐标 E','m'),c('tvd','垂深 TVD','m'),c('closure_distance','水平位移','m'),c('closure_azimuth','平移方位角','(°)')]},{label:'靶区几何',children:[c('shape','靶体类型','',125),c('radius','半径','m'),c('longitudinal_tolerance_m','纵向允许偏差','±m'),c('lateral_tolerance_m','横向允许偏差','±m'),c('vertical_tolerance_m','上下允许偏差','±m')]}]
export const trajectoryColumns=(actual,units={})=>[c('md','测深','m'),c('inclination','井斜角','(°)'),c('azimuth','方位角','(°)'),c('tvd','垂深','m'),c('north','北坐标','m'),c('east','东坐标','m'),c('closure_distance','水平位移','m'),c('closure_azimuth','平移方位角','(°)'),c(actual?'apparent_horizontal_length':'horizontal_length',actual?'视平长':'水平长度','m'),c('dogleg','狗腿度',doglegUnit(units)),c('remark','备注','',170)].map(column=>column.unit&&fieldDimension(column.key)?{...column,label:column.label.split('\n')[0]+'\n'+unitLabel(displayUnit(column.key,units))}:column)
export const targetPointColumns=[c('target_no','靶点名称','',150),...trajectoryColumns(false).slice(0,4),c('closure_distance','水平位移','m'),c('closure_azimuth','平移方位角','(°)'),c('offset','靶心距','m'),c('longitudinal_offset','纵偏','m'),c('lateral_offset','横偏','m'),c('remark','备注','',180)]
export const appendixNotes={targetData:['注：靶区几何中的几何尺寸数据应依靶区形状填写。'],designNodes:['注：备注中宜注明井口点、造斜点、靶点等主要节点。'],designDetails:['注：宜包含输出井段内的节点，并在备注中注明。'],surveyData:['注：如有插入点，应在备注中注明。'],targetPoints:['注 1：术语纵偏和横偏宜随靶平面的摆放姿态而变化；如水平靶，宜用北偏和东偏。','注 2：备注中宜列出中靶或脱靶等信息。']}
export function sortMd(rows=[]){return [...rows].sort((a,b)=>Number(a.md)-Number(b.md))}
// Integrate the horizontal speed of the same spherical tangent interpolation
// used by minimum curvature; trapezoidal sin(INC) is inaccurate on long arcs.
export function horizontalSegmentLength(a,b){
 const length=Number(b.md)-Number(a.md);if(!(length>0))return 0
 const tangent=p=>{const i=Number(p.inclination)*Math.PI/180,z=Number(p.azimuth)*Math.PI/180;return [Math.sin(i)*Math.cos(z),Math.sin(i)*Math.sin(z),Math.cos(i)]}
 const u=tangent(a),v=tangent(b),angle=Math.acos(Math.max(-1,Math.min(1,u.reduce((sum,x,i)=>sum+x*v[i],0))))
 if(angle<1e-10)return length*Math.hypot(u[0],u[1])
 const denominator=Math.sin(angle);if(Math.abs(denominator)<1e-12)return NaN
 const speed=q=>{const x=Math.sin((1-q)*angle)/denominator,y=Math.sin(q*angle)/denominator;return Math.hypot(x*u[0]+y*v[0],x*u[1]+y*v[1])}
 const recurse=(left,right,fa,fm,fb,area,tolerance,depth)=>{const middle=(left+right)/2,fl=speed((left+middle)/2),fr=speed((middle+right)/2),l=(middle-left)*(fa+4*fl+fm)/6,r=(right-middle)*(fm+4*fr+fb)/6,delta=l+r-area;if(depth===0||Math.abs(delta)<15*tolerance)return l+r+delta/15;return recurse(left,middle,fa,fl,fm,l,tolerance/2,depth-1)+recurse(middle,right,fm,fr,fb,r,tolerance/2,depth-1)}
 const fa=speed(0),fm=speed(.5),fb=speed(1)
 return length*recurse(0,1,fa,fm,fb,(fa+4*fm+fb)/6,1e-9,12)
}
export function standardRows(rows=[],reference={},sourceOffsets=false,options={}){
  const n0=Number(reference.wellhead_north??reference.source_reference?.wellhead_north??reference.origin_north??0),e0=Number(reference.wellhead_east??reference.source_reference?.wellhead_east??reference.origin_east??0)
  const sorted=sortMd(rows),targetMds=new Set((options.targetMds||[]).map(value=>Number(value)).filter(Number.isFinite));let h=0,previous
  return sorted.map((row,index)=>{
    let extra={};try{extra=typeof row.raw_json==='string'?JSON.parse(row.raw_json):row.raw_json||{}}catch{}
    const r={...extra,...row}; const n=Number(r.north),e=Number(r.east)
    if(!sourceOffsets){if(r.curvature!=null)r.dogleg=Number(r.curvature)*180/Math.PI*30;if(r.north!=null)r.north=n-n0;if(r.east!=null)r.east=e-e0}
    if(r.north!=null&&r.east!=null){r.closure_distance??=Math.hypot(Number(r.north),Number(r.east));r.closure_azimuth??=(Math.atan2(Number(r.east),Number(r.north))*180/Math.PI+360)%360}
    if(previous)h+=horizontalSegmentLength(previous,r)
    r.horizontal_length??=h
    const labels=[];if(index===0)labels.push(Math.abs(Number(r.md))<1e-8?'井口':'首测点')
    // Segment labels belong to the start node. A zero-inclination station
    // preceding a build interval is the kickoff, not its inclined end node.
    const currentInc=Number(r.inclination),nextInc=Number(sorted[index+1]?.inclination),delta=nextInc-currentInc,previousDelta=previous?currentInc-Number(previous.inclination):0
    if(Math.abs(currentInc)<1e-8&&delta>1e-8)labels.push('造斜点')
    if(delta>1e-8&&previousDelta<=1e-8)labels.push('增斜段')
    if(delta<-1e-8&&previousDelta>=-1e-8)labels.push('降斜段')
    if([...targetMds].some(md=>Math.abs(md-Number(r.md))<=1e-3)||r.is_target||r.target_no||r.target_name)labels.push('靶点')
    if(index===sorted.length-1)labels.push('井底')
    const existing=String(r.remark||'').trim()
    // Keep source remarks while adding the standard node/segment markers.  A
    // source remark must not suppress the required design-table annotations.
    const merged=[existing,...labels.filter(label=>!existing.split(/[；;、,，]/).map(value=>value.trim()).includes(label))].filter(Boolean)
    if(merged.length)r.remark=merged.join('；')
    previous=r
    return {...displayRow(r,options.units),_display_units:true}
  })
}
// A version's stored stations are the authoritative grid geometry. Source
// documents may contain absolute UTM and offset columns together; never treat
// a source N/E column as an offset merely because it came from a parsed table.
export function versionTableRows(stations=[],sourceRows=[],reference={},options={}){
  const source=new Map(sourceRows.map(r=>[Number(r.md),r]))
  return standardRows(stations.map(row=>{
    const note=source.get(Number(row.md))||{}
    return {...row,remark:row.remark??note.remark,apparent_horizontal_length:row.apparent_horizontal_length??note.apparent_horizontal_length}
  }),reference,false,options)
}
