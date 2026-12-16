import fs from 'node:fs/promises';
import path from 'node:path';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';

const root = '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system';
const buildDir = path.join(root, 'outputs/stage-report-replanned-20261217/.build');
const candidatePath = path.join(buildDir, 'assembled.pptx');
const presentation = await PresentationFile.importPptx(await FileBlob.load(candidatePath));
const inspected = await presentation.inspect({
  select: '$.slides[*]',
  include: ['id', 'index', 'title', 'elements.name', 'elements.text', 'notes.text'],
});
if (inspected.records.length !== 43) throw new Error(`Expected 25 slides, got ${inspected.records.length}`);
for (const slide of inspected.records) {
  if (!slide.notes?.text?.includes('建议用时')) throw new Error(`Missing speaker timing on slide ${slide.index + 1}`);
}
const rendered = await presentation.render();
for (let i = 0; i < rendered.length; i++) {
  const stem = `review-${String(i + 1).padStart(2, '0')}`;
  await fs.writeFile(path.join(buildDir, `${stem}.png`), new Uint8Array(await rendered[i].arrayBuffer()));
  await fs.writeFile(path.join(buildDir, `${stem}.layout.json`), await rendered[i].layout.text());
}
const montage = await presentation.render({ montage: { format: 'png', slideWidth: 560, columns: 3, gap: 18, padding: 18 } });
await fs.writeFile(path.join(buildDir, 'review-montage.png'), new Uint8Array(await montage.arrayBuffer()));
await fs.writeFile(path.join(buildDir, 'review-inspect.json'), JSON.stringify(inspected.records, null, 2));
console.log(JSON.stringify({ slides: inspected.records.length, renderFiles: rendered.length, montage: path.join(buildDir, 'review-montage.png') }));
