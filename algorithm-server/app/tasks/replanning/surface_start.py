"""Surface-only constraints; measured replanning keeps its configured bounds."""
from copy import deepcopy
from dataclasses import replace
import math
import numpy as np


def surface_bounds(start,constraints,bounds,options):
    if not options.get('surface_start') or not options.get('initial_vertical_enabled',True):
        return constraints,bounds
    if abs(start.md)>1e-7 or abs(start.inclination)>1e-7:
        raise ValueError('井口直井段必须从 MD=0、井斜0°的真实井口开始')
    if options.get('trajectory_mode')!='straight-arc':
        return constraints,bounds
    minimum=float(options['initial_vertical_minimum_m'])
    if not math.isfinite(minimum) or minimum<=0:raise ValueError('首直井段最小长度必须大于0')
    count=options['n_segments']
    rows=deepcopy(bounds) if bounds else [dict(length_m=[constraints.min_segment_length,constraints.max_segment_length],
           dls_deg_per_30m=[0,0] if i%2==0 else [constraints.min_dogleg_deg_per_30m,constraints.max_dogleg_deg_per_30m]) for i in range(count)]
    lo,hi=rows[0].get('length_m',[constraints.min_segment_length,constraints.max_segment_length])
    if float(hi)<minimum:raise ValueError('首直井段长度上限小于井口默认最小长度，请调整段长约束')
    rows[0]['length_m']=[max(float(lo),minimum),float(hi)]
    rows[0]['dls_deg_per_30m']=[0,0]
    return replace(constraints,constraint_mode='PER_SEGMENT'),rows


def build_surface_problem(problem_type,cfg,surface):
    if not surface or cfg['start']['inclination_deg']!=0:
        return problem_type(cfg)
    if cfg.get('arc_segment_model','minimum_curvature')!='minimum_curvature':
        raise ValueError('井口井斜为0°时请使用最小曲率圆弧模型；恒工具面模型需要非垂直起点')
    # The installed constructor excludes the pole. Initialize its validation
    # there, then restore the exact vertical tangent before any evaluation.
    # No epsilon inclination is used for optimization or returned geometry.
    seed=deepcopy(cfg)
    floor=seed.get('inclination_bounds_deg',[1e-6,179.999999])[0]
    seed['start']['inclination_deg']=max(float(floor),1e-6)
    if seed['target']['inclination_deg']==0:seed['target']['inclination_deg']=seed['start']['inclination_deg']
    problem=problem_type(seed)
    problem.t0=np.array([0.,0.,1.]);problem.amin=0.
    problem.cfg['start']=deepcopy(cfg['start'])
    if cfg['target']['inclination_deg']==0:
        problem.tt=np.array([0.,0.,1.]);problem.cfg['target']=deepcopy(cfg['target'])
    return problem


def vertical_start(problem,surface):
    if not surface or not np.array_equal(problem.t0,[0.,0.,1.]):return None
    delta=problem.pt-problem.p0
    if np.linalg.norm(delta[:2])>1e-8 or delta[2]<=0 or np.any(problem.lower[:,0]>0):return None
    for overrun in (0.,1e-4):
        physical=problem.lower.copy();physical[:,0]=0.
        physical[:,1]=np.clip(0.,problem.lower[:,1],problem.upper[:,1])
        remaining=float(delta[2])+overrun-float(physical[:,2].sum())
        if remaining<0:continue
        for i in range(problem.n):
            extra=min(remaining,float(problem.upper[i,2]-physical[i,2]))
            physical[i,2]+=extra;remaining-=extra
        if remaining>1e-7:continue
        z=problem.pack(physical)
        if problem.check(z,dense=True)['feasible']:return z
    return None
