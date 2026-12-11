"""Read-only package/database acceptance for the project-local A–E replacement."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

from lxml import etree
from openpyxl import load_workbook
from purge_simulated_datasets import connect

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'outputs/ae-replacement-20261211'
REPORT = ROOT / 'docs/verification/ae-replacement-final-20261211'
W = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def save(name, value):
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n')


def q(db, sql, values=()):
    with db.cursor() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


def protected_snapshot():
    db, env, _ = connect()
    ids = {}
    ids['block_id'] = [r['block_id'] for r in q(db, "SELECT block_id FROM drilling_block WHERE block_name NOT REGEXP '^模拟区块[A-E]$'")]
    for table, key, parent in [('drilling_well_group', 'well_group_id', 'block_id'), ('drilling_well', 'well_id', 'well_group_id'), ('drilling_wellbore', 'wellbore_id', 'well_id'), ('drilling_trajectory_version', 'survey_version_id', 'well_id')]:
        ids[key] = [r[key] for r in q(db, f"SELECT {key} FROM {table} WHERE {parent} IN ({','.join(['%s'] * len(ids[parent]))})", ids[parent])]
    file_keys = ['block_id','well_group_id','well_id','wellbore_id']
    files = q(db, 'SELECT * FROM data_file WHERE ' + ' OR '.join(f"{key} IN ({','.join(['%s'] * len(ids[key]))})" for key in file_keys), [v for key in file_keys for v in ids[key]])
    ids['file_id'] = [r['file_id'] for r in files]
    tables = ['drilling_block', 'drilling_well_group', 'drilling_well_group_organization', 'drilling_well', 'drilling_wellbore', 'drilling_wellbore_basic', 'drilling_well_group_wellbore', 'drilling_trajectory_version', 'drilling_trajectory_station', 'drilling_trajectory_head', 'drilling_trajectory_revision', 'drilling_trajectory_target_point', 'drilling_target', 'drilling_design_node', 'data_file', 'drilling_file_purpose', 'drilling_file_data_source']
    result = {'tables': {}, 'files': []}
    for table in tables:
        cols = {r['Field'] for r in q(db, f'SHOW COLUMNS FROM `{table}`')}
        keys = [key for key in ids if key in cols and ids[key]]
        where = ' OR '.join(f"`{key}` IN ({','.join(['%s'] * len(ids[key]))})" for key in keys)
        rows = q(db, f'SELECT * FROM `{table}` WHERE {where}', [v for key in keys for v in ids[key]]) if keys else []
        digest = hashlib.sha256()
        encoded = sorted(json.dumps(r, sort_keys=True, ensure_ascii=False, default=str) for r in rows)
        for row in encoded:
            digest.update(row.encode())
            digest.update(b'\n')
        result['tables'][table] = {'count': len(rows), 'sha256': digest.hexdigest()}
        del rows, encoded
    profile = Path(env.get('RUOYI_PROFILE', ROOT / '.local-runtime/uploadPath')).resolve()
    for f in sorted(files, key=lambda f: f['file_id']):
        location = (profile / f['object_key']).resolve()
        assert location.is_relative_to(profile)
        result['files'].append({'file_id': f['file_id'], 'object_key': f['object_key'], 'sha256': hashlib.sha256(location.read_bytes()).hexdigest() if location.is_file() else None})
    result['block_counts'] = q(db, "SELECT b.block_name,COUNT(DISTINCT w.well_id) wells,COUNT(DISTINCT v.survey_version_id) versions FROM drilling_block b LEFT JOIN drilling_well_group g USING(block_id) LEFT JOIN drilling_well w USING(well_group_id) LEFT JOIN drilling_trajectory_version v USING(well_id) WHERE b.block_name NOT REGEXP '^模拟区块[A-E]$' GROUP BY b.block_id ORDER BY b.block_id")
    db.close()
    return result


def document_tables(file):
    with ZipFile(file) as z:
        doc = etree.fromstring(z.read('word/document.xml'))
    return [[[ ''.join(c.xpath('.//w:t/text()', namespaces=W)) for c in r.findall('w:tc', W)] for r in t.findall('w:tr', W)] for t in doc.findall('.//w:tbl', W)]


def package_audit():
    counts = Counter()
    result = []
    manifests = {w['well']: w for block in 'ABCDE' for w in json.loads((PACKAGE / '文件清单' / (block + '.json')).read_text())['wells']}
    for index, file in enumerate(sorted((PACKAGE / '表格输入').glob('*.json.gz')), 1):
        source = json.loads(gzip.decompress(file.read_bytes()))
        item = manifests[source['name']]
        book = load_workbook(source['output'], read_only=True, data_only=True)
        assert book.sheetnames == [s['name'] for s in source['sheets']]
        for data in source['sheets']:
            sheet = book[data['name']]
            saved_rows = list(sheet.values)
            assert len(saved_rows) == len(data['rows']), (source['name'], data['name'], len(saved_rows))
            for r, (expected, actual) in enumerate(zip(data['rows'], saved_rows), 1):
                for c, (e, a) in enumerate(zip(expected, actual), 1):
                    if isinstance(e, (float, int)):
                        assert isinstance(a, (float, int)) and math.isclose(e, a, rel_tol=1e-14, abs_tol=1e-10), (source['name'], r, c, e, a)
                    else:
                        assert (e or None) == (a or None), (source['name'], r, c, e, a)
        book.close()
        tables = document_tables(item['docx'])
        basic = dict(tables[0][1:])
        actual_basic = dict(source['sheets'][0]['rows'][1:])
        for key in ('区块', '井组', '井名', '井眼名称', '施工状态'):
            assert basic[key] == actual_basic[key], (source['name'], key)
        design = max([t[1:] for t in tables if t[0][0].startswith('MD')], key=len)
        assert len(design) == item['design_rows'], (source['name'], len(design), item['design_rows'])
        actual = source['sheets'][1]['rows'][1:source['actual_count'] + 1]
        for trajectory in (design, actual):
            for row in trajectory:
                if abs(float(row[1])) > 1e-9:
                    break
                assert float(row[2]) == 0, source['name']
                counts['vertical_rows'] += 1
        if source['status'] == '已钻井':
            assert len(design) == len(actual)
            for dr, ar in zip(design, actual):
                assert all(abs(float(d) - float(a)) < 1.1e-6 for d, a in zip(dr[:10], ar[:10])), source['name']
            counts['completed_equal'] += 1
        else:
            category = actual_basic['井名'].rsplit('-', 1)[1]
            assert category in ['增斜', '降斜', '扭方位', '稳斜微调', '绕障']
            assert actual_basic['井眼名称'].endswith('-' + category)
            counts[category] += 1
            targets = [r for r in tables[1][1:] if '不约束' not in r[6] and '无约束' not in r[6] and r[6] not in ('无', '—', '-')]
            gap = min(math.dist([float(actual[-1][4]), float(actual[-1][5]), float(actual[-1][3])], [float(t[1]), float(t[2]), float(t[3])]) for t in targets)
            assert gap > 200, (source['name'], gap)
            counts['target_gap_gt_200'] += 1
        result.append({**item, 'well_name': actual_basic['井名'], 'wellbore_name': actual_basic['井眼名称'], 'target_count': len(tables[1]) - 1, 'docx_sha256': hashlib.sha256(Path(item['docx']).read_bytes()).hexdigest(), 'xlsx_sha256': hashlib.sha256(Path(item['xlsx']).read_bytes()).hexdigest()})
        counts[source['status']] += 1
        if index % 25 == 0:
            print('package', index, '/300', flush=True)
    scans = [r for b in 'ABCDE' for rows in json.loads((PACKAGE / '防碰明细' / (b + '.json')).read_text())['wells'].values() for r in rows]
    assert all(r[8] == '安全' for r in scans)
    sf = min(float(r[7]) for r in scans if r[7] is not None)
    assert sf > 1.5
    assert len(result) == 300 and counts['已钻井'] == 250 and counts['正钻井'] == 50
    assert all(counts[s] == 10 for s in ['增斜', '降斜', '扭方位', '稳斜微调', '绕障'])
    save('package.json', {'counts': dict(counts), 'minimum_design_sf_from_scan': sf, 'passed': True, 'wells': result})
    return {'counts': dict(counts), 'minimum_design_sf_from_scan': sf, 'passed': True}


def station_audit(stations, expected, identity):
    """Check original survey values and independently reduce the rounded survey.

    The import pipeline rounds MD/INC/AZI to six decimals before minimum-
    curvature reduction. Its derived coordinates can therefore differ from
    the original full-precision coordinates by several micrometres. Require
    the stored values to match an independent reduction at storage precision,
    and also retain a separate 0.1 mm bound against the source coordinates.
    """
    assert len(stations) == len(expected), (identity, len(stations), len(expected))
    position = [round(float(expected[0][c]), 6) for c in (4, 5, 3)]
    previous = None
    errors = {'source_coordinate_error_m': 0., 'reduced_coordinate_error_m': 0.}
    for actual, row in zip(stations, expected):
        survey = [round(float(row[c]), 6) for c in (0, 1, 2)]
        # The importer stores azimuth in [0, 360); rounding can turn a source
        # value just below 360 into 360.000000, which is the same bearing as 0.
        survey[2] %= 360
        for field, value in zip(('md', 'inclination', 'azimuth'), survey):
            assert abs(float(actual[field]) - value) < 5.1e-7, (identity, field, actual[field], value)
        md, inc, azi = survey
        inc, azi = math.radians(inc), math.radians(azi)
        tangent = (math.sin(inc) * math.cos(azi), math.sin(inc) * math.sin(azi), math.cos(inc))
        if previous is not None:
            previous_md, a = previous
            b = tangent
            cross = (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
            angle = math.atan2(math.sqrt(sum(v*v for v in cross)), sum(x*y for x, y in zip(a, b)))
            ratio = 2 * math.tan(angle / 2) / angle if angle > 1e-12 else 1.
            position = [p + (md-previous_md) * (x+y) / 2 * ratio for p, x, y in zip(position, a, b)]
        for field, col, reduced in zip(('north', 'east', 'tvd'), (4, 5, 3), position):
            reduced_error = abs(float(actual[field]) - reduced)
            source_error = abs(float(actual[field]) - float(row[col]))
            assert reduced_error < 6e-7, (identity, field, 'reduced', actual[field], reduced)
            assert source_error < 1e-4, (identity, field, 'source', actual[field], row[col])
            errors['reduced_coordinate_error_m'] = max(errors['reduced_coordinate_error_m'], reduced_error)
            errors['source_coordinate_error_m'] = max(errors['source_coordinate_error_m'], source_error)
        previous = (md, tangent)
    return errors


def database_audit(partial=False):
    package = json.loads((REPORT / 'package.json').read_text())
    db, env, _ = connect()
    wells = q(db, "SELECT b.block_name,g.well_group_name,w.* FROM drilling_well w JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block b USING(block_id) WHERE b.block_name REGEXP '^模拟区块[A-E]$'")
    assert 0 < len(wells) <= 300, len(wells)
    if not partial:
        assert len(wells) == 300, len(wells)
    lookup = {w['well_name']: w for w in wells}
    expected_names = {w['well_name'] for w in package['wells']}
    assert len(lookup) == len(wells), '存在重复井名'
    assert set(lookup).issubset(expected_names), set(lookup) - expected_names
    if not partial:
        assert set(lookup) == expected_names
    selected = [w for w in package['wells'] if w['well_name'] in lookup]
    profile = Path(env.get('RUOYI_PROFILE', ROOT / '.local-runtime/uploadPath')).resolve()
    counts = Counter()
    accepted = []
    precision = {'source_coordinate_error_m': 0., 'reduced_coordinate_error_m': 0.}
    for index, item in enumerate(selected, 1):
        well = lookup[item['well_name']]
        bore = q(db, 'SELECT * FROM drilling_wellbore WHERE well_id=%s', (well['well_id'],))
        assert len(bore) == 1 and bore[0]['wellbore_name'] == item['wellbore_name'], item['well']
        versions = q(db, 'SELECT * FROM drilling_trajectory_version WHERE well_id=%s', (well['well_id'],))
        assert len(versions) == 2 and {v['trajectory_kind'] for v in versions} == {'DESIGN', 'ACTUAL'}, (item['well'], [(v['trajectory_kind'],v['survey_version_id']) for v in versions])
        files = q(db, 'SELECT * FROM data_file WHERE well_id=%s OR wellbore_id=%s ORDER BY file_id', (well['well_id'],bore[0]['wellbore_id']))
        assert len(files) == 2, (item['well'], len(files))
        expected_hashes = {item['docx_sha256'], item['xlsx_sha256']}
        assert {f['sha256'] for f in files} == expected_hashes, item['well']
        assert all(f['confirmed_at'] is not None and f['parse_status'] in ('PARSED','CONFIRMED') for f in files), item['well']
        for file in files:
            location = (profile / file['object_key']).resolve()
            assert location.is_relative_to(profile) and location.is_file()
            assert hashlib.sha256(location.read_bytes()).hexdigest() == file['sha256'], item['well']
        tables = document_tables(item['docx'])
        expected_design = max([t[1:] for t in tables if t[0][0].startswith('MD')], key=len)
        source = json.loads(gzip.decompress((PACKAGE / '表格输入' / (item['well'] + '.json.gz')).read_bytes()))
        expected_actual = source['sheets'][1]['rows'][1:source['actual_count'] + 1]
        for version in versions:
            kind = version['trajectory_kind']
            expected = expected_design if kind == 'DESIGN' else expected_actual
            stations = q(db, 'SELECT md,inclination,azimuth,tvd,north,east,dogleg FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', (version['survey_version_id'],))
            errors = station_audit(stations, expected, (item['well'], kind))
            for key, value in errors.items():
                precision[key] = max(precision[key], value)
            counts[kind + '_stations'] += len(stations)
        targets = q(db, 'SELECT target_name,target_type,geometry_json,tolerance_json FROM drilling_target WHERE well_id=%s', (well['well_id'],))
        assert len(targets) == item['target_count'], (item['well'], len(targets), item['target_count'])
        counts[well['block_name']] += 1
        expected_status = 'COMPLETED' if item['status'] == '已钻井' else 'DRILLING'
        assert bore[0]['engineering_status'] == expected_status, (item['well'],bore[0]['engineering_status'])
        counts[bore[0]['engineering_status']] += 1
        counts['files'] += len(files)
        counts['versions'] += len(versions)
        accepted.append({'well': item['well_name'], 'well_id': well['well_id'], 'wellbore_id': bore[0]['wellbore_id'], 'versions': [v['survey_version_id'] for v in versions], 'file_ids': [f['file_id'] for f in files], 'targets': len(targets)})
        if index % 25 == 0:
            print('database', index, '/' + str(len(selected)), flush=True)
    purge = json.loads((REPORT / 'purge.json').read_text())
    for table, keys in purge['selected_keys'].items():
        if not keys:
            continue
        pk = next(iter(keys[0]))
        remaining = q(db, f"SELECT COUNT(*) n FROM `{table}` WHERE `{pk}` IN ({','.join(['%s'] * len(keys))})", [r[pk] for r in keys])[0]['n']
        assert remaining == 0, (table, remaining)
    assert all(not (profile / key).exists() for key in purge['pending_object_keys'])
    groups = q(db, "SELECT b.block_name,COUNT(*) n FROM drilling_well_group g JOIN drilling_block b USING(block_id) WHERE b.block_name REGEXP '^模拟区块[A-E]$' GROUP BY b.block_id ORDER BY b.block_name")
    if not partial:
        assert [r['n'] for r in groups] == [5,7,3,1,1], groups
        all_files = q(db, """SELECT f.file_id,f.confirmed_at FROM data_file f
            LEFT JOIN drilling_wellbore wb ON wb.wellbore_id=f.wellbore_id
            LEFT JOIN drilling_well w ON w.well_id=COALESCE(f.well_id,wb.well_id)
            LEFT JOIN drilling_well_group g ON g.well_group_id=COALESCE(f.well_group_id,w.well_group_id)
            JOIN drilling_block b ON b.block_id=COALESCE(f.block_id,g.block_id)
            WHERE b.block_name REGEXP '^模拟区块[A-E]$'""")
        expected_ids = {fid for item in accepted for fid in item['file_ids']}
        assert len(expected_ids) == len(all_files) == 600, ('存在额外或缺失原件', len(all_files))
        assert {f['file_id'] for f in all_files} == expected_ids and all(f['confirmed_at'] for f in all_files)
        baseline = json.loads((REPORT / 'partial-database.json').read_text())
        current = {item['well']: item for item in accepted}
        for original in baseline['wells']:
            stored = current[original['well']]
            assert stored['well_id'] == original['well_id'] and stored['wellbore_id'] == original['wellbore_id']
            assert set(stored['versions']) == set(original['versions'])
            assert set(stored['file_ids']) == set(original['file_ids']), ('已导入井被重复替换', original['well'])
    result = {'passed': True, 'complete': not partial, 'confirmed_wells': len(selected), 'counts': dict(counts), 'precision': precision, 'groups': groups, 'old_primary_keys_absent': True, 'old_upload_objects_absent': True, 'wells': accepted}
    save('partial-database.json' if partial else 'database.json', result)
    db.close()
    return {k:v for k,v in result.items() if k != 'wells'}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=['package', 'database', 'database-partial', 'protected-before', 'protected-after'])
    args = p.parse_args()
    if args.phase in ('package','database','database-partial'):
        print(json.dumps(package_audit() if args.phase == 'package' else database_audit(partial=args.phase == 'database-partial'), ensure_ascii=False))
    else:
        snapshot = protected_snapshot()
        if args.phase == 'protected-after':
            before = json.loads((REPORT / 'protected-before.json').read_text())
            assert snapshot == before, '非A–E输入数据或原件摘要发生变化'
        save(args.phase + '.json', snapshot)
        print(json.dumps({'phase': args.phase, 'tables': snapshot['tables'], 'files': len(snapshot['files']), 'blocks': snapshot['block_counts']}, ensure_ascii=False))
