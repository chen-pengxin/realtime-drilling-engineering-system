import {trajectoryCategory} from './trajectoryStyles.js'

export function referenceFocusPoint(trajectories=[]){
  const references=trajectories.filter(t=>trajectoryCategory(t).role==='REFERENCE'&&t.points?.length)
  const track=references.find(t=>trajectoryCategory(t).type==='ACTUAL')||references.find(t=>trajectoryCategory(t).type==='DESIGN')
  return track?.focusPoint||track?.points.at(-1)||null
}

export function centeredRange(range,value){
  if(!Array.isArray(range)||range.length!==2||!Number.isFinite(value))return null
  const half=(Number(range[1])-Number(range[0]))/2
  return [value-half,value+half]
}

// Plotly maps each scene range to [-aspect/2,+aspect/2], including reversed axes.
// Translate eye and center equally so rotation, projection and zoom are retained.
export function focusedCamera(camera,scene,position){
  const next=JSON.parse(JSON.stringify(camera))
  for(const axis of ['x','y','z']){
    const range=scene[axis+'axis'].range,span=range[1]-range[0]
    if(!span||!Number.isFinite(position[axis]))return null
    const target=(position[axis]-(range[0]+range[1])/2)/span*scene.aspectratio[axis]
    const delta=target-(next.center?.[axis]||0)
    next.center||={x:0,y:0,z:0}
    next.center[axis]=target;next.eye[axis]+=delta
  }
  return next
}
