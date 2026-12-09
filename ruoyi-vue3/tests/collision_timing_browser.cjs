// Actual anti-collision page logic and Element Plus; workspace/API inputs are isolated.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const output=process.env.DRILLING_TIMING_EVIDENCE||path.resolve(__dirname,'../../.local-runtime/collision-timing-ui-20261202')
const defaults=JSON.parse(fs.readFileSync(path.join(__dirname,'../src/views/drilling/composables/native-defaults.json'),'utf8'))
;(async()=>{
  fs.mkdirSync(output,{recursive:true})
  const hash=JSON.parse(fs.readFileSync(path.join(__dirname,'../node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
  const vue='/node_modules/.vite/deps/vue.js?v='+hash
  const fixture=`import {ref} from ${JSON.stringify(vue)};
const defaults=${JSON.stringify(defaults)};
const t={fieldId:ref(1),boreId:ref(1),versionId:ref(100),result:ref(null),busy:ref(false),inputsLoading:ref(false),dataError:ref(''),title:ref('计时验证'),bore:ref({}),borePath:ref([1]),wellboreOptions:ref([]),versions:ref([{survey_version_id:100,version_no:1}]),detail:ref({reference:{},stations:[]}),design:ref({}),targetPoints:ref([]),baseTrajectories:ref([]),history:ref([{record_id:9,record_key:'COLLISION:9',status:'SUCCESS'}]),historyOpen:ref(false),neighbors:ref([]),selectedNeighbors:ref([{wellbore_id:2,survey_version_id:200}]),configForm:{algorithmDefaults:defaults},label:()=>'',inputIssue:()=>null,referencePayload:()=>({reference_well_id:1,reference_survey_version_id:100,neighbors:[{well_id:2,survey_version_id:200}]}),errorModelPayload:()=>({}),thresholdsPayload:()=>({})};
for(const name of ['loadHistory','loadNeighborDetails','loadDetail','loadBores','saveNeighbors','share','save','rename','showHistory','exportReport'])t[name]=async()=>{};
t.restoreHistory=async()=>{t.result.value={task_id:9,elapsed_seconds:4.109,status:'COMPLETED',timing:{end_to_end_seconds:9.5,scope:'EVENT_TO_TASK_FINISH',recovered_from_history:true},incremental:{}};return {input:{step:1}}};
window.timingFixture=t;export const useTrajectoryTask=()=>t;`
  const workspace=`import {h,ref} from ${JSON.stringify(vue)};export default {setup(p,{slots,expose}){expose({view:ref('details')});return()=>h('div',{style:'display:grid;grid-template-columns:320px minmax(0,520px);gap:24px'},[h('aside',slots.input?.()),h('section',{'data-timing-solutions':''},slots.solutions?.())])}}`
  const frame=`import {h} from ${JSON.stringify(vue)};export default {setup(p,{slots}){return()=>h('main',[h('h2','防碰计时（隔离验证）'),slots.default?.()])}}`
  const noComponent='export default {render:()=>null}'
  const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{font-family:'PingFang SC',sans-serif;margin:16px;} .el-input-number,.el-select{width:100%}</style><div id="app"></div><script type="module">
import {createApp,h} from '${vue}';import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';import Page from '/src/views/drilling/tasks/anticollision/index.vue';
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});const app=createApp({render:()=>h(Page)});app.use(router).use(ElementPlus);await router.push('/drilling/tasks/anticollision');await router.isReady();app.mount('#app');window.timingReady=true;</script></html>`
  const browser=await chromium.launch({headless:true,executablePath:process.env.DRILLING_BROWSER_EXECUTABLE})
  const page=await browser.newPage({viewport:{width:1150,height:1150}})
  const errors=[],unexpected=[],checks=[]
  let network={task_id:7,status:'COMPLETED',neighbor_count:14,candidate_count:14,prefiltered_count:0,min_distance:6,minimum_sf:7.617,elapsed_seconds:4.109,incremental:{reused_blocks:10,recomputed_blocks:2},timing:{mode:'AUTOMATIC',scope:'DATA_RECEIVED_TO_RESULT_COMMIT',end_to_end_seconds:7.2,complete:true,completed_at_epoch_ms:10000,queue_and_upstream_seconds:2,input_preparation_seconds:.5,algorithm_http_seconds:4.3,result_persistence_seconds:.4}}
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/__collision_timing__',r=>r.fulfill({contentType:'text/html',body:html}))
  await page.route('**/src/views/drilling/composables/useTrajectoryTask.js*',r=>r.fulfill({contentType:'application/javascript',body:fixture}))
  await page.route('**/src/views/drilling/layout/EngineeringWorkspace.vue*',r=>r.fulfill({contentType:'application/javascript',body:workspace}))
  await page.route('**/src/views/drilling/layout/DrillingPageFrame.vue*',r=>r.fulfill({contentType:'application/javascript',body:frame}))
  for(const name of ['NeighborSelector','CollisionResults'])await page.route('**/src/views/drilling/layout/'+name+'.vue*',r=>r.fulfill({contentType:'application/javascript',body:noComponent}))
  await page.route('**/dev-api/**',async route=>{
    const url=new URL(route.request().url()),p=url.pathname
    let body
    if(p.endsWith('/automation/latest'))body={survey_version_id:100,network,jobs:[]}
    else if(p.endsWith('/neighbors'))body=[]
    else if(p.endsWith('/versions'))body=[{survey_version_id:100,is_current:1}]
    else if(p.includes('alarm'))body=[]
    else if(p.endsWith('/anti-collision/network-scan'))body={...network,task_id:8,timing:{mode:'MANUAL',scope:'REQUEST_TO_RESULT_COMMIT',end_to_end_seconds:5.3,complete:true,completed_at_epoch_ms:20000,algorithm_http_seconds:4.5,result_persistence_seconds:.2}}
    else {unexpected.push(p);body={}}
    await route.fulfill({json:body})
  })
  try{
    await page.goto(base+'/__collision_timing__');await page.waitForFunction(()=>window.timingReady)
    const pane=page.locator('[data-timing-solutions]')
    const text=()=>pane.innerText()
    await page.evaluate(()=>window.dispatchEvent(new Event('drilling-survey-updated')))
    await page.waitForFunction(()=>document.querySelector('[data-timing-solutions]').innerText.includes('7.200 s'))
    assert.match(await text(),/4\.109 s/);assert.match(await text(),/实时数据接收 → 结果提交/)
    await pane.screenshot({path:path.join(output,'自动更新-端到端耗时.png')})
    checks.push('自动更新展示端到端7.200s及独立算法4.109s，显示计时范围')
    network={...network,timing:{...network.timing,end_to_end_seconds:7.5,completed_at_epoch_ms:11000}}
    await page.evaluate(()=>window.dispatchEvent(new Event('drilling-survey-updated')))
    await page.waitForFunction(()=>document.querySelector('[data-timing-solutions]').innerText.includes('7.500 s'))
    checks.push('相同任务号计时补齐后，自动轮询仍更新显示')
    await page.getByText('耗时明细',{exact:true}).click()
    assert.match(await text(),/2\.000 s/);assert.match(await text(),/4\.300 s/)
    await pane.screenshot({path:path.join(output,'耗时明细.png')})
    checks.push('展示等待、准备、算法调用、提交和本次页面更新耗时')
    await page.getByRole('button',{name:'执行防碰扫描',exact:true}).click()
    await page.waitForFunction(()=>document.querySelector('[data-timing-solutions]').innerText.includes('5.300 s'))
    assert.match(await text(),/手动扫描请求开始 → 结果提交/)
    checks.push('手动扫描使用响应中的完整计时，区分本次页面更新耗时')
    await page.getByRole('button',{name:'查看结果',exact:true}).click()
    await page.waitForFunction(()=>document.querySelector('[data-timing-solutions]').innerText.includes('9.500 s'))
    assert.match(await text(),/历史时间恢复/)
    checks.push('历史恢复保留实测时间区间和历史恢复标识')
    await page.evaluate(()=>{window.timingFixture.result.value={task_id:10,status:'COMPLETED',elapsed_seconds:4.109}})
    await page.waitForFunction(()=>document.querySelector('[data-timing-solutions]').innerText.includes('历史记录未保存完整计时'))
    assert.doesNotMatch(await text(),/— s/)
    checks.push('无可靠时间的旧记录显示未记录，不伪造为算法耗时或0')
    assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
    fs.writeFileSync(path.join(output,'界面检查.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'实际防碰页面脚本和模板，工作区外壳及数据接口隔离，无正式业务数据库写入',checks,errors,unexpected},null,2)+'\n')
    console.log('PASS:',checks.length,'browser checks; no runtime errors or production writes')
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
