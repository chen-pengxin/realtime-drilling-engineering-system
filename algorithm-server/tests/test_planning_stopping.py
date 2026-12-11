"""Engineering stopping windows must not substitute for feasibility or final audit."""
from copy import deepcopy

import numpy as np
import pytest
from scipy.optimize import OptimizeResult, minimize

from app.tasks.replanning.algorithms import dispatch
from app.tasks.replanning.algorithms import slsqp_eci
from app.tasks.replanning.algorithms.stopping import FeasibleLengthWindow, engineering_solver_options
from app.tasks.replanning.standard_constraints import audit_result
from app.tasks.replanning.trajectory_planning import Target, _solver_outcome


@pytest.mark.parametrize('selected,message', [
    ('ECI feasible archive', 'max_iterations'),
    ('verified_initial_point', 'Iteration limit reached'),
])
def test_retaining_feasible_archive_preserves_iteration_limit(selected, message):
    report = dict(algorithm='SLSQP_ECI', selected_candidate=selected,
                  selected_candidate_solver_success=False,
                  runs=[dict(run=1, message=message, iterations=1, solver_success=False)])
    result = _solver_outcome(report, True, {'maxiter': 1})
    assert result['status'] == 'FEASIBLE_NOT_CONVERGED'
    assert result['feasible_solution'] and not result['solver_converged']
    assert result['iteration_limit_reached']
    assert result['stop_reason'] == 'ITERATION_LIMIT'


def test_retaining_archive_reports_last_attempt_budget_without_inheriting_success():
    report = dict(selected_candidate='verified_initial_point', selected_candidate_solver_success=False,
                  runs=[dict(run=1, objective_calls=2, solver_success=True),
                        dict(run=2, objective_calls=10, solver_success=False)])
    result = _solver_outcome(report, True, {'max_function_evaluations': 10})
    assert result['stop_reason'] == 'FUNCTION_EVALUATION_LIMIT'
    assert not result['solver_converged']


@pytest.mark.parametrize('lengths,stop', [
    ([100., 99.8, 99.6, 99.1], True),
    ([100., 99.7, 99.4, 99.0], False),
    ([100., 99.6, 99.2, 98.8], False),
    ([100., 100.2, 100.1, 100.], True),
])
def test_three_update_window_measures_cumulative_best_feasible_improvement(lengths, stop):
    window = FeasibleLengthWindow()
    results = [window.observe(value, feasible=True, accepted_update=i > 0) for i, value in enumerate(lengths)]
    assert results == [False, False, False, stop]
    assert window.audit()['cumulative_improvement_m'] == pytest.approx(lengths[0] - min(lengths))


def test_large_window_improvement_does_not_hide_a_later_plateau():
    window = FeasibleLengthWindow()
    for i, value in enumerate((100., 98., 97.8, 97.6)):
        assert not window.observe(value, feasible=True, accepted_update=i > 0)
    assert window.observe(97.4, feasible=True, accepted_update=True)
    assert window.audit()['cumulative_improvement_m'] == pytest.approx(.6)


def test_repeated_evaluations_do_not_count_and_infeasible_update_resets_window():
    window = FeasibleLengthWindow()
    assert not window.observe(100., feasible=True, accepted_update=False)
    for _ in range(10):
        assert not window.observe(100., feasible=True, accepted_update=False)
    assert window.audit()['consecutive_feasible_updates'] == 0
    assert not window.observe(99.8, feasible=True, accepted_update=True)
    assert not window.observe(99.6, feasible=True, accepted_update=True)
    assert not window.observe(99.4, feasible=False, accepted_update=True)
    for value in (99.2, 99., 98.8):
        assert not window.observe(value, feasible=True, accepted_update=True)
    assert window.observe(98.6, feasible=True, accepted_update=True)


class RedundantLengthProblem:
    """A bounded length degree of freedom with already closed terminal geometry."""
    position_tol = .5
    angle_tol = np.array([.5, .5])
    segment_types = ['straight']
    arc_segment_model = 'minimum_curvature'

    def __init__(self, metres_per_unit=4., scale=100., feasible=True):
        self.metres_per_unit = metres_per_unit
        self.scale = scale
        self.is_feasible = feasible
        self.cfg = {'solver': {'maxiter': 20, 'max_seconds_per_run': 5}}
        self.settings = {'optimization_target_radius_m': .5}

    def unpack(self, z):
        return np.array([[0., 0., 10. + self.metres_per_unit*z[0]]])

    def evaluate(self, z):
        return {'physical': self.unpack(z), 'position_error': np.zeros(3), 'angle_errors': np.zeros(2),
                'g': np.array([1. if self.is_feasible else -1.])}

    def check(self, z, **kwargs):
        return {'feasible': bool(self.is_feasible and 0 <= z[0] <= 1)}


def test_generic_eci_stops_after_three_accepted_feasible_updates_and_retains_shortest():
    problem = RedundantLengthProblem()
    result = slsqp_eci._solve_generic_eci(problem, np.array([.8]), 5., 20)
    assert result['termination'] == 'feasible_length_tolerance'
    assert len(result['history']) == 4  # Baseline and three accepted updates.
    assert result['length_stability']['cumulative_improvement_m'] == pytest.approx(.6)
    assert problem.unpack(result['x'])[0, 2] == pytest.approx(12.6)
    assert all(row['feasible'] for row in result['history'])


def test_generic_eci_does_not_stop_for_small_changes_until_feasible():
    problem = RedundantLengthProblem(feasible=False)
    result = slsqp_eci._solve_generic_eci(problem, np.array([.8]), 5., 5)
    assert result['termination'] != 'feasible_length_tolerance'
    assert not any(row['feasible'] for row in result['history'])
    assert result['length_stability']['consecutive_feasible_updates'] == 0


def test_generic_eci_keeps_optimizing_when_three_updates_shorten_more_than_one_metre():
    problem = RedundantLengthProblem(metres_per_unit=20.)
    result = slsqp_eci._solve_generic_eci(problem, np.array([.8]), 5., 5)
    assert result['termination'] == 'max_iterations'
    assert result['length_stability']['cumulative_improvement_m'] == pytest.approx(3.)


def test_endpoint_branch_uses_metres_even_with_a_scaled_objective(monkeypatch):
    class Chart:
        def __init__(self, problem, x0, *args):
            self.problem = problem
            self.y0 = x0.copy()
            self.calls = 0

        def project(self, y):
            return np.clip(y, 0., 1.)

        def decode(self, y):
            self.calls += 1
            return y.copy(), float(self.problem.unpack(y)[:, 2].sum()/self.problem.scale)

        def gradient(self, y):
            return np.array([self.problem.metres_per_unit/self.problem.scale])

    monkeypatch.setattr(slsqp_eci, 'EndpointChart', Chart)
    problem = RedundantLengthProblem()
    result = slsqp_eci.solve_endpoint_chart(problem, np.array([.8]), max_seconds=5., maxiter=20, gradient_mode='implicit')
    assert result['termination'] == 'feasible_length_tolerance'
    assert len(result['history']) == 4
    assert result['length_stability']['cumulative_improvement_m'] == pytest.approx(.48)
    assert problem.unpack(result['x'])[0, 2] == pytest.approx(12.72)


def test_length_termination_propagates_through_dispatch_but_final_failure_rejects_it():
    problem = RedundantLengthProblem()
    controls, report = dispatch(problem, [np.array([.8])], 'SLSQP_ECI')
    assert report['selected_candidate_termination'] == 'feasible_length_tolerance'
    result = _solver_outcome(report, problem.check(controls)['feasible'], problem.cfg['solver'])
    assert result['solver_converged'] and result['status'] == 'SUCCESS'
    assert result['stop_reason'] == 'FEASIBLE_LENGTH_TOLERANCE'
    result['trajectory'] = [dict(md=100., north=0., east=0., tvd=99.9, inclination=89., azimuth=0.)]
    audit_result(result, Target(kind='CIRCLE', tvd=100., radius_m=100.), {}, .5)
    assert not result['feasible_solution'] and not result['solver_converged']
    assert result['stop_reason'] == 'FINAL_CONSTRAINT_REVIEW_FAILED'


def test_all_native_solver_stopping_options_relax_without_changing_feasibility_tolerances():
    from wellpath.optimization.runner import ALGORITHM_BUILDERS
    original = {'algorithm_options': {'SLSQP': {'ftol': 1e-9, 'eps': 1e-8},
                                     'COBYLA': {'catol': 1e-10}, 'COBYQA': {'feasibility_tol': 1e-10}}}
    before = deepcopy(original)
    cfg = engineering_solver_options(original)
    assert original == before
    expected = {'SLSQP': ['ftol'], 'trust-constr': ['gtol', 'xtol', 'barrier_tol'],
                'COBYLA': ['tol'], 'COBYQA': ['final_tr_radius']}
    for method, keys in expected.items():
        kwargs = ALGORITHM_BUILDERS[method](RedundantLengthProblem(), cfg, lambda z: np.ones(1), np.ones(1), cfg['algorithm_options'][method])
        assert all(kwargs['options'][key] == .01 for key in keys)
    assert cfg['algorithm_options']['SLSQP']['eps'] == 1e-8
    assert cfg['algorithm_options']['COBYLA']['catol'] == 1e-10
    assert cfg['algorithm_options']['COBYQA']['feasibility_tol'] == 1e-10
    assert engineering_solver_options({'algorithm_options': {'SLSQP': {'ftol': .1}}})['algorithm_options']['SLSQP']['ftol'] == .1


def _reporting_native_runner(problem, starts, method):
    result = minimize(lambda z: float(problem.unpack(z)[:, 2].sum()/problem.scale), starts[0],
                      method=method, jac=lambda z: np.array([problem.metres_per_unit/problem.scale]),
                      callback=lambda z, *args: None)
    check = problem.check(result.x)
    run = dict(solver_success=result.success, raw_candidate_controls_normalized=result.x.tolist(),
               retained_candidate_controls_normalized=result.x.tolist(), fine_check=check)
    return result.x, {'runs': [run]}


@pytest.mark.parametrize('method', ['SLSQP', 'trust-constr', 'COBYLA', 'COBYQA'])
def test_native_solver_callback_stops_only_after_three_accepted_feasible_changes(monkeypatch, method):
    from app.tasks.replanning.algorithms.native_stopping import solve
    problem = RedundantLengthProblem()
    visited = []

    def numerical_iterations(objective, x0, *, callback, jac, **kwargs):
        assert objective(x0) == pytest.approx(13.2)  # Actual metres, not 0.132.
        assert jac(x0) == pytest.approx([4.])
        for value in (.8, .8, .75, .75, .7, .65, .6):
            visited.append(value)
            # Objective/derivative trials must not advance the accepted window.
            objective(np.array([value+.001]))
            callback(np.array([value]), *([OptimizeResult()] if method == 'trust-constr' else []))
        raise AssertionError('Three accepted feasible changes should stop refinement')

    monkeypatch.setitem(_reporting_native_runner.__globals__, 'minimize', numerical_iterations)
    controls, report = solve(problem, [np.array([.8])], method, _reporting_native_runner)
    assert visited == [.8, .8, .75, .75, .7, .65]
    assert controls == pytest.approx([.65])
    assert report['selected_candidate_solver_success']
    assert report['selected_candidate_termination'] == 'feasible_length_tolerance'
    assert report['runs'][0]['length_stability']['cumulative_improvement_m'] == pytest.approx(.6)
    assert _reporting_native_runner.__globals__['minimize'] is numerical_iterations


def test_coarse_slsqp_stop_restores_business_target_tolerance_before_returning():
    from app.shared.trajectory.min_curvature import minimum_curvature_increment
    from app.tasks.replanning.trajectory_planning import SteeringState, plan_trajectory
    point = minimum_curvature_increment(30, 10, 0, 10, 0)[0]
    result = plan_trajectory(SteeringState(0, 0, 0, 0, 10, 0),
                             Target(north=point[0], east=point[1], tvd=point[2]),
                             solver='SLSQP', native_options={'trajectory_mode': 'arc', 'n_segments': 1},
                             max_iterations=100).to_dict()
    assert result['feasible_solution'] and result['solver_converged']
    assert result['target_error'] <= .5
    assert result['solver_metadata']['constraint_audit']['feasible']
    assert result['solver_metadata']['report']['runs'][0]['feasibility_restored']
