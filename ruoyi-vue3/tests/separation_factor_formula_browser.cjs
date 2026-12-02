// Render the real configuration page with isolated API responses. No database writes.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const base=process.env.DRILLING_FRONTEND_URL||'http://127.0.0.1:5173'
const output=process.env.DRILLING_FORMULA_EVIDENCE||path.resolve(__dirname,'../../.local-runtime/formula-ui-20261202')
const defaults=JSON.parse(fs.readFileSync(path.join(__dirname,'../src/views/drilling/composables/native-defaults.json'),'utf8'))
;(async()=>{
  fs.mkdirSync(output,{recursive:true})
  const source=await(await fetch(base+'/src/views/drilling/basic/ConfigPage.vue')).text()
  const contextUrl=source.match(/from\s*['"]([^'"]*useDrillingContext\.js[^'"]*)['"]/)[1]
  const hash=JSON.parse(fs.readFileSync(path.join(__dirname,'../node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
  const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:0;padding:16px;font-family:'Microsoft YaHei','PingFang SC',sans-serif;}</style><div id="app"></div><script type="module">
  import {createApp,h} from '/node_modules/.vite/deps/vue.js?v=${hash}';
  import {createPinia} from '/node_modules/.vite/deps/pinia.js?v=${hash}';
  import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js?v=${hash}';
  import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';
  import Config from '/src/views/drilling/basic/ConfigPage.vue';
  import useUserStore from '/src/store/modules/user.js';
  import {useDrillingContext} from ${JSON.stringify(contextUrl)};
  const app=createApp({render:()=>h(Config)});app.use(createPinia()).use(ElementPlus);
  const user=useUserStore();user.id='formula-isolated-ui';user.token='fixture';user.permissions=['*:*:*'];
  const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});app.use(router);
  await router.push('/drilling/basic/config?tab=errorModel');await router.isReady();app.mount('#app');
  window.fixtureContext=useDrillingContext();window.fixtureRouter=router;window.fixtureReady=true;
  </script></html>`
  const errors=[],unexpected=[],writes=[],checks=[]
  let saved=structuredClone(defaults),version=1
  const current=()=>({field_id:1,engineering_config_version:version,config_version:version,coordinate_system:'LOCAL_ENU',north_reference:'GRID_NORTH',length_unit:'m',angle_unit:'deg',tvd_positive:'D',algorithm_defaults_json:JSON.stringify(saved)})
  const browser=await chromium.launch({headless:true,executablePath:process.env.DRILLING_BROWSER_EXECUTABLE})
  const page=await browser.newPage({viewport:{width:1500,height:1050}})
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/__sf_display__',route=>route.fulfill({contentType:'text/html',body:html}))
  await page.route('**/dev-api/**',async route=>{
    const req=route.request(),endpoint=new URL(req.url()).pathname.replace('/dev-api','')
    if(req.method()==='POST'&&endpoint.endsWith('/configs')){const body=req.postDataJSON();writes.push(body);saved=body.algorithmDefaults;version++;return route.fulfill({json:current()})}
    if(req.method()!=='GET'){unexpected.push(req.method()+' '+endpoint);return route.fulfill({status:500,json:{msg:'No unexpected writes allowed'}})}
    let body
    if(endpoint==='/api/algorithm/engine/catalog')body={models:[{name:'iscwsa_rev0',settings:defaults.errorModel.settings},{name:'wdw',settings:{...defaults.errorModel.settings,uncertainty_model:{...defaults.errorModel.settings.uncertainty_model,type:'wdw'}}}],algorithms:['SLSQP']}
    else if(endpoint==='/api/drilling/fields')body=[{field_id:1,block_id:1,block_name:'测试区块',field_name:'测试井场'}]
    else if(endpoint.endsWith('/configs/current'))body=current()
    else if(endpoint.endsWith('/configs'))body=[{config_version:version,status:'0'}]
    else if(endpoint.endsWith('/models'))body={models:[]}
    else if(endpoint.endsWith('/registry/wellbores'))body=[]
    else if(/\/(wells|files|training\/templates)$/.test(endpoint))body=[]
    else{unexpected.push(endpoint);return route.fulfill({status:500,json:{msg:'Unexpected fixture request'}})}
    await route.fulfill({json:body})
  })
  try{
    await page.goto(base+'/__sf_display__')
    await page.waitForFunction(()=>window.fixtureReady&&window.fixtureContext.currentConfig.value?.engineering_config_version===1)
    const modelTab=page.getByRole('tab',{name:'防碰评价与误差模型',exact:true})
    const formulaPane=page.locator('#pane-1 #separationFactor')
    const riskPane=page.locator('#pane-1 #riskThresholds')
    const openFormula=async()=>{await modelTab.click();if(!await formulaPane.evaluate(el=>el.open))await formulaPane.locator(':scope > summary').click()}
    const formulaSelect=page.getByRole('combobox',{name:'分离系数组合方法',exact:true})
    const selectRadius=async label=>{
      await modelTab.click()
      const item=page.locator('.el-form-item').filter({has:page.locator('.el-form-item__label').filter({hasText:'不确定模型计算方法'})})
      await item.locator('.el-select').click();await page.getByRole('option',{name:label,exact:true}).click()
    }
    assert.deepEqual(await page.locator('.model-selection-grid > .el-form-item > .el-form-item__label').allTextContents(),['不确定性模型类别','不确定性模型','不确定模型计算方法','井筒中心距计算','扫描步长（m）','误差椭球颜色'])
    assert.deepEqual(await page.getByRole('tab').allTextContents(),['防碰评价与误差模型','地磁参考','轨迹再规划','工程闭环配置','轨迹可视化'])
    assert.deepEqual(await page.locator('#pane-1 > details > summary').allTextContents(),['模型与扫描设置','默认误差参数','分离系数计算公式','邻井搜索与扫描精度','风险阈值'])
    assert.equal(await page.locator('#pane-1 .sf-formula').count(),1)
    assert.equal(await formulaPane.evaluate(el=>el.open),false)
    assert.equal(await riskPane.evaluate(el=>el.open),false)
    for(const group of await page.locator('#pane-1 > details').all())if(await group.evaluate(el=>el.open))await group.locator(':scope > summary').click()
    await page.locator('.panel').first().screenshot({path:path.join(output,'防碰评价与误差模型-分栏.png')})
    await page.locator('#pane-1 > details').first().locator(':scope > summary').click()
    checks.push({case:'公式及风险阈值均属于防碰评价与误差模型下的折叠分栏，顶层仅保留五个标签',result:'PASS'})
    assert.deepEqual(await riskPane.locator('.el-form-item__label').allTextContents(),['红色分离系数上限','橙色分离系数上限','黄色分离系数上限','红色井筒中心距上限（m）'])
    assert.deepEqual(await page.locator('#scanPrecision .el-form-item__label').allTextContents(),['自动初筛方法','自动初筛外扩范围（m）','测深分段长度（m）','手动初筛范围（m）','轨迹离散弦高误差限 ε（m）'])
    assert.equal(await page.locator('#pane-1').getByText(/误差净比/).count(),0)
    await page.locator('#scanPrecision > summary').click()
    assert.deepEqual(await page.locator('#scanPrecision > .config-section > details > summary').allTextContents(),['自动初筛','手动初筛','扫描精度'])
    assert.match(await page.locator('#automaticScreening').innerText(),/最小曲率法/)
    const screeningSelect=page.locator('#automaticScreening .el-select')
    for(const label of ['水平面轴对齐包围盒（AABB）','三维轴对齐包围盒（AABB）','三维有向包围盒（OBB）','三维胶囊包络']){
      await screeningSelect.click();await page.getByRole('option',{name:label,exact:true}).click()
      assert.equal(await screeningSelect.innerText(),label)
      checks.push({case:'自动初筛方法可配置：'+label,result:'PASS'})
    }
    await screeningSelect.click();await page.getByRole('option',{name:'三维轴对齐包围盒（AABB）',exact:true}).click()
    const range=page.getByRole('spinbutton',{name:'自动初筛外扩范围（m）',exact:true})
    await range.fill('250');await range.press('Tab')
    const length=page.getByRole('spinbutton',{name:'测深分段长度（m）',exact:true})
    await length.fill('50');await length.press('Tab')
    await page.locator('#manualScreening > summary').click()
    const manualRange=page.getByRole('spinbutton',{name:'手动初筛范围（m）',exact:true})
    await manualRange.fill('2000');await manualRange.press('Tab')
    await page.locator('#geometryPrecision > summary').click()
    assert.match(await page.locator('#geometryPrecision').innerText(),/实际用于轨迹加密和初筛包络外扩/)
    checks.push({case:'自动和手动初筛分栏、范围及测深分段可设置，扫描精度说明其实际用途',result:'PASS'})
    await page.locator('#scanPrecision').screenshot({path:path.join(output,'邻井搜索与扫描精度.png')})
    await page.locator('#scanPrecision > summary').click()
    checks.push({case:'按模型、误差参数、公式、扫描、风险阈值顺序配置，邻井搜索归入扫描设置，移除未参与判级的误差净比输入',result:'PASS'})
    await riskPane.locator(':scope > summary').click()
    const redSf=riskPane.getByRole('spinbutton',{name:'红色分离系数上限',exact:true})
    await redSf.fill('1.1');await redSf.press('Tab')
    await riskPane.locator(':scope > summary').click()
    await riskPane.locator(':scope > summary').click()
    assert.equal(await redSf.inputValue(),'1.1')
    await riskPane.screenshot({path:path.join(output,'风险阈值-内部分栏.png')})
    await riskPane.locator(':scope > summary').click()
    checks.push({case:'风险阈值分栏可展开收起，修改值在收起和展开后保留',result:'PASS'})
    await page.locator('.model-selection-grid').screenshot({path:path.join(output,'模型与扫描设置-顺序.png')})
    checks.push({case:'模型与扫描设置六项字段顺序保持一致',result:'PASS'})
    await openFormula()
    await page.locator('.sf-formula math').first().waitFor()
    assert.equal(await formulaSelect.isEnabled(),false)
    assert.equal(await page.locator('.sf-formula .sf-equation mfrac').count(),2)
    assert.ok(await page.locator('.sf-equation msqrt msub').count()>=1)
    await page.evaluate(()=>{window.fixtureContext.configForm.algorithmDefaults.errorModel.sfMethod='project_rss'})
    await page.waitForFunction(()=>window.fixtureContext.configForm.algorithmDefaults.errorModel.sfMethod==='major_axis_sum')
    assert.equal(await page.getByRole('spinbutton',{name:'独立位置误差标准差 σₚₐ（m）',exact:true}).count(),0)
    await formulaPane.screenshot({path:path.join(output,'公式与参数-自动锁定.png')})
    checks.push({case:'自动模式锁定公式，历史冲突值不能改变公式',result:'PASS'})
    await page.getByRole('button',{name:'保存为当前默认版本',exact:true}).click()
    await page.waitForFunction(()=>window.fixtureContext.currentConfig.value?.engineering_config_version===2)
    assert.equal(writes.length,1);assert.equal(writes[0].algorithmDefaults.errorModel.sfMethod,'major_axis_sum');assert.equal(writes[0].algorithmDefaults.thresholds.redSf,1.1);assert.equal(writes[0].algorithmDefaults.thresholds.errorNetRatioOrange,defaults.thresholds.errorNetRatioOrange);assert.equal(writes[0].algorithmDefaults.thresholds.errorNetRatioYellow,defaults.thresholds.errorNetRatioYellow);assert.equal(writes[0].algorithmDefaults.neighborSearchMarginM,250);assert.equal(writes[0].algorithmDefaults.neighborManualSearchRadiusM,2000);assert.equal(writes[0].algorithmDefaults.neighborScreeningMethod,'aabb3d');assert.equal(writes[0].algorithmDefaults.neighborScreeningSegmentLengthM,50)
    await page.reload()
    await page.waitForFunction(()=>window.fixtureContext.currentConfig.value?.engineering_config_version===2)
    await openFormula();assert.equal(await formulaSelect.isEnabled(),false)
    assert.equal(await page.evaluate(()=>window.fixtureContext.configForm.algorithmDefaults.neighborScreeningMethod),'aabb3d')
    checks.push({case:'初筛方法、自动范围、手动范围及分段长度模拟保存和刷新后保留',result:'PASS'})
    checks.push({case:'隔离保存及刷新后仍采用自动公式',result:'PASS'})
    await selectRadius('误差椭球长半轴（简化式）');await openFormula()
    assert.equal(await formulaSelect.isEnabled(),true)
    const allowance=page.getByRole('spinbutton',{name:'井间安全裕度 Sₘ（m）',exact:true})
    await allowance.fill('1.5');await allowance.press('Tab')
    const row=page.locator('.sf-symbols tbody tr').filter({has:page.getByRole('cell',{name:'井间安全裕度',exact:true})})
    assert.equal(await row.locator('td').nth(2).innerText(),'1.5')
    await page.locator('.formula-field .el-select').click()
    await page.getByRole('option',{name:'独立误差平方和开方',exact:true}).click()
    await page.getByRole('spinbutton',{name:'独立位置误差标准差 σₚₐ（m）',exact:true}).waitFor()
    assert.ok(await page.locator('.sf-equation').first().locator('msqrt').count()>0)
    await formulaPane.screenshot({path:path.join(output,'公式与参数-手动配置.png')})
    checks.push({case:'选择具体计算方法后允许自定义组合公式及参数',result:'PASS'})
    await selectRadius('按各井误差模型确定');await openFormula()
    assert.equal(await formulaSelect.isEnabled(),false)
    assert.equal(await page.getByRole('spinbutton',{name:'独立位置误差标准差 σₚₐ（m）',exact:true}).count(),0)
    await page.getByRole('button',{name:'保存为当前默认版本',exact:true}).click()
    await page.waitForFunction(()=>window.fixtureContext.currentConfig.value?.engineering_config_version===3)
    assert.equal(writes[1].algorithmDefaults.errorModel.sfMethod,'major_axis_sum')
    checks.push({case:'切回自动模式立即恢复并锁定模型公式，保存值一致',result:'PASS'})
    await modelTab.click()
    await page.locator('.model-selection-grid > .el-form-item').nth(0).locator('.el-select').click()
    await page.getByRole('option',{name:'标准',exact:true}).click()
    await openFormula()
    assert.equal(await formulaSelect.isEnabled(),false)
    assert.equal(await page.evaluate(()=>window.fixtureContext.configForm.algorithmDefaults.errorModel.sfMethod),'directional_sum')
    checks.push({case:'切换模型类别和模型后自动公式同步更新',result:'PASS'})
    for(const label of ['垂足曲线法','误差椭球最小距离法','不确定椭圆柱法（ECoU）','误差椭球长半轴（简化式）']){
      await selectRadius(label);await openFormula()
      assert.equal(await formulaSelect.isEnabled(),true)
      assert.ok(await page.locator('.sf-formula math').count()>=3)
      assert.doesNotMatch(await page.locator('.sf-formula').innerText(),/undefined|NaN/)
      checks.push({case:label,result:'PASS'})
    }
    for(const width of [1440,1024,768,390]){
      await page.setViewportSize({width,height:1000})
      await page.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth+1,null,{timeout:5000})
      const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth,math:[...document.querySelectorAll('.sf-equation math')].map(el=>({width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height,namespace:el.namespaceURI}))}))
      if(size.scroll>size.width+1){console.log('ANCESTORS',await page.evaluate(()=>{let e=document.querySelector('.sf-symbols table'),a=[];while(e){const s=getComputedStyle(e),r=e.getBoundingClientRect();a.push({tag:e.tagName,cls:e.className,width:r.width,scroll:e.scrollWidth,display:s.display,overflowX:s.overflowX,minWidth:s.minWidth,maxWidth:s.maxWidth});e=e.parentElement}return a}));console.log('OVERFLOW',await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(el=>el.getBoundingClientRect().right>innerWidth+1&&getComputedStyle(el).position!=='absolute').slice(0,25).map(el=>({tag:el.tagName,cls:el.className,left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right,width:el.getBoundingClientRect().width}))));await page.screenshot({path:path.join(output,'窄屏待修正.png')})}
      assert.ok(size.scroll<=size.width+1,JSON.stringify(size))
      for(const m of size.math){assert.equal(m.namespace,'http://www.w3.org/1998/Math/MathML');assert.ok(m.width>0&&m.height>0)}
      if(width===390)await formulaPane.screenshot({path:path.join(output,'公式与参数-窄屏.png')})
      checks.push({case:`${width}px 页面无横向溢出、公式正常排版`,result:'PASS'})
    }
    await page.setViewportSize({width:1440,height:1000})
    for(const [tab,section] of [['separationFactor','separationFactor'],['2','riskThresholds']]){
      await page.getByRole('tab',{name:'地磁参考',exact:true}).click()
      await page.evaluate(tab=>window.fixtureRouter.push('/drilling/basic/config?tab='+tab),tab)
      await page.waitForFunction(section=>document.getElementById(section).open,section)
      assert.equal(await modelTab.getAttribute('aria-selected'),'true')
      assert.equal(await page.locator('#'+section).isVisible(),true)
      checks.push({case:`原标签地址 ${tab} 定位到防碰评价与误差模型内部对应分栏`,result:'PASS'})
    }
    assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);assert.equal(writes.length,2)
    fs.writeFileSync(path.join(output,'界面检查.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'actual ConfigPage component, isolated API responses, no database writes',checks,errors,unexpected,mocked_config_saves:writes.map(w=>({radiusMethod:w.algorithmDefaults.errorModel.radiusMethod,sfMethod:w.algorithmDefaults.errorModel.sfMethod})),database_writes:0},null,2))
    console.log('PASS:',checks.length,'UI checks; isolated saves, no database writes or runtime errors. Evidence:',output)
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
