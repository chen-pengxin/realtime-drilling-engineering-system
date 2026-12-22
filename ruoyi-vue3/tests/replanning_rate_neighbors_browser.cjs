// Run the production Vue pages in a browser against a disposable in-memory API.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright')
const base = process.env.DRILLING_FRONTEND_URL || 'http://127.0.0.1:5173'
const local = filename => path.join(__dirname, '..', filename)
const defaults = JSON.parse(fs.readFileSync(local('src/views/drilling/composables/native-defaults.json')))
const hash = JSON.parse(fs.readFileSync(local('node_modules/.vite/deps/_metadata.json'))).browserHash
const group = {well_group_id:1,well_group_name:'试验井组',block_id:1,block_name:'试验区块'}
const bore = {...group,wellbore_id:1,well_id:1,well_name:'测试主井',wellbore_name:'主井眼',engineering_status:'DRILLING',actual_version_id:10,design_version_id:11}
const candidate = (id,included) => ({...group,wellbore_id:id,well_id:id,well_name:`试验井${id}`,wellbore_name:`邻井${id}`,
  survey_version_id:id+10,included,auto_candidate:included,relationship_confirmed:included,relationship_source:included?'AUTO':'AVAILABLE',
  usable:true,coordinate_compatible:true,quality_status:'READY',source_review_status:'CONFIRMED',version_policy:'CURRENT_ACTUAL'})
const initial = [candidate(2,true),candidate(3,false)]
let links = structuredClone(initial), config = structuredClone(defaults), configRevision = 1
const choices = new Map(), writes = [], errors = [], unexpected = []
const neighborReads = new Map()
let designOnly=false, activePlots=0, maxPlots=0, failPlot=false, latestFailures=0, ensureCalls=0, collisionScan
let rejectNextSave = true, solvePayload, assessmentPayload, configPayload, savedPoint, evaluationState='NO_NEIGHBORS'
const draft = {wellboreId:1,surveyVersionId:10,designSurveyVersionId:11,sceneContext:'1:10:11',planningDefaultsRevision:999,
  scene_mode:'DEVIATION',sceneDrafts:{DEVIATION:{form:{},segmentConstraints:[],constraintMode:'GLOBAL',mode:'arc-straight',arc:'minimum_curvature',count:3,neighbors:[{id:2,included:true,version:12},{id:3,included:false,version:13}]}}}
const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<div id="app"></div><script type="module">
import {createApp,h} from '/node_modules/.vite/deps/vue.js?v=${hash}';
import {createPinia} from '/node_modules/.vite/deps/pinia.js?v=${hash}';
import {createRouter,createMemoryHistory,RouterView} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';
import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';
import * as icons from '/node_modules/.vite/deps/@element-plus_icons-vue.js?v=${hash}';
import {useDrillingContext} from '/src/views/drilling/composables/useDrillingContext.js';
import useUserStore from '/src/store/modules/user.js';
import QuantityInput from '/src/components/QuantityInput/index.vue';
import QuantityColumn from '/src/components/QuantityColumn/index.vue';
import Pagination from '/src/components/Pagination/index.vue';
const context=useDrillingContext();context.wellGroupId.value=1;context.selectedWellboreId.value=1;
const routes=[{path:'/plan',component:()=>import('/src/views/drilling/tasks/replanning/index.vue')},
 {path:'/collision',component:()=>import('/src/views/drilling/tasks/anticollision/index.vue')},
 {path:'/drilling/basic/config',alias:'/config',component:()=>import('/src/views/drilling/basic/ConfigPage.vue')}];
const router=createRouter({history:createMemoryHistory(),routes});
const app=createApp({render:()=>h(RouterView)}).use(createPinia()).use(router).use(ElementPlus);
for(const [key,value] of Object.entries(icons))app.component(key,value);
app.component('QuantityInput',QuantityInput).component('QuantityColumn',QuantityColumn).component('pagination',Pagination);
app.directive('hasPermi',{});const user=useUserStore();user.id='rate-neighbor-test';user.token='fixture';user.permissions=['*:*:*'];user.roles=['admin'];
window.navigate=path=>router.push(path);await router.push(new URL(location.href).searchParams.get('page')||'/plan');
await router.isReady();app.mount('#app');
</script></html>`

;(async()=>{
  const browser = await chromium.launch({headless:process.env.DRILLING_BROWSER_HEADLESS==='1',executablePath:process.env.DRILLING_BROWSER_EXECUTABLE,
    args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']})
  try{
    const page=await browser.newPage({viewport:{width:1600,height:1050}})
    page.setDefaultTimeout(25000)
    page.on('pageerror',e=>errors.push(String(e)))
    await page.route(url=>url.pathname==='/__replanning_rate_neighbors__',route=>route.fulfill({contentType:'text/html',body:html}))
    await page.route('**/dev-api/**',async route=>{
      const request=route.request(),url=new URL(request.url()),endpoint=url.pathname.replace('/dev-api',''),method=request.method()
      let body
      if(endpoint.endsWith('/registry/wellbores'))body=[designOnly?{...bore,actual_version_id:null}:bore]
      else if(endpoint==='/api/drilling/well-groups')body=[group]
      else if(endpoint.endsWith('/engine/catalog'))body={algorithms:['SLSQP'],trajectory_modes:['arc','arc-straight','straight-arc'],segment_counts:[1,2,3,4,5],models:[]}
      else if(endpoint.endsWith('/engineering-config/current'))body={engineering_config_version:configRevision,algorithm_defaults_json:JSON.stringify(config),coordinate_system:'LOCAL_ENU',north_reference:'GRID_NORTH',length_unit:'m',angle_unit:'deg',tvd_positive:'D'}
      else if(endpoint.endsWith('/engineering-config')){
        if(method==='PATCH'){
          configPayload=request.postDataJSON()
          const patch=configPayload.algorithmDefaultsPatch
          if(patch.planning)config.planning.scenarios={...config.planning.scenarios,...patch.planning.scenarios}
          if(patch.prediction)Object.assign(config.prediction,patch.prediction)
          if(patch.automation)Object.assign(config.automation,patch.automation)
          configRevision++
          body={code:200}
        }else body=[]
      }
      else if(endpoint.endsWith('/workspace/replanning'))body=method==='GET'?{payload:{...draft,...(savedPoint?{targetSelection:{mode:'MANUAL',designPoint:savedPoint}}:{})}}:{code:200}
      else if(endpoint.endsWith('/workspace/anticollision'))body={}
      else if(endpoint.includes('/task-settings/')){
        const name=endpoint.split('/').at(-1)+':'+url.searchParams.get('scene')
        if(method==='PUT'){choices.set(name,request.postDataJSON());body={code:200}}
        else body=choices.get(name)||{}
      }
      else if(endpoint.endsWith('/wellbores/1/neighbors')){
        if(method==='PUT'){
          if(rejectNextSave){rejectNextSave=false;return route.fulfill({status:400,json:{msg:'测试保存失败'}})}
          const changes=request.postDataJSON();writes.push(changes)
          links=links.map(row=>{
            const change=changes.find(item=>item.wellboreId===row.wellbore_id)
            if(!change)return row
            if(change.resetAutomatic)return initial.find(item=>item.wellbore_id===row.wellbore_id)
            return {...row,included:change.included,relationship_confirmed:true,relationship_source:'MANUAL'}
          })
          body={code:200}
        }else body=links
      }
      else if(endpoint.endsWith('/wellbores/1/versions')){
        const isDesign=url.searchParams.get('kind')==='DESIGN'
        body=designOnly&&!isDesign?[]:[{survey_version_id:isDesign?11:10,version_no:1,is_active:1,quality_status:'READY'}]
      }
      else if(/\/versions\/\d+$/.test(endpoint)){
        const id=Number(endpoint.split('/').at(-1))
        if(designOnly&&id>11){
          activePlots++;maxPlots=Math.max(activePlots,maxPlots)
          const reads=(neighborReads.get(id)||0)+1;neighborReads.set(id,reads)
          await new Promise(resolve=>setTimeout(resolve,40));activePlots--
          if(id===12&&reads===1)return route.fulfill({status:503,json:{msg:'当前计算资源已满，请稍后重试'}})
          if(id===12&&failPlot)return route.fulfill({status:422,json:{msg:'测试轨迹不可读'}})
        }
        body={wellbore_id:id<12?1:id-10,well_id:id<12?1:id-10,survey_version_id:id,quality_status:'READY',trajectory_kind:id===11?'DESIGN':'ACTUAL',version_no:1,
          stations:id===11?[{md:0,north:0,east:0,tvd:0,inclination:10,azimuth:0},
            {md:10,north:0,east:0,tvd:10,inclination:10,azimuth:0},{md:30,north:0,east:0,tvd:30,inclination:10,azimuth:0},
            {md:150,north:50,east:0,tvd:140,inclination:12,azimuth:0}]:[
            {md:0,north:0,east:id>11?id*2:0,tvd:0,inclination:10,azimuth:0},{md:48,north:0,east:id>11?id*2:0,tvd:30,inclination:12,azimuth:0}]}
        if(id===11&&url.searchParams.get('alignStations')==='true')body.aligned_stations=body.stations
      }
      else if(endpoint.endsWith('/trajectory-plan/assess')){assessmentPayload=request.postDataJSON();body={scene_audit:{scene:'DEVIATION',requires_adjustment:true}}}
      else if(endpoint.endsWith('/trajectory-plan/solve')){solvePayload=request.postDataJSON();body={status:'NOT_REQUIRED'}}
      else if(endpoint.endsWith('/automation/latest')){
        if(designOnly){
          assert.equal(url.searchParams.get('includePredicted'),'false')
          if(latestFailures===2){latestFailures--;return route.fulfill({status:500,contentType:'text/plain',body:''})}
          if(latestFailures===1){latestFailures--;return route.abort('failed')}
          body={survey_version_id:11,evaluation_state:'NOT_SCHEDULED',jobs:[{stage:'PREPARE',status:'WAITING_INPUT',error_message:'测试缺少实钻数据'}]}
        }else body={survey_version_id:10,evaluation_state:evaluationState,network_is_current:false,network:{evaluation_state:evaluationState,input_is_current:false,failed_pairs:[{reason:'试验井对计算失败'}]}}
      }
      else if(endpoint.endsWith('/automation/ensure-collision')){ensureCalls++;body={status:'QUEUED'}}
      else if(endpoint.endsWith('/anti-collision/network-scan')){collisionScan=request.postDataJSON();body={status:'COMPLETED',neighbor_count:55,task_id:42,reference_survey_version_id:11,results:[]}}
      else if(endpoint.endsWith('/anti-collision/alarms'))body=[]
      else if(endpoint.endsWith('/alerts/processing'))body={}
      else if(endpoint.endsWith('/engineering-data'))body={}
      else if(endpoint.endsWith('/engine-confirmation'))body={confirmed:true}
      else if(/\/task-history\/|\/targets$|\/(?:trajectory-)?target-points$|\/wells$|\/files$|\/training\/templates$|\/models$/.test(endpoint))body=[]
      else{unexpected.push(`${method} ${endpoint}`);return route.fulfill({status:404,json:{msg:'测试接口未定义'}})}
      await route.fulfill({json:body})
    })
    async function summary(text){await page.locator('.neighbor-summary').getByText(text,{exact:true}).waitFor()}
    async function number(label,value){const input=page.getByRole('spinbutton',{name:label,exact:true});await input.fill(String(value));await input.press('Tab')}
    const toggle=label=>page.getByRole('switch',{name:`启用${label}`,exact:true}).locator('..').locator('.el-switch__core').click()
    const saveNeighbors=()=>page.getByRole('button',{name:'保存邻井关系',exact:true})
    async function go(route){
      await page.evaluate(route=>{window.navigate(route)},route)
      await page.getByRole('heading',{name:{'/plan':'轨迹再规划','/collision':'防碰评价','/config':'工程参数管理'}[route],exact:true}).waitFor()
    }
    const goto=route=>page.goto(`${base}/__replanning_rate_neighbors__?page=${route}`)
    await goto('/plan')
    await summary('已选 1 / 2')
    for(let i=0;i<4;i++)await page.locator('.neighbor-picker .el-tree-node__expand-icon:not(.is-leaf):not(.expanded)').first().click()
    const leaf=id=>page.getByText(`邻井${id}`,{exact:true}).locator('..')
    const checkbox=id=>leaf(id).getByRole('checkbox')
    assert.equal(await checkbox(2).isChecked(),true)
    await leaf(2).locator('.el-checkbox').click();await leaf(3).locator('.el-checkbox').click()
    await saveNeighbors().click()
    await page.getByText('测试保存失败',{exact:true}).waitFor()
    assert.equal(await checkbox(2).isChecked(),false);assert.equal(await checkbox(3).isChecked(),true)
    await saveNeighbors().click()
    await page.getByText('邻井关系已保存',{exact:true}).waitFor()
    assert.equal(await saveNeighbors().isDisabled(),true)
    assert.equal(await checkbox(2).isChecked(),false);assert.equal(await checkbox(3).isChecked(),true)
    assert.deepEqual(writes[0].map(({wellboreId,included})=>[wellboreId,included]),[[2,false],[3,true]])
    await go('/collision')
    await summary('已选 1 / 2')
    assert.equal(await page.getByText('当前没有符合选择关系、坐标基准和可用性要求的邻井',{exact:true}).count(),0)
    assert.equal(await page.getByText('试验井对计算失败',{exact:false}).count(),0)
    assert.equal(await page.getByText('1 个井对失败，评价不完整',{exact:false}).count(),0)
    evaluationState='FAILED';await goto('/collision')
    await page.getByText('1 个井对评价未完成：试验井对计算失败',{exact:true}).waitFor()
    evaluationState='NO_NEIGHBORS'
    await page.locator('.neighbor-picker button').filter({hasText:/清\s*空/}).click();await saveNeighbors().click()
    await page.getByText('邻井关系已保存',{exact:true}).last().waitFor();await summary('已选 0 / 2')
    await go('/plan');await summary('已选 0 / 2')
    await page.getByRole('button',{name:'恢复自动选择',exact:true}).click();await saveNeighbors().click()
    await summary('已选 1 / 2')
    await page.getByText('邻井关系已保存',{exact:true}).last().waitFor()
    assert.ok(writes[2].every(item=>item.resetAutomatic))

    await toggle('最小井斜角变化率')
    await toggle('最小方位角变化率')
    await number('最小井斜角变化率',7)
    await page.getByText('井斜角变化率下限不能大于上限',{exact:true}).waitFor()
    await number('最大井斜角变化率',8);await number('最小井斜角变化率',1.25)
    await number('最小方位角变化率',2.5);await number('最大方位角变化率',5.5)
    await page.getByRole('button',{name:'保存任务配置',exact:true}).click()
    await page.getByText('任务配置已保存',{exact:true}).waitFor()
    assert.equal(choices.get('replanning:DEVIATION').form.minAzimuthRate,2.5)
    await goto('/plan');await summary('已选 1 / 2')
    assert.equal(await page.getByRole('spinbutton',{name:'最小井斜角变化率',exact:true}).inputValue(),'1.25')
    assert.equal(await page.getByRole('spinbutton',{name:'最大方位角变化率',exact:true}).inputValue(),'5.5')
    await page.getByText('手动指定',{exact:true}).first().click()
    await page.getByRole('button',{name:'从原始设计选点',exact:true}).click()
    const picker=page.locator('.el-dialog').filter({has:page.locator('.el-dialog__header').getByText('从原始设计方案选点',{exact:true})})
    await picker.getByText('设计进度 30.000 m',{exact:true}).waitFor()
    const locate=picker.getByRole('spinbutton',{name:'定位原始设计测深'})
    await locate.fill('30');await locate.press('Tab')
    assert.equal(await picker.getByRole('button',{name:'定位测深'}).isDisabled(),true)
    assert.equal(await picker.getByRole('button',{name:'选为目标',exact:true}).count(),1)
    await picker.getByRole('button',{name:'选为目标',exact:true}).click()
    await picker.getByRole('button',{name:'确定目标点',exact:true}).click()
    await page.getByText('原始设计 v1 · 测深 150.00 m',{exact:true}).waitFor()
    const solving=page.waitForResponse(r=>r.url().endsWith('/trajectory-plan/solve'))
    await page.getByRole('button',{name:'生成规划方案',exact:true}).click()
    await solving
    assert.deepEqual(['min_inclination','max_inclination','min_azimuth','max_azimuth'].map(key=>solvePayload[key+'_rate_deg_per_30m']),[1.25,8,2.5,5.5])
    assert.deepEqual(solvePayload.obstacle_versions,[{well_id:2,survey_version_id:12}])
    assert.ok(assessmentPayload)
    assert.equal(solvePayload.native_options.target_selection.target_design_md,150)
    savedPoint={survey_version_id:11,md:30,north:0,east:0,tvd:30,inclination:10,azimuth:0}
    await page.reload();await page.getByText('所选设计测点不在当前钻进位置前方，请重新选点',{exact:true}).waitFor()
    savedPoint=null

    await go('/config')
    await page.getByRole('tab',{name:'轨迹再规划',exact:true}).click()
    await toggle('最小方位角变化率')
    await number('最小方位角变化率',1.75)
    await page.getByRole('button',{name:'保存当前栏目',exact:true}).click()
    await page.getByText('工程统一参数 v2',{exact:true}).waitFor()
    assert.equal(config.planning.scenarios.DEVIATION.minAzimuthRateDegPer30m,1.75)
    await goto('/config');await page.getByRole('tab',{name:'轨迹再规划',exact:true}).click()
    assert.equal(await page.getByRole('spinbutton',{name:'最小方位角变化率',exact:true}).inputValue(),'1.75')
    await page.getByRole('tab',{name:'工程闭环配置',exact:true}).click()
    const prediction=page.locator('#automationPrediction')
    if(!await prediction.evaluate(el=>el.open))await prediction.locator('summary').first().click()
    const globalTraining=prediction.getByRole('heading',{name:'增量训练（全局）',exact:true})
    await globalTraining.waitFor()
    assert.equal(await prediction.getByRole('button',{name:'配置增量训练触发条件',exact:true}).count(),0)
    const samples=prediction.locator('.el-form-item').filter({hasText:'训练所需新增测点'}).getByRole('textbox')
    await samples.fill('12001')
    await page.getByRole('button',{name:'保存当前栏目',exact:true}).click()
    await page.getByText('工程统一参数 v3',{exact:true}).waitFor()
    assert.equal(config.prediction.minimumNewSamples,'12001')
    await goto('/config?tab=4');await globalTraining.waitFor()
    await page.waitForFunction(()=>[...document.querySelectorAll('#automationPrediction input')].some(input=>input.value==='12001'))
    assert.equal(await samples.inputValue(),'12001')
    const alarm=page.locator('#automationAlarm')
    await alarm.locator('summary').click()
    const actions=alarm.locator('.alarm-actions'),level=name=>actions.getByText(name,{exact:true})
    const message=actions.getByRole('textbox',{name:'当前测点提醒内容'})
    const sound=actions.getByRole('switch',{name:'当前测点声音提醒'})
    await level('黄色').click()
    assert.equal(await actions.locator('.el-table__body tbody tr').count(),await alarm.locator('.alarm-position-options input:checked').count())
    await message.fill('黄色报警测试内容')
    await level('红色').click()
    assert.equal(await message.inputValue(),'')
    await message.fill('红色报警测试内容')
    await sound.locator('..').locator('.el-switch__core').click()
    await alarm.getByText('黄色及以上',{exact:true}).filter({visible:true}).click();await page.getByRole('option',{name:'橙色及以上',exact:true}).click()
    assert.equal(await level('黄色').count(),0)
    await page.getByRole('button',{name:'保存当前栏目',exact:true}).click()
    await page.getByText('工程统一参数 v4',{exact:true}).waitFor()
    assert.equal(config.automation.alarmMinimumLevel,'ORANGE')
    const rule=level=>config.automation.alarmRules.find(row=>row.position==='MEASURED'&&row.level===level)
    assert.equal(rule('YELLOW').message,'黄色报警测试内容')
    assert.equal(rule('RED').message,'红色报警测试内容');assert.equal(rule('RED').sound,false)
    await goto('/config?tab=4')
    await alarm.locator('summary').click();await level('红色').click()
    assert.equal(await message.inputValue(),'红色报警测试内容')
    assert.equal(await sound.getAttribute('aria-checked'),'false')

    designOnly=true;latestFailures=2
    links=Array.from({length:55},(_,i)=>candidate(i+2,true))
    await goto('/collision');await summary('已选 55 / 55')
    await page.getByText('设计轨迹（钻前防碰）',{exact:true}).waitFor()
    await page.getByText(/^最近更新 /).waitFor({state:'attached'})
    assert.equal(neighborReads.size,55);assert.equal(neighborReads.get(12),2)
    assert.ok(maxPlots<=4,`peak neighbor requests: ${maxPlots}`)
    assert.equal(ensureCalls,0)
    assert.equal(await page.locator('.drilling-content > .el-alert').count(),0)
    assert.equal(await page.getByText(/测试缺少实钻数据|后端接口连接异常/).count(),0)
    await page.getByRole('button',{name:'视图设置',exact:true}).click()
    assert.equal(await page.locator('.trajectory-visibility').getByText('邻井实钻轨迹 · v1',{exact:true}).count(),55)
    await page.getByText('防碰详情',{exact:true}).click()
    const scan=page.getByRole('button',{name:'执行防碰扫描',exact:true})
    await scan.click();await page.getByText('防碰扫描完成',{exact:true}).waitFor()
    assert.equal(collisionScan.reference_survey_version_id,11);assert.equal(collisionScan.neighbors.length,55)

    failPlot=true;await goto('/collision')
    await page.getByText('1 个邻井的轨迹读取失败，请刷新重试',{exact:true}).waitFor()
    await page.getByText(/^最近更新 /).waitFor({state:'attached'})
    assert.equal(await page.locator('.drilling-content > .el-alert').count(),1)
    assert.equal(await page.locator('.el-message--error').count(),0)
    failPlot=false
    await page.getByRole('button',{name:'刷新版本与来源'}).click()
    await page.getByText(/^最近更新 /).waitFor({state:'attached'})
    assert.equal(await page.locator('.drilling-content > .el-alert').count(),0)

    designOnly=false;links=structuredClone(initial);evaluationState='NOT_SCHEDULED'
    await goto('/collision');await page.getByText('实钻轨迹',{exact:true}).last().waitFor()
    await page.getByText(/^最近更新 /).waitFor({state:'attached'})
    assert.equal(ensureCalls,1)
    assert.deepEqual(unexpected,[]);assert.deepEqual(errors,[])
    console.log('PASS: neighbor swap, failed save and retry, cross-page reads, clear, automatic reset, task and engineering defaults reload, invalid range, forward design point and stale draft, empty neighbor and real failure states, global training, alarm levels and independent saved actions, design scan with 55 neighbors, transient retry, one permanent failure notice, and actual repair (disposable HTTP fixture).')
  }catch(error){
    const page=browser.contexts()[0]?.pages()[0]
    if(page)console.error((await page.locator('body').innerText()).slice(0,2500))
    throw error
  }finally{await browser.close()}
})().catch(error=>{console.error(error);console.error({unexpected,errors,configPayload});process.exitCode=1})
