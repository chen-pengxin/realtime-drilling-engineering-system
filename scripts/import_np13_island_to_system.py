#!/usr/bin/env python3
"""Import the generated NP13 block dataset into the local realtime system.

This script only creates the three NP13 blocks and their dependent rows. It
refuses to modify an existing block with the same code and records a manifest
for physical cleanup of this isolated test dataset.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pymysql
from openpyxl import load_workbook
from pymysql.cursors import DictCursor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'np13_island'
UPLOAD_ROOT = Path(os.getenv('RUOYI_PROFILE', str(Path.home() / '.ruoyi/uploadPath'))).expanduser().resolve()
CONNECTOR_ROOT = ROOT / '.local-runtime' / 'connector-sources' / 'np13-island'
ADMIN = 'admin'


def js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def q(cur, sql: str, args: tuple[Any, ...] = ()):
    cur.execute(sql, args)
    return cur.fetchall()


def one(cur, sql: str, args: tuple[Any, ...] = ()):
    cur.execute(sql, args)
    return cur.fetchone()


def insert(cur, table: str, fields: list[str], values: list[Any]) -> int:
    cur.execute(f"INSERT INTO {table}({','.join(fields)}) VALUES({','.join(['%s'] * len(fields))})", values)
    return int(cur.lastrowid)


def read_stations(path: Path) -> list[dict[str, float]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb['实钻轨迹数据']
    headers = [str(v).strip().lower() if v is not None else '' for v in next(ws.iter_rows(values_only=True))]
    idx = {name: headers.index(name) for name in ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd', 'dogleg')}
    rows = []
    for values in ws.iter_rows(min_row=2, values_only=True):
        if values[idx['md']] is None:
            continue
        rows.append({key: float(values[pos] or 0) for key, pos in idx.items()})
    if len(rows) < 2:
        raise ValueError(f'{path}: fewer than 2 stations')
    return rows


def verify_baseline(cur, imported: dict[str, Any]) -> None:
    """Check current heads before committing an import or a replay cleanup."""
    for block in imported['blocks']:
        group = block['well_group_id']
        subject = block['positive_wellbore_id']
        versions = q(cur, """
            SELECT h.wellbore_id, h.survey_version_id, COUNT(s.station_id) AS n
            FROM drilling_trajectory_head h
            JOIN drilling_trajectory_version v USING (wellbore_id, trajectory_kind, survey_version_id)
            JOIN drilling_well w ON w.well_id = v.well_id
            JOIN drilling_trajectory_station s ON s.survey_version_id = v.survey_version_id
            WHERE w.well_group_id = %s AND h.trajectory_kind = 'ACTUAL'
              AND v.is_current = '1' AND v.quality_status = 'READY'
            GROUP BY h.wellbore_id, h.survey_version_id
        """, (group,))
        if ({v['survey_version_id'] for v in versions} != set(block['trajectory_versions'])
                or len(versions) != block['well_count']
                or [v['n'] for v in versions if v['wellbore_id'] == subject] != [5]):
            raise RuntimeError(f"井组 {group} 当前实钻版本或正钻井基线不完整")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--upload-root', type=Path, default=UPLOAD_ROOT)
    parser.add_argument('--execute', action='store_true', help='write the local database')
    args = parser.parse_args()
    data = args.data.resolve()
    manifest_path = data / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if not args.execute:
        print(json.dumps({'mode': 'PREVIEW', 'blocks': [(b['code'], b['well_count']) for b in manifest['blocks']],
                          'positive_wells': manifest['positive_wells'], 'database_write': False}, ensure_ascii=False, indent=2))
        return

    password = os.getenv('MYSQL_PASSWORD') or os.getenv('MYSQL_PWD') or os.getenv('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD')
    if not password:
        raise SystemExit('Set MYSQL_PASSWORD or MYSQL_PWD in the process environment')
    db = pymysql.connect(host=os.getenv('MYSQL_HOST', '127.0.0.1'), port=int(os.getenv('MYSQL_PORT', '3306')),
                         user=os.getenv('MYSQL_USER', 'root'), password=password,
                         database=os.getenv('MYSQL_DATABASE', 'ry'), charset='utf8mb4', cursorclass=DictCursor,
                         autocommit=False)
    args.upload_root.mkdir(parents=True, exist_ok=True)
    CONNECTOR_ROOT.mkdir(parents=True, exist_ok=True)
    imported: dict[str, Any] = {'project': manifest['project'], 'blocks': [], 'connectors': [], 'created_at': datetime.now(timezone.utc).isoformat()}
    try:
        with db.cursor() as cur:
            defaults_row = one(cur, 'SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')
            defaults = json.loads(defaults_row['algorithm_defaults_json']) if defaults_row else {}
            config_version = int(one(cur, 'SELECT config_version FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')['config_version']) if defaults_row else 0
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            for block_info in manifest['blocks']:
                code = f"{block_info['code']}-20261222"
                existing = one(cur, 'SELECT block_id FROM drilling_block WHERE block_code=%s', (code,))
                if existing:
                    raise RuntimeError(f'NP13 block already exists, refusing to overwrite: {code}')
                block_id = insert(cur, 'drilling_block',
                                  ['block_code', 'block_name', 'description', 'status', 'create_by', 'coordinate_system', 'construction_status', 'enabled'],
                                  [code, block_info['name'], 'NP1-3#ISLAND 实钻区块，按井口空间连续性构造', '0', ADMIN, 'LOCAL_ENU', 'DRILLING', '1'])
                group_code = f'{code}-G01'
                group_id = insert(cur, 'drilling_well_group',
                                  ['block_id', 'well_group_code', 'well_group_name', 'description', 'status', 'create_by', 'coordinate_system', 'construction_status', 'enabled'],
                                  [block_id, group_code, block_info['well_group'], 'NP1-3#ISLAND 实钻井组', '0', ADMIN, 'LOCAL_ENU', 'DRILLING', '1'])
                cur.execute('INSERT INTO drilling_well_group_member(well_group_id,user_id,role_code,create_by) VALUES(%s,1,%s,%s)', (group_id, 'OWNER', ADMIN))
                cur.execute('INSERT INTO drilling_well_group_organization(well_group_id,owner_user_id,update_by) VALUES(%s,1,%s)', (group_id, ADMIN))
                well_rows: list[dict[str, Any]] = []
                for item in block_info['wells']:
                    status = 'DRILLING' if item['positive_well'] else 'COMPLETED'
                    well_id = insert(cur, 'drilling_well',
                                     ['well_code', 'well_name', 'well_type', 'status', 'wellhead_n', 'wellhead_e', 'wellhead_tvd', 'metadata_json', 'create_by', 'well_group_id', 'engineering_category'],
                                     [f"{block_info['code']}-{item['sequence']:03d}", item['well'], 'DIRECTIONAL', status,
                                      item['wellhead_n'], item['wellhead_e'], 0.0,
                                      js({'dataset': 'NP1-3#ISLAND', 'block': block_info['name'], 'positive_well': item['positive_well'],
                                          'source_file': item['source'], 'coordinate_inferred': item['coordinate_inferred']}), ADMIN, group_id, 'WELL'])
                    bore_id = insert(cur, 'drilling_wellbore',
                                     ['well_id', 'wellbore_code', 'wellbore_name', 'engineering_status', 'reference_json'],
                                     [well_id, 'MAIN', item['wellbore'], status,
                                      js({'coordinate_system': 'LOCAL_ENU', 'north_reference': 'GRID_NORTH',
                                          'wellhead_north': item['wellhead_n'], 'wellhead_east': item['wellhead_e'],
                                          'source_dataset': 'NP1-3#ISLAND'})])
                    purpose = 'SUBJECT' if item['positive_well'] else 'NEIGHBOR'
                    cur.execute('INSERT INTO drilling_well_group_wellbore(well_group_id,wellbore_id,purpose) VALUES(%s,%s,%s)', (group_id, bore_id, purpose))
                    cur.execute('INSERT INTO drilling_wellbore_basic(wellbore_id,values_json) VALUES(%s,%s)',
                                (bore_id, js({'block': block_info['name'], 'well_group': block_info['well_group'], 'well': item['well'],
                                              'wellbore': item['wellbore'], 'well_type': '定向井', 'north': item['wellhead_n'],
                                              'east': item['wellhead_e'], 'coordinate_system': 'LOCAL_ENU', 'depth_datum': 'WELLHEAD',
                                              'construction_status': '正钻' if item['positive_well'] else '已钻'})))
                    source_path = data / item['xlsx']
                    source_bytes = source_path.read_bytes()
                    source_hash = hashlib.sha256(source_bytes).hexdigest()
                    object_key = f'drilling-files/{group_id}/np13-{item["sequence"]:03d}-{source_hash[:20]}.xlsx'
                    destination = args.upload_root / object_key
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source_path, destination)
                    # data_file enforces one scope owner. A trajectory source is
                    # owned by its wellbore, while the group is resolved through
                    # the wellbore membership tables in the registry views.
                    file_id = insert(cur, 'data_file',
                                     ['owner_user_id', 'file_category', 'business_type', 'original_name', 'object_key', 'content_type', 'file_size', 'sha256', 'create_by', 'wellbore_id', 'system_name', 'file_status', 'file_format', 'parse_status', 'confirmed_by', 'confirmed_at'],
                                     [1, 'SURVEY', 'SOURCE_DOCUMENT', source_path.name, object_key,
                                      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', len(source_bytes), source_hash, ADMIN,
                                      bore_id, f'{item["well"]}_实钻测斜_1', 'ACTIVE', 'xlsx', 'PARSED', ADMIN, now])
                    cur.execute('INSERT INTO drilling_file_purpose(file_id,purpose_code) VALUES(%s,%s)', (file_id, 'TRAJECTORY_DATA'))
                    stations = read_stations(source_path)
                    # No instrument budget is supplied by the source. Use the system's
                    # engineering defaults without inventing a confirmed version override.
                    ref = {'well': item['well'], 'block': block_info['name'], 'well_group': block_info['well_group'], 'wellbore': item['wellbore'],
                           'origin_md': 0.0, 'origin_north': item['wellhead_n'], 'origin_east': item['wellhead_e'], 'origin_tvd': 0.0,
                           'wellhead_north': item['wellhead_n'], 'wellhead_east': item['wellhead_e'], 'coordinate_system': 'LOCAL_ENU',
                           'local_frame_id': f'{block_info["name"]} 网格北 N/E 绝对坐标', 'north_reference': 'GRID_NORTH',
                           'depth_datum': 'WELLHEAD', 'length_unit': 'm', 'angle_unit': 'deg', 'trajectory_kind': 'ACTUAL',
                           'reference_status': 'READY', 'evaluation_eligibility': 'ELIGIBLE', 'coordinates_are_offsets': False,
                           'source_phase': '', 'document_role': 'TRAJECTORY_DATA',
                           'source_business_identity': {'dataset': 'NP1-3#ISLAND', 'source_file': item['source'], 'phase': 'ACTUAL'}}
                    trajectory_hash = hashlib.sha256(js(stations).encode()).hexdigest()
                    version_id = insert(cur, 'drilling_trajectory_version',
                                        ['well_id', 'version_no', 'source_file_id', 'config_version', 'import_mode', 'source_format', 'max_md', 'is_current', 'quality_summary_json', 'config_snapshot_json', 'create_by', 'wellbore_id', 'trajectory_kind', 'source_locator', 'content_sha256', 'reference_json', 'quality_status', 'label', 'trajectory_version_no'],
                                        [well_id, 1, file_id, config_version, 'FULL', 'xlsx', stations[-1]['md'], '1',
                                         js({'dataset': 'NP1-3#ISLAND', 'station_count': len(stations), 'positive_well': item['positive_well'],
                                             'source_station_count': item['source_station_count'], 'coordinate_inferred': item['coordinate_inferred']}), js(defaults), ADMIN,
                                         bore_id, 'ACTUAL', 'sheet:实钻轨迹数据:header:1', trajectory_hash, js(ref), 'READY', '实钻测斜 v1', 1])
                    cur.executemany('INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                                    [(version_id, s['md'], s['inclination'], s['azimuth'], s['north'], s['east'], s['tvd'], s.get('dogleg', 0.0), None, js(s)) for s in stations])
                    cur.execute('INSERT INTO drilling_trajectory_head(wellbore_id,trajectory_kind,survey_version_id) VALUES(%s,%s,%s)', (bore_id, 'ACTUAL', version_id))
                    cur.execute('INSERT INTO drilling_trajectory_revision(survey_version_id,revision_type,changed_from_md,changed_to_md,summary_json) VALUES(%s,%s,%s,%s,%s)',
                                (version_id, 'FULL', 0.0, stations[-1]['md'], js({'reason': 'NP1-3#ISLAND initial import', 'station_count': len(stations)})))
                    parse_payload = {'format': 'xlsx', 'status': 'PARSED', 'metadata': {'trajectory_kind': 'ACTUAL', 'engineering': {'block': block_info['name'], 'well_group': block_info['well_group'], 'well': item['well'], 'wellbore': item['wellbore'], 'wellhead_north': item['wellhead_n'], 'wellhead_east': item['wellhead_e']}, 'coordinate_system': 'LOCAL_ENU', 'north_reference': 'GRID_NORTH'}, 'trajectories': [{'kind': 'ACTUAL', 'label': '实钻轨迹数据', 'locator': 'sheet:实钻轨迹数据:header:1', 'row_count': len(stations), 'first_md': stations[0]['md'], 'last_md': stations[-1]['md'], 'reference': ref}], 'diagnostics': []}
                    cur.execute('INSERT INTO drilling_file_parse_cache(file_id,parse_result_json,error_message,expires_at) VALUES(%s,%s,NULL,%s)',
                                (file_id, js(parse_payload), now + timedelta(days=365)))
                    well_rows.append({'well_id': well_id, 'wellbore_id': bore_id, 'version_id': version_id, 'file_id': file_id, 'item': item, 'csv': str((data / item['csv']).resolve())})
                subject = next(row for row in well_rows if row['item']['positive_well'])
                # Group membership supplies the candidates. An explicit selection row
                # is a manual override and would prevent automatic rescreening.
                connector_folder = CONNECTOR_ROOT / block_info['code']
                connector_folder.mkdir(parents=True, exist_ok=True)
                connector_csv = connector_folder / f'{subject["item"]["well"]}.csv'
                shutil.copyfile(subject['csv'], connector_csv)
                connector_config = {'fileSourceMode': 'DIRECTORY', 'filePattern': connector_csv.name, 'fileUrls': [], 'sheetName': '', 'csvEncoding': 'utf-8-sig',
                                    'mdColumn': 'md', 'incColumn': 'inclination', 'aziColumn': 'azimuth', 'table': 'survey', 'batchSize': 500,
                                    'pollSeconds': 1, 'timeoutSeconds': 5, 'reorderWindow': 3.0, 'wellUid': subject['item']['well'],
                                    'wellboreUid': subject['item']['wellbore'], 'trajectoryUid': f'{subject["item"]["well"]}-actual',
                                    'wellboreId': subject['wellbore_id'], 'wireFormat': 'CSV', 'lengthUnit': 'm', 'angleUnit': 'deg',
                                    'northReference': 'GRID_NORTH', 'timestampColumn': '', 'backfillOnReconnect': False}
                connector_id = insert(cur, 'drilling_realtime_connector',
                                      ['well_group_id', 'well_id', 'connector_name', 'connector_type', 'endpoint_uri', 'credential_ref', 'config_json', 'cursor_json', 'status', 'create_by'],
                                      [group_id, subject['well_id'], f'{block_info["name"]}：{subject["item"]["well"]} 实钻测斜', 'CSV', str(connector_folder), None, js(connector_config), js({}), 'DISABLED', ADMIN])
                imported['connectors'].append({'connector_id': connector_id, 'block': block_info['name'], 'well_group_id': group_id,
                                               'well_id': subject['well_id'], 'wellbore_id': subject['wellbore_id'], 'csv': str(connector_csv)})
                block_manifest = {'block_id': block_id, 'block_code': code, 'well_group_id': group_id, 'well_count': block_info['well_count'],
                                  'positive_well_id': subject['well_id'], 'positive_wellbore_id': subject['wellbore_id'],
                                  'trajectory_versions': [r['version_id'] for r in well_rows], 'file_ids': [r['file_id'] for r in well_rows]}
                imported['blocks'].append(block_manifest)
                verify_baseline(cur, imported)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    manifest['system_import'] = imported
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(imported, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
