import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';

const outputDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../outputs/import-ae-20261211');
const require = createRequire(import.meta.url);
const {FileBlob, SpreadsheetFile} = await import(require.resolve('@oai/artifact-tool', {paths: [outputDir]}));
const plan = JSON.parse(await fs.readFile(path.join(outputDir, '直井段修正规划.json'), 'utf8'));
const limit = Number(process.argv[2] || plan.books.length);
const start = Number(process.argv[3] || 0);
const completed = [];
for (const [index, item] of plan.books.slice(start, start + limit).entries()) {
  const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(item.source));
  if (index === 0 && start === 0) {
    const before = await workbook.render({sheetName: item.changes[0].sheet, range: 'A1:E8', scale: 1.5, format: 'png'});
    await fs.writeFile(path.join(outputDir, 'vertical-before.png'), new Uint8Array(await before.arrayBuffer()));
  }
  for (const change of item.changes) workbook.worksheets.getItem(change.sheet).getRange(change.range).values = [[0]];
  const basic = workbook.worksheets.getItem('基本信息');
  const values = basic.getUsedRange().values;
  for (let r = 0; r < values.length; r++) {
    const updated = plan.name_replacements[values[r][1]];
    if (updated) basic.getCell(r, 1).values = [[updated]];
  }
  workbook.recalculate();
  if (index === 0 && start === 0) {
    const after = await workbook.render({sheetName: item.changes[0].sheet, range: 'A1:E8', scale: 1.5, format: 'png'});
    await fs.writeFile(path.join(outputDir, 'vertical-after.png'), new Uint8Array(await after.arrayBuffer()));
  }
  await (await SpreadsheetFile.exportXlsx(workbook)).save(item.destination);
  await fs.rm(item.destination + '.inspect.ndjson', {force: true});
  completed.push({well: item.well, changes: item.changes});
  if ((index + 1) % 10 === 0) console.log(JSON.stringify({completed: index + 1, total: limit}));
}
await fs.writeFile(path.join(outputDir, `电子表格修正结果-${start}.json`), JSON.stringify(completed, null, 2) + '\n');
console.log(JSON.stringify({completed: completed.length, total: limit}));
