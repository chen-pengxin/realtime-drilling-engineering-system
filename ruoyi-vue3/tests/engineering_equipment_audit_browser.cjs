// Visible production components with real read-only parse results and in-memory writes.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const root=path.resolve(__dirname,'../..'),base='http://127.0.0.1:5173'
const out=path.join(root,'docs/evidence/engineering-audit-20261207/equipment');fs.mkdirSync(out,{recursive:true})
class CDP{
 constructor(ws){this.ws=ws;this.id=0;this.pending=new Map();this.listeners=new Map();ws.onmessage=e=>{const d=JSON.parse(e.data);if(d.id){const p=this.pending.get(d.id);this.pending.delete(d.id);d.error?p.reject(Error(d.error.message)):p.resolve(d.result)}else for(const f of this.listeners.get(d.method)||[])f(d.params)}}
 static async connect(url){const ws=new WebSocket(url);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});return new CDP(ws)}
 send(method,params={}){return new Promise((resolve,reject)=>{const id=++this.id;this.pending.set(id,{resolve,reject});this.ws.send(JSON.stringify({id,method,params}))})}
 on(method,f){this.listeners.set(method,[...(this.listeners.get(method)||[]),f])}
 async evaluate(expression){const r=await this.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
 async until(expression){const end=Date.now()+20000;while(Date.now()<end){if(await this.evaluate(expression))return;await new Promise(r=>setTimeout(r,100))}throw Error('Timed out: '+expression)}
}
let page
;(async()=>{
 const parse=name=>JSON.parse(fs.readFileSync(path.join(root,'.local-runtime/engineering-audit-20261207',name+'.parsed.json'),'utf8'))
 const shift=parse('双47-62YH4井钻井工程班报表.docx'),mud=parse('双47-62YH4钻井液班报表.docx'),history=parse('李20-24井钻井工程井史.docx'),design=parse('李20-24井钻井工程设计-斜小井眼.pdf')
 const equipment={...history.metadata.engineering_tables,mud_performance:mud.metadata.engineering_tables.mud_performance.slice(0,4),drilling_logs:shift.metadata.engineering_tables.drilling_logs.slice(0,5),formations:design.metadata.engineering_tables.formations.slice(0,3)}
 equipment.drilling_time=[{md:100,wob:50,rpm:null,_source_count:2,_conflicts:{rpm:[60,120]},_merge_status:'CONFLICT'}]
 const hash=JSON.parse(fs.readFileSync(path.join(root,'ruoyi-vue3/node_modules/.vite/deps/_metadata.json'),'utf8')).browserHash
 const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:16px;font-family:sans-serif}nav{display:flex;gap:12px;margin-bottom:18px}.equipment-form .el-input-number{width:100%}</style><div id="app"></div><script type="module">
 import {createApp,h,ref,reactive} from '/node_modules/.vite/deps/vue.js?v=${hash}';import {createPinia} from '/node_modules/.vite/deps/pinia.js?v=${hash}';import ElementPlus from '/node_modules/.vite/deps/element-plus.js?v=${hash}';import * as icons from '/node_modules/.vite/deps/@element-plus_icons-vue.js?v=${hash}';import Equipment from '/src/views/drilling/basic/survey/EngineeringEquipmentTables.vue';import SourceReview from '/src/views/drilling/basic/survey/SourceReview.vue';
 window.previousStorage=Object.fromEntries(Object.entries(localStorage));const category=ref('mud_performance'),equipment=reactive(${JSON.stringify(equipment)});window.fixtureEquipment=equipment;
 const app=createApp({setup(){return()=>h('main',{},[h('nav',{},[['mud_performance','日钻井液性能'],['drilling_logs','钻井日志'],['formations','地层数据'],['tools','钻具参数'],['drilling_time','钻时数据']].map(([value,label])=>h('button',{onClick:()=>category.value=value},label)).concat(h('button',{onClick:()=>window.review.show({source_id:71,field_id:1,original_name:'双47-62YH4井钻井工程班报表.docx'})},'来源资料确认'))),h(Equipment,{ref:v=>window.equipment=v,fieldId:1,boreId:31,category:category.value,equipment,revision:'memory',writable:true,onSaved:()=>window.saved=true}),h(SourceReview,{ref:v=>window.review=v,fieldId:1})])}});app.use(createPinia()).use(ElementPlus);app.component('Pagination',{template:'<span></span>'});for(const [k,v]of Object.entries(icons))app.component(k,v);app.mount('#app');window.fixtureReady=true;
 </script></html>`
 const target=await(await fetch('http://127.0.0.1:19223/json/new?about:blank',{method:'PUT'})).json();page=await CDP.connect(target.webSocketDebuggerUrl)
 const errors=[],unexpected=[],mutations=[]
 page.on('Runtime.exceptionThrown',p=>errors.push(p.exceptionDetails.exception?.description||p.exceptionDetails.text))
 page.on('Runtime.consoleAPICalled',p=>{if(p.type==='error')errors.push(p.args.map(a=>a.value||a.description).join(' '))})
 page.on('Fetch.requestPaused',async p=>{
  const fulfill=(body,type='application/json',code=200)=>page.send('Fetch.fulfillRequest',{requestId:p.requestId,responseCode:code,responseHeaders:[{name:'Content-Type',value:type}],body:Buffer.from(typeof body==='string'?body:JSON.stringify(body)).toString('base64')})
  const endpoint=new URL(p.request.url).pathname.replace('/dev-api','')
  if(endpoint==='/__engineering_equipment_audit__')return fulfill(html,'text/html')
  if(endpoint.endsWith('/sources/71/review'))return fulfill({status:'PENDING',diagnostics_json:JSON.stringify(shift.diagnostics),metadata:shift.metadata,proposed:{well:'模拟资料核对井',wellbore:'主井眼'},neighbor_options:[],extractions:[]})
  if(endpoint.endsWith('/engineering-data/drilling_time')&&p.request.method==='PUT'){const body=JSON.parse(p.request.postData);mutations.push(body);return fulfill({equipment:{drilling_time:body.rows},equipment_revision:'memory-2'})}
  unexpected.push(endpoint);await fulfill({code:500,msg:'Unexpected isolated request'},'application/json',500)
 })
 await page.send('Runtime.enable');await page.send('Page.enable');await page.send('Fetch.enable',{patterns:[{urlPattern:'*__engineering_equipment_audit__*'},{urlPattern:'*/dev-api/*'}]});await page.send('Emulation.setDeviceMetricsOverride',{width:1580,height:1000,deviceScaleFactor:1,mobile:false});await page.send('Page.navigate',{url:base+'/__engineering_equipment_audit__'});await page.send('Page.bringToFront');await page.until('window.fixtureReady&&document.querySelectorAll(".appendix-table .el-table__row").length===4')
 const click=async text=>page.evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)});if(!b)throw Error('Button missing');b.click()})()`)
 const shot=async name=>{await new Promise(r=>setTimeout(r,200));const s=await page.send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(out,name+'.png'),Buffer.from(s.data,'base64'))}
 assert.ok(await page.evaluate(`document.body.innerText.includes('2023-07-28')&&document.body.innerText.includes('取样时间')`));await shot('mud-samples')
 await click('钻井日志');await page.until(`document.body.innerText.includes('作业井段')&&document.body.innerText.includes('2023-07-27')`);await shot('drilling-log')
 await click('地层数据');await page.until(`document.body.innerText.includes('设计底界垂深')`);await shot('design-geology')
 await click('钻时数据');await page.until(`document.body.innerText.includes('来源冲突')`);await click('修改');await page.until(`document.querySelector('.el-dialog')?.textContent.includes('60 / 120')`);await shot('source-conflict')
 await page.evaluate(`window.equipment.$.setupState.form.rpm=90`);await click('保存');await page.until('window.saved');assert.equal(mutations.length,1);assert.equal(mutations[0].rows[0].rpm,90);assert.ok(!('_conflicts'in mutations[0].rows[0]))
 await click('来源资料确认');await page.until(`document.querySelector('.coverage-table .el-table__row')`);await page.evaluate(`document.querySelector('.evidence-collapse .el-collapse-item__header').click()`);await page.evaluate(`document.querySelector('.coverage-table').scrollIntoView({block:'center'})`);await new Promise(r=>setTimeout(r,400));assert.ok(await page.evaluate(`document.body.innerText.includes('字段量纲不符')`));await shot('source-coverage')
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({errors,unexpected,mutations:mutations.length,mudRows:4,coverage:shift.metadata.engineering_table_coverage.length},null,2));console.log('Equipment browser passed')
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{if(page){await page.evaluate(`if(window.previousStorage){localStorage.clear();for(const[k,v]of Object.entries(window.previousStorage))localStorage.setItem(k,v)}`).catch(()=>{});await page.send('Page.navigate',{url:'about:blank'}).catch(()=>{});page.ws.close()}})
