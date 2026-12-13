"""Position/direction seeds for planar two-arc and three-arc layouts in 3D."""
import time

import numpy as np

from .direction_closure import direction_controls
from wellpath.geometry.segments import segment_state


def _plane(problem):
    delta = problem.pt-problem.p0
    # Preserve the established horizontal chart, including its turn grid.
    if max(abs(problem.t0[2]), abs(problem.tt[2])) < 1e-8 and abs(delta[2]) < 1e-5:
        return np.eye(3)[:2]
    columns = np.column_stack((problem.t0, problem.tt, delta/max(np.linalg.norm(delta), 1e-15)))
    u, _, _ = np.linalg.svd(columns)
    normal = u[:, -1]
    # Rounded survey positions/attitudes can leave a nearly planar target.
    # Admit these seeds within a small fraction of the task tolerances;
    # the unchanged full oracle still checks their actual 3D trajectories.
    position_margin=min(1e-3,float(np.min(problem.position_tol))*.01)
    direction_margin=min(1e-6,float(np.deg2rad(np.min(problem.angle_tol)))*.01)
    if (max(abs(normal@problem.t0), abs(normal@problem.tt)) > direction_margin
            or abs(normal@delta) > position_margin):
        return None
    return np.array([problem.t0, np.cross(normal, problem.t0)])


def _shapes(problem, basis):
    heading = np.arctan2(basis[1]@problem.t0, basis[0]@problem.t0)
    def tangent(turn):
        return np.cos(heading+turn)*basis[0]+np.sin(heading+turn)*basis[1]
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
                yield np.array(bends), faces, basis@np.array(columns).T


def candidates(problem):
    """Leave one length free in the two-dimensional closure equations.

    The ordinary direction chart eliminates three independent lengths and is
    singular for a horizontal path. Here two lengths depend on the third.
    This constructs seeds only; the full safety oracle still accepts them.
    """
    if (problem.segment_types not in (['arc', 'straight', 'arc'], ['arc', 'arc', 'arc'])
            or problem.arc_segment_model != 'minimum_curvature'):
        return []
    basis = _plane(problem)
    if basis is None:
        return []
    delta = basis@(problem.pt-problem.p0)
    result = []
    for bends, faces, matrix in _shapes(problem, basis):
        lower, upper = problem.lower[:, 2].copy(), problem.upper[:, 2].copy()
        incoming=problem.t0.copy()
        for index, kind in enumerate(problem.segment_types):
            if kind == 'straight':
                continue
            _,directions,_=segment_state(np.zeros(3),incoming,np.rad2deg(bends[index])*30,
                                         faces[index],np.linspace(0.,1.,49),'minimum_curvature')
            incoming=directions[-1]
            inc=np.rad2deg(np.arccos(np.clip(directions[:,2],-1,1)))
            if inc.min()<np.rad2deg(problem.amin)-1e-8 or inc.max()>np.rad2deg(problem.amax)+1e-8:
                upper[index]=-1
                continue
            azi=np.rad2deg(np.arctan2(directions[:,1],directions[:,0]))
            from .rate_constraints import rates
            changes=rates(np.linspace(0.,1.,49),inc,azi)
            for values,limit in zip(changes,getattr(problem,'_application_rate_limits',(None,None))):
                if limit is not None:lower[index]=max(lower[index],float(values.max())/limit)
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
    ranking=getattr(problem,'_collision_session',None) if getattr(problem,'data',{}).get('neighbors') else None
    if ranking is not None and pool:
        from wellpath.anticollision.error_models.propagation import rev0_covariance
        history=problem.history
        covariance=rev0_covariance(history['md'],history['inc'],history['azi'],history['positions'],problem.data['parameters'])
        start_cov=covariance['cov'][-1]+np.asarray(problem.settings['start_cov_nev_m2'])
        radius=np.sqrt(max(float(np.linalg.eigvalsh(start_cov)[-1]),0.))
        ranked=[]
        for offset in range(0,len(pool),128):
            batch=pool[offset:offset+128];paths=[]
            for packed in batch:
                p,t=problem.p0.copy(),problem.t0.copy();path=[]
                for d,w,length in problem.unpack(packed):
                    pp,tv,_=segment_state(p,t,d,w,np.linspace(0.,length,25),problem.arc_segment_model)
                    path.extend(pp);p,t=pp[-1],tv[-1]
                paths.append(path)
            scores=ranking.score_candidates(paths,radius)
            ranked.extend(zip(scores,batch))
        pool=[packed for _,packed in sorted(ranked,key=lambda pair:pair[0],reverse=True)]
    attempts, starts = [], []
    deadline = time.perf_counter()+min(3., float(problem.cfg['solver'].get('max_seconds_per_run', 30.))*.25)
    for packed in pool:
        if time.perf_counter() >= deadline:
            break
        # The planar seed may end just beyond a circle's plane after survey
        # rounding. Retract its finite last segment to the forward side;
        # accept only after checking the changed path with the full oracle.
        if getattr(problem,'_circle_target',None) is not None:
            for _ in range(3):
                hit=problem.evaluate(packed)['target_intersection']
                along=hit.get('extension_m')
                if hit['status']!='BEHIND' or along is None or abs(along)>.1*problem._circle_tolerance:break
                controls=problem.unpack(packed).copy()
                controls[-1,2]+=along-1e-5
                if np.any(controls<problem.lower) or np.any(controls>problem.upper):break
                packed=problem.pack(controls)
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
