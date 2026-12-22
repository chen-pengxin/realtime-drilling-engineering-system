"""Initial-value construction and diffusion must preserve the real safety oracle."""
from copy import deepcopy

import numpy as np
import pytest

from app.schemas import PlanningInput
from app.tasks.replanning.algorithms import dispatch
from app.tasks.replanning.algorithms import d2eci_core
from app.tasks.replanning.direction_closure import DirectionClosure, direction_controls
from app.tasks.replanning.initialization import install_seed, make_initial
from app.tasks.replanning.trajectory_planning import SteeringState, Target, plan_trajectory
from wellpath.geometry.arc import tangent
from wellpath.optimization.initialization import feasible_starts
from wellpath.planning.problem import PlanningProblem


def constructed(model='minimum_curvature'):
    t0, middle, te = tangent(35, 20), tangent(46, 30), tangent(65, 80)
    b0, w0, v0 = direction_controls(t0, middle, model)
    b1, w1, v1 = direction_controls(middle, te, model)
    physical = np.array([[np.rad2deg(b0)*30/100, w0, 100],
                         [0, 0, 150], [np.rad2deg(b1)*30/120, w1, 120]])
    point = 100*v0+150*middle+120*v1
    cfg = dict(trajectory_mode='arc-straight', n_segments=3, arc_segment_model=model,
        start=dict(position_m=[0, 0, 0], inclination_deg=35, azimuth_deg=20),
        target=dict(position_m=point.tolist(), inclination_deg=65, azimuth_deg=80,
                    position_mode='sphere', position_tolerance_m=.5,
                    inclination_tolerance_deg=.5, azimuth_tolerance_deg=.5),
        default_segment_bounds=dict(dls_deg_per_30m=[.001, 30],
                                   start_toolface_deg=[-180, 180], length_m=[3, 500]),
        inclination_bounds_deg=[1, 170], max_segment_bend_deg=150,
        max_dls_deg_per_30m=30, iscwsa=dict(neighbors=[], planned={}),
        solver=dict(random_seed=17, maxiter=30, initial_search_attempts=2,
                    feasibility_max_nfev=150, optimization_starts=1, max_seconds_per_run=5))
    problem = PlanningProblem(cfg)
    problem.settings = {'optimization_target_radius_m': .49}
    return problem, physical


def test_auto_seed_is_generated_once_and_explicit_seed_can_replay():
    fields = dict(start_md=0, start_north=0, start_east=0, start_tvd=0,
                  start_inclination=10, start_azimuth=0, target={'north': 10, 'east': 0, 'tvd': 30})
    a, b = PlanningInput(**fields), PlanningInput(**fields)
    assert a.random_seed != b.random_seed
    assert PlanningInput.model_validate(a.model_dump()).random_seed == a.random_seed


def test_configured_solver_seed_is_used_unless_the_request_explicitly_overrides_it():
    fields = dict(start_md=0, start_north=0, start_east=0, start_tvd=0,
                  start_inclination=10, start_azimuth=0, target={'north':10,'east':0,'tvd':30},
                  native_options={'trajectory_mode':'arc','n_segments':3,'solver':{'random_seed':20261112}})
    assert PlanningInput(**fields).random_seed == 20261112
    assert PlanningInput(**fields, random_seed=42).random_seed == 42


def test_single_straight_seed_projects_target_instead_of_using_bound_midpoint():
    p, _ = constructed()
    cfg = deepcopy(p.cfg)
    cfg.update(trajectory_mode='straight-arc', n_segments=1)
    cfg['target'].update(position_m=(40*p.t0).tolist(), inclination_deg=35, azimuth_deg=20)
    cfg['default_segment_bounds']['length_m'] = [10, 100]
    p = PlanningProblem(cfg)
    install_seed(p)
    rng = np.random.default_rng(17)
    assert p.unpack(p.seed(rng, 0))[0, 2] == pytest.approx(40)
    assert np.all((p.seed(rng, 1) >= 0) & (p.seed(rng, 2) <= 1))


@pytest.mark.parametrize('model', ['minimum_curvature', 'constant_toolface'])
def test_direction_coordinates_reconstruct_existing_nominal_geometry(model):
    p, physical = constructed(model)
    chart = DirectionClosure(p)
    y = (np.array([46., 30.])-chart.lower)/(chart.upper-chart.lower)
    actual, _ = chart.unpack(y)
    np.testing.assert_allclose(actual, physical, atol=1e-8)
    assert p.check(p.pack(actual), dense=True)['feasible']


def test_batch_bound_filter_never_rejects_scalar_bounded_candidates():
    problem, _ = constructed()
    chart = DirectionClosure(problem)
    points = np.r_[np.random.default_rng(17).uniform(0, 1, (4096, 2)),
                   [[0., 0.], [1., 1.], [.5, 0.], [.5, 1.]]]
    keep = chart.bounded_candidates(points)
    bounded = []
    for index, point in enumerate(points):
        try:controls, _ = chart.unpack(point)
        except (ValueError, np.linalg.LinAlgError):continue
        if np.isfinite(controls).all() and np.all(controls >= problem.lower-1e-9) and np.all(controls <= problem.upper+1e-9):
            bounded.append(index)
    assert bounded and keep[bounded].all()
    assert np.count_nonzero(~keep) > len(points)//2


def test_batch_filter_preserves_original_initial_candidate_and_complete_oracle(monkeypatch):
    problem, _ = constructed()
    problem.cfg['solver']['max_seconds_per_run'] = 30
    initial, log = make_initial(problem, lambda p: pytest.fail('Unexpected fallback'))
    assert log['geometry_batch_rejected'] > 0
    monkeypatch.setattr(DirectionClosure, 'bounded_candidates', lambda self, points: np.ones(len(points), dtype=bool))
    baseline, original = make_initial(problem, lambda p: pytest.fail('Unexpected fallback'))
    np.testing.assert_array_equal(initial[0], baseline[0])
    assert log['geometry_samples_tested'] == original['geometry_samples_tested']
    assert log['geometry_feasible_candidates'] == original['geometry_feasible_candidates']
    assert log['attempts'][0]['final_check']['feasible']


@pytest.mark.parametrize('model', ['minimum_curvature', 'constant_toolface'])
def test_default_closure_search_produces_a_dense_verified_start(model):
    p, _ = constructed(model)
    def forbidden_fallback(problem):
        raise AssertionError('A nonsingular closure problem should use the default closure search')
    starts, log = make_initial(p, forbidden_fallback)
    assert starts and log['strategy'] == 'direction_closure'
    assert not log['fallback_initializer_used']
    assert log['effective_strategy'] == 'direction_closure' and log['closure_search_performed']
    assert log['geometry_samples_tested'] > 0
    assert log['geometry_feasible_candidates'] > 0
    assert log['closure_search_seconds'] >= 0
    assert log['physical_initialization_seconds'] == 0
    assert log['closure_search_seconds'] == pytest.approx(log['elapsed_seconds'], abs=.001)
    assert p.check(starts[0], dense=True)['feasible']


def test_failed_closure_never_promotes_unverified_physical_candidate(monkeypatch):
    p, physical = constructed()
    original = p.check
    monkeypatch.setattr(p, 'check', lambda z, **kw: {**original(z, **kw), 'feasible': False})
    z = p.pack(physical)
    starts, log = make_initial(p, lambda problem: ([], {'status':'search_failed_not_proof_of_infeasibility', 'attempts':[]}))
    assert not starts and log['fallback_initializer_used']
    assert log['effective_strategy'] == 'physical_feasibility_search'
    assert log['status'] != 'feasible'


def test_nearly_planar_survey_rounding_avoids_unproductive_closure_grid():
    p, _ = constructed()
    cfg = deepcopy(p.cfg)
    cfg['start'].update(inclination_deg=3.468975, azimuth_deg=48.270895)
    cfg['target'].update(position_m=[600.930325, 673.779994, 700.941115],
                         inclination_deg=89.050622, azimuth_deg=48.270895)
    p = PlanningProblem(cfg)
    calls = []
    def physical(problem):
        calls.append(problem)
        return [], {'status':'search_failed_not_proof_of_infeasibility', 'attempts':[]}
    starts, log = make_initial(p, physical)
    assert starts and calls == []
    assert p.check(starts[0],dense=True)['feasible']
    assert log['effective_strategy'] == 'planar_position_direction_closure'
    assert not log['closure_search_performed'] and log['geometry_samples_tested'] > 0
    assert log['closure_search_seconds'] >= 0 and log['physical_initialization_seconds'] >= 0
    assert log['closure_search_seconds']+log['physical_initialization_seconds'] == pytest.approx(log['elapsed_seconds'], abs=.001)


def test_request_seed_overrides_legacy_native_configuration_and_is_recorded():
    t = tangent(10, 0)
    r = plan_trajectory(SteeringState(0, 0, 0, 0, 10, 0),
        Target(north=20*t[0], east=0, tvd=20*t[2]), solver='SLSQP_D2ECI', random_seed=1234,
        target_inclination=10, target_azimuth=0,
        native_options={'trajectory_mode':'straight-arc', 'n_segments':1,
                        'solver':{'random_seed':99, 'max_seconds_per_run':2}}).to_dict()
    metadata = r['solver_metadata']
    assert r['feasible_solution']
    assert metadata['configuration']['solver']['random_seed'] == 1234
    assert metadata['initialization']['random_seed'] == 1234
    assert metadata['report']['algorithm'] == 'SLSQP_D2ECI'
    assert metadata['report']['runs'][0]['proposal']['pool_size'] > 0


def test_d2eci_uses_diffusion_candidates_and_records_real_refinement():
    p, physical = constructed()
    x, report = dispatch(p, [p.pack(physical)], 'SLSQP_D2ECI')
    run = report['runs'][0]
    assert run['proposal']['pool_size'] >= 2
    assert run['proposal']['history'][0]['candidates'] == 4
    assert run['raw_candidate_controls_normalized'] is not None
    assert run['selected_source'] == 'generated_candidate'
    assert p.check(x, dense=True)['feasible']
    assert report['implementation'] == 'diffusion_r5_implicit_secant_and_safety_feedback'


def test_d2eci_budget_does_not_mark_a_retained_initial_point_converged():
    p, physical = constructed()
    p.cfg['solver']['max_seconds_per_run'] = 1e-12
    x, report = dispatch(p, [p.pack(physical)], 'SLSQP_D2ECI')
    assert p.check(x, dense=True)['feasible']
    assert not report['selected_candidate_solver_success']
    assert report['runs'][0]['message'] == 'timeout_not_converged'
    assert report['runs'][0]['selected_source'] == 'verified_initial_incumbent'


def test_diffusion_full_oracle_keeps_configured_engineering_constraints(monkeypatch):
    p, physical = constructed()
    original = p.evaluate
    def full(z, *args, **kwargs):
        e = dict(original(z, *args, **kwargs))
        e['g'] = np.r_[e['g'], -1.]
        return e
    monkeypatch.setattr(p, 'evaluate', full)
    oracle = d2eci_core.Oracle(p, 2)
    z = p.pack(physical)
    assert oracle.full(z)['g'][-1] == -1
    assert len(oracle.full(z)['g']) == len(oracle.geom(z)['g'])+1


def test_generic_budget_retains_checked_iterate_instead_of_derivative_probe():
    from app.tasks.replanning.algorithms.slsqp_d2eci import _BudgetedProblem
    p, physical = constructed()
    oracle = d2eci_core.Oracle(p, 5)
    budgeted = _BudgetedProblem(p, oracle)
    accepted = p.pack(physical)
    budgeted.check(accepted)
    probe = accepted.copy()
    probe[-1] += 1e-5
    budgeted.evaluate(probe)
    np.testing.assert_array_equal(oracle.last_solver_x, accepted)


def test_d2eci_function_limit_retains_verified_start_without_convergence():
    p, physical = constructed()
    p.cfg['solver']['max_function_evaluations'] = 1
    x, report = dispatch(p, [p.pack(physical)], 'SLSQP_D2ECI')
    assert p.check(x, dense=True)['feasible']
    assert not report['selected_candidate_solver_success']
    assert report['runs'][0]['message'] == 'function_evaluation_limit'
    assert report['runs'][0]['objective_calls'] == 1
    assert report['selected_candidate'] == 'SLSQP_D2ECI run 1'


@pytest.mark.parametrize('model', ['minimum_curvature', 'constant_toolface'])
def test_initial_rate_check_includes_output_sampling_grid(model):
    from app.tasks.replanning.rate_constraints import install, rates, audit_result
    from app.tasks.replanning.trajectory_planning import PlanningConstraints
    from wellpath.anticollision.engine import path_at
    p, physical = constructed(model)
    z = p.pack(physical)
    e = p.evaluate(z)
    ends = np.cumsum(physical[:, 2]); starts = np.r_[0., ends[:-1]]
    coarse = np.unique(np.concatenate([np.linspace(a, b, 25) for a, b in zip(starts, ends)]))
    output = np.unique(np.concatenate([np.linspace(a, b, int(np.ceil(b-a))+1)
                                      for a, b in zip(starts, ends)]))
    _, ci, ca = path_at(p, e, coarse)
    _, oi, oa = path_at(p, e, output)
    coarse_max, output_max = rates(coarse, ci, ca)[1].max(), rates(output, oi, oa)[1].max()
    assert output_max > coarse_max+1e-4
    constraints = PlanningConstraints(scan_step=1,
        max_azimuth_rate_deg_per_30m=float((coarse_max+output_max)/2))
    assert p.check(z, dense=True)['feasible']
    install(p, constraints)
    check = p.check(z, dense=True)
    assert not check['feasible'] and not check['rate_audit']['feasible']
    assert check['rate_audit']['maximum_azimuth_rate'] == pytest.approx(output_max)
    result = dict(feasible_solution=True,
        trajectory=[dict(md=md, inclination=inc, azimuth=azi)
                    for md, inc, azi in zip(output, oi, oa)])
    audit_result(result, constraints)
    assert not result['feasible_solution']
    trial = z.copy(); trial[-1] *= .9
    assert len(p.evaluate(z)['g']) == len(p.evaluate(trial)['g'])


@pytest.mark.parametrize('angle', ['inclination', 'azimuth'])
def test_positive_rate_minimum_blocks_a_hold_in_the_native_feasibility_check(angle):
    from app.tasks.replanning.rate_constraints import install
    from app.tasks.replanning.trajectory_planning import PlanningConstraints
    p, physical = constructed()
    z = p.pack(physical)
    assert p.check(z, dense=True)['feasible']
    prior_size = len(p.evaluate(z)['g'])
    install(p, PlanningConstraints(**{f'min_{angle}_rate_deg_per_30m': .5}))
    assert p.evaluate(z)['g'][prior_size:].min() < 0
    check = p.check(z, dense=True)
    assert not check['feasible']
    assert check['rate_audit'][f'minimum_{angle}_rate'] == pytest.approx(0, abs=1e-8)
