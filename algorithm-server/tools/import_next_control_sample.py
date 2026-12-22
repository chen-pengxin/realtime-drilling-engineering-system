#!/usr/bin/env python3
"""Register the steering-backend reference case as one normal simulation well.

Dry-run is the default. Use --apply only in an explicitly authorized local
installation. Existing engineering records are never updated by this importer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

ROOT = Path(__file__).resolve().parents[2]
REQUEST = ROOT / 'algorithm-server/app/tasks/next_control/sample_data/request.json'
DEFAULTS = ROOT / 'ruoyi-java/ruoyi-admin/src/main/resources/drilling/native-defaults.json'
BLOCK_CODE = 'SIM-NEXT-CONTROL'
GROUP_CODE = 'SIM-NEXT-CONTROL-01'
WELL_CODE = 'NC-SAMPLE-01'
BORE_CODE = 'MAIN'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unit_vector(inc: float, azi: float) -> tuple[float, float, float]:
    import math
    i, a = math.radians(inc), math.radians(azi)
    return math.sin(i) * math.cos(a), math.sin(i) * math.sin(a), math.cos(i)


def trajectory_rows(stations: list[dict], origin: dict) -> list[dict]:
    """Minimum-curvature coordinates, with the source tie-on at the first MD."""
    import math
    out = [{**stations[0], 'north': float(origin['north']), 'east': float(origin['east']), 'tvd': float(origin['tvd'])}]
    for previous, current in zip(stations, stations[1:]):
        md = float(current['md']) - float(previous['md'])
        u, v = unit_vector(float(previous['inclination']), float(previous['azimuth'])), unit_vector(float(current['inclination']), float(current['azimuth']))
        dot = max(-1.0, min(1.0, sum(a*b for a, b in zip(u, v))))
        dogleg = math.acos(dot)
        ratio = 1.0 if dogleg < 1e-10 else 2.0 / dogleg * math.tan(dogleg / 2.0)
        d = [md * ratio * (a+b) / 2.0 for a, b in zip(u, v)]
        out.append({**current, 'north': out[-1]['north'] + d[0], 'east': out[-1]['east'] + d[1], 'tvd': out[-1]['tvd'] + d[2], 'dogleg': math.degrees(dogleg) * 30.0 / md if md else 0.0})
    return out


def load_tracks() -> tuple[dict, dict, dict]:
    request = json.loads(REQUEST.read_text(encoding='utf-8'))
    design_input = request['design_trajectory']
    design_stations = design_input['stations']
    origin = {'north': design_input['origin_north'], 'east': design_input['origin_east'], 'tvd': design_input['origin_tvd']}
    design = trajectory_rows(design_stations, origin)
    current = request['current_station']
    actual_stations = [row for row in design_stations if float(row['md']) < float(current['md'])]
    actual_stations.append({'md': current['md'], 'inclination': current['inclination'], 'azimuth': current['azimuth']})
    actual = trajectory_rows(actual_stations, origin)
    delta = {axis: float(current[axis]) - float(actual[-1][axis]) for axis in ('north', 'east', 'tvd')}
    for track in (actual, design):
        for row in track:
            for axis in ('north', 'east', 'tvd'):
                row[axis] += delta[axis]
    actual[-1].update({axis: float(current[axis]) for axis in ('north', 'east', 'tvd')})
    return request, actual, design


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='write the sample to the business database')
    parser.add_argument('--file-root', type=Path, default=Path(os.getenv('DRILLING_FILE_ROOT', str(Path(os.getenv('RUOYI_PROFILE', str(Path.home() / '.ruoyi/uploadPath'))) / 'drilling-files'))))
    parser.add_argument('--owner-user-id', type=int, default=int(os.getenv('DRILLING_SAMPLE_OWNER_ID', '1')))
    args = parser.parse_args()
    request, actual, design = load_tracks()
    print(f'block={BLOCK_CODE}; group={GROUP_CODE}; well={WELL_CODE}; actual={len(actual)} stations; design={len(design)} stations')
    print(f'起算测深={actual[-1]["md"]} m; 规划长度={request["forecast_length_m"]} m; 连续滑动上限={request["max_continuous_slide_m"]} m')
    if not args.apply:
        print('Dry run only. No database records were written.')
        return
    database = {
        'host': os.getenv('DRILLING_DB_HOST', os.getenv('MYSQL_HOST', '127.0.0.1')),
        'port': int(os.getenv('DRILLING_DB_PORT', os.getenv('MYSQL_PORT', '3306'))),
        'database': os.getenv('DRILLING_DB_NAME', os.getenv('MYSQL_DATABASE', 'ry')),
        'user': os.getenv('DRILLING_DB_USER', os.getenv('MYSQL_USER', 'root')),
        'password': os.getenv('DRILLING_DB_PASSWORD', os.getenv('MYSQL_PASSWORD', '')),
    }
    if not database['password']:
        raise SystemExit('Database password must be supplied in the process environment')

    defaults = json.loads(DEFAULTS.read_text(encoding='utf-8'))
    ref = {'coordinate_system': 'LOCAL_ENU', 'local_frame_id': 'STEERING_BACKEND_REFERENCE', 'depth_datum': '模拟算例统一深度基准', 'depth_datum_elevation_m': 0,
           'north_reference': 'GRID_NORTH', 'length_unit': 'm', 'angle_unit': 'deg', 'reference_status': 'READY',
           'origin_north': actual[0]['north'], 'origin_east': actual[0]['east'], 'origin_tvd': actual[0]['tvd']}
    config = {**defaults, 'nextControl': {**defaults['nextControl'], 'defaultLengthMode': 'STANDS', 'defaultStandCount': 3,
        'defaultForecastLengthM': request['forecast_length_m'], 'maxContinuousSlideM': request['max_continuous_slide_m']}}
    args.file_root.mkdir(parents=True, exist_ok=True)
    db = pymysql.connect(**database,
        charset='utf8mb4', cursorclass=DictCursor, autocommit=False)
    try:
        with db.cursor() as c:
            c.execute("SELECT block_id FROM drilling_block WHERE block_code=%s", (BLOCK_CODE,)); row=c.fetchone()
            if row: raise RuntimeError('Simulation block already exists; importer leaves existing records untouched')
            c.execute("INSERT INTO drilling_block(block_code,block_name,basin,description,create_by) VALUES(%s,%s,%s,%s,%s)", (BLOCK_CODE,'下步规划模拟区块','算法模拟数据','steering-mode-backend参考算例','system-seed'))
            block=c.lastrowid
            c.execute("INSERT INTO drilling_well_group(block_id,well_group_code,well_group_name,coordinate_system,description,create_by) VALUES(%s,%s,%s,%s,%s,%s)", (block,GROUP_CODE,'下步规划参考算例','LOCAL_ENU','steering-mode-backend参考算例','system-seed'))
            group=c.lastrowid
            c.execute("INSERT INTO drilling_well_group_member(well_group_id,user_id,role_code) VALUES(%s,%s,'OWNER')",(group,args.owner_user_id))
            c.execute("INSERT INTO drilling_well(well_group_id,well_code,well_name,well_type,status,wellhead_n,wellhead_e,wellhead_tvd,metadata_json,create_by) VALUES(%s,%s,%s,'DIRECTIONAL','ACTIVE',%s,%s,%s,%s,'system-seed')",(group,WELL_CODE,'下步规划参考井',actual[0]['north'],actual[0]['east'],actual[0]['tvd'],json.dumps({'sample':'steering-mode-backend'},ensure_ascii=False)))
            well=c.lastrowid
            c.execute("INSERT INTO drilling_wellbore(well_id,wellbore_code,wellbore_name,engineering_status,reference_json) VALUES(%s,%s,%s,'DRILLING',%s)",(well,BORE_CODE,'主井眼',json.dumps(ref,ensure_ascii=False)))
            bore=c.lastrowid
            c.execute("INSERT INTO drilling_well_group_wellbore(well_group_id,wellbore_id,purpose) VALUES(%s,%s,'SUBJECT')",(group,bore))
            tracks={'ACTUAL':actual,'DESIGN':design}
            file_objects=[]
            for kind, rows in tracks.items():
                payload=json.dumps(rows,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
                digest=sha(payload); filename=f'{WELL_CODE}-{kind}.json'; object_key=f'drilling-files/{group}/{filename}'
                destination=args.file_root/object_key; destination.parent.mkdir(parents=True,exist_ok=True); destination.write_bytes(payload)
                file_objects.append((kind,rows,payload,digest,filename,object_key))
            for kind, rows, payload, digest, filename, object_key in file_objects:
                c.execute("INSERT INTO data_file(well_group_id,owner_user_id,file_category,business_type,original_name,system_name,object_key,content_type,file_size,sha256,file_format,file_status,parse_status,confirmed_by,confirmed_at,create_by) VALUES(%s,%s,'SURVEY','SOURCE_DOCUMENT',%s,%s,%s,'application/json',%s,%s,'JSON','ACTIVE','PARSED','system-seed',NOW(),'system-seed')",(group,args.owner_user_id,filename,filename,object_key,len(payload),digest)); file_id=c.lastrowid
                c.execute("SELECT COALESCE(MAX(version_no),0)+1 AS n FROM drilling_trajectory_version WHERE well_id=%s FOR UPDATE",(well,)); version_no=c.fetchone()['n']
                c.execute("INSERT INTO drilling_trajectory_version(well_id,version_no,source_file_id,config_version,source_format,max_md,is_current,config_snapshot_json,quality_summary_json,create_by,wellbore_id,trajectory_kind,source_locator,content_sha256,reference_json,quality_status,label,trajectory_version_no) VALUES(%s,%s,%s,1,'JSON',%s,%s,%s,%s,'system-seed',%s,%s,%s,%s,%s,'READY',%s,1)",(well,version_no,file_id,rows[-1]['md'],'1' if kind=='ACTUAL' else '0',json.dumps(config,ensure_ascii=False),json.dumps({'station_count':len(rows),'sample':'steering-mode-backend'}),bore,kind,filename,digest,json.dumps(ref,ensure_ascii=False),f'{filename}'))
                version=c.lastrowid
                c.executemany("INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,raw_json) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",[(version,r['md'],r['inclination'],r['azimuth'],r['north'],r['east'],r['tvd'],r.get('dogleg'),json.dumps(r,ensure_ascii=False)) for r in rows])
                c.execute("INSERT INTO drilling_trajectory_revision(survey_version_id,revision_type,changed_to_md,summary_json) VALUES(%s,'FULL',%s,%s)",(version,rows[-1]['md'],json.dumps({'sample':'steering-mode-backend'},ensure_ascii=False)))
                c.execute("INSERT INTO drilling_trajectory_head(wellbore_id,trajectory_kind,survey_version_id) VALUES(%s,%s,%s)",(bore,kind,version))
        db.commit()
        print(f'Imported block {block}, well group {group}, bore {bore}.')
    except Exception:
        db.rollback()
        for _,_,_,_,_,object_key in locals().get('file_objects',[]):
            (args.file_root/object_key).unlink(missing_ok=True)
        raise
    finally:
        db.close()


if __name__ == '__main__':
    main()
