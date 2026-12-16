"""Enforce absolute inclination and azimuth change rates in the planned interval."""
import types
import numpy as np


def _azimuth_defined(inc):
    horizontal = np.abs(np.sin(np.radians(inc))) >= 1e-7
    return horizontal[:-1] & horizontal[1:]


def _samples(md, inc, azi):
    step = np.diff(md)
    di = np.abs(np.diff(inc)) * 30 / step
    da = np.abs((np.diff(azi) + 180) % 360 - 180) * 30 / step
    defined = _azimuth_defined(inc)
    return di, np.where(defined, da, 0.), defined


def rates(md, inc, azi):
    return _samples(md, inc, azi)[:2]


def install(problem, c, native=False):
    lower = (c.min_inclination_rate_deg_per_30m, c.min_azimuth_rate_deg_per_30m)
    upper = (c.max_inclination_rate_deg_per_30m, c.max_azimuth_rate_deg_per_30m)
    problem._application_rate_limits = upper
    if not any(lower) and all(limit is None for limit in upper):
        return
    from wellpath.anticollision.engine import path_at
    original = problem.evaluate
    original_check = problem.check

    def evaluate(self, z, collision_cells=None):
        e = original(z, collision_cells)
        if e.get('_rate_constraints'):
            return e
        ends = np.cumsum(e['physical'][:, 2])
        starts = np.r_[0., ends[:-1]]
        query = np.unique(np.concatenate([np.linspace(a, b, 25) for a, b in zip(starts, ends)]))
        _, inc, azi = path_at(self, e, query)
        # Also review the actual output grid: subinterval rates can differ
        # between the fixed optimization grid and the output stations.
        output_query = np.unique(np.concatenate([
            np.linspace(a, b, max(2, int(np.ceil((b - a) / c.scan_step)) + 1))
            for a, b in zip(starts, ends)]))
        _, output_inc, output_azi = path_at(self, e, output_query)
        di, da, azimuth_defined = _samples(query, inc, azi)
        out_di, out_da, output_azimuth_defined = _samples(output_query, output_inc, output_azi)
        g, maxima, minima = [], [], []
        feasible = True
        for i, (values, output_values) in enumerate(((di, out_di), (da, out_da))):
            maximum = float(max(values.max(), output_values.max()))
            maxima.append(maximum)
            minimum = None
            if upper[i] is not None:
                limit = upper[i]
                g.extend((limit - values) / limit)
                g.append((limit - float(output_values.max())) / limit)
                feasible = feasible and maximum <= limit + 1e-5
            if lower[i]:
                limit = lower[i]
                scale = max(1., limit)
                defined = azimuth_defined if i else True
                output_defined = output_azimuth_defined if i else True
                output_min = output_values.min(where=output_defined, initial=np.inf)
                minimum = float(min(values.min(where=defined, initial=np.inf), output_min))
                # Undefined azimuth contributes a neutral constraint. Keep
                # the vector size fixed as station counts and attitudes change.
                g.extend(np.where(defined, (values - limit) / scale, 0.))
                g.append((output_min - limit) / scale if np.isfinite(output_min) else 0.)
                feasible = feasible and minimum >= limit - 1e-5
            minima.append(minimum if minimum is not None and np.isfinite(minimum) else None)
        e['g'] = np.r_[e['g'], g]
        e['_rate_constraints'] = True
        e['rate_audit'] = {'maximum_inclination_rate': maxima[0], 'maximum_azimuth_rate': maxima[1],
                           'minimum_inclination_rate': minima[0], 'minimum_azimuth_rate': minima[1],
                           'feasible': bool(feasible and min(g, default=0) >= -1e-6)}
        return e

    def check(self, z, *args, **kwargs):
        result = original_check(z, *args, **kwargs)
        audit = self.evaluate(z)['rate_audit']
        result.update(rate_audit=audit, feasible=bool(result['feasible'] and audit['feasible']))
        return result

    problem.evaluate = types.MethodType(evaluate, problem)
    problem.check = types.MethodType(check, problem)
    problem._cache_z = None
    problem._cache_e = None


def audit_result(result, c):
    rows = result.get('trajectory') or []
    if len(rows) < 2:
        return
    md, inc, azi = (np.array([r[k] for r in rows]) for k in ('md', 'inclination', 'azimuth'))
    di, da, defined = _samples(md, inc, azi)
    defined_azimuth = da[defined]
    failures, audit = [], {}
    for key, name, values, peak in (
        ('inclination', '井斜角变化率', di, float(di.max())),
        ('azimuth', '方位角变化率', defined_azimuth, float(da.max())),
    ):
        lower = getattr(c, f'min_{key}_rate_deg_per_30m')
        upper = getattr(c, f'max_{key}_rate_deg_per_30m')
        minimum = float(values.min()) if values.size else None
        audit.update({f'minimum_{key}_rate_deg_per_30m': minimum, f'maximum_{key}_rate_deg_per_30m': peak,
                      f'{key}_minimum_limit': lower, f'{key}_limit': upper})
        if upper is not None and peak > upper + 1e-5:
            failures.append(f'{name}超过场景上限（实际 {peak:.6g} °/30m，上限 {upper:g} °/30m）')
        if lower is not None and minimum is not None and minimum < lower - 1e-5:
            failures.append(f'{name}低于场景下限（实际 {minimum:.6g} °/30m，下限 {lower:g} °/30m）')
    result['rate_audit'] = {**audit, 'passed': not failures}
    if failures:
        result.update(status='INFEASIBLE', feasible_solution=False, solver_converged=False)
        result.setdefault('constraint_violations', []).extend(failures)
