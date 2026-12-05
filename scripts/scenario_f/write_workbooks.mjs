import fs from 'node:fs/promises'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {createRequire} from 'node:module'

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..')
const out=path.join(root,'outputs/scenario-f-six-20261205')
const require=createRequire(import.meta.url)
const {Workbook,SpreadsheetFile}=await import(require.resolve('@oai/artifact-tool',{paths:[out]}))
const read=async p=>JSON.parse(await fs.readFile(path.join(out,p),'utf8'))
const summary=await read('核验汇总.json'),metadata=await read('基本信息.json')
const headers=['MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）','水平位移（m）','平移方位（°）','水平长度（m）','狗腿度（°/30m）','备注']
const radians=d=>d*Math.PI/180
function table(rows){
  let length=0
  return rows.map((r,i)=>{
    const previous=rows[i-1]||r,dn=r.north-rows[0].north,de=r.east-rows[0].east
    const distance=Math.hypot(dn,de)
    length+=Math.hypot(r.north-previous.north,r.east-previous.east)
    const dogleg=i?Math.acos(Math.max(-1,Math.min(1,Math.cos(radians(r.inclination))*Math.cos(radians(previous.inclination))+Math.sin(radians(r.inclination))*Math.sin(radians(previous.inclination))*Math.cos(radians(r.azimuth-previous.azimuth)))))*180/Math.PI*30/(r.md-previous.md):0
    return [r.md,r.inclination,r.azimuth,r.tvd,r.north,r.east,distance,distance?(Math.atan2(de,dn)*180/Math.PI+360)%360:0,length,dogleg,i===0?'井口':'']
  })
}
async function write(name,rows,version,kind='ACTUAL',overrides={}){
  const wb=Workbook.create(),basic=wb.worksheets.add('基本信息'),sheet=wb.worksheets.add(kind==='ACTUAL'?'实钻轨迹数据':'设计轨迹数据')
  const meta={...metadata,'实钻测斜版次':version,'施工状态':kind==='ACTUAL'?'钻进中':'设计','轨迹类型':kind==='ACTUAL'?'实钻':'设计',...overrides}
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
  const preview=await wb.render({sheetName:sheet.name,range:`A${Math.max(1,data.length-4)}:F${data.length+1}`,scale:1.5,format:'png'})
  await fs.writeFile(path.join(out,name+'.png'),new Uint8Array(await preview.arrayBuffer()))
  const output=await SpreadsheetFile.exportXlsx(wb)
  await output.save(path.join(out,name+'.xlsx'))
  console.log(name,rows.length)
}
for(const [i,c] of summary.cases.entries())await write(c.name+'/实钻轨迹',await read(c.name+'/实测数据.json'),'V'+(i+1))
await write('05-水平微调/配套水平段测试设计',await read('水平段测试设计.json'),'H1','DESIGN')
await write('06-绕障/障碍邻井实钻',(await read('06-绕障/障碍邻井.json')).stations,'O1','ACTUAL',{
  '井名':'F51-绕障测试邻井','井眼名称':'F51-绕障测试邻井-井眼01',
  '施工状态':'已完钻','井口纵坐标N（m）':(await read('06-绕障/障碍邻井.json')).stations[0].north,
  '井口横坐标E（m）':(await read('06-绕障/障碍邻井.json')).stations[0].east
})
