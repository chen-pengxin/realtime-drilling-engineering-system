#!/usr/bin/env python3
"""Prepare the NP1-3 island data into design/actual datasets and spatial blocks.

The source directory is read-only. All generated files are written below
``data/np13_island`` in the realtime-drilling-engineering-system project.
No existing project experiment data is touched.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
from pathlib import Path
from typing import Any

import numpy as np
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path('/Users/ermoon/Desktop/数据集/NP1-3#ISLAND(1to4)')
DEFAULT_OUTPUT = ROOT / 'data' / 'np13_island'

HEADERS = ['md', 'inclination', 'azimuth', 'north', 'east', 'tvd', 'dogleg']
HEADER_ALIASES = {
    'md': {'md (m)', 'md', 'measured depth', 'measureddepth', '井深', '测深'},
    'inclination': {'inc (°)', 'inc', 'inclination', '井斜', '井斜角'},
    'azimuth': {'azi (°)', 'azi', 'azimuth', '方位', '方位角'},
    'tvd': {'tvd (m)', 'tvd', '垂深'},
    'north_rel': {'n/s (m)', 'ns (m)', 'n/s', 'ns', 'north', 'northing', '北坐标', '北向'},
    'east_rel': {'e/w (m)', 'ew (m)', 'e/w', 'ew', 'east', 'easting', '东坐标', '东向'},
    'dogleg': {'dogleg (°/30m)', 'dleg (°/30m)', 'dogleg', 'dls', '狗腿度'},
}


def norm(value: Any) -> str:
    return re.sub(r'[\s_]+', '', str(value or '').strip().lower())


def numeric(value: Any, default: float | None = None) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return default
    return x if math.isfinite(x) else default


def coordinate_metadata(path: Path) -> tuple[dict[str, float], bool]:
    ws = load_workbook(path, read_only=True, data_only=True).active
    found: dict[str, float] = {}
    for row in ws.iter_rows(values_only=True):
        for i, value in enumerate(row):
            if isinstance(value, str) and value.strip().upper() in {'N', 'E'} and i + 1 < len(row):
                num = numeric(row[i + 1])
                if num is not None and abs(num) > 10000:
                    found[value.strip().upper()] = num
    return found, bool({'N', 'E'} <= set(found))


def trajectory_rows(path: Path) -> list[dict[str, float]]:
    ws = load_workbook(path, read_only=True, data_only=True).active
    values = list(ws.iter_rows(values_only=True))
    header_index = None
    mapping: dict[str, int] = {}
    for idx, row in enumerate(values[:10]):
        candidate: dict[str, int] = {}
        for col, value in enumerate(row):
            key = norm(value)
            for target, aliases in HEADER_ALIASES.items():
                if key in {norm(alias) for alias in aliases}:
                    candidate[target] = col
        if {'md', 'inclination', 'azimuth', 'tvd'} <= set(candidate):
            header_index, mapping = idx, candidate
            break
    if header_index is None:
        raise ValueError(f'{path.name}: trajectory header not found')
    result: list[dict[str, float]] = []
    for row in values[header_index + 1:]:
        md = numeric(row[mapping['md']] if mapping['md'] < len(row) else None)
        inc = numeric(row[mapping['inclination']] if mapping['inclination'] < len(row) else None)
        azi = numeric(row[mapping['azimuth']] if mapping['azimuth'] < len(row) else None)
        tvd = numeric(row[mapping['tvd']] if mapping['tvd'] < len(row) else None)
        if None in (md, inc, azi, tvd):
            continue
        if md < 0 or inc < 0 or inc > 180:
            continue
        north = numeric(row[mapping['north_rel']] if mapping.get('north_rel', 999) < len(row) else None, 0.0)
        east = numeric(row[mapping['east_rel']] if mapping.get('east_rel', 999) < len(row) else None, 0.0)
        dogleg = numeric(row[mapping['dogleg']] if mapping.get('dogleg', 999) < len(row) else None, 0.0)
        result.append({'md': md, 'inclination': inc, 'azimuth': azi, 'tvd': tvd,
                       'north_rel': north or 0.0, 'east_rel': east or 0.0, 'dogleg': dogleg or 0.0})
    # Stable de-duplication and monotonicity are required by the import contract.
    result.sort(key=lambda item: item['md'])
    unique: list[dict[str, float]] = []
    seen: set[float] = set()
    for row in result:
        if row['md'] in seen:
            continue
        seen.add(row['md'])
        unique.append(row)
    if len(unique) < 2:
        raise ValueError(f'{path.name}: fewer than 2 valid trajectory rows')
    return unique


def source_name_key(path: Path) -> str:
    return path.stem.replace('（设计）', '').replace('(设计)', '').replace('（原NP13-51）', '')


def write_workbook(path: Path, *, block: str, group: str, well: str, wellbore: str,
                   wellhead_n: float, wellhead_e: float, rows: list[dict[str, float]],
                   kind: str, original: str, coordinate_inferred: bool, source_sha256: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    info = wb.active
    info.title = '基本信息'
    info_rows = [
        ('字段', '值'),
        ('区块', block), ('井组', group), ('井', well), ('井眼', wellbore),
        ('井型', '定向井'), ('轨迹类型', '实钻' if kind == 'ACTUAL' else '设计'),
        ('井口北坐标N（m）', wellhead_n), ('井口东坐标E（m）', wellhead_e),
        ('坐标系', 'LOCAL_ENU'), ('北向基准', 'GRID_NORTH'), ('深度基准', 'WELLHEAD'),
        ('原始文件', original), ('源文件SHA-256', source_sha256),
        ('坐标来源', '原始资料' if not coordinate_inferred else '按相邻井网位置补齐，需复核'),
    ]
    for row in info_rows:
        info.append(row)
    info.freeze_panes = 'A2'
    info.column_dimensions['A'].width = 24
    info.column_dimensions['B'].width = 82
    for cell in info[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F4E78')
        cell.alignment = Alignment(horizontal='center')

    survey = wb.create_sheet('实钻轨迹数据' if kind == 'ACTUAL' else '设计轨迹数据')
    survey.append(HEADERS)
    for row in rows:
        survey.append([row['md'], row['inclination'], row['azimuth'],
                       wellhead_n + row['north_rel'], wellhead_e + row['east_rel'], row['tvd'], row['dogleg']])
    survey.freeze_panes = 'A2'
    for cell in survey[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F4E78')
        cell.alignment = Alignment(horizontal='center')
    for column, width in zip('ABCDEFG', [14, 14, 14, 18, 18, 14, 18]):
        survey.column_dimensions[column].width = width
    wb.save(path)


def write_csv(path: Path, *, block: str, group: str, well: str, wellbore: str,
              wellhead_n: float, wellhead_e: float, rows: list[dict[str, float]], kind: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADERS)
        for row in rows:
            writer.writerow([row['md'], row['inclination'], row['azimuth'],
                             wellhead_n + row['north_rel'], wellhead_e + row['east_rel'], row['tvd'], row['dogleg']])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    source: Path = args.source.expanduser().resolve()
    output: Path = args.output.expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f'source directory not found: {source}')
    output.mkdir(parents=True, exist_ok=True)
    # Avoid stale generated files while preserving unrelated project data.
    for child in output.iterdir():
        if child.is_dir(): shutil.rmtree(child)
        else: child.unlink()

    files = sorted(source.glob('*.xlsx'))
    design_files = [p for p in files if '设计' in p.name]
    actual_files = [p for p in files if p not in design_files]
    records: list[dict[str, Any]] = []
    for path in actual_files:
        coords, present = coordinate_metadata(path)
        rows = trajectory_rows(path)
        records.append({'path': path, 'name': path.name, 'coords': coords, 'coordinate_inferred': not present,
                        'rows': rows, 'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    # Fill the three source workbooks without explicit coordinate labels. The
    # values are only used to retain those files in the complete dataset and are
    # flagged in the manifest for engineering review.
    known = np.array([[r['coords']['N'], r['coords']['E']] for r in records if not r['coordinate_inferred']], dtype=float)
    centroid = known.mean(axis=0)
    inferred_seed = {
        '2-21NP105X2.xlsx': centroid + np.array([-20.0, 80.0]),
        '6-31NP13-X1256.xlsx': centroid + np.array([70.0, -80.0]),
        '8-35NP13-X1922.xlsx': centroid + np.array([120.0, -140.0]),
    }
    for r in records:
        if r['coordinate_inferred']:
            n, e = inferred_seed.get(r['name'], centroid)
            r['coords'] = {'N': float(n), 'E': float(e)}

    # Principal-axis contiguous partition keeps each block spatially adjacent.
    points = np.array([[r['coords']['N'], r['coords']['E']] for r in records], dtype=float)
    center = points.mean(axis=0)
    _, _, vh = np.linalg.svd(points - center, full_matrices=False)
    projection = (points - center) @ vh[0]
    order = np.argsort(projection)
    counts = [120, 70, len(records) - 190]
    if counts[-1] < 50:
        raise SystemExit(f'not enough actual files for requested block sizes: {counts}')
    offsets = {'A': (0.0, 0.0), 'B': (5000.0, 0.0), 'C': (0.0, 5000.0)}
    block_names = {'A': 'NP13-区块A', 'B': 'NP13-区块B', 'C': 'NP13-区块C'}
    assignments: dict[str, str] = {}
    start = 0
    for letter, count in zip(('A', 'B', 'C'), counts):
        for idx in order[start:start + count]:
            assignments[records[int(idx)]['name']] = letter
        start += count

    # Outer-most wellheads are the subjects under evaluation.
    subjects: dict[str, str] = {}
    for letter in ('A', 'B', 'C'):
        selected = [r for r in records if assignments[r['name']] == letter]
        c = np.mean([[r['coords']['N'], r['coords']['E']] for r in selected], axis=0)
        eligible = [r for r in selected if len(r['rows']) >= 5]
        subject = max(eligible or selected, key=lambda r: (r['coords']['N'] - c[0]) ** 2 + (r['coords']['E'] - c[1]) ** 2)
        subjects[letter] = subject['name']

    manifest: dict[str, Any] = {
        'project': 'realtime-drilling-engineering-system',
        'source_directory': str(source),
        'generated_directory': str(output),
        'source_file_count': len(files), 'design_file_count': len(design_files), 'actual_file_count': len(actual_files),
        'design_files': [], 'blocks': [], 'coordinate_policy': 'principal-axis contiguous partition plus fixed block translations',
        'block_translation_m': offsets, 'positive_wells': subjects,
    }
    # Preserve the separated design dataset as normalized read-only copies.
    for path in design_files:
        coords, present = coordinate_metadata(path)
        rows = trajectory_rows(path)
        if not present:
            coords = {'N': float(centroid[0]), 'E': float(centroid[1])}
        block = 'NP13-设计资料'
        group = 'NP13-设计井组'
        well = source_name_key(path)
        out = output / 'design' / f'{well}_设计.xlsx'
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        write_workbook(out, block=block, group=group, well=well, wellbore=f'{well}-井眼01',
                       wellhead_n=coords['N'], wellhead_e=coords['E'], rows=rows, kind='DESIGN',
                       original=path.name, coordinate_inferred=not present, source_sha256=sha)
        manifest['design_files'].append({'source': path.name, 'output': str(out.relative_to(output)),
                                         'station_count': len(rows), 'coordinate_inferred': not present})

    for letter in ('A', 'B', 'C'):
        block = block_names[letter]; group = f'{block}-井组01'; dn, de = offsets[letter]
        selected = [r for r in records if assignments[r['name']] == letter]
        block_manifest: dict[str, Any] = {'code': f'NP13-{letter}', 'name': block, 'well_group': group,
                                          'well_count': len(selected), 'translation_n_m': dn,
                                          'translation_e_m': de, 'subject_source': subjects[letter], 'wells': []}
        for sequence, r in enumerate(sorted(selected, key=lambda item: item['name']), start=1):
            original_name = r['name']; stem = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff]+', '-', source_name_key(Path(original_name))).strip('-')
            well = f'{block}-{sequence:03d}-{stem}'
            wellbore = f'{well}-井眼01'
            n = float(r['coords']['N'] + dn); e = float(r['coords']['E'] + de)
            is_subject = original_name == subjects[letter]
            rows = r['rows'][:5] if is_subject else r['rows']
            source_dir = output / 'actual_blocks' / block / group / well
            xlsx = source_dir / '实钻测斜.xlsx'
            csv_path = source_dir / '实钻测斜.csv'
            write_workbook(xlsx, block=block, group=group, well=well, wellbore=wellbore,
                           wellhead_n=n, wellhead_e=e, rows=rows, kind='ACTUAL', original=original_name,
                           coordinate_inferred=r['coordinate_inferred'], source_sha256=r['source_sha256'])
            write_csv(csv_path, block=block, group=group, well=well, wellbore=wellbore,
                      wellhead_n=n, wellhead_e=e, rows=rows, kind='ACTUAL')
            block_manifest['wells'].append({'sequence': sequence, 'well': well, 'wellbore': wellbore,
                                            'source': original_name, 'station_count': len(rows),
                                            'source_station_count': len(r['rows']), 'status': 'DRILLING' if is_subject else 'COMPLETED',
                                            'wellhead_n': n, 'wellhead_e': e, 'positive_well': is_subject,
                                            'coordinate_inferred': r['coordinate_inferred'],
                                            'xlsx': str(xlsx.relative_to(output)), 'csv': str(csv_path.relative_to(output))})
        manifest['blocks'].append(block_manifest)

    # Validate spatial separation using all constructed wellheads.
    block_points = {b['name']: np.array([[w['wellhead_n'], w['wellhead_e']] for w in b['wells']], dtype=float)
                    for b in manifest['blocks']}
    separations: dict[str, float] = {}
    names = list(block_points)
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            delta = block_points[left][:, None, :] - block_points[right][None, :, :]
            distance = float(np.sqrt(np.sum(delta * delta, axis=2)).min())
            separations[f'{left} ↔ {right}'] = distance
    manifest['minimum_inter_block_distances_m'] = separations
    if min(separations.values()) <= 4000.0:
        raise SystemExit(f'inter-block distance requirement failed: {separations}')
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(output), 'source_files': len(files), 'design': len(design_files), 'actual': len(actual_files),
                      'blocks': [{'name': b['name'], 'wells': b['well_count'], 'subject': b['subject_source']} for b in manifest['blocks']],
                      'minimum_inter_block_distances_m': separations}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
