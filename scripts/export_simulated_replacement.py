#!/usr/bin/env python3
"""Export the explicitly selected A–E numeric snapshot into an isolated import package."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset-project', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--block', required=True, choices=list('ABCDE'))
    p.add_argument('--scan-only', action='store_true')
    args = p.parse_args()
    source = args.dataset_project.resolve() / '代码/区块AE重构'
    assert args.dataset_project.name == '构造模拟数据集'
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'outputs')
    numeric = source / '待发布/联合重构/数值结果' / ('模拟区块' + args.block)
    files = sorted(numeric.glob('*-??.json'))
    assert len(files) == 60
    fingerprint = hashlib.sha256()
    for file in files:
        fingerprint.update(file.read_bytes())
        fingerprint.update(file.with_suffix('.npz').read_bytes())
    digest = fingerprint.hexdigest()
    wells = [json.loads(file.read_text()) for file in files]
    data = {}
    for w, file in zip(wells, files):
        with np.load(file.with_suffix('.npz')) as arrays:
            data[w['name']] = {key: arrays[key].copy() for key in ('design', 'actual')}
    scan_path = output / '防碰明细' / (args.block + '.json')
    if args.scan_only:
        sys.path.insert(0, str(source))
        from 导出文件 import scan_rows
        from 防碰复核 import prepare
        prepared = {name: prepare(d['design']) for name, d in data.items()}
        scans = {}
        display = {w['name']: w['name'] + ('-' + w['request']['category'] if w.get('request') else '') for w in wells}
        for index, w in enumerate(wells, 1):
            values = scan_rows(w, data[w['name']]['design'], prepared)
            for row in values:
                row[0] = display[row[0]]
            assert all(row[8] == '安全' for row in values), w['name']
            scans[w['name']] = values
            print('设计扫描', args.block, index, '/60', flush=True)
        dump(scan_path, {'numeric_sha256': digest, 'wells': scans})
        return
    scans = json.loads(scan_path.read_text())
    assert scans['numeric_sha256'] == digest
    tree = ast.parse((source / '导出文件.py').read_text())
    statements = [node for node in tree.body if
                  isinstance(node, (ast.Import, ast.FunctionDef)) or
                  isinstance(node, ast.ImportFrom) and node.module not in ('生成数值', '防碰复核') or
                  isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ('N', 'W', 'HEADERS', 'TARGET_HEADERS') for t in node.targets)]
    context = dict(ROOT=source, STAGE=output, PROJECT=output, dump=dump, __name__='replacement_export')
    exec(compile(ast.Module(body=statements, type_ignores=[]), str(source / '导出文件.py'), 'exec'), context)
    with ZipFile(source / '模板/设计文档空白模板.docx') as z:
        template = {name: z.read(name) for name in z.namelist()}
    results = []
    for index, w in enumerate(wells, 1):
        results.append(context['generate'](w, data[w['name']], template, scans['wells'][w['name']]))
        print('设计文件', args.block, index, '/60', flush=True)
    dump(output / '文件清单' / (args.block + '.json'), {'numeric_sha256': digest, 'wells': results})


if __name__ == '__main__':
    main()
