"""Retain numerical candidates and explain failed engineering constraints.

These diagnostics never relax constraints or promote an unverified candidate.
The native initializer discards failed starts, so retain its checked candidates
in the application adapter without changing the initializer or optimizer.
"""
import math
import time
from contextlib import contextmanager
from contextvars import ContextVar

import numpy as np

_candidate_sink = ContextVar('planning_candidate_sink', default=None)


@contextmanager
def candidate_reporting(sink):
    token = _candidate_sink.set(sink)
    try:
        yield
    finally:
        _candidate_sink.reset(token)


def candidate_snapshot(problem, z, check):
    """Geometry checkpoint, explicitly pending the complete final audit."""
    from wellpath.planning.geometry_problem import samples
    data = samples(problem, z, float(problem.cfg.get('output_sample_step_m', 1.)))
    base_md = float(problem._diagnostic_start_md)
    trajectory = [dict(segment=int(r[0]), md=float(r[2]+base_md), north=float(r[3]),
                       east=float(r[4]), tvd=float(r[5]), inclination=float(r[6]),
                       azimuth=float(r[7]), toolface=float(r[8]), dogleg_deg_per_30m=float(r[9])) for r in data]
    trajectory = [row for i, row in enumerate(trajectory) if i == 0 or row['md'] > trajectory[i-1]['md']+1e-7]
    controls = problem.unpack(z)
    segments = []
    md = base_md
    for i, (dls, tf, length) in enumerate(controls):
        segments.append(dict(segment=i+1, segment_no=i+1, type='直线' if problem.segment_types[i]=='straight' else '圆弧',
                             start_md=md, end_md=md+float(length), length=float(length), length_m=float(length),
                             segment_length=float(length), dogleg=float(dls), start_toolface_deg=float(tf),
                             constraint_status='UNVERIFIED'))
        md += float(length)
    details = constraint_details(problem, z, check)
    result = dict(status='TIMEOUT', feasible_solution=False, solver_converged=False,
                stop_reason='MAX_WAIT_SECONDS', time_limit_reached=True, verification_complete=False,
                trajectory=trajectory, segments=segments, total_length=float(controls[:, 2].sum()),
                target_error=check.get('position_error_m'), terminal_error=check.get('position_error_m'),
                iterations=None, collision_evaluation=None,
                constraint_violations=detail_messages(details)+['达到最长等待时间；返回已计算的候选，最终约束及防碰核验未完成'],
                solver_metadata=dict(engine='wellpath', configuration=problem.cfg,
                                     report=dict(status='max_wait_seconds', candidate_source='INTERRUPTED_CHECKPOINT'),
                                     constraint_audit={**check, 'feasible': False, 'verification_complete': False},
                                     constraint_details=details, minimum_sf=check.get('minimum_sf'),
                                     minimum_centerline_distance_m=check.get('minimum_centerline_distance_m')))
    if hasattr(problem,'_circle_target') and trajectory:
        from .target_regions import circle_audit
        result['target_position_audit']=circle_audit(trajectory[-1],problem._circle_target,problem._circle_tolerance)
        result['target_error']=result['target_position_audit']['intersection_distance_m']
        result['terminal_error']=result['target_position_audit']['terminal_distance_m']
    return result


def candidate_rank(result):
    audit = result.get('solver_metadata', {}).get('constraint_audit') or {}
    violation = audit.get('minimum_scaled_constraint')
    def finite(value, default=math.inf):
        try:
            value = float(value)
            return value if math.isfinite(value) else default
        except (ValueError, TypeError):
            return default
    return (max(0., -finite(violation, -math.inf)),
            finite(result.get('target_error')), finite(result.get('total_length')))


@contextmanager
def retain_candidates(problem, retained=None):
    """Observe terminal checks, keeping the least violating finite candidate."""
    original = problem.check
    retained = retained if retained is not None else {'controls': None, 'rank': (math.inf, math.inf), 'count': 0, 'emitted_at': -math.inf}
    def check(z, *args, **kwargs):
        result = original(z, *args, **kwargs)
        controls = np.asarray(z, dtype=float)
        if np.isfinite(controls).all():
            retained['count'] += 1
            rank = candidate_rank({'solver_metadata': {'constraint_audit': result},
                                   'target_error': result.get('position_error_m')})
            if retained['controls'] is None or rank <= retained['rank']:
                retained.update(controls=controls.copy(), rank=rank)
                sink = _candidate_sink.get()
                if sink is not None and time.monotonic()-retained['emitted_at'] >= 1.:
                    sink(candidate_snapshot(problem, controls, result))
                    retained['emitted_at'] = time.monotonic()
        return result
    problem.check = check
    try:
        yield retained
    finally:
        problem.check = original


def constraint_details(problem, z, check):
    """Report actual values and limits from the same problem used to solve."""
    e = problem.evaluate(z)
    rows = []
    def add(code, label, actual, limit, unit='', passed=None, relation='≤'):
        actual, limit = float(actual), float(limit)
        if not (math.isfinite(actual) and math.isfinite(limit)):
            return
        if passed is None:
            passed = actual <= limit + 1e-6
        rows.append(dict(code=code, constraint=label, actual=actual, limit=limit,
                         relation=relation, unit=unit, passed=bool(passed)))
    error = np.asarray(e['position_error'])
    if hasattr(problem,'_circle_target'):
        hit=e['target_intersection'];valid=hit['status']=='INTERSECTION'
        add('TARGET_PLANE_INTERSECTION','有效入靶点',int(valid),1,'个',valid,'≥')
        if valid:add('TARGET_INTERSECTION_DISTANCE','入靶点与靶点距离',hit['distance_m'],problem._circle_tolerance,'m',hit['distance_m']<problem._circle_tolerance,'<')
        distance=float(np.linalg.norm(e['terminal_position_error']))
        add('TARGET_DISTANCE','轨迹终点与靶点距离',distance,problem._circle_tolerance,'m',distance<problem._circle_tolerance,'<')
    elif problem.position_mode == 'sphere':
        add('TARGET_DISTANCE', '靶心距离', np.linalg.norm(error), problem.position_tol, 'm')
    else:
        for axis, actual, limit in zip(('北', '东', '垂深'), error, np.broadcast_to(problem.position_tol, (3,))):
            add('TARGET_'+axis, axis+'坐标闭合差绝对值', abs(actual), limit, 'm')
    for label, actual, limit in zip(('终点井斜误差', '终点方位误差'), e['angle_errors'], problem.angle_tol):
        add(label, label, abs(actual), limit, '°')
    physical = e['physical']
    add('DLS', '最大狗腿度', np.max(physical[:, 0]), problem.max_dls, '°/30m')
    add('SEGMENT_BEND', '最大单段转角', np.max(physical[:, 0]*physical[:, 2]/30), np.rad2deg(problem.theta_max), '°')
    minimum, maximum = np.min(e['inclination_extrema_deg'][:, 0]), np.max(e['inclination_extrema_deg'][:, 1])
    add('MIN_INCLINATION', '最小井斜角', minimum, np.rad2deg(problem.amin), '°', minimum >= np.rad2deg(problem.amin)-1e-6, '≥')
    add('MAX_INCLINATION', '最大井斜角', maximum, np.rad2deg(problem.amax), '°')
    bound_violation = max(0., -float(np.min(z)), float(np.max(z))-1.)
    add('VARIABLE_BOUNDS', '分段变量越界量（归一化）', bound_violation, 0., passed=bound_violation <= 1e-8)
    for key, threshold_key, code, label, unit in (
        ('minimum_sf', 'sf_threshold', 'SF', '最小分离系数', ''),
        ('minimum_centerline_distance_m', 'centerline_minimum_m', 'CENTER_DISTANCE', '最小中心距', 'm')):
        actual, threshold = check.get(key), check.get(threshold_key)
        if actual is not None and threshold is not None:
            add(code, label, actual, threshold, unit, float(actual) > float(threshold), '>')
    # This covers installed circle/rotated-box, rate and target-plane constraints
    # that are appended to the engine's normalized constraint vector.
    minimum_g = float(np.min(e['g']))
    add('SCALED_CONSTRAINT', '最小归一化约束余量', minimum_g, 0., passed=minimum_g >= -1e-6, relation='≥')
    return rows


def detail_messages(rows):
    return [f"{row['constraint']}不满足（实际 {row['actual']:.6g} {row['unit']}，要求 {row['relation']} {row['limit']:.6g} {row['unit']}）"
            for row in rows if not row['passed']]


def finish_diagnostics(result):
    """Public diagnostics shared by current results, history and solver races."""
    metadata = result.get('solver_metadata') or {}
    report = metadata.get('report') or {}
    runs = report.get('runs') or []
    initialization = metadata.get('initialization') or {}
    messages = list(dict.fromkeys(result.get('constraint_violations') or []))
    if not result.get('feasible_solution'):
        if result.get('solver_converged'):
            result['solver_converged'] = False
            result['stop_reason'] = 'FINAL_CONSTRAINT_REVIEW_FAILED'
        if initialization.get('status') in {'search_failed_not_proof_of_infeasibility', 'initial_search_failed_not_proof_of_infeasibility', 'failed'} or str(report.get('status', '')).lower() in {'no_feasible_initial_point', 'no_initial_point'}:
            attempts = len(initialization.get('attempts') or [])
            messages.insert(0, f'可行初值搜索未通过约束核验（已完成 {attempts} 次尝试）；这不构成问题无解的证明')
        if not result.get('trajectory'):
            messages.append('未生成可返回的候选轨迹，轨迹指标未计算')
        elif not messages:
            messages.append('候选轨迹未通过最终约束核验')
    result['constraint_violations'] = list(dict.fromkeys(messages))
    # A later response audit can reject a numerically accepted candidate.
    for segment in result.get('segments') or []:
        if not result.get('feasible_solution'):
            segment['constraint_status'] = 'FAIL' if result.get('verification_complete', True) else 'UNVERIFIED'
    result['diagnostics'] = {
        'candidate_available': bool(result.get('trajectory')),
        'verification_complete': result.get('verification_complete', bool(result.get('trajectory'))),
        'candidate_source': report.get('candidate_source', 'SOLVER_RESULT' if result.get('trajectory') else 'NONE'),
        'initialization_status': initialization.get('status'),
        'initialization_attempts': len(initialization.get('attempts') or []),
        'solver_status': report.get('status'),
        'solver_messages': list(dict.fromkeys(str(row['message']) for row in runs if row.get('message'))),
        'constraints': metadata.get('constraint_details') or [],
        'failure_reasons': [] if result.get('feasible_solution') else result['constraint_violations'],
    }
    return result
