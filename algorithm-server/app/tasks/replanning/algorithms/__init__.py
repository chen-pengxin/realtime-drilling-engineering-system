"""Application-owned solver registry; the installed numerical wheel stays unchanged."""
import sys
from wellpath.optimization import runner

ALGORITHMS=tuple(dict.fromkeys((*runner.ALGORITHMS,'SLSQP_ECI')))


def install():
    if getattr(runner.solve_algorithm,'_drilling_dispatch',False):
        return ALGORITHMS
    native=runner.solve_algorithm

    def solve_algorithm(problem,starts,method):
        if method!='SLSQP_ECI':
            return native(problem,starts,method)
        from .slsqp_eci import solve
        cfg=problem.cfg.get('solver',{})
        options=cfg.get('algorithm_options',{}).get('SLSQP_ECI',cfg.get('algorithm_options',{}).get('ECI',{}))
        seconds=cfg.get('max_seconds_by_algorithm',{}).get('SLSQP_ECI',cfg.get('max_seconds_per_run',30.))
        if not hasattr(problem,'settings'):
            import numpy as np
            tolerance=problem.cfg.get('target',{}).get('position_tolerance_m',.5)
            radius=float(np.min(np.asarray(tolerance,dtype=float)))
            # The ordinary PlanningProblem stores this in its configuration;
            # ReplanningProblem already exposes the supplied settings object.
            # The chart ball stays inside the configured target tolerance.
            problem.settings={'optimization_target_radius_m':min(radius,float(cfg.get('optimization_target_radius_m',radius)))}
        controls,report=solve(problem,starts,max_seconds=float(seconds),maxiter=int(options.get('maxiter',cfg.get('maxiter',300))))
        import numpy as np
        # Feasibility is not convergence. The supplied report marks an
        # archived feasible iterate as successful even when the optimizer
        # stalled; preserve that distinction in the system contract.
        report['selected_candidate_solver_success']=bool(controls is not None and any(
            run.get('solver_converged') and np.asarray(run.get('retained_candidate_controls_normalized',[])).shape==np.asarray(controls).shape and np.allclose(run['retained_candidate_controls_normalized'],controls,rtol=0,atol=1e-10)
            for run in report.get('runs',[])))
        report['algorithm']='SLSQP_ECI'
        report['implementation']='supplied_endpoint_chart_and_generic_eci'
        return controls,report

    solve_algorithm._drilling_dispatch=True
    runner.ALGORITHMS=ALGORITHMS
    runner.solve_algorithm=solve_algorithm
    # The native API binds the public runner at import time. Register the
    # application dispatcher on already-loaded native entrypoints as well.
    for name,module in list(sys.modules.items()):
        if name.startswith('wellpath.') and getattr(module,'solve_algorithm',None) is native:
            module.solve_algorithm=solve_algorithm
    return ALGORITHMS


def dispatch(problem,starts,method):
    install()
    return runner.solve_algorithm(problem,starts,method)
