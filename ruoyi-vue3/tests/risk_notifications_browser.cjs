// Actual RealtimeMonitor and Element Plus; isolated inbox responses, no database writes.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const output=process.env.DRILLING_RISK_EVIDENCE||path.resolve(__dirname,'../../.local-runtime/risk-acknowledgement-20261208')

;(async()=>{
  fs.mkdirSync(output,{recursive:true})
  const hash=JSON.parse(fs.readFileSync(path.join(__dirname,'../node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
  const vue='/node_modules/.vite/deps/vue.js?v='+hash
  const browser=process.env.DRILLING_BROWSER_CDP?await chromium.connectOverCDP(process.env.DRILLING_BROWSER_CDP):await chromium.launch({headless:true})
  const context=process.env.DRILLING_BROWSER_CDP?browser.contexts()[0]:await browser.newContext()
  const page=await context.newPage()
  const errors=[],checks=[],requests=[],receipts=new Set()
  let pending=1,items=[],failSave=false,holdSave=false,releaseSave,saveEntered
  const row=(id,code='DEVIATION_REPLANNING')=>({notification_id:id,alarm_id:id,alarm_code:code,reference_wellbore_id:1,reference_name:'模拟测试井眼',neighbor_wellbore_id:code==='DEVIATION_REPLANNING'?null:2,neighbor_name:code==='DEVIATION_REPLANNING'?null:'模拟邻井眼',evaluation_scope:code==='ANTI_COLLISION_RISK'?'ACTUAL':'PREDICTED',current_level:'YELLOW',transition_type:'INITIAL',message:code==='DEVIATION_REPLANNING'?'预测轨迹偏离设计超过配置限值，已触发自动再规划':'井间防碰风险达到配置限值',latest_status:'OPEN'})
  page.on('pageerror',e=>errors.push(String(e)))
  const contextFixture=`import {ref,reactive} from '${vue}';
const context={wellGroupId:ref(1),configForm:reactive({algorithmDefaults:{automation:{enabled:true},prediction:{popupAlarmEnabled:true,soundAlarmEnabled:true}}}),loadWellGroupContext:async()=>{}};
window.riskTest={context,soundCount:0};export const useDrillingContext=()=>context;`
  const liveFixture=`import {ref} from '${vue}';const live={futureRisk:ref(null),boreId:ref(1),refresh:async()=>{}};export const useLiveDrilling=()=>live;export const clearLiveDrilling=()=>{};`
  const streamFixture=`export const subscribeAutomation=(field,handlers)=>{window.riskTest.handlers=handlers;return()=>{}};`
  const userFixture=`export default ()=>({id:1,name:'test',permissions:['*:*:*'],demoOnly:false,mustChangePassword:false});`
  const soundFixture=`export const enableCollisionAlarmSound=async()=>{};export const playCollisionAlarm=()=>{window.riskTest.soundCount++;return true};`
  const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font-family:'PingFang SC',sans-serif;margin:24px}</style><main><h1>告警通知交互验证</h1><p>独立模拟通知，不写入工程数据。</p><div id="app"></div></main><script type="module">
import {createApp,h} from '${vue}';import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';import Monitor from '/src/views/drilling/layout/RealtimeMonitor.vue';
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});const app=createApp({render:()=>h(Monitor)});app.use(router).use(ElementPlus);await router.push('/drilling/realtime');await router.isReady();app.mount('#app');window.riskReady=true;</script></html>`
  await page.route('**/__risk_acknowledgement__',r=>r.fulfill({contentType:'text/html',body:html}))
  for(const [module,body] of [
    ['views/drilling/composables/useDrillingContext.js',contextFixture],
    ['views/drilling/composables/useLiveDrilling.js',liveFixture],
    ['utils/automationStream.js',streamFixture],['store/modules/user.js',userFixture],['utils/realtimeCollision.js',soundFixture]
  ])await page.route(`**/src/${module}*`,r=>r.fulfill({contentType:'application/javascript',body}))
  if(process.env.DRILLING_RISK_MONITOR_SOURCE){
    const source=fs.readFileSync(process.env.DRILLING_RISK_MONITOR_SOURCE,'utf8')
    await page.route('**/src/views/drilling/layout/RealtimeMonitor.vue*',r=>r.fulfill({contentType:'application/javascript',body:source}))
  }
  await page.route('**/dev-api/**',async route=>{
    const request=route.request(),url=new URL(request.url())
    if(url.pathname.endsWith('/notifications/read-batch')){
      const ids=request.postDataJSON().ids;requests.push(ids);saveEntered?.()
      if(holdSave)await new Promise(resolve=>{releaseSave=resolve})
      if(failSave)return route.fulfill({json:{code:500,msg:'通知保存暂时不可用'}})
      ids.forEach(id=>receipts.add(id))
      return route.fulfill({json:{read:true}})
    }
    if(url.pathname.endsWith('/notifications')){
      const unread=items.filter(row=>!receipts.has(row.notification_id))
      return route.fulfill({json:{items:unread.filter(row=>row.notification_id>Number(url.searchParams.get('afterId')||0)).slice(0,200),total:unread.length,pending_risk_evaluations:pending,risk_batch_event_id:10}})
    }
    throw Error('Unexpected request: '+url.pathname)
  })
  const open=async()=>{await page.goto(base+'/__risk_acknowledgement__');await page.bringToFront();await page.waitForFunction(()=>window.riskReady);await page.locator('.risk-notification-dialog').waitFor({state:'visible'})}
  const notify=()=>page.evaluate(()=>window.riskTest.handlers.onAlarm({}))
  const close=()=>page.locator('.risk-notification-dialog').waitFor({state:'hidden',timeout:8000})
  const confirm=()=>page.getByRole('button',{name:'全部已阅',exact:true}).click()
  try{
    items=[row(1)];await open()
    if(process.env.DRILLING_RISK_EXPECT_BLOCKED){
      await confirm();await page.waitForTimeout(800)
      assert.equal(requests.length,0);assert(await page.locator('.risk-notification-dialog').isVisible())
      checks.push('旧代码在pending_risk_evaluations=1时点击全部已阅，没有发出保存请求，弹窗仍可见')
    }else{
      const text=await page.locator('.risk-notification-dialog').innerText()
      assert.match(text,/偏离再规划提示/);assert.doesNotMatch(text,/undefined|邻井眼：|预测提示 ·/)
      assert.equal(await page.evaluate(()=>window.riskTest.soundCount),0)
      await page.screenshot({path:path.join(output,'pending-notification.png')})
      await confirm();await close();assert.deepEqual(requests,[[1]]);assert(receipts.has(1))
      checks.push('后台仍有任务时可以标记已阅；偏离提示无邻井字段且不触发防碰声音')
      await page.reload();await page.waitForFunction(()=>window.riskReady);await page.waitForTimeout(1000)
      assert.equal(await page.locator('.risk-notification-dialog:visible').count(),0)
      checks.push('重新加载后已阅通知不再弹出')

      items.push(row(2,'PREDICTED_COLLISION'));failSave=true;await notify()
      await page.locator('.risk-notification-dialog').waitFor({state:'visible'});await confirm()
      await page.getByText('标记已阅失败：通知保存暂时不可用',{exact:true}).waitFor()
      assert(await page.locator('.risk-notification-dialog').isVisible());assert(!receipts.has(2))
      failSave=false;await confirm();await close();assert(receipts.has(2))
      checks.push('保存失败时保留弹窗并显示错误；重试成功后关闭')

      items.push(row(3,'ANTI_COLLISION_RISK'));holdSave=true;await notify()
      await page.locator('.risk-notification-dialog').waitFor({state:'visible'})
      assert.match(await page.locator('.risk-notification-dialog').innerText(),/实钻防碰报警/)
      const entered=new Promise(resolve=>{saveEntered=resolve})
      await confirm();await entered
      assert.match(await page.getByRole('button',{name:'正在标记已阅…'}).innerText(),/正在标记已阅/)
      items.push(row(4));await notify();await page.waitForTimeout(600)
      assert.doesNotMatch(await page.locator('.risk-notification-dialog').innerText(),/偏离再规划提示/)
      holdSave=false;releaseSave();await page.waitForFunction(()=>document.querySelector('.risk-notification-dialog')?.innerText.includes('偏离再规划提示'))
      assert(receipts.has(3));assert(!receipts.has(4));assert.equal(requests.filter(ids=>ids.includes(3)).length,1)
      await confirm();await close();assert(receipts.has(4))
      checks.push('保存期间显示进度并冻结已展示内容；新到通知保持未读并在随后弹窗提醒')
      assert.equal(await page.evaluate(()=>window.riskTest.soundCount),1)
      checks.push('实钻防碰触发一次声音；预测防碰与偏离提示不触发防碰声音')

      pending=0;items=Array.from({length:205},(_,i)=>row(1000+i));await notify()
      await page.locator('.risk-notification-dialog').waitFor({state:'visible'});await confirm();await close()
      assert.deepEqual(requests.slice(-2).map(ids=>ids.length),[200,5]);assert(items.every(row=>receipts.has(row.notification_id)))
      checks.push('205条通知完整分页读取并按200+5批次标记，后台无任务时同样正常')
      await page.screenshot({path:path.join(output,'acknowledged.png')})
    }
    assert.deepEqual(errors,[])
    fs.writeFileSync(path.join(output,process.env.DRILLING_RISK_EXPECT_BLOCKED?'before.json':'browser-checks.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'实际RealtimeMonitor和Element Plus，独立模拟接口响应，无数据库写入',checks,errors,readRequestCount:requests.length},null,2)+'\n')
    console.log('PASS:',checks.length,'browser checks')
  }finally{
    await page.close()
    if(!process.env.DRILLING_BROWSER_CDP)await browser.close()
  }
})().then(()=>process.exit(0),error=>{console.error(error);process.exit(1)})
