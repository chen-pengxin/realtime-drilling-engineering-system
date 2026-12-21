"""Survey based target entry, circular accuracy, and trajectory only hit probability."""
from __future__ import annotations

import math
import numpy as np
from scipy.stats import multivariate_normal


def _target_frame(target):
    kind = str(target.get('target_type', target.get('kind', ''))).upper()
    if kind in ('BOX', 'RECTANGLE'):
        az = math.radians(float(target.get('axis_azimuth_deg', 0.0) or 0.0))
        return np.array([[math.cos(az), math.sin(az), 0.0], [-math.sin(az), math.cos(az), 0.0], [0.0, 0.0, 1.0]], dtype=float)
    dip = math.radians(float(target.get('dip_angle', 0.0) or 0.0))
    az = math.radians(float(target.get('dip_direction', 0.0) or 0.0))
    # Local x/y follow the target plane; local z is its normal. Coordinates use N,E,TVD.
    return np.array([
        [math.cos(dip)*math.cos(az), math.cos(dip)*math.sin(az), -math.sin(dip)],
        [-math.sin(az), math.cos(az), 0.0],
        [math.sin(dip)*math.cos(az), math.sin(dip)*math.sin(az), math.cos(dip)],
    ], dtype=float)


def _point(row):
    return np.array([row[k] for k in ('north', 'east', 'tvd')], dtype=float)


def _first_entry(stations, target):
    from scipy.optimize import brentq
    from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
    center = _point(target)
    frame = _target_frame(target)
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
        z0, z1 = float(local0[2]), float(local1[2])
        if z0 == 0.0:
            hit_md = md0
        elif z0*z1 > 0.0 or z0 == z1:
            continue
        else:
            hit_md = float(brentq(lambda md: at(md)[1][2], md0, md1, xtol=1e-9))
        xyz, local = at(hit_md)
        fraction = (hit_md-md0)/(md1-md0)
        return {'md': hit_md, 'north': float(xyz[0]), 'east': float(xyz[1]), 'tvd': float(xyz[2]),
                'local_x_m': float(local[0]), 'local_y_m': float(local[1]), 'local_z_m': float(local[2]),
                'segment_index': i-1, 'fraction': float(fraction)}, frame
    return None, frame


def _box_probability(mean_local, cov_local, half_extents):
    cov_local = (cov_local + cov_local.T) * 0.5
    eig = np.linalg.eigvalsh(cov_local)
    if eig.min() < -1e-8:
        raise ValueError('靶点位置协方差不是半正定矩阵')
    cov_local += np.eye(3) * max(0.0, 1e-12 - eig.min())
    lo = -np.asarray(half_extents, dtype=float) - mean_local
    hi = np.asarray(half_extents, dtype=float) - mean_local
    if np.max(np.diag(cov_local)) <= 1e-16:
        return float(np.all(lo <= 0) and np.all(hi >= 0))
    probability = multivariate_normal.cdf(hi, mean=np.zeros(3), cov=cov_local, lower_limit=lo, maxpts=100000, abseps=1e-10, releps=1e-10, rng=np.random.default_rng(0))
    if not np.isfinite(probability):
        raise ValueError('靶盒中靶概率数值积分未收敛')
    return float(np.clip(probability, 0.0, 1.0))


def evaluate_target(payload):
    stations = payload.get('stations') or []
    target = payload.get('target') or {}
    if len(stations) < 2:
        raise ValueError('至少需要两个包含空间坐标的实测轨迹测点')
    if any(any(row.get(k) is None for k in ('md','north','east','tvd')) for row in stations):
        raise ValueError('实测轨迹测点缺少测深或N/E/TVD坐标')
    kind = str(target.get('target_type', target.get('kind', ''))).upper()
    geometry = target.get('geometry') if isinstance(target.get('geometry'), dict) else target
    target = {**target, **geometry}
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
    elif kind in ('BOX', 'RECTANGLE'):
        ext = target.get('half_extents_m')
        if ext is None:
            ext = [target.get('longitudinal_tolerance_m', target.get('tolerance_north', 0.5)),
                   target.get('lateral_tolerance_m', target.get('tolerance_east', 0.5)),
                   target.get('vertical_tolerance_m', target.get('tolerance_tvd', 0.5))]
        ext = np.asarray(ext, dtype=float)
        if ext.shape != (3,) or not np.isfinite(ext).all() or np.any(ext <= 0):
            raise ValueError('矩形靶需要正值的纵向、横向和垂向半尺寸')
        result.update(status='EVALUATED', target_half_extents_m=ext.tolist(),
                      entered=bool(np.all(np.abs(local) <= ext)))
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
            result['target_box_probability'] = _box_probability(local, cov_local, ext)
            result['probability_status'] = 'CALCULATED'
            result['entry_covariance_nev_m2'] = cov.tolist()
    else:
        raise ValueError('仅支持圆形靶、矩形靶和靶盒')
    return result
