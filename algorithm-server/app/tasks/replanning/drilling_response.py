"""Co-directional curvature response weighted by drilled length (deg/30 m)."""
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


def segment_guidance(target_curvature, length, constraints, *, straight=False):
    sliding, composite = capacities(constraints)
    target = float(target_curvature)
    length = float(length)
    low, high = sorted((sliding, composite))
    feasible = (math.isfinite(target) and math.isfinite(length) and length >= 0
                and (abs(target) <= TOLERANCE if straight else low - TOLERANCE <= target <= high + TOLERANCE))
    equal = sliding == composite
    if not feasible:
        fraction = None
    elif straight or equal:
        # Straight segments use composite drilling; equal-response arcs also
        # use this defined convention without division by zero.
        fraction = 0.
    else:
        fraction = (target - composite) / (sliding - composite)
        if not 0 <= fraction <= 1:
            # Only round an endpoint residual within the curvature tolerance.
            fraction = 0. if abs(target - composite) <= abs(target - sliding) else 1.
    other = None if fraction is None else 1. - fraction
    achieved = None if fraction is None else 0. if straight else fraction * sliding + other * composite
    return {
        'slide_ratio': fraction, 'sliding_ratio': fraction, 'composite_ratio': other,
        'sliding_length_m': None if fraction is None else length * fraction,
        'composite_length_m': None if other is None else length * other,
        'sliding_curvature_deg_per_30m': sliding,
        'composite_curvature_deg_per_30m': composite,
        'achieved_curvature_deg_per_30m': achieved,
        'drilling_ratio_status': 'PASS' if feasible else 'OUT_OF_RANGE',
        'drilling_ratio_unique': feasible and not equal and not straight,
        'guidance_basis': 'STRAIGHT_COMPOSITE' if straight else MODEL,
    }


def audit_result(payload, constraints):
    segments = payload.get('segments') or []
    if not segments:
        return
    failed = []
    for segment in segments:
        segment.update(segment_guidance(segment['dogleg'], segment['length_m'], constraints,
                                        straight=segment.get('type') in ('直线', 'straight')))
        if segment['drilling_ratio_status'] != 'PASS':
            failed.append(segment['segment'])
    sliding, composite = capacities(constraints)
    payload['drilling_response_audit'] = {
        'model': MODEL, 'stage': 'POST_PLANNING',
        'sliding_curvature_deg_per_30m': sliding,
        'composite_curvature_deg_per_30m': composite, 'passed': not failed,
        'out_of_range_segments': failed,
        'sliding_length_m': None if failed else sum(s['sliding_length_m'] for s in segments),
        'composite_length_m': None if failed else sum(s['composite_length_m'] for s in segments),
    }
