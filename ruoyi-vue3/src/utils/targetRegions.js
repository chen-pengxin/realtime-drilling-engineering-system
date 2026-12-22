const val=(t,k,d)=>t[k]??d
const half=value=>value==null||value===''?undefined:Number(value)/2
const radians=x=>Number(x)*Math.PI/180
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0)
const vector=t=>['north','east','tvd'].map(k=>Number(t[k]))
function rectangleFrame(target){
 const alpha=radians(target.target_plane_inclination_deg??90),phi=radians(target.target_plane_azimuth_deg??target.axis_azimuth_deg??0)
 return [[Math.cos(alpha)*Math.cos(phi),Math.cos(alpha)*Math.sin(phi),-Math.sin(alpha)],
         [-Math.sin(phi),Math.cos(phi),0],
         [Math.sin(alpha)*Math.cos(phi),Math.sin(alpha)*Math.sin(phi),Math.cos(alpha)]]
}
function rectangleEntry(start,direction,target){
 const center=vector(target),length=Math.hypot(...direction)
 if(![...start,...direction,...center].every(Number.isFinite)||!length)return null
 const ray=direction.map(x=>x/length),frame=rectangleFrame(target),delta=center.map((x,i)=>x-start[i]),den=dot(frame[2],ray),distance=dot(frame[2],delta)
 const roundoff=8*Number.EPSILON*Math.max(1,...center.map(Math.abs),...start.map(Math.abs))
 let along
 if(Math.abs(den)<=1e-12){if(Math.abs(distance)>roundoff)return null;along=Math.max(0,dot(delta,ray))}
 else{along=distance/den;if(along < -roundoff)return null;along=Math.max(0,along)}
 const point=start.map((x,i)=>x+along*ray[i]),offset=point.map((x,i)=>x-center[i]),local=frame.map(axis=>dot(axis,offset))
 return {point,local}
}
export const TARGET_SHAPE_LABELS={
 CIRCLE:'圆形靶窗',
 SPHERE:'球形靶体',
 RECTANGLE:'矩形靶窗',
 BOX:'盒体靶',
 POINT:'圆形靶窗'
}
export const targetShapeLabel=value=>{
 const raw=String(value||'').toUpperCase()
 if(/RECT|矩形/.test(raw))return TARGET_SHAPE_LABELS.RECTANGLE
 if(/BOX|盒|长方体/.test(raw))return TARGET_SHAPE_LABELS.BOX
 if(/SPHERE|球/.test(raw))return TARGET_SHAPE_LABELS.SPHERE
 if(/POINT|无约束/.test(raw))return TARGET_SHAPE_LABELS.POINT
 if(/CIRCLE|圆/.test(raw))return TARGET_SHAPE_LABELS.CIRCLE
 return value||'—'
}
export const targetEvaluationBasis=value=>{
 const raw=String(value||'').toUpperCase()
 if(raw==='CIRCLE'||raw==='SPHERE'||/圆|球/.test(raw))return '靶平面内靶心距'
 if(raw==='RECTANGLE'||/矩形/.test(raw))return '靶面内横向偏差和上下偏差'
 if(raw==='BOX'||/盒|长方体/.test(raw))return '盒体中心截面横向偏差和上下偏差'
 return '—'
}

export function targetPlaneIntersection(start,direction,target){
 const center=vector(target),length=Math.hypot(...direction)
 if(![...start,...direction,...center].every(Number.isFinite)||!length)return {status:'INVALID_DIRECTION',point:null,extension_m:null}
 const ray=direction.map(x=>x/length),d=center.map((x,i)=>x-start[i])
 const dip=radians(target.dip_angle||0),a=radians(target.dip_direction||0),n=[-Math.sin(dip)*Math.cos(a),-Math.sin(dip)*Math.sin(a),Math.cos(dip)]
 const den=dot(n,ray),distance=dot(n,d),roundoff=8*Number.EPSILON*Math.max(1,...center.map(Math.abs),...start.map(Math.abs))
 let along
 if(Math.abs(den)<=1e-12){
  if(Math.abs(distance)>roundoff)return {status:'PARALLEL',point:null,extension_m:null}
  along=Math.max(0,dot(d,ray))
 }else{
  along=distance/den
  if(along < -roundoff)return {status:'BEHIND',point:null,extension_m:along}
  along=Math.max(0,along)
 }
 const point=start.map((x,i)=>x+along*ray[i])
 return {status:'INTERSECTION',point,extension_m:along,distance_m:Math.hypot(...point.map((x,i)=>x-center[i]))}
}
export function rayHitsTarget(start,direction,target,tolerance=.5){
 const d=vector(target).map((x,i)=>x-start[i]),kind=String(target.kind||'CIRCLE').toUpperCase()
 if(kind==='RECTANGLE'){
  const hit=rectangleEntry(start,direction,target)
  const lateral=Number(target.lateral_tolerance_m??target.width_m??target.width),vertical=Number(target.vertical_tolerance_m??target.height_m??target.height)
  return !!hit&&lateral>0&&vertical>0&&Math.abs(hit.local[1])<=lateral&&Math.abs(hit.local[0])<=vertical
 }
 if(kind==='BOX'){
  const a=radians(target.axis_azimuth_deg||0),c=Math.cos(a),s=Math.sin(a),rotate=v=>[c*v[0]+s*v[1],-s*v[0]+c*v[1],v[2]]
  const delta=rotate(d),ray=rotate(direction),half=[val(target,'longitudinal_tolerance_m',target.tolerance_north),val(target,'lateral_tolerance_m',target.tolerance_east),val(target,'vertical_tolerance_m',target.tolerance_tvd)].map(Number)
  let lo=0,hi=Infinity
  for(let k=0;k<3;k++){if(Math.abs(ray[k])<1e-12){if(Math.abs(delta[k])>half[k])return false}else{const bounds=[(delta[k]-half[k])/ray[k],(delta[k]+half[k])/ray[k]].sort((a,b)=>a-b);lo=Math.max(lo,bounds[0]);hi=Math.min(hi,bounds[1])}}
  return hi>=lo&&hi>=0
 }
 if(kind==='CIRCLE'){
  const hit=targetPlaneIntersection(start,direction,target)
  return hit.status==='INTERSECTION'&&hit.distance_m<=tolerance
 }
 if(kind==='SPHERE'){
  const radius=Number(target.radius_m??target.radius??tolerance),along=Math.max(0,dot(d,direction))
  return Math.hypot(...d.map((x,i)=>x-along*direction[i]))<=radius+1e-9
 }
 return false
}

export function targetRegion(point,rows=[]){
 const matches=rows.filter(r=>['north','east','tvd'].every(k=>r[k]!=null&&Number.isFinite(Number(r[k])))&&Math.hypot(...vector(r).map((x,i)=>x-vector(point)[i]))<=.01)
 const row=point.target_id==null?(matches.length===1?matches[0]:null):matches.find(r=>String(r.target_id)===String(point.target_id))
 if(!row)return point
 const g=row.geometry||row,shape={...g,...g.geometry,...(typeof g.shape==='object'?g.shape:{})},type=String(shape.type||g.shape||row.target_type||'').toUpperCase()
 if(/RECT|矩形/.test(type)){
  const lateral=Number(shape.lateral_tolerance_m??shape.lateralTolerance??row?.tolerance?.lateral_tolerance_m??half(shape.width_m??shape.width))
  const vertical=Number(shape.vertical_tolerance_m??shape.verticalTolerance??row?.tolerance?.vertical_tolerance_m??half(shape.height_m??shape.height))
  if(lateral>0&&vertical>0)return {...point,kind:'RECTANGLE',lateral_tolerance_m:lateral,vertical_tolerance_m:vertical,
   target_plane_inclination_deg:Number(shape.target_plane_inclination_deg??90),
   target_plane_azimuth_deg:Number(shape.target_plane_azimuth_deg??shape.axis_azimuth_deg??0)}
 }
 if(/BOX|盒|长方体/.test(type)){
  const extents=[shape.longitudinal_tolerance_m??row.tolerance?.longitudinal_tolerance_m??half(shape.length_m??shape.length),shape.lateral_tolerance_m??row.tolerance?.lateral_tolerance_m??half(shape.width_m??shape.width),shape.vertical_tolerance_m??row.tolerance?.vertical_tolerance_m??half(shape.height_m??shape.height)].map(Number)
  if(extents.every(v=>Number.isFinite(v)&&v>0))return {...point,kind:'BOX',longitudinal_tolerance_m:extents[0],lateral_tolerance_m:extents[1],vertical_tolerance_m:extents[2],axis_azimuth_deg:Number(shape.axis_azimuth_deg||0)}
 }
 let radius=Number(shape.radius_m??shape.radius??row.radius??row.tolerance?.radius)
 if(!(radius>0)&&/POINT|无约束/.test(type)){
  const fallback=Number(point.tolerance??point.targetTolerance??row.target_tolerance_m??.5)
  if(Number.isFinite(fallback)&&fallback>0)radius=fallback
 }
 if(!(radius>0))return point
 const circleLike=/CIRCLE|圆/.test(type)&&!/球/.test(type)
 const sphereLike=/SPHERE|球/.test(type)
 return circleLike||sphereLike||/POINT|无约束/.test(type)?{...point,kind:circleLike?'CIRCLE':sphereLike?'SPHERE':'CIRCLE',radius_m:radius,dip_angle:Number(shape.dip_angle||0),dip_direction:Number(shape.dip_direction||0)}:point
}

export function targetGeometry(form){
 const common={north:form.north,east:form.east,tvd:form.tvd,elevation:form.elevation,closure_distance:form.closureDistance,closure_azimuth:form.closureAzimuth,remark:form.remark,shape:form.type}
 if(!['CIRCLE','SPHERE','BOX','RECTANGLE'].includes(form.type))throw Error('请选择靶区类型')
 if(!['north','east','tvd'].every(k=>form[k]!=null&&Number.isFinite(Number(form[k]))))throw Error('请填写靶心坐标和垂深')
 if(form.type==='RECTANGLE'){
  for(const [key,input] of [['lateral_tolerance_m','lateralTolerance'],['vertical_tolerance_m','verticalTolerance']]){
   const n=Number(form[input]);if(!(n>0&&Number.isFinite(n)))throw Error('矩形靶的横向和上下允许偏差须大于0');common[key]=n
  }
  const inclination=Number(form.targetPlaneInclination??90),azimuth=Number(form.targetPlaneAzimuth??0)
  if(!Number.isFinite(inclination)||inclination<0||inclination>180||!Number.isFinite(azimuth))throw Error('矩形靶面法线姿态无效')
  common.target_plane_inclination_deg=inclination;common.target_plane_azimuth_deg=azimuth
  return common
 }
 if(form.type==='BOX'){
  for(const [key,input] of [['longitudinal_tolerance_m','longitudinalTolerance'],['lateral_tolerance_m','lateralTolerance'],['vertical_tolerance_m','verticalTolerance']]){
   const n=Number(form[input]);if(!(n>0&&Number.isFinite(n)))throw Error('盒体的纵向、横向和上下允许偏差须大于0');common[key]=n
  }
  common.axis_azimuth_deg=Number(form.axisAzimuth||0)
 }else{const r=Number(form.radius);if(!(r>0&&Number.isFinite(r)))throw Error('请填写大于0的靶区半径');common.radius=r;if(form.type==='CIRCLE'){common.dip_angle=Number(form.dipAngle||0);common.dip_direction=Number(form.dipDirection||0)}}
 return common
}
