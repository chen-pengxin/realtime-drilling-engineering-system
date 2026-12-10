import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';

const root=path.dirname(fileURLToPath(import.meta.url));
const project=path.resolve(root,'../../..');
const source=process.argv[2]==='saved'
  ?path.join(project,'outputs/ag-design-report-20261210/A-G数据集设计情况.xlsx')
  :'/Users/ermoon/Documents/临时文件/报告设计数据情况.xlsx';
const qa=path.join(root,'文件检查');
await fs.mkdir(qa,{recursive:true});
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(source));
const sheet=wb.worksheets.getItem('Sheet1');
if(process.argv[2]==='baseline'){
  for(const [range,name] of [['A1:I3','模板_左'],['J1:S3','模板_右']]){
    const blob=await wb.render({sheetName:'Sheet1',range,format:'png',scale:1.5});
    await fs.writeFile(path.join(qa,name+'.png'),new Uint8Array(await blob.arrayBuffer()));
  }
  console.log((await wb.inspect({kind:'table',range:'Sheet1!A1:S1',tableMaxCols:19,tableMaxRows:1,maxChars:3000})).ndjson);
}else if(process.argv[2]==='saved'){
  for(const [range,name]of [['A447:I449','保存后_约束汇总'],['S1:V5','保存后_逐井约束']]){
    const blob=await wb.render({sheetName:'Sheet1',range,format:'png',scale:1.3});
    await fs.writeFile(path.join(qa,name+'.png'),new Uint8Array(await blob.arrayBuffer()));
  }
}else{
  const input=JSON.parse(await fs.readFile(path.join(root,'报告输入.json'),'utf8'));
  const data=input.rows,last=data.length+1;
  sheet.getRangeByIndexes(1,0,data.length,22).values=data;
  sheet.getRange('T1:V1').values=[['设计轨道是否符合狗腿度约束要求？（≤6°/30m）','是否满足方位角变化率？\n（最高6度/30m）','是否满足井斜角变化率？\n（最高6度/30m）']];
  sheet.getRange(`A1:V${last}`).format.font={name:'宋体',size:11,color:'#111827'};
  sheet.getRange(`A1:V${last}`).format.verticalAlignment='center';
  sheet.getRange(`A1:V${last}`).format.wrapText=true;
  sheet.getRange(`A1:V${last}`).format.rowHeight=74;
  const widths=[17,24,29,35,20,23,17,46,25,18,18,18,18,26,28,37,55,65,24,28,28,28];
  for(let i=0;i<widths.length;i++)sheet.getRangeByIndexes(0,i,last,1).format.columnWidth=widths[i];
  sheet.getRange('A1:V1').format={fill:'#E8EDF3',font:{name:'宋体',size:11,bold:true,color:'#111827'},wrapText:true,rowHeight:76,horizontalAlignment:'center',verticalAlignment:'center'};
  sheet.getRange(`A2:F${last}`).format.horizontalAlignment='left';
  sheet.getRange(`G2:G${last}`).format.horizontalAlignment='right';
  sheet.getRange(`H2:I${last}`).format.horizontalAlignment='left';
  sheet.getRange(`J2:N${last}`).format.horizontalAlignment='right';
  sheet.getRange(`O2:R${last}`).format.horizontalAlignment='left';
  sheet.getRange(`S2:S${last}`).format.horizontalAlignment='right';
  sheet.getRange(`G2:G${last}`).setNumberFormat('0.000 "°/30m"');
  sheet.getRange(`J2:M${last}`).setNumberFormat('0.000 "m"');
  sheet.getRange(`N2:N${last}`).setNumberFormat('0 "口"');
  sheet.freezePanes.freezeRows(1);
  sheet.freezePanes.freezeColumns(4);
  sheet.getRange(`T2:V${last}`).format.horizontalAlignment='right';
  sheet.getRange(`T2:V${last}`).setNumberFormat('[<=6.000001]0.000"（符合）";0.000"（不符合）"');
  sheet.getRange(`T2:V${last}`).conditionalFormats.add('cellIs',{operator:'greaterThan',formula:6.000001,format:{fill:'#FEE2E2',font:{color:'#991B1B',bold:true}}});
  const table=sheet.tables.add(`A1:V${last}`,true,'AGDesignReport');
  table.showFilterButton=true;
  for(let i=0;i<data.length;i++)if(typeof data[i][18]==='number')sheet.getRange(`S${i+2}`).setNumberFormat(data[i][18]>2000?'0"（是）"':'0"（否）"');
  // 原模板字段和顺序不变；汇总、单位及计算定义放在明细表之后。
  const begin=last+3;
  sheet.getRange(`A${begin}:I${begin}`).values=[['A–G设计情况汇总（2026-12-10）',...Array(8).fill(null)]];
  sheet.getRange(`A${begin}:I${begin}`).format={font:{name:'宋体',size:11,bold:true},rowHeight:26};
  const summaryHeaders=['区块','井数','井组数','已钻井','正钻井','设计井','水平井','井斜范围不符','测点数>2000的井'];
  sheet.getRangeByIndexes(begin,0,1,9).values=[summaryHeaders];
  sheet.getRangeByIndexes(begin,0,1,9).format={fill:'#E8EDF3',font:{name:'宋体',size:11,bold:true},wrapText:true,rowHeight:30,horizontalAlignment:'center'};
  for(let i=0;i<7;i++){
    const r=begin+2+i;
    sheet.getRange(`A${r}:I${r}`).values=[[`模拟区块${'ABCDEFG'[i]}`,null,input.groups[i],null,null,null,null,null,null]];
    sheet.getRange(`B${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r})`]];
    sheet.getRange(`D${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$E$2:$E$${last},"已钻井")`]];
    sheet.getRange(`E${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$E$2:$E$${last},"正钻井")`]];
    sheet.getRange(`F${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$E$2:$E$${last},"设计井")`]];
    sheet.getRange(`G${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$I$2:$I$${last},"水平井*")`]];
    sheet.getRange(`H${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$I$2:$I$${last},"范围外*")`]];
    sheet.getRange(`I${r}`).formulas=[[`=COUNTIFS($A$2:$A$${last},A${r},$S$2:$S$${last},">2000")`]];
  }
  const total=begin+9;
  sheet.getRange(`A${total}`).values=[['合计']];
  for(const c of 'BCDEFGHI')sheet.getRange(`${c}${total}`).formulas=[[`=SUM(${c}${begin+2}:${c}${total-1})`]];
  sheet.getRange(`A${begin+2}:I${total}`).format={font:{name:'宋体',size:11},rowHeight:22,verticalAlignment:'center'};
  sheet.getRange(`B${begin+2}:I${total}`).format.horizontalAlignment='right';
  sheet.getRange(`A${total}:I${total}`).format.font.bold=true;
  sheet.getRange(`A${total}:I${total}`).format.borders={top:{style:'thin',color:'#9CA3AF'}};
  // 按追加要求分别增加三行约束汇总。
  for(const [index,col]of ['T','U','V'].entries()){
    const r=total+3+index;
    const label=['设计轨道是否符合狗腿度约束要求？','是否满足方位角变化率（最高6度/30m）？','是否满足井斜角变化率（最高6度/30m）？'][index];
    sheet.getRange(`A${r}:D${r}`).merge();sheet.getRange(`A${r}`).values=[[label]];
    sheet.getRange(`E${r}`).formulas=[[`=IF(COUNT(${col}2:${col}${last})<>$B$${total},"数据不完整",IF(COUNTIFS(${col}2:${col}${last},">6.000001")=0,"全部符合","存在不符合"))`]];
    sheet.getRange(`F${r}`).values=[['最大值（°/30m）']];
    sheet.getRange(`G${r}`).formulas=[[`=MAX(${col}2:${col}${last})`]];
    sheet.getRange(`H${r}`).values=[['不符合井数']];
    sheet.getRange(`I${r}`).formulas=[[`=COUNTIFS(${col}2:${col}${last},">6.000001")`]];
    sheet.getRange(`A${r}:I${r}`).format={font:{name:'宋体',size:11},wrapText:true,rowHeight:30,verticalAlignment:'center'};
    sheet.getRange(`G${r}`).setNumberFormat('0.000');
  }
  let noteRow=total+8;
  for(const [title,text] of input.notes){
    sheet.getRange(`A${noteRow}`).values=[[title]];
    sheet.getRange(`B${noteRow}:I${noteRow}`).merge();
    sheet.getRange(`B${noteRow}`).values=[[text]];
    sheet.getRange(`A${noteRow}:I${noteRow}`).format={font:{name:'宋体',size:11},wrapText:true,rowHeight:42,verticalAlignment:'center'};
    noteRow++;
  }
  // 内存中逐项检查零值、边界、超限与缺失数值，恢复后再保存。
  let tested=0;
  for(const [i,col]of ['T','U','V'].entries()){
    const constraintRow=total+3+i,saved=data[0][19+i];
    for(const [testValue,expectedStatus,expectedCount]of [[7,'存在不符合',1],[6,'全部符合',0],[6.000002,'存在不符合',1],[0,'全部符合',0],[null,'数据不完整',0]]){
      sheet.getRange(`${col}2`).values=[[testValue]];wb.recalculate();
      if(sheet.getRange(`E${constraintRow}`).values[0][0]!==expectedStatus || sheet.getRange(`I${constraintRow}`).values[0][0]!==expectedCount)throw new Error(`${col}列约束汇总联动不符合预期`);
      const expectedMax=Math.max(...data.slice(1).map(row=>row[19+i]),testValue??0);
      if(Math.abs(sheet.getRange(`G${constraintRow}`).values[0][0]-expectedMax)>1e-9)throw new Error(`${col}列最大值联动不符合预期`);
      tested++;
    }
    sheet.getRange(`${col}2`).values=[[saved]];
  }
  console.log(`约束汇总联动检查通过：${tested}项`);
  wb.recalculate();
  console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!',options:{useRegex:true,maxResults:20},maxChars:2000})).ndjson);
  console.log((await wb.inspect({kind:'table',range:`Sheet1!A${begin+1}:I${total}`,tableMaxCols:9,tableMaxRows:9,maxChars:3500})).ndjson);
  const samples=[['A1:I5','明细_左'],['J1:S5','明细_右'],['S1:V5','约束_逐井'],[`A${begin}:I${total}`,'汇总'],[`A${total+3}:I${total+5}`,'约束_汇总']];
  samples.push([`A${total+8}:I${noteRow-1}`,'填报口径']);
  for(const index of input.sample_row_indices){const r=index+2;samples.push([`O${r}:S${r}`,'场景_'+r]);}
  for(const [range,name]of samples){
    const blob=await wb.render({sheetName:'Sheet1',range,format:'png',scale:1.3});
    await fs.writeFile(path.join(qa,name+'.png'),new Uint8Array(await blob.arrayBuffer()));
  }
  const output=path.resolve(project,input.output);
  if(!output.startsWith(project+path.sep))throw new Error('输出必须位于当前项目内');
  await fs.mkdir(path.dirname(output),{recursive:true});
  await(await SpreadsheetFile.exportXlsx(wb)).save(output);
  const python=path.resolve(path.dirname(process.execPath),'../../python/bin/python3');
  execFileSync(python,[path.join(root,'恢复模板样式标识.py'),output,source],{stdio:'inherit'});
  const styleTools='/Users/ermoon/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1209.11451/skills/spreadsheets/container_tools';
  execFileSync(python,[path.join(styleTools,'set_default_font.py'),output,'--font','宋体'],{stdio:'inherit'});
  console.log(output);
}
