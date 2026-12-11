import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const scriptDir=path.dirname(fileURLToPath(import.meta.url));
const project=path.resolve(scriptDir,'../../..');
const outputDir=path.join(project,'outputs/ag-design-report-20261211');
const qa=path.join(outputDir,'文件检查');await fs.mkdir(qa,{recursive:true});
const template='/Users/ermoon/Documents/临时文件/报告设计数据情况.xlsx';
const savedOnly=process.argv.includes('--saved-only');
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(savedOnly?path.join(outputDir,'A-G数据集设计情况.xlsx'):template));
const sheet=wb.worksheets.getItem('Sheet1');
if(savedOnly){
  const input=JSON.parse(await fs.readFile(path.join(outputDir,'报告输入.json'),'utf8'));
  const last=input.rows.length+1;
  const samples=[['保存后规划求解','Y1:AA12'],['保存后约束汇总',`A${last+3}:L${last+5}`]];
  for(const letter of ['F','G']){
    const row=input.rows.findIndex(r=>r[0]==='模拟区块'+letter&&r[4]==='正钻井')+2;
    samples.push([`保存后${letter}当前场景`,`R${row}:W${row}`],[`保存后${letter}规划结果`,`Y${row}:AA${row}`]);
  }
  for(const [label,range] of samples){
    const preview=await wb.render({sheetName:'Sheet1',range,scale:1,format:'png'});
    await fs.writeFile(path.join(qa,label+'.png'),new Uint8Array(await preview.arrayBuffer()));
  }
  const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:2000});
  await fs.writeFile(path.join(qa,'保存后公式扫描.ndjson'),errors.ndjson);
  console.log('已重新导入最终工作簿，完成求解、F/G当前场景及三项约束的保存后渲染');
  process.exit(0);
}
if(process.argv.includes('--preview-only')){
  for(const [label,range] of [['原模板左','A1:G1'],['原模板右','Q1:AA1']]){
    const preview=await wb.render({sheetName:'Sheet1',range,scale:1.5,format:'png'});
    await fs.writeFile(path.join(qa,label+'.png'),new Uint8Array(await preview.arrayBuffer()));
  }
  process.exit(0);
}
const renderOnly=process.argv.includes('--render-only');
const input=JSON.parse(await fs.readFile(path.join(outputDir,renderOnly?'报告几何输入.json':'报告输入.json'),'utf8'));
const rows=input.rows,last=rows.length+1,bottom=last+5;
if(JSON.stringify(sheet.getRange('A1:AA1').values[0])!==JSON.stringify(input.headers))throw new Error('原模板列名不一致');
sheet.getRangeByIndexes(1,0,rows.length,27).values=rows;
sheet.getRange(`A1:AA${bottom}`).format={font:{name:'宋体',size:11,color:'#111111'},verticalAlignment:'center',wrapText:true,rowHeight:58};
sheet.getRange('A1:AA1').format={font:{name:'宋体',size:11,bold:true,color:'#111111'},rowHeight:76,horizontalAlignment:'center'};
const widths=[16,24,29,39,17,12,58,18,19,19,60,23,20,20,20,20,25,30,25,19,48,76,26,3,25,22,68];
widths.forEach((width,i)=>sheet.getRangeByIndexes(0,i,bottom,1).format.columnWidth=width);
for(let i=0;i<rows.length;i++){
  const lines=Math.max(...rows[i].map((value,c)=>typeof value==='string'?value.split('\n').reduce((n,line)=>n+Math.max(1,Math.ceil([...line].reduce((sum,ch)=>sum+(/[^\u0000-\u00ff]/.test(ch)?2:1),0)/(widths[c]-2))),0):1));
  sheet.getRangeByIndexes(i+1,0,1,27).format.rowHeight=Math.max(24,lines*14+8);
}
sheet.getRange(`X1:X${bottom}`).format.fill='#FFFFFF';
sheet.getRange(`H2:J${last}`).setNumberFormat('0.000000 "°/30m"');sheet.getRange(`H2:J${last}`).format.horizontalAlignment='right';
sheet.getRange(`M2:P${last}`).setNumberFormat('0.000000 "m"');sheet.getRange(`M2:P${last}`).format.horizontalAlignment='right';
for(const range of [`F2:F${last}`,`Q2:Q${last}`]){sheet.getRange(range).setNumberFormat('0');sheet.getRange(range).format.horizontalAlignment='right';}
sheet.getRange(`F2:F${last}`).setNumberFormat('0"段式"');
sheet.getRange(`Z2:Z${last}`).setNumberFormat('0.000 "s"');sheet.getRange(`Y2:Z${last}`).format.horizontalAlignment='right';
sheet.freezePanes.freezeRows(1);sheet.freezePanes.freezeColumns(4);
const labels=['设计轨道是否符合狗腿度约束要求（最高6°/30m）？','是否满足方位角变化率要求（最高6°/30m）？','是否满足井斜角变化率要求（最高6°/30m）？'];
const keys=['design_maximum_dogleg','design_maximum_azimuth_rate','design_maximum_inclination_rate'];
for(let i=0;i<3;i++){
  const row=last+3+i;sheet.getRange(`A${row}:G${row}`).merge();sheet.getRange(`A${row}`).values=[[labels[i]]];
  sheet.getRange(`I${row}`).values=[['最大值（°/30m）']];sheet.getRange(`K${row}`).values=[['超限井数']];
  if(i===0){sheet.getRange(`J${row}`).values=[[input.constraint_maxima[i]]];sheet.getRange(`L${row}`).values=[[input.evidence.filter(e=>e[keys[i]]>6.000001).length]];}
  else{
    const column=i===1?'J':'I';sheet.getRange(`J${row}`).formulas=[[`=MAX(${column}2:${column}${last})`]];
    sheet.getRange(`L${row}`).formulas=[[`=COUNTIFS(${column}2:${column}${last},">6.000001")`]];
  }
  sheet.getRange(`H${row}`).formulas=[[`=IF(L${row}=0,"全部满足","存在超限")`]];
  sheet.getRange(`J${row}`).setNumberFormat('0.000000');sheet.getRange(`H${row}:L${row}`).format.horizontalAlignment='right';
  sheet.getRange(`A${row}:L${row}`).format.rowHeight=32;
}
wb.recalculate();
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:2000});
await fs.writeFile(path.join(qa,'公式扫描.ndjson'),errors.ndjson);
await fs.writeFile(path.join(qa,'核对摘要.ndjson'),(await wb.inspect({kind:'table',range:`Sheet1!A${last+3}:L${last+5}`,include:'values,formulas',tableMaxRows:3,tableMaxCols:12,maxChars:3000})).ndjson);
const samples=[['设计信息','A1:L5'],['实钻场景','M1:W5'],['规划求解','Y1:AA12'],['约束汇总',`A${last+3}:L${last+5}`],['FG当前状态','A302:F307']];
for(const [label,range] of samples){
  const preview=await wb.render({sheetName:'Sheet1',range,scale:1,format:'png'});await fs.writeFile(path.join(qa,label+'.png'),new Uint8Array(await preview.arrayBuffer()));
}
if(renderOnly)process.exit(0);
await(await SpreadsheetFile.exportXlsx(wb)).save(input.output);
const python='/Users/ermoon/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3';
const checks='/Users/ermoon/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1209.11451/skills/spreadsheets/container_tools';
execFileSync(python,[path.join(scriptDir,'repair_named_style.py'),input.output],{cwd:project});
execFileSync(python,[path.join(checks,'set_default_font.py'),input.output,'--font','宋体'],{cwd:project});
await fs.unlink(input.output+'.inspect.ndjson').catch(e=>{if(e.code!=='ENOENT')throw e;});
console.log(`按原模板填写 ${rows.length} 口井、${input.solves.length} 口正钻井的正式接口返回结果`);
