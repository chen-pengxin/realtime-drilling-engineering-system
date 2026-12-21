"""Survey based target entry, circular accuracy, and trajectory only hit probability."""
from __future__ import annotations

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


def _first_entry(stations, target):
    from scipy.optimize import brentq
    from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
    center = _point(target)
    frame = _target_frame(target)
    kind = str(target.get('target_type', target.get('kind', ''))).upper()
    # Rectangles and circles intersect their declared target plane (local z).
    # A BOX is a volume, so its evaluation section remains its center cross-section.
    normal_axis = 0 if kind == 'BOX' else 2
    for i in range(1, len(stations)):
        first, last = stations[i-1], stations[i]
        md0, md1 = float(first['md']), float(last['md'])
        def at(md):
            position, inc, azi = interpolate_minimum_curvature(
                [md0, md1], [first['inclination'], last['inclination']],
                [first['azimuth'], last['azimuth']],
                [[first['north'], first['east'], first['tvd']],
                 [last['north'], last['east'], last['tvd']]], [md])
            xyz = np.asarray(position[0], dtype=float)
            return xyz, frame @ (xyz-center)
        _, local0 = at(md0)
        _, local1 = at(md1)
        z0, z1 = float(local0[normal_axis]), float(local1[normal_axis])
        if z0 == 0.0:
            hit_md = md0
        elif z0*z1 > 0.0 or z0 == z1:
            continue
        else:
            hit_md = float(brentq(lambda md: at(md)[1][normal_axis], md0, md1, xtol=1e-9))
        xyz, local = at(hit_md)
        fraction = (hit_md-md0)/(md1-md0)
        return {'md': hit_md, 'north': float(xyz[0]), 'east': float(xyz[1]), 'tvd': float(xyz[2]),
                'local_x_m': float(local[0]), 'local_y_m': float(local[1]), 'local_z_m': float(local[2]),
                'segment_index': i-1, 'fraction': float(fraction)}, frame
    # Match the planner's forward terminal-tangent entry when the finite
    # sampled path ends just before a circular target plane.
    if kind == 'BOX' and stations:
        last = stations[-1]
        xyz = _point(last)
        local = frame @ (xyz-center)
        # A coordinate-closure solution may terminate exactly on the box's
        # center cross-section; accept that terminal station as the entry.
        if abs(float(local[normal_axis])) <= 1e-6:
            return {'md': float(last['md']), 'north': float(xyz[0]), 'east': float(xyz[1]),
                    'tvd': float(xyz[2]), 'local_x_m': float(local[0]),
                    'local_y_m': float(local[1]), 'local_z_m': float(local[2]),
                    'segment_index': max(0, len(stations)-2), 'fraction': 1.0}, frame
    if kind in ('CIRCLE', 'SPHERE') and stations:
        last = stations[-1]
        xyz = _point(last)
        inc, azi = math.radians(float(last['inclination'])), math.radians(float(last['azimuth']))
        direction = np.array([math.sin(inc)*math.cos(azi), math.sin(inc)*math.sin(azi), math.cos(inc)])
        local = frame @ (xyz-center)
        denominator = float((frame @ direction)[normal_axis])
        distance = -float(local[normal_axis]) / denominator if abs(denominator) > 1e-12 else math.inf
        if math.isfinite(distance) and distance >= -1e-8:
            distance = max(0.0, distance)
            hit = xyz + distance * direction
            local_hit = frame @ (hit-center)
            return {'md': float(last['md']) + distance, 'north': float(hit[0]), 'east': float(hit[1]),
                    'tvd': float(hit[2]), 'local_x_m': float(local_hit[0]),
                    'local_y_m': float(local_hit[1]), 'local_z_m': float(local_hit[2]),
                    'segment_index': len(stations)-2, 'fraction': 1.0,
                    'tangent_extension_m': distance}, frame
    return None, frame


def _vertical_hit_probability(mean_vertical, variance_vertical, half_height):
    """Paper's one-dimensional normal integral for the target-window thickness."""
    if not math.isfinite(variance_vertical) or variance_vertical < -1e-10:
        raise ValueError('靶点垂向位置方差必须为非负有限值')
    if variance_vertical <= 1e-16:
        return float(abs(mean_vertical) <= half_height)
    sigma = math.sqrt(variance_vertical)
    return float(np.clip(
        norm.cdf((half_height - mean_vertical) / sigma)
        - norm.cdf((-half_height - mean_vertical) / sigma),
        0.0, 1.0,
    ))


def evaluate_target(payload):
    stations = payload.get('stations') or []
    target = payload.get('target') or {}
    if len(stations) < 2:
        raise ValueError('至少需要两个包含空间坐标的设计轨迹测点')
    if any(any(row.get(k) is None for k in ('md','north','east','tvd')) for row in stations):
        raise ValueError('设计轨迹测点缺少测深或N/E/TVD坐标')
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
    target = {**target, **geometry, 'target_type': kind}
    entry, frame = _first_entry(stations, target)
    result = {'status': 'NO_ENTRY', 'target_type': kind, 'entry': entry,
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
        if lateral <= 0 or vertical <= 0:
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
            raise ValueError('矩形靶需要正值的纵向、横向和垂向半尺寸')
        lateral_offset = float(local[1])
        vertical_offset = float(local[2])
        result.update(status='EVALUATED', target_half_extents_m=ext.tolist(),
                      target_lateral_offset_m=lateral_offset,
                      target_vertical_offset_m=vertical_offset,
                      entered=bool(abs(lateral_offset) <= ext[1] and abs(vertical_offset) <= ext[2]))
        result['probability_status'] = 'UNCERTAINTY_UNAVAILABLE'
        covariance = payload.get('entry_covariance_nev_m2')
        if covariance is None and isinstance(payload.get('uncertainty'), dict):
            profile = payload['uncertainty']
            settings = profile.get('settings')
            if settings:
                from wellpath.api import calculate_uncertainty
                raw = np.asarray([[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in stations], dtype=float)
                if raw.shape[0] >= 2 and np.isfinite(raw).all():
                    from wellpath.anticollision.error_models.schema import _model_type
                    model_kind = _model_type(settings)
                    calc_md = raw[:,0] - raw[0,0] if model_kind in ('iscwsa_rev0','iscwsa','wdw') else raw[:,0]
                    propagated = calculate_uncertainty(calc_md, raw[:,1], raw[:,2], raw[:,3:], settings)
                    matrices = propagated.get('covariance_nev_m2')
                    if matrices is not None:
                        i = int(entry['segment_index']); f = float(entry['fraction'])
                        covariance = (1-f)*np.asarray(matrices[i], float) + f*np.asarray(matrices[i+1], float)
        if covariance is not None:
            cov = np.asarray(covariance, dtype=float)
            if cov.shape != (3,3) or not np.isfinite(cov).all():
                raise ValueError('入靶点位置协方差必须为有限3×3矩阵')
            cov_local = frame @ cov @ frame.T
            result['target_box_probability'] = _vertical_hit_probability(
                float(local[2]), float(cov_local[2, 2]), float(ext[2]))
            result['probability_status'] = 'CALCULATED'
            result['entry_covariance_nev_m2'] = cov.tolist()
    else:
        raise ValueError('仅支持圆形靶、矩形靶、靶盒和球形靶')
    return result
