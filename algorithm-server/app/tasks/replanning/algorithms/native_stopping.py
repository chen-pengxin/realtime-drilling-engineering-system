"""Engineering stopping around the supplied native SciPy solver workflow."""
from types import FunctionType
import time

import numpy as np
from scipy.optimize import OptimizeResult, least_squares

from .stopping import FeasibleLengthWindow, LENGTH_TERMINATION


class _LengthToleranceReached(Exception):
    pass


def solve(problem, starts, method, native):
    """Reuse native budgets, constraints, archives and validation unchanged.

    Each invocation gets its own native function namespace with a wrapped
    minimize entry point. Installed files and shared library globals are never
    changed, so simultaneous calculations cannot exchange callbacks or state.
    """
    minimize = native.__globals__['minimize']
    audits = []

    def engineering_minimize(objective, z0, *, callback, **kwargs):
        window = FeasibleLengthWindow()
        previous = np.asarray(z0).copy()
        best = previous.copy() if problem.check(previous)['feasible'] else None
        best_length = float(problem.unpack(best)[:, 2].sum()) if best is not None else np.inf
        window.observe(best_length, feasible=best is not None, accepted_update=False)
        callbacks = 0
        termination = None
        restoration = {}

        def observe(z, *args):
            nonlocal previous, best, best_length, callbacks, termination
            callback(z, *args)
            callbacks += 1
            controls = np.asarray(z)
            feasible = bool(problem.check(controls)['feasible'])
            length = float(problem.unpack(controls)[:, 2].sum())
            if feasible and length < best_length:
                best, best_length = controls.copy(), length
            changed = not np.array_equal(controls, previous)
            previous = controls.copy()
            if window.observe(length, feasible=feasible, accepted_update=changed):
                termination = LENGTH_TERMINATION
                raise _LengthToleranceReached()

        # Native objectives are divided by the start/target distance. Using
        # metres here prevents ftol=0.01 from declaring a long initial route
        # optimal merely because its scaled objective changes very little.
        scale = float(problem.scale)
        jacobian = kwargs.get('jac')
        if callable(jacobian):
            kwargs['jac'] = lambda z: np.asarray(jacobian(z))*scale
        try:
            try:
                result = minimize(lambda z: objective(z)*scale, z0, callback=observe, **kwargs)
            except _LengthToleranceReached:
                result = OptimizeResult(x=best.copy(), success=True, message=LENGTH_TERMINATION, nit=callbacks)
            # SLSQP's ftol combines optimality and its internal constraint
            # stopping tolerance. Restore the unchanged full constraints if a
            # coarse optimizer stop lands just outside their valid domain.
            # These evaluations use the native tick, so time/evaluation limits
            # still cover this phase. Final dense verification follows below
            # in the supplied runner and in the application planning workflow.
            if result.success and not problem.check(result.x)['feasible']:
                original_controls = np.asarray(result.x).copy()
                started = time.perf_counter()

                def violation(z):
                    objective(z)
                    return np.minimum(np.asarray(problem.evaluate(z)['g']) - 2e-7, 0.)

                restored = least_squares(violation, np.clip(result.x, 0., 1.), bounds=(0., 1.),
                                         max_nfev=problem.cfg.get('solver', {}).get('feasibility_max_nfev', 200),
                                         ftol=1e-10, xtol=1e-10, gtol=1e-10)
                passed = bool(problem.check(restored.x)['feasible'])
                restoration.update(raw_optimizer_controls_normalized=original_controls.tolist(),
                                   feasibility_restored=passed,
                                   feasibility_restore_seconds=time.perf_counter()-started)
                if passed:
                    result.x = restored.x
            return result
        finally:
            audits.append(dict(length_stability=window.audit(), engineering_termination=termination,
                               optimization_objective_units='m', **restoration))

    # A per-call function copy retains the supplied runner's entire workflow
    # without monkey-patching its module or duplicating its implementation.
    scoped_native = FunctionType(native.__code__, {**native.__globals__, 'minimize': engineering_minimize},
                                 native.__name__, native.__defaults__, native.__closure__)
    controls, report = scoped_native(problem, starts, method)
    for run, audit in zip(report.get('runs', []), audits):
        run.update(audit)
        raw = np.asarray(run.get('raw_candidate_controls_normalized', []))
        retained = np.asarray(run.get('retained_candidate_controls_normalized', []))
        run['solver_converged'] = bool(run.get('solver_success') and run.get('fine_check', {}).get('feasible')
                                       and raw.shape == retained.shape and np.allclose(raw, retained, rtol=0, atol=1e-10))
    selected = next((run for run in report.get('runs', []) if controls is not None
                     and run.get('solver_converged')
                     and np.asarray(run['retained_candidate_controls_normalized']).shape == np.asarray(controls).shape
                     and np.allclose(run['retained_candidate_controls_normalized'], controls, rtol=0, atol=1e-10)), None)
    report['selected_candidate_solver_success'] = selected is not None
    report['selected_candidate_termination'] = selected.get('engineering_termination') if selected else None
    report['optimization_objective_units'] = 'm'
    return controls, report
