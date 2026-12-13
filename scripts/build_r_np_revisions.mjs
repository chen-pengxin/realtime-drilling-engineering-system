import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const out=path.join(root,'outputs/r01-r02-spatial-20261212');
const require=createRequire(import.meta.url);
const {Workbook,SpreadsheetFile}=await import(require.resolve('@oai/artifact-tool',{paths:[out]}));
const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
const items=[];
for(const n of [1,2]){
 const r=await read(path.join(out,`R0${n}-revision.json`));
 for(const kind of ['DESIGN','ACTUAL'])items.push({number:n,kind,name:r.well_name,bore:r.wellbore_name,rows:r[kind==='DESIGN'?'design':'actual']});
}
const before=await read(path.join(root,'outputs/r10-np-first-20261212/before-database.json'));
items.push({number:10,kind:'ACTUAL',name:'模拟区块R-井组10-01-绕障D',bore:'模拟区块R-井组10-01-井眼01-绕障D',rows:[...before.trajectories.ACTUAL,...await read(path.join(root,'outputs/r10-np-first-20261212/append-stations.json'))]});
const manifest=[];
for(const item of items){
 const wb=Workbook.create(),basic=wb.worksheets.add('基本信息'),survey=wb.worksheets.add(item.kind==='DESIGN'?'设计轨迹数据':'实钻轨迹数据');
 const start=item.rows[0];
 const info=[['字段','内容'],['区块','模拟区块R'],['井组',`模拟区块R-井组${String(item.number).padStart(2,'0')}`],['井名',item.name],['井眼名称',item.bore],['井型','定向井'],['施工状态','正钻井'],['井口纵坐标N（m）',Number(start.north)],['井口横坐标E（m）',Number(start.east)],['井口TVD（m）',0],['坐标基准','模拟平面坐标 网格北 N/E为绝对坐标'],['测深与垂深基准','井口为0 向下为正'],['测斜工具','模拟测斜工具'],['资料用途',item.kind==='DESIGN'?'工程设计':'测斜数据']];
 basic.getRangeByIndexes(0,0,info.length,2).values=info;
 basic.getRange('A:A').format.columnWidth=28;basic.getRange('B:B').format.columnWidth=78;
 const rows=[['MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）'],...item.rows.map(r=>['md','inclination','azimuth','tvd','north','east'].map(k=>Number(r[k])))];
 survey.getRangeByIndexes(0,0,rows.length,6).values=rows;
 survey.getRange(`A2:F${rows.length}`).setNumberFormat('0.000000');
 survey.getRange('A:D').format.columnWidth=20;survey.getRange('E:F').format.columnWidth=25;
 for(const s of [basic,survey]){s.showGridLines=false;const used=s.getUsedRange();used.format.font={name:'Arial Unicode MS',size:10};used.format.verticalAlignment='center';used.format.rowHeight=22;const h=s.getRangeByIndexes(0,0,1,s===basic?2:6);h.format.fill='#E8EDF3';h.format.font.bold=true;h.format.horizontalAlignment='center';h.format.rowHeight=32;}
 survey.freezePanes.freezeRows(1);wb.recalculate();
 const label=item.kind==='DESIGN'?'设计':'实钻',filename=path.join(out,`${item.name}-${label}.xlsx`);
 await(await SpreadsheetFile.exportXlsx(wb)).save(filename);
 for(const [sheet,range,suffix] of [[basic,'A1:B14','基准'],[survey,`A${Math.max(1,rows.length-4)}:F${rows.length}`,'末点']]){
  const preview=await wb.render({sheetName:sheet.name,range,format:'png'});await fs.writeFile(filename+`.${suffix}.png`,new Uint8Array(await preview.arrayBuffer()));
 }
 manifest.push({number:item.number,kind:item.kind,file:filename,count:item.rows.length,first:start,last:item.rows.at(-1)});
 console.log(item.number,item.kind,item.rows.length);
}
await fs.writeFile(path.join(out,'complete-workbooks.json'),JSON.stringify(manifest,null,2)+'\n');
