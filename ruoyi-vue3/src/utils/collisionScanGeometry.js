import {evaluationTrack} from './trajectoryFocus.js'

const finite=v=>v!==null&&v!==''&&Number.isFinite(Number(v))
export const scanPairKey=pair=>String(pair?.neighbor_survey_version_id??pair?.neighbor_wellbore_id??pair?.neighbor_well_id??'pair')+(pair?.scan_method?`-method-${pair.scan_method}`:'')
export function scanPoint(value){
 const p=Array.isArray(value)?{north:value[0],east:value[1],tvd:value[2]}:value
 return p&&['north','east','tvd'].every(k=>finite(p[k]))?{north:Number(p.north),east:Number(p.east),tvd:Number(p.tvd)}:null
}
export function nearestScanRow(profile=[],md){
 if(!finite(md))return null
 let result=null,distance=Infinity
 for(const row of profile){if(!finite(row.md))continue;const d=Math.abs(Number(row.md)-Number(md));if(d<distance){distance=d;result=row}}
 return result
}
export function scanSelection(pair,row){
 if(!row||!finite(row.md))return null
 return {...row,pair_key:scanPairKey(pair),neighbor_survey_version_id:pair.neighbor_survey_version_id,neighbor_well_id:pair.neighbor_well_id,reference:scanPoint(row.reference_point),neighbor:scanPoint(row.neighbor_point),md:Number(row.md)}
}
export function scanFrame(trajectories,md){
 const points=evaluationTrack(trajectories,'replanning')?.points||[]
 if(!points.length||!finite(md))return null
 let low=0,high=points.length-1
 while(low<high){const middle=(low+high)>>1;if(Number(points[middle].md)<Number(md))low=middle+1;else high=middle}
 const i=low
 const station=points[i],a=scanPoint(points[Math.max(0,i-1)]),b=scanPoint(points[Math.min(points.length-1,i+1)])
 let inc,azi
 // Interpolate attitude vectors across 0/360 degrees, rather than averaging azimuths.
 const before=points[Math.max(0,i-1)],span=Number(station.md)-Number(before.md),f=span>0?Math.max(0,Math.min(1,(Number(md)-Number(before.md))/span)):1
 const tangent=p=>{if(!finite(p.inclination)||!finite(p.azimuth))return null;const n=Number(p.inclination)*Math.PI/180,z=Number(p.azimuth)*Math.PI/180;return [Math.sin(n)*Math.cos(z),Math.sin(n)*Math.sin(z),Math.cos(n)]}
 const u=tangent(before),v=tangent(station)
 let t
 if(u&&v){const dogleg=Math.acos(Math.max(-1,Math.min(1,u.reduce((sum,x,k)=>sum+x*v[k],0)))),sin=Math.sin(dogleg);t=Math.abs(sin)>1e-8?u.map((x,k)=>(Math.sin((1-f)*dogleg)*x+Math.sin(f*dogleg)*v[k])/sin):u.map((x,k)=>x*(1-f)+v[k]*f)}
 else t=a&&b?[b.north-a.north,b.east-a.east,b.tvd-a.tvd]:null
 if(!t||Math.hypot(...t)<1e-10)return null
 const norm=Math.hypot(...t);t=t.map(x=>x/norm);inc=Math.acos(Math.max(-1,Math.min(1,t[2])));azi=Math.hypot(t[0],t[1])<1e-8?0:Math.atan2(t[1],t[0])
 // Looking downhole: +right, +high side. For vertical holes +high = grid north.
 return {right:[-Math.sin(azi),Math.cos(azi),0],high:[Math.cos(inc)*Math.cos(azi),Math.cos(inc)*Math.sin(azi),-Math.sin(inc)],tangent:t}
}
export function cylinderOffset(row,frame){
 const a=scanPoint(row?.reference_point),b=scanPoint(row?.neighbor_point)
 if(!a||!b||!frame)return null
 const delta=[b.north-a.north,b.east-a.east,b.tvd-a.tvd],dot=v=>v.reduce((sum,x,i)=>sum+x*delta[i],0)
 return {right:dot(frame.right),high:dot(frame.high),axial:dot(frame.tangent)}
}
export function cylinderRadii(row,thresholds={}){
 const spacing=thresholds.redDistance??thresholds.red_distance
 const envelope=finite(row?.error_envelope_radius)&&Number(row.error_envelope_radius)>=0?Number(row.error_envelope_radius):null
 const sf=thresholds.redSf??thresholds.red_sf
 // Ellipsoid tangent-plane metrics are directional; they must not be re-labelled
 // as a physical radial safety cylinder. Draw only the configured spacing there.
 const radial=!['ellipsoid_scaling','ellipsoid_distance'].includes(row?.sf_calculation_method)&&row?.reference_radius_method!=='ellipsoid_contact_support'&&!String(row?.reference_radius_method||'').includes('ellipsoid_distance')&&!String(row?.neighbor_radius_method||'').includes('ellipsoid_distance')
 const wall=finite(row?.center_distance)&&finite(row?.distance_d)?Math.max(0,Number(row.center_distance)-Number(row.distance_d)):null
 return {spacing:finite(spacing)&&Number(spacing)>0?Number(spacing):null,envelope:radial?envelope:null,safety:radial&&envelope!==null&&wall!==null&&finite(sf)?Math.max(Number(spacing)||0,wall+envelope*Number(sf)):null}
}

// Travel the local normal frame along the reference well. Keep every scan row
// and null gaps, so incomplete geometry cannot join unrelated path sections.
export function cylinderCurve(profile=[],trajectories=[],frameFor=md=>scanFrame(trajectories,md)){
 return profile.map(row=>{const offset=cylinderOffset(row,frameFor(row.md));return offset?{row,radius:Math.hypot(offset.right,offset.high),angle:(Math.atan2(offset.right,offset.high)*180/Math.PI+360)%360}:null})
}

export function cylinderLabelIndices(curve=[],limit=8){
 const result=new Set(),valid=curve.map((v,i)=>v?{v,i}:null).filter(Boolean)
 if(!valid.length)return result
 const maxRadius=valid.reduce((r,{v})=>Math.max(r,v.radius),0),distance=Math.max(maxRadius*.075,1e-6),placed=[]
 const every=Math.max(1,Math.ceil(valid.length/limit))
 for(let j=0;j<valid.length;j+=every){const {v,i}=valid[j],a=v.angle*Math.PI/180,p=[v.radius*Math.sin(a),v.radius*Math.cos(a)];if(placed.every(q=>Math.hypot(q[0]-p[0],q[1]-p[1])>=distance)){result.add(i);placed.push(p)}}
 return result
}
