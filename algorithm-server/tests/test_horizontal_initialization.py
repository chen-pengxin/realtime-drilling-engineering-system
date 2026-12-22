"""Horizontal closure must meet the same geometry and safety constraints."""
from copy import deepcopy

import numpy as np
import pytest

from app.tasks.replanning.horizontal_initialization import candidates
from app.tasks.replanning.initialization import make_initial
from wellpath.planning.problem import PlanningProblem


def horizontal_problem():
    first, last = np.deg2rad([40., -60.])
    # Independent circular displacement formula for a known feasible CSC.
    target = np.array([500*np.sin(first)+120*np.cos(first)+900*(np.sin(first)-np.sin(last)),
                       500*(1-np.cos(first))+120*np.sin(first)+900*(np.cos(last)-np.cos(first)), 0.])
    cfg = dict(trajectory_mode='arc-straight', n_segments=3, arc_segment_model='minimum_curvature',
        start=dict(position_m=[0., 0., 1500.], inclination_deg=90., azimuth_deg=0.),
        target=dict(position_m=(target+[0, 0, 1500]).tolist(), inclination_deg=90., azimuth_deg=300.,
                    position_mode='sphere', position_tolerance_m=.5,
                    inclination_tolerance_deg=.5, azimuth_tolerance_deg=.5),
        default_segment_bounds=dict(dls_deg_per_30m=[0., 6.], start_toolface_deg=[-180., 180.], length_m=[10., 3000.]),
        inclination_bounds_deg=[.1, 95.], max_segment_bend_deg=150., max_dls_deg_per_30m=6.,
        iscwsa=dict(neighbors=[], planned={}),
        solver=dict(random_seed=17, optimization_starts=1, initial_search_attempts=2, max_seconds_per_run=10.))
    return PlanningProblem(cfg)


@pytest.mark.parametrize('mode', ['arc-straight', 'arc'])
def test_horizontal_closure_reaches_position_and_direction_with_bounded_controls(mode):
    problem = horizontal_problem()
    cfg = deepcopy(problem.cfg)
    cfg['trajectory_mode'] = mode
    problem = PlanningProblem(cfg)
    pool = candidates(problem)
    assert len(pool) > 1
    for packed in pool:
        e = problem.evaluate(packed)
        assert np.linalg.norm(e['position_error']) < 1e-8
        assert np.max(abs(e['angle_errors'])) < 1e-8
        controls = problem.unpack(packed)
        assert np.all(controls >= problem.lower-1e-8)
        assert np.all(controls <= problem.upper+1e-8)


@pytest.mark.parametrize('mode', ['arc-straight', 'arc'])
def test_horizontal_initial_value_uses_dense_verification_without_physical_fallback(mode):
    problem = horizontal_problem()
    cfg = deepcopy(problem.cfg)
    cfg['trajectory_mode'] = mode
    problem = PlanningProblem(cfg)
    starts, log = make_initial(problem, lambda p: pytest.fail('unexpected physical fallback'))
    assert starts and log['effective_strategy'] == 'horizontal_position_direction_closure'
    assert not log['fallback_initializer_used']
    assert log['attempts'][-1]['final_check']['feasible']
    assert problem.check(starts[0], dense=True)['feasible']


def test_horizontal_geometry_cannot_bypass_an_additional_full_constraint(monkeypatch):
    problem = horizontal_problem()
    original = problem.check
    monkeypatch.setattr(problem, 'check', lambda z, **kw: {**original(z, **kw), 'feasible': False})
    calls = []
    def physical(p):
        calls.append(p)
        return [], dict(status='search_failed', attempts=[])
    starts, log = make_initial(problem, physical)
    assert not starts and calls == [problem]
    assert log['fallback_initializer_used']
    assert not any(attempt.get('accepted') for attempt in log['attempts'])


def test_nonhorizontal_and_fixed_toolfaces_keep_existing_search_path():
    problem = horizontal_problem()
    cfg = deepcopy(problem.cfg)
    cfg['target']['position_m'][2] += 100.
    assert candidates(PlanningProblem(cfg)) == []
    cfg = deepcopy(problem.cfg)
    cfg['default_segment_bounds']['start_toolface_deg'] = [0., 0.]
    assert candidates(PlanningProblem(cfg)) == []


def test_rounded_nearly_planar_seed_still_requires_real_three_dimensional_checks():
    problem=horizontal_problem();cfg=deepcopy(problem.cfg)
    cfg['target']['position_m'][2]+=.0002
    cfg['target']['inclination_deg']+=.00002
    rounded=PlanningProblem(cfg)
    pool=candidates(rounded)
    assert pool
    starts,log=make_initial(rounded,lambda p: pytest.fail('unexpected fallback'))
    assert starts and log['attempts'][-1]['final_check']['feasible']
    assert rounded.check(starts[0],dense=True)['feasible']
    cfg['target']['position_tolerance_m']=1e-5
    assert candidates(PlanningProblem(cfg))==[]


def test_rounded_circle_seed_retracts_finite_segment_and_passes_entry_and_endpoint_checks():
    from scipy.spatial.transform import Rotation
    from wellpath.geometry.arc import angles
    from app.tasks.replanning.target_regions import install
    from app.tasks.replanning.trajectory_planning import Target
    p=horizontal_problem();cfg=deepcopy(p.cfg)
    rotation=Rotation.from_euler('y',-12.,degrees=True).as_matrix()
    cfg['target']['position_m']=(p.p0+rotation@(p.pt-p.p0)).tolist()
    cfg['target']['position_m'][2]-=.0002
    for key,direction in [('start',p.t0),('target',p.tt)]:
        inc,azi=angles(rotation@direction)
        cfg[key].update(inclination_deg=float(inc),azimuth_deg=float(azi))
    p=PlanningProblem(cfg)
    target=Target(kind='CIRCLE',**dict(zip(('north','east','tvd'),p.pt)))
    install(p,target,.5)
    starts,log=make_initial(p,lambda _:pytest.fail('unexpected fallback'))
    assert starts and log['attempts'][-1]['final_check']['feasible']
    check=p.check(starts[0],dense=True)
    assert check['target_intersection_status']=='INTERSECTION'
    assert check['terminal_distance_m']<.5 and check['entry_distance_m']<.5


@pytest.mark.parametrize('mode', ['arc-straight', 'arc'])
def test_tilted_plane_closure_keeps_real_depth_difference_and_full_verification(mode):
    from scipy.spatial.transform import Rotation
    from wellpath.geometry.arc import angles
    problem = horizontal_problem()
    cfg = deepcopy(problem.cfg)
    cfg['trajectory_mode'] = mode
    rotation = Rotation.from_euler('y', -12., degrees=True).as_matrix()
    cfg['target']['position_m'] = (problem.p0+rotation@(problem.pt-problem.p0)).tolist()
    for key, direction in [('start', problem.t0), ('target', problem.tt)]:
        inc, azi = angles(rotation@direction)
        cfg[key].update(inclination_deg=float(inc), azimuth_deg=float(azi))
    tilted = PlanningProblem(cfg)
    assert tilted.pt[2]-tilted.p0[2] > 60
    pool = candidates(tilted)
    assert pool
    for packed in pool:
        evaluation = tilted.evaluate(packed)
        assert np.linalg.norm(evaluation['position_error']) < 1e-7
        assert np.max(abs(evaluation['angle_errors'])) < 1e-7
    starts, log = make_initial(tilted, lambda p: pytest.fail('unexpected fallback'))
    assert starts and log['effective_strategy'] == 'planar_position_direction_closure'
    assert tilted.check(starts[0], dense=True)['feasible']

