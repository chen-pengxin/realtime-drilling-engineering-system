import {rayHitsTarget,targetRegion} from './targetRegions.js'
// Each scene owns a complete planning snapshot; callers receive fresh objects.
export const planningScenes=[{value:'DEVIATION',label:'偏离'},{value:'COLLISION',label:'防碰'}]
export const normalizeScene=scene=>({BUILD:'DEVIATION',DROP:'DEVIATION',TURN:'DEVIATION',HOLD:'DEVIATION',OBSTACLE:'COLLISION'}[scene]||scene)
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
    if(!saved||!Object.hasOwn(saved,'maxInclinationRateDegPer30m'))p.maxInclinationRateDegPer30m=value==='COLLISION'?8:(p.maxInclinationRateDegPer30m??null)
    if(!saved||!Object.hasOwn(saved,'maxAzimuthRateDegPer30m'))p.maxAzimuthRateDegPer30m=value==='COLLISION'?8:(p.maxAzimuthRateDegPer30m??null)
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
 if(!cylinders.length||vt<1e-9)return {scene:'PENDING',requiresAdjustment:false,reason:'请配置障碍圆柱及非零水平位移靶点'}
 const required=cylinders.some(row=>{const n=row.north-origin.north,e=row.east-origin.east,along=(n*dn+e*de)/vt,lateral=(-n*de+e*dn)/vt;return row.radius_m>0&&along>0&&along<vt&&Math.abs(lateral)<row.radius_m})
 return {scene:required?'COLLISION':'DEVIATION',requiresAdjustment:true,reason:required?'水平投影障碍域满足绕障必要性判别条件':'水平投影障碍域不满足绕障必要性判别条件；按设计目标调整'}
}
