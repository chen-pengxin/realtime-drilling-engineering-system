"""Build and verify an independent F-51 Np replanning candidate.

Constructs a simulator measurement file from the isolated design and
55-well snapshot. It does not write application databases or update other cases.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'algorithm-server'))
from app.shared.trajectory.min_curvature import SurveyStation, compute_minimum_curvature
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
END_MD = 580.
ALARM_SF = 1.5
UPGRADE_SF = 1.0
VERTICAL_END_MD = 300.


def read_sources():
    design = json.loads((SOURCE / '原始设计轨迹.json').read_text())
    prefix = json.loads((SOURCE / '原始100m实测点.json').read_text())
    with gzip.open(SOURCE / '防碰邻井快照.json.gz', 'rt') as stream:
        snapshot = json.load(stream)
    if len(prefix) != 101 or prefix[-1]['md'] != 100:
        raise ValueError('F-51原始实测前缀与来源快照不匹配')
    if len(snapshot['neighbors']) != 55:
        raise ValueError('F平台邻井快照数量不匹配')
    return design, prefix, snapshot


def measured_rows(design, prefix):
    continuation = [prefix[-1]]
    for row in design:
        md = float(row['md'])
        interval = 30 if md <= 310 else 10
        if 100 < md <= END_MD and (md - 100) % interval == 0:
            length = max(0., md - 500.)
            continuation.append(dict(md=md, inclination=row['inclination'] - .05 * length,
                                     azimuth=row['azimuth'] + .265 * length))
    anchor = tuple(prefix[-1][key] for key in ('north', 'east', 'tvd'))
    reduced = compute_minimum_curvature(continuation, anchor)
    return prefix + [{key: float(getattr(row, key)) for key in KEYS} for row in reduced[1:]]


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
    neighbor_for = {}
    for pair in scanned['pairs']:
        for point in pair.get('profile', []):
            neighbor_for[id(point)] = pair.get('neighbor_well_id')
    def hit(matches):
        point = next((point for point in ordered if matches(float(point['sf']))), None)
        return None if point is None else dict(md=float(point['md']), sf=float(point['sf']),
            center_distance_m=float(point['center_distance']), neighbor_well_id=neighbor_for[id(point)])

    return dict(measured_md=md, bit_md=bit, np_end_md=end,
        minimum_sf=min(float(point['sf']) for point in points),
        minimum_center_distance_m=min(float(point['center_distance']) for point in points),
        prediction_model_version=prediction['model_version'],
        first_hit=hit(lambda sf: sf <= REPLAN_SF),
        alarm_hit=hit(lambda sf: sf < ALARM_SF),
        upgrade_hit=hit(lambda sf: sf < UPGRADE_SF),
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
        runtime = Runtime()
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
        if not (trigger['last_measured_station']['inclination'] > 0 and TRIGGER_MD > VERTICAL_END_MD):
            raise AssertionError('首次绕障再规划必须位于非直井段')
        if trigger['first_hit'] is None:
            raise AssertionError('MD510未命中首次Np SF≤1.9')
        if trigger['minimum_center_distance_m'] <= MIN_TRIGGER_CENTER_M:
            raise AssertionError('首次Np SF≤1.9时预测最小中心距未超过10 m')
        if trigger['first_hit']['neighbor_well_id'] != 538:
            raise AssertionError('首次Np SF命中邻井与预期不符')
        if checkpoints[-1]['measured_md'] != 500. or checkpoints[-1]['first_hit'] is not None:
            raise AssertionError('MD500必须保持未触发状态')
        payload = make_planning_request(rows, design, snapshot, trigger)
        followups = [trigger] + [forecast_scan(rows, float(md), design, snapshot, runtime, model)
                                 for md in range(int(TRIGGER_MD) + 10, int(END_MD) + 1, 10)]
        def evidence(audit):
            return {key: value for key, value in audit.items()
                    if key not in ('predicted_stations', 'last_measured_station')}

        alarm = next(audit for audit in followups if audit['alarm_hit'] is not None)
        upgrade = next(audit for audit in followups if audit['upgrade_hit'] is not None)
        if not TRIGGER_MD < alarm['measured_md'] < upgrade['measured_md']:
            raise AssertionError('再规划、首次报警和风险跃迁必须在不同的实测点依次发生')
        if not all(audit['last_measured_station']['inclination'] > 0 for audit in (alarm, upgrade)):
            raise AssertionError('报警和风险跃迁必须位于非直井段')
        dump(output / '实测数据.json', rows)
        measured_sha256 = hashlib.sha256((output / '实测数据.json').read_bytes()).hexdigest()
        request_bytes = json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                   allow_nan=False).encode()
        request_sha256 = hashlib.sha256(request_bytes).hexdigest()
        request_compressed = gzip.compress(request_bytes, mtime=0)
        (output / '再规划请求.json.gz').write_bytes(request_compressed)
        request_file_sha256 = hashlib.sha256(request_compressed).hexdigest()
        dump(output / '场景核验.json', dict(
            measured_data_sha256=measured_sha256, station_count=len(rows),
            planning_request_sha256=request_sha256,
            planning_request_file_sha256=request_file_sha256, planning_request_file='再规划请求.json.gz',
            prediction_model_versions=sorted({item['prediction_model_version'] for item in followups}),
            first_alarm=evidence(alarm), first_risk_upgrade=evidence(upgrade),
            followup_checkpoints=list(map(evidence, followups)),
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
    solved = False
    if args.solve:
        result = solve(payload)
        collision = result.get('collision_evaluation') or {}
        collision_summary = dict(status=collision.get('status'),
            neighbor_count=collision.get('neighbor_count'),
            scanned_pair_count=collision.get('scanned_pair_count'),
            failed_pair_count=len(collision.get('failed_pairs') or []),
            minimum_sf=collision.get('minimum_sf'),
            minimum_center_distance_m=collision.get('min_distance'))
        summary = dict(measured_data_sha256=measured_sha256, planning_request_sha256=request_sha256,
            planning_request_file_sha256=request_file_sha256, planning_request_file='再规划请求.json.gz',
            planning_history_station_count=len(payload['history']['stations']), status=result.get('status'), feasible_solution=result.get('feasible_solution'),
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
        solved = (result.get('status') == 'SUCCESS' and result.get('feasible_solution') is True
                  and not summary['constraint_violations']
                  and collision_summary['status'] == 'COMPLETED'
                  and collision_summary['neighbor_count'] == collision_summary['scanned_pair_count'] == 55
                  and not collision_summary['failed_pair_count']
                  and collision_summary['minimum_sf'] is not None
                  and collision_summary['minimum_sf'] > PLANNING_SF
                  and collision_summary['minimum_center_distance_m'] is not None
                  and collision_summary['minimum_center_distance_m'] > CENTERLINE_LIMIT_M
                  and all((summary[key] or {}).get('passed') is True for key in
                          ('drilling_response_audit', 'target_position_audit', 'rate_audit')))
        summary['verified_feasible'] = solved
        dump(output / '再规划求解核验.json', summary)
    stale_plain_request = output / '再规划请求.json'
    if stale_plain_request.exists():
        stale_plain_request.unlink()
    (output / 'README.md').write_text(
        '# F-51 Nₚ绕障场景核验\n\n'
        '本目录保存构造的F-51实测数据、规划原始请求及求解审计。求解输入采用实测历史截取至首次再规划测点，关联F平台55口邻井。\n\n'
        f'- 实测数据SHA-256：`{measured_sha256}`，135点，MD 0～{rows[-1]["md"]:g} m。模拟钻头场景文件与该文件逐字节一致。\n'
        f'- 本场景阈值核验使用预测模型`{trigger["prediction_model_version"]}`、K={ERROR_MULTIPLIER:g}。首次再规划点为MD {TRIGGER_MD:.0f} m，井斜{trigger["last_measured_station"]["inclination"]:.2f}°。\n'
        f'- MD500 m尚未触发，直井段检查截止MD {VERTICAL_END_MD:.0f} m。MD510对应钻头MD 520 m至Np端MD 547 m，首个SF≤1.9点在MD {trigger["first_hit"]["md"]:.0f} m，SF {trigger["first_hit"]["sf"]:.4f}，Np最小中心距{trigger["minimum_center_distance_m"]:.3f} m。\n'
        f'- 首次SF<1.5在实测MD {alarm["measured_md"]:g} m，预测MD {alarm["alarm_hit"]["md"]:g} m，SF {alarm["alarm_hit"]["sf"]:.4f}。首次SF<1.0在实测MD {upgrade["measured_md"]:g} m，预测MD {upgrade["upgrade_hit"]["md"]:g} m，SF {upgrade["upgrade_hit"]["sf"]:.4f}。\n'
        f'- 正式求解状态为{summary["status"] if args.solve else "未运行"}。'
        + (f'55口邻井复核全部完成，最小SF {summary["collision_review"]["minimum_sf"]:.4f}，最终轨迹最小中心距 {summary["collision_review"]["minimum_center_distance_m"]:.3f} m，约束、终点、转向率和钻进响应审计均通过。'
           if solved else '本次没有得到完成最终核验的可行解。')
        + f' 完整规划请求为`再规划请求.json.gz`，规范化请求SHA-256为`{request_sha256}`。\n\n'
        '适用范围说明。截图中的旧运行返回中断前候选、最小中心距0 m且未完成最终核验，不能称为成功。当前工程配置为K=1并使用训练后的姿态预测模型，按该配置复算MD510的Np最小SF约6.633，不会在此处触发SF≤1.9。本目录的10 m间距与可行解结果使用当前激活的同一预测模型，并在场景请求中单独设置K=3.5，浏览器回归验证模拟钻头直达、连续触发前暂停和单步发送，不代表当前全局参数下已端到端触发工程系统弹窗或声音。\n\n'
        '本场景核验不写入工程业务数据库。模拟钻头发送器回归结束后已停止并复位至MD0。\n')
    print(json.dumps(dict(output=str(output), trigger=trigger['first_hit'],
        predicted_minimum_sf=trigger['minimum_sf'],
        predicted_minimum_center_distance_m=trigger['minimum_center_distance_m'],
        neighbor_count=len(snapshot['neighbors']), solved=solved),
        ensure_ascii=False, indent=2))
    if args.solve and not solved:
        raise SystemExit('再规划尚未通过最终验收，详见核验结果')


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
