"""Diffusion proposals followed by R5 implicit-secant ECI and safety feedback."""
import time

import numpy as np

from . import d2eci_core as core
from .slsqp_eci import _solve_generic_eci
from ..initialization import verify


class _BudgetedProblem:
    def __init__(self, problem, oracle):
        self.problem, self.oracle = problem, oracle

    def __getattr__(self, name):
        return getattr(self.problem, name)

    def evaluate(self, z):
        return self.oracle.full(z)

    def check(self, z, **kwargs):
        self.oracle.tick()
        result = self.problem.check(z, **kwargs)
        # Generic ECI checks only its current iterate, while evaluate also
        # sees finite-difference probes and rejected line-search trials.
        self.oracle.last_solver_x = np.asarray(z, float).copy()
        return result


def solve(problem, starts, *, max_seconds=None, maxiter=None):
    cfg = problem.cfg.get('solver', {})
    seconds = float(max_seconds if max_seconds is not None else cfg.get('max_seconds_per_run', 30.))
    iterations = int(maxiter if maxiter is not None else cfg.get('maxiter', 300))
    begin = time.perf_counter()
    runs = []
    best = None
    best_length = np.inf
    best_run = None
    for index, x0 in enumerate(starts):
        oracle = core.Oracle(problem, seconds)
        oracle.maxiter = iterations
        candidate = None
        proposal = {}
        history = []
        status = 'not_started'
        sampling_seconds = 0.
        source = 'generated_candidate'
        try:
            space, y, generated, proposal = core.proposals(
                oracle, np.asarray(x0, float), 5, 'D2ECI', int(cfg['random_seed'])+index)
            sampling_seconds = time.perf_counter()-oracle.begin
            if generated is None:
                status = proposal.get('failure', 'no_valid_generated_candidate')
            elif space.controls:
                oracle.last_solver_x = np.asarray(generated, float).copy()
                refined = _solve_generic_eci(_BudgetedProblem(problem, oracle), generated,
                    max(.001, oracle.deadline-time.perf_counter()), iterations)
                candidate = refined['x']
                history = refined['history']
                status = refined['termination']
                source = 'diffusion_generic_eci'
            else:
                candidate, refined = core.implicit_secant_refine(
                    oracle, space, y, proposal['covariance'], 5)
                history = refined.get('history', [])
                status = refined['termination']
        except core.BudgetStop as error:
            candidate = oracle.last_solver_x
            status = str(error) or 'timeout_not_converged'
            history = oracle.trace
        except (ValueError, np.linalg.LinAlgError) as error:
            status = f'{type(error).__name__}: {error}'
            candidate = oracle.last_solver_x
        # Keep the independently feasible input as an explicit incumbent. A
        # failed proposal is never labelled as an optimized/converged output.
        selected = np.asarray(x0, float)
        check = verify(problem, selected)
        length = float(problem.unpack(selected)[:, 2].sum()) if check['feasible'] else np.inf
        improved = False
        if candidate is not None:
            candidate = np.asarray(candidate, float)
            bounds_ok = bool(np.isfinite(candidate).all() and np.all(candidate >= -1e-10)
                             and np.all(candidate <= 1+1e-10))
            fine = verify(problem, candidate) if bounds_ok else {'feasible': False}
            candidate_length = float(problem.unpack(candidate)[:, 2].sum()) if bounds_ok else np.inf
            if fine['feasible'] and candidate_length <= length:
                selected, check, length = candidate.copy(), fine, candidate_length
                improved = True
        converged = bool(improved and status in ('projected_gradient_tolerance',
                         'reduced_sqp_converged', 'feasible_length_tolerance'))
        run = dict(run=index+1, solver_success=converged, solver_converged=converged,
                   message=status, iterations=len(history), history=history,
                   selected_source=source if improved else 'verified_initial_incumbent',
                   sampling_seconds=sampling_seconds, elapsed_seconds=time.perf_counter()-oracle.begin,
                   objective_calls=oracle.full_calls+oracle.geom_calls,
                   proposal=proposal, random_seed=int(cfg['random_seed'])+index,
                   retained_candidate_controls_normalized=selected.tolist(),
                   raw_candidate_controls_normalized=None if candidate is None else candidate.tolist(),
                   check=check, **oracle.counters())
        runs.append(run)
        if check['feasible'] and length < best_length:
            best, best_length, best_run = selected.copy(), length, run
    if best is None and runs:
        best = np.asarray(runs[-1]['retained_candidate_controls_normalized'])
    final = verify(problem, best) if best is not None else {'feasible': False}
    success = bool(best_run and best_run['solver_converged'] and final['feasible'])
    return best, dict(algorithm='SLSQP_D2ECI',
        implementation='diffusion_r5_implicit_secant_and_safety_feedback',
        status='feasible_design' if final['feasible'] else ('no_initial_point' if not starts else 'no_verified_feasible_design'),
        solver_success=success, solver_converged=success,
        selected_candidate=f"SLSQP_D2ECI run {best_run['run']}" if best_run else None,
        selected_candidate_solver_success=success,
        selected_candidate_termination=best_run['message'] if success else None,
        runs=runs, final_check=final, random_seed=cfg.get('random_seed'),
        optimization_seconds=time.perf_counter()-begin, global_optimum_proven=False)
