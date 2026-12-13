"""Select the paper's three-segment bypass family from terminal-axis d2."""
import numpy as np


def line_distance(origin, direction, points):
    """An infinite tangent line against a finite, densely sampled trajectory."""
    direction = np.asarray(direction, float)
    direction /= np.linalg.norm(direction)
    relative = np.asarray(points, float)-origin
    projected = relative-np.outer(relative@direction, direction)
    delta = np.diff(projected, axis=0)
    denominator = np.einsum('ij,ij->i', delta, delta)
    fraction = np.clip(-np.einsum('ij,ij->i', projected[:-1], delta)
                       / np.maximum(denominator, 1e-30), 0, 1)
    distances = np.linalg.norm(projected[:-1]+fraction[:, None]*delta, axis=1)
    index = int(np.argmin(distances))
    return float(distances[index]), index


def select(p):
    from .scenarios import _stations
    from wellpath.geometry.arc import tangent
    from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
    if p.target_inclination is None or p.target_azimuth is None:
        raise ValueError('按d₂选择绕障段型需要首靶点的井斜角和方位角')
    start = np.array([p.start_north, p.start_east, p.start_tvd])
    target = np.array([p.target.north, p.target.east, p.target.tvd])
    candidates = []
    for obstacle in p.obstacles:
        stations = _stations(obstacle)
        if len(stations) < 2:
            raise ValueError('按d₂选择绕障段型需要完整邻井轨迹')
        values = np.array([[s.md, s.inclination, s.azimuth, s.north, s.east, s.tvd] for s in stations])
        md = np.unique(np.r_[values[:, 0], np.arange(values[0, 0], values[-1, 0], 1.)])
        points, _, _ = interpolate_minimum_curvature(values[:, 0], values[:, 1], values[:, 2], values[:, 3:6], md)
        d1, index = line_distance(start, tangent(p.start_inclination, p.start_azimuth), points)
        d2, _ = line_distance(target, tangent(p.target_inclination, p.target_azimuth), points)
        original = min(int(np.searchsorted(values[:, 0], md[index], side='right')-1), len(values)-2)
        a, b = values[original:original+2]
        curved = np.linalg.norm(tangent(a[1], a[2])-tangent(b[1], b[2])) > 1e-6
        candidates.append(dict(well_id=obstacle.well_id, survey_version_id=obstacle.survey_version_id,
                               d1_m=d1, d2_m=d2, obstacle_segment_type='ARC' if curved else 'STRAIGHT',
                               obstacle_from_md=float(a[0]), obstacle_to_md=float(b[0])))
    if not candidates:
        raise ValueError('按d₂选择绕障段型需要至少一口邻井')
    controlling = min(candidates, key=lambda c: c['d1_m'])
    straight_middle = controlling['d2_m'] >= 20.
    curved = controlling['obstacle_segment_type'] == 'ARC'
    return dict(method='D2', status='COMPLETED', **controlling,
                case_type=('C' if curved else 'A') if straight_middle else ('D' if curved else 'B'),
                d2_boundary_m=20., trajectory_mode='arc-straight' if straight_middle else 'arc',
                segment_count=3, layout='ALA' if straight_middle else 'AAA',
                distance_method='INFINITE_TANGENT_TO_FINITE_MINIMUM_CURVATURE_TRAJECTORY',
                maximum_sampling_step_m=1., neighbors=candidates)
