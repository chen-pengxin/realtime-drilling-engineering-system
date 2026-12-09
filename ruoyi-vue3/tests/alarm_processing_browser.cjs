// Actual alarm/replanning pages, workspace and Element Plus in a visible browser.
// All business APIs are intercepted. Fixtures never enter the engineering database.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const out=path.resolve(__dirname,'../../.local-runtime/alarm-processing-20261208/browser')
const defaults=JSON.parse(fs.readFileSync(path.join(__dirname,'../src/views/drilling/composables/native-defaults.json'),'utf8'))
;(async()=>{
 fs.mkdirSync(out,{recursive:true})
 const hash=JSON.parse(fs.readFileSync(path.join(__dirname,'../node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
 const vue='/node_modules/.vite/deps/vue.js?v='+hash
 const browser=await chromium.connectOverCDP(process.env.DRILLING_BROWSER_CDP||'http://127.0.0.1:19223')
 const page=await browser.contexts()[0].newPage(),errors=[],unexpected=[],checks=[],requests=[]
 const well={wellbore_id:31,well_id:21,well_group_id:1,owner_well_group_id:1,block_id:1,block_name:'模拟区块',well_group_name:'模拟井组',well_name:'独立测试井',wellbore_name:'主井眼',engineering_status:'DRILLING',well_status:'DRILLING'}
 const reference={coordinate_system:'LOCAL_ENU',north_reference:'GRID_NORTH',depth_datum:'RKB'}
 const station=i=>({md:i*10,inclination:20,azimuth:0,north:i*3,east:0,tvd:i*9,dogleg:0})
 const actual={survey_version_id:101,well_id:21,wellbore_id:31,trajectory_kind:'ACTUAL',version_no:1,is_active:1,quality_status:'READY',max_md:100,reference,stations:Array.from({length:11},(_,i)=>station(i))}
 const design={...actual,survey_version_id:102,trajectory_kind:'DESIGN',max_md:1200,stations:Array.from({length:121},(_,i)=>station(i))}
 const audit={scene:'DEVIATION',selected_scene:'DEVIATION',requires_adjustment:true,reason:'预测终点法平面偏差超过限值',selection:'TRIGGER'}
 const plan={plan_id:70,status:'SUCCESS',feasible_solution:true,solver_converged:true,solver:'SLSQP',trajectory:[station(10),station(20)],segments:[],constraint_violations:[]}
 let jobStatus='QUEUED',read=false,assessCalls=0,solveCalls=0,workspace={},holdSolve=false,releaseSolve
 const processState=()=>({processing_state:['QUEUED','RUNNING','RETRY'].includes(jobStatus)?'PROCESSING':jobStatus==='SUCCEEDED'?'DONE':'PENDING',can_generate:!['QUEUED','RUNNING','RETRY'].includes(jobStatus),scene_audit:audit,trigger_survey_version_id:101,job_status:jobStatus,...(jobStatus==='SUCCEEDED'?{processing_record_key:'REPLANNING:70',processing_finished_at:'2026-12-08 22:00:00'}:{})})
 const alarm=()=>({record_key:'1',record_id:1,well_group_id:1,well_id:21,reference_wellbore_id:31,wellbore_name:'主井眼',record_type:'DEVIATION_REPLANNING',severity:'YELLOW',title:'预测轨迹偏离设计超过配置限值',status:read?'ACKNOWLEDGED':'OPEN',alarm_status:'OPEN',popup_requested:true,replanning_job_id:7,...processState()})
 page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')console.error('BROWSER',m.text())})
 const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font-family:'PingFang SC',sans-serif;margin:12px}.engineering-workspace{min-width:1050px}.app-container{padding:8px}</style><div id="app"></div><script type="module">
 import {createApp,h} from '${vue}';import {createPinia} from '/node_modules/.vite/deps/pinia.js?v=${hash}';import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';
 import Task from '/src/views/drilling/tasks/replanning/index.vue';import Alerts from '/src/views/drilling/centers/alerts/index.vue';import Monitor from '/src/views/drilling/layout/RealtimeMonitor.vue';import {useDrillingContext} from '/src/views/drilling/composables/useDrillingContext.js';import QuantityInput from '/src/components/QuantityInput/index.vue';import QuantityColumn from '/src/components/QuantityColumn/index.vue';import Pagination from '/src/components/Pagination/index.vue';import RightToolbar from '/src/components/RightToolbar/index.vue';
 window.previousStorage=Object.fromEntries(Object.entries(localStorage));
 const ctx=useDrillingContext();ctx.wellGroupId.value=1;ctx.selectedWellboreId.value=31;ctx.activeWellboreId.value=31;ctx.wellGroups.value=[{well_group_id:1,well_group_name:'模拟井组'}];ctx.wells.value=[{well_id:21,well_name:'独立测试井'}];ctx.currentConfig.value={well_group_id:1,engineering_config_version:1};Object.assign(ctx.configForm,{engineeringConfigVersion:1,algorithmDefaults:${JSON.stringify(defaults)}});
 const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});window.testRouter=router;
 const app=createApp({render:()=>h('main',[h(Monitor),h(router.currentRoute.value.path.includes('replanning')?Task:Alerts,{key:router.currentRoute.value.path,ref:v=>window.pageComponent=v})])});app.use(createPinia()).use(router).use(ElementPlus);app.provide('drillingEmbedded',true);app.component('QuantityInput',QuantityInput).component('QuantityColumn',QuantityColumn).component('Pagination',Pagination).component('RightToolbar',RightToolbar);app.directive('hasPermi',{});app.config.errorHandler=e=>{window.fixtureError=String(e);throw e};await router.push('/drilling/realtime?tab=alerts');await router.isReady();app.mount('#app');window.fixtureReady=true;
 </script></html>`
 await page.route('**/__alarm_processing__',r=>r.fulfill({contentType:'text/html',body:html}))
 await page.route('**/src/store/modules/user.js*',r=>r.fulfill({contentType:'application/javascript',body:"export default ()=>({id:'alarm-processing-fixture',name:'test',permissions:['*:*:*'],roles:['admin'],allowedModules:['alerts','replanning'],demoOnly:false,mustChangePassword:false});"}))
 await page.route('**/src/views/drilling/composables/useLiveDrilling.js*',r=>r.fulfill({contentType:'application/javascript',body:`import {ref} from '${vue}';export const useLiveDrilling=()=>({futureRisk:ref(null),boreId:ref(31),refresh:async()=>{}});export const clearLiveDrilling=()=>{};`}))
 await page.route('**/src/utils/automationStream.js*',r=>r.fulfill({contentType:'application/javascript',body:'export const subscribeAutomation=(field,handlers)=>()=>{};'}))
 await page.route('**/src/utils/realtimeCollision.js*',r=>r.fulfill({contentType:'application/javascript',body:'export const enableCollisionAlarmSound=async()=>{};export const playCollisionAlarm=()=>true;'}))
 await page.route('**/dev-api/**',async route=>{
  const req=route.request(),url=new URL(req.url()),p=url.pathname.replace('/dev-api','');requests.push([req.method(),p])
  let data
  if(p.endsWith('/notifications/read-batch')){read=true;data={read:true}}
  else if(p.endsWith('/notifications'))data={items:read||Number(url.searchParams.get('afterId')||0)>=1?[]:[{notification_id:1,alarm_id:1,alarm_code:'DEVIATION_REPLANNING',reference_wellbore_id:31,reference_name:'独立测试井 / 主井眼',current_level:'YELLOW',message:'预测轨迹偏离设计超过配置限值',transition_type:'INITIAL',latest_status:'OPEN'}],total:read?0:1,pending_risk_evaluations:1,risk_batch_event_id:10}
  else if(p==='/api/drilling/centers/alerts/processing')data=processState()
  else if(p==='/api/drilling/centers/alerts')data={rows:[alarm()],total:1}
  else if(p.endsWith('/workspace/replanning')){if(req.method()==='PUT')workspace=req.postDataJSON();data=workspace}
  else if(p.endsWith('/registry/wellbores'))data=[well]
  else if(p.endsWith('/wellbores/31/versions'))data=[url.searchParams.get('kind')==='DESIGN'?design:actual]
  else if(p.endsWith('/registry/versions/101'))data=actual
  else if(p.endsWith('/registry/versions/102'))data=design
  else if(p.endsWith('/wellbores/31/neighbors'))data=[]
  else if(p.includes('/task-history/')&&decodeURIComponent(p).endsWith('REPLANNING:70'))data={summary:{well_group_id:1,wellbore_id:31,record_type:'REPLANNING'},record:{plan_id:70,result_json:JSON.stringify(plan)}}
  else if(p.includes('/task-history/'))data={rows:[],total:0}
  else if(p.endsWith('/targets')||p.endsWith('/trajectory-target-points'))data=[]
  else if(p.endsWith('/engine/catalog'))data={algorithms:['SLSQP'],trajectory_modes:['arc','arc-straight','straight-arc'],segment_counts:[1,2,3],arc_segment_models:['minimum_curvature','constant_toolface']}
  else if(p.endsWith('/trajectory-plan/assess')){assessCalls++;data={scene_audit:audit}}
  else if(p.endsWith('/trajectory-plan/solve')){solveCalls++;if(holdSolve)await new Promise(resolve=>releaseSolve=resolve);data=plan}
  else {unexpected.push(p);return route.fulfill({status:500,json:{code:500,msg:'unconfigured isolated request'}})}
  await route.fulfill({json:data})
 })
 const state='window.pageComponent.$.setupState'
 const update=async()=>{await page.evaluate(()=>window.dispatchEvent(new CustomEvent('drilling-automation-updated',{detail:{wellGroupId:1,resultsChanged:true}})))}
 const navigate=async query=>page.evaluate(query=>window.testRouter.push({path:'/drilling/tasks/replanning',query}),query)
 try{
  await page.setViewportSize({width:1680,height:1100});await page.goto(base+'/__alarm_processing__');await page.bringToFront();await page.waitForFunction(()=>window.fixtureReady)
  await page.getByRole('button',{name:'全部已阅',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('tbody')?.innerText.includes('已确认'))
  checks.push('弹窗全部已阅保存后，告警记录通知状态立即变为已确认；后台仍有待处理工作')
  assert.equal(await page.getByRole('button',{name:'等待',exact:true}).isDisabled(),true)
  await page.screenshot({path:path.join(out,'alerts-queued.png'),fullPage:true})
  jobStatus='FAILED';await update();await page.getByRole('button',{name:'去处理',exact:true}).click()
  await page.waitForFunction(()=>window.pageComponent?.$?.setupState?.detail?.survey_version_id===101)
  await page.waitForFunction(()=>!window.pageComponent.$.setupState.processingLoading&&!window.pageComponent.$.setupState.task.inputsLoading.value)
  await page.waitForFunction(()=>window.pageComponent.$.setupState.adjustmentRequired)
  assert.equal(await page.getByText('测斜报告',{exact:true}).count(),0)
  checks.push('待处理去处理进入同一井眼和告警的输入页，再规划工作区没有测斜报告')
  await page.getByText('原始方案',{exact:true}).click()
  await page.waitForFunction(()=>document.querySelectorAll('.original-table .el-table__body tbody tr').length===50)
  assert.match(await page.locator('.original-table .el-pagination').innerText(),/121/)
  await page.locator('.original-table .btn-next').click()
  assert.equal((await page.locator('.original-table .el-table__body tbody tr').first().innerText()).split('\n')[0],'51')
  checks.push('原始方案121条分页，默认仅渲染50条；下一页从序号51开始')
  await page.screenshot({path:path.join(out,'original-page-2.png'),fullPage:true})
  const generate=page.getByRole('button',{name:'生成规划方案',exact:true})
  for(const status of ['QUEUED','RUNNING','RETRY']){
   jobStatus=status;await update();await page.waitForFunction(()=>window.pageComponent.$.setupState.processingBlocked)
   assert.equal(await generate.isDisabled(),true)
  }
  checks.push('排队、运行、重试等待均禁用生成按钮，三种状态没有发出求解请求')
  assert.equal(solveCalls,0)
  jobStatus='SUCCEEDED';await update()
  await page.waitForFunction(()=>window.pageComponent.$.setupState.result?.plan_id===70&&window.pageComponent.$.setupState.workspace.leftTab==='solutions')
  await page.screenshot({path:path.join(out,'result-pane.png'),fullPage:true})
  await page.getByRole('tab',{name:'输入与约束',exact:true}).click()
  assert.equal(await generate.isDisabled(),false)
  assert.equal(assessCalls,0)
  checks.push('完成后恢复提交，自动读取告警关联的方案70并切到左侧结果方案，全程未再次请求场景识别')
  await page.evaluate(()=>window.testRouter.push('/drilling/realtime?tab=alerts'))
  await page.getByRole('button',{name:'去查看',exact:true}).click()
  await page.waitForFunction(()=>window.pageComponent?.$?.setupState?.result?.plan_id===70&&window.pageComponent.$.setupState.workspace.leftTab==='solutions')
  checks.push('已处理去查看跳转告警关联的保存结果，左侧直接显示结果方案')
  // Returning to inputs permits a fresh submission after the earlier job ended.
  await page.getByRole('tab',{name:'输入与约束',exact:true}).click()
  holdSolve=true;await generate.click()
  await page.waitForFunction(()=>window.pageComponent.$.setupState.busy)
  assert.equal(await generate.isDisabled(),true);assert.equal(solveCalls,1)
  releaseSolve();holdSolve=false
  await page.waitForFunction(()=>!window.pageComponent.$.setupState.busy)
  checks.push('已结束作业允许重新提交；新求解期间按钮再次锁定，结果返回后解锁')
  assert.deepEqual(unexpected,[]);assert.deepEqual(errors,[])
  fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'实际页面与工作区；业务API隔离；可见浏览器；无正式数据库写入',checks,assessCalls,solveCalls,errors,unexpected,requests},null,2)+'\n')
  console.log('PASS',checks.length,'visible browser checks; errors=0; assessment requests=',assessCalls)
 }finally{
  fs.writeFileSync(path.join(out,'last-state.json'),JSON.stringify({errors,unexpected,requests,body:await page.locator('body').innerText().catch(()=>''),state:await page.evaluate(()=>({ready:window.fixtureReady,error:window.fixtureError})).catch(()=>null)},null,2));
  await page.screenshot({path:path.join(out,'last-state.png'),fullPage:true}).catch(()=>{});
  await page.evaluate(()=>{if(window.previousStorage){localStorage.clear();for(const [key,value]of Object.entries(window.previousStorage))localStorage.setItem(key,value)}}).catch(()=>{})
  await page.close();process.exitCode=errors.length?1:0
 }
 process.exit(process.exitCode||0)
})().catch(e=>{console.error(e);process.exit(1)})
