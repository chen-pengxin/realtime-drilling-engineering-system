"""Survey based target entry, circular accuracy, and trajectory only hit probability."""
from __future__ import annotations

import logging
import math
import numpy as np
from scipy.stats import norm


def _target_frame(target):
    kind = str(target.get('target_type', target.get('kind', ''))).upper()
    if kind == 'RECTANGLE':
        # Liu (2011), §7, eq. (11).  The two angles describe the
        # target-plane normal: inclination from vertical and azimuth from N.
        alpha = math.radians(float(target.get('target_plane_inclination_deg', 90.0) or 0.0))
        phi = math.radians(float(target.get('target_plane_azimuth_deg',
                                         target.get('axis_azimuth_deg', 0.0)) or 0.0))
        return np.array([
            [math.cos(alpha)*math.cos(phi), math.cos(alpha)*math.sin(phi), -math.sin(alpha)],
            [-math.sin(phi), math.cos(phi), 0.0],
            [math.sin(alpha)*math.cos(phi), math.sin(alpha)*math.sin(phi), math.cos(alpha)],
        ], dtype=float)
    if kind == 'BOX':
        az = math.radians(float(target.get('axis_azimuth_deg', 0.0) or 0.0))
        return np.array([[math.cos(az), math.sin(az), 0.0], [-math.sin(az), math.cos(az), 0.0], [0.0, 0.0, 1.0]], dtype=float)
    dip = math.radians(float(target.get('dip_angle', 0.0) or 0.0))
    az = math.radians(float(target.get('dip_direction', 0.0) or 0.0))
    # Local x/y follow the target plane; local z is its normal. Coordinates use N,E,TVD.
    return np.array([
        [math.cos(dip)*math.cos(az), math.cos(dip)*math.sin(az), math.sin(dip)],
        [-math.sin(az), math.cos(az), 0.0],
        [-math.sin(dip)*math.cos(az), -math.sin(dip)*math.sin(az), math.cos(dip)],
    ], dtype=float)


def _point(row):
    return np.array([row[k] for k in ('north', 'east', 'tvd')], dtype=float)


def _first_entry(stations, target, extension_limit):
    from scipy.optimize import brentq
    from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
    center = _point(target)
    frame = _target_frame(target)
    kind = str(target.get('target_type', target.get('kind', ''))).upper()
    # Rectangles and circles intersect their declared target plane (local z).
    # A BOX is evaluated at its center cross-section; its longitudinal range
    # remains a separate bound in the in-plane entry check.
    normal_axis = 0 if kind == 'BOX' else 2
    def entry(md, xyz, local, inc, azi, index, fraction, **extra):
        return {'md': float(md), 'north': float(xyz[0]), 'east': float(xyz[1]), 'tvd': float(xyz[2]),
                'local_x_m': float(local[0]), 'local_y_m': float(local[1]), 'local_z_m': float(local[2]),
                'inclination': float(inc), 'azimuth': float(azi),
                'segment_index': index, 'fraction': float(fraction), **extra}

    positions = np.asarray([_point(row) for row in stations])
    distances = (positions - center) @ frame[normal_axis]
    epsilon = 8 * np.finfo(float).eps * max(1., float(np.max(np.abs(positions))), float(np.max(np.abs(center))))
    for i in range(1, len(stations)):
        first, last = stations[i-1], stations[i]
        md0, md1 = float(first['md']), float(last['md'])
        z0, z1 = distances[i-1:i+1]
        if abs(z0) <= epsilon or abs(z1) <= epsilon:
            index = i-1 if abs(z0) <= epsilon else i
            row = stations[index]
            return entry(row['md'], positions[index], frame @ (positions[index]-center),
                         row['inclination'], row['azimuth'], i-1, index-(i-1)), frame
        if z0*z1 > 0.0:
            continue

        def at(md):
            xyz, inc, azi = interpolate_minimum_curvature(
                [md0, md1], [first['inclination'], last['inclination']],
                [first['azimuth'], last['azimuth']], positions[i-1:i+1], [md])
            return np.asarray(xyz[0]), inc[0], azi[0]

        hit_md = brentq(lambda md: float(frame[normal_axis] @ (at(md)[0]-center)), md0, md1, xtol=1e-9)
        xyz, inc, azi = at(hit_md)
        return entry(hit_md, xyz, frame @ (xyz-center), inc, azi, i-1, (hit_md-md0)/(md1-md0)), frame

    # For a finished plan, use only a short forward continuation of the
    # terminal tangent. This is an estimated intersection, not a survey point.
    if extension_limit > 0:
        last = stations[-1]
        inc, azi = math.radians(float(last['inclination'])), math.radians(float(last['azimuth']))
        direction = np.array([math.sin(inc)*math.cos(azi), math.sin(inc)*math.sin(azi), math.cos(inc)])
        denominator = float(frame[normal_axis] @ direction)
        distance = -float(distances[-1]) / denominator if abs(denominator) > 1e-12 else math.inf
        if 0.0 <= distance <= extension_limit and math.isfinite(distance):
            xyz = positions[-1] + distance * direction
            return entry(float(last['md'])+distance, xyz, frame @ (xyz-center), last['inclination'],
                         last['azimuth'], len(stations)-2, 1.0, tangent_extension_m=distance), frame
    return None, frame


def _vertical_hit_probability(mean_vertical, variance_vertical, half_height):
    """Paper's one-dimensional normal integral for the target-window thickness."""
    if not math.isfinite(variance_vertical) or variance_vertical < -1e-10:
        raise ValueError('靶点垂向位置方差必须为非负有限值')
    if variance_vertical <= 1e-16:
        return float(abs(mean_vertical) <= half_height)
    sigma = math.sqrt(variance_vertical)
    low, high = (-half_height - mean_vertical) / sigma, (half_height - mean_vertical) / sigma
    return float(norm.sf(low) - norm.sf(high) if low > 0 else norm.cdf(high) - norm.cdf(low))


def _normalized_target(target):
    geometry = target.get('geometry') if isinstance(target.get('geometry'), dict) else {}
    shape = geometry.get('shape', target.get('shape'))
    if isinstance(shape, dict):
        geometry = {**geometry, **shape}
        shape = shape.get('type', shape.get('kind'))
    raw_kind = geometry.get('type') or shape or target.get('target_type') or target.get('kind') or ''
    kind = str(raw_kind).upper()
    if any(token in kind for token in ('RECT', '矩形')):
        kind = 'RECTANGLE'
    elif any(token in kind for token in ('BOX', '盒', '长方体')):
        kind = 'BOX'
    elif any(token in kind for token in ('CIRCLE', '圆')) and '球' not in kind:
        kind = 'CIRCLE'
    elif any(token in kind for token in ('SPHERE', '球')):
        kind = 'SPHERE'
    if kind not in {'CIRCLE', 'SPHERE', 'RECTANGLE', 'BOX'}:
        raise ValueError('靶区类型仅支持圆形靶窗、球形靶体、矩形靶窗或盒体靶')
    return {**target, **geometry, 'target_type': kind}


def evaluate_target(payload):
    stations = payload.get('stations') or []
    if len(stations) < 2:
        raise ValueError('至少需要两个包含空间坐标的设计轨迹测点')
    if any(any(row.get(k) is None for k in ('md','north','east','tvd')) for row in stations):
        raise ValueError('设计轨迹测点缺少测深或N/E/TVD坐标')
    target = _normalized_target(payload.get('target') or {})
    kind = target['target_type']
    evaluation_basis = {
        'CIRCLE': 'TARGET_PLANE_CENTER_DISTANCE',
        'SPHERE': 'TARGET_PLANE_CENTER_DISTANCE',
        'RECTANGLE': 'TARGET_PLANE_COMPONENTS',
        'BOX': 'BOX_CENTER_SECTION_COMPONENTS',
    }.get(kind)
    extension_limit = payload.get('terminal_extension_limit_m', math.inf if kind in ('CIRCLE', 'SPHERE') else 0.0)
    entry, frame = _first_entry(stations, target, extension_limit)
    result = {'status': 'NO_ENTRY', 'target_type': kind, 'evaluation_basis': evaluation_basis, 'entry': entry,
              'circle_accuracy_percent': None, 'target_box_probability': None, 'probability_status': 'NOT_APPLICABLE',
              'probability_scope': 'TRAJECTORY_UNCERTAINTY_ONLY'}
    if entry is None:
        return result
    local = np.array([entry['local_x_m'], entry['local_y_m'], entry['local_z_m']])
    if kind in ('CIRCLE', 'SPHERE'):
        radius = float(target.get('radius_m', target.get('radius', 0)) or 0)
        if radius <= 0:
            raise ValueError('圆形靶半径必须大于0 m')
        je = float(np.linalg.norm(local[:2]))
        result.update(status='EVALUATED', target_center_distance_m=je,
                      circle_radius_m=radius,
                      circle_accuracy_percent=(radius-je)/radius*100.0,
                      entered=je <= radius)
    elif kind == 'RECTANGLE':
        lateral = float(target.get('lateral_tolerance_m',
                                   target.get('width_m', target.get('width', 0))) or 0)
        vertical = float(target.get('vertical_tolerance_m',
                                    target.get('height_m', target.get('height', 0))) or 0)
        if not (math.isfinite(lateral) and math.isfinite(vertical) and lateral > 0 and vertical > 0):
            raise ValueError('矩形靶需要正值的横向和上下允许偏差')
        # In the paper's target frame, x is the high-side in-plane offset and
        # y is the lateral in-plane offset.  Both are evaluated at z=0.
        vertical_offset = float(local[0])
        lateral_offset = float(local[1])
        result.update(
            status='EVALUATED',
            target_lateral_offset_m=lateral_offset,
            target_vertical_offset_m=vertical_offset,
            target_plane_offset_m=float(local[2]),
            target_center_distance_m=float(np.linalg.norm(local[:2])),
            target_lateral_tolerance_m=lateral,
            target_vertical_tolerance_m=vertical,
            entered=bool(abs(lateral_offset) <= lateral and abs(vertical_offset) <= vertical),
        )
    elif kind == 'BOX':
        ext = target.get('half_extents_m')
        if ext is None:
            ext = [target.get('longitudinal_tolerance_m', target.get('tolerance_north', 0.5)),
                   target.get('lateral_tolerance_m', target.get('tolerance_east', 0.5)),
                   target.get('vertical_tolerance_m', target.get('tolerance_tvd', 0.5))]
        ext = np.asarray(ext, dtype=float)
        if ext.shape != (3,) or not np.isfinite(ext).all() or np.any(ext <= 0):
            raise ValueError('盒体靶需要正值的纵向、横向和垂向半尺寸')
        lateral_offset = float(local[1])
        vertical_offset = float(local[2])
        vertical = float(ext[2])
        result.update(status='EVALUATED', target_half_extents_m=ext.tolist(),
                      target_lateral_offset_m=lateral_offset,
                      target_vertical_offset_m=vertical_offset,
                      entered=bool(abs(lateral_offset) <= ext[1] and abs(vertical_offset) <= vertical))
    # The two geometries define different entry planes and offset axes. Only
    # the one-dimensional high-side uncertainty calculation is shared.
    if kind in ('RECTANGLE', 'BOX'):
        result['probability_status'] = 'UNCERTAINTY_UNAVAILABLE'
        covariance = payload.get('entry_covariance_nev_m2')
        profile = payload.get('uncertainty') or {}
        if covariance is None and profile.get('settings'):
            try:
                covariance = _entry_covariance(payload, stations, entry, profile['settings'])
            except (ValueError, TypeError, KeyError, ArithmeticError):
                logging.getLogger(__name__).exception('入靶点轨迹不确定性传播未完成')
        if covariance is not None:
            cov = np.asarray(covariance, dtype=float)
            if cov.shape != (3,3) or not np.isfinite(cov).all():
                raise ValueError('入靶点位置协方差必须为有限3×3矩阵')
            inc, azi = map(math.radians, (entry['inclination'], entry['azimuth']))
            high_side = np.array([math.cos(inc)*math.cos(azi), math.cos(inc)*math.sin(azi), -math.sin(inc)])
            variance = float(high_side @ cov @ high_side)
            result['target_box_probability'] = _vertical_hit_probability(vertical_offset, variance, vertical)
            result['probability_sigma_high_side_m'] = math.sqrt(max(0.0, variance))
            result['probability_status'] = 'CALCULATED'
            result['entry_covariance_nev_m2'] = cov.tolist()
            if profile.get('model_version'):
                result['uncertainty_model_version'] = profile['model_version']
    return result



def _entry_covariance(payload, stations, entry, settings):
    from wellpath.api import calculate_uncertainty
    from wellpath.anticollision.error_models.schema import _model_type
    # Carry the actual prefix to the landing point. For a planned suffix use
    # segment boundaries and the entry station, not extra plotting samples as
    # independent surveys (which would change random error with plot density).
    stop = float(entry['md'])
    history = payload.get('history_stations') or []
    boundaries = payload.get('segment_end_mds')
    rows = [r for r in history if float(r['md']) < float(stations[0]['md']) - 1e-8]
    rows += [r for i, r in enumerate(stations) if float(r['md']) < stop - 1e-8 and (
        i == 0 or boundaries is None or any(abs(float(r['md']) - md) < 1e-6 for md in boundaries))]
    rows.append(entry)
    raw = np.asarray([[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in rows], dtype=float)
    md = raw[:,0] - raw[0,0] if _model_type(settings) in ('iscwsa_rev0','iscwsa','wdw') else raw[:,0]
    uncertainty = calculate_uncertainty(md, raw[:,1], raw[:,2], raw[:,3:], settings)
    matrices = uncertainty.get('covariance_nev_m2')
    return matrices[-1] if matrices is not None else None


def evaluate_planned_target(result, target, history, error_model, reference_profile):
    stations = result.get('trajectory') or []
    if not target or len(stations) < 2 or result.get('status') == 'FAILED':
        return []
    identity = {k: target[k] for k in ('target_id', 'target_name') if target.get(k) is not None}
    audit = result.get('target_position_audit') or {}
    limit = 0.0
    if audit.get('passed') and result.get('feasible_solution'):
        limit = float(audit['maximum_distance_m'])
        if audit.get('method') == 'CIRCLE_PLANE_INTERSECTION':
            limit = max(limit, float(audit.get('extension_m') or 0.0) + 1e-8)
    try:
        payload = {'stations': stations, 'target': target, 'terminal_extension_limit_m': limit}
        if error_model is not None and _normalized_target(target)['target_type'] in ('RECTANGLE', 'BOX'):
            model = error_model.for_survey(reference_profile)
            payload.update(uncertainty={'settings': model.resolved(), 'model_version': model.model_version},
                           history_stations=[vars(r) for r in history or []],
                           segment_end_mds=[float(r['end_md']) for r in result.get('segments', []) if r.get('end_md') is not None])
        return [{**evaluate_target(payload), **identity}]
    except (ValueError, TypeError, KeyError, ArithmeticError):
        logging.getLogger(__name__).exception('再规划靶区评价未完成：%s', identity.get('target_id'))
        return [{**identity, 'target_type': target.get('kind'), 'status': 'ERROR'}]
