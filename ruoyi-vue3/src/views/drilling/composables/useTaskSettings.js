import {ref,watch,onBeforeUnmount,nextTick} from 'vue'
import request from '@/utils/request'

const copy=value=>JSON.parse(JSON.stringify(value))
export function mergeTaskSettings(defaults,overrides){
 const result=copy(defaults||{})
 for(const [key,value] of Object.entries(overrides||{})){
  result[key]=value&&typeof value==='object'&&!Array.isArray(value)?mergeTaskSettings(result[key],value):copy(value)
 }
 return result
}

// Settings are separate from geometric drafts and survive survey version changes.
export function useTaskSettings(task,{wellGroupId,boreId,defaults,scene=ref('DEFAULT')}){
 const settings=ref(copy(defaults.value)),ready=ref(false),saving=ref(false),error=ref('')
 let serial=0,hydrating=true,timer,pending,queue=Promise.resolve(),disposed=false
 const scope=()=>[wellGroupId.value,boreId.value,scene.value||'DEFAULT']
 const url=field=>`/api/drilling/well-groups/${field}/registry/task-settings/${task}`
 function flush(){
  clearTimeout(timer)
  if(!pending)return queue
  const item=pending;pending=null
  queue=queue.catch(()=>{}).then(async()=>{
   saving.value=true
   try{await request({url:url(item.scope[0]),method:'put',headers:{repeatSubmit:false},params:{wellboreId:item.scope[1],scene:item.scope[2]},data:item.value,silentError:true});if(item.serial===serial)error.value=''}
   catch(e){if(item.serial===serial)error.value=e.message||'任务配置保存失败';throw e}
   finally{saving.value=false}
  })
  return queue
 }
 watch([wellGroupId,boreId,scene],async()=>{
  flush().catch(()=>{})
  const current=++serial,[field,bore,selectedScene]=scope()
  hydrating=true;ready.value=false;error.value='';settings.value=copy(defaults.value)
  if(!field||!bore)return
  try{
   await queue.catch(()=>{})
   if(disposed||current!==serial)return
   const saved=await request({url:url(field),params:{wellboreId:bore,scene:selectedScene},silentError:true})
   if(disposed||current!==serial)return
   settings.value=mergeTaskSettings(defaults.value,saved)
   await nextTick();if(current===serial){hydrating=false;ready.value=true}
  }catch(e){if(current===serial)error.value=e.message||'任务配置读取失败'}
 },{immediate:true,flush:'sync'})
 watch(settings,()=>{
  if(hydrating||!ready.value||disposed)return
  pending={scope:scope(),value:copy(settings.value),serial}
  clearTimeout(timer);timer=setTimeout(()=>flush().catch(()=>{}),500)
 },{deep:true,flush:'sync'})
 async function save(){
  if(!ready.value)throw new Error(error.value||'任务配置尚未读取完成')
  pending={scope:scope(),value:copy(settings.value),serial};await flush()
 }
 onBeforeUnmount(()=>{flush().catch(()=>{});disposed=true;serial++})
 return {settings,ready,saving,error,save}
}
