// Browser against Vite, with synthetic records and the isolated Python report HTTP service.
const assert=require('node:assert/strict')
const fs=require('node:fs/promises'),path=require('node:path')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const reportService=process.env.DRILLING_REPORT_TEST_URL||'http://127.0.0.1:18027'
const output=process.env.DRILLING_REPORT_TEST_OUTPUT
const methods=['closest','normal_plane','horizontal_plane']
const stations=[0,10,15,20,30].map(md=>({md,north:100+md/2,east:200,tvd:md*.866,inclination:30,azimuth:0}))
const near=(p,offset)=>({...p,east:p.east+offset})
const tracks=[{id:'actual',kind:'ACTUAL',label:'模拟正钻井',survey_version_id:901,points:stations},...Array.from({length:2},(_,i)=>({id:`neighbor-${i}`,kind:'NEIGHBOR',label:`模拟邻井${i+1} / 井眼`,survey_version_id:902+i,points:stations.map(p=>near(p,10+i*4+p.md/10))}))]
const neighbors=tracks.slice(1).map((track,i)=>({well_id:92+i,wellbore_id:192+i,survey_version_id:track.survey_version_id,well_code:`模拟邻井${i+1}`,wellbore_name:'井眼',included:true}))
const profileRows=neighbors.map((_,i)=>methods.flatMap((method,j)=>stations.map((p,k)=>({md:p.md,neighbor_md:p.md+1,center_distance:10+i*4+j+k,sf:3+i+j/2+k/10,distance_method:method,risk_level:'BLUE',reference_point:[p.north,p.east,p.tvd],neighbor_point:[p.north,near(p,10+i*4+j+k).east,p.tvd]}))))
const network={task_id:900,status:'COMPLETED',covered_survey_version_id:901,results:neighbors.map((n,i)=>({neighbor_well_id:n.well_id,neighbor_wellbore_id:n.wellbore_id,neighbor_survey_version_id:n.survey_version_id,neighbor_name:tracks[i+1].label,profile_blocks:[]}))}
const fields=Object.keys(profileRows[0][0])
;(async()=>{
 const metadata=JSON.parse(await fs.readFile(path.join(__dirname,'../node_modules/.vite/deps/_metadata.json')))
 const browser=await chromium.launch({headless:process.env.DRILLING_HEADED!=='1',executablePath:process.env.DRILLING_BROWSER_EXECUTABLE,args:['--enable-webgl']})
 const page=await browser.newPage({viewport:{width:1520,height:950},timezoneId:'Asia/Shanghai'}),errors=[],unexpected=[],reports=[]
 let empty=false
 page.setDefaultTimeout(30000)
 page.on('pageerror',e=>errors.push(String(e)))
 page.on('console',msg=>{if(msg.type()==='error')console.error(msg.text())})
 const appShim=`import {ref} from '/node_modules/.vite/deps/vue.js?v=${metadata.browserHash}';
 import {useDrillingContext} from '/src/views/drilling/composables/useDrillingContext.js';
 export function useTrajectoryTask(){const context=useDrillingContext();context.wellGroupId.value=99;
 const t={...context,wellGroupId:ref(99),boreId:ref(91),versionId:ref(901),result:ref(${JSON.stringify(network)}),busy:ref(false),inputsLoading:ref(false),dataError:ref(''),title:ref('隔离防碰报表验证'),bore:ref({well_name:'模拟正钻井',wellbore_name:'主井眼'}),referenceKind:ref('ACTUAL'),detail:ref({reference:{},stations:${JSON.stringify(stations)}}),design:ref(null),targetPoints:ref([]),baseTrajectories:ref(${JSON.stringify(tracks)}),neighbors:ref(${JSON.stringify(neighbors)}),selectedNeighbors:ref(${JSON.stringify(neighbors)}),historyState:{historyOpen:ref(false),historyError:ref(''),historyLoading:ref(false),history:ref([]),historyPage:ref(1),historyPageSize:20,historyTotal:ref(0)},label:()=> '模拟正钻井'};
 window.__collisionTask=t;for(const key of ['loadHistory','loadNeighborDetails','loadDetail','loadBores','saveNeighbors','rename','showHistory'])t[key]=async()=>{};return t;}`
 await page.route('**/src/views/drilling/composables/useTrajectoryTask.js*',route=>route.fulfill({contentType:'application/javascript',body:appShim}))
 await page.route('**/dev-api/**',async route=>{
  const {pathname:p,searchParams:q}=new URL(route.request().url())
  if(p.endsWith('/report/export')){
   const req=route.request().postDataJSON();reports.push(req)
   const response=await route.request().frame().page().request.post(reportService+'/api/algorithm/report/export',{data:req,timeout:120000})
   return route.fulfill({response})
  }
  let data
  if(p.includes('/task-settings/'))data={autoRefresh:false}
  else if(p.endsWith('/daily-report-range')){
   assert.equal(q.get('surveyVersionId'),'901');assert.equal(q.get('wellboreId'),'91')
   data={date:q.get('date'),pointCount:empty?0:2,...(empty?{}:{fromMd:10,toMd:20,stationMds:[10,20]})}
  }else if(p.endsWith('/collision-profile')){
   const rows=profileRows[Number(q.get('surveyVersionId'))-902]
   data=q.get('chart')?{profile_columns:fields,profile_values:rows.map(row=>fields.map(field=>row[field]))}:{profile:rows}
  }else if(p.endsWith('/collision-rows'))data={rows:profileRows.flatMap((rows,i)=>rows.map(row=>({...row,neighbor_survey_version_id:902+i}))).slice(0,20),total:30}
  else if(p.includes('/library/')||p.endsWith('/neighbors'))data=[]
  else {unexpected.push([route.request().method(),p]);data=[]}
  return route.fulfill({json:data})
 })
 try{
  await page.goto(base+'/tests/fixtures/collision-report.html');await page.getByText('隔离防碰报表验证').waitFor()
  const detail=page.locator('.workspace-scroll .collision-results'),polar=detail.locator('.cylinder-chart'),sf=detail.locator('.curve-chart'),projection=detail.locator('.projection-chart .plot-canvas')
  const choose=text=>page.getByText(text,{exact:true}).click()
  const button=(plot,name)=>plot.locator(`[data-title="${name}"]`)
  const mode=plot=>plot.evaluate(el=>el._fullLayout.scene?.dragmode??el._fullLayout.dragmode)
  const toggle=async(plot,name,value)=>{
   const b=button(plot,name);await b.click();await b.and(plot.locator('.active')).waitFor();assert.equal(await mode(plot),value)
   await b.click();await b.and(plot.locator('.active')).waitFor({state:'detached'});assert.equal(await mode(plot),false)
  }
  const scene=page.locator('.trajectory-plot[data-view="3d"] .plot-canvas')
  for(const [name,value] of [['缩放','zoom'],['平移','pan'],['自由旋转','orbit'],['水平旋转','turntable']])await toggle(scene,name,value)
  await choose('防碰详情')
  await page.waitForFunction(()=>document.querySelector('.curve-chart')?.data?.length===6)
  await detail.getByText('安全圆柱防碰扫描图',{exact:true}).scrollIntoViewIfNeeded()
  await polar.locator('.modebar').waitFor()
  await toggle(sf,'缩放','zoom');await toggle(sf,'平移','pan')
  const radial=()=>polar.evaluate(el=>el._fullLayout.polar.radialaxis.range[1])
  const full=await radial();await button(polar,'放大').click();assert(await radial()<full)
  await button(polar,'缩小').click();assert(Math.abs(await radial()-full)<1e-6)
  const wheelAccepted=await polar.evaluate(el=>{const event=new WheelEvent('wheel',{deltaY:-160,bubbles:true,cancelable:true});el.dispatchEvent(event);return event.defaultPrevented});assert(wheelAccepted)
  await page.waitForFunction(max=>document.querySelector('.cylinder-chart')._fullLayout.polar.radialaxis.range[1]<max,full)
  await polar.locator('..').locator('..').locator('..').getByRole('button',{name:'下一扫描点',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.projection-chart')?.getAttribute('data-selected-md')==='10')
  await detail.getByRole('button',{name:'全井视图',exact:true}).click();assert(Math.abs(await radial()-full)<1e-6)
  await toggle(projection,'平移','pan')
  // Collapsing a live section must not remove it from an export.
  await detail.getByText('邻井防碰安全系数示意图',{exact:true}).click()
  const download=async(label,name)=>{
   await page.getByRole('button',{name:'导出',exact:true}).click()
   const [file]=await Promise.all([page.waitForEvent('download',{timeout:120000}),page.getByText(label,{exact:true}).click()])
   assert.equal(await file.failure(),null)
   if(output){await fs.mkdir(output,{recursive:true});await file.saveAs(path.join(output,name))}
   else await file.delete()
  }
  for(const [label,ext] of [['Excel','xlsx'],['PDF','pdf'],['Word','docx']]){
   await download('防碰状态报表 '+label,'status.'+ext)
   await download('当日防碰日报 '+label,'daily.'+ext)
  }
  empty=true;await download('当日防碰日报 Excel','daily-empty.xlsx')
  assert.equal(reports.length,7)
  for(const [i,{payload}] of reports.entries()){
   const daily=i%2===1,rows=payload.results.flatMap(pair=>pair.profile)
   assert.deepEqual(Object.keys(payload.report_images).sort(),i===6?['horizontal']:['cylinder','horizontal','sf'])
   assert.equal(rows.length,i===6?0:daily?18:30)
   if(i<6){assert.equal(payload.report_scan_rows.length,6);assert.equal(new Set(payload.report_scan_rows.map(row=>row.distance_method)).size,3)}
   if(daily)assert.deepEqual(payload.trajectory.map(p=>p.md),[10,20])
  }
  assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
  console.log('PASS: drag toggles, radial wheel / buttons / reset, linked scan selection, 7 office downloads')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
