"""Conservative MC segment envelopes for automatic neighbor discovery.

MD partitions describe each well independently; they are never compared across
wells. 3-D policies sweep common-frame TVD intervals, then use an exact KD-tree
radius query. Horizontal AABBs deliberately retain all depths. Cached immutable
segments survive appends; changed covariance invalidates the affected segments.
"""
from app.shared.runtime_configuration import get as runtime_value
from collections import OrderedDict
from threading import RLock
import math
import numpy as np
from scipy.spatial import cKDTree

METHODS = ('aabb2d', 'aabb3d', 'obb3d', 'capsule3d')
_lock = RLock()
_shapes = OrderedDict()


def settings(value=None):
    value = value or {}
    method = value.get('method', 'aabb2d')
    if method not in METHODS:
        raise ValueError('未知邻井自动初筛方法')
    result = {'method': method, 'range_m': float(value.get('range_m', 500)),
              'segment_length_m': float(value.get('segment_length_m', 100))}
    if not math.isfinite(result['range_m']) or result['range_m'] < 0:
        raise ValueError('自动初筛外扩范围须为非负有限数')
    if not math.isfinite(result['segment_length_m']) or not 1 <= result['segment_length_m'] <= 1000:
        raise ValueError('测深分段长度须在1～1000m之间')
    return result


def _point_segment_distances(points, a, b):
    d = b-a
    t = np.clip((points-a)@d/max(float(d@d), 1e-30), 0, 1)
    return np.linalg.norm(points-a-t[:, None]*d, axis=1)


def _shape(md, points, radius, epsilon):
    lo, hi = points.min(axis=0)-epsilon, points.max(axis=0)+epsilon
    center = (lo+hi)/2
    # SVD also handles a vertical line, duplicate positions and planar arcs.
    matrix = points-center
    if len(matrix) < 3:
        matrix = np.vstack([matrix, np.zeros((3-len(matrix), 3))])
    _, _, axes = np.linalg.svd(matrix, full_matrices=False)
    projected = (points-center)@axes.T
    plo, phi = projected.min(axis=0), projected.max(axis=0)
    oc = center + ((plo+phi)/2)@axes
    return {'md': [float(md[0]), float(md[-1])], 'lo': lo.tolist(), 'hi': hi.tolist(),
            'center': center.tolist(), 'axes': axes.tolist(), 'obb_center': oc.tolist(),
            'half': ((phi-plo)/2+epsilon).tolist(),
            'start': points[0].tolist(), 'end': points[-1].tolist(),
            'deviation_m': float(_point_segment_distances(points, points[0], points[-1]).max()+epsilon),
            'uncertainty_radius_m': float(radius), 'epsilon_m': float(epsilon)}


def describe_prepared(prepared, model, segment_length_m=100):
    from .evaluation import _binary_digest
    md, points, _, _, uncertainty = prepared
    if len(md) < 2:
        raise ValueError('初筛轨迹至少需要两个测点')
    covariance = uncertainty.get('covariance_nev_m2')
    radii = getattr(prepared,'major_axis_radii',None)
    if radii is None:
        radii = np.asarray(uncertainty['radius_m'], float) if covariance is None else np.sqrt(
            np.maximum(np.linalg.eigvalsh(covariance)[:, -1], 0))
    if not np.isfinite(points).all() or not np.isfinite(radii).all():
        raise ValueError('初筛坐标和不确定性半径须为有限数')
    groups = np.floor((md[:-1]-md[0])/float(segment_length_m)).astype(np.int64)
    boundaries = np.r_[0, np.flatnonzero(np.diff(groups))+1, len(md)-1]
    shapes, reused = [], 0
    profile=uncertainty.get('diameter_profile')
    diameter_max=float(profile[:,1].max()) if profile is not None and len(profile) else 0.
    for start, end in zip(boundaries[:-1], boundaries[1:]):
        key = _binary_digest([md[start:end+1], points[start:end+1], radii[start:end+1], model.curve_tolerance_m])
        with _lock:
            shape = _shapes.get(key)
            if shape is not None:
                _shapes.move_to_end(key)
                reused += 1
        if shape is None:
            shape = _shape(md[start:end+1], points[start:end+1], radii[start:end+1].max(), model.curve_tolerance_m)
            with _lock:
                _shapes[key] = shape
                while len(_shapes) > runtime_value('collision.screeningShapes'):
                    _shapes.popitem(last=False)
        shapes.append({**shape,'diameter_max_m':diameter_max} if diameter_max else shape)
    lo, hi = points.min(axis=0)-model.curve_tolerance_m, points.max(axis=0)+model.curve_tolerance_m
    return {'segments': shapes, 'bounds': [float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1])],
            'unbounded': model.radius_method == 'ecou',
            'interpolation': 'minimum_curvature',
            'incremental': {'reused_segments': reused, 'rebuilt_segments': len(shapes)-reused}}


def describe_survey(survey, model, config=None):
    from .evaluation import _prepare
    cfg = settings(config)
    # The fine scanner and discovery use the same MC geometry, chord bound,
    # model propagation and per-version uncertainty parameters.
    return describe_prepared(_prepare(survey, min(10., cfg['segment_length_m']), model), model, cfg['segment_length_m'])


def _segment_distance(a, b, c, d):
    u, v, w = b-a, d-c, a-c
    aa, bb, cc, dd, ee = float(u@u), float(u@v), float(v@v), float(u@w), float(v@w)
    den = aa*cc-bb*bb
    s = float(np.clip((bb*ee-cc*dd)/den, 0, 1)) if den > 1e-24 else 0.
    if cc < 1e-24:
        s = float(np.clip(-dd/max(aa, 1e-30), 0, 1)); t = 0.
    else:
        t = (bb*s+ee)/cc
        if t < 0:
            s, t = float(np.clip(-dd/max(aa, 1e-30), 0, 1)), 0.
        elif t > 1:
            s, t = float(np.clip((bb-dd)/max(aa, 1e-30), 0, 1)), 1.
    return float(np.linalg.norm(w+s*u-t*v))


def overlaps(a, b, padding, method):
    if method in ('aabb2d', 'aabb3d'):
        dim = 2 if method == 'aabb2d' else 3
        lo1, hi1, lo2, hi2 = [np.asarray(x, float)[:dim] for x in (a['lo'], a['hi'], b['lo'], b['hi'])]
        gap = np.maximum(0, np.maximum(lo1-hi2, lo2-hi1))
        return bool(np.all(gap <= padding+1e-8))
    if method == 'capsule3d':
        return _segment_distance(*[np.asarray(x, float) for x in (a['start'], a['end'], b['start'], b['end'])]) <= a['deviation_m']+b['deviation_m']+padding+1e-8
    ca, cb = np.asarray(a['obb_center']), np.asarray(b['obb_center'])
    aa, ab, ha, hb = [np.asarray(x, float) for x in (a['axes'], b['axes'], a['half'], b['half'])]
    axes = list(aa)+list(ab)+[np.cross(x, y) for x in aa for y in ab]
    for axis in axes:
        norm = np.linalg.norm(axis)
        if norm < 1e-12:
            continue
        axis = axis/norm
        limit = float(np.abs(aa@axis)@ha + np.abs(ab@axis)@hb)+padding
        if abs(float((ca-cb)@axis)) > limit+1e-8:
            return False
    return True


def _padding(shape, multiplier, diameter):
    return multiplier*shape['uncertainty_radius_m']+max(diameter,shape.get('diameter_max_m',0.))/2


def candidates(references, neighbors, config, model, thresholds):
    cfg = settings(config)
    method, dim = cfg['method'], (2 if cfg['method'] == 'aabb2d' else 3)
    multiplier = max(thresholds.yellow_sf, 1.)*model.k
    margin = cfg['range_m']+max(thresholds.red_distance, model.radii_margin_m+multiplier*model.sigma_pa_m)
    ref_shapes = [s for r in references for s in r['segments']]
    shapes = [s for item in neighbors for s in item['descriptor']['segments']]
    owners = [item['id'] for item in neighbors for _ in item['descriptor']['segments']]
    if not ref_shapes or not shapes:
        raise ValueError('初筛包络不能为空')
    centers = np.asarray([s['center'][:dim] for s in shapes])
    shape_lo = np.asarray([s['lo'][:dim] for s in shapes])
    shape_hi = np.asarray([s['hi'][:dim] for s in shapes])
    padding = np.asarray([_padding(s, multiplier, model.neighbor_diameter_m) for s in shapes])
    half = np.asarray([(np.asarray(s['hi'])[:dim]-np.asarray(s['lo'])[:dim])/2 for s in shapes])
    # AABB selection is an L-infinity test; its circumsphere must include the
    # diagonal of the expanded box, not only a scalar radial expansion.
    cover = np.linalg.norm(half+padding[:, None], axis=1)
    tree = cKDTree(centers)
    lows = np.asarray([s['lo'][2]-p for s, p in zip(shapes, padding)])
    highs = np.asarray([s['hi'][2]+p for s, p in zip(shapes, padding)])
    order = np.argsort(lows, kind='stable'); sorted_lows = lows[order]
    accepted, counts = set(), {}
    unbounded = any(r.get('unbounded') for r in references)
    unbounded_ids = {n['id'] for n in neighbors if n['descriptor'].get('unbounded')}
    kd_count = sweep_count = compared = 0
    for ref in ref_shapes:
        rp = _padding(ref, multiplier, model.reference_diameter_m)
        center = np.asarray(ref['center'])[:dim]
        ref_half = (np.asarray(ref['hi'])[:dim]-np.asarray(ref['lo'])[:dim])/2
        radius = np.linalg.norm(ref_half+rp)+float(cover.max())+math.sqrt(dim)*margin+1e-8
        interval_ids = None
        if dim == 3:
            # Sweep-and-Prune on common-frame TVD; different wells' MD zeros
            # and path lengths are not comparable spatial coordinates.
            stop = np.searchsorted(sorted_lows, ref['hi'][2]+rp+margin+1e-8, side='right')
            interval_ids = order[:stop]
            interval_ids = interval_ids[highs[interval_ids] >= ref['lo'][2]-rp-margin-1e-8]
            if not len(interval_ids):
                continue
        ids = np.asarray(tree.query_ball_point(center, radius, eps=0, return_sorted=True), dtype=int)
        kd_count += len(ids)
        if interval_ids is not None:
            ids = np.intersect1d(ids, interval_ids, assume_unique=True)
        sweep_count += len(ids)
        compared += len(ids)
        if method in ('aabb2d', 'aabb3d'):
            gap = np.maximum(0, np.maximum(np.asarray(ref['lo'])[:dim]-shape_hi[ids], shape_lo[ids]-np.asarray(ref['hi'])[:dim]))
            matched = ids[np.all(gap <= (rp+padding[ids]+margin+1e-8)[:, None], axis=1)]
        else:
            matched = [i for i in ids if overlaps(ref, shapes[i], rp+padding[i]+margin, method)]
        from collections import Counter
        matches = Counter(owners[i] for i in matched)
        accepted.update(matches)
        for ident, count in matches.items():
            counts[ident] = counts.get(ident, 0)+count
    if unbounded:
        accepted.update(n['id'] for n in neighbors)
    accepted.update(unbounded_ids)
    decisions = []
    for item in neighbors:
        other = item['descriptor']['bounds']
        distance = math.inf
        for ref in references:
            own = ref['bounds']
            gap = [max(0, own[0]-other[1], other[0]-own[1]), max(0, own[2]-other[3], other[2]-own[3])]
            distance = min(distance, math.hypot(*gap))
        decisions.append({'id': item['id'], 'automatic': item['id'] in accepted,
                          'horizontal_box_distance_m': distance,
                          'candidate_segment_pairs': counts.get(item['id'], 0),
                          'retained_unbounded': unbounded or item['id'] in unbounded_ids})
    return {'decisions': decisions, 'diagnostics': {
        'method': method, 'interpolation': 'minimum_curvature', 'spatial_index': 'kd_tree',
        'interval_axis': 'none_horizontal_projection' if dim == 2 else 'common_frame_tvd',
        'interval_algorithm': 'sweep_and_prune', 'kd_candidate_pairs': kd_count,
        'interval_candidate_pairs': sweep_count, 'envelope_tests': compared,
        'candidate_segment_pairs': sum(counts.values()),
        'total_segment_pairs': len(ref_shapes)*len(shapes), 'range_m': cfg['range_m'],
        'segment_length_m': cfg['segment_length_m'],
        'uncertainty_expansion': True, 'safe_distance_expansion': True}}
