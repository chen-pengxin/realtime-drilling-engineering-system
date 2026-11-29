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
            for row in rows:minimum[indices[round(row['md'],8)]]=row['sf']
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
    original_evaluate=problem.evaluate;original_final=problem.final_verify

    def scans(md,points,inc,azi,cov):
        u={'model':'iscwsa_rev0','covariance_nev_m2':cov,'radius_m':np.sqrt(np.maximum(np.linalg.eigvalsh(cov)[:,-1],0.))}
        out=[]
        for nmd,p,_,_,nu in prepared:
            try:out.append(scan_policy(md,points,inc,azi,u,(nmd,p,nu),policy))
            except ValueError as error:
                if '没有有效交点' not in str(error):raise
                out.append([])
        return out

    def evaluate(self,z,collision_cells=None):
        e=original_evaluate(z,collision_cells)
        if e.get('_configured_policy'):return e
        previous=e['separation'];rel=np.asarray(previous['profiles'][0]['relative_md_m'])
        points,inc,azi=native_path(self,e,rel);md=rel+self.start_md
        cov=interpolate_cov(e['uncertainty']['md'],e['uncertainty']['cov'],md)
        pairs=scans(md,points,inc,azi,cov);g=[];details=[];records=[]
        for index,rows in enumerate(pairs):
            minimum=np.full(len(md),1e6 if rows else 0.)
            ids={round(float(v),8):i for i,v in enumerate(md)}
            for row in rows:minimum[ids[round(row['md'],8)]]=row['sf']
            minimum=np.nan_to_num(minimum,nan=0.,posinf=1e6,neginf=0.)
            g.extend((minimum-self.sf_threshold-self.settings['optimization_sf_buffer'])/self.sf_threshold)
            center=previous['centerline_details'][index]
            g.append((center['distance_lower_bound_m']-self.settings['centerline_min_distance_m']-self.settings['centerline_buffer_m'])/5.)
            details.append({'neighbor':self.data['neighbors'][index]['name'],'minimum_sf':float(minimum.min()),'policy':policy.radius_method})
            records.append({'neighbor':details[-1]['neighbor'],'relative_md_m':rel,'minimum_sf':minimum})
        count=sum(len(p['minimum_sf']) for p in previous['profiles'])+len(pairs)
        e['g']=np.r_[e['g'][:-count],g]
        e['separation']={**previous,'minimum_sf':min(d['minimum_sf'] for d in details),'details':details,'profiles':records,'method':'configured-distance-radius-policy'}
        e['_configured_policy']=True;return e

    def final_verify(self,z):
        result=original_final(z)
        check=self.check(z)
        center=result['check']['minimum_centerline_distance_m']
        if configured:
            pairs=scans(result['md'],result['positions'],result['inc'],result['azi'],result['cov'])
            minimum=min((row['sf'] for rows in pairs for row in rows),default=0.)
            result['check'].update(minimum_sf=minimum,separation_details=[{'neighbor':self.data['neighbors'][i]['name'],'minimum_sf':min((r['sf'] for r in rows),default=0.),'policy':policy.radius_method} for i,rows in enumerate(pairs)])
        else:minimum=result['check']['minimum_sf']
        # self.check validates the configured position shape/tolerance, terminal
        # attitude, inclination extrema, all segment bounds and rate constraints.
        # The wheel's final helper hard-codes 6 and .5; retain its dense SF and
        # continuous-distance certificates but use the actual scene geometry.
        result['check'].update(feasible=bool(check['feasible'] and minimum>self.sf_threshold and center>self.settings['centerline_min_distance_m']),verification='Scene geometry and rates, final dense SF and continuous centerline review')
        return result
    if configured:problem.evaluate=types.MethodType(evaluate,problem)
    problem.final_verify=types.MethodType(final_verify,problem)
