import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {gunzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const out=path.join(root,'outputs/r-rebuild-20261213');
const require=createRequire(import.meta.url);
const {Workbook,SpreadsheetFile}=await import(require.resolve('@oai/artifact-tool',{paths:[out]}));
const manifest=JSON.parse(await fs.readFile(path.join(out,'replacement-manifest.json'),'utf8'));
for(const item of manifest){
  const payload=JSON.parse(gunzipSync(await fs.readFile(item.actual_payload)));
  const wb=Workbook.create();
  for(const data of payload.sheets){
    const s=wb.worksheets.add(data.name);s.showGridLines=false;
    const cols=Math.max(...data.rows.map(r=>r.length));
    const values=data.rows.map(r=>Array.from({length:cols},(_,i)=>r[i]??null));
    const range=s.getRangeByIndexes(0,0,values.length,cols);range.values=values;range.format.font={name:'Arial Unicode MS',size:10};range.format.verticalAlignment='center';range.format.rowHeight=22;
    const h=s.getRangeByIndexes(0,0,1,cols);h.format.fill='#E8EDF3';h.format.font.bold=true;h.format.horizontalAlignment='center';h.format.rowHeight=32;
    if(data.name==='基本信息'){s.getRange('A:A').format.columnWidth=28;s.getRange('B:B').format.columnWidth=78;}
    else {s.getRange('A:A').format.columnWidth=18;s.getRange('B:D').format.columnWidth=18;s.getRange('E:F').format.columnWidth=24;s.getRange(`A2:F${Math.min(values.length,values.length-4)}`).setNumberFormat('0.000000');s.freezePanes.freezeRows(1);}
  }
  wb.recalculate();
  const file=payload.output;await(await SpreadsheetFile.exportXlsx(wb)).save(file);
  const checks=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!',options:{useRegex:true,maxResults:10}});
  await fs.writeFile(file+'.inspect.json',JSON.stringify({errors:checks},null,2));
  console.log(payload.name);
}
