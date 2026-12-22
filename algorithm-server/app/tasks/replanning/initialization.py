"""Default direction-closure search with independently verified physical fallback."""
import time
from types import MethodType

import numpy as np
from scipy.optimize import minimize, least_squares
from scipy.stats import qmc
from wellpath.geometry.segments import segment_state
from wellpath.planning.geometry_problem import WellControlProblem

from .direction_closure import DirectionClosure


def install_seed(problem):
    """Match the supplied single-straight seed without patching the wheel."""
    if getattr(problem, '_application_seed', False):
        return
    original = problem.seed

    def seed(self, rng, attempt):
        if 'arc' in self.segment_types or self.cfg.get('initial_controls') is not None:
            return original(rng, attempt)
        length = float(np.clip((self.pt-self.p0)@self.t0,
                               self.lower[:, 2].sum(), self.upper[:, 2].sum()))
        z = np.clip(self.pack([[0., 0., length]]), 1e-7, 1-1e-7)
        if attempt:
            z = (np.clip(z+rng.normal(0, .22, len(z)), 1e-7, 1-1e-7)
                 if attempt % 3 else rng.uniform(.03, .97, len(z)))
        return z

    problem.seed = MethodType(seed, problem)
    problem._application_seed = True


def verify(problem, z):
    if hasattr(problem, 'final_verify'):
        return problem.final_verify(z)['check']
    return problem.check(z, dense=True)


def _unsupported(problem):
    if problem.n < 3 or problem.segment_types.count('arc') < 2:
        return 'insufficient_independent_length_columns'
    if any(problem.width[j, 1] == 0 or problem.width[j, 0] == 0
           for j, kind in enumerate(problem.segment_types) if kind == 'arc'):
        return 'fixed_steering_controls'
    if problem.segment_types == ['arc', 'straight', 'arc']:
        displacement = problem.pt-problem.p0
        matrix = np.column_stack((problem.t0, problem.tt, displacement))
        if np.linalg.matrix_rank(matrix) < 3:
            return 'singular_planar_three_length_chart'
        # Survey rounding leaves micrometre offsets on otherwise planar
        # trajectories. Rank alone treats these as genuinely three-dimensional
        # charts and wastes a full grid scan on an unstable length elimination.
        # Normalize columns so the check is independent of metre/angle scales.
        normalized = matrix/np.maximum(np.linalg.norm(matrix, axis=0), 1e-15)
        if np.linalg.cond(normalized) > 1e8:
            return 'near_singular_planar_three_length_chart'
    return None


def make_initial(problem, fallback):
    """Closure -> broad seeds -> minimax Phase I -> dense verification.

    Degenerate and fixed-control problems retain their physical
    initializer. Every accepted candidate uses the configured full oracle.
    """
    begin = time.perf_counter()
    install_seed(problem)
    log = dict(strategy='direction_closure', method='direction_closure',
               effective_strategy='direction_closure', closure_search_performed=False,
               random_seed=int(problem.cfg['solver']['random_seed']),
               attempts=[], geometry_samples_tested=0, geometry_feasible_candidates=0,
               fallback_initializer_used=False, reference_trajectory_used=False)

    def physical(reason):
        closure_seconds = time.perf_counter()-begin
        physical_started = time.perf_counter()
        starts, original = fallback(problem)
        log.update(status=original['status'], elapsed_seconds=time.perf_counter()-begin,
                   closure_search_seconds=closure_seconds,
                   physical_initialization_seconds=time.perf_counter()-physical_started,
                   effective_strategy='physical_feasibility_search',
                   fallback_initializer_used=True, closure_fallback_reason=reason,
                   fallback=original)
        log['attempts'].extend(original.get('attempts', []))
        return starts, log

    from .horizontal_initialization import verified_starts
    starts, planar_log = verified_starts(problem, verify)
    if planar_log['geometry_samples_tested']:
        log.update(planar_log)
    if starts:
        log.update(status='feasible', elapsed_seconds=time.perf_counter()-begin,
                   closure_search_seconds=time.perf_counter()-begin,
                   physical_initialization_seconds=0.,
                   effective_strategy=('horizontal_position_direction_closure'
                       if abs(problem.pt[2]-problem.p0[2]) < 1e-5 and abs(problem.t0[2]) < 1e-8
                       else 'planar_position_direction_closure'))
        return starts, log
    reason = _unsupported(problem)
    if reason:
        return physical(reason)
    log['closure_search_performed'] = True
    from .surface_start import build_surface_problem
    geometry = build_surface_problem(WellControlProblem, problem.cfg,
                                     np.array_equal(problem.t0, [0., 0., 1.]))
    install_seed(geometry)
    charts = DirectionClosure.charts(geometry)
    seconds = min(120., float(problem.cfg['solver'].get('max_seconds_per_run', 30.)))
    deadline = begin+seconds
    seed = int(problem.cfg['solver']['random_seed'])
    ranking=getattr(problem,'_collision_session',None) if getattr(problem,'data',{}).get('neighbors') else None
    start_radius = 0.
    if ranking is not None:
        from wellpath.anticollision.error_models.propagation import rev0_covariance
        h = problem.history
        propagated = rev0_covariance(h['md'], h['inc'], h['azi'], h['positions'], problem.data['parameters'])
        c0 = propagated['cov'][-1]+np.asarray(problem.settings['start_cov_nev_m2'])
        start_radius = np.sqrt(max(float(np.linalg.eigvalsh(c0)[-1]), 0.))
    pool = []
    ranking_points=[];ranking_indices=[]

    def rank_batch():
        if not ranking_points:return
        scores=ranking.score_candidates(ranking_points,start_radius)
        for index,score in zip(ranking_indices,scores):
            pool[index]=(float(score),*pool[index][1:])
        ranking_points.clear();ranking_indices.clear()
    if charts[0].dim == 2:
        grid = np.array([(i, a) for i in np.arange(charts[0].lower[0], charts[0].upper[0]+1e-9, 2.5)
                         for a in np.arange(0., 360., 3.)])
        points = (grid-charts[0].lower)/(charts[0].upper-charts[0].lower)
    else:
        points = qmc.LatinHypercube(d=charts[0].dim, seed=seed).random(2048)

    # Preserve the original grid and order. Batch only the algebraic bound
    # rejection; all survivors receive the same scalar checks and full oracle.
    candidate_masks = [chart.bounded_candidates(points) for chart in charts]
    log['geometry_batch_rejected'] = 0

    for index, z in enumerate(points):
        if time.perf_counter() >= deadline:
            break
        chart = charts[index % len(charts)]
        log['geometry_samples_tested'] += 1
        if not candidate_masks[index % len(charts)][index]:
            log['geometry_batch_rejected'] += 1
            continue
        try:
            controls, condition = chart.unpack(z)
            if (not np.isfinite(controls).all() or np.any(controls < geometry.lower-1e-9)
                    or np.any(controls > geometry.upper+1e-9)):
                continue
            packed = geometry.pack(controls)
            if not geometry.check(packed)['feasible']:
                continue
        except (ValueError, np.linalg.LinAlgError):
            continue
        score = -float(controls[:, 2].sum())
        if ranking is not None:
            p, t = geometry.p0.copy(), geometry.t0.copy()
            nominal = []
            for d, w, length in controls:
                pp, tv, _ = segment_state(p, t, d, w, np.linspace(0., length, 25), geometry.arc_segment_model)
                nominal.extend(pp); p, t = pp[-1], tv[-1]
            ranking_points.append(nominal);ranking_indices.append(len(pool))
        pool.append((score, chart, z.copy(), packed, condition))
        if len(ranking_points)>=128:rank_batch()
    rank_batch()
    pool.sort(key=lambda item: item[0], reverse=True)
    log['geometry_feasible_candidates'] = len(pool)
    starts = []

    class InitialBudget(Exception):
        pass

    for rank, (_, chart, z, packed, condition) in enumerate(pool[:8], 1):
        if time.perf_counter() >= deadline:
            break
        record = dict(attempt=rank, stage='direction_closure', condition=condition,
                      dependent_length_columns=list(chart.dependent), nfev=0)
        history = []
        check = problem.check(packed)
        size = len(problem.evaluate(packed)['g'])+2*problem.dim

        def constraints(v):
            if time.perf_counter() >= deadline:
                raise InitialBudget()
            try:
                controls, _ = chart.unpack(v)
                x = problem.pack(controls)
                e = problem.evaluate(np.clip(x, 0., 1.))
                return np.r_[e['g'], x, 1-x]
            except (ValueError, np.linalg.LinAlgError):
                return np.full(size, -1e3)

        if not check['feasible']:
            try:
                g = constraints(z)
            except InitialBudget:
                break
            last = np.r_[z, max(0., -g.min())+1e-5]

            def callback(v):
                nonlocal last
                last = np.asarray(v).copy()
                history.append(dict(iteration=len(history), phase_one_slack=float(v[-1])))

            try:
                result = minimize(lambda v: v[-1], last, method='SLSQP',
                                  jac=lambda v: np.r_[np.zeros(chart.dim), 1.],
                                  bounds=[(0., 1.)]*chart.dim+[(0., 1e3)],
                                  constraints={'type':'ineq', 'fun':lambda v: constraints(v[:-1])+v[-1]},
                                  callback=callback, options={'maxiter':200, 'ftol':1e-10})
                z = result.x[:-1]
                record.update(nfev=int(result.nfev), phase_one_message=str(result.message))
            except InitialBudget:
                z = last[:-1]
                record['phase_one_message'] = 'initialization_time_budget'
            try:
                controls, _ = chart.unpack(z)
                packed = problem.pack(controls)
                if np.any(packed < -1e-8) or np.any(packed > 1+1e-8):
                    raise ValueError('closure_control_bounds')
                packed = np.clip(packed, 0., 1.)
                check = problem.check(packed)
            except (ValueError, np.linalg.LinAlgError):
                record.update(accepted=False, history=history)
                log['attempts'].append(record)
                continue
        fine = verify(problem, packed) if check['feasible'] else check
        record.update(coarse_check=check, final_check=fine, accepted=bool(fine['feasible']),
                      normalized_controls=packed.tolist(), history=history)
        log['attempts'].append(record)
        if fine['feasible']:
            starts.append(packed.copy())
            if len(starts) >= problem.cfg['solver'].get('optimization_starts', 1):
                break
    if not starts:
        return physical('closure_search_did_not_produce_verified_start')
    log.update(status='feasible', elapsed_seconds=time.perf_counter()-begin,
               closure_search_seconds=time.perf_counter()-begin, physical_initialization_seconds=0.)
    return starts, log


def native_physical_initial(problem):
    begin = time.perf_counter()
    cfg = problem.cfg
    geometry = WellControlProblem(cfg)
    install_seed(geometry)
    rng = np.random.default_rng(cfg["solver"]["random_seed"])
    log = []
    starts = []
    for attempt in range(cfg["solver"]["initial_search_attempts"]):
        t = time.perf_counter()

        def residual(z):
            e = geometry.evaluate(z)
            return np.r_[
                e["position_error"] / 100.0,
                e["angle_errors"] / 10.0,
                np.minimum(e["g"][: 4 * geometry.n], 0.0) * 10.0,
                np.minimum(e["g"][4 * geometry.n : -5], 0.0) * 10.0,
            ]

        fitted = least_squares(
            residual,
            geometry.seed(rng, attempt),
            bounds=(0.0, 1.0),
            max_nfev=cfg["solver"]["feasibility_max_nfev"],
            ftol=1e-11,
            xtol=1e-11,
            gtol=1e-11,
        )
        geom_seconds = time.perf_counter() - t
        t = time.perf_counter()
        check = problem.check(fitted.x)
        restore_seconds = 0.0
        if not check["feasible"]:
            restore = time.perf_counter()
            restored = least_squares(
                lambda z: np.minimum(problem.evaluate(z)["g"] - 1e-6, 0),
                fitted.x,
                bounds=(0.0, 1.0),
                max_nfev=cfg["solver"]["feasibility_max_nfev"],
                gtol=1e-10,
                ftol=1e-10,
                xtol=1e-10,
            )
            fitted = restored
            check = problem.check(fitted.x)
            restore_seconds = time.perf_counter() - restore
        dense = problem.final_verify(fitted.x) if check["feasible"] else None
        accepted = dense is not None and dense["check"]["feasible"]
        log.append(
            dict(
                attempt=attempt + 1,
                geometric_fit_seconds=geom_seconds,
                restoration_seconds=restore_seconds,
                validation_and_restoration_seconds=time.perf_counter() - t,
                nfev=int(fitted.nfev),
                geometry_check=geometry.check(fitted.x),
                coarse_check=check,
                final_check=None if dense is None else dense["check"],
                normalized_controls=np.asarray(fitted.x, dtype=float).tolist(),
            )
        )
        print(
            f"Initial {attempt + 1}: feasible={accepted}; position={check['position_error_m']:.6g}; SF={check['minimum_sf']:.5f}",
            flush=True,
        )
        if accepted:
            starts.append(fitted.x.copy())
            break
    total = time.perf_counter() - begin
    geometry_seconds = sum(r["geometric_fit_seconds"] for r in log)
    restore_seconds = sum(r["restoration_seconds"] for r in log)
    dense_seconds = sum(
        (r["final_check"] or {}).get("final_verification_seconds", 0.0) for r in log
    )
    return starts, dict(
        elapsed_seconds=total,
        attempts=log,
        timing_breakdown=dict(
            geometric_fit_seconds=geometry_seconds,
            feasibility_restoration_seconds=restore_seconds,
            final_1m_verification_seconds=dense_seconds,
            coarse_constraint_validation_and_control_seconds=max(
                0.0, total - geometry_seconds - restore_seconds - dense_seconds
            ),
        ),
        method="Geometric MC guess -> bounded least_squares for position/attitude/geometric limits -> full-constraint restoration if needed -> independent 1m verification",
        shared_across_algorithms=True,
        status="feasible" if starts else "initial_search_failed_not_proof_of_infeasibility",
    )
