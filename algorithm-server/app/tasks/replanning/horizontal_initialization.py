"""Position/direction seeds for horizontal two-arc and three-arc layouts."""
import time

import numpy as np

from .direction_closure import direction_controls


def _shapes(problem):
    heading = np.arctan2(problem.t0[1], problem.t0[0])
    def tangent(turn):
        return np.array([np.cos(heading+turn), np.sin(heading+turn), 0.])
    straight = problem.segment_types[1] == 'straight'
    step = 2.5 if straight else 10.
    maximum = np.rad2deg(problem.theta_max)
    for turn in np.deg2rad(np.arange(-maximum, maximum+.001, step)):
        middle = tangent(turn)
        others = [middle] if straight else [tangent(turn+offset) for offset in np.deg2rad(np.arange(-maximum, maximum+.001, 10.))]
        for last in others:
            incoming, bends, faces, columns = problem.t0, [], [], []
            for kind, outgoing in zip(problem.segment_types, (middle, last, problem.tt)):
                if kind == 'straight':
                    bends.append(0.);faces.append(0.);columns.append(incoming)
                    continue
                bend = np.arccos(np.clip(incoming@outgoing, -1., 1.))
                if not 1e-8 < bend <= problem.theta_max+1e-10:
                    break
                bend, face, column = direction_controls(incoming, outgoing, 'minimum_curvature')
                bends.append(bend);faces.append(face);columns.append(column)
                incoming = outgoing
            if len(bends) == 3:
                yield np.array(bends), faces, np.array(columns)[:, :2].T


def candidates(problem):
    """Leave one length free in the two-dimensional closure equations.

    The ordinary direction chart eliminates three independent lengths and is
    singular for a horizontal path. Here two lengths depend on the third.
    This constructs seeds only; the full safety oracle still accepts them.
    """
    if (problem.segment_types not in (['arc', 'straight', 'arc'], ['arc', 'arc', 'arc'])
            or problem.arc_segment_model != 'minimum_curvature'
            or abs(problem.t0[2]) > 1e-8 or abs(problem.tt[2]) > 1e-8
            or abs(problem.pt[2]-problem.p0[2]) > 1e-5):
        return []
    delta = (problem.pt-problem.p0)[:2]
    result = []
    for bends, faces, matrix in _shapes(problem):
        lower, upper = problem.lower[:, 2].copy(), problem.upper[:, 2].copy()
        for index, kind in enumerate(problem.segment_types):
            if kind == 'straight':
                continue
            maximum = min(problem.max_dls, problem.upper[index, 0])
            if maximum <= 0:
                upper[index] = -1
                continue
            lower[index] = max(lower[index], np.rad2deg(bends[index])*30/maximum)
            if problem.lower[index, 0] > 0:
                upper[index] = min(upper[index], np.rad2deg(bends[index])*30/problem.lower[index, 0])
        if np.any(lower > upper):
            continue
        dependent = max(((0, 1), (0, 2), (1, 2)),
                        key=lambda ids: abs(np.linalg.det(matrix[:, ids])))
        if abs(np.linalg.det(matrix[:, dependent])) < 1e-8:
            continue
        free = next(j for j in range(3) if j not in dependent)
        intercept = np.linalg.solve(matrix[:, dependent], delta)
        slope = -np.linalg.solve(matrix[:, dependent], matrix[:, free])
        lo, hi = lower[free], upper[free]
        for k, index in enumerate(dependent):
            if abs(slope[k]) < 1e-12:
                if not lower[index]-1e-8 <= intercept[k] <= upper[index]+1e-8:
                    hi = -1
                    break
            else:
                bounds = sorted(((lower[index]-intercept[k])/slope[k],
                                 (upper[index]-intercept[k])/slope[k]))
                lo, hi = max(lo, bounds[0]), min(hi, bounds[1])
        if lo > hi:
            continue
        for length in np.linspace(lo, hi, 5):
            lengths = np.empty(3)
            lengths[free] = length
            lengths[list(dependent)] = intercept+slope*length
            controls = np.column_stack([np.rad2deg(bends)*30/lengths, faces, lengths])
            if (np.all(controls >= problem.lower-1e-8)
                    and np.all(controls <= problem.upper+1e-8)):
                result.append((float(lengths.sum()), problem.pack(controls)))
    return [z for _, z in sorted(result, key=lambda row: row[0])]


def verified_starts(problem, verify):
    """Use existing coarse constraints and independent dense verification."""
    begin = time.perf_counter()
    pool = candidates(problem)
    attempts, starts = [], []
    deadline = begin+min(3., float(problem.cfg['solver'].get('max_seconds_per_run', 30.))*.25)
    for packed in pool:
        if time.perf_counter() >= deadline:
            break
        check = problem.check(packed)
        fine = verify(problem, packed) if check['feasible'] else None
        accepted = fine is not None and fine['feasible']
        attempts.append(dict(stage='horizontal_position_direction_closure',
                             coarse_check=check, final_check=fine, accepted=accepted,
                             normalized_controls=packed.tolist()))
        if accepted:
            starts.append(packed)
            break
    return starts, dict(attempts=attempts, geometry_samples_tested=len(pool),
                        geometry_feasible_candidates=len(pool),
                        horizontal_search_seconds=time.perf_counter()-begin)
