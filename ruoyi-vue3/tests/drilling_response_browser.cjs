// Production replanning page and native solver, with isolated in-memory sources.
// All /dev-api requests are intercepted; no business database is accessed.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {spawn}=require('node:child_process')
const root=path.resolve(__dirname,'../..'),base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const out=path.join(root,'docs/evidence/engineering-audit-20261207/response')
fs.mkdirSync(out,{recursive:true})
class CDP {
  constructor(ws){this.ws=ws;this.id=0;this.pending=new Map();this.listeners=new Map();ws.onmessage=event=>{const data=JSON.parse(event.data);if(data.id){const p=this.pending.get(data.id);this.pending.delete(data.id);data.error?p?.reject(Error(data.error.message)):p?.resolve(data.result)}else for(const f of this.listeners.get(data.method)||[])f(data.params)}}
  static async connect(url){const ws=new WebSocket(url);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject});return new CDP(ws)}
  send(method,params={}){return new Promise((resolve,reject)=>{const id=++this.id;this.pending.set(id,{resolve,reject});this.ws.send(JSON.stringify({id,method,params}))})}
  on(method,listener){this.listeners.set(method,[...(this.listeners.get(method)||[]),listener])}
  async evaluate(expression){const r=await this.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text+': '+r.exceptionDetails.exception?.description);return r.result.value}
  async until(expression,timeout=30000){const end=Date.now()+timeout;while(Date.now()<end){try{if(await this.evaluate(expression))return}catch{}await new Promise(r=>setTimeout(r,150))}throw Error('Timed out: '+expression)}
}
function nativeSolve(payload){return new Promise((resolve,reject)=>{
  const source=`import sys,json\nfrom app.tasks.replanning.worker import calculate\np=json.load(sys.stdin)\nfor key in ('obstacle_versions','current_survey_version_id'):p.pop(key,None)\np['native_options']['design_adjustment']=True\np['native_options'].update(surface_start=True,initial_vertical_enabled=True,initial_vertical_minimum_m=300)\njson.dump(calculate(p),sys.stdout,allow_nan=False)\n`
  const child=spawn(path.join(root,'algorithm-server/.venv/bin/python'),['-c',source],{cwd:root,env:{...process.env,PYTHONPATH:path.join(root,'algorithm-server')}})
  let output='',errors='';child.stdout.on('data',b=>output+=b);child.stderr.on('data',b=>errors+=b);child.on('exit',code=>{fs.writeFileSync(path.join(out,'browser-solver.log'),errors);if(code)return reject(Error(errors));try{resolve(JSON.parse(output))}catch(e){reject(Error(output+'\n'+errors))}});child.stdin.end(JSON.stringify(payload))
})}
let checkPage
async function cleanup(){if(!checkPage)return;try{await checkPage.evaluate(`if(window.previousStorage){localStorage.clear();for(const [k,v] of Object.entries(window.previousStorage))localStorage.setItem(k,v)}`);await checkPage.send('Page.navigate',{url:'about:blank'})}finally{checkPage.ws.close()}}
;(async()=>{
  const hash=JSON.parse(fs.readFileSync(path.join(root,'ruoyi-vue3/node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
  const source=await(await fetch(base+'/src/views/drilling/tasks/replanning/index.vue')).text()
  const taskModule=source.match(/from\s*['"]([^'"]*useTrajectoryTask\.js[^'"]*)['"]/)[1]
  const taskSource=await(await fetch(new URL(taskModule,base))).text()
  const contextUrl=taskSource.match(/from\s*['"]([^'"]*useDrillingContext\.js[^'"]*)['"]/)[1]
  const defaults=JSON.parse(fs.readFileSync(path.join(root,'ruoyi-vue3/src/views/drilling/composables/native-defaults.json'),'utf8'))
  const profile=defaults.planning
  profile.solver='SLSQP';profile.maxDoglegDegPer30m=3;profile.slidingCurvatureDegPer30m=10;profile.compositeCurvatureDegPer30m=1
  profile.maxSegmentLength=3000;profile.targetToleranceM=.5;profile.surfaceDefaults.maxSegmentLengthM=3000
  profile.scenarios={DEVIATION:{...profile,scenarios:undefined}}
  const radius=30/(3*Math.PI/180),angle=60*Math.PI/180
  const endpoint={md:1500,inclination:60,azimuth:0,north:radius*(1-Math.cos(angle))+500*Math.sin(angle),east:0,tvd:400+radius*Math.sin(angle)+500*Math.cos(angle)}
  const well={wellbore_id:31,well_id:21,field_id:1,owner_field_id:1,block_id:1,block_name:'模拟区块',field_name:'模拟井场',well_name:'比例求解井',wellbore_name:'主井眼',design_version_id:101,engineering_status:'PLANNED',well_status:'PLANNED'}
  const version={survey_version_id:101,well_id:21,wellbore_id:31,trajectory_kind:'DESIGN',version_no:1,is_active:1,quality_status:'READY',max_md:1500,reference:{},stations:[{md:0,inclination:0,azimuth:0,north:0,east:0,tvd:0},endpoint]}
  const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:0;font-family:sans-serif}#app{height:100vh}</style><div id="app"></div><script type="module">
  import {createApp,h} from '/node_modules/.vite/deps/vue.js?v=${hash}';import {createPinia} from '/node_modules/.vite/deps/pinia.js?v=${hash}';import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';
  import Task from '/src/views/drilling/tasks/replanning/index.vue';import QuantityInput from '/src/components/QuantityInput/index.vue';import QuantityColumn from '/src/components/QuantityColumn/index.vue';import ResizableDialog from '/src/components/ResizableDialog.vue';
  import {useDrillingContext} from ${JSON.stringify(contextUrl)};import useUserStore from '/src/store/modules/user.js';
  window.previousStorage=Object.fromEntries(Object.entries(localStorage));localStorage.setItem('drilling.activeWellboreId','31');const context=useDrillingContext();context.fieldId.value=1;context.selectedWellboreId.value=31;
  Object.assign(context.configForm,{engineeringConfigVersion:1,algorithmDefaults:${JSON.stringify(defaults)}});context.currentConfig.value={engineering_config_version:1};context.fields.value=[{field_id:1,field_name:'模拟井场'}];
  const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});const app=createApp({render:()=>h(Task,{ref:v=>window.taskComponent=v})});app.use(createPinia()).use(ElementPlus).use(router);const user=useUserStore();user.id='drilling-ratio-fixture';user.permissions=['*:*:*'];user.roles=['admin'];
  app.component('QuantityInput',QuantityInput).component('QuantityColumn',QuantityColumn).component('ResizableDialog',ResizableDialog);app.directive('hasPermi',{});await router.push('/drilling/replanning?wellboreId=31');await router.isReady();app.mount('#app');window.fixtureReady=true;
  </script></html>`
  const target=await(await fetch('http://127.0.0.1:19223/json/new?about:blank',{method:'PUT'})).json()
  const page=await CDP.connect(target.webSocketDebuggerUrl),errors=[],unexpected=[],requests=[]
  checkPage=page
  let result=null,solvePayload=null,workspace={}
  page.on('Runtime.consoleAPICalled',p=>{if(p.type==='error')console.error('CONSOLE',p.args.map(a=>a.value||a.description).join(' '))})
  page.on('Runtime.exceptionThrown',p=>errors.push(p.exceptionDetails.exception?.description||p.exceptionDetails.text))
  page.on('Fetch.requestPaused',async p=>{
    const fulfill=async(data,type='application/json',status=200)=>page.send('Fetch.fulfillRequest',{requestId:p.requestId,responseCode:status,responseHeaders:[{name:'Content-Type',value:type}],body:Buffer.from(typeof data==='string'?data:JSON.stringify(data)).toString('base64')})
    try{
      const url=new URL(p.request.url),endpoint=url.pathname.replace('/dev-api','');requests.push([p.request.method,endpoint])
      if(endpoint==='/__drilling_response_check__')return await fulfill(html,'text/html')
      if(endpoint==='/api/algorithm/trajectory-plan/solve'){
        solvePayload=JSON.parse(p.request.postData);result=await nativeSolve(solvePayload);return await fulfill(result)
      }
      if(endpoint.endsWith('/workspace/replanning')){if(p.request.method==='PUT')workspace=JSON.parse(p.request.postData);return await fulfill(workspace)}
      if(endpoint.endsWith('/registry/wellbores'))return await fulfill([well])
      if(endpoint.endsWith('/wellbores/31/versions'))return await fulfill([version])
      if(endpoint.endsWith('/registry/versions/101'))return await fulfill(version)
      if(endpoint.endsWith('/wellbores/31/neighbors'))return await fulfill([])
      if(endpoint.includes('/task-history/'))return await fulfill({rows:[],total:0})
      if(endpoint.endsWith('/wells')||endpoint.endsWith('/files'))return await fulfill([])
      if(endpoint.endsWith('/targets')||endpoint.endsWith('/trajectory-target-points'))return await fulfill([])
      if(endpoint==='/api/algorithm/engine/catalog')return await fulfill({algorithms:['SLSQP'],trajectory_modes:['arc','arc-straight','straight-arc'],segment_counts:[1,2,3,4,5],arc_segment_models:['minimum_curvature','constant_toolface']})
      if(endpoint==='/api/drilling/library/tree')return await fulfill([])
      if(endpoint.endsWith('/configs/current'))return await fulfill({field_id:1,engineering_config_version:1,algorithm_defaults_json:JSON.stringify(defaults)})
      if(endpoint.endsWith('/registry/engine-confirmation'))return await fulfill({confirmed:true,status:'CONFIRMED'})
      unexpected.push(endpoint);await fulfill({code:500,msg:'未配置的隔离测试请求'},'application/json',500)
    }catch(e){errors.push(String(e));await fulfill({code:500,msg:String(e)},'application/json',500)}
  })
  await page.send('Runtime.enable');await page.send('Page.enable');await page.send('Emulation.setDeviceMetricsOverride',{width:1600,height:1050,deviceScaleFactor:1,mobile:false})
  await page.send('Fetch.enable',{patterns:[{urlPattern:'*__drilling_response_check__*'},{urlPattern:'*/dev-api/*'}]})
  await page.send('Page.navigate',{url:base+'/__drilling_response_check__'})
  await page.until('window.fixtureReady&&window.taskComponent?.$?.setupState?.detail?.survey_version_id===101')
  const state='window.taskComponent.$.setupState'
  await page.until(`${state}.adjustmentRequired&&!${state}.task.inputsLoading.value`)
  assert.equal(await page.evaluate(`${state}.form.slidingCurvature`),10)
  assert.equal(await page.evaluate(`${state}.form.compositeCurvature`),1)
  await page.evaluate(`document.querySelector('.drilling-response-settings').scrollIntoView({block:'center'})`)
  const setInput=async(index,value)=>{await page.evaluate(`(()=>{const e=document.querySelectorAll('.drilling-response-settings input')[${index}];e.focus();e.select()})()`);await page.send('Input.insertText',{text:String(value)});await page.evaluate(`document.querySelectorAll('.drilling-response-settings input')[${index}].blur()`)}
  await setInput(0,11)
  await page.until(`${state}.form.slidingCurvature===11`)
  await setInput(0,10)
  await page.until(`${state}.form.slidingCurvature===10`)
  const settingsShot=await page.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(out,'browser-settings.png'),Buffer.from(settingsShot.data,'base64'))
  await page.evaluate(`(()=>{const e=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='生成规划方案');if(e.disabled)throw Error('求解按钮禁用');e.click()})()`)
  await page.until(`${state}.result?.segments?.length>0&&!${state}.busy`,90000)
  assert.ok(result.feasible_solution,result.constraint_violations?.join(';'))
  assert.equal(solvePayload.sliding_curvature_deg_per_30m,10);assert.equal(solvePayload.composite_curvature_deg_per_30m,1)
  assert.equal(solvePayload.max_dogleg_deg_per_30m,3)
  for(const s of result.segments){if(s.type==='直线'){assert.equal(s.sliding_ratio,0);assert.equal(s.composite_ratio,1)}else assert.ok(Math.abs(s.sliding_ratio*10+s.composite_ratio-s.dogleg)<1e-8);assert.ok(Math.abs(s.sliding_ratio+s.composite_ratio-1)<1e-8)}
  assert.equal(result.drilling_response_audit.stage,'POST_PLANNING')
  assert.ok(!('drilling_response' in result.solver_metadata.configuration))
  await page.until(`${state}.result.drilling_response_audit.passed`)
  await page.evaluate(`(()=>{[...document.querySelectorAll('[role=tab]')].find(e=>e.textContent==='结果方案').click();const e=document.querySelectorAll('.segment-results .el-collapse-item__header')[1];e?.click();e?.scrollIntoView({block:'center'})})()`)
  await new Promise(r=>setTimeout(r,700))
  const screenshot=await page.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(out,'browser-result.png'),Buffer.from(screenshot.data,'base64'))
  fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:result.status,feasible:result.feasible_solution,timing:result.timing,segments:result.segments.map(s=>({segment:s.segment,dogleg:s.dogleg,sliding_ratio:s.sliding_ratio,composite_ratio:s.composite_ratio,length_m:s.length_m})),errors,unexpected,requests},null,2))
  await page.evaluate(`localStorage.clear();for(const [k,v] of Object.entries(window.previousStorage))localStorage.setItem(k,v)`)
  assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
  console.log(JSON.stringify({status:result.status,segments:result.segments.length,errors,unexpected,screenshot:path.join(out,'browser-result.png')}))
  await cleanup()
})().catch(async e=>{console.error(e);await cleanup().catch(()=>{});process.exit(1)})
