#!/usr/bin/env python3
"""Read-only verification of the retained X dataset against its raw workbooks."""
from pathlib import Path
import hashlib
import json
import math
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from openpyxl import load_workbook
from generate_dataset_x import independent_minimum_curvature
from purge_simulated_datasets import connect

OUT = ROOT / 'outputs/dataset-x-20261212'


def measurements(name):
    book = load_workbook(OUT / '导入文件' / name, data_only=True)
    sheet = book['实钻测斜数据']
    assert sheet.max_column == 3  # No precomputed N/E/TVD in the upload.
    result = [dict(zip(('md', 'inclination', 'azimuth'), map(float, row)))
              for row in sheet.iter_rows(min_row=2, values_only=True)]
    book.close()
    return result


def main():
    manifest = json.loads((OUT / '构造与独立核验.json').read_text())
    db, _, _ = connect()

    def query(sql, values=()):
        with db.cursor() as cursor:
            cursor.execute(sql, values)
            return cursor.fetchall()

    group = query("SELECT g.well_group_id,b.block_id FROM drilling_well_group g JOIN drilling_block b USING(block_id) WHERE b.block_name='模拟区块X' AND g.well_group_name='模拟区块X-井组01'")
    assert len(group) == 1
    group_id = group[0]['well_group_id']
    results = []
    for index, well in enumerate(manifest['wells'], 1):
        bore = query('SELECT b.wellbore_id,b.engineering_status,w.well_id FROM drilling_well w JOIN drilling_wellbore b USING(well_id) WHERE w.well_group_id=%s AND w.well_name=%s AND b.wellbore_name=%s', (group_id, well['well'], well['wellbore']))
        assert len(bore) == 1
        bore = bore[0]
        assert bore['engineering_status'] == ('DRILLING' if index == 1 else 'COMPLETED')
        versions = query("SELECT v.survey_version_id,v.parent_version_id,v.import_mode,v.reference_json FROM drilling_trajectory_version v WHERE v.well_id=%s AND v.trajectory_kind='ACTUAL' ORDER BY v.survey_version_id", (bore['well_id'],))
        assert len(versions) == index
        latest = versions[-1]
        head = query("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'", (bore['wellbore_id'],))[0]
        assert head['survey_version_id'] == latest['survey_version_id']
        reference = json.loads(latest['reference_json'])
        assert reference['crs'] == manifest['wells'][0]['crs']
        assert reference['north_reference'] == 'GRID_NORTH'
        assert reference['source_north_reference'] == 'MAGNETIC_NORTH'
        first = measurements(well['well'] + '-实钻第1批.xlsx')
        raw = {row['md']: row for row in first}
        if index == 2:
            second = measurements(well['well'] + '-实钻第2批-连续3点复测.xlsx')
            raw.update({row['md']: row for row in second})
            assert latest['import_mode'] == 'RESURVEY_APPEND'
            assert latest['parent_version_id'] == versions[0]['survey_version_id']
        raw = [raw[md] for md in sorted(raw)]
        assert len(raw) == well['final_points']
        expected = independent_minimum_curvature([
            {**row, 'inclination': round(row['inclination'], 6),
             'azimuth': round((row['azimuth'] + well['magnetic_declination'] - well['meridian_convergence']) % 360, 6) % 360}
            for row in raw], [well['wellhead_north'], well['wellhead_east'], 0.])
        stations = query('SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', (latest['survey_version_id'],))
        stations = [{key: float(value) for key, value in row.items()} for row in stations]
        assert len(stations) == len(expected)
        assert len({row['md'] for row in stations}) == len(stations)
        errors = {axis: max(abs(a[axis] - b[axis]) for a, b in zip(stations, expected))
                  for axis in ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')}
        assert max(errors.values()) < 1e-5, errors
        gaps = [(b['md'], round(b['md'] - a['md'], 6)) for a, b in zip(raw, raw[1:])]
        assert all(gap == (25. if md <= 600 else 9.6) for md, gap in gaps)
        item = dict(**bore, current_version=latest['survey_version_id'], points=len(stations),
                    max_md=stations[-1]['md'], max_absolute_error=errors,
                    latitude=well['latitude'], longitude=well['longitude'],
                    magnetic_declination=well['magnetic_declination'], meridian_convergence=well['meridian_convergence'])
        if index == 2:
            old = query('SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', (versions[0]['survey_version_id'],))
            current = {row['md']: row for row in stations}
            changed = [float(row['md']) for row in old if any(float(row[axis]) != current[float(row['md'])][axis] for axis in ('inclination', 'azimuth'))]
            assert changed == well['remeasured_mds']
            for row in old:
                if float(row['md']) < changed[0]:
                    assert all(float(row[axis]) == current[float(row['md'])][axis] for axis in ('north', 'east', 'tvd'))
            original = [{**row} for row in expected]
            for row in original:
                if row['md'] in changed:
                    row['inclination'] -= .08
                    row['azimuth'] -= .12
            original = independent_minimum_curvature(original, [well['wellhead_north'], well['wellhead_east'], 0.])
            shift = max(math.dist([a[k] for k in ('north', 'east', 'tvd')], [b[k] for k in ('north', 'east', 'tvd')]) for a, b in zip(expected, original))
            assert shift < .06
            revision = query('SELECT summary_json FROM drilling_trajectory_revision WHERE survey_version_id=%s', (latest['survey_version_id'],))[0]
            summary = json.loads(revision['summary_json'])
            assert {k: summary['change_summary'][k] for k in ('added', 'removed', 'resurvey')} == dict(added=62, removed=0, resurvey=3)
            item.update(changed_measurement_mds=changed, unchanged_historical_measurements=len(old)-3,
                        maximum_resurvey_position_change_m=shift, revision=summary)
        results.append(item)
    files = query('SELECT file_id,original_name,sha256,confirmed_at FROM data_file WHERE wellbore_id IN (%s,%s) ORDER BY file_id', tuple(r['wellbore_id'] for r in results))
    assert len(files) == 5
    for file in files:
        assert file['confirmed_at'] is not None
        assert hashlib.sha256((OUT / '导入文件' / file['original_name']).read_bytes()).hexdigest() == file['sha256']
    tasks = query('SELECT task_id,reference_well_id,reference_survey_version_id,trajectory_scope,status FROM anti_collision_task WHERE well_group_id=%s ORDER BY task_id', (group_id,))
    assert tasks and all(t['reference_well_id'] == results[0]['well_id'] for t in tasks)
    actual = [t for t in tasks if t['trajectory_scope'] == 'ACTUAL'][-1]
    assert actual['status'] == 'SUCCESS'
    links = query('SELECT well_id,survey_version_id,role FROM anti_collision_task_well WHERE task_id=%s', (actual['task_id'],))
    assert any(l['well_id'] == results[1]['well_id'] and l['survey_version_id'] == results[1]['current_version'] for l in links)
    report = dict(**group[0], head_distance_m=manifest['head_distance_m'], wells=results,
                  files=files, collision_tasks=tasks, latest_actual_task_links=links,
                  raw_uploads_have_coordinates=False, only_three_historical_measurements_changed=True,
                  formula='grid = magnetic + declination - convergence', passed=True)
    destination = ROOT / 'docs/verification/dataset-x-20261212.json'
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str)+'\n')
    db.close()
    print(json.dumps(dict(passed=True, well_group_id=group_id, points=[r['points'] for r in results],
                         report=str(destination.relative_to(ROOT))), ensure_ascii=False))


if __name__ == '__main__':
    main()
