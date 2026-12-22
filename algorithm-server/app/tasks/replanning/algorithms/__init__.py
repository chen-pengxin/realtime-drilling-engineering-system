"""Application-owned solver registry; the installed numerical wheel stays unchanged."""
import sys
from wellpath.optimization import runner

ALGORITHMS=tuple(dict.fromkeys((*runner.ALGORITHMS,'SLSQP_ECI','SLSQP_D2ECI')))


def install():
    if getattr(runner.solve_algorithm,'_drilling_dispatch',False):
        return ALGORITHMS
    native=runner.solve_algorithm

    def solve_algorithm(problem,starts,method):
        if method not in ('SLSQP_ECI','SLSQP_D2ECI'):
            from .stopping import engineering_solver_options
            from .native_stopping import solve
            problem.cfg['solver']=engineering_solver_options(problem.cfg.get('solver'))
            return solve(problem,starts,method,native)
        if method=='SLSQP_D2ECI':
            from .slsqp_d2eci import solve
        else:
            from .slsqp_eci import solve
        cfg=problem.cfg.get('solver',{})
        options=cfg.get('algorithm_options',{}).get(method,cfg.get('algorithm_options',{}).get('ECI',{}))
        seconds=cfg.get('max_seconds_by_algorithm',{}).get(method,cfg.get('max_seconds_per_run',30.))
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
        selected_run=next((run for run in report.get('runs',[]) if controls is not None and
            run.get('solver_converged') and np.asarray(run.get('retained_candidate_controls_normalized',[])).shape==np.asarray(controls).shape and np.allclose(run['retained_candidate_controls_normalized'],controls,rtol=0,atol=1e-10)
            ),None)
        report['selected_candidate_solver_success']=selected_run is not None
        report['selected_candidate_termination']=selected_run.get('message') if selected_run else None
        report['algorithm']=method
        report.setdefault('implementation','supplied_endpoint_chart_and_generic_eci')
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
