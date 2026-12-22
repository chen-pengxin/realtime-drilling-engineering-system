<template><span class="sr-only" aria-live="polite">{{futureRisk?`预测防碰风险 ${riskLabels[futureRisk.level]||'待核验'}`:''}}</span></template>
<script setup>
import {ref,watch,onMounted,onBeforeUnmount,h} from 'vue'
import {useRoute} from 'vue-router'
import {ElMessage,ElMessageBox,ElNotification} from 'element-plus'
import {subscribeAutomation} from '@/utils/automationStream'
import {snapshotChanges,latestUpdateQueue} from '@/utils/drillingUpdates'
import request from '@/utils/request'
import {riskNotificationBatch,notificationTitle,notificationLocation} from '@/utils/riskNotifications'
import {riskLabels} from '@/utils/trajectoryColors'
import {enableCollisionAlarmSound} from '@/utils/realtimeCollision'
import useUserStore from '@/store/modules/user'
import {useDrillingContext} from '../composables/useDrillingContext'
import {useLiveDrilling,clearLiveDrilling} from '../composables/useLiveDrilling'
import {playCollisionAlarm,stopCollisionAlarmSound} from '@/utils/realtimeCollision'
import {createUnreadAlarmSound} from '@/utils/unreadAlarmSound'
import {isEngineeringEvaluationRoute} from '@/utils/engineConfirmation'
import {engineConfirmationOpen} from '../composables/engineConfirmationState'
const route=useRoute(),user=useUserStore(),ctx=useDrillingContext(),live=useLiveDrilling(),{futureRisk}=live
let stopStream;const backendEnabled=()=>ctx.configForm.algorithmDefaults.automation?.enabled!==false
let open=false,disposed=false
const canMonitor=()=>!document.hidden&&!user.demoOnly&&!user.mustChangePassword&&(user.permissions.includes('*:*:*')||user.permissions.includes('drilling:collision:run'))
async function refresh(options={}){if(!disposed&&ctx.wellGroupId.value&&canMonitor()&&isEngineeringEvaluationRoute(route.path))await live.refresh(options)}
const updates=latestUpdateQueue(async update=>{
  if(disposed||Number(update.wellGroupId)!==Number(ctx.wellGroupId.value))return
  if(update.configurationChanged)await ctx.loadWellGroupContext()
  if(disposed||Number(update.wellGroupId)!==Number(ctx.wellGroupId.value))return
  window.dispatchEvent(new CustomEvent('drilling-automation-updated',{detail:update}))
  await refresh()
})
watch(ctx.wellGroupId,()=>{clearLiveDrilling();refresh()})
// Page navigation shares the same live snapshot and in-flight scan. Clearing
// it here used to start concurrent full scans for an unchanged wellbore.
watch(()=>route.path,(path,previous)=>{
  if(!isEngineeringEvaluationRoute(path)&&isEngineeringEvaluationRoute(previous||'')){
    clearLiveDrilling();return
  }
  refresh()
  if(isEngineeringEvaluationRoute(path))loadInbox()
})
function confirmed(event){
  if(!canMonitor())return
  const detail=event?.detail||{}
  const sameWellbore=detail.wellboreId==null||Number(detail.wellboreId)===Number(live.boreId.value)
  const sameField=detail.wellGroupId==null||Number(detail.wellGroupId)===Number(ctx.wellGroupId.value)
  if(sameField&&sameWellbore&&detail.incrementalFrom!=null)
    refresh({force:true,wellboreId:detail.wellboreId,incrementalFrom:detail.incrementalFrom,incrementalTo:detail.incrementalTo})
  else if(sameField)refresh({force:true,wellboreId:detail.wellboreId})
}
let pendingAlarms=[],inboxKey='',inboxLoading=null,inboxRetry,batchTimer,batchEvent=0,pendingRisk=0
const readingNotifications=new Set()
const batchItems=ref([]),batchPending=ref(false),soundBlocked=ref(false),acknowledging=ref(false)
const alarmSound=createUnreadAlarmSound({play:playCollisionAlarm,stop:stopCollisionAlarmSound,onBlocked:value=>{soundBlocked.value=value}})
function ringBatch(){
 const requested=backendEnabled()?batchItems.value.filter(row=>!readingNotifications.has(row.notification_id)):[]
 alarmSound.update(requested,ctx.configForm.algorithmDefaults.prediction?.alarmTone||'TRIPLE')
}
async function loadInbox(){
  const field=ctx.wellGroupId.value
  if(disposed||!field||!backendEnabled())return
  if(inboxLoading)return inboxLoading
  inboxLoading=(async()=>{
    const existingIds=new Set(pendingAlarms.map(row=>row.notification_id))
    const all=[];let afterId=0,remaining=null
    for(;;){
      const result=await request({url:`/api/drilling/well-groups/${field}/automation/notifications`,params:{limit:200,afterId,throughEventId:open?batchEvent:0,allFields:true},silentError:true})
      pendingRisk=Number(result.pending_risk_evaluations||0);if(!open)batchEvent=Number(result.risk_batch_event_id||0)
      const items=result.items||[];if(remaining===null)remaining=Number(result.unread_count??result.total??items.length)
      all.push(...items.slice(0,remaining));remaining-=items.length
      if(items.length<200||remaining<=0)break
      afterId=items.at(-1).notification_id
    }
    const result={items:all}
    if(field===ctx.wellGroupId.value&&!disposed){
      const items=result.items||[],ids=new Set(items.map(row=>row.notification_id));pendingAlarms=[...items,...pendingAlarms.filter(row=>!existingIds.has(row.notification_id)&&!ids.has(row.notification_id))];batchPending.value=pendingRisk>0;batchItems.value=[...pendingAlarms];ringBatch()
      if(open){if(!acknowledging.value){batchItems.value=[...pendingAlarms];if(!pendingAlarms.length)ElMessageBox.close();else ringBatch()}}
      else {clearTimeout(batchTimer);batchTimer=setTimeout(showQueuedAlarms,0)}
      if(pendingRisk>0){clearTimeout(inboxRetry);inboxRetry=setTimeout(loadInbox,500)}
    }
  })().catch(()=>{if(!disposed){clearTimeout(inboxRetry);inboxRetry=setTimeout(loadInbox,2000)}}).finally(()=>{inboxLoading=null})
  return inboxLoading
}
async function showQueuedAlarms(){
  if(open||disposed||!canMonitor()||engineConfirmationOpen.value||!pendingAlarms.some(row=>row.popup_requested))return
  open=true
  batchItems.value=[...pendingAlarms];batchPending.value=pendingRisk>0
  const scope=inboxKey,field=ctx.wellGroupId.value;let acknowledged=false,batch=[]
  try{
    ringBatch()
    const details=()=>{const rows=riskNotificationBatch(batchItems.value);return h('div',{class:'risk-notification-batch',style:'max-height:60vh;overflow:auto'},[
      h('p',`共 ${rows.length} 组告警与提示：实钻防碰 ${rows.filter(r=>r.kind==='ALARM').length} 组，设计／预测防碰 ${rows.filter(r=>r.kind==='NOTICE').length} 组，偏离再规划 ${rows.filter(r=>r.kind==='REPLANNING').length} 组。`),
      ...(soundBlocked.value?[h('p','浏览器尚未允许声音报警；点击页面可启用声音。')]:[]),
      ...(batchPending.value?[h('p',{role:'status'},'后台评价仍在进行，可先确认当前通知；后续新告警将继续提醒。')]:[]),
      ...rows.map((row,index)=>h('section',{style:'padding:10px 0;border-top:1px solid #dcdfe6'},[
        h('strong',`${index+1}. ${notificationTitle(row)} · ${row.levelLabel}`),
        h('p',notificationLocation(row)),
        h('p',`${row.changes.join('、')}${row.latest_status==='RESOLVED'?'；当前已解除':''}`),
        h('p',row.message||'防碰评价发现风险'),
        ...(row.avoidance_md!=null&&row.measured_md!=null&&row.latest_status!=='RESOLVED'?[h('p',`最新测点 ${Number(row.measured_md).toFixed(2)} m，钻头位置 ${Number(row.bit_md).toFixed(2)} m`)]:[]),
        ...(row.alarm_end_md!=null?[h('p',`评价至测深 ${Number(row.alarm_end_md).toFixed(2)} m`)]:[])
      ]))
    ])}
    await ElMessageBox.alert(details,'工程告警与提示',{
      confirmButtonText:'全部已阅',showClose:false,closeOnPressEscape:false,closeOnClickModal:false,customClass:'risk-notification-dialog',
      async beforeClose(action,instance,done){
        if(action!=='confirm'){done();return}
        if(acknowledging.value)return
        acknowledging.value=true;instance.confirmButtonLoading=true;instance.confirmButtonText='正在标记已阅…'
        // Only acknowledge the notifications displayed when the user clicked.
        // Background evaluation and notifications arriving during this save continue independently.
        batch=[...batchItems.value]
        batch.forEach(row=>readingNotifications.add(row.notification_id));ringBatch()
        try{
          const fields=new Map()
          for(const row of batch){const group=row.well_group_id||field;if(!fields.has(group))fields.set(group,[]);fields.get(group).push(row.notification_id)}
          for(const [group,ids] of fields)for(let i=0;i<ids.length;i+=200)await request({url:`/api/drilling/well-groups/${group}/automation/notifications/read-batch`,method:'post',data:{ids:ids.slice(i,i+200)},headers:{repeatSubmit:false},silentError:true})
          acknowledged=true;window.dispatchEvent(new CustomEvent('drilling-notifications-read',{detail:{wellGroupId:field}}));done()
        }catch(error){batch.forEach(row=>readingNotifications.delete(row.notification_id));ringBatch();ElMessage.error(`标记已阅失败：${error?.message||'请稍后重试'}`)}
        finally{acknowledging.value=false;instance.confirmButtonLoading=false;instance.confirmButtonText='全部已阅'}
      }
    })
  }catch{}finally{
    // Drain any earlier inbox response before fetching the post-save unread list.
    if(acknowledged&&inboxLoading)await inboxLoading
    if(acknowledged&&scope===inboxKey){const ids=new Set(batch.map(row=>row.notification_id));pendingAlarms=pendingAlarms.filter(a=>!ids.has(a.notification_id));batchItems.value=[...pendingAlarms];batch.forEach(row=>readingNotifications.delete(row.notification_id));ringBatch()}
    open=false
    if(acknowledged)loadInbox()
  }
}

function bindStream(){
  stopStream?.();stopStream=null
  if(!ctx.wellGroupId.value||user.demoOnly||user.mustChangePassword||!backendEnabled()){alarmSound.update([]);return}
  const field=ctx.wellGroupId.value
  let previousSnapshot=null
  inboxKey=`${user.id||user.name||'session'}.all-fields`;if(!open){pendingAlarms=[];batchEvent=0;pendingRisk=0}
  loadInbox()
  stopStream=subscribeAutomation(field,{
    allFields:true,
    cursorKey:`drilling.alarm.notification.cursor.v2.${inboxKey}`,
    onAlarm(alarm){
      if(disposed||field!==ctx.wellGroupId.value)return
      // Eligibility and transition type were frozen by the backend policy.
      // The durable per-user inbox, rather than this cursor, owns unread data.
      // Deliver the committed event immediately. Inbox refresh is recovery,
      // never a prerequisite for popup/sound latency.
      if(!batchItems.value.some(row=>row.notification_id===alarm.notification_id)){
        pendingAlarms.push(alarm);batchItems.value=[...pendingAlarms];ringBatch();if(engineConfirmationOpen.value&&alarm.popup_requested)ElNotification.warning({title:notificationTitle(alarm),message:notificationLocation(alarm),duration:0});showQueuedAlarms()
      }
      loadInbox()
    },
    onSnapshot(snapshot){
      if(disposed||field!==ctx.wellGroupId.value)return
      const changes=snapshotChanges(previousSnapshot,snapshot)
      previousSnapshot=snapshot
      if(changes){if(changes.resultsChanged)loadInbox();updates.push({wellGroupId:field,...changes})}
    },
    onError(){/* Unread notifications survive any browser cursor or storage loss. */}
  })
}
function unlockSound(){enableCollisionAlarmSound().then(()=>ringBatch()).catch(()=>{})}
function notificationsRead(){loadInbox()}
watch(()=>ctx.configForm.algorithmDefaults.prediction?.alarmTone,ringBatch)
watch([ctx.wellGroupId,()=>ctx.configForm.algorithmDefaults.automation?.enabled],bindStream)
function onVisibilityChange(){if(!document.hidden){refresh();loadInbox();showQueuedAlarms()}}
watch(engineConfirmationOpen,()=>{if(!engineConfirmationOpen.value)showQueuedAlarms()})
onMounted(()=>{bindStream();window.addEventListener('pointerdown',unlockSound);window.addEventListener('drilling-notifications-read',notificationsRead);refresh();document.addEventListener('visibilitychange',onVisibilityChange);window.addEventListener('drilling-engine-confirmed',confirmed);window.addEventListener('drilling-survey-updated',confirmed);window.addEventListener('drilling-survey-version-changed',confirmed);window.addEventListener('drilling-neighbors-changed',confirmed)})
onBeforeUnmount(()=>{disposed=true;alarmSound.dispose();updates.close();clearTimeout(inboxRetry);clearTimeout(batchTimer);stopStream?.();window.removeEventListener('pointerdown',unlockSound);window.removeEventListener('drilling-notifications-read',notificationsRead);document.removeEventListener('visibilitychange',onVisibilityChange);clearLiveDrilling();window.removeEventListener('drilling-engine-confirmed',confirmed);window.removeEventListener('drilling-survey-updated',confirmed);window.removeEventListener('drilling-survey-version-changed',confirmed);window.removeEventListener('drilling-neighbors-changed',confirmed)})
</script>
