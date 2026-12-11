"""Infeasible/unfinished output is diagnostic data, never a publishable plan."""
import io
import json
import threading
import time

import pytest

from app.tasks.replanning import execution
from app.tasks.replanning.diagnostics import candidate_reporting, finish_diagnostics
from app.tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState, Target, plan_trajectory


def candidate(error, violation=-1):
    return dict(status='INFEASIBLE', feasible_solution=False, solver_converged=False,
                stop_reason='NO_VERIFIED_FEASIBLE_DESIGN', trajectory=[{'md': 0}, {'md': 10}],
                segments=[{'segment': 1, 'length': 10}], total_length=10, target_error=error,
                constraint_violations=[f'靶心误差 {error} m 超限'], iterations=7,
                solver_metadata={'constraint_audit': {'minimum_scaled_constraint': violation},
                                 'report': {'runs': [{'message': 'Positive directional derivative for linesearch'}]}})


def test_all_infeasible_retains_candidate_metrics_audit_and_each_solver_reason(monkeypatch):
    monkeypatch.setattr(execution, '_ALL_SOLVERS', ('SLSQP', 'SLSQP_ECI', 'COBYLA'))
    def run(payload, *args):
        if payload['solver'] == 'COBYLA':
            raise RuntimeError('linear algebra factorization failed')
        return candidate(12 if payload['solver'] == 'SLSQP_ECI' else 4,
                         -.1 if payload['solver'] == 'SLSQP_ECI' else -.3)
    monkeypatch.setattr(execution, '_run_worker', run)
    result = execution._run_all_algorithms_in_pool({}, 1, time.monotonic()+1, None)
    assert result['selected_solver'] == 'SLSQP_ECI'
    assert result['status'] == 'INFEASIBLE' and not result['feasible_solution']
    assert result['trajectory'] and result['segments'] and result['iterations'] == 7
    assert result['target_error'] == 12 and result['total_length'] == 10
    assert result['diagnostics']['solver_messages']
    algorithms = {r['solver']: r for r in result['diagnostics']['algorithms']}
    assert algorithms['SLSQP']['candidate_available']
    assert 'factorization failed' in algorithms['COBYLA']['failure_reasons'][0]


def test_parallel_deadline_does_not_erase_finished_infeasible_candidate(monkeypatch):
    monkeypatch.setattr(execution, '_ALL_SOLVERS', ('SLSQP', 'COBYLA'))
    def run(payload, *args):
        if payload['solver'] == 'COBYLA':
            time.sleep(.06)
            raise execution.PlanningDeadline('达到最大等待时间')
        return candidate(2)
    monkeypatch.setattr(execution, '_run_worker', run)
    result = execution._run_all_algorithms_in_pool({}, .03, time.monotonic()+.03, None)
    assert result['trajectory'] and result['target_error'] == 2
    assert result['diagnostics']['parallel_deadline_reached']
    assert next(r for r in result['diagnostics']['algorithms'] if r['solver'] == 'COBYLA')['status'] == 'TIMEOUT'


def test_no_candidate_includes_all_errors_without_fabricating_trajectory(monkeypatch):
    monkeypatch.setattr(execution, '_ALL_SOLVERS', ('SLSQP', 'COBYLA'))
    def run(payload, *args):
        raise RuntimeError('numerical error in '+payload['solver'])
    monkeypatch.setattr(execution, '_run_worker', run)
    result = execution._run_all_algorithms_in_pool({}, 1, time.monotonic()+1, None)
    assert result['stop_reason'] == 'NO_CANDIDATE'
    assert not result['trajectory'] and not result['diagnostics']['candidate_available']
    assert all('numerical error' in row['failure_reasons'][0] for row in result['diagnostics']['algorithms'])


def impossible_plan(**overrides):
    arguments = dict(start=SteeringState(100, 0, 0, 100, 10, 0),
                     target=Target(north=20, east=20, tvd=105),
                     constraints=PlanningConstraints(max_segment_length=50), solver='SLSQP',
                     native_options={'trajectory_mode': 'arc', 'n_segments': 1,
                                     'solver': {'initial_search_attempts': 1, 'feasibility_max_nfev': 12}})
    arguments.update(overrides)
    return plan_trajectory(**arguments).to_dict()


def test_real_failed_initializer_returns_checked_candidate_and_exact_constraint_values():
    result = impossible_plan()
    assert result['status'] == 'INFEASIBLE'
    assert not result['feasible_solution'] and not result['solver_converged']
    assert result['trajectory'][0]['md'] == 100
    assert result['segments'][0]['constraint_status'] == 'FAIL'
    assert result['total_length'] > 0 and result['target_error'] > .5
    target = next(row for row in result['diagnostics']['constraints'] if row['code'] == 'TARGET_DISTANCE')
    assert not target['passed'] and target['actual'] == pytest.approx(result['target_error'])
    assert target['limit'] == .5
    assert any('初值' in r for r in result['diagnostics']['failure_reasons'])
    assert not any('分离系数不足' in r or '中心距不足' in r for r in result['constraint_violations'])


def test_geometry_checkpoints_are_explicitly_unverified_and_use_absolute_md():
    checkpoints = []
    with candidate_reporting(checkpoints.append):
        result = impossible_plan()
    assert checkpoints and result['trajectory']
    cp = checkpoints[-1]
    assert cp['trajectory'][0]['md'] == 100
    assert not cp['verification_complete'] and not cp['feasible_solution']
    assert cp['segments'][0]['constraint_status'] == 'UNVERIFIED'


def test_optimizer_exception_retains_checked_candidate_and_original_error(monkeypatch):
    from app.tasks.replanning import trajectory_planning
    def fail(*args):
        raise RuntimeError('factorization of constraint Jacobian failed')
    monkeypatch.setattr(trajectory_planning, 'native_solve_algorithm', fail)
    result = impossible_plan()
    assert result['trajectory'] and not result['feasible_solution']
    assert result['stop_reason'] == 'SOLVER_ERROR'
    assert 'constraint Jacobian failed' in result['diagnostics']['solver_messages'][0]


def test_worker_timeout_preserves_streamed_checkpoint(monkeypatch):
    worker = object.__new__(execution._PersistentWorker)
    worker._lock = threading.Lock()
    cp = candidate(3)
    cp.update(status='TIMEOUT', stop_reason='MAX_WAIT_SECONDS', verification_complete=False)
    lines = iter([json.dumps({'checkpoint': cp})+'\n'])
    class Output:
        def readline(self):
            try:
                return next(lines)
            except StopIteration:
                time.sleep(.08)
                return ''
    class Process:
        stdin = io.StringIO()
        stdout = Output()
        def poll(self): return None
    worker._process = Process()
    monkeypatch.setattr(worker, 'restart', lambda: None)
    result = worker.run({'solver': 'SLSQP'}, .04)
    assert result['trajectory'] and result['target_error'] == 3
    assert result['status'] == 'TIMEOUT' and result['solver_metadata']['actual_solver'] == 'SLSQP'
    assert not result['diagnostics']['verification_complete']


def test_single_worker_failure_is_not_reported_as_constraint_pass():
    result = finish_diagnostics({'status': 'FAILED', 'feasible_solution': False, 'trajectory': [],
                                 'constraint_violations': ['计算进程异常退出']})
    assert result['diagnostics']['failure_reasons']
    assert not result['diagnostics']['candidate_available']


@pytest.mark.parametrize('final_line', ['{"error":"numerical factorization failed"}\n', 'invalid result\n', ''])
def test_worker_failure_preserves_streamed_candidate_without_claiming_timeout(monkeypatch, final_line):
    worker = object.__new__(execution._PersistentWorker)
    worker._lock = threading.Lock()
    cp = candidate(3)
    cp.update(verification_complete=False)
    cp['solver_metadata']['report'] = {}
    lines = iter([json.dumps({'checkpoint': cp})+'\n', final_line])
    class Process:
        stdin = io.StringIO()
        stdout = type('Output', (), {'readline': lambda self: next(lines, '')})()
        def poll(self): return None
    worker._process = Process()
    monkeypatch.setattr(worker, 'restart', lambda: None)
    result = worker.run({'solver': 'SLSQP'}, 1)
    assert result['trajectory'] and result['target_error'] == 3
    assert result['status'] == 'FAILED' and result['stop_reason'] == 'SOLVER_ERROR'
    assert not result['time_limit_reached'] and not result['diagnostics']['verification_complete']
    assert result['diagnostics']['solver_messages']


def test_post_solver_constraint_failure_cannot_still_report_convergence():
    result = candidate(2)
    result.update(solver_converged=True, stop_reason='CONVERGED')
    finish_diagnostics(result)
    assert not result['solver_converged']
    assert result['stop_reason'] == 'FINAL_CONSTRAINT_REVIEW_FAILED'


def test_scene_profile_cannot_replace_selected_upcoming_target():
    from app.tasks.replanning.scenarios import resolve
    selected, audit = resolve(dict(start_md=100, start_north=0, start_east=0, start_tvd=100,
        start_inclination=10, start_azimuth=0, target={'north': 20, 'east': 1, 'tvd': 120},
        target_id=5, target_inclination=30, target_azimuth=20,
        native_options={'trajectory_mode': 'arc', 'n_segments': 1, 'design_adjustment': True, 'scene_selection': 'AUTO',
            'target_selection': {'policy': 'NEAREST_UPCOMING_CONSTRAINED', 'target_id': 5},
            'scenario_profiles': {'DEVIATION': {'target': {'north': 999, 'east': 888, 'tvd': 777, 'inclination': 90},
                'targetConstraints': {'constrainAttitude': True}, 'nativeOptions': {'trajectory_mode': 'arc', 'n_segments': 1}}}}))
    assert selected.target.north == 20 and selected.target.east == 1 and selected.target.tvd == 120
    assert selected.target_inclination == 30 and selected.target_azimuth == 20
    assert selected.target_id == 5 and selected.native_options['target_selection']['target_id'] == 5
