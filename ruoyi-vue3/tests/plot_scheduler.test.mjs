import test from 'node:test'
import assert from 'node:assert/strict'
import {createPlotScheduler} from '../src/utils/plotScheduler.js'
import {mergeWorkspaceDraft,workspaceLink,sharedWorkspace} from '../src/utils/workspaceDraft.js'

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
test('shared links restore explicit engineering context and input values',()=>{
 const draft={params:{north:20,tvd:100,solver:'ALL'},segmentConstraints:[{length_m:[10,100]}]}
 const link=workspaceLink('http://127.0.0.1:5173/drilling/tasks/replanning',{wellGroupId:3,wellboreId:4,surveyVersionId:5,recordKey:'REPLANNING:6',draft})
 const query=Object.fromEntries(new URL(link).searchParams)
 assert.equal(query.wellGroupId,'3');assert.equal(query.surveyVersionId,'5');assert.equal(query.planRecordKey,'REPLANNING:6')
 assert.deepEqual(sharedWorkspace(query),draft)
 assert.equal(sharedWorkspace({workspace:'broken'}),null)
})
