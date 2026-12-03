#!/usr/bin/env python3
"""Read-only naming inventory. A schema TSV is exported separately with SELECT.

No connection credentials, migrations, source-data rewrites or JSON writes.
Run from the project root with algorithm-server/.venv/bin/python.
"""
import argparse
import ast
import csv
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'algorithm-server'))
from app.adapters.business_fields import FIELDS, _field
from app.adapters.source_documents import ALIASES, columns
from app.domain.engineering_identity import IDENTITY_ALIASES


def audit(schema_path):
    rows = []
    def record(name, count, problems, note):
        rows.append((name, count, '通过' if not problems else '未通过', note if not problems else '; '.join(problems)))
    bad = [key for key in FIELDS if _field(key) != key]
    record('随钻业务规范字段', len(FIELDS), bad, '规范键可重新导入；外部别名统一在解析入口识别')
    bad = [key for key in ALIASES if columns([key]).get(key) != 0]
    record('工程轨迹解析规范字段', len(ALIASES), bad, '规范表头可重新识别；原始表头保留作证据')
    tree = ast.parse((ROOT / 'algorithm-server/app/schemas.py').read_text())
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    fields = {node.name: [item.target.id for item in node.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)] for node in classes}
    record('算法请求模型声明', sum(map(len, fields.values())), [name for name, keys in fields.items() if len(keys) != len(set(keys))],
           f'{len(classes)} 个模型的直接声明，无同一模型内字段覆盖；继承字段另由 Pydantic 校验')
    java_root = ROOT / 'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling'
    source = (java_root / 'EngineeringFieldNames.java').read_text()
    aliases = {key: tuple(re.findall(r'"([^"]+)"', names)) for key, names in re.findall(r'aliases.put\("([^"]+)",List.of\(([^)]+)\)\)', source)}
    record('Python/Java 工程身份映射', len(IDENTITY_ALIASES), [] if aliases == IDENTITY_ALIASES else ['两端身份映射不同'],
           'field、block、location、structural_position；兼容值冲突保留证据')
    schema = {}
    with schema_path.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            schema.setdefault(row['table'], set()).add(row['column'])
    old = {alias for aliases in IDENTITY_ALIASES.values() for alias in aliases}
    bad = [table+'.'+column for table, names in schema.items() for column in names if column in old]
    record('实际数据库物理列', sum(map(len, schema.values())), bad,
           f'{len(schema)} 张表；未并存 site/well_group 等旧实体列；这是结构检查，不扫描历史业务值')
    patterns = re.compile(r'INSERT\s+(?:IGNORE\s+)?INTO\s+`?([a-zA-Z_]\w*)`?\s*\(([^)]+)\)', re.I)
    source_files = list((ROOT / 'ruoyi-java').glob('*/src/main/**/*.java'))+list((ROOT / 'algorithm-server/app').rglob('*.py'))
    count = skipped = 0; problems = []
    for path in source_files:
        for match in patterns.finditer(path.read_text(encoding='utf-8')):
            table, raw = match.groups()
            names = [part.strip().strip('`') for part in raw.split(',')]
            if not all(re.fullmatch(r'[a-zA-Z_]\w*', name) for name in names) or table not in schema:
                skipped += 1; continue
            count += 1
            for name in names:
                if name not in schema[table]:problems.append(f'{path.relative_to(ROOT)}: {table}.{name}')
    record('可静态解析的 SQL INSERT 列', count, problems,
           f'写入列均存在于实库；动态拼接或非本库语句跳过 {skipped} 条，不能据此保证全部运行路径')
    dictionary = (ROOT / 'docs/钻井工程变量与解析字段完整字典.md').read_text()
    business = {table: names for table, names in schema.items() if not table.startswith(('sys_', 'gen_'))}
    missing = [table+'.'+column for table, names in business.items() for column in names if table+'.'+column not in dictionary]
    record('工程字典与实际数据库列', sum(map(len, business.values())), missing,
           f'{len(business)} 张业务和支撑表的列已列入同一张字典表；通用权限/菜单表见数据库总表')
    catalogue = (ROOT / 'docs/数据库表及字段功能总表.md').read_text()
    bad = []
    for table, names in schema.items():
        line = next((line for line in catalogue.splitlines() if line.startswith('| '+table+' |')), '')
        absent = [name for name in names if not re.search(r'(?<!\w)'+re.escape(name)+r' \(', line)]
        bad.extend(table+'.'+name for name in absent)
    record('数据库总表文档', len(schema), bad, '逐表全部列及类型来自本次实际数据库结构读取')
    diff = subprocess.run(['git', 'diff', 'HEAD', '--name-only'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    record('JSON 文件改动', 0, [path for path in diff if path.endswith('.json')], '本次不修改 JSON 文件，不执行业务数据库更新')
    print('| 核验项目 | 数量 | 结果 | 核验边界 |\n| --- | ---: | --- | --- |')
    for row in rows:print('| '+' | '.join(str(value).replace('|','\\|').replace('\n',' ') for value in row)+' |')
    return not any(row[2] == '未通过' for row in rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema-tsv', type=Path, required=True)
    args = parser.parse_args()
    sys.exit(0 if audit(args.schema_tsv) else 1)
