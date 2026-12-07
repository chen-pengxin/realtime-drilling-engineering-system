<template><span class="sr-only" aria-live="polite">{{futureRisk?`预测防碰风险 ${riskLabels[futureRisk.level]||'待核验'}`:''}}</span></template>
<script setup>
import {ref,watch,onMounted,onBeforeUnmount,h} from 'vue'
import {useRoute} from 'vue-router'
import {ElMessageBox} from 'element-plus'
import {subscribeAutomation} from '@/utils/automationStream'
import {snapshotChanges,latestUpdateQueue} from '@/utils/drillingUpdates'
import request from '@/utils/request'
import {riskNotificationBatch,batchHasActualAlarm} from '@/utils/riskNotifications'
import {riskLabels} from '@/utils/trajectoryColors'
import {enableCollisionAlarmSound} from '@/utils/realtimeCollision'
import useUserStore from '@/store/modules/user'
import {useDrillingContext} from '../composables/useDrillingContext'
import {useLiveDrilling,clearLiveDrilling} from '../composables/useLiveDrilling'
import {playCollisionAlarm} from '@/utils/realtimeCollision'
import {isEngineeringEvaluationRoute} from '@/utils/engineConfirmation'
import {engineConfirmationOpen} from '../composables/engineConfirmationState'
const route=useRoute(),user=useUserStore(),ctx=useDrillingContext(),live=useLiveDrilling(),{futureRisk}=live
let stopStream;const backendEnabled=()=>ctx.configForm.algorithmDefaults.automation?.enabled!==false
let open=false,disposed=false
const canMonitor=()=>isEngineeringEvaluationRoute(route.path)&&!document.hidden&&!user.demoOnly&&!user.mustChangePassword&&(user.permissions.includes('*:*:*')||user.permissions.includes('drilling:collision:run'))
async function refresh(options={}){if(!disposed&&ctx.wellGroupId.value&&canMonitor())await live.refresh(options)}
const updates=latestUpdateQueue(async update=>{
  if(disposed||Number(update.wellGroupId)!==Number(ctx.wellGroupId.value))return
  if(update.configurationChanged)await ctx.loadWellGroupContext()
  if(disposed||Number(update.wellGroupId)!==Number(ctx.wellGroupId.value))return
  window.dispatchEvent(new CustomEvent('drilling-automation-updated',{detail:update}))
  await refresh()
})
watch(ctx.wellGroupId,()=>{if(open)ElMessageBox.close();clearLiveDrilling();refresh()})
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
let pendingAlarms=[],inboxKey='',inboxLoading=null,inboxRetry,batchTimer,batchEvent=0,pendingRisk=0,batchRang=false
const batchItems=ref([]),batchPending=ref(false),soundBlocked=ref(false)
function ringBatch(){
 if(!batchRang&&ctx.configForm.algorithmDefaults.prediction?.soundAlarmEnabled&&batchHasActualAlarm(riskNotificationBatch(batchItems.value))){batchRang=true;soundBlocked.value=playCollisionAlarm()===false}
}
async function loadInbox(){
  const field=ctx.wellGroupId.value
  if(disposed||!field||!backendEnabled())return
  if(inboxLoading)return inboxLoading
  inboxLoading=(async()=>{
    const all=[];let afterId=0,remaining=null
    for(;;){
      const result=await request({url:`/api/drilling/well-groups/${field}/automation/notifications`,params:{limit:200,afterId,throughEventId:open?batchEvent:0},silentError:true})
      pendingRisk=Number(result.pending_risk_evaluations||0);if(!open)batchEvent=Number(result.risk_batch_event_id||0)
      const items=result.items||[];if(remaining===null)remaining=Number(result.unread_count??result.total??items.length)
      all.push(...items.slice(0,remaining));remaining-=items.length
      if(items.length<200||remaining<=0)break
      afterId=items.at(-1).notification_id
    }
    const result={items:all}
    if(field===ctx.wellGroupId.value&&!disposed){
      pendingAlarms=result.items||[];batchPending.value=pendingRisk>0
      if(open){batchItems.value=[...pendingAlarms];ringBatch()}
      else {clearTimeout(batchTimer);batchTimer=setTimeout(showQueuedAlarms,500)}
      if(pendingRisk>0){clearTimeout(inboxRetry);inboxRetry=setTimeout(loadInbox,500)}
    }
  })().catch(()=>{if(!disposed){clearTimeout(inboxRetry);inboxRetry=setTimeout(loadInbox,2000)}}).finally(()=>{inboxLoading=null})
  return inboxLoading
}
async function showQueuedAlarms(){
  if(open||disposed||!canMonitor()||engineConfirmationOpen.value||!pendingAlarms.length||!ctx.configForm.algorithmDefaults.prediction?.popupAlarmEnabled)return
  open=true
  batchItems.value=[...pendingAlarms];batchPending.value=pendingRisk>0;batchRang=false;soundBlocked.value=false
  const scope=inboxKey,field=ctx.wellGroupId.value;let acknowledged=false,batch=[]
  try{
    ringBatch()
    const details=()=>{const rows=riskNotificationBatch(batchItems.value);return h('div',{class:'risk-notification-batch',style:'max-height:60vh;overflow:auto'},[
      h('p',`共 ${rows.length} 组井间风险：实钻报警 ${rows.filter(r=>r.kind==='ALARM').length} 组，设计／预测提示 ${rows.filter(r=>r.kind==='NOTICE').length} 组。`),
      ...(soundBlocked.value?[h('p','浏览器尚未允许声音报警；点击页面可启用声音。')]:[]),
      ...(batchPending.value?[h('p',{role:'status'},'正在汇总本批井眼的防碰结果，后续风险将追加在此处。')]:[]),
      ...rows.map((row,index)=>h('section',{style:'padding:10px 0;border-top:1px solid #dcdfe6'},[
        h('strong',`${index+1}. ${row.kind==='ALARM'?'实钻报警':row.alarm_code==='DESIGN_COLLISION_NOTICE'?'设计提示':'预测提示'} · ${row.levelLabel}`),
        h('p',`参考井眼：${row.reference_name||row.reference_wellbore_id}；邻井眼：${row.neighbor_name||row.neighbor_wellbore_id}`),
        h('p',`${row.changes.join('、')}${row.latest_status==='RESOLVED'?'；当前已解除':''}`),
        h('p',row.message||'防碰评价发现风险'),
        ...(row.alarm_end_md!=null?[h('p',`评价至测深 ${Number(row.alarm_end_md).toFixed(2)} m`)]:[])
      ]))
    ])}
    await ElMessageBox.alert(details,'井间防碰报警与提示',{confirmButtonText:'全部已阅',showClose:false,closeOnPressEscape:false,closeOnClickModal:false,customClass:'risk-notification-dialog',beforeClose(action,instance,done){if(action==='confirm'&&batchPending.value)return;done()}})
    batch=[...batchItems.value]
    for(let i=0;i<batch.length;i+=200)await request({url:`/api/drilling/well-groups/${field}/automation/notifications/read-batch`,method:'post',data:{ids:batch.slice(i,i+200).map(row=>row.notification_id)}})
    acknowledged=true
  }catch{}finally{
    if(acknowledged&&scope===inboxKey){const ids=new Set(batch.map(row=>row.notification_id));pendingAlarms=pendingAlarms.filter(a=>!ids.has(a.notification_id))}
    open=false
    if(acknowledged)loadInbox()
  }
}

function bindStream(){
  stopStream?.();stopStream=null
  if(!ctx.wellGroupId.value||user.demoOnly||user.mustChangePassword)return
  const field=ctx.wellGroupId.value
  let previousSnapshot=null
  inboxKey=`${user.id||user.name||'session'}.${field}`;pendingAlarms=[];batchEvent=0;pendingRisk=0;inboxLoading=null
  loadInbox()
  stopStream=subscribeAutomation(field,{
    cursorKey:`drilling.alarm.notification.cursor.v2.${inboxKey}`,
    onAlarm(alarm){
      if(disposed||field!==ctx.wellGroupId.value)return
      const config=ctx.configForm.algorithmDefaults.prediction||{}
      // Eligibility and transition type were frozen by the backend policy.
      // The durable per-user inbox, rather than this cursor, owns unread data.
      if(config.popupAlarmEnabled)loadInbox()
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
function unlockSound(){enableCollisionAlarmSound().catch(()=>{})}
watch([ctx.wellGroupId,()=>ctx.configForm.algorithmDefaults.automation?.enabled],bindStream)
function onVisibilityChange(){if(!document.hidden){refresh();loadInbox();showQueuedAlarms()}}
watch(engineConfirmationOpen,()=>{if(!engineConfirmationOpen.value)showQueuedAlarms()})
onMounted(()=>{bindStream();window.addEventListener('pointerdown',unlockSound,{once:true});refresh();document.addEventListener('visibilitychange',onVisibilityChange);window.addEventListener('drilling-engine-confirmed',confirmed);window.addEventListener('drilling-survey-updated',confirmed);window.addEventListener('drilling-survey-version-changed',confirmed);window.addEventListener('drilling-neighbors-changed',confirmed)})
onBeforeUnmount(()=>{disposed=true;updates.close();clearTimeout(inboxRetry);clearTimeout(batchTimer);stopStream?.();window.removeEventListener('pointerdown',unlockSound);document.removeEventListener('visibilitychange',onVisibilityChange);clearLiveDrilling();window.removeEventListener('drilling-engine-confirmed',confirmed);window.removeEventListener('drilling-survey-updated',confirmed);window.removeEventListener('drilling-survey-version-changed',confirmed);window.removeEventListener('drilling-neighbors-changed',confirmed)})
</script>
