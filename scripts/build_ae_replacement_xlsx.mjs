import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {gunzipSync} from 'node:zlib';
import {createRequire} from 'node:module';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const output = path.join(root, 'outputs/ae-replacement-20261211');
const require = createRequire(import.meta.url);
const {Workbook, SpreadsheetFile} = await import(require.resolve('@oai/artifact-tool', {paths: [output]}));
const start = Number(process.argv[2] || 0);
const count = Number(process.argv[3] || 300);
const files = (await fs.readdir(path.join(output, '表格输入'))).filter(f => f.endsWith('.json.gz')).sort();
const completed = [];
for (const filename of files.slice(start, start + count)) {
  const input = JSON.parse(gunzipSync(await fs.readFile(path.join(output, '表格输入', filename))).toString());
  if (!path.resolve(input.output).startsWith(output + path.sep)) throw new Error('Output outside replacement package');
  const wb = Workbook.create();
  for (const data of input.sheets) {
    const sheet = wb.worksheets.add(data.name);
    const cols = Math.max(...data.rows.map(r => r.length));
    const values = data.rows.map(r => Array.from({length: cols}, (_, c) => r[c] ?? null));
    const range = sheet.getRangeByIndexes(0, 0, values.length, cols);
    range.values = values;
    range.format.font = {name: 'Arial Unicode MS', size: 10};
    range.format.verticalAlignment = 'center';
    range.format.rowHeight = 22;
    const header = sheet.getRangeByIndexes(0, 0, 1, cols);
    header.format.fill = '#E8EDF3';
    header.format.font.bold = true;
    header.format.horizontalAlignment = 'center';
    header.format.rowHeight = 32;
    if (data.name === '基本信息') {
      sheet.getRange('A:A').format.columnWidth = 28;
      sheet.getRange('B:B').format.columnWidth = 75;
    } else {
      sheet.getRange('A:D').format.columnWidth = 18;
      sheet.getRange('E:F').format.columnWidth = 23;
      sheet.getRange('G:J').format.columnWidth = 18;
      sheet.getRange('K:K').format.columnWidth = 28;
      sheet.getRange(`A2:J${input.actual_count + 1}`).setNumberFormat('0.000000');
      sheet.freezePanes.freezeRows(1);
      sheet.mergeCells(`A${input.target_title_row}:K${input.target_title_row}`);
      const targetHeader = sheet.getRange(`A${input.target_header_row}:K${input.target_header_row}`);
      targetHeader.format.fill = '#E8EDF3';
      targetHeader.format.font.bold = true;
      targetHeader.format.horizontalAlignment = 'center';
      targetHeader.format.rowHeight = 32;
      sheet.getRange(`B${input.target_header_row + 1}:J${values.length}`).setNumberFormat('0.000000');
    }
  }
  wb.recalculate();
  if (start === 0 && completed.length === 0) {
    for (const [name, range, label] of [['基本信息', 'A1:B16', '基本信息'], ['实钻轨迹数据', 'A1:K8', '实钻表头'], ['实钻轨迹数据', `A${input.target_title_row}:K${input.target_header_row + input.target_count}`, '实钻靶点']]) {
      const image = await wb.render({sheetName: name, range, scale: 1.5, format: 'png'});
      await fs.writeFile(path.join(output, label + '.png'), new Uint8Array(await image.arrayBuffer()));
    }
  }
  await (await SpreadsheetFile.exportXlsx(wb)).save(input.output);
  await fs.rm(input.output + '.inspect.ndjson', {force: true});
  completed.push({well: input.name, rows: input.actual_count, file: path.relative(root, input.output)});
  console.log(JSON.stringify({completed: completed.length, well: input.name}));
}
await fs.writeFile(path.join(output, `xlsx-build-${start}.json`), JSON.stringify(completed, null, 2) + '\n');
