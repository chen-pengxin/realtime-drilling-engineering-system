import {rayHitsTarget,targetRegion} from './targetRegions.js'
// Each scene owns a complete planning snapshot; callers receive fresh objects.
export const planningScenes=[{value:'DEVIATION',label:'偏离'},{value:'COLLISION',label:'防碰'}]
export const normalizeScene=scene=>({BUILD:'DEVIATION',DROP:'DEVIATION',TURN:'DEVIATION',HOLD:'DEVIATION',OBSTACLE:'COLLISION'}[scene]||scene)
export const defaultChangeRateForScene=scene=>normalizeScene(scene)==='COLLISION'?8:6
export function changeRateBoundsIssue(form,suffix=''){
  for(const [angle,label] of Object.entries({Inclination:'井斜角',Azimuth:'方位角'})){
    const lower=form[`min${angle}Rate${suffix}`],upper=form[`max${angle}Rate${suffix}`]
    if(lower!=null&&(!Number.isFinite(lower)||lower<0))return `${label}变化率下限必须为非负有限数`
    if(upper!=null&&(!Number.isFinite(upper)||upper<=0))return `${label}变化率上限必须为正有限数`
    if(lower!=null&&upper!=null&&lower>upper)return `${label}变化率下限不能大于上限`
  }
  return ''
}
const clone=v=>v===undefined?undefined:JSON.parse(JSON.stringify(v))
const merge=(base,override)=>{
  const out=clone(base)
  for(const [key,value] of Object.entries(override||{}))out[key]=value&&typeof value==='object'&&!Array.isArray(value)?merge(out[key]||{},value):clone(value)
  return out
}
export function sceneProfiles(planning={}) {
  const {scenarios,...base}=planning
  return Object.fromEntries(planningScenes.map(({value})=>{
    const saved=scenarios?.[value]??scenarios?.[value==='COLLISION'?'OBSTACLE':'BUILD'],p=merge(base,saved)
    p.slidingCurvatureDegPer30m??=10
    p.compositeCurvatureDegPer30m??=1
    p.nativeOptions??={}
    p.neighborMode??='SELECTED'
    p.targetConstraints={constrainAttitude:p.target?.inclination!=null||p.target?.azimuth!=null,inclinationToleranceDeg:.5,azimuthToleranceDeg:.5,...p.targetConstraints}
    if(!saved&&value==='COLLISION'){
      p.maxDoglegDegPer30m=10
      p.segmentBounds=(p.segmentBounds||[]).map((row,index)=>{
        const mode=p.nativeOptions.trajectory_mode||'arc-straight'
        const straight=mode!=='arc'&&((index%2===0)===(mode==='straight-arc'))
        return {...row,maxDls:straight?0:10,...(row.dls_deg_per_30m?{dls_deg_per_30m:[straight?0:row.dls_deg_per_30m[0],straight?0:10]}:{})}
      })
    }
    // Explicit null means disabled; do not turn it back into a default.
    if(!saved||!Object.hasOwn(saved,'maxInclinationRateDegPer30m'))p.maxInclinationRateDegPer30m=defaultChangeRateForScene(value)
    if(!saved||!Object.hasOwn(saved,'maxAzimuthRateDegPer30m'))p.maxAzimuthRateDegPer30m=defaultChangeRateForScene(value)
    p.minInclinationRateDegPer30m??=null
    p.minAzimuthRateDegPer30m??=null
    return [value,p]
  }))
}
export const angleDifference=(a,b)=>(a-b+540)%360-180
export function rayHitsPlanningTarget(start,direction,target,tolerance){return rayHitsTarget(start,direction,target,tolerance)}
export function planningTargetRegion(point,rows=[]){return targetRegion(point,rows)}
export function recognizePlanningScene(start,target){
 return {scene:'PENDING',requiresAdjustment:false,reason:!start||!target?'等待当前测点和设计轨迹':'等待模型预测Np终点偏差及预测井段防碰评价'}
}

export function standardObstacleScene(origin,target,cylinders=[]){
 const dn=target.north-origin.north,de=target.east-origin.east,vt=Math.hypot(dn,de)
 if(!cylinders.length||vt<1e-9)return {scene:'DEVIATION',requiresAdjustment:true,reason:!cylinders.length?'暂无已选邻井，按设计目标调整':'靶点水平位移为零，按设计目标调整'}
 const required=cylinders.some(row=>{
  const project=(n,e)=>[((n-origin.north)*dn+(e-origin.east)*de)/vt,(-(n-origin.north)*de+(e-origin.east)*dn)/vt]
  const [x0,y0]=project(row.north,row.east),[x1,y1]=project(row.end_north??row.north,row.end_east??row.east)
  if(!(row.radius_m>0)||Math.max(x0,x1)<=0||Math.min(x0,x1)>=vt)return false
  let lo=0,hi=1
  if(Math.abs(x1-x0)>1e-12){const bounds=[-x0/(x1-x0),(vt-x0)/(x1-x0)].sort((a,b)=>a-b);lo=Math.max(lo,bounds[0]);hi=Math.min(hi,bounds[1])}
  if(lo>hi)return false
  const t=Math.abs(y1-y0)>1e-12?Math.min(hi,Math.max(lo,-y0/(y1-y0))):lo
  return Math.abs(y0+t*(y1-y0))<row.radius_m
 })
 return {scene:required?'COLLISION':'DEVIATION',requiresAdjustment:true,reason:required?'水平投影障碍域满足绕障必要性判别条件':'水平投影障碍域不满足绕障必要性判别条件；按设计目标调整'}
}

export function neighborObstacleDomains(tracks=[],radius=5){return tracks.flatMap(track=>(track.points||[]).slice(1).map((b,i)=>{const a=track.points[i];return {name:track.label,north:a.north,east:a.east,end_north:b.north,end_east:b.east,radius_m:radius}}))}
