"""Selectable position constraints with one common terminal distance limit."""
import numpy as np
from app.shared.trajectory.standard_geometry import target_basis

METHODS=('COORDINATE_CLOSURE','TARGET_PLANE_DEVIATIONS')


def install(problem,target,options,tolerance):
    method=options.get('target_position_method','COORDINATE_CLOSURE')
    if method not in METHODS:raise ValueError('未知中靶位置约束方法')
    from .target_regions import kind
    if kind(target)=='CIRCLE':return  # endpoint and entry constraints are installed together
    matrix=target_basis(float(options.get('target_plane_inclination_deg',0)),float(options.get('target_plane_azimuth_deg',0)))
    bounds=np.asarray(options.get('target_deviation_limits_m',[tolerance,tolerance,.001]),float)
    if bounds.shape!=(3,) or not np.isfinite(bounds).all() or np.any(bounds<=0):raise ValueError('靶面纵向、横向、法向偏差限值必须为正有限数')
    original=problem.evaluate
    center=np.array([target.north,target.east,target.tvd])
    def evaluate(z,*args,**kwargs):
        e=dict(original(z,*args,**kwargs));delta=np.asarray(e['p'])-center
        # Reserve the engine feasibility tolerance inside the declared limit.
        limit=max(tolerance-1e-5,tolerance*.999)
        scale=float(getattr(problem,'scale',1.))
        g=[(limit*limit-float(delta@delta))/(2*limit*scale)]
        if method=='TARGET_PLANE_DEVIATIONS':
            offsets=matrix@delta;limits=np.maximum(bounds-1e-5,bounds*.99)
            g.extend((limits-offsets)/scale);g.extend((limits+offsets)/scale)
            # Finish just beyond the target plane, so the entry point lies
            # on the calculated trajectory rather than on its extension.
            initial=matrix@(np.asarray(problem.p0)-center)
            side=-1. if initial[2]>0 else 1.
            guard=min(float(bounds[2])*.2,1e-4)
            g.append((side*offsets[2]-guard)/scale)
        e['g']=np.r_[e['g'],g];return e
    problem.evaluate=evaluate
    problem._cache_z=None;problem._cache_e=None


def audit_result(payload,target,options,tolerance):
    from .target_regions import kind,circle_audit
    rows=payload.get('trajectory') or []
    if kind(target)=='CIRCLE':
        if not rows:return
        audit=circle_audit(rows[-1],target,tolerance)
        payload['target_position_audit']=audit
        payload['target_error']=audit['intersection_distance_m']
        payload['terminal_error']=audit['terminal_distance_m']
        for details in (payload.setdefault('constraint_audit',{}),
                        payload.setdefault('solver_metadata',{}).setdefault('constraint_audit',{})):
            details.update(position_error_m=audit['terminal_distance_m'],
                           entry_distance_m=audit['intersection_distance_m'],
                           terminal_distance_m=audit['terminal_distance_m'],
                           target_intersection_status=audit['entry']['status'])
        if not audit['passed']:
            payload.update(feasible_solution=False,status='INFEASIBLE',solver_converged=False,
                           stop_reason='FINAL_CONSTRAINT_REVIEW_FAILED',failure_reason='FINAL_CONSTRAINT_REVIEW_FAILED')
            payload.setdefault('constraint_audit',{})['feasible']=False
            payload.setdefault('solver_metadata',{}).setdefault('constraint_audit',{}).update(
                feasible=False,position_error_m=audit['terminal_distance_m'],
                target_intersection_status=audit['entry']['status'])
            failures=payload.setdefault('constraint_violations',[])
            if audit['entry']['status']!='INTERSECTION':failures.append('终点切线与靶平面无有效前向入靶点')
            elif audit['intersection_distance_m']>=tolerance:
                failures.append(f"入靶点与靶点距离不满足要求（实际 {audit['intersection_distance_m']:.6g} m，要求 < {tolerance:g} m）")
            if audit['terminal_distance_m']>=tolerance:
                failures.append(f"轨迹终点与靶点距离不满足要求（实际 {audit['terminal_distance_m']:.6g} m，要求 < {tolerance:g} m）")
        return
    from app.shared.trajectory.min_curvature import SurveyStation
    from app.shared.trajectory.standard_geometry import target_entry,target_basis
    if len(rows)<2:return
    stations=[SurveyStation.from_record(row) for row in rows]
    center=np.array([target.north,target.east,target.tvd]);delta=np.array([rows[-1][k] for k in ('north','east','tvd')])-center
    inc=float(options.get('target_plane_inclination_deg',0));azi=float(options.get('target_plane_azimuth_deg',0))
    entry=target_entry(stations,center,inc,azi,stations[-1].md)
    distance=float(np.linalg.norm(delta))
    offsets=target_basis(inc,azi)@delta
    method=options.get('target_position_method','COORDINATE_CLOSURE')
    passed=distance<tolerance
    if method=='TARGET_PLANE_DEVIATIONS':
        bounds=np.asarray(options.get('target_deviation_limits_m',[tolerance,tolerance,.001]))
        passed=passed and entry['status']=='INTERSECTION' and bool(np.all(np.abs(offsets)<=bounds))
    payload['target_position_audit']={'method':method,'terminal_distance_m':distance,'maximum_distance_m':tolerance,'terminal_deviations_m':offsets.tolist(),'entry':entry,'passed':passed}
    if not passed:
        payload['feasible_solution']=False;payload['status']='INFEASIBLE'
        payload.setdefault('constraint_audit',{})['feasible']=False
        failures=payload.setdefault('constraint_violations',[])
        if distance>=tolerance:
            failures.append(f'终点靶心距离不满足要求（实际 {distance:.6g} m，要求 < {tolerance:g} m）')
        if method=='TARGET_PLANE_DEVIATIONS':
            for name,actual,limit in zip(('靶面纵向偏差','靶面横向偏差','靶面法向偏差'),offsets,bounds):
                if abs(actual)>limit:failures.append(f'{name}超限（实际 {actual:.6g} m，绝对值上限 {limit:g} m）')
            if entry['status']!='INTERSECTION':failures.append('计算轨迹未与目标靶面形成有效交点')
