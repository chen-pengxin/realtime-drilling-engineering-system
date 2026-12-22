"""Compare screened scans with exhaustive segment geometry, including edge cases."""
from dataclasses import replace
import numpy as np
import pytest
from app.tasks.anticollision.collision_policy import scan_policy, prepare_neighbor_geometry
from app.tasks.anticollision.evaluation import ErrorModelConfig


def exhaustive(points, normals, offsets):
    start, segment = offsets[:-1], np.diff(offsets, axis=0)
    l2 = np.einsum('ij,ij->i', segment, segment)
    answer = {}
    for i, (point, normal) in enumerate(zip(points, normals)):
        relative = point-start
        numerator = np.einsum('ij,j->i', relative, normal)
        denominator = np.einsum('ij,j->i', segment, normal)
        parallel = np.abs(denominator) <= 1e-12
        t = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=~parallel)
        coincident = parallel & (np.abs(numerator) <= 1e-8)
        t[coincident] = np.clip(np.einsum('ij,ij->i', relative[coincident], segment[coincident])/np.maximum(l2[coincident], 1e-30), 0, 1)
        valid = (~parallel | coincident) & (t >= 0) & (t <= 1)
        q = start + t[:, None]*segment
        d2 = np.einsum('ij,ij->i', q-point, q-point)
        d2[~valid] = np.inf
        j = np.argmin(d2)
        if np.isfinite(d2[j]):
            answer[float(i)] = (j+t[j], q[j], np.sqrt(d2[j]))
    return answer


@pytest.mark.parametrize('seed', range(6))
@pytest.mark.parametrize('method', ['normal_plane', 'horizontal_plane'])
def test_screened_planes_match_every_segment_including_long_crossings(seed, method):
    rng = np.random.default_rng(seed)
    translation = np.array([5030000., 5045000., 0.])
    offsets = np.cumsum(rng.normal(size=(260, 3))*30, axis=0)
    offsets[63:65] = [[1e5, -1e5, -1e4], [-1e5, 1e5, 1e4]]
    offsets[128] = offsets[127]  # repeated station/zero-length segment
    offsets += translation
    points = rng.normal(size=(139, 3))*150 + translation
    inc = rng.uniform(0, 170, len(points)); azi = rng.uniform(0, 360, len(points))
    a, b = np.deg2rad(inc), np.deg2rad(azi)
    normals = np.column_stack((np.sin(a)*np.cos(b), np.sin(a)*np.sin(b), np.cos(a))) if method == 'normal_plane' else np.tile([0., 0., 1.], (len(points), 1))
    md = np.arange(len(points), dtype=float)
    u = dict(model='constant_covariance', radius_m=np.ones(len(points)))
    nu = dict(model='constant_covariance', radius_m=np.ones(len(offsets)))
    neighbor = (np.arange(len(offsets), dtype=float), offsets, nu)
    policy = ErrorModelConfig(sf_calculation_method='traditional', distance_method=method)
    expected = exhaustive(points, normals, offsets)
    rows = scan_policy(md, points, inc, azi, u, neighbor, policy, neighbor_geometry=prepare_neighbor_geometry(offsets))
    assert [r['md'] for r in rows] == list(expected)
    for row in rows:
        nmd, point, distance = expected[row['md']]
        assert row['neighbor_md'] == pytest.approx(nmd, abs=2e-9)
        np.testing.assert_allclose(row['neighbor_point'], point, rtol=0, atol=2e-8)
        assert row['center_distance'] == pytest.approx(distance, abs=2e-8)
        assert row['sf'] == pytest.approx(distance/2, abs=1e-8)
    metrics = scan_policy(md, points, inc, azi, u, neighbor, policy, metrics_only=True)
    for i in range(len(md)):
        assert metrics['sf'][i] == pytest.approx(expected[float(i)][2]/2, abs=1e-8) if float(i) in expected else np.isinf(metrics['sf'][i])


@pytest.mark.parametrize('z', [0., 0.999e-8, 1e-8, 1.001e-8])
def test_parallel_coincident_tolerance_and_first_tie_are_preserved(z):
    offsets = np.array([[10., 0., 0.], [10., 0., 0.], [20., 0., 1e-13]])
    points = np.array([[0., 0., z]])
    u = dict(model='constant_covariance', radius_m=np.ones(1))
    nu = dict(model='constant_covariance', radius_m=np.arange(1., 4.))
    args = (np.array([0.]), points, np.zeros(1), np.zeros(1), u, (np.arange(3.), offsets, nu))
    model = ErrorModelConfig(sf_calculation_method='traditional', distance_method='horizontal_plane')
    if z > 1e-8:
        with pytest.raises(ValueError, match='没有有效交点'):
            scan_policy(*args, model)
    else:
        row = scan_policy(*args, model)[0]
        assert row['neighbor_md'] == 0.
        assert row['neighbor_radius'] == 1.


def test_array_merge_keeps_duplicate_depth_minimum_and_empty_plane_domains():
    md = np.array([1., 1., 2.]);points = np.array([[3., 0., 5.], [2., 0., 5.], [1., 0., 6.]])
    u = dict(model='constant_covariance', radius_m=np.ones(3))
    nu = dict(model='constant_covariance', radius_m=np.ones(2))
    args = (md, points, np.zeros(3), np.zeros(3), u, (np.array([0., 1.]), np.array([[0., 0., 0.], [0., 0., 1.]]), nu))
    model = ErrorModelConfig(sf_calculation_method='traditional', distance_method='all')
    rows = scan_policy(*args, model)
    assert {r['distance_method'] for r in rows} == {'closest'}
    result = scan_policy(*args, model, metrics_only=True)
    np.testing.assert_allclose(result['sf'], [min(r['sf'] for r in rows if r['md'] == m) for m in md])
