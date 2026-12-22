// Run against Vite with PLAYWRIGHT_MODULE and optional DRILLING_BROWSER_EXECUTABLE.
// DENSE_COLLISION_ARCHIVE can point to a read-only export of a stored task:
// case.json.gz (network, trajectories, thresholds), table.json.gz and a
// gzip JSON response for each neighbor survey version. No business API writes.
const assert=require('node:assert/strict')
const fs=require('node:fs/promises'),path=require('node:path'),zlib=require('node:zlib')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const archive=process.env.DENSE_COLLISION_ARCHIVE
const fixture='/tests/fixtures/collision-scan.html'
const fields=['md','neighbor_md','center_distance','sf','operating_sf','distance_method','risk_level','reference_point','neighbor_point']
const metrics={}
;(async()=>{
 const browser=await chromium.launch({headless:process.env.DRILLING_HEADED!=='1',executablePath:process.env.DRILLING_BROWSER_EXECUTABLE,args:['--enable-webgl']})
 try{
  const page=await browser.newPage({viewport:{width:1600,height:1000}}),errors=[]
  page.on('pageerror',e=>errors.push(String(e)));page.on('crash',()=>errors.push('browser page crashed'))
  page.setDefaultTimeout(30000)
  const choose=name=>page.getByText(name,{exact:true}).click(),sf=page.locator('.curve-chart'),polar=page.locator('.cylinder-chart'),projection=page.locator('.projection-chart')
  const plotReady=(selector,count)=>page.waitForFunction(([selector,count])=>document.querySelector(selector)?._fullData?.length>=count,[selector,count],{timeout:100000})
  const showPolar=async()=>{await page.getByText('安全圆柱防碰扫描图',{exact:true}).scrollIntoViewIfNeeded();await plotReady('.cylinder-chart',3)}
  await page.goto(base+fixture);await choose('防碰详情');await plotReady('.curve-chart',6);await showPolar()
  await page.getByRole('button',{name:'下一扫描点'}).click();await page.waitForFunction(()=>document.querySelector('.projection-chart')?.getAttribute('data-selected-md')==='10')
  await page.getByText('测深标注',{exact:true}).click();await page.waitForFunction(()=>!document.querySelector('.cylinder-chart')?.data?.some(t=>t.mode==='text'))
  await page.getByRole('button',{name:'切换显示单位'}).click();await page.waitForFunction(()=>document.querySelector('.curve-chart')?.layout?.xaxis.title.text.includes('ft'))
  await page.getByRole('button',{name:'生成报告快照'}).click();await page.waitForFunction(()=>window.collisionReport?.imageCount===2&&window.collisionReport.rows>0)
  await page.getByRole('button',{name:'防碰设计测试'}).click();await choose('防碰设计');await plotReady('.curve-chart',6)
  await page.getByRole('button',{name:'切换空数据'}).click();await page.getByText('暂无安全系数曲线',{exact:true}).waitFor();assert.equal(await sf.count(),0)
  metrics.small={reportImages:2,selection:10,replanning:true,units:true,empty:true}

  let task,table,requests=[],liveRequests=0,peakRequests=0,hold=false,release
  const held=()=>new Promise(resolve=>{release=resolve})
  const read=async name=>JSON.parse(zlib.gunzipSync(await fs.readFile(path.join(archive,`${name}.json.gz`))))
  if(archive){
   task=await read('case');table=await read('table')
   await page.route('**/__collision_scan_archive__/case',route=>route.fulfill({json:task}))
   await page.route('**/automation/collision-rows?*',async route=>{
    const {searchParams:q}=new URL(route.request().url()),offset=(Number(q.get('page'))-1)*Number(q.get('limit'))
    assert.equal(q.get('taskId'),String(task.network.task_id))
    await route.fulfill({json:{total:table.length,rows:table.slice(offset,offset+Number(q.get('limit')))}})
   })
   await page.route('**/automation/collision-profile?*',async route=>{
    const {searchParams:q}=new URL(route.request().url()),version=q.get('surveyVersionId')
    requests.push(version);peakRequests=Math.max(peakRequests,++liveRequests)
    try{
     assert.equal(q.get('taskId'),String(task.network.task_id));assert.equal(q.get('chart'),'true')
     if(hold)await blocked
     const {profile}=await read(version)
     await route.fulfill({json:{profile_columns:fields,profile_values:profile.map(row=>fields.map(k=>row[k]??null))}})
    }catch(error){if(!hold&&!cancelled)throw error}finally{liveRequests--}
   })
  }
  let blocked,cancelled=false
  await page.goto(base+fixture+(archive?'?archive':'?stress'))
  const expected=archive?task.network.results.length:55,expectedScanRows=archive?task.network.results.reduce((n,p)=>n+(p.profile_count||0),0)||453556:55*3*2911
  if(archive){
   hold=true;blocked=held();await choose('防碰详情')
   await page.locator('.collision-results .el-table__body .el-table__row').first().waitFor()
   assert.equal(await page.locator('.collision-results .el-table__body .el-table__row').count(),20)
   await page.locator('.collision-results .el-pagination .btn-next').click()
   await page.waitForFunction(()=>document.querySelector('.collision-results .el-table__body .el-table__row')?.textContent.trim().startsWith('21'))
   // A paged scan row can be picked before the curves return.
   await page.locator('.collision-results .el-table__body .el-table__row').first().click()
   await page.waitForFunction(()=>document.querySelector('.projection-chart')?.hasAttribute('data-selected-pair'))
   assert.match(await projection.getAttribute('data-selected-pair'),/-method-/)
   await choose('2D 投影');await projection.waitFor({state:'detached'});cancelled=true;release();hold=false
   assert(requests.length>0&&requests.length<=3)
  }
  const elapsed=[]
  for(let turn=0;turn<3;turn++){
   const start=Date.now(),before=requests.length
   await choose('防碰详情');await plotReady('.curve-chart',expected)
   const curvesMs=Date.now()-start
   const factors=await sf.evaluate(el=>({points:el.data.reduce((n,t)=>n+t.x.length,0),traces:el.data.length,methods:new Set(el.data.map(t=>t.uid.split('-method-')[1])).size}))
   assert.deepEqual({points:factors.points,methods:factors.methods},{points:expectedScanRows,methods:3})
   if(archive){const requestCount=turn===0?expected:0;assert.equal(requests.length-before,requestCount);await page.getByRole('button',{name:'更新任务耗时'}).click();assert.equal(requests.length-before,requestCount)}
   await showPolar()
   const cylinder=await polar.evaluate(el=>{
    const curves=el.data.filter(t=>t.mode==='lines+markers')
    return {points:curves.reduce((n,t)=>n+t.r.length,0),traces:curves.length,backend:curves[0].type,svgMarkers:el.querySelectorAll('.polarlayer .point').length,svgLabels:el.querySelectorAll('.polarlayer .textpoint').length}
   })
   assert.equal(cylinder.points,expectedScanRows);assert.equal(cylinder.traces,factors.traces);assert.equal(cylinder.backend,'scatterpolargl');assert(cylinder.svgMarkers<250);assert(cylinder.svgLabels<=8*cylinder.traces)
   await page.getByRole('button',{name:'下一扫描点'}).click()
   await page.waitForFunction(()=>document.querySelector('.projection-chart')?.getAttribute('data-selected-md')!=null)
   await page.waitForFunction(()=>document.querySelector('.curve-chart')?.layout.shapes.some(s=>s.line.dash==='dot'))
   elapsed.push({curvesMs,linkedChartsMs:Date.now()-start});metrics.dense={factors,cylinder,elapsedMs:elapsed,rounds:turn+1}
   await choose(turn%2?'3D 轨迹':'2D 投影');await polar.waitFor({state:'detached'});assert.equal(await sf.count(),0)
  }
  if(archive){assert.equal(peakRequests,3);metrics.remote={peakRequests,profileRequests:requests.length,tablePages:2}}
  assert.deepEqual(errors,[]);console.log(JSON.stringify(metrics,null,2))
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
