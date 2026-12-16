"""Build and verify an independent F-51 Np replanning candidate.

Uses only the isolated F-51 design and existing 55-well snapshot. It does not
write application databases, modify the source survey, or update other cases.
"""
import argparse
import gzip
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'algorithm-server'))
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.anticollision.evaluation import CollisionThresholds, ErrorModelConfig, scan_network
from app.tasks.prediction.attitude_v1.runtime import Runtime

SOURCE = ROOT / 'outputs/scenario-f-six-20261205'
DEFAULT_OUTPUT = ROOT / 'outputs/f51-np-solvable-20261217'
KEYS = ('md', 'inclination', 'azimuth', 'tvd', 'north', 'east')
WINDOWS = dict(zero_length_m=10., rod_length_m=9., control_rods=1, trend_rods=3)
REPLAN_SF = 1.9
PLANNING_SF = 1.5
CENTERLINE_LIMIT_M = 5.
MIN_TRIGGER_CENTER_M = 10.
ERROR_MULTIPLIER = 3.5
TRIGGER_MD = 510.
VERTICAL_END_MD = 300.


def read_sources():
    design = json.loads((SOURCE / '原始设计轨迹.json').read_text())
    prefix = json.loads((SOURCE / '原始100m实测点.json').read_text())
    with gzip.open(SOURCE / '防碰邻井快照.json.gz', 'rt') as stream:
        snapshot = json.load(stream)
    if len(prefix) != 101 or prefix[-1]['md'] != 100:
        raise ValueError('F-51独立实测前缀与来源快照不匹配')
    if len(snapshot['neighbors']) != 55:
        raise ValueError('F平台邻井快照数量不匹配')
    return design, prefix, snapshot


def measured_rows(design, prefix, end_md=TRIGGER_MD):
    continuation = [prefix[-1]]
    for row in design:
        md = float(row['md'])
        interval = 30 if md <= 310 else 10
        if not 100 < md <= end_md or (md - 100) % interval:
            continue
        length = max(0., md - 500.)
        continuation.append(dict(md=md,
            inclination=row['inclination'] - .05 * length,
            azimuth=row['azimuth'] + .265 * length))
    anchor = tuple(prefix[-1][key] for key in ('north', 'east', 'tvd'))
    reduced = compute_minimum_curvature(continuation, anchor)
    return prefix + [{key: getattr(row, key) for key in KEYS} for row in reduced[1:]]


def station_objects(rows):
    return [SurveyStation(**{key: row[key] for key in KEYS}) for row in rows]


def forecast_scan(rows, md, design, snapshot, runtime, error_model):
    history = [row for row in rows if row['md'] <= md + 1e-8]
    if not history or abs(history[-1]['md'] - md) > 1e-8:
        raise ValueError(f'实测数据未覆盖MD {md:g} m')
    last = history[-1]
    prediction = runtime.infer(dict(stations=history, design_stations=design,
        prediction_windows=WINDOWS, sensor_offset_m=WINDOWS['zero_length_m'],
        auto_incremental_training=False))
    bit = md + WINDOWS['zero_length_m']
    end = bit + WINDOWS['trend_rods'] * WINDOWS['rod_length_m']
    offsets = snapshot['neighbors']
    neighbors = [(item['well_id'], item['survey_version_id'], station_objects(item['stations']))
        for item in offsets]
    thresholds = CollisionThresholds(**snapshot['thresholds'])
    scanned = scan_network(station_objects(history + prediction['predicted_stations']),
        neighbors, step=1., error_model=error_model, thresholds=thresholds,
        reference_uncertainty=snapshot['reference']['uncertainty'],
        neighbor_uncertainties=[item['uncertainty'] for item in offsets],
        reference_topology=snapshot['reference']['branch_topology'],
        neighbor_topologies=[item['branch_topology'] for item in offsets],
        screening=snapshot['screening'], evaluation_from_md=md)
    if scanned.get('status') != 'COMPLETED' or scanned.get('failed_pairs'):
        raise ValueError(f'MD {md:g} m 的55口邻井预测未完整完成')
    points = [point for pair in scanned['pairs'] for point in pair.get('profile', [])
        if bit - 1e-7 <= float(point.get('md', -1)) <= end + 1e-7]
    if not points:
        raise ValueError(f'MD {md:g} m 的Np段没有可复核测点')
    ordered = sorted(points, key=lambda point: (float(point['md']), float(point['sf'])))
    first = next((point for point in ordered if float(point['sf']) <= REPLAN_SF), None)
    neighbor_for = {}
    for pair in scanned['pairs']:
        for point in pair.get('profile', []):
            neighbor_for[id(point)] = pair.get('neighbor_well_id')
    return dict(measured_md=md, bit_md=bit, np_end_md=end,
        minimum_sf=min(float(point['sf']) for point in points),
        minimum_center_distance_m=min(float(point['center_distance']) for point in points),
        first_hit=None if first is None else dict(md=float(first['md']), sf=float(first['sf']),
            center_distance_m=float(first['center_distance']),
            neighbor_well_id=neighbor_for.get(id(first))),
        predicted_stations=prediction['predicted_stations'],
        last_measured_station=last)


def make_planning_request(rows, design, snapshot, trigger):
    payload = json.loads((SOURCE / '06-绕障' / '场景判断输入.json').read_text())
    payload.pop('field_id', None)
    history = [row for row in rows if row['md'] <= trigger['measured_md'] + 1e-8]
    last = history[-1]
    payload.update(start_md=trigger['measured_md'],
        **{'start_' + key: last[key] for key in KEYS if key != 'md'},
        history={**payload['history'], 'stations': history},
        obstacles=snapshot['neighbors'],
        execution_timeout_seconds=120)
    payload['error_model']['k'] = ERROR_MULTIPLIER
    options = payload['native_options']
    options['prediction_assessment'] = dict(last_measured_md=trigger['measured_md'],
        last_measured_station=last, windows=WINDOWS,
        planes={key: dict(enabled=True, threshold_m=20.)
            for key in ('normal', 'horizontal', 'vertical')},
        design_stations=design,
        predicted_stations=trigger['predicted_stations'])
    options['trigger_scene_audit'] = dict(scene='COLLISION', requires_adjustment=True,
        assessment_basis='NP_FIRST_SF_THRESHOLD', selection='TRIGGER')
    options['known_collision_risk'] = True
    options['solver']['max_seconds_per_run'] = 100
    options['scenario_profiles']['COLLISION']['compositeCurvatureDegPer30m'] = .2
    payload['target'] = {**payload['target'],
        **{key: design[-1][key] for key in ('north', 'east', 'tvd')}}
    return payload


def solve(payload):
    token_file = ROOT / '.local-runtime' / 'service-token'
    if token_file.exists():
        os.environ['DRILLING_SERVICE_TOKEN'] = token_file.read_text().strip()
    os.environ.setdefault('DRILLING_COLLISION_URL', 'http://127.0.0.1:8000')
    from app.schemas import PlanningInput
    from app.tasks.replanning.execution import execute_planning
    return execute_planning(PlanningInput.model_validate(payload))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--solve', action='store_true', help='run the official multi-solver and final collision review')
    parser.add_argument('--replace', action='store_true', help='refresh files previously generated in the output directory')
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT):
        raise ValueError('输出目录必须位于 realtime-drilling-engineering-system')
    if output.exists() and any(output.iterdir()) and not args.replace:
        raise FileExistsError(f'输出目录非空，拒绝覆盖：{output}')
    output.mkdir(parents=True, exist_ok=True)
    design, prefix, snapshot = read_sources()
    rows = measured_rows(design, prefix)
    model = ErrorModelConfig(**{**snapshot['error_model'],
        'distance_method': 'all', 'k': ERROR_MULTIPLIER})
    with tempfile.TemporaryDirectory(prefix='f51-safe-np-') as scratch:
        os.environ['DRILLING_SCAN_CACHE'] = str(Path(scratch) / 'scan.sqlite3')
        runtime = Runtime(state_root=Path(scratch) / 'model')
        checkpoints = []
        for md in (100., 130., 160., 190., 220., 250., 280., 310.,
                   *map(float, range(320, 501, 10))):
            audit = forecast_scan(rows, md, design, snapshot, runtime, model)
            if md < TRIGGER_MD and audit['first_hit'] is not None:
                raise AssertionError(f'绕障再规划在预期MD之前触发：{md:g} m, {audit["first_hit"]}')
            if md <= VERTICAL_END_MD and audit['first_hit'] is not None:
                raise AssertionError(f'直井段触发了Np绕障再规划：{md:g} m')
            checkpoints.append({key: value for key, value in audit.items()
                if key not in ('predicted_stations', 'last_measured_station')})
        trigger = forecast_scan(rows, TRIGGER_MD, design, snapshot, runtime, model)
        if trigger['first_hit'] is None:
            raise AssertionError('MD510未命中首次Np SF≤1.9')
        if trigger['minimum_center_distance_m'] <= MIN_TRIGGER_CENTER_M:
            raise AssertionError('首次Np SF≤1.9时预测最小中心距未超过10 m')
        if trigger['first_hit']['neighbor_well_id'] != 538:
            raise AssertionError('首次Np SF命中邻井与预期不符')
        if checkpoints[-1]['measured_md'] != 500. or checkpoints[-1]['first_hit'] is not None:
            raise AssertionError('MD500必须保持未触发状态')
        payload = make_planning_request(rows, design, snapshot, trigger)
        dump(output / '实测数据.json', rows)
        dump(output / '场景核验.json', dict(
            scenario='F51_NP_REPLANNING_WITH_CLEARANCE',
            thresholds=dict(replanning_np_sf_lte=REPLAN_SF, planning_minimum_sf=PLANNING_SF,
                planning_minimum_center_distance_m=CENTERLINE_LIMIT_M,
                trigger_minimum_center_distance_gt_m=MIN_TRIGGER_CENTER_M),
            windows=WINDOWS, error_model_multiplier=ERROR_MULTIPLIER,
            drilling_response_curvatures=dict(sliding_deg_per_30m=10., composite_deg_per_30m=.2),
            neighbor_count=len(snapshot['neighbors']), vertical_end_md=VERTICAL_END_MD,
            trigger_inclination_deg=trigger['last_measured_station']['inclination'],
            first_trigger={key: value for key, value in trigger.items()
                if key not in ('predicted_stations', 'last_measured_station')},
            prior_checkpoint=checkpoints[-1], checkpoints=checkpoints,
            database_writes=False, source_snapshot='outputs/scenario-f-six-20261205'))
    if args.solve:
        result = solve(payload)
        collision = result.get('collision_evaluation') or {}
        collision_summary = dict(status=collision.get('status'),
            neighbor_count=collision.get('neighbor_count'),
            scanned_pair_count=collision.get('scanned_pair_count'),
            failed_pair_count=len(collision.get('failed_pairs') or []),
            minimum_sf=collision.get('minimum_sf'),
            minimum_center_distance_m=collision.get('min_distance'))
        summary = dict(status=result.get('status'), feasible_solution=result.get('feasible_solution'),
            solver=result.get('solver'), selected_solver=result.get('selected_solver'),
            solver_converged=result.get('solver_converged'), stop_reason=result.get('stop_reason'),
            elapsed_seconds=(result.get('execution') or {}).get('elapsed_seconds'),
            terminal_error=result.get('terminal_error'),
            collision_review=collision_summary,
            constraint_violations=result.get('constraint_violations'),
            drilling_response_audit=result.get('drilling_response_audit'),
            target_position_audit=result.get('target_position_audit'),
            rate_audit=result.get('rate_audit'),
            segments=result.get('segments'))
        dump(output / '再规划求解核验.json', summary)
        if result.get('status') != 'SUCCESS' or not result.get('feasible_solution'):
            raise AssertionError('官方再规划没有返回已核验的可行方案')
        if collision_summary['status'] != 'COMPLETED' or collision_summary['neighbor_count'] != 55 or collision_summary['failed_pair_count']:
            raise AssertionError('55口邻井正式防碰复核未全部完成')
        if not (summary['drilling_response_audit'] or {}).get('passed'):
            raise AssertionError('再规划结果未通过钻进响应审计')
        if collision_summary['minimum_sf'] <= PLANNING_SF:
            raise AssertionError('再规划结果的最小SF未满足规划下限')
        if collision_summary['minimum_center_distance_m'] <= CENTERLINE_LIMIT_M:
            raise AssertionError('再规划结果的最小中心距未满足规划下限')
    (output / 'README.md').write_text(
        '# F-51 Nₚ再规划可行性场景\n\n'
        '本目录保存独立模拟轨迹及再规划核验，来源为项目内F-51设计、原始0～100 m前缀和F平台55口井快照。\n\n'
        f'- 首次再规划点为MD {TRIGGER_MD:.0f} m。\n'
        f'- 该点实测井斜为 {trigger["last_measured_station"]["inclination"]:.2f}°，直井段核验截止MD {VERTICAL_END_MD:.0f} m。\n'
        f'- Nₚ范围为钻头MD {TRIGGER_MD + WINDOWS["zero_length_m"]:.0f} m至MD {trigger["np_end_md"]:.0f} m。\n'
        f'- 预测首个SF≤{REPLAN_SF:g}点为MD {trigger["first_hit"]["md"]:.0f} m，SF {trigger["first_hit"]["sf"]:.4f}。\n'
        f'- 该Nₚ预测段最小中心距为 {trigger["minimum_center_distance_m"]:.3f} m。\n'
        f'- 安全系数放大系数K为 {ERROR_MULTIPLIER:g}，再规划约束为SF>{PLANNING_SF:g}且中心距>{CENTERLINE_LIMIT_M:g} m。\n'
        '- 再规划场景钻进响应参数为K滑动10°/30m、K复合0.2°/30m。\n'
        '- MD500 m尚未触发，直井段检查点均未触发。\n'
        + ('- 已运行正式求解器并完成55口邻井复核，见`再规划求解核验.json`。\n'
           '- 终点、转向率和钻进响应审计均通过。\n'
           if args.solve else '- 尚未运行正式求解器。\n')
        + '\n不写入井组数据库，不修改原有井史、轨迹、邻井或其他模拟案例。\n')
    print(json.dumps(dict(output=str(output), trigger=trigger['first_hit'],
        predicted_minimum_sf=trigger['minimum_sf'],
        predicted_minimum_center_distance_m=trigger['minimum_center_distance_m'],
        neighbor_count=len(snapshot['neighbors']), solved=args.solve),
        ensure_ascii=False, indent=2))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
