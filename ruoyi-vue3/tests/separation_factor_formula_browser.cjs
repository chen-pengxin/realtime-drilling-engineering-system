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
  window.fixtureContext=useDrillingContext();window.fixtureReady=true;
  </script></html>`
  const errors=[],unexpected=[],writes=[],checks=[]
  const browser=await chromium.launch({headless:true,executablePath:process.env.DRILLING_BROWSER_EXECUTABLE})
  const page=await browser.newPage({viewport:{width:1500,height:1050}})
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/__sf_display__',route=>route.fulfill({contentType:'text/html',body:html}))
  await page.route('**/dev-api/**',async route=>{
    const req=route.request(),endpoint=new URL(req.url()).pathname.replace('/dev-api','')
    if(req.method()!=='GET'){writes.push(endpoint);return route.fulfill({status:500,json:{msg:'No writes allowed in this UI test'}})}
    let body
    if(endpoint==='/api/algorithm/engine/catalog')body={models:[{name:'iscwsa_rev0',settings:defaults.errorModel.settings}],algorithms:['SLSQP']}
    else if(endpoint==='/api/drilling/fields')body=[{field_id:1,block_id:1,block_name:'测试区块',field_name:'测试井场'}]
    else if(endpoint.endsWith('/configs/current'))body={field_id:1,engineering_config_version:1,config_version:1,coordinate_system:'LOCAL_ENU',north_reference:'GRID_NORTH',length_unit:'m',angle_unit:'deg',tvd_positive:'D',algorithm_defaults_json:JSON.stringify(defaults)}
    else if(endpoint.endsWith('/configs'))body=[{config_version:1,status:'0'}]
    else if(endpoint.endsWith('/models'))body={models:[]}
    else if(endpoint.endsWith('/registry/wellbores'))body=[]
    else if(/\/(wells|files|training\/templates)$/.test(endpoint))body=[]
    else{unexpected.push(endpoint);return route.fulfill({status:500,json:{msg:'Unexpected fixture request'}})}
    await route.fulfill({json:body})
  })
  try{
    await page.goto(base+'/__sf_display__')
    await page.waitForFunction(()=>window.fixtureReady&&window.fixtureContext.currentConfig.value?.engineering_config_version===1)
    await page.locator('.sf-formula math').first().waitFor()
    assert.equal(await page.locator('.sf-formula .sf-equation mfrac').count(),2)
    assert.ok(await page.locator('.sf-equation msqrt msub').count()>=1)
    assert.ok(await page.getByRole('spinbutton',{name:'井间安全裕度 Sₘ（m）',exact:true}).isVisible())
    assert.ok(await page.getByRole('spinbutton',{name:'轨迹离散弦高误差限 ε（m）',exact:true}).isVisible())
    let text=await page.locator('.sf-formula').innerText()
    assert.doesNotMatch(text,/工程默认推荐可人工覆盖|附加净距|λmax/)
    await page.locator('.formula-field').screenshot({path:path.join(output,'公式与参数-默认.png')})
    checks.push({case:'默认线性叠加、长半轴公式和逐项参数',result:'PASS'})
    const allowance=page.getByRole('spinbutton',{name:'井间安全裕度 Sₘ（m）',exact:true})
    await allowance.fill('1.5');await allowance.press('Tab')
    const row=page.locator('.sf-symbols tbody tr').filter({has:page.getByRole('cell',{name:'井间安全裕度',exact:true})})
    assert.equal(await row.locator('td').nth(2).innerText(),'1.5')
    await page.locator('.formula-field .el-select').click()
    await page.getByRole('option',{name:'独立误差平方和开方',exact:true}).click()
    await page.getByRole('spinbutton',{name:'独立位置误差标准差 σₚₐ（m）',exact:true}).waitFor()
    assert.ok(await page.locator('.sf-equation').first().locator('msqrt').count()>0)
    assert.match(await page.locator('.sf-formula').innerText(),/独立位置误差标准差/)
    await page.locator('.formula-field').screenshot({path:path.join(output,'公式与参数-平方和开方.png')})
    checks.push({case:'平方和开方切换及参数当前值联动',result:'PASS'})
    const radiusField=page.locator('.el-form-item').filter({has:page.locator('.el-form-item__label').filter({hasText:'不确定性半径计算方法'})})
    for(const label of ['垂足曲线法','误差椭球最小距离法','不确定椭圆柱法（ECoU）','误差椭球长半轴（简化式）']){
      await radiusField.locator('.el-select').click();await page.getByRole('option',{name:label,exact:true}).click()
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
      if(width===390)await page.locator('.formula-field').screenshot({path:path.join(output,'公式与参数-窄屏.png')})
      checks.push({case:`${width}px 页面无横向溢出、公式正常排版`,result:'PASS'})
    }
    assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);assert.deepEqual(writes,[])
    fs.writeFileSync(path.join(output,'界面检查.json'),JSON.stringify({project:'realtime-drilling-engineering-system',scope:'actual ConfigPage component, isolated API responses, no database writes',checks,errors,unexpected,writes},null,2))
    console.log('PASS:',checks.length,'UI checks; no API writes or runtime errors. Evidence:',output)
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
