// Each scene owns a complete planning snapshot; callers receive fresh objects.
export const planningScenes = [
  ['DROP','降斜'],['BUILD','增斜'],
  ['TURN','扭方位'],['HOLD','稳斜调整'],['OBSTACLE','绕障']
].map(([value,label])=>({value,label}))
const clone=v=>v===undefined?undefined:JSON.parse(JSON.stringify(v))
const merge=(base,override)=>{
  const out=clone(base)
  for(const [key,value] of Object.entries(override||{}))out[key]=value&&typeof value==='object'&&!Array.isArray(value)?merge(out[key]||{},value):clone(value)
  return out
}
export function sceneProfiles(planning={}) {
  const {scenarios,...base}=planning
  return Object.fromEntries(planningScenes.map(({value})=>{
    const saved=scenarios?.[value],p=merge(base,saved)
    p.nativeOptions??={}
    p.neighborMode??='SELECTED'
    p.targetConstraints={constrainAttitude:p.target?.inclination!=null||p.target?.azimuth!=null,inclinationToleranceDeg:.5,azimuthToleranceDeg:.5,...p.targetConstraints}
    if(!saved&&value==='OBSTACLE'){
      p.maxDoglegDegPer30m=10
      p.segmentBounds=(p.segmentBounds||[]).map((row,index)=>{
        const mode=p.nativeOptions.trajectory_mode||'arc-straight'
        const straight=mode!=='arc'&&((index%2===0)===(mode==='straight-arc'))
        return {...row,maxDls:straight?0:10,...(row.dls_deg_per_30m?{dls_deg_per_30m:[straight?0:row.dls_deg_per_30m[0],straight?0:10]}:{})}
      })
    }
    // Explicit null means disabled; do not turn it back into a default.
    if(!saved||!Object.hasOwn(saved,'maxInclinationRateDegPer30m'))p.maxInclinationRateDegPer30m=value==='OBSTACLE'?8:(p.maxInclinationRateDegPer30m??null)
    if(!saved||!Object.hasOwn(saved,'maxAzimuthRateDegPer30m'))p.maxAzimuthRateDegPer30m=value==='OBSTACLE'?8:(p.maxAzimuthRateDegPer30m??null)
    return [value,p]
  }))
}
export const angleDifference=(a,b)=>(a-b+540)%360-180
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0)
const sub=(a,b)=>a.map((v,i)=>v-b[i])
function segmentDistance(p,q,a,b){
  const u=sub(q,p),v=sub(b,a),w=sub(p,a),aa=dot(u,u),bb=dot(u,v),cc=dot(v,v),dd=dot(u,w),ee=dot(v,w)
  const values=[]
  const candidate=(s,t)=>Math.hypot(...w.map((x,i)=>x+s*u[i]-t*v[i]))
  const clip=x=>Math.max(0,Math.min(1,x))
  for(const s of [0,1])values.push(candidate(s,clip((ee+bb*s)/Math.max(cc,1e-30))))
  for(const t of [0,1])values.push(candidate(clip((bb*t-dd)/Math.max(aa,1e-30)),t))
  const den=aa*cc-bb*bb
  if(den>1e-20){const s=(bb*ee-cc*dd)/den,t=(aa*ee-bb*dd)/den;if(s>=0&&s<=1&&t>=0&&t<=1)values.push(candidate(s,t))}
  return Math.min(...values)
}
export function rayHitsPlanningTarget(start,direction,target,tolerance){
 const center=[target.north,target.east,target.tvd].map(Number)
 if(['BOX','RECTANGLE'].includes(String(target.kind||'').toUpperCase())){
   const half=[target.tolerance_north,target.tolerance_east,target.tolerance_tvd].map(Number);let lo=0,hi=Infinity
   for(let k=0;k<3;k++){const delta=center[k]-start[k],axis=direction[k];if(Math.abs(axis)<1e-12){if(Math.abs(delta)>half[k])return false}else{const values=[(delta-half[k])/axis,(delta+half[k])/axis].sort((a,b)=>a-b);lo=Math.max(lo,values[0]);hi=Math.min(hi,values[1])}}
   return hi>=lo&&hi>=0
 }
 const d=sub(center,start),along=Math.max(0,dot(d,direction));return Math.hypot(...d.map((x,k)=>x-along*direction[k]))<=tolerance+1e-9
}
export function planningTargetRegion(point,rows=[]){
 const target=rows.find(r=>['north','east','tvd'].every(k=>Number.isFinite(Number(r[k])))&&Math.hypot(...['north','east','tvd'].map(k=>Number(r[k])-Number(point[k])))<=.01)
 if(!target)return point
 const g=target.geometry||target,shape=typeof g.shape==='object'?g.shape:g,kind=String(shape.type||g.shape||target.target_type||'').toUpperCase()
 if(kind.includes('BOX')||kind.includes('RECT')||kind.includes('长方体')){
  const half=[shape.length_m??shape.length,shape.width_m??shape.width,shape.height_m??shape.height].map(x=>Number(x)/2)
  if(half.every(x=>x>0&&Number.isFinite(x)))return {...point,kind:'BOX',tolerance_north:half[0],tolerance_east:half[1],tolerance_tvd:half[2]}
 }
 const radius=Number(shape.radius_m??shape.radius??target.radius??target.tolerance?.radius)
 return radius>0?{...point,kind:'SPHERE',radius,tolerance:radius}:point
}
export function recognizePlanningScene(start,target,neighbors=[],threshold=5,risk=false){
  if(!start||!target)return {scene:'PENDING',requiresAdjustment:false,reason:'等待当前测点和设计目标'}
  const s=[start.north,start.east,start.tvd].map(Number),t=[target.north,target.east,target.tvd].map(Number),d=sub(t,s),range=Math.hypot(...d)
  const i=Number(start.inclination)*Math.PI/180,a=Number(start.azimuth)*Math.PI/180,v=[Math.sin(i)*Math.cos(a),Math.sin(i)*Math.sin(a),Math.cos(i)]
  const along=Math.max(0,dot(d,v)),miss=Math.hypot(...d.map((x,k)=>x-along*v[k]))
  const desiredI=Math.atan2(Math.hypot(d[0],d[1]),d[2])*180/Math.PI,desiredA=Math.atan2(d[1],d[0])*180/Math.PI
  const di=desiredI-Number(start.inclination),da=angleDifference(desiredA,Number(start.azimuth)),tolerance=Number(target.tolerance??target.radius??target.tolerance_north??.5)
  const trendEnd=s.map((x,k)=>x+v[k]*Math.max(along,range))
  let nearest=Infinity
  for(const rows of neighbors){for(let j=1;j<rows.length;j++){const xyz=r=>[r.north,r.east,r.tvd].map(Number);nearest=Math.min(nearest,segmentDistance(s,trendEnd,xyz(rows[j-1]),xyz(rows[j])))}}
  const scene=risk||nearest<=threshold?'OBSTACLE':rayHitsPlanningTarget(s,v,target,tolerance)?'NO_ADJUSTMENT':Math.abs(da)>6?'TURN':di>3?'BUILD':di< -3?'DROP':'HOLD'
  return {scene,requiresAdjustment:planningScenes.some(s=>s.value===scene),reason:({OBSTACLE:'当前钻进趋势存在邻井碰撞风险',NO_ADJUSTMENT:'当前趋势可进入目标范围，无需再规划',BUILD:'目标方向井斜高于当前井斜',DROP:'目标方向井斜低于当前井斜',TURN:'目标方位偏差超过6°',HOLD:'当前趋势偏靶，姿态只需小幅调整'})[scene],trendMissM:miss,inclinationDifferenceDeg:di,azimuthDifferenceDeg:da,nearestChannelDistanceM:Number.isFinite(nearest)?nearest:null,distanceM:range}
}
