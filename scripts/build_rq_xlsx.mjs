import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {gunzipSync} from 'node:zlib';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const output=path.join(root,'outputs/rq-simulated-20261212');
const require=createRequire(import.meta.url);
const {Workbook,SpreadsheetFile}=await import(require.resolve('@oai/artifact-tool',{paths:[output]}));
const manifest=JSON.parse(await fs.readFile(path.join(output,'export-manifest.json'),'utf8'));
await fs.mkdir(path.join(output,'previews'),{recursive:true});
for(const item of manifest){
 if(process.argv[2]&&item.block!==process.argv[2])continue;
 const input=JSON.parse(gunzipSync(await fs.readFile(item.payload)));
 const wb=Workbook.create();
 for(const data of input.sheets){
  const s=wb.worksheets.add(data.name);s.showGridLines=false;
  const cols=Math.max(...data.rows.map(r=>r.length));
  const values=data.rows.map(r=>Array.from({length:cols},(_,i)=>r[i]??null));
  const range=s.getRangeByIndexes(0,0,values.length,cols);range.values=values;
  range.format.font={name:'Arial Unicode MS',size:10};range.format.verticalAlignment='center';range.format.rowHeight=22;
  const h=s.getRangeByIndexes(0,0,1,cols);h.format.fill='#E8EDF3';h.format.font.bold=true;h.format.horizontalAlignment='center';h.format.rowHeight=32;
  if(data.name==='基本信息'){s.getRange('A:A').format.columnWidth=28;s.getRange('B:B').format.columnWidth=75;}
  else{
   for(const [r,w] of [['A:D',18],['E:F',23],['G:J',18],['K:K',32]])s.getRange(r).format.columnWidth=w;
   s.getRange(`A2:J${input.actual_count+1}`).setNumberFormat('0.000000');s.freezePanes.freezeRows(1);
   s.mergeCells(`A${input.target_title_row}:K${input.target_title_row}`);
   const th=s.getRange(`A${input.target_header_row}:K${input.target_header_row}`);th.format.fill='#E8EDF3';th.format.font.bold=true;th.format.horizontalAlignment='center';th.format.rowHeight=32;
   s.getRange(`B${input.target_header_row+1}:F${values.length}`).setNumberFormat('0.000000');
  }
 }
 wb.recalculate();
 for(const [sheet,range,label] of [['基本信息','A1:B15','basic'],['实钻轨迹数据',`A${Math.max(1,input.actual_count-3)}:K${input.target_header_row+input.target_count}`,'latest']]){
  const im=await wb.render({sheetName:sheet,range,scale:1,format:'png'});
  await fs.writeFile(path.join(output,'previews',`${input.name}-${label}.png`),new Uint8Array(await im.arrayBuffer()));
 }
 const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!',options:{useRegex:true,maxResults:10}});
 await(await SpreadsheetFile.exportXlsx(wb)).save(input.output);
 item.xlsx_sha256=createHash('sha256').update(await fs.readFile(input.output)).digest('hex');
 item.docx_sha256=createHash('sha256').update(await fs.readFile(item.docx)).digest('hex');
 await fs.rm(input.output+'.inspect.ndjson',{force:true});
 console.log(input.name);
}
await fs.writeFile(path.join(output,'export-manifest.json'),JSON.stringify(manifest,null,2)+'\n');
