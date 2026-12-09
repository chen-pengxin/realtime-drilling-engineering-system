import test from 'node:test'
import assert from 'node:assert/strict'
import {createPlotScheduler} from '../src/utils/plotScheduler.js'
import {matchesWorkspaceContext,mergeWorkspaceDraft,restoreReachableTarget,wellPlanningTarget,workspaceLink,sharedWorkspace} from '../src/utils/workspaceDraft.js'

test('plot updates share one frame and never overlap asynchronous renders',async()=>{
 const frames=new Map();let next=0,calls=0,finish
 const scheduler=createPlotScheduler(()=>{calls++;return new Promise(resolve=>finish=resolve)},{requestFrame:f=>{frames.set(++next,f);return next},cancelFrame:id=>frames.delete(id)})
 scheduler.request();scheduler.request();assert.equal(frames.size,1)
 let fn=frames.values().next().value;frames.clear();fn();assert.equal(calls,1)
 scheduler.request();scheduler.request();assert.equal(frames.size,0)
 finish();await new Promise(resolve=>setImmediate(resolve));assert.equal(frames.size,1)
 fn=frames.values().next().value;frames.clear();fn();assert.equal(calls,2)
 scheduler.dispose();finish();await new Promise(resolve=>setImmediate(resolve));assert.equal(frames.size,0)
})
test('disposing a chart cancels its pending work',()=>{
 let frame,removed=false,calls=0
 const scheduler=createPlotScheduler(()=>calls++,{requestFrame:f=>{frame=f;return 1},cancelFrame:()=>removed=true})
 scheduler.request();scheduler.dispose();frame();scheduler.request()
 assert.equal(removed,true);assert.equal(calls,0)
})
test('render completion waits for the queued follow-up and settles on disposal',async()=>{
 let frame,finish,done=false
 const scheduler=createPlotScheduler(()=>new Promise(resolve=>finish=resolve),{requestFrame:f=>{frame=f;return 1},cancelFrame:()=>{}})
 scheduler.request();const idle=scheduler.whenIdle().then(()=>done=true)
 frame();scheduler.request();finish();await new Promise(resolve=>setImmediate(resolve));assert.equal(done,false)
 frame();finish();await idle;assert.equal(done,true)
 scheduler.request();const disposed=scheduler.whenIdle();scheduler.dispose();await disposed
})
test('draft edits preserve parameters and selecting another bore clears old values',()=>{
 const old={wellboreId:1,params:{north:3,solver:'ALL'},segmentConstraints:[{length:12}]}
 assert.deepEqual(mergeWorkspaceDraft(old,{params:{north:4}}),{wellboreId:1,params:{north:4,solver:'ALL'},segmentConstraints:[{length:12}]})
 assert.deepEqual(mergeWorkspaceDraft(old,{wellboreId:2}),{wellboreId:2})
 assert.equal(old.params.north,3)
})
test('workspace inputs restore only for the exact bore and survey version',()=>{
 const draft={wellboreId:4,surveyVersionId:5,designSurveyVersionId:8,params:{north:20}}
 assert.equal(matchesWorkspaceContext(draft,4,5,8),true)
 assert.equal(matchesWorkspaceContext(draft,'4','5','8'),true)
 assert.equal(matchesWorkspaceContext(draft,6,5,8),false)
 assert.equal(matchesWorkspaceContext(draft,4,7,8),false)
 assert.equal(matchesWorkspaceContext(draft,4,5,9),false)
 assert.equal(matchesWorkspaceContext({wellboreId:4,surveyVersionId:5,params:{north:20}},4,5,8),true)
 assert.equal(matchesWorkspaceContext({params:{north:20}},4,5),false)
})
test('the selected well design endpoint overrides shared scenario target coordinates',()=>{
 const scenarioTarget={north:2500000,east:2500000,tvd:2100,inclination:45,azimuth:120}
 const designEnd={north:2558670.099,east:2545882.647,tvd:2158.483296,inclination:73,azimuth:62}
 assert.deepEqual(wellPlanningTarget(designEnd,scenarioTarget),{...scenarioTarget,...designEnd})
 assert.deepEqual(wellPlanningTarget(null,scenarioTarget),scenarioTarget)
})
test('workspace targets beyond the trajectory length budget restore to the well design endpoint',()=>{
 const start={north:2540157.812827,east:2540296.802761,tvd:1098.466754}
 const designEnd={north:2541130.113691,east:2542125.434727,tvd:1884.080405,inclination:75,azimuth:62}
 const stale={north:2500596.744564,east:2501430.903155,tvd:2522.061177,targetInclination:57.608445,targetAzimuth:67.240858}
 const corrected=restoreReachableTarget(stale,start,5800,{north:designEnd.north,east:designEnd.east,tvd:designEnd.tvd,targetInclination:designEnd.inclination,targetAzimuth:designEnd.azimuth})
 assert.equal(corrected.corrected,true)
 assert.equal(corrected.distance>55000,true)
 assert.equal(corrected.value.north,designEnd.north)
 assert.equal(corrected.value.east,designEnd.east)
 assert.equal(corrected.value.tvd,designEnd.tvd)
 assert.equal(corrected.value.targetInclination,designEnd.inclination)
 assert.equal(corrected.value.targetAzimuth,designEnd.azimuth)
 const reachable=restoreReachableTarget({north:designEnd.north,east:designEnd.east,tvd:designEnd.tvd},start,5800,designEnd)
 assert.equal(reachable.corrected,false)
 assert.ok(Math.abs(reachable.distance-2215.0514)<0.001)
})
test('shared links restore explicit engineering context and input values',()=>{
 const draft={params:{north:20,tvd:100,solver:'ALL'},segmentConstraints:[{length_m:[10,100]}]}
 const link=workspaceLink('http://127.0.0.1:5173/drilling/tasks/replanning',{wellGroupId:3,wellboreId:4,surveyVersionId:5,designSurveyVersionId:8,recordKey:'REPLANNING:6',draft})
 const query=Object.fromEntries(new URL(link).searchParams)
 assert.equal(query.wellGroupId,'3');assert.equal(query.surveyVersionId,'5');assert.equal(query.planRecordKey,'REPLANNING:6')
 assert.deepEqual(sharedWorkspace(query),{...draft,designSurveyVersionId:8})
 assert.equal(sharedWorkspace({workspace:'broken'}),null)
})
