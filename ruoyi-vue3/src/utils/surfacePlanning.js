export function surfacePlanningDefaults(config={},kind='CIRCLE'){
 const mode=config.trajectoryMode||'straight-arc'
 let count=Number(config.segmentCount||3)
 if(config.followTargetType!==false&&mode!=='arc'){
  const terminal=['BOX','RECTANGLE'].includes(String(kind).toUpperCase())?config.boxFirstTargetLastSegment||'arc':config.roundTargetLastSegment||'straight'
  const last=n=>((n%2===1)===(mode==='straight-arc'))?'straight':'arc'
  if(last(count)!==terminal)count=[3,4,5].filter(n=>last(n)===terminal).sort((a,b)=>Math.abs(a-count)-Math.abs(b-count))[0]||count
 }
 return {mode,count}
}
