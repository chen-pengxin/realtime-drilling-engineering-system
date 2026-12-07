"""Generate independent F-51 surveys and verify with the production model and scene classifier.

Run with the algorithm environment. Inputs are read-only; outputs stay under this repository.
No database, connector, model activation or training writes are performed.
"""
import argparse
import copy
import gzip
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'algorithm-server'))
from app.shared.trajectory.min_curvature import compute_minimum_curvature, minimum_curvature_increment
from app.tasks.prediction.attitude_v1.runtime import Runtime
from app.tasks.replanning.scenarios import recognize
from app.schemas import PlanningInput

KEYS = ('md', 'inclination', 'azimuth', 'tvd', 'north', 'east')
NAMES = ('01-增斜', '02-降斜', '03-扭方位', '04-稳斜微调', '05-水平微调', '06-绕障')


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def source_data(folder):
    import openpyxl
    from docx import Document
    source = folder / '实钻轨迹.xlsx'
    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
    metadata = dict(list(book['基本信息'].values)[1:])
    rows = list(book['实钻轨迹数据'].values)
    prefix = [dict(zip(KEYS, map(float, row[:6]))) for row in rows[1:]
              if isinstance(row[0], (float, int)) and float(row[0]) <= 100]
    doc = folder / '设计文档.docx'
    table = Document(doc).tables[3]
    design = [dict(zip(KEYS, map(float, [c.text for c in r.cells[:6]]))) for r in table.rows[1:]]
    assert len(prefix) == 101 and prefix[-1]['md'] == 100
    assert metadata['井名'] == '模拟区块F-井组01-51'
    return metadata, prefix, design, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (source, doc)}


def extension(design, azimuth):
    """Keep the original design, then add a 3°/30m build and a horizontal tangent."""
    rows = list(design)
    initial = rows[-1]
    end = initial['md'] + (90 - initial['inclination']) * 10
    depths = sorted(set([initial['md'], end, 6500.] + list(map(float, range(math.ceil(initial['md']), 6501)))))
    for md in depths[1:]:
        inc = min(90, initial['inclination'] + (md - initial['md']) / 10)
        previous = rows[-1]
        delta, _, _ = minimum_curvature_increment(md - previous['md'], previous['inclination'], previous['azimuth'], inc, azimuth)
        rows.append(dict(md=md, inclination=inc, azimuth=azimuth,
                         **{k: previous[k]+float(v) for k, v in zip(('north', 'east', 'tvd'), delta)}))
    return rows


def ramp(md, start, length):
    return min(1., max(0., (md-start)/length))


def actual(prefix, design, index):
    end = 5600 if index == 4 else 3150
    anchor = prefix[-1]
    continuation = [dict(anchor)]
    for row in design:
        md = row['md']
        if not 100 < md <= end:
            continue
        # Keep the original 1 m increment case and the measured 0–100 m prefix.
        if index != 0 and abs(md/10-round(md/10)) > 1e-7 and abs(md-round(md)) < 1e-7:
            continue
        inc, azi = row['inclination'], row['azimuth']
        if index == 0:
            inc -= 2.5*ramp(md, 1700, 100)
        else:
            inc += .001*ramp(md, 300, 100)
            if index == 1:
                inc += 2.4060558080673218*ramp(md, 1700, 100)
            elif index == 2:
                azi += 5.6710875034332275*ramp(md, 1700, 100)
            elif index == 3:
                peak = 4.39176332950592
                inc += peak*ramp(md, 1650, 100)-(peak-.75)*ramp(md, 2300, 100)
                azi -= .3*ramp(md, 2300, 100)
            elif index == 4:
                peak = 4.96537971496582
                inc += peak*ramp(md, 4200, 100)-(peak-.5)*ramp(md, 5200, 100)
                azi += .5*ramp(md, 5200, 100)
            else:
                early = -1.3913993835449205
                inc += early*ramp(md, 1700, 100)+(10-early)*ramp(md, 2900, 200)
        continuation.append(dict(md=md, inclination=inc, azimuth=azi))
    reduced = compute_minimum_curvature(continuation, tuple(anchor[k] for k in ('north', 'east', 'tvd')))
    rows = list(prefix) + [{k:getattr(r,k) for k in KEYS} for r in reduced[1:]]
    assert rows[:101] == prefix and rows[-1]['md'] == end
    return rows


def obstacle(rows, prediction, reference_uncertainty):
    """Independent 3°/30m well crossing the prediction beyond the measured point."""
    import numpy as np
    az, inc = np.radians([rows[-1]['azimuth'], rows[-1]['inclination']])
    side = np.array([-np.sin(az), np.cos(az)])
    normal = np.array([np.cos(inc)*np.cos(az), np.cos(inc)*np.sin(az), -np.sin(inc)])
    point = np.array([prediction['predicted_stations'][-1][k] for k in ('north','east','tvd')])
    crossing = point + 36.4996337890625*normal
    radius = 30/np.radians(3)
    vertical = crossing[2]-radius
    origin = crossing[:2]-(radius+300)*side
    end = vertical+900+300+150
    depths = sorted({*map(float, range(0, int(end)+1, 10)), vertical, vertical+900, vertical+1200, end})
    surveys = [dict(md=md, inclination=min(90,max(0,(md-vertical)/10)), azimuth=(rows[-1]['azimuth']+90)%360) for md in depths]
    reduced = compute_minimum_curvature(surveys, (float(origin[0]), float(origin[1]), 0))
    uncertainty = copy.deepcopy(reference_uncertainty)
    uncertainty['calculation_frame'].update(origin_north=float(origin[0]), origin_east=float(origin[1]))
    return dict(well_id=9900001, survey_version_id=9900001, canonical_coordinates=True,
                stations=[{k:getattr(r,k) for k in KEYS} for r in reduced], uncertainty=uncertainty,
                branch_topology=dict(well_id=9900001,bore_id=9900001,bore_name='F51-绕障测试邻井',source_version_id=9900001,trajectory_kind='ACTUAL'))


def workbook_values(rows):
    from app.shared.trajectory.min_curvature import canonical_stations
    from app.shared.trajectory.standard_geometry import horizontal_increment
    stations = canonical_stations(rows)
    length = 0.
    values = []
    for i, station in enumerate(stations):
        if i:
            length += horizontal_increment(stations[i-1], station)
        dn, de = station.north-stations[0].north, station.east-stations[0].east
        displacement = math.hypot(dn, de)
        values.append([station.md, station.inclination, station.azimuth, station.tvd,
            station.north, station.east, displacement,
            math.degrees(math.atan2(de,dn))%360 if displacement else 0.,
            length, station.to_dict()['dogleg'], '井口' if i == 0 else ''])
    return values


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, help='省略时使用输出目录中的原始资料快照')
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/scenario-f-six-20261205')
    parser.add_argument('--cases', nargs='+', choices=NAMES, default=list(NAMES[1:]), help='默认仅更新02～06；01需显式指定')
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT):
        raise ValueError('输出必须位于 realtime-drilling-engineering-system')
    args.output.mkdir(parents=True, exist_ok=True)
    previous = json.loads((args.output/'核验汇总.json').read_text())
    if args.source:
        metadata, prefix, original, hashes = source_data(args.source)
    else:
        metadata = json.loads((args.output/'基本信息.json').read_text())
        prefix = json.loads((args.output/'原始100m实测点.json').read_text())
        original = json.loads((args.output/'原始设计轨迹.json').read_text())
        hashes = previous['source_sha256']
    horizontal = extension(original, prefix[-1]['azimuth'])
    runtime = Runtime(state_root=args.output/'.isolated-model-state')
    snapshot = json.loads((args.output/'判断配置快照.json').read_text())
    trajectory = snapshot['prediction'].get('trajectoryAssessment') or {}
    windows = dict(zero_length_m=snapshot['prediction'].get('sensorOffsetM',10), rod_length_m=trajectory.get('rodLengthM',9), control_rods=trajectory.get('controlRods',1), trend_rods=trajectory.get('trendRods',3))
    planes = {key:{'enabled':v['enabled'],'threshold_m':v['thresholdM']} for key,v in snapshot['planning_deviation']['planes'].items()}
    shared = json.loads(gzip.decompress((args.output/'防碰邻井快照.json.gz').read_bytes()))
    cases = previous['cases']
    for index, name in enumerate(NAMES):
        if name not in args.cases:
            continue
        design = horizontal if index == 4 else original
        rows = actual(prefix, design, index)
        prediction = runtime.infer(dict(stations=rows, design_stations=design,
            prediction_windows=windows, sensor_offset_m=10, auto_incremental_training=False))
        context = dict(last_measured_md=rows[-1]['md'], last_measured_station=rows[-1],
            windows=windows, planes=planes, design_stations=design, predicted_stations=prediction['predicted_stations'])
        own_obstacles = [obstacle(rows, prediction, shared['reference']['uncertainty'])] if index == 5 else []
        case_dir = args.output/name
        payload = json.loads((case_dir/'场景判断输入.json').read_text())
        payload.update({'start_'+k:rows[-1][k] for k in KEYS})
        payload.update(target={k:design[-1][k] for k in ('north','east','tvd')}, target_inclination=design[-1]['inclination'], target_azimuth=design[-1]['azimuth'], obstacles=own_obstacles)
        payload['history']['stations'] = rows
        payload['native_options']['prediction_assessment'] = context
        full = copy.deepcopy(payload)
        full['obstacles'] = shared['neighbors']+own_obstacles
        assessment = recognize(PlanningInput.model_validate(full))
        assert assessment['scene'] == ('COLLISION' if index == 5 else 'DEVIATION'), (name, assessment['scene'], assessment['planes'])
        if index < 5:
            assert not assessment['collision_risk']
        else:
            assert assessment['collision_risk'] and not assessment['exceeded_planes']
        component, lateral = assessment['normal_inclination_component_m'], assessment['lateral_component_m']
        if index == 0: assert component < -5
        if index == 1: assert component > 5
        if index == 2: assert abs(lateral) > abs(component)*3
        if index in (3,4): assert abs(rows[-1]['inclination']-next(r['inclination'] for r in design if r['md']==rows[-1]['md'])) <= 1
        if index == 4: assert 89 <= rows[-1]['inclination'] <= 91
        certificate = case_dir/'再规划核验结果.json'
        encoded = json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False).encode()
        source_changed = hashlib.sha256(encoded).hexdigest() != hashlib.sha256((case_dir/'实测数据.json').read_bytes()).hexdigest()
        if source_changed:
            certificate.unlink(missing_ok=True)
            for key in ('actual_collision_risk','actual_minimum_sf','predicted_collision_risk','predicted_minimum_sf','first_deviation_md','predicted_collision_check_count'):
                cases[index].pop(key, None)
            cases[index].update(solver_status='NOT_VERIFIED',feasible_solution=None,
                every_source_point_prediction_checked=False,end_to_end_10s_verified=False)
        dump(case_dir/'实测数据.json', rows)
        dump(case_dir/'模型预测.json', prediction)
        dump(case_dir/'场景判断输入.json', payload)
        dump(case_dir/'场景判断结果.json', assessment)
        if own_obstacles: dump(case_dir/'障碍邻井.json', own_obstacles[0])
        cases[index] = {**cases[index], **dict(name=name, end_md=rows[-1]['md'], inclination=rows[-1]['inclination'], azimuth=rows[-1]['azimuth'],
            scene=assessment['scene'], normal_m=assessment['planes']['normal']['value_m'], inclination_component_m=component, lateral_component_m=lateral,
            nearest_centerline_m=assessment['nearest_channel_distance_m'], model_version=prediction['model_version'], model_elapsed_ms=prediction['elapsed_ms'],
            design='水平段测试设计' if index==4 else '原始设计', stations=len(rows))}
    dump(args.output/'水平段测试设计.json', horizontal)
    dump(args.output/'核验汇总.json', {**previous, **dict(source_sha256=hashes, prefix_stations=101, config_version=snapshot['config_version'], planes=planes, windows=windows, cases=cases)})
    print(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
