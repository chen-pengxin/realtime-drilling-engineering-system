// Production UI -> authenticated Java gateway -> real numerical service.
// Use an existing simulated well only. The runner must physically delete the
// new plan, segments, request target and task run after verification.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const url=process.env.DRILLING_RESUBMIT_URL
if(!url)throw Error('DRILLING_RESUBMIT_URL must explicitly select an existing simulated well')
const out=path.resolve(process.env.DRILLING_RESUBMIT_EVIDENCE||'.local-runtime/alarm-wire-20261208/browser')
;(async()=>{
 fs.mkdirSync(out,{recursive:true})
 const browser=await chromium.connectOverCDP(process.env.DRILLING_BROWSER_CDP||'http://127.0.0.1:19223')
 const page=await browser.contexts()[0].newPage(),errors=[],requests=[],checks=[]
 let result,solvePayload,processing
 page.on('pageerror',e=>errors.push(String(e)))
 if(process.env.DRILLING_RESUBMIT_TAG)await page.route('**/api/algorithm/trajectory-plan/solve',route=>route.continue({postData:JSON.stringify({...route.request().postDataJSON(),_verification_id:process.env.DRILLING_RESUBMIT_TAG})}))
 page.on('request',r=>{if(r.url().includes('/dev-api/'))requests.push({method:r.method(),path:new URL(r.url()).pathname})})
 // Keep the pre-existing input draft unchanged. Numerical solve and persistence
 // are real requests; this intercept only prevents saving the test UI draft.
 await page.route('**/registry/workspace/replanning',async route=>{
  if(route.request().method()==='PUT')return route.fulfill({json:{code:200}})
  return route.continue()
 })
 try{
  await page.goto(new URL(url,base).href);await page.bringToFront()
  await page.waitForFunction(()=>[...document.querySelectorAll('[role=tab]')].some(e=>e.textContent==='结果方案'&&e.getAttribute('aria-selected')==='true'))
  checks.push('完成的告警关联方案加载到结果方案')
  await page.getByRole('tab',{name:'输入与约束',exact:true}).click()
  const generate=page.getByRole('button',{name:'生成规划方案',exact:true})
  await generate.scrollIntoViewIfNeeded();await page.waitForFunction(()=>{const b=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='生成规划方案');return b&&!b.disabled})
  const responsePromise=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/api/algorithm/trajectory-plan/solve'),{timeout:180000})
  await generate.click();const response=await responsePromise
  solvePayload=response.request().postDataJSON();result=await response.json()
  fs.writeFileSync(path.join(out,'response.json'),JSON.stringify(result,null,2)+'\n')
  fs.writeFileSync(path.join(out,'request.json'),JSON.stringify(solvePayload,null,2)+'\n')
  await page.waitForFunction(()=>![...document.querySelectorAll('button')].some(e=>e.textContent.trim()==='生成规划方案'&&e.classList.contains('is-loading')))
  await page.screenshot({path:path.join(out,'resubmit.png'),fullPage:true})
  if(process.env.DRILLING_RESUBMIT_EXPECT_REJECTION==='1'){
   assert.match(JSON.stringify(result),/extra_forbidden/);assert.match(JSON.stringify(result),/alarm_id/)
   checks.push('旧服务实测复现：已完成后再提交携带alarm_id，严格计算接口拒绝')
  }else{
   assert.equal(response.status(),200)
   assert(result.plan_id>0,'must persist a new planning result, not merely hide the error')
   assert.equal(result.feasible_solution,true,'real solver must return a feasible result')
   assert.equal(result.scene_audit?.selection,'TRIGGER')
   assert.doesNotMatch(JSON.stringify(result),/extra_forbidden/)
   assert.equal(await page.getByText(/计算服务拒绝请求/).count(),0)
   const query=new URL(url,base).searchParams
   processing=await page.evaluate(async params=>{const r=await fetch('/dev-api/api/drilling/centers/alerts/processing?'+new URLSearchParams(params));return r.json()},{wellGroupId:query.get('wellGroupId'),wellboreId:query.get('wellboreId'),alarmId:query.get('alarmId')})
   assert.equal(processing.processing_state,'DONE');assert.equal(processing.can_generate,true)
   assert.equal(processing.processing_record_key,'REPLANNING:'+result.plan_id)
   // Allow the automatic status refresh to settle before returning to inputs.
   await page.waitForTimeout(500)
   await page.getByRole('tab',{name:'输入与约束',exact:true}).click()
   await page.waitForFunction(()=>{const b=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='生成规划方案');return b&&!b.disabled})
   checks.push('已完成后再次提交，真实网关、计算、结果保存成功；复用触发场景；完成后按钮恢复')
  }
  assert(solvePayload.alarm_id>0,'business request must retain alarm linkage')
  assert.deepEqual(errors,[])
  await page.screenshot({path:path.join(out,'resubmit.png'),fullPage:true})
  fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'真实可见浏览器、正式Java与计算服务；已有模拟井；测试结果由配套脚本物理删除',checks,request:{alarm_id:solvePayload.alarm_id,well_group_id:solvePayload.well_group_id,current_survey_version_id:solvePayload.current_survey_version_id},result:{http:response.status(),code:result.code,status:result.status,plan_id:result.plan_id,feasible_solution:result.feasible_solution,scene_audit:result.scene_audit},processing,errors,requests},null,2)+'\n')
  console.log(JSON.stringify({checks,result:{status:result.status,code:result.code,plan_id:result.plan_id,feasible:result.feasible_solution},errors}))
 }finally{await page.close()}
 process.exit(0)
})().catch(e=>{console.error(e);process.exit(1)})
