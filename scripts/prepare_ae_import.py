"""Prepare system-local A–E import copies with zero initial vertical attitude.

Only the 600 files listed in the approved import manifest are inputs. Source
projects and F/G are read-only. Word package entries outside document.xml are
copied byte for byte; spreadsheet edits are handed to the artifact-tool writer.
"""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import re
from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'outputs/import-ae-20261211'
STAGING = OUTPUT / '模拟数据集'
W = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def cell_text(cell):
    return ''.join(cell.xpath('.//w:t/text()', namespaces=W))


def prepare():
    manifest = json.loads((OUTPUT / '导入前文件核对.json').read_text())
    source = Path(manifest['source_root']).parent
    report = json.loads((ROOT / 'outputs/ag-design-report-20261211/报告输入.json').read_text())
    scenes = {r[2]: r[17] for r in report['rows'] if r[0] in ['模拟区块' + c for c in 'ABCDE'] and r[4] == '正钻井'}
    assert len(scenes) == 50 and set(scenes.values()) == {'增斜', '降斜', '扭方位', '稳斜微调', '绕障'}
    names = {}
    for name, scene in scenes.items():
        names[name] = name + '-' + scene
        names[name + '-井眼01'] = name + '-井眼01-' + scene
    name_pattern = re.compile('|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r'(?![0-9])')
    expected = {r['path']: r['sha256'] for r in manifest['files_manifest']}
    books, documents = [], []
    for well in manifest['wells']:
        assert re.fullmatch(r'模拟区块[A-E]', well['block'])
        for relative in well['relative_files']:
            src = source / relative
            raw = src.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == expected[relative], relative
            dest = OUTPUT / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix == '.docx':
                with ZipFile(src) as package:
                    tree = etree.fromstring(package.read('word/document.xml'))
                    changes = 0
                    for table in tree.findall('.//w:tbl', W):
                        rows = table.findall('w:tr', W)
                        headers = [cell_text(c) for c in rows[0].findall('w:tc', W)]
                        if not headers or not headers[0].startswith('MD'):
                            continue
                        for row in rows[1:]:
                            cells = row.findall('w:tc', W)
                            inc = float(cell_text(cells[1]))
                            if abs(inc) > 1e-9:
                                break
                            for cell in cells[1:3]:
                                if float(cell_text(cell)) != 0:
                                    runs = cell.findall('.//w:t', W)
                                    runs[0].text = '0'
                                    for run in runs[1:]:
                                        run.text = ''
                                    changes += 1
                    name_changes = 0
                    for text in tree.findall('.//w:t', W):
                        value = text.text or ''
                        updated = name_pattern.sub(lambda m: names[m.group()], value)
                        if updated != value:
                            text.text = updated
                            name_changes += 1
                    document = etree.tostring(tree, encoding='UTF-8', xml_declaration=True, standalone=True)
                    with ZipFile(dest, 'w') as result:
                        for info in package.infolist():
                            result.writestr(info, document if info.filename == 'word/document.xml' else package.read(info.filename))
                documents.append({'well': well['well'], 'path': str(dest), 'changed_cells': changes, 'name_changes': name_changes})
            else:
                book = load_workbook(src, read_only=True, data_only=False)
                changes = []
                for sheet in book:
                    rows = sheet.iter_rows(values_only=True)
                    header = next(rows)
                    if not str(header[0]).startswith('MD'):
                        continue
                    last = 1
                    for index, row in enumerate(rows, 2):
                        if not isinstance(row[0], (int, float)) or not isinstance(row[1], (int, float)) or abs(row[1]) > 1e-9:
                            break
                        last = index
                    if last > 1:
                        changes.append({'sheet': sheet.title, 'range': f'B2:C{last}'})
                book.close()
                assert changes, well['well']
                books.append({'well': well['well'], 'source': str(src), 'destination': str(dest), 'changes': changes})
    result = {'system_project': ROOT.name, 'azimuth_rate_constraint': None,
              'vertical_attitude': {'inclination': 0, 'azimuth': 0},
              'name_replacements': names, 'books': books, 'documents': documents}
    (OUTPUT / '直井段修正规划.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'documents': len(documents), 'books': len(books),
                      'word_changed_cells': sum(d['changed_cells'] for d in documents)}, ensure_ascii=False))


if __name__ == '__main__':
    prepare()
