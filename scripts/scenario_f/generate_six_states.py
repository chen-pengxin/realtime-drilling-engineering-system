"""Generate independent F-51 surveys and verify with the production model and scene classifier.

Run with the algorithm environment. Inputs are read-only; outputs stay under this repository.
No database, connector, model activation or training writes are performed.
"""
import argparse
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
    depths = sorted(set([initial['md'], end, 5500.] + list(map(float, range(math.ceil(initial['md']), 5501)))))
    for md in depths[1:]:
        inc = min(90, initial['inclination'] + (md - initial['md']) / 10)
        previous = rows[-1]
        delta, _, _ = minimum_curvature_increment(md - previous['md'], previous['inclination'], previous['azimuth'], inc, azimuth)
        rows.append(dict(md=md, inclination=inc, azimuth=azimuth,
                         **{k: previous[k]+float(v) for k, v in zip(('north', 'east', 'tvd'), delta)}))
    return rows


def actual(prefix, design, index):
    end = (1200, 1200, 1500, 1700, 5000, 1500)[index]
    anchor = prefix[-1]
    continuation = [dict(anchor)]
    for row in design:
        md = row['md']
        if not 100 < md <= end:
            continue
        inc, azi = row['inclination'], row['azimuth']
        if index in (0, 1):
            inc += (-1 if index == 0 else 1) * 10 * min(1, max(0, (md-300)/200))
        elif index == 2:
            azi += 44 * min(1, max(0, (md-600)/600))
        elif index == 3:
            inc += (12 * min(1,max(0,(md-500)/200)) if md<=1200 else 12-(12-.75)*min(1,(md-1200)/200))
        elif index == 4:
            inc += (7 * min(1,max(0,(md-2200)/200)) if md<=4100 else 7-(7-.8)*min(1,(md-4100)/200))
        continuation.append(dict(md=md, inclination=inc, azimuth=azi))
    reduced = compute_minimum_curvature(continuation, tuple(anchor[k] for k in ('north', 'east', 'tvd')))
    # Original coordinates and angles, including their full saved precision, are frozen.
    rows = list(prefix) + [r.to_dict() for r in reduced[1:]]
    assert rows[:101] == prefix and rows[-1]['md'] == end
    return rows


def obstacle(prediction):
    point = prediction['predicted_stations'][-2]
    azi = (point['azimuth'] + 90) % 360
    vertical_end = point['tvd'] + 1 - 1200/math.pi
    build_end = vertical_end + 600
    crossing_md = build_end + 100
    depths = sorted({0., vertical_end, build_end, crossing_md, crossing_md+100,
                     *map(float, range(10, math.floor(crossing_md+100), 10))})
    stations = [dict(md=md, inclination=min(90,max(0,(md-vertical_end)*.15)), azimuth=azi) for md in depths]
    local = [r.to_dict() for r in compute_minimum_curvature(stations)]
    crossing = next(r for r in local if r['md']==crossing_md)
    offset = {k:point[k]-crossing[k] for k in ('north','east')}
    rows = [{**r, **{k:r[k]+v for k,v in offset.items()}} for r in local]
    return dict(well_id=990001, survey_version_id=990001, canonical_coordinates=True, stations=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/scenario-f-six-20261205')
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT):
        raise ValueError('输出必须位于 realtime-drilling-engineering-system')
    args.output.mkdir(parents=True, exist_ok=True)
    metadata, prefix, original, hashes = source_data(args.source)
    horizontal = extension(original, prefix[-1]['azimuth'])
    runtime = Runtime(state_root=args.output/'.isolated-model-state')
    snapshot=json.loads((args.output/'判断配置快照.json').read_text())
    trajectory=snapshot['prediction'].get('trajectoryAssessment') or {}
    windows = dict(zero_length_m=snapshot['prediction'].get('sensorOffsetM',10), rod_length_m=trajectory.get('rodLengthM',9), control_rods=trajectory.get('controlRods',1), trend_rods=trajectory.get('trendRods',3))
    planes={key:{'enabled':v['enabled'],'threshold_m':v['thresholdM']} for key,v in snapshot['planning_deviation']['planes'].items()}
    cases = []
    for index, name in enumerate(NAMES):
        design = horizontal if index == 4 else original
        rows = actual(prefix, design, index)
        prediction = runtime.infer(dict(stations=rows, design_stations=design,
            prediction_windows=windows, sensor_offset_m=10, auto_incremental_training=False))
        context = dict(last_measured_md=rows[-1]['md'], last_measured_station=rows[-1],
            windows=windows, planes=planes,
            design_stations=design, predicted_stations=prediction['predicted_stations'])
        obstacles = [obstacle(prediction)] if index == 5 else []
        payload = dict(**{'start_'+k: rows[-1][k] for k in KEYS}, target={k:design[-1][k] for k in ('north','east','tvd')},
            native_options=dict(trajectory_mode='straight-arc', n_segments=5, prediction_assessment=context),
            history=dict(canonical_coordinates=True, stations=rows), obstacles=obstacles)
        assessment = recognize(PlanningInput.model_validate(payload))
        assert assessment['scene'] == ('COLLISION' if index == 5 else 'DEVIATION'), (name, assessment['scene'], assessment['planes'])
        component = assessment['normal_inclination_component_m']
        lateral = assessment['lateral_component_m']
        if index == 0: assert component < -5
        if index == 1: assert component > 5
        if index == 2: assert abs(lateral) > 5 and abs(lateral) > abs(component)*3
        if index in (3,4): assert abs(rows[-1]['inclination']-design[next(i for i,r in enumerate(design) if r['md']==rows[-1]['md'])]['inclination']) <= 1
        if index == 4: assert 89 <= rows[-1]['inclination'] <= 91
        if index == 5: assert assessment['collision_risk'] and assessment['nearest_channel_distance_m'] < 5
        case_dir = args.output/name
        case_dir.mkdir(exist_ok=True)
        dump(case_dir/'实测数据.json', rows)
        dump(case_dir/'模型预测.json', prediction)
        dump(case_dir/'场景判断输入.json', payload)
        dump(case_dir/'场景判断结果.json', assessment)
        if obstacles: dump(case_dir/'障碍邻井.json', obstacles[0])
        cases.append(dict(name=name, end_md=rows[-1]['md'], inclination=rows[-1]['inclination'], azimuth=rows[-1]['azimuth'],
            scene=assessment['scene'], normal_m=assessment['planes']['normal']['value_m'],
            inclination_component_m=component, lateral_component_m=lateral,
            nearest_centerline_m=assessment['nearest_channel_distance_m'],
            model_version=prediction['model_version'], model_elapsed_ms=prediction['elapsed_ms'],
            design='水平段测试设计' if index==4 else '原始设计', stations=len(rows)))
    dump(args.output/'原始100m实测点.json', prefix)
    dump(args.output/'原始设计轨迹.json', original)
    dump(args.output/'水平段测试设计.json', horizontal)
    dump(args.output/'基本信息.json', metadata)
    dump(args.output/'核验汇总.json', dict(source_sha256=hashes, prefix_stations=101, config_version=snapshot['config_version'], planes=planes, windows=windows, cases=cases))
    print(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
