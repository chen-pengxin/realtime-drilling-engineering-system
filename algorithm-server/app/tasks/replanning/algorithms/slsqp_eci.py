"""Endpoint-eliminated optimizer for the existing MC arc/straight/arc model.

This is an optimization coordinate chart, not a different trajectory geometry.
Curvature stays a variable; the terminal position and attitude tolerances are
parameterized explicitly.  All accepted steps pass the unchanged full oracle.
"""

from __future__ import annotations

import time
from collections import OrderedDict

import numpy as np
from scipy.optimize import root

from wellpath.geometry.arc import angles, local_basis, tangent
from .stopping import FeasibleLengthWindow, LENGTH_TERMINATION, OPTIMIZATION_TOLERANCE


class EndpointChart:
    def __init__(self, problem, x0, pose_guard_m=0., angle_guard_deg=0., pose_relax_m=0.):
        if problem.segment_types != ["arc", "straight", "arc"]:
            raise ValueError("Endpoint chart currently requires arc/straight/arc")
        if problem.arc_segment_model != "minimum_curvature":
            raise ValueError("Endpoint chart is for the unchanged minimum-curvature kernel")
        if np.any(problem.width[[0,2],0]<=0):
            raise ValueError("Endpoint chart requires independent arc curvatures")
        self.problem = problem
        e = problem.evaluate(x0)
        middle = e["records"][1][1]
        inc, azi = angles(middle)
        self.root_seed = np.r_[np.deg2rad([inc, azi]), e["physical"][1, 2]]
        self.pose_relax_m = float(pose_relax_m)
        if self.pose_relax_m < 0:
            raise ValueError("pose_relax_m must be nonnegative")
        self.radius = problem.settings["optimization_target_radius_m"] + self.pose_relax_m
        self.angle_tol = np.asarray(problem.angle_tol, float)
        self.ball_limit = 1-float(pose_guard_m)/self.radius
        self.angle_limit = 1-float(angle_guard_deg)/self.angle_tol
        if self.ball_limit <= 0 or np.min(self.angle_limit) <= 0:
            raise ValueError("Numerical guards must be smaller than target tolerances")
        self.y0 = np.r_[(e["physical"][[0, 2], 0]-problem.lower[[0, 2], 0]) /
                       problem.width[[0, 2], 0], e["position_error"]/self.radius,
                       e["angle_errors"]/self.angle_tol]
        self.calls = 0
        self.cache = {}
        self.states = {}

    def project(self, y):
        y = np.array(y, float)
        y[:2] = np.clip(y[:2], 0, 1)
        y[5:] = np.clip(y[5:], -self.angle_limit, self.angle_limit)
        y[2:5] /= max(1., np.linalg.norm(y[2:5])/self.ball_limit)
        return y

    def decode(self, y):
        key = np.asarray(y, float).tobytes()
        if key in self.cache:
            return self.cache[key]
        self.calls += 1
        p = self.problem
        dls = p.lower[[0, 2], 0] + np.asarray(y[:2])*p.width[[0, 2], 0]
        curv = np.deg2rad(dls)/30
        if np.min(curv) < 1e-8:
            raise ValueError("Chart singular near zero curvature")
        ti = p.cfg["target"]["inclination_deg"] + y[5]*self.angle_tol[0]
        ta = p.cfg["target"]["azimuth_deg"] + y[6]*self.angle_tol[1]
        te = tangent(ti, ta)
        displacement = p.pt + self.radius*y[2:5] - p.p0

        def components(v):
            t = np.array([np.sin(v[0])*np.cos(v[1]), np.sin(v[0])*np.sin(v[1]),
                          np.cos(v[0])])
            beta = np.array([np.arccos(np.clip(p.t0@t, -1, 1)),
                             np.arccos(np.clip(t@te, -1, 1))])
            factors = np.tan(beta/2)/curv
            delta = factors[0]*(p.t0+t) + v[2]*t + factors[1]*(t+te)
            return delta, t, beta

        solution = root(lambda v: (components(v)[0]-displacement)/p.scale,
                        self.root_seed, method="hybr", options={"xtol": 1e-10})
        delta, t, beta = components(solution.x)
        if np.linalg.norm(delta-displacement) > 1e-6 or solution.x[2] <= 0:
            raise ValueError("Endpoint shooting branch did not close")
        physical = np.zeros((3, 3))
        for j, (start, end) in enumerate(((p.t0, t), (t, te))):
            if beta[j] < 1e-8 or beta[j] >= np.pi-1e-6:
                raise ValueError("Singular short circular arc")
            normal = (end-np.cos(beta[j])*start)/np.sin(beta[j])
            ea, ep = local_basis(start)
            w = np.rad2deg(np.arctan2(normal@ep, normal@ea))
            physical[2*j] = dls[j], w, beta[j]/curv[j]
        physical[1, 2] = solution.x[2]
        x = p.pack(physical)
        self.cache[key] = x, float(physical[:, 2].sum()/p.scale)
        self.states[key] = solution.x.copy(), t.copy(), beta.copy(), curv.copy(), te.copy(), dls.copy()
        return self.cache[key]


    def gradient(self, y):
        """Differentiate the same closed trajectory using the implicit function theorem.

        For F(v,y)=0, v=(middle inclination, middle azimuth, straight length),
        dv/dy=-F_v^{-1} F_y.  No perturbed trajectory roots or collision calls
        enter this derivative.  A singular closure must be reported, not hidden
        as a zero derivative.
        """
        self.decode(y)
        p = self.problem
        v, t, beta, curv, te, dls = self.states[np.asarray(y, float).tobytes()]
        si, ci, sa, ca = np.sin(v[0]), np.cos(v[0]), np.sin(v[1]), np.cos(v[1])
        tangent_angles = np.array([[ci*ca, -si*sa], [ci*sa, si*ca], [-si, 0.]])
        cosines = np.array([p.t0@t, te@t])
        denominators = 1-cosines*cosines
        if np.min(denominators) <= 1e-14:
            raise ValueError("Implicit gradient singular at a degenerate circular arc")
        factors = np.tan(beta/2)/curv
        da_dc, db_dc = -factors/denominators
        delta_t = ((factors.sum()+v[2])*np.eye(3)
                   + np.outer(p.t0+t, da_dc*p.t0)
                   + np.outer(t+te, db_dc*te))
        Fv = np.column_stack((delta_t@tangent_angles, t))
        if np.linalg.cond(Fv) > 1e12:
            raise ValueError("Implicit endpoint closure Jacobian is ill conditioned")
        Fy = np.zeros((3, 7))
        ratios = p.width[[0, 2], 0]/dls
        Fy[:, 0] = -factors[0]*ratios[0]*(p.t0+t)
        Fy[:, 1] = -factors[1]*ratios[1]*(t+te)
        Fy[:, 2:5] = -self.radius*np.eye(3)
        inc = np.deg2rad(p.cfg["target"]["inclination_deg"] + y[5]*self.angle_tol[0])
        azi = np.deg2rad(p.cfg["target"]["azimuth_deg"] + y[6]*self.angle_tol[1])
        te_angles = np.array([[np.cos(inc)*np.cos(azi), -np.sin(inc)*np.sin(azi)],
                              [np.cos(inc)*np.sin(azi), np.sin(inc)*np.cos(azi)],
                              [-np.sin(inc), 0.]])*np.deg2rad(self.angle_tol)
        Fy[:, 5:7] = (factors[1]*np.eye(3)+np.outer(t+te, db_dc*t))@te_angles
        implicit_v = -np.linalg.solve(Fv, Fy)
        length_t = -p.t0/(curv[0]*np.sqrt(denominators[0]))-te/(curv[1]*np.sqrt(denominators[1]))
        Lv = np.r_[length_t@tangent_angles, 1.]
        Ly = np.zeros(7)
        Ly[:2] = -beta/curv*ratios
        Ly[5:7] = -(t@te_angles)/(curv[1]*np.sqrt(denominators[1]))
        return (Ly+Lv@implicit_v)/p.scale


def solve_endpoint_chart(problem, x0, max_seconds=60., maxiter=300,
                         pose_guard_m=0., angle_guard_deg=0., pose_relax_m=0.,
                         constraint_tol=1e-10, gradient_mode="finite_difference"):
    if gradient_mode not in ("finite_difference", "implicit"):
        raise ValueError("Unknown endpoint gradient mode")
    start = time.perf_counter()
    deadline = start+max_seconds
    chart = EndpointChart(problem, x0, pose_guard_m, angle_guard_deg, pose_relax_m)
    y = chart.project(chart.y0)
    history = []
    best, bestf = np.array(x0, float), np.inf
    alpha = 1.
    status = "max_iterations"
    full_calls, evaluation_seconds = 0, 0.
    length_window = FeasibleLengthWindow()

    constraint_cache=OrderedDict()
    cache_bytes=0
    def full(x):
        nonlocal full_calls, evaluation_seconds,cache_bytes
        key=np.asarray(x,dtype=float).tobytes()
        if key in constraint_cache:
            constraint_cache.move_to_end(key)
            return {'g':constraint_cache[key]}
        t = time.perf_counter()
        e = problem.evaluate(x)
        evaluation_seconds += time.perf_counter()-t
        full_calls += 1
        g=np.array(e['g'],copy=True)
        if g.nbytes<=8*1024*1024:
            constraint_cache[key]=g;cache_bytes+=g.nbytes
            while cache_bytes>8*1024*1024:
                _,old=constraint_cache.popitem(last=False);cache_bytes-=old.nbytes
        return {'g':g}

    previous = None
    for it in range(maxiter):
        if time.perf_counter() > deadline:
            status = "timeout_not_converged"
            break
        try:
            x, f = chart.decode(y)
        except ValueError:
            status = "chart_failure"
            break
        e = full(x)
        feasible = np.min(e["g"]) >= -constraint_tol and np.min(x) >= -1e-10 and np.max(x) <= 1+1e-10
        if feasible and f < bestf:
            best, bestf = x.copy(), f
        length_stable = length_window.observe(f*problem.scale, feasible=feasible, accepted_update=it > 0)
        if length_stable:
            history.append(dict(iteration=it, length_m=f*problem.scale,
                                elapsed_seconds=time.perf_counter()-start,
                                projected_gradient=None, feasible=True,
                                length_stability=length_window.audit()))
            status = LENGTH_TERMINATION
            break
        if gradient_mode == "implicit":
            try:
                grad = chart.gradient(y)
            except ValueError:
                status = "implicit_gradient_singular_not_converged"
                break
        else:
            grad = np.zeros(7)
            h = 1e-4
            for j in range(7):
                lo, hi = y.copy(), y.copy()
                lo[j] -= h
                hi[j] += h
                try:
                    grad[j] = (chart.decode(hi)[1]-chart.decode(lo)[1])/(2*h)
                except ValueError:
                    grad[j] = 0.
        if previous is not None:
            oldy, oldgrad = previous
            dy, dg = y-oldy, grad-oldgrad
            if dy@dg > 1e-14:
                alpha = float(np.clip(dy@dy/(dy@dg), .1, 1e5))
        projected_norm = float(np.linalg.norm(chart.project(y-grad)-y, np.inf))
        history.append(dict(iteration=it, length_m=f*problem.scale,
                            elapsed_seconds=time.perf_counter()-start,
                            projected_gradient=projected_norm, feasible=bool(feasible)))
        if feasible and projected_norm < OPTIMIZATION_TOLERANCE:
            status = "projected_gradient_tolerance"
            break
        accepted = False
        for _ in range(20):
            candidate = chart.project(y-alpha*grad)
            try:
                cx, cf = chart.decode(candidate)
                ce = full(cx)
                good = (np.min(ce["g"]) >= -constraint_tol and np.min(cx) >= -1e-10
                        and np.max(cx) <= 1+1e-10)
            except ValueError:
                good = False
            if good and cf <= f+1e-4*float(grad@(candidate-y)):
                previous = y.copy(), grad.copy()
                y, accepted = candidate, True
                break
            alpha *= .5
        if not accepted:
            status = "line_search_stalled_not_converged"
            break
    # Keep both the best feasible archive and the actual last decoded
    # generation.  Research comparisons must report the latter when no
    # feasible point was found, rather than silently returning x0.
    final_x = np.asarray(x, float) if "x" in locals() else np.asarray(x0, float)
    return dict(x=best, final_x=final_x, history=history, elapsed_seconds=time.perf_counter()-start,
                termination=status, full_evaluations=full_calls,
                evaluation_seconds=evaluation_seconds, shooting_evaluations=chart.calls,
                pose_guard_m=pose_guard_m, angle_guard_deg=angle_guard_deg,
                pose_relax_m=pose_relax_m, constraint_tol=constraint_tol,
                gradient_mode=gradient_mode, length_stability=length_window.audit())


def _solve_generic_eci(problem, x0, max_seconds, maxiter):
    """Layout/model-independent ECI fallback.

    This keeps the ECI idea—terminal residual correction plus projected length
    descent—but obtains rollout and finite-difference Jacobians only through
    the generic planning problem interface. It therefore supports arbitrary
    segment counts, generated layouts and both geometry kernels.
    """
    start = time.perf_counter()
    x = np.clip(np.asarray(x0, dtype=float), 0.0, 1.0)
    best = x.copy(); best_length = float("inf")
    history = []; evaluations = 0; status = "max_iterations"; damping = 1e-5
    length_window = FeasibleLengthWindow()
    accepted_update = False
    position_tol = np.asarray(getattr(problem, "position_tol", 0.5), dtype=float)
    angle_tol = np.asarray(getattr(problem, "angle_tol", [0.5, 0.5]), dtype=float)
    if position_tol.ndim == 0:
        position_tol = np.full(3, float(position_tol))

    def evaluate(z):
        nonlocal evaluations
        evaluations += 1
        return problem.evaluate(np.clip(z, 0.0, 1.0))

    def residual(e):
        return np.r_[np.asarray(e["position_error"], float) / np.maximum(position_tol, 1e-9),
                     np.asarray(e["angle_errors"], float) / np.maximum(angle_tol, 1e-9)]

    def length(z, e=None):
        return float(np.sum((e if e is not None else evaluate(z))["physical"][:, 2]))

    def jacobian(fn, z, step=2e-5):
        J = np.zeros((len(np.atleast_1d(fn(z))), len(z)))
        for j in range(len(z)):
            h = min(step, max(1e-6, 0.5*z[j]), max(1e-6, 0.5*(1-z[j])))
            lo, hi = z.copy(), z.copy(); lo[j] = max(0, z[j]-h); hi[j] = min(1, z[j]+h)
            if hi[j] > lo[j]:
                J[:, j] = (np.atleast_1d(fn(hi))-np.atleast_1d(fn(lo)))/(hi[j]-lo[j])
        return J

    for iteration in range(int(maxiter)):
        if time.perf_counter()-start >= max_seconds:
            status = "timeout_not_converged"; break
        e = evaluate(x); r = residual(e); g = np.asarray(e["g"], float)
        f = length(x, e); feasible = bool(problem.check(x)["feasible"])
        if feasible and f < best_length:
            best, best_length = x.copy(), f
        length_stable = length_window.observe(f, feasible=feasible, accepted_update=accepted_update)
        accepted_update = False
        if length_stable:
            history.append(dict(iteration=iteration, elapsed_seconds=time.perf_counter()-start,
                                length_m=f, endpoint_residual=float(np.linalg.norm(r)),
                                maximum_constraint_violation=float(max(0.0, -g.min(initial=0.0))),
                                feasible=True, projected_step=None, length_stability=length_window.audit()))
            status = LENGTH_TERMINATION
            break
        Jr = jacobian(lambda q: residual(evaluate(q)), x)
        gram = Jr @ Jr.T + damping*np.eye(Jr.shape[0])
        correction = -Jr.T @ np.linalg.solve(gram, r)
        grad = np.zeros_like(x)
        for j in range(len(x)):
            h = min(2e-5, max(1e-6, 0.5*x[j]), max(1e-6, 0.5*(1-x[j])))
            lo, hi = x.copy(), x.copy(); lo[j] = max(0, x[j]-h); hi[j] = min(1, x[j]+h)
            grad[j] = (length(hi)-length(lo))/max(hi[j]-lo[j], 1e-12)
        null_grad = grad - Jr.T @ np.linalg.solve(gram, Jr @ grad)
        direction = correction - 0.05*null_grad/max(np.linalg.norm(null_grad), 1.0)
        direction *= min(1.0, 0.25/max(np.linalg.norm(direction, np.inf), 1e-12))
        violation = float(np.sum(np.maximum(-g, 0.0)**2))
        merit = f/max(problem.scale, 1.0) + 10.0*float(r@r) + 10.0*violation
        history.append(dict(iteration=iteration, elapsed_seconds=time.perf_counter()-start,
                            length_m=f, endpoint_residual=float(np.linalg.norm(r)),
                            maximum_constraint_violation=float(max(0.0, -g.min(initial=0.0))),
                            feasible=feasible, projected_step=float(np.linalg.norm(direction, np.inf))))
        if feasible and np.linalg.norm(direction, np.inf) < OPTIMIZATION_TOLERANCE:
            status = "projected_gradient_tolerance"; break
        accepted = False
        for alpha in (1.0, .5, .25, .125, .0625, .03125, .015625):
            candidate = np.clip(x+alpha*direction, 0.0, 1.0)
            ce = evaluate(candidate); cr = residual(ce); cg = np.asarray(ce["g"], float)
            cm = length(candidate, ce)/max(problem.scale, 1.0) + 10.0*float(cr@cr) + 10.0*float(np.sum(np.maximum(-cg,0)**2))
            if cm < merit - 1e-8:
                x = candidate; accepted = accepted_update = True; break
        if not accepted:
            damping *= 10.0
            if damping > 1e4:
                status = "line_search_stalled_not_converged"; break
    return dict(x=best, final_x=x.copy(), history=history,
                elapsed_seconds=time.perf_counter()-start, termination=status,
                full_evaluations=evaluations, shooting_evaluations=0,
                evaluation_seconds=0.0, gradient_mode="generic_projection",
                length_stability=length_window.audit())


def solve(problem, starts, *, max_seconds=None, maxiter=None):
    """Run ECI as a production algorithm adapter.

    The analytic endpoint chart is used when the configured problem is the
    original three-segment minimum-curvature case. All other segment layouts,
    segment counts and geometry kernels use the generic ECI projection
    iteration through the same planning-problem interface. ``x`` in the
    returned tuple is the best independently feasible ECI candidate; if no
    feasible candidate was found, the raw last state is returned and the
    report marks the run as unverified.
    """
    import time
    import numpy as np

    if not starts:
        return None, dict(algorithm="ECI", status="no_initial_point",
                          solver_success=False, solver_converged=False,
                          optimization_seconds=0.0, validation_seconds=0.0,
                          global_optimum_proven=False, runs=[])
    cfg = problem.cfg.get("solver", {})
    budget = float(max_seconds if max_seconds is not None else
                   cfg.get("max_seconds_by_algorithm", {}).get("ECI",
                   cfg.get("max_seconds_per_run", 60.0)))
    iterations = int(maxiter if maxiter is not None else
                     cfg.get("algorithm_options", {}).get("ECI", {}).get("maxiter", 300))
    overall = time.perf_counter()
    runs = []
    best = None
    best_length = float("inf")
    for index, start in enumerate(starts):
        run_start = time.perf_counter()
        z_start = np.asarray(start, dtype=float)
        chart_supported = (
            getattr(problem, "segment_types", None) == ["arc", "straight", "arc"]
            and getattr(problem, "arc_segment_model", None) == "minimum_curvature"
            and np.all(problem.width[[0,2],0]>0)
        )
        if chart_supported:
            result = solve_endpoint_chart(problem, z_start,
                                           max_seconds=budget, maxiter=iterations,
                                           gradient_mode="implicit",
                                           constraint_tol=1e-10)
        else:
            result = _solve_generic_eci(problem, z_start, budget, iterations)
        # Prefer the feasible archive.  If it is empty, expose the raw decoded
        # state instead of silently returning the input point.
        candidate = np.asarray(result["x"], dtype=float)
        check = problem.check(candidate, dense=True)
        source = "best_feasible_archive"
        if not check["feasible"]:
            candidate = np.asarray(result["final_x"], dtype=float)
            check = problem.check(candidate, dense=True)
            source = "last_decoded_state"
        length = float(np.sum(problem.unpack(candidate)[:, 2]))
        if check["feasible"] and length < best_length:
            best, best_length = candidate.copy(), length
        runs.append(dict(
            run=index + 1,
            solver_success=bool(result["termination"] in ("projected_gradient_tolerance", LENGTH_TERMINATION)),
            solver_converged=bool(result["termination"] in ("projected_gradient_tolerance", LENGTH_TERMINATION)),
            message=result["termination"],
            iterations=len(result.get("history", [])),
            objective_calls=int(result.get("full_evaluations", 0)),
            shooting_evaluations=int(result.get("shooting_evaluations", 0)),
            elapsed_seconds=float(time.perf_counter() - run_start),
            validation_seconds=0.0,
            selected_source=source,
            raw_candidate_controls_normalized=np.asarray(result["final_x"]).tolist(),
            retained_candidate_controls_normalized=np.asarray(candidate).tolist(),
            history=result.get("history", []),
            length_stability=result.get("length_stability"),
            check=check,
        ))
    if best is None:
        best = np.asarray(runs[-1]["retained_candidate_controls_normalized"], dtype=float)
    final_check = problem.check(best, dense=True)
    return best, dict(
        algorithm="ECI",
        status="feasible_design" if final_check["feasible"] else "no_verified_feasible_design",
        selected_candidate=("ECI feasible archive" if final_check["feasible"] else "ECI last decoded state"),
        solver_success=any(r["solver_success"] for r in runs),
        solver_converged=any(r["solver_converged"] for r in runs),
        selected_candidate_solver_success=bool(final_check["feasible"]),
        runs=runs,
        initial_total_length_m=float(np.sum(problem.unpack(starts[0])[:, 2])),
        final_total_length_m=float(np.sum(problem.unpack(best)[:, 2])),
        optimization_seconds=float(sum(r["elapsed_seconds"] for r in runs)),
        validation_seconds=0.0,
        algorithm_wall_seconds=float(time.perf_counter() - overall),
        final_check=final_check,
        global_optimum_proven=False,
    )


__all__ = ["EndpointChart", "solve_endpoint_chart", "solve"]
