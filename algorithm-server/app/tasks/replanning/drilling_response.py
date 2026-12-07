"""Co-directional curvature response weighted by drilled length (deg/30 m)."""
from copy import deepcopy
import math

MODEL = 'CO_DIRECTIONAL_LINEAR_LENGTH'
TOLERANCE = 1e-8


def capacities(constraints):
    values = (constraints.sliding_curvature_deg_per_30m,
              constraints.composite_curvature_deg_per_30m)
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError('K滑动和K复合必须为非负有限数，单位为°/30m')
    return tuple(map(float, values))


def configure_bounds(configuration, constraints):
    """Intersect engineering bounds with actuator capacity before initialization."""
    sliding, composite = capacities(constraints)
    low, high = sorted((sliding, composite))
    rows = []
    for index in range(configuration['n_segments']):
        mode = configuration['trajectory_mode']
        straight = mode != 'arc' and ((index % 2 == 0) == (mode == 'straight-arc'))
        overrides = configuration.get('segment_bounds') or []
        row = deepcopy(overrides[index]) if overrides else {}
        bounds = row.get('dls_deg_per_30m', configuration['default_segment_bounds']['dls_deg_per_30m'])
        a, b = (0., 0.) if straight else map(float, bounds)
        a, b = max(a, low), min(b, high)
        if a > b:
            segment = '直线段' if straight else '圆弧段'
            raise ValueError(f'第{index + 1}段{segment}曲率约束与钻进响应范围'
                             f'[{low:g}, {high:g}] °/30m无交集，请调整K滑动、K复合或轨迹段约束')
        row['dls_deg_per_30m'] = [a, b]
        rows.append(row)
    configuration['segment_bounds'] = rows
    # The engine normalizes residuals by a positive global engineering limit.
    # An all-straight layout still fixes every segment's actual curvature at zero.
    if configuration.get('max_dls_deg_per_30m') == 0:
        configuration['max_dls_deg_per_30m'] = constraints.max_dogleg_deg_per_30m
    configuration['drilling_response'] = {
        'model': MODEL, 'sliding_curvature_deg_per_30m': sliding,
        'composite_curvature_deg_per_30m': composite,
        'achievable_curvature_deg_per_30m': [low, high],
    }


def segment_guidance(target_curvature, length, constraints):
    sliding, composite = capacities(constraints)
    target = float(target_curvature)
    length = float(length)
    low, high = sorted((sliding, composite))
    feasible = (math.isfinite(target) and math.isfinite(length) and length >= 0
                and low - TOLERANCE <= target <= high + TOLERANCE)
    equal = sliding == composite
    if not feasible:
        fraction = None
    elif equal:
        # Both modes produce the same response; choose all composite as the
        # deterministic operating convention rather than dividing by zero.
        fraction = 0.
    else:
        fraction = (target - composite) / (sliding - composite)
        if not 0 <= fraction <= 1:
            # Only round an endpoint residual within the curvature tolerance.
            fraction = 0. if abs(target - composite) <= abs(target - sliding) else 1.
    other = None if fraction is None else 1. - fraction
    achieved = None if fraction is None else fraction * sliding + other * composite
    return {
        'slide_ratio': fraction, 'sliding_ratio': fraction, 'composite_ratio': other,
        'sliding_length_m': None if fraction is None else length * fraction,
        'composite_length_m': None if other is None else length * other,
        'sliding_curvature_deg_per_30m': sliding,
        'composite_curvature_deg_per_30m': composite,
        'achieved_curvature_deg_per_30m': achieved,
        'drilling_ratio_status': 'PASS' if feasible else 'OUT_OF_RANGE',
        'drilling_ratio_unique': feasible and not equal,
        'guidance_basis': MODEL,
    }


def audit_result(payload, constraints):
    segments = payload.get('segments') or []
    if not segments:
        return
    failed = []
    for segment in segments:
        segment.update(segment_guidance(segment['dogleg'], segment['length_m'], constraints))
        if segment['drilling_ratio_status'] != 'PASS':
            segment['constraint_status'] = 'FAIL'
            failed.append(f"第{segment['segment']}段目标曲率超出K滑动与K复合的可实现范围")
    sliding, composite = capacities(constraints)
    payload['drilling_response_audit'] = {
        'model': MODEL, 'sliding_curvature_deg_per_30m': sliding,
        'composite_curvature_deg_per_30m': composite, 'passed': not failed,
        'sliding_length_m': None if failed else sum(s['sliding_length_m'] for s in segments),
        'composite_length_m': None if failed else sum(s['composite_length_m'] for s in segments),
    }
    if failed:
        payload.update(status='INFEASIBLE', feasible_solution=False, solver_converged=False,
                       stop_reason='NO_FEASIBLE_SOLUTION', failure_reason='DRILLING_RESPONSE_OUT_OF_RANGE')
        payload.setdefault('constraint_violations', []).extend(failed)
        metadata = payload.get('solver_metadata') or {}
        if isinstance(metadata.get('constraint_audit'), dict):
            metadata['constraint_audit'].update(feasible=False, drilling_response_feasible=False)
