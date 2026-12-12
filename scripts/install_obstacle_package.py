"""Replace the ten accepted ACTUAL files inside this project's formal A-E package."""
import hashlib
import gzip
import json
from pathlib import Path
import shutil
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'
PACKAGE = ROOT / 'outputs/ae-replacement-20261211'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    acceptance = json.loads((OUT / 'database-acceptance.json').read_text())
    assert acceptance['passed'] and len(acceptance['wells']) == 10
    exports = json.loads((OUT / 'export-manifest.json').read_text())
    replacements = []
    for r in exports:
        source = Path(r['xlsx']); target = Path(r['original_xlsx'])
        assert source.is_relative_to(OUT) and target.is_relative_to(PACKAGE)
        assert sha(source) == r['xlsx_sha256']
        assert sha(target.with_name('设计文档.docx')) == r['design_sha256']
        payload = PACKAGE / '表格输入' / Path(r['payload']).name
        replacements.extend([(source, target), (Path(r['payload']), payload)])
    backup = OUT / 'formal-package-before.tar.gz'
    if not backup.exists():
        with tarfile.open(backup, 'w:gz') as archive:
            for _, target in replacements:
                archive.add(target, arcname=str(target.relative_to(PACKAGE)))
            for b in 'ABCDE':
                manifest = PACKAGE / '文件清单' / (b + '.json')
                archive.add(manifest, arcname=str(manifest.relative_to(PACKAGE)))
    updated = []
    for source, target in replacements:
        temporary = target.with_name(target.name + '.new')
        if target.suffix == '.gz':
            data = json.loads(gzip.decompress(source.read_bytes()))
            data['output'] = str(next(Path(r['original_xlsx']) for r in exports if Path(r['payload']) == source))
            temporary.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False, allow_nan=False).encode()))
        else:
            shutil.copy2(source, temporary)
        temporary.replace(target)
        updated.append({'file': str(target.relative_to(PACKAGE)), 'sha256': sha(target)})
    by_name = {r['well'].removesuffix('-绕障'): r for r in exports}
    for b in 'ABCDE':
        path = PACKAGE / '文件清单' / (b + '.json')
        data = json.loads(path.read_text())
        for w in data['wells']:
            if w['well'] in by_name:
                r = by_name[w['well']]
                w.update(actual_rows=r['actual_count'], actual_sha256=r['xlsx_sha256'],
                         design_sha256=r['design_sha256'], actual_revision='2026-12-12-d1-first-event')
        # The original numeric fingerprint identifies the source snapshot, not the revision.
        data['source_numeric_sha256'] = data.pop('numeric_sha256', data.get('source_numeric_sha256'))
        h = hashlib.sha256()
        for w in data['wells']:
            for kind in ('docx', 'xlsx'):
                p = Path(w[kind]); assert p.is_relative_to(PACKAGE)
                h.update(str(p.relative_to(PACKAGE)).encode()); h.update(bytes.fromhex(sha(p)))
        data['current_document_set_sha256'] = h.hexdigest()
        data['actual_revision_report'] = str((OUT / 'database-acceptance.json').relative_to(ROOT))
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    report = {'passed': True, 'project': ROOT.name, 'replaced_wells': 10,
              'replaced_files': updated, 'designs_unchanged': True}
    (OUT / 'formal-package-replacement.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
