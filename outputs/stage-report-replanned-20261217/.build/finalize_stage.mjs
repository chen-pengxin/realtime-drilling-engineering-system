import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import fsSync from 'node:fs';
import { pathToFileURL } from 'node:url';

const root = '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system';
const dir = path.join(root, 'outputs/stage-report-replanned-20261217');
const buildDir = path.join(dir, '.build');
const templatePath = '/Users/ermoon/Documents/项目报告/答辩PPT/结题汇报.pptx';
const candidatePath = path.join(buildDir, 'assembled.pptx');
const finalPath = path.join(dir, 'final/密集井网防碰与轨迹预测系统_阶段性汇报_重编定稿_v3.pptx');
const skillDir = '/Users/ermoon/.codex/plugins/cache/openai-primary-runtime/presentations/26.1215.10338/skills/presentations';
const templateSha256 = crypto.createHash('sha256').update(await fs.readFile(templatePath)).digest('hex');
const runtimeEnv = { ...process.env, RUNTIME_NODE_MODULES: '/Users/ermoon/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules' };
const originalEnv = { ...process.env };
Object.assign(process.env, runtimeEnv);
const { finalizePresentation } = await import(pathToFileURL(path.join(skillDir, 'container_tools/artifact_tool_utils.mjs')).href);
const result = await finalizePresentation({
  requestedSlideCount: 43,
  requestedContentSlideCount: 42,
  sourceTemplatePath: templatePath,
  sourcePresentationPath: templatePath,
  requiredTemplateReferenceSlides: [1, 2, 3],
  minimumTemplateCoverageRatio: 1,
  requiredNativeTableOwnerSlides: [31,32,33,34,35,36,37,38,39,40,41,42,43],
  requiredNativeChartOwnerSlides: [],
  workspaceDir: root,
  candidatePath,
  finalPath,
  pythonExecutable: '/Users/ermoon/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
  integrityValidatorPath: path.join(skillDir, 'container_tools/inspect_presentation_package_integrity.py'),
  layoutValidatorPath: path.join(skillDir, 'container_tools/inspect_presentation_layout_geometry.py'),
  layoutArgs: ['--expected-slide-size-emu', '12192000,6858000', '--validate-bullet-geometry', '--cover-role', 'preserve', '--require-native-table-slide', '31', '--require-native-table-slide', '32', '--require-native-table-slide', '33', '--require-native-table-slide', '34', '--require-native-table-slide', '35', '--require-native-table-slide', '36', '--require-native-table-slide', '37', '--require-native-table-slide', '38', '--require-native-table-slide', '39', '--require-native-table-slide', '40', '--require-native-table-slide', '41', '--require-native-table-slide', '42', '--require-native-table-slide', '43'],
  fontPolicy: { basis: 'reference', families: ['微软雅黑'], referencePath: templatePath, referenceSha256: templateSha256 },
  verifyArtifactToolImport: true,
  receiptPath: path.join(buildDir, 'validation-receipt-v6.json'),
});
await fs.writeFile(path.join(buildDir, 'validation-result-v6.json'), JSON.stringify(result, null, 2));
console.log(JSON.stringify({ finalPath, result }, null, 2));
Object.assign(process.env, originalEnv);
