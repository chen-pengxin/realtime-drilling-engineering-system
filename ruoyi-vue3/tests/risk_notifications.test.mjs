import test from 'node:test'
import assert from 'node:assert/strict'
import {riskNotificationBatch,batchHasActualAlarm,notificationKind,notificationTitle,notificationLocation} from '../src/utils/riskNotifications.js'
import {createUnreadAlarmSound} from '../src/utils/unreadAlarmSound.js'
import {localFocusPoints,paddedRange,evaluationTrack} from '../src/utils/trajectoryFocus.js'
import {standardObstacleScene} from '../src/utils/replanningScenarios.js'

test('one batch contains every neighbor and deduplicates pair transitions; only actual risk rings',()=>{
 const base={reference_wellbore_id:1,neighbor_wellbore_id:2,neighbor_trajectory_kind:'ACTUAL',evaluation_scope:'ACTUAL',alarm_code:'ANTI_COLLISION_RISK'}
 const items=[{...base,notification_id:1,transition_type:'INITIAL',current_level:'YELLOW'},{...base,notification_id:2,transition_type:'UPGRADE',current_level:'RED'},{...base,neighbor_wellbore_id:3,evaluation_scope:'DESIGN',alarm_code:'DESIGN_COLLISION_NOTICE',notification_id:3,current_level:'RED'}]
 const rows=riskNotificationBatch(items)
 assert.equal(rows.length,2);assert.equal(rows[0].current_level,'RED');assert.deepEqual(rows[0].notificationIds,[1,2]);assert.equal(rows[1].kind,'NOTICE')
 assert(batchHasActualAlarm(rows));assert(!batchHasActualAlarm([rows[1]]));assert(!batchHasActualAlarm([{...rows[0],latest_status:'RESOLVED'}]))
 assert(!batchHasActualAlarm([{...base,neighbor_trajectory_kind:'DESIGN',current_level:'RED'}]))
 assert(!batchHasActualAlarm([{...base,alarm_code:'DESIGN_COLLISION_NOTICE',current_level:'RED'}]))
})
test('deviation replanning is separate from collision notices and has no neighbor label or collision sound',()=>{
 const deviation={notification_id:1,alarm_code:'DEVIATION_REPLANNING',reference_wellbore_id:1,reference_name:'模拟井眼',evaluation_scope:'PREDICTED',current_level:'YELLOW',transition_type:'INITIAL'}
 const collision={...deviation,notification_id:2,alarm_code:'PREDICTED_COLLISION'}
 assert.equal(notificationKind(deviation),'REPLANNING')
 assert.equal(notificationTitle(deviation),'偏离再规划提示')
 assert.equal(notificationLocation(deviation),'井眼：模拟井眼')
 assert.equal(riskNotificationBatch([deviation,collision]).length,2)
 assert(!batchHasActualAlarm([deviation]))
 assert(!batchHasActualAlarm([{...deviation,evaluation_scope:'ACTUAL'}]))
 assert.equal(notificationLocation(collision),'参考井眼：模拟井眼；邻井眼：未提供')
 assert.equal(notificationTitle({...collision,evaluation_scope:'ACTUAL',alarm_code:'ANTI_COLLISION_RISK'}),'实钻防碰报警')
})
test('identical well pairs in separate fields remain separate notification groups',()=>{
 const base={reference_wellbore_id:1,neighbor_wellbore_id:2,alarm_code:'ANTI_COLLISION_RISK',current_level:'RED'}
 const rows=riskNotificationBatch([{...base,well_group_id:10,notification_id:1},{...base,well_group_id:20,notification_id:2}])
 assert.equal(rows.length,2)
 assert.deepEqual(rows.map(row=>row.notificationIds),[[1],[2]])
 assert.equal(notificationLocation({...base,well_group_name:'井组F',reference_name:'F1',neighbor_name:'F2'}),'井组F · 参考井眼：F1；邻井眼：F2')
})
test('local range uses the changed segment and does not include distant neighbors',()=>{
 const actual={kind:'ACTUAL',points:[{md:0,north:0},{md:1000,north:900}]},planned={kind:'PLANNED',points:[{md:1000,north:900},{md:1050,north:950}]},neighbor={kind:'NEIGHBOR',points:[{md:9000,north:30000}]}
 assert.equal(localFocusPoints([neighbor,actual,planned]),planned.points)
 assert.deepEqual(paddedRange([900,950]),[875,975]);assert.deepEqual(paddedRange([900,950],25,true),[975,875])
 assert.equal(evaluationTrack([neighbor,actual]),actual);assert.equal(evaluationTrack([neighbor,actual,planned],'replanning'),planned)
 const prediction={kind:'PREDICTED',points:[{md:1010},{md:1040}]};assert.equal(evaluationTrack([actual,prediction],'prediction'),prediction)
})
test('standard obstacle necessity keeps strict longitudinal and lateral boundaries',()=>{
 const origin={north:100,east:200},target={north:200,east:200}
 const classify=(north,east)=>standardObstacleScene(origin,target,[{north,east,radius_m:5}]).scene
 assert.equal(classify(150,203),'COLLISION');assert.equal(classify(150,205),'DEVIATION');assert.equal(classify(100,200),'DEVIATION');assert.equal(classify(200,200),'DEVIATION')
})

const {acceptsCollisionDelivery}=await import('../src/utils/collisionTiming.js')
test('a delayed automatic response cannot replace a newer manual evaluation',()=>{
 assert(!acceptsCollisionDelivery({task_id:3281},{task_id:3280}))
 assert(acceptsCollisionDelivery({task_id:3281},{task_id:3282}))
 assert(acceptsCollisionDelivery({task_id:3281},{task_id:3281,input_is_current:false}))
})

const {reviewScopeIdentity}=await import('../src/utils/sourceImport.js')
test('a header-only survey retains the selected wellbore identity before its first association',()=>{
 const selected={wellbore_id:646,well_id:449,well_name:'验收参考井',wellbore_name:'验收参考井眼'}
 assert.equal(reviewScopeIdentity({metadata:{import_scope_type:'WELLBORE',import_scope_wellbore_id:646},neighbor_options:[{wellbore_id:645},selected]}),selected)
 assert.deepEqual(reviewScopeIdentity({metadata:{import_scope_type:'WELLBORE'},neighbor_options:[selected]}),{})
})

test('predicted avoidance is distinguished from a general warning and retains its exact interval',()=>{
 const row={notification_id:9,alarm_code:'PREDICTED_COLLISION',well_group_id:71,reference_wellbore_id:740,neighbor_wellbore_id:732,
   current_level:'RED',transition_type:'INITIAL',alarm_position:'NP',measured_md:580,avoidance_md:615,alarm_end_md:617,sound_requested:true}
 const [notice]=riskNotificationBatch([row])
 assert.equal(notificationTitle(notice),'预测防碰 · 绕障提醒')
 assert.equal(notice.measured_md,580)
 assert.equal(notice.alarm_end_md,617)
 assert.equal(notice.sound_requested,true)
 assert.equal(notificationTitle({...notice,avoidance_md:null}),'预测防碰提示')
 assert.equal(notificationTitle({...notice,latest_status:'RESOLVED'}),'预测防碰提示')
 const [updated]=riskNotificationBatch([row,{...row,notification_id:10,avoidance_md:undefined,transition_type:'DOWNGRADE',current_level:'YELLOW'}])
 assert.equal(notificationTitle(updated),'预测防碰提示')
})

test('a predicted Np obstacle notice with sound_requested plays the configured sound',()=>{
 let plays=0,stops=0,next=0
 const sound=createUnreadAlarmSound({play:()=>{plays++;return true},stop:()=>{stops++},setTimer:()=>++next,clearTimer:()=>{}})
 const [notice]=riskNotificationBatch([{notification_id:31,alarm_code:'PREDICTED_COLLISION',evaluation_scope:'PREDICTED',
   reference_wellbore_id:740,neighbor_wellbore_id:732,transition_type:'INITIAL',current_level:'ORANGE',
   avoidance_md:616,measured_md:580,alarm_end_md:617,sound_requested:true}])
 assert.equal(notificationTitle(notice),'预测防碰 · 绕障提醒')
 assert.equal(sound.update([notice]),true)
 assert.equal(plays,1)
 sound.update([])
 assert.equal(stops,1)
 sound.dispose()
})


test('replanning notices remain popup-eligible but never activate the unread alarm sound',()=>{
 let plays=0,next=0
 const sound=createUnreadAlarmSound({play:()=>{plays++;return true},setTimer:()=>++next,clearTimer:()=>{}})
 const replanning={notification_id:30,alarm_code:'DEVIATION_REPLANNING',popup_requested:true,sound_requested:true}
 assert.equal(replanning.popup_requested,true)
 assert.equal(sound.update([replanning]),true)
 assert.equal(plays,0)
 const alarm={notification_id:31,alarm_code:'PREDICTED_COLLISION',popup_requested:true,sound_requested:true}
 assert.equal(sound.update([replanning,alarm]),true)
 assert.equal(plays,1)
 sound.dispose()
})
