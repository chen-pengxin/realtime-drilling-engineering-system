"""Read-only acceptance of system-local A–E import packages."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from lxml import etree
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'outputs/import-ae-20261211'
W = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def text(element):
    return ''.join(element.xpath('.//w:t/text()', namespaces=W))


def package_audit():
    plan = json.loads((OUTPUT / '直井段修正规划.json').read_text())
    manifest = json.loads((OUTPUT / '导入前文件核对.json').read_text())
    replacements = plan['name_replacements']
    expected = {w['well']: w for w in manifest['wells']}
    counts = Counter()
    for item in plan['books']:
        original = item['well']
        name = replacements.get(original, original)
        bore = replacements.get(original + '-井眼01', original + '-井眼01')
        workbook = load_workbook(item['destination'], read_only=True, data_only=True)
        basic = dict(list(workbook['基本信息'].values)[1:])
        assert basic['井名'] == name, (original, basic)
        assert basic['井眼名称'] == bore, (original, basic)
        assert basic['施工状态'] == expected[original]['state'], original
        for change in item['changes']:
            sheet = workbook[change['sheet']]
            last = int(change['range'].split('C')[1])
            for row in sheet.iter_rows(min_row=2, max_row=last, min_col=2, max_col=3, values_only=True):
                assert row == (0, 0), (original, row)
                counts['vertical_actual_rows'] += 1
        workbook.close()
        counts['xlsx'] += 1
    for item in plan['documents']:
        with ZipFile(item['path']) as package:
            doc = etree.fromstring(package.read('word/document.xml'))
        original = item['well']
        name = replacements.get(original, original)
        bore = replacements.get(original + '-井眼01', original + '-井眼01')
        rows = doc.findall('.//w:tbl', W)[0].findall('w:tr', W)
        basic = {text(cells[0]): text(cells[1]) for row in rows if len(cells := row.findall('w:tc', W)) == 2}
        assert basic['井名'] == name, (original, basic)
        assert basic['井眼名称'] == bore, (original, basic)
        for table in doc.findall('.//w:tbl', W):
            rows = table.findall('w:tr', W)
            if not text(rows[0].findall('w:tc', W)[0]).startswith('MD'):
                continue
            for row in rows[1:]:
                cells = row.findall('w:tc', W)
                if abs(float(text(cells[1]))) > 1e-9:
                    break
                assert float(text(cells[2])) == 0, original
                counts['vertical_design_rows'] += 1
        counts['docx'] += 1
    assert counts['docx'] == counts['xlsx'] == 300
    suffixes = Counter(new.rsplit('-', 1)[1] for old, new in replacements.items() if not old.endswith('-井眼01'))
    assert dict(suffixes) == {scene: 10 for scene in ['增斜', '降斜', '扭方位', '稳斜微调', '绕障']}
    return {'counts': dict(counts), 'scene_suffixes': dict(suffixes), 'passed': True}


if __name__ == '__main__':
    audit = package_audit()
    (OUTPUT / '导入副本核验.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(audit, ensure_ascii=False))
