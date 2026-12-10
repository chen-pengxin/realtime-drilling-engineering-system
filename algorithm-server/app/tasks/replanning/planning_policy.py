"""Use the SAME distance/radius policy during optimization and final review.

This adapter extends the installed engine, never patches its installed files.
Geometry, history covariance propagation and continuous centerline bounds are
still produced by the engine; only its SF evaluator is replaced explicitly.
"""
import types
import math
import numpy as np
from wellpath.anticollision.engine import planned_covariance,path_at
from wellpath.anticollision.uncertainty import interpolate_cov
from wellpath.api import calculate_uncertainty
from app.tasks.anticollision.evaluation import _prepare
from app.tasks.anticollision.collision_policy import scan_policy


def install_policy(problem,constraints,start,obstacles,reference_uncertainty,neighbor_uncertainties):
    policy=constraints.error_model
    if policy.radius_method=='legacy' and policy.distance_method=='closest' and not (policy.reference_diameter_m or policy.neighbor_diameter_m):return
    profiles=neighbor_uncertainties or [None]*len(obstacles)
    neighbors=[_prepare(s,max(constraints.scan_step,float(problem.engine.offset_step)),policy.for_survey(p))
               for s,p in zip(obstacles,profiles)]
    reference=policy.for_survey(reference_uncertainty)

    def evaluate(engine,e,factor=1,refine=False):
        ends=np.cumsum(e['physical'][:,2]);starts=np.r_[0.,ends[:-1]]
        query=np.unique(np.r_[np.arange(0.,ends[-1],constraints.scan_step),ends,0.,ends[-1]]) if refine else np.unique(np.concatenate([np.linspace(a,b,engine.stations_per_arc*factor+1) for a,b in zip(starts,ends)]))
        points,inc,azi=path_at(problem,e,query)
        md=query+start.md
        if engine.scalar_radius_mode:
            u=calculate_uncertainty(md,inc,azi,points,reference.resolved());covariance=None
        else:
            covariance=planned_covariance(problem,e)
            local_start=float(engine.settings['planned'].get('start_md_m',0.))
            c=interpolate_cov(covariance['md'],covariance['cov'],query+local_start)
            u={'model':reference.model_version,'covariance_nev_m2':c,'radius_m':np.sqrt(np.maximum(np.linalg.eigvalsh(c)[:,-1],0.))}
        constraints_sf=[];details=[];profiles=[]
        for index,(nmd,np_,_,_,nu) in enumerate(neighbors):
            try:rows=scan_policy(md,points,inc,azi,u,(nmd,np_,nu),policy)
            except ValueError as error:
                if '没有有效交点' not in str(error):raise
                rows=[]
            # A fixed constraint count is required by SLSQP/trust-constr.
            # Stations outside the selected planar intersection domain are
            # neutral; an entirely empty domain cannot certify feasibility.
            minimum=np.full(len(md),1e6 if rows else 0.)
            indices={round(float(value),8):i for i,value in enumerate(md)}
            for row in rows:minimum[indices[round(row['md'],8)]]=min(minimum[indices[round(row['md'],8)]],row['sf'])
            minimum=np.nan_to_num(minimum,nan=0.,posinf=1e6,neginf=0.)
            constraints_sf.extend((minimum-engine.threshold)/engine.threshold)
            details.append({'neighbor':engine.neighbors[index]['name'],'minimum_sf':float(minimum.min()),'policy':policy.radius_method})
            profiles.append({'neighbor':engine.neighbors[index]['name'],'relative_md_m':query,'minimum_sf':minimum})
        centers=engine.centerline_details(e)
        center_g=np.asarray([(item['distance_lower_bound_m']-engine.centerline_threshold-engine.centerline_buffer)/engine.centerline_scale for item in centers])
        return {'g':np.r_[constraints_sf,center_g],'sf_g':np.asarray(constraints_sf),'centerline_g':center_g,
                'sf_constraint_count':len(constraints_sf),'minimum_sf':min((d['minimum_sf'] for d in details),default=None),
                'minimum_centerline_distance_m':min((c['distance_m'] for c in centers),default=None),
                'minimum_centerline_distance_lower_bound_m':min((c['distance_lower_bound_m'] for c in centers),default=None),
                'details':details,'profiles':profiles,'centerline_details':centers,'covariance':covariance,
                'method':'configured-distance-radius-policy','scan_factor':factor,'measurement_count':len(md)}
    problem.engine.evaluate=types.MethodType(evaluate,problem.engine)
    problem._cache_z=None;problem._cache_e=None


def install_native_policy(problem,constraints,start,obstacles,neighbor_uncertainties):
    """Retain the specialized native workflow while replacing its SF block."""
    policy=constraints.error_model
    configured=not(policy.radius_method=='legacy' and policy.distance_method=='closest' and not(policy.reference_diameter_m or policy.neighbor_diameter_m))
    from wellpath.planning.replanning_problem import path_at as native_path
    profiles=neighbor_uncertainties or [None]*len(obstacles)
    prepared=[_prepare(s,constraints.scan_step,policy.for_survey(p)) for s,p in zip(obstacles,profiles)]
    from app.tasks.anticollision.collision_policy import prepare_neighbor_geometry
    geometry=[prepare_neighbor_geometry(p) for _,p,_,_,_ in prepared]
    original_final=problem.final_verify
    verified_z=None
    verified_result=None

    def scans(md,points,inc,azi,cov,*,metrics_only=False):
        u={'model':'iscwsa_rev0','covariance_nev_m2':cov,'radius_m':np.sqrt(np.maximum(np.linalg.eigvalsh(cov)[:,-1],0.))}
        u['_major_axis_radius']=u['radius_m']
        out=[]
        for (nmd,p,_,_,nu),neighbor_geometry in zip(prepared,geometry):
            try:out.append(scan_policy(md,points,inc,azi,u,(nmd,p,nu),policy,neighbor_geometry=neighbor_geometry,metrics_only=metrics_only))
            except ValueError as error:
                if '没有有效交点' not in str(error):raise
                out.append([])
        return out

    def evaluate(self,z,collision_cells=None):
        if self._cache_z is not None and np.array_equal(z,self._cache_z):
            cached=self._cache_e
            if cached.get('_configured_policy'):return cached
        # Geometry is unchanged. Compute only the selected separation policy;
        # the native default SF block would be discarded by this adapter.
        from wellpath.planning.geometry_problem import WellControlProblem
        e=WellControlProblem.evaluate(self,z)
        ends=np.cumsum(e['physical'][:,2]);starts=np.r_[0.,ends[:-1]]
        cells=int(self.settings['optimization_cells_per_segment'])
        rel=np.unique(np.concatenate([np.linspace(a,b,cells+1) for a,b in zip(starts,ends)]))
        points,inc,azi=native_path(self,e,rel);md=rel+self.start_md
        uncertainty=self.uncertainty(e)
        cov=interpolate_cov(uncertainty['md'],uncertainty['cov'],md)
        sagitta=float(np.max(np.deg2rad(e['physical'][:,0])/30*(e['physical'][:,2]/cells)**2/8))
        pairs=scans(md,points,inc,azi,cov,metrics_only=True);g=[];details=[];records=[];centers=[]
        for index,(rows,poly) in enumerate(zip(pairs,self.offsets)):
            if isinstance(rows,dict):
                minimum=rows['sf']
            else:
                minimum=np.full(len(md),1e6 if rows else 0.)
                ids={round(float(v),8):i for i,v in enumerate(md)}
                for row in rows:minimum[ids[round(row['md'],8)]]=min(minimum[ids[round(row['md'],8)]],row['sf'])
            minimum=np.nan_to_num(minimum,nan=0.,posinf=1e6,neginf=0.)
            g.extend((minimum-self.sf_threshold-self.settings['optimization_sf_buffer'])/self.sf_threshold)
            center=poly.minimum(points,sagitta,self.profiler);center['neighbor']=self.data['neighbors'][index]['name'];centers.append(center)
            g.append((center['distance_lower_bound_m']-self.settings['centerline_min_distance_m']-self.settings['centerline_buffer_m'])/5.)
            details.append({'neighbor':center['neighbor'],'minimum_sf':float(minimum.min()),'policy':policy.radius_method})
            records.append({'neighbor':center['neighbor'],'relative_md_m':rel,'minimum_sf':minimum})
        radius=self.settings['optimization_target_radius_m'];error=e['position_error']
        e['g']=np.r_[e['g'],(radius**2-float(error@error))/(2*self.scale*.5),(radius-error)/self.scale,(radius+error)/self.scale,g]
        e['separation']={'minimum_sf':min(d['minimum_sf'] for d in details),'details':details,'profiles':records,
            'minimum_centerline_distance_m':min(c['distance_lower_bound_m'] for c in centers),'centerline_details':centers,'method':'configured-distance-radius-policy'}
        e['uncertainty']=uncertainty;e['_configured_policy']=True
        self._cache_z=np.asarray(z).copy();self._cache_e=e
        return e

    def final_verify(self,z):
        nonlocal verified_z,verified_result
        if verified_z is not None and np.array_equal(z,verified_z):
            return verified_result
        if not configured:
            result=original_final(z)
            minimum=result['check']['minimum_sf']
            center=result['check']['minimum_centerline_distance_m']
        else:
            # Sample the configured dense grid once. A discarded default-SF
            # scan adds no certificate for the selected policy.
            import time
            started=time.perf_counter();e=self.evaluate(z)
            ends=np.cumsum(e['physical'][:,2]);step=float(self.settings['final_scan_step_m'])
            rel=np.unique(np.r_[np.arange(0.,ends[-1],step),ends,0.,ends[-1]])
            points,inc,azi=native_path(self,e,rel);md=rel+self.start_md
            uncertainty=e['uncertainty'];cov=interpolate_cov(uncertainty['md'],uncertainty['cov'],md)
            pairs=scans(md,points,inc,azi,cov,metrics_only=True)
            minimum_by_neighbor=[(float(np.min(rows['sf'])) if len(rows['sf']) else 0.) if isinstance(rows,dict) else min((row['sf'] for row in rows),default=0.) for rows in pairs]
            minimum=min(minimum_by_neighbor,default=0.)
            sagitta=float(np.max(np.deg2rad(e['physical'][:,0])/30)/8*step**2)
            centers=[]
            for index,poly in enumerate(self.offsets_dense):
                item=poly.minimum(points,sagitta,self.profiler)
                item['neighbor']=self.data['neighbors'][index]['name'];centers.append(item)
            center=min(item['distance_lower_bound_m'] for item in centers)
            check=self.check(z)
            check.update(minimum_sf=minimum,minimum_centerline_distance_m=center,
                minimum_inclination_deg=float(e['inclination_extrema_deg'][:,0].min()),
                maximum_inclination_deg=float(e['inclination_extrema_deg'][:,1].max()),
                maximum_segment_bend_deg=float(np.max(e['physical'][:,0]*e['physical'][:,2]/30)),
                maximum_dls_deg_per_30m=float(e['physical'][:,0].max()),
                segment_variable_bounds_satisfied=bool(np.all(z>=-1e-8) and np.all(z<=1+1e-8)),
                separation_details=[{'neighbor':self.data['neighbors'][i]['name'],
                    'minimum_sf':value,'policy':policy.radius_method}
                    for i,value in enumerate(minimum_by_neighbor)],centerline_details=centers,
                final_verification_seconds=time.perf_counter()-started)
            result=dict(check=check,md=md,relative_md=rel,positions=points,inc=inc,azi=azi,cov=cov,
                radius=np.sqrt(np.maximum(np.linalg.eigvalsh(cov)[:,-1],0.)),
                profiles=[],uncertainty=uncertainty,physical=e['physical'],
                arc_segment_model=self.arc_segment_model,geometry_metadata=self.geometry_metadata)
        # check() includes the selected target shape/tolerance, terminal attitude,
        # inclination extrema, segment bounds and installed rate constraints.
        check=self.check(z)
        result['check'].update(feasible=bool(check['feasible'] and minimum>self.sf_threshold
            and center>self.settings['centerline_min_distance_m']),
            verification='Configured dense separation policy and continuous centerline lower bound')
        verified_z=np.asarray(z).copy();verified_result=result
        return result
    if configured:problem.evaluate=types.MethodType(evaluate,problem)
    problem.final_verify=types.MethodType(final_verify,problem)
