"""Verify the single Markdown review against saved metadata, without opening a DB connection."""
from pathlib import Path
import csv
import re
import subprocess
import hashlib
import collections

ROOT = Path(__file__).resolve().parents[2]
assert ROOT.name == 'realtime-drilling-engineering-system'
E = ROOT / 'docs/evidence/database-design-review-20261207'

def read(name):
    with (E / (name + '.tsv')).open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))

tables, cols, idx, fks, cons, refs, summary = map(read, [
    'tables', 'columns', 'indexes', 'foreign-keys', 'constraints',
    'runtime-references', 'runtime-summary'])
p = ROOT / 'docs/数据库表及字段功能总表.md'
before = p.read_bytes()
run = subprocess.run(['python3', 'tools/docs/build_database_design_review.py'],
                     cwd=ROOT, capture_output=True, text=True)
assert run.returncode == 0, run.stderr
assert before == p.read_bytes(), '文档重复生成不一致'
text = p.read_text()
rows = {}
for line in text.splitlines():
    match = re.match(r'^\| `([^`]+)`<br>', line)
    if match:
        assert match[1] not in rows
        rows[match[1]] = line
assert len(tables) == 109 and set(rows) == {r['table'] for r in tables}
bycol = collections.defaultdict(list)
for col in cols:
    bycol[col['table']].append((col['column'], col['type']))
for name, row in rows.items():
    fields = re.findall(r'`([^`]+)` ([^<]+)', row.split(' | ')[4])
    assert fields == bycol[name], (name, fields, bycol[name])
assert len(cols) == 1062 and len(idx) == 386
allcol = {(r['table'], r['column']) for r in cols}
for row in idx:
    assert (row['table'], row['column']) in allcol
for row in fks:
    assert (row['table'], row['column']) in allcol
    assert (row['referenced_table'], row['referenced_column']) in allcol
assert len(fks) == 85
assert collections.Counter(r['type'] for r in cons) == {
    'PRIMARY KEY': 109, 'UNIQUE': 37, 'FOREIGN KEY': 85, 'CHECK': 15}
for row in refs:
    source = ROOT / row['source']
    lines = source.read_text().splitlines()
    assert re.search(r'\b' + re.escape(row['table']) + r'\b',
                     lines[int(row['line']) - 1], re.IGNORECASE), row
assert len({r['table'] for r in summary}) == 109
for row in summary:
    for scope, sql in [('runtime', False), ('schema_sql', True)]:
        selected = [r for r in refs if r['table'] == row['table']
                    and (r['kind'] == 'sql') == sql]
        for operation in ['read', 'write', 'ddl', 'reference']:
            assert int(row[scope + '_' + operation]) == sum(
                r['operation'] == operation.upper() for r in selected)
        assert int(row[scope + '_files']) == len({r['source'] for r in selected})
query = (E / 'read-only-query.sql').read_text()
statements = [s.strip() for s in query.split(';') if s.strip()]
assert statements[:2] == ['SET SESSION TRANSACTION READ ONLY', 'START TRANSACTION READ ONLY']
assert statements[-1] == 'ROLLBACK'
assert len(statements[2:-1]) == 5
assert all(s.startswith('SELECT JSON_OBJECT') and 'FROM information_schema.' in s
           for s in statements[2:-1])
report = E / 'verification.txt'
report.write_text('项目：realtime-drilling-engineering-system\n核验日期：2026-12-08\n数据库结构采集日期：2026-12-07\n\n'
                  'PASS：109张实际表逐表覆盖，无重复或遗漏。\n'
                  'PASS：1062个字段逐表按列序与保存的实际元数据精确一致（含数据库类型）。\n'
                  'PASS：386条索引列记录与85条外键列记录均引用有效列。\n'
                  'PASS：约束分类为109主键、37唯一、85外键、15检查。\n'
                  f'PASS：{len(refs)}处源码表名文本命中的文件、行号及该行表名有效（不区分大小写）。\n'
                  'PASS：109表静态计数与引用证据重新计算一致，运行代码与SQL资源分开。\n'
                  'PASS：保存的只读查询仅含只读事务、information_schema的5条查询和ROLLBACK。\n'
                  'PASS：文档重复生成字节完全相同。\n')
links = re.findall(r'\[[^\]]+\]\(([^)]+)\)', text)
for link in links:
    assert (p.parent / link).is_file(), link
with report.open('a') as stream:
    stream.write(f'PASS：文档内{len(links)}个本地文件链接均存在。\n')
    stream.write('文档SHA256：' + hashlib.sha256(p.read_bytes()).hexdigest() + '\n')
    stream.write('\n本核验脚本未连接数据库；仅使用2026-12-07保存的结构元数据和工作区源码。\n'
                 '未执行：业务数据查询/写入、数据库迁移、业务接口调用、浏览器检查、前后端运行回归。\n'
                 '结论边界：仅证明文档覆盖已采集结构与静态源码位置，不证明业务历史一致性或所有运行功能正确。\n')
paths = ['docs/数据库表及字段功能总表.md', 'tools/docs/build_database_design_review.py',
         'tools/docs/verify_database_design_review.py', 'docs/evidence/database-design-review-20261207']
check = subprocess.run(['git', 'diff', '--check', '--', *paths],
                       cwd=ROOT, capture_output=True, text=True)
assert check.returncode == 0, check.stdout + check.stderr
with report.open('a') as stream:
    stream.write('PASS：本轮路径git diff --check通过；提交前另行核对暂存清单。\n')
print(report.read_text())
