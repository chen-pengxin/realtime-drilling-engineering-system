<template><span class="sr-only" aria-live="polite">{{futureRisk?`预测防碰风险 ${futureRisk.level}`:''}}</span></template>
<script setup>
import {watch,onMounted,onBeforeUnmount} from 'vue'
import {useRoute} from 'vue-router'
import {ElMessageBox,ElMessage} from 'element-plus'
import {subscribeAutomation} from '@/utils/automationStream'
import request from '@/utils/request'
import {enableCollisionAlarmSound} from '@/utils/realtimeCollision'
import useUserStore from '@/store/modules/user'
import {useDrillingContext} from '../composables/useDrillingContext'
import {useLiveDrilling,clearLiveDrilling} from '../composables/useLiveDrilling'
import {playCollisionAlarm} from '@/utils/realtimeCollision'
import {isEngineeringEvaluationRoute} from '@/utils/engineConfirmation'
import {engineConfirmationOpen} from '../composables/engineConfirmationState'
const route=useRoute(),user=useUserStore(),ctx=useDrillingContext(),live=useLiveDrilling(),{futureRisk}=live
let stopStream,lastBackendRefresh=0;const backendEnabled=()=>ctx.configForm.algorithmDefaults.automation?.enabled!==false
let timer,open=false,disposed=false
const canMonitor=()=>isEngineeringEvaluationRoute(route.path)&&!document.hidden&&!user.demoOnly&&!user.mustChangePassword&&(user.permissions.includes('*:*:*')||user.permissions.includes('drilling:collision:run'))
async function refresh(options={}){if(backendEnabled()&&!options.force&&Date.now()-lastBackendRefresh<5000)return;lastBackendRefresh=Date.now();if(!disposed&&ctx.fieldId.value&&canMonitor())await live.refresh(options)}
watch(ctx.fieldId,()=>{if(open)ElMessageBox.close();clearLiveDrilling();refresh()})
// Page navigation shares the same live snapshot and in-flight scan. Clearing
// it here used to start concurrent full scans for an unchanged wellbore.
watch(()=>route.path,(path,previous)=>{
  if(!isEngineeringEvaluationRoute(path)&&isEngineeringEvaluationRoute(previous||'')){
    clearLiveDrilling();return
  }
  refresh()
})
function confirmed(event){
  if(!canMonitor())return
  const detail=event?.detail||{}
  const sameWellbore=detail.wellboreId==null||Number(detail.wellboreId)===Number(live.boreId.value)
  const sameField=detail.fieldId==null||Number(detail.fieldId)===Number(ctx.fieldId.value)
  if(sameField&&sameWellbore&&detail.incrementalFrom!=null)
    refresh({force:true,wellboreId:detail.wellboreId,incrementalFrom:detail.incrementalFrom,incrementalTo:detail.incrementalTo})
  else if(sameField)refresh({force:true,wellboreId:detail.wellboreId})
}
let pendingAlarms=[],inboxKey='',soundNotice=false,inboxLoading=null,inboxRetry
function ringAlarm(){
  if(playCollisionAlarm()===false&&!soundNotice){soundNotice=true;ElMessage.warning({message:'浏览器尚未允许声音报警，请点击页面启用声音；弹窗和报警记录仍有效',duration:7000})}
}
async function loadInbox(){
  const field=ctx.fieldId.value
  if(disposed||!field||!backendEnabled())return
  if(inboxLoading)return inboxLoading
  inboxLoading=(async()=>{
    const result=await request({url:`/api/drilling/fields/${field}/automation/notifications`,params:{limit:100},silentError:true})
    if(field===ctx.fieldId.value&&!disposed){pendingAlarms=result.items||[];showQueuedAlarms()}
  })().catch(()=>{if(!disposed){clearTimeout(inboxRetry);inboxRetry=setTimeout(loadInbox,2000)}}).finally(()=>{inboxLoading=null})
  return inboxLoading
}
async function showQueuedAlarms(){
  if(open||disposed||document.hidden||engineConfirmationOpen.value||!pendingAlarms.length||!ctx.configForm.algorithmDefaults.prediction?.popupAlarmEnabled)return
  open=true
  const alarm=pendingAlarms[0],scope=inboxKey,field=ctx.fieldId.value;let acknowledged=false
  try{
    const labels={INITIAL:'首次风险',UPGRADE:'风险升级',DOWNGRADE:'风险降级',RESOLVED:'风险解除'}
    const historical=alarm.latest_status==='RESOLVED'&&alarm.transition_type!=='RESOLVED'
    const message=(historical?'历史通知（当前记录已解除）\n':'')+(alarm.message||'后台检测到防碰状态变化')
    await ElMessageBox.alert(message,labels[alarm.transition_type]||'后台防碰报警',{type:alarm.transition_type==='RESOLVED'?'success':'warning',confirmButtonText:'已阅',closeOnClickModal:false})
    await request({url:`/api/drilling/fields/${field}/automation/notifications/${alarm.notification_id}/read`,method:'post'})
    acknowledged=true
  }catch{}finally{
    if(acknowledged&&scope===inboxKey)pendingAlarms=pendingAlarms.filter(a=>a.notification_id!==alarm.notification_id)
    open=false
    if(acknowledged){if(pendingAlarms.length)showQueuedAlarms();else loadInbox()}
  }
}
function bindStream(){
  stopStream?.();stopStream=null
  if(!ctx.fieldId.value||!backendEnabled()||user.demoOnly||user.mustChangePassword)return
  const field=ctx.fieldId.value
  inboxKey=`${user.id||user.name||'session'}.${field}`;pendingAlarms=[];inboxLoading=null
  loadInbox()
  stopStream=subscribeAutomation(field,{
    cursorKey:`drilling.alarm.notification.cursor.v2.${inboxKey}`,
    onAlarm(alarm){
      if(disposed||field!==ctx.fieldId.value)return
      const config=ctx.configForm.algorithmDefaults.prediction||{}
      // Eligibility and transition type were frozen by the backend policy.
      // The durable per-user inbox, rather than this cursor, owns unread data.
      if(config.soundAlarmEnabled)ringAlarm()
      if(config.popupAlarmEnabled)loadInbox()
    },
    onSnapshot(){loadInbox();refresh({force:true});window.dispatchEvent(new CustomEvent('drilling-automation-updated',{detail:{fieldId:field}}))},
    onError(){/* Unread notifications survive any browser cursor or storage loss. */}
  })
}
function unlockSound(){enableCollisionAlarmSound().catch(()=>{})}
watch([ctx.fieldId,()=>ctx.configForm.algorithmDefaults.automation?.enabled],bindStream)
function onVisibilityChange(){if(!document.hidden){refresh();loadInbox();showQueuedAlarms()}}
watch(engineConfirmationOpen,()=>{if(!engineConfirmationOpen.value)showQueuedAlarms()})
onMounted(()=>{bindStream();window.addEventListener('pointerdown',unlockSound,{once:true});refresh();timer=setInterval(refresh,500);document.addEventListener('visibilitychange',onVisibilityChange);window.addEventListener('drilling-engine-confirmed',confirmed);window.addEventListener('drilling-survey-updated',confirmed);window.addEventListener('drilling-survey-version-changed',confirmed);window.addEventListener('drilling-neighbors-changed',confirmed)})
onBeforeUnmount(()=>{disposed=true;clearTimeout(inboxRetry);stopStream?.();window.removeEventListener('pointerdown',unlockSound);clearInterval(timer);document.removeEventListener('visibilitychange',onVisibilityChange);clearLiveDrilling();window.removeEventListener('drilling-engine-confirmed',confirmed);window.removeEventListener('drilling-survey-updated',confirmed);window.removeEventListener('drilling-survey-version-changed',confirmed);window.removeEventListener('drilling-neighbors-changed',confirmed)})
</script>
