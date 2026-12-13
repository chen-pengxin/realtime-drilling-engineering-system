"""Enforce inclination and azimuth change rates in optimization and final review."""
import types
import numpy as np

def rates(md,inc,azi):
    step=np.diff(md);di=np.abs(np.diff(inc))*30/step
    da=np.abs((np.diff(azi)+180)%360-180)*30/step
    da=np.where(np.minimum(np.abs(np.sin(np.radians(inc[:-1]))),np.abs(np.sin(np.radians(inc[1:]))))<1e-7,0,da)
    return di,da

def install(problem,c,native=False):
    problem._application_rate_limits=(c.max_inclination_rate_deg_per_30m,c.max_azimuth_rate_deg_per_30m)
    if c.max_inclination_rate_deg_per_30m is None and c.max_azimuth_rate_deg_per_30m is None:return
    from wellpath.anticollision.engine import path_at
    original=problem.evaluate;original_check=problem.check
    def evaluate(self,z,collision_cells=None):
        e=original(z,collision_cells)
        if e.get('_rate_constraints'):return e
        ends=np.cumsum(e['physical'][:,2]);starts=np.r_[0.,ends[:-1]]
        query=np.unique(np.concatenate([np.linspace(a,b,25) for a,b in zip(starts,ends)]));_,inc,azi=path_at(self,e,query)
        di,da=rates(query,inc,azi);g=[]
        # Use the output table's segment grids as well. A 25-point average
        # can hide a small rate excess that becomes visible at the configured
        # output step, so it cannot certify a feasible initial point.
        output_query=np.unique(np.concatenate([
            np.linspace(a,b,max(2,int(np.ceil((b-a)/c.scan_step))+1))
            for a,b in zip(starts,ends)]))
        _,output_inc,output_azi=path_at(self,e,output_query)
        output_di,output_da=rates(output_query,output_inc,output_azi)
        maxima=[];feasible=True
        for values,output_values,limit in [(di,output_di,c.max_inclination_rate_deg_per_30m),
                                           (da,output_da,c.max_azimuth_rate_deg_per_30m)]:
            maximum=float(max(values.max(),output_values.max()));maxima.append(maximum)
            if limit is not None:
                g.extend((limit-values)/limit)
                # One maximum keeps the constraint vector size fixed as
                # optimized lengths change the number of output stations.
                g.append((limit-float(output_values.max()))/limit)
                feasible=feasible and maximum<=limit+1e-5
        e['g']=np.r_[e['g'],g];e['_rate_constraints']=True;e['rate_audit']={'maximum_inclination_rate':maxima[0],'maximum_azimuth_rate':maxima[1],'feasible':bool(feasible and min(g,default=0)>=-1e-6)};return e
    def check(self,z,*args,**kwargs):
        result=original_check(z,*args,**kwargs);audit=self.evaluate(z)['rate_audit'];result.update(rate_audit=audit,feasible=bool(result['feasible'] and audit['feasible']));return result
    problem.evaluate=types.MethodType(evaluate,problem);problem.check=types.MethodType(check,problem)
    problem._cache_z=None;problem._cache_e=None

def audit_result(result,c):
    rows=result.get('trajectory') or []
    if len(rows)<2:return
    di,da=rates(np.array([r['md'] for r in rows]),np.array([r['inclination'] for r in rows]),np.array([r['azimuth'] for r in rows]))
    failures=[]
    for name,values,limit in [('井斜变化率',di,c.max_inclination_rate_deg_per_30m),('方位变化率',da,c.max_azimuth_rate_deg_per_30m)]:
        if limit is not None and values.max()>limit+1e-5:failures.append(f'{name}超过场景上限（实际 {values.max():.6g} °/30m，上限 {limit:g} °/30m）')
    result['rate_audit']={'maximum_inclination_rate_deg_per_30m':float(di.max()),'maximum_azimuth_rate_deg_per_30m':float(da.max()),'inclination_limit':c.max_inclination_rate_deg_per_30m,'azimuth_limit':c.max_azimuth_rate_deg_per_30m,'passed':not failures}
    if failures:
        result.update(status='INFEASIBLE',feasible_solution=False,solver_converged=False)
        result.setdefault('constraint_violations',[]).extend(failures)
