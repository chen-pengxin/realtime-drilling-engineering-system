import fs from 'node:fs/promises'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {createRequire} from 'node:module'
import {execFileSync} from 'node:child_process'

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..')
const npOnly=process.argv.includes('--np-only')
const source=path.join(root,'outputs/scenario-f-six-20261205')
const out=npOnly?path.join(root,'outputs/f51-np-20261216'):source
const require=createRequire(import.meta.url)
const {Workbook,SpreadsheetFile}=await import(require.resolve('@oai/artifact-tool',{paths:[out]}))
const read=async p=>JSON.parse(await fs.readFile(path.join(out,p),'utf8'))
const summary=npOnly?null:await read('核验汇总.json')
const metadata=JSON.parse(await fs.readFile(path.join(source,'基本信息.json'),'utf8'))
const headers=['MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）','水平位移（m）','平移方位（°）','水平长度（m）','狗腿度（°/30m）','备注']

function table(rows){
  const result=execFileSync(path.join(root,'algorithm-server/.venv/bin/python'),['-c',
    'import json,sys; from scripts.scenario_f.generate_six_states import workbook_values; print(json.dumps(workbook_values(json.load(sys.stdin)),allow_nan=False))'],
    {cwd:root,input:JSON.stringify(rows),encoding:'utf8',maxBuffer:20*1024*1024})
  return JSON.parse(result)
}
async function write(name,rows,version,kind='ACTUAL',overrides={}){
  const wb=Workbook.create(),basic=wb.worksheets.add('基本信息'),sheet=wb.worksheets.add(kind==='ACTUAL'?'实钻轨迹数据':'设计轨迹数据')
  const meta={...metadata,'实钻测斜版次':version,'施工状态':kind==='ACTUAL'?'正钻井':'设计井','轨迹类型':kind==='ACTUAL'?'实钻':'设计',...overrides}
  const fields=[['字段','值'],...Object.entries(meta)]
  basic.getRange(`A1:B${fields.length}`).values=fields
  basic.getRange(`A1:B${fields.length}`).format.font={name:'Helvetica Neue',size:10}
  basic.getRange('A1:B1').format.fill='#F2F2F2'
  basic.getRange('A1:A30').format.columnWidth=30
  basic.getRange('B1:B30').format.columnWidth=60
  basic.getRange(`A1:B${fields.length}`).format.rowHeight=14
  const data=table(rows)
  sheet.getRange(`A1:K${data.length+1}`).values=[headers,...data]
  sheet.getRange(`A1:K${data.length+1}`).format.font={name:'Helvetica Neue',size:10}
  sheet.getRange(`A1:K${data.length+1}`).format.rowHeight=14
  sheet.getRange('A1:K1').format.fill='#F2F2F2'
  sheet.getRange('A1:K1').format.font.bold=true
  sheet.getRange('A1:K1').format.horizontalAlignment='center'
  sheet.getRange(`A2:J${data.length+1}`).format.horizontalAlignment='right'
  sheet.getRange(`A2:J${data.length+1}`).setNumberFormat('0.000000')
  sheet.getRange('A1:J1').format.columnWidth=22
  sheet.getRange('K1').format.columnWidth=28
  basic.showGridLines=false;sheet.showGridLines=false
  sheet.freezePanes.freezeRows(1);sheet.freezePanes.freezeColumns(1)
  wb.recalculate()
  if(npOnly){
    console.log((await wb.inspect({kind:'table',range:sheet.name+'!A1:K3',include:'values,formulas',tableMaxRows:3,tableMaxCols:11})).ndjson)
    console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME[?]|#N/A|#NUM!|#NULL!',options:{useRegex:true}})).ndjson)
    for(const [tab,range] of [[basic,'A1:B'+fields.length],[sheet,'A1:K5']]){
      const image=await wb.render({sheetName:tab.name,range,scale:1,format:'png'})
      await fs.writeFile(path.join(out,tab.name+'.png'),new Uint8Array(await image.arrayBuffer()))
    }
  }
  const preview=await wb.render({sheetName:sheet.name,range:`A${Math.max(1,data.length-4)}:F${data.length+1}`,scale:1.5,format:'png'})
  await fs.writeFile(path.join(out,name+'.png'),new Uint8Array(await preview.arrayBuffer()))
  const output=await SpreadsheetFile.exportXlsx(wb)
  await output.save(path.join(out,name+'.xlsx'))
  console.log(name,rows.length)
}
if(npOnly){
  await write('实钻轨迹',await read('实测数据.json'),'V7','ACTUAL',{'测斜数据范围':'完整模拟井段'})
}else{
  const selected=process.argv.includes('--all')?summary.cases:summary.cases.slice(1)
  for(const c of selected)await write(c.name+'/实钻轨迹',await read(c.name+'/实测数据.json'),'V'+(summary.cases.indexOf(c)+1))
  await write('05-水平微调/配套水平段测试设计',await read('水平段测试设计.json'),'H1','DESIGN')
  await write('06-绕障/障碍邻井实钻',(await read('06-绕障/障碍邻井.json')).stations,'O1','ACTUAL',{
    '井名':'F51-绕障测试邻井','井眼名称':'F51-绕障测试邻井-井眼01',
    '施工状态':'已钻井','井口纵坐标N（m）':(await read('06-绕障/障碍邻井.json')).stations[0].north,
    '井口横坐标E（m）':(await read('06-绕障/障碍邻井.json')).stations[0].east
  })
}
