from app.shared.runtime_configuration import get as runtime_value
from app.shared import collision_priority
"""wellpath-engine adapter; numerical kernels and source budgets live in the vendor package.

The durable cache stores independent fixed-MD blocks, keyed by *both* geometry and
propagated uncertainty. New measurements reuse unchanged blocks; a historical edit
invalidates downstream covariance blocks even where geometry happens to coincide.
"""
from dataclasses import dataclass,field,asdict,replace
import hashlib,json,math,time
import orjson
import threading
from copy import deepcopy
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from wellpath.api import calculate_uncertainty,evaluate_collision
from wellpath.anticollision.error_models.registry import load_model_settings,MODEL_NAMES
from wellpath.anticollision.error_models.schema import _model_type
from wellpath.anticollision.uncertainty import interpolate_cov
from wellpath.geometry.arc import tangent
from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
from app.shared.trajectory.min_curvature import SurveyStation,resample_trajectory
from app.shared.trajectory.uncertainty_policy import effective_sf_method
from .collision_policy import SF_POLICY_VERSION, SF_DETAIL_FIELDS, sf_order, validate_uncertainty_pair

@dataclass(frozen=True)
class ErrorModelConfig:
    mode:str='ISCWSA'
    model_version:str='iscwsa_rev0'
    k:float=1.0
    sf_method:str='major_axis_sum'
    sf_calculation_method:str='auto'
    sf_formula_model:str='auto'
    settings:dict=field(default_factory=dict)
    radii_margin_m:float=0.0
    sigma_pa_m:float=0.0
    curve_tolerance_m:float=0.01
    distance_method:str='all'
    radius_method:str='auto'
    reference_diameter_m:float=0.0
    neighbor_diameter_m:float=0.0
    survey_diameter_profile:tuple=field(default_factory=tuple)
    def calculation_policy(self, kind=None):
        from app.shared.trajectory.uncertainty_policy import resolve_sf_defaults
        method,formula=resolve_sf_defaults(kind or _model_type(self.resolved()),self.sf_calculation_method,self.sf_formula_model)
        if (method,formula)==(self.sf_calculation_method,self.sf_formula_model):return self
        return replace(self,sf_calculation_method=method,sf_formula_model=formula)
    def __post_init__(self):
        object.__setattr__(self,'sf_method',effective_sf_method(
            self.sf_method,self.radius_method,self.model_version,self.settings))
    def for_survey(self,profile):
        # K and the separation rule are one common engineering policy. Each
        # immutable survey supplies its own instrument/error budget.
        if profile is None:return self
        if not profile.get('model_version') or not profile.get('settings'):
            raise ValueError('测斜版本未提供完整的误差模型参数')
        settings=deepcopy(profile['settings'])
        if profile.get('calculation_frame'):
            from .uncertainty_frames import convergence
            # Once convergence is resolved, the propagation depends on the
            # grid rotation, not which wellhead selected that absolute grid.
            # Retain the source frame on the profile for audit; numerical
            # cache identities must not multiply by every reference well.
            settings['_calculation_frame']={
                'north_reference':'GRID_NORTH',
                'meridian_convergence':convergence(profile['calculation_frame'])}
        from .diameter_profile import profile_points
        model=replace(self,model_version=profile['model_version'],settings=settings,
                      survey_diameter_profile=profile_points(profile.get('diameter_profile', ())))
        model.resolved()
        return model
    def resolved(self):
        # Configuration is explicit; no legacy diagonal/envelope formula is used.
        if self.sf_method not in ('major_axis_sum','directional_sum','project_rss'):raise ValueError('未知位置不确定半径组合方法')
        from .collision_policy import SF_CALCULATION_METHODS
        if self.sf_calculation_method not in (*SF_CALCULATION_METHODS,'auto'):raise ValueError('未知分离系数计算方法')
        if self.sf_formula_model not in ('sfs','sfe','sfwpts','auto'):raise ValueError('未知分离系数公式模型')
        if not math.isfinite(self.k) or self.k<=0:raise ValueError('K必须大于0')
        if not math.isfinite(self.curve_tolerance_m) or self.curve_tolerance_m<=0:raise ValueError('曲线容差必须大于0')
        if any(not math.isfinite(v) or v<0 for v in (self.radii_margin_m,self.sigma_pa_m)):raise ValueError('误差边界余量和PA误差必须为非负有限数')
        from .collision_policy import DISTANCE_METHODS, RADIUS_METHODS
        if self.distance_method not in DISTANCE_METHODS or self.radius_method not in RADIUS_METHODS:
            raise ValueError('未知距离关系或不确定性半径计算方法')
        if any(not math.isfinite(v) or v<0 for v in (self.reference_diameter_m,self.neighbor_diameter_m)):
            raise ValueError('井径必须为非负有限数（m）')
        settings=self.settings or load_model_settings(self.model_version)
        if '$ref' in settings:raise ValueError('轨迹误差参数不能是未展开的JSON引用，请重新读取版本参数')
        _model_type(settings)
        return settings

@dataclass(frozen=True)
class CollisionThresholds:
    red_sf:float=1.0
    orange_sf:float=1.5
    yellow_sf:float=2.5
    red_distance:float=5.0
    error_net_ratio_orange:float=0.5
    error_net_ratio_yellow:float=1.0

class CollisionResult:
    def __init__(self,payload):self.payload=payload
    def to_dict(self):return self.payload
    def __getattr__(self,key):return self.payload[key]

def clean_json(value):
    # Profile rows contain mostly ordinary scalars. Avoid NumPy/container
    # dispatch for every primitive while preserving float and key semantics.
    scalar=type(value)
    if value is None or scalar in (str,int,bool):return value
    if scalar is float:return value if math.isfinite(value) else None
    if isinstance(value,np.ndarray):return clean_json(value.tolist())
    if isinstance(value,np.generic):return clean_json(value.item())
    if isinstance(value,float) and not math.isfinite(value):return None
    if isinstance(value,dict):return {str(k):clean_json(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [clean_json(v) for v in value]
    return value

def risk_level(distance,sf,thresholds):
    if distance<=thresholds.red_distance:return 'RED'
    if sf is None or not math.isfinite(sf):return 'BLUE' if sf is not None and sf>0 else 'UNKNOWN'
    return 'RED' if sf<=thresholds.red_sf else 'ORANGE' if sf<=thresholds.orange_sf else 'YELLOW' if sf<=thresholds.yellow_sf else 'BLUE'

def _row_risk(row, thresholds, distance=math.inf):
    if row.get('sf_status') in ('ELLIPSOIDS_OVERLAP','ELLIPSOIDS_TOUCH'):
        return 'RED'
    sf = math.inf if row.get('sf_status')=='UNBOUNDED' else row.get('sf')
    return risk_level(distance,sf,thresholds)

def _digest(value):return hashlib.sha256(json.dumps(clean_json(value),sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def _binary_digest(value):
    """Hash numeric cache inputs without expanding large NumPy arrays to JSON."""
    if isinstance(value,np.ndarray):
        array=np.ascontiguousarray(value)
        digest=hashlib.sha256()
        digest.update(array.dtype.str.encode());digest.update(repr(array.shape).encode());digest.update(array.tobytes())
        return digest.hexdigest()
    if isinstance(value,dict):
        digest=hashlib.sha256()
        for key in sorted(value,key=str):
            digest.update(str(key).encode());digest.update(_binary_digest(value[key]).encode())
        return digest.hexdigest()
    if isinstance(value,(list,tuple)):
        digest=hashlib.sha256();digest.update(str(len(value)).encode())
        for item in value:digest.update(_binary_digest(item).encode())
        return digest.hexdigest()
    if isinstance(value,np.generic):return _binary_digest(value.item())
    return _digest(value)

_prepared_cache=OrderedDict()
_prepared_lock=threading.Lock()
_prepared_bytes=0


class _PreparedSurvey(tuple):
    """Numerical arrays plus the original source's sampling qualification."""


def _fine_preparation(stations,step,model,coarse):
    # Only the original stored stations can qualify for step-independent
    # reuse. A coarsely resampled curve must still use the requested sampler.
    if isinstance(coarse,_PreparedSurvey) and coarse.stored_sampling and coarse.max_source_step<=step+1e-8:
        return coarse
    return _prepare(stations,step,model)


def _preparation_source(stations):
    if len(stations)<2:raise ValueError('防碰至少需要两个真实测点')
    raw=np.asarray([[s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd] for s in stations],dtype=float)
    if not np.isfinite(raw).all() or np.any(np.diff(raw[:,0])<=0) or np.any(raw[:,0]<0) or np.any((raw[:,1]<0)|(raw[:,1]>180)):
        raise ValueError('测斜数据须为有限数，井深非负且严格递增，井斜角为0～180°')
    angles=np.radians(raw[:,1:3]);vectors=np.column_stack((np.sin(angles[:,0])*np.cos(angles[:,1]),np.sin(angles[:,0])*np.sin(angles[:,1]),np.cos(angles[:,0])))
    beta=np.arccos(np.clip(np.einsum('ij,ij->i',vectors[:-1],vectors[1:]),-1,1))
    sagitta=np.diff(raw[:,0])*np.where(beta>1e-10,(1-np.cos(beta/2))/np.maximum(beta,1e-30),0)
    raw.setflags(write=False)
    return raw,_binary_digest(raw),float(np.max(np.diff(raw[:,0]))),float(np.max(sagitta))


def _prepare(stations,step,model):
    from .geometry_cache import _StationTuple
    # Identity reuse is restricted to validated immutable HTTP geometry.
    # Mutable local inputs still rebuild and validate all six source columns.
    raw,source_digest,max_step,max_sagitta=stations.preparation_source(_preparation_source) if isinstance(stations,_StationTuple) else _preparation_source(stations)
    settings=model.resolved()
    global _prepared_bytes
    stored_sampling=bool(max_step<=step+1e-8 and max_sagitta<=model.curve_tolerance_m)
    # Coarse discovery and fine scanning have exactly the same geometry when
    # the immutable source already meets both spacing/chord-height bounds.
    # Propagate its covariance once instead of twice for every neighbor.
    cache_key=_binary_digest([source_digest,settings,'stored' if stored_sampling else float(step),model.curve_tolerance_m,model.survey_diameter_profile])
    with _prepared_lock:
        hit=_prepared_cache.get(cache_key)
        if hit is not None:
            _prepared_cache.move_to_end(cache_key);return hit[0]
    kind=_model_type(settings)
    # Propagated models use the first real station as a local tie-on. This
    # preserves absolute MD and coordinates without inventing a surface point.
    uncertainty_origin_md=float(raw[0,0])
    tie_on_models=('iscwsa_rev0','wdw','iscwsa')
    propagation_md=raw[:,0]-uncertainty_origin_md if kind in tie_on_models else raw[:,0]
    uncertainty=calculate_uncertainty(propagation_md,raw[:,1],raw[:,2],raw[:,3:6],settings)
    # Densify using the engine's MC chord-height bound as well as max step.
    from wellpath.geometry.minimum_curvature import resample_minimum_curvature
    resample_input_md=propagation_md if kind in tie_on_models else raw[:,0]
    if stored_sampling:
        md,p,inc,azi=raw[:,0].copy(),raw[:,3:6].copy(),raw[:,1].copy(),raw[:,2].copy()
    else:
        md,p,inc,azi=resample_minimum_curvature(resample_input_md,raw[:,1],raw[:,2],raw[:,3:6],max_step_m=step,tolerance_m=model.curve_tolerance_m)
        if kind in tie_on_models:md=md+uncertainty_origin_md
    cov=uncertainty['covariance_nev_m2']
    dense_relative_md=md-uncertainty_origin_md if kind in tie_on_models else md
    dense={'model':uncertainty['model'],'covariance_nev_m2':None if cov is None else interpolate_cov(propagation_md,cov,dense_relative_md),'radius_m':np.interp(dense_relative_md,propagation_md,uncertainty['radius_m']),'uncertainty_origin_md':uncertainty_origin_md}
    dense['station_tangents']=_station_tangents(inc,azi)
    if model.survey_diameter_profile:dense['diameter_profile']=np.asarray(model.survey_diameter_profile,dtype=float)
    answer=_PreparedSurvey((md,p,inc,azi,dense))
    answer.stored_sampling=stored_sampling
    answer.max_source_step=max_step
    answer.major_axis_radii=dense['radius_m'] if dense['covariance_nev_m2'] is None else np.sqrt(np.maximum(np.linalg.eigvalsh(dense['covariance_nev_m2'])[:,-1],0))
    arrays=[md,p,inc,azi,dense['radius_m'],dense['station_tangents']]+([] if dense['covariance_nev_m2'] is None else [dense['covariance_nev_m2'],answer.major_axis_radii])
    if 'diameter_profile' in dense:arrays.append(dense['diameter_profile'])
    size=sum(array.nbytes for array in arrays)
    for array in arrays:array.setflags(write=False)
    if size<=(runtime_value('collision.preparedMiB')*1024*1024):
        with _prepared_lock:
            previous=_prepared_cache.pop(cache_key,None)
            if previous:_prepared_bytes-=previous[1]
            _prepared_cache[cache_key]=(answer,size);_prepared_bytes+=size
            while len(_prepared_cache)>runtime_value('collision.preparedEntries') or _prepared_bytes>(runtime_value('collision.preparedMiB')*1024*1024):
                _,old=_prepared_cache.popitem(last=False);_prepared_bytes-=old[1]
    return answer

def _checkpoint_arrays(prepared,stations,checkpoints):
    """Keep exact bit/Nc/Np boundaries, with the same MC and covariance interpolation."""
    from app.shared.trajectory.min_curvature import interpolate_segment
    md,points,inc,azi,u=prepared
    extra=sorted({float(v) for v in checkpoints if not np.any(np.isclose(md,float(v),atol=1e-7,rtol=0))})
    if not extra:return prepared
    dense_md=np.sort(np.concatenate((md,np.asarray(extra))))
    base_md=np.asarray([s.md for s in stations])
    geometry={}
    for value in extra:
        index=int(np.searchsorted(base_md,value,side='right'))-1
        if index<0 or index>=len(stations)-1:raise ValueError('报警评价位置不在有效预测范围内')
        geometry[value]=interpolate_segment(stations[index],stations[index+1],value)
    new_points=[];new_inc=[];new_azi=[]
    for value in dense_md:
        point=geometry.get(float(value))
        if point is not None:new_points.append([point.north,point.east,point.tvd]);new_inc.append(point.inclination);new_azi.append(point.azimuth)
        else:
            index=int(np.searchsorted(md,value));new_points.append(points[index]);new_inc.append(inc[index]);new_azi.append(azi[index])
    dense={**u,'radius_m':np.interp(dense_md,md,u['radius_m']),'covariance_nev_m2':None if u['covariance_nev_m2'] is None else interpolate_cov(md,u['covariance_nev_m2'],dense_md)}
    dense['station_tangents']=_station_tangents(new_inc,new_azi)
    return dense_md,np.asarray(new_points),np.asarray(new_inc),np.asarray(new_azi),dense


def _station_tangents(inc,azi):
    i,a=np.deg2rad(inc),np.deg2rad(azi)
    return np.stack((np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)),axis=-1)


def _slice(u,ids):
    return {k:(v[ids] if k in ('covariance_nev_m2','radius_m','station_tangents') and v is not None else v)
            for k,v in u.items()}

from . import scan_cache

def _cache():
    return scan_cache.connect()

def _normal_projection(delta, direction):
    """Connecting-vector component in the reference trajectory's normal plane.

    This is a derived display distance, not a replacement collision metric or
    an intersection of the entire neighboring well with that plane.
    """
    normal=delta-np.dot(delta,direction)*direction
    return float(np.linalg.norm(normal))

def _pair_error_boundary(reference,neighbor,reference_uncertainty,neighbor_uncertainty,model,reference_index=None,neighbor_index=None):
    """Return the denominator for the selected published SF equation."""
    from .collision_policy import covariance_radius,recommended_radius
    delta=np.asarray(neighbor,dtype=float)-np.asarray(reference,dtype=float)
    distance=float(np.linalg.norm(delta));direction=delta/distance if distance>1e-14 else np.zeros(3)
    ca,cb=reference_uncertainty.get('covariance_nev_m2'),neighbor_uncertainty.get('covariance_nev_m2')
    if ca is None:
        ra=float(np.asarray(reference_uncertainty['radius_m'])[reference_index if reference_index is not None else ...])
    else:
        c=np.asarray(ca,dtype=float);c=c[reference_index] if c.ndim==3 else c
        method=model.radius_method
        if method in ('auto','legacy'):method=recommended_radius(reference_uncertainty.get('model',model.model_version))
        ra=covariance_radius(c,direction,method,np.array([0.,0.,1.]))
    if cb is None:
        rb=float(np.asarray(neighbor_uncertainty['radius_m'])[neighbor_index if neighbor_index is not None else ...])
    else:
        c=np.asarray(cb,dtype=float);c=c[neighbor_index] if c.ndim==3 else c
        method=model.radius_method
        if method in ('auto','legacy'):method=recommended_radius(neighbor_uncertainty.get('model',model.model_version))
        rb=covariance_radius(c,direction,method,np.array([0.,0.,1.]))
    sigma_d=ra+rb if model.sf_formula_model=='sfs' else math.hypot(ra,rb) if model.sf_formula_model=='sfe' else math.sqrt(ra*ra+rb*rb+model.sigma_pa_m**2)
    return float(model.k*sigma_d)

def _block_key(md,p,inc,azi,u,neighbor_digest,model,thresholds):
    digest=hashlib.sha256();digest.update(b'wellpath-engine-1.0.0\0'+SF_POLICY_VERSION.encode()+b'\0')
    for name,value in (('md',md),('p',p),('inc',inc),('azi',azi),('u',u),('neighbor',neighbor_digest),('model',asdict(model)),('thresholds',asdict(thresholds))):
        digest.update(name.encode());digest.update(_binary_digest(value).encode())
    return digest.hexdigest()

def _merge_blocks(prefix,suffix):
    profile=prefix['profile']+suffix['profile']
    if prefix['profile'] and suffix['profile'] and prefix['profile'][-1]['md']==suffix['profile'][0]['md']:
        profile=prefix['profile']+suffix['profile'][1:]
    center=min((prefix,suffix),key=lambda item:item['min_distance'])
    sf=min((prefix,suffix),key=sf_order)
    merged={**center}
    merged.update({k:v for k,v in sf.items() if k=='sf' or k.startswith('sf_') or k in SF_DETAIL_FIELDS})
    merged['profile']=profile
    merged['native_diagnostics']={'center_distance':center.get('native_diagnostics',{}).get('center_distance'),
                                  'screening':sf.get('native_diagnostics',{}).get('screening')}
    return clean_json(merged)

def _block(md,p,inc,azi,u,neighbor,model,thresholds,db,neighbor_digest=None,allow_split=True,neighbor_geometry=None):
    nmd,np_,nu=neighbor
    # The neighbor trajectory is immutable for one scan. Hash it once in
    # scan_pair instead of serializing a large covariance array for every MD
    # block, which is material for long real-time surveys.
    neighbor_digest=neighbor_digest or _digest([nmd,np_,nu])
    key=_block_key(md,p,inc,azi,u,neighbor_digest,model,thresholds)
    cached=scan_cache.read(db,key)
    if cached:return orjson.loads(cached[0]),True
    if model.distance_method=='all':
        scans=[];methods=[]
        for method in ('closest','normal_plane','horizontal_plane'):
            try:
                result,_=_block(md,p,inc,azi,u,neighbor,replace(model,distance_method=method),thresholds,db,neighbor_digest,allow_split,neighbor_geometry)
            except ValueError as error:
                if method=='closest' or '没有有效交点' not in str(error):raise
                methods.append({'method':method,'status':'NO_INTERSECTION'})
                continue
            scans.append(result)
            methods.append({'method':method,'status':'COMPLETED',**{k:result.get(k) for k in ('min_distance','reference_md','neighbor_md','reference_point','neighbor_point','sf','sf_reference_md','sf_neighbor_md','sf_status','sf_contact_scale')}})
        center=min(scans,key=lambda r:r['min_distance'])
        sf=min(scans,key=sf_order)
        result={**center,**{k:v for k,v in sf.items() if k.startswith('sf') or k in SF_DETAIL_FIELDS},
                'scan_methods':methods,'distance_method':'all',
                'profile':sorted([row for r in scans for row in r['profile']],key=lambda r:(r['md'],r['distance_method']))}
        scan_cache.write(db,key,orjson.dumps(result).decode())
        return result,False
    # When a survey only appends one station, the previous block is already
    # cached with the same prefix. Evaluate the new segment against the full
    # neighbor once, then merge its profile and minima into the cached block.
    # This preserves exact results while avoiding a full 100 m block rescan.
    if allow_split and len(md)>2:
        prefix_md,prefix_p,prefix_inc,prefix_azi=md[:-1],p[:-1],inc[:-1],azi[:-1]
        prefix_u=_slice(u,np.arange(len(md)-1))
        prefix_key=_block_key(prefix_md,prefix_p,prefix_inc,prefix_azi,prefix_u,neighbor_digest,model,thresholds)
        previous=scan_cache.read(db,prefix_key)
        if previous:
            prefix=orjson.loads(previous[0])
            try:
                suffix=_block(md[-2:],p[-2:],inc[-2:],azi[-2:],_slice(u,np.array([-2,-1])),neighbor,model,thresholds,db,neighbor_digest,False,neighbor_geometry)[0]
            except ValueError as error:
                if model.distance_method=='closest' or '没有有效交点' not in str(error):raise
                suffix=None
            merged=_merge_blocks(prefix,suffix) if suffix else prefix
            scan_cache.write(db,key,orjson.dumps(merged).decode())
            return merged,False
    from .collision_policy import recommended_radius, covariance_radius
    method1=recommended_radius(u['model']) if model.radius_method=='auto' else model.radius_method
    method2=recommended_radius(nu['model']) if model.radius_method=='auto' else model.radius_method
    # New policies bind D to the selected geometric relation. The legacy
    # kernel minimizes SF over point pairs, which is a different pairing.
    native_equivalent=False
    if model.sf_method=='project_rss' and method1=='major_axis':native_equivalent=False
    if not native_equivalent or model.distance_method!='closest' or model.reference_diameter_m or model.neighbor_diameter_m or model.radii_margin_m:
        from .collision_policy import scan_policy
        if callable(neighbor_geometry):neighbor_geometry=neighbor_geometry()
        rows=scan_policy(md,p,inc,azi,u,neighbor,model,neighbor_geometry=neighbor_geometry)
        for row in rows:
            level=_row_risk(row,thresholds,row['center_distance'])
            row.update(risk_level=level,operating_risk_level=level,
                       spacing_risk_level='RED' if row['center_distance']<=thresholds.red_distance else 'BLUE',
                       separation_factor_risk_level=_row_risk(row,thresholds))
        center=min(rows,key=lambda row:row['center_distance']);sf=min(rows,key=sf_order)
        if model.distance_method=='closest':
            from .continuous_distance import centerline_minimum_distance
            continuous=centerline_minimum_distance(p,np_,neighbor_geometry=neighbor_geometry)
            a,b=continuous['segment_a'],continuous['segment_b']
            pa,pb=np.asarray(continuous['point_a_m']),np.asarray(continuous['point_b_m'])
            def fraction(point,start,end):
                delta=end-start;return float(np.clip(np.dot(point-start,delta)/max(np.dot(delta,delta),1e-30),0,1))
            center={**center,'center_distance':continuous['distance_m'],'reference_point':pa.tolist(),'neighbor_point':pb.tolist(),
                    'md':float(md[a]+fraction(pa,p[a],p[a+1])*(md[a+1]-md[a])),
                    'neighbor_md':float(nmd[b]+fraction(pb,np_[b],np_[b+1])*(nmd[b+1]-nmd[b]))}
        out=clean_json({**center,**{k:v for k,v in sf.items() if k in SF_DETAIL_FIELDS or k.startswith('sf_')},'sf':sf['sf'],'sf_reference_md':sf['md'],
            'sf_neighbor_md':sf['neighbor_md'],'sf_reference_point':sf['reference_point'],
            'sf_neighbor_point':sf['neighbor_point'],'min_distance':center['center_distance'],
            'reference_md':center['md'],'error_envelope_radius':sf['error_envelope_radius'],
            'profile':rows,'native_diagnostics':{'policy':'explicit-distance-and-covariance-radius'}})
        scan_cache.write(db,key,orjson.dumps(out).decode())
        return out,False
    # Reuse the vectorized native kernel only for algebraically identical rules.
    if method1!='legacy' and model.sf_method!='project_rss':
        model=replace(model,sf_method='major_axis_sum' if method1=='major_axis' else 'directional_sum')
    effective1=method1 if method1!='legacy' else ('major_axis' if model.sf_method=='major_axis_sum' else 'pedal_curve')
    effective2=method2 if method2!='legacy' else effective1
    result=evaluate_collision(p,np_,u,nu,k_sigma=model.k,sf_method=model.sf_method,screening=True,sf_levels=(thresholds.red_sf,thresholds.orange_sf,thresholds.yellow_sf),centerline_red_distance_m=thresholds.red_distance,radii_margin_m=model.radii_margin_m,sigma_pa_m=model.sigma_pa_m)
    sf=result['separation'];center=result['center_distance'];rows=[]
    for i,(sf_i,j) in enumerate(zip(sf['minimum_by_a'],sf['offset_indices_by_a'])):
        j=int(j);d=float(np.linalg.norm(p[i]-np_[j]));level=risk_level(d,float(sf_i),thresholds)
        boundary=_pair_error_boundary(p[i],np_[j],u,nu,model,i,j)
        axis=(np_[j]-p[i])/max(d,1e-15)
        ca,cb=u.get('covariance_nev_m2'),nu.get('covariance_nev_m2')
        ra=float(u['radius_m'][i]) if ca is None else covariance_radius(ca[i],axis,effective1,tangent(inc[i],azi[i]))
        rb=float(nu['radius_m'][j]) if cb is None else covariance_radius(cb[j],axis,effective2,np.array([0.,0.,1.]))
        rows.append({'distance_d':d,'physical_clearance':d,'reference_radius':ra,'neighbor_radius':rb,'reference_radius_method':effective1,'neighbor_radius_method':effective2,'distance_method':'closest','md':float(md[i]),'neighbor_md':float(nmd[j]),'reference_point':p[i].tolist(),'neighbor_point':np_[j].tolist(),'sf':float(sf_i),'operating_sf':float(sf_i),'center_distance':d,'horizontal_distance':float(np.linalg.norm((p[i]-np_[j])[:2])),'normal_distance':_normal_projection(p[i]-np_[j],tangent(inc[i],azi[i])),'error_envelope_radius':boundary,'net_distance':d-boundary,'risk_level':level,'operating_risk_level':level,'spacing_risk_level':'RED' if d<=thresholds.red_distance else 'BLUE','separation_factor_risk_level':risk_level(math.inf,float(sf_i),thresholds)})
    i=int(sf['reference_index']);j=int(sf['offset_index']);s=int(center['segment_a']);pa=np.asarray(center['point_a_m']);a,b=p[s],p[min(s+1,len(p)-1)];t=float(np.clip(np.dot(pa-a,b-a)/max(np.dot(b-a,b-a),1e-30),0,1));ns=int(center['segment_b']);na,nb=np_[ns],np_[min(ns+1,len(np_)-1)];nt=float(np.clip(np.dot(np.asarray(center['point_b_m'])-na,nb-na)/max(np.dot(nb-na,nb-na),1e-30),0,1))
    reference_md=md[s]+t*(md[min(s+1,len(md)-1)]-md[s])
    _,closest_inc,closest_azi=interpolate_minimum_curvature(md,inc,azi,p,[reference_md])
    normal_distance=_normal_projection(pa-np.asarray(center['point_b_m']),tangent(closest_inc[0],closest_azi[0]))
    center_boundary=float(sf.get('combined_error_boundary_m')) if sf.get('combined_error_boundary_m') is not None else None
    out=clean_json({'sf':sf['minimum_sf'],'sf_reference_md':md[i],'sf_neighbor_md':nmd[j],'sf_reference_point':p[i],'sf_neighbor_point':np_[j],'error_envelope_radius':center_boundary,'net_distance':None if center_boundary is None else float(center['distance_m'])-center_boundary,'min_distance':center['distance_m'],'reference_md':reference_md,'neighbor_md':nmd[ns]+nt*(nmd[min(ns+1,len(nmd)-1)]-nmd[ns]),'reference_point':center['point_a_m'],'neighbor_point':center['point_b_m'],'normal_distance':normal_distance,'profile':rows,'native_diagnostics':{'screening':sf.get('screening'),'center_distance':center}})
    scan_cache.write(db,key,orjson.dumps(out).decode())
    return out,False

def scan_pair(reference,neighbor,step=1.,error_model=None,thresholds=None,mode='BOTH',*,reference_uncertainty=None,neighbor_uncertainty=None,**kwargs):
    live=kwargs.pop('_live_collision',collision_priority.is_live())
    collision_priority.checkpoint(live)
    model=(error_model or ErrorModelConfig()).calculation_policy(_model_type(reference_uncertainty['settings']) if reference_uncertainty else None);th=thresholds or CollisionThresholds()
    reference_model=model.for_survey(reference_uncertainty);neighbor_model=model.for_survey(neighbor_uncertainty)
    prepared=kwargs.pop('_prepared',None)
    shared_connection=kwargs.pop('_cache_connection',None)
    if prepared is not None:
        if not isinstance(prepared,(tuple,list)) or len(prepared)!=2:
            raise ValueError('内部预处理轨迹必须包含正钻井和邻井两组数据')
        amd,ap,ai,aa,au=prepared[0];bmd,bp,bi,ba,bu=prepared[1]
    else:
        amd,ap,ai,aa,au=_prepare(reference,step,reference_model);bmd,bp,bi,ba,bu=_prepare(neighbor,step,neighbor_model)
    validate_uncertainty_pair(model.sf_calculation_method,au,bu)
    shared_until=kwargs.pop('_shared_until_md',None)
    if shared_until is not None:
        # Preserve the full uncertainty history, then split the comparison
        # domains at the documented junction. Never crop before propagation.
        if amd[0]<=shared_until<=amd[-1]:
            amd,ap,ai,aa,au=_checkpoint_arrays((amd,ap,ai,aa,au),reference,[shared_until])
        bmd,bp,bi,ba,bu=_checkpoint_arrays((bmd,bp,bi,ba,bu),neighbor,[shared_until])
    blocks=[];reused=[];computed=[]
    # Fixed MD bands keep completed blocks stable as the well grows. Each
    # segment is included in a band, including its endpoint across the boundary.
    starts=np.floor(amd[:-1]/100).astype(int)
    # Plane intersections may exist only in part of the reference trajectory.
    # Evaluate that domain as one cache block, so an empty 100 m band does not
    # incorrectly fail an otherwise valid well pair.
    if model.distance_method not in ('closest','all'):starts=np.zeros_like(starts)
    bands=[int(band) for band in np.unique(starts)]
    domains={}
    for band in bands:
        ids=np.flatnonzero(starts==band)
        if shared_until is None:domains[(band,False)]=np.arange(ids[0],ids[-1]+2)
        else:
            for common in (True,False):
                selected=ids[(amd[ids]<shared_until-1e-8)==common]
                if len(selected):domains[(band,common)]=np.arange(selected[0],selected[-1]+2)
    bands=list(domains)
    suffix=np.flatnonzero(bmd>=shared_until-1e-8) if shared_until is not None else np.arange(len(bmd))
    if shared_until is not None and len(suffix)<2:
        bands=[band for band in bands if not band[1]]
    if not bands:raise ValueError('该井对仅包含已核验公共井段，没有可独立评价的井段')
    neighbor_domains={False:(bmd,bp,bu)}
    if shared_until is not None:neighbor_domains[True]=(bmd[suffix],bp[suffix],_slice(bu,suffix))
    from .collision_policy import prepare_neighbor_geometry
    def lazy_geometry(points):
        geometry=None;lock=threading.Lock()
        def get():
            nonlocal geometry
            with lock:
                if geometry is None:geometry=prepare_neighbor_geometry(points)
                return geometry
        return get
    neighbor_domains={key:(*value,_binary_digest(value),lazy_geometry(value[1])) for key,value in neighbor_domains.items()}
    parallel_blocks=bool(kwargs.pop('_parallel_blocks',True))
    block_mode=kwargs.pop('_profile_mode','full')=='blocks'
    known_blocks=kwargs.pop('_known_profile_blocks',frozenset())
    profile_from_md=kwargs.pop('_profile_from_md',0.)

    def block_result(md,p,inc,azi,u,db,neighbor_domain,summary_cache=None,block_key=None):
        bmd,bp,bu,neighbor_digest,neighbor_geometry=neighbor_domain
        if not block_mode:return _block(md,p,inc,azi,u,(bmd,bp,bu),model,th,db,neighbor_digest,neighbor_geometry=neighbor_geometry)
        key=block_key or _block_key(md,p,inc,azi,u,neighbor_digest,model,th)
        summary_key=key+':methods-v2:'+float(step).hex()
        cached=scan_cache.read(db,summary_key,summary=True) if summary_cache is None else summary_cache.get(summary_key)
        full=None
        needs_profile=key not in known_blocks or float(md[-1])>=profile_from_md-1e-7
        if cached and needs_profile:
            stored=scan_cache.read(db,key)
            if stored is None:cached=None
            else:full=orjson.loads(stored[0])
        if cached:
            meta=orjson.loads(cached[0]);hit=True
        else:
            full,hit=_block(md,p,inc,azi,u,(bmd,bp,bu),model,th,db,neighbor_digest,neighbor_geometry=neighbor_geometry)
            meta={k:v for k,v in full.items() if k not in ('profile','native_diagnostics')}
            meta['profile_count']=len(full['profile'])
            meta['profile_boundaries']=[[r['md'],r.get('distance_method','closest')] for r in full['profile'] if r['md'] in (float(md[0]),float(md[-1]))]
            meta['stored_risk_segments']=_risk_segments(full['profile'],step)
            scan_cache.write(db,summary_key,orjson.dumps(meta).decode(),summary=True)
        result={**meta,'profile':[r for r in full['profile'] if r['md']>=profile_from_md-1e-7] if full else [],
                'profile_block':{'key':key,'from_md':float(md[0]),'to_md':float(md[-1]),'count':meta['profile_count']}}
        if key not in known_blocks:result['new_profile_block']={'key':key,'payload':full['profile']}
        return result,hit

    def evaluate_band(band,connection=None,summary_cache=None,block_key=None):
        collision_priority.checkpoint(live)
        # Each worker owns its SQLite connection. WAL mode lets independent
        # MD blocks calculate concurrently while preserving the same cache
        # keys and transaction boundaries as the serial implementation.
        idx=domains[band]
        neighbor_domain=neighbor_domains[band[1]]
        if connection is None:
            db=_cache()
            try:
                with scan_cache.buffered(db):
                    block,hit=block_result(amd[idx],ap[idx],ai[idx],aa[idx],_slice(au,idx),db,neighbor_domain,summary_cache,block_key)
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()
        else:
            db=connection
            try:
                with scan_cache.buffered(db):
                    block,hit=block_result(amd[idx],ap[idx],ai[idx],aa[idx],_slice(au,idx),db,neighbor_domain,summary_cache,block_key)
                # Network scans evaluate independent neighbors concurrently.
                # Commit each block so one thread never holds SQLite's single
                # writer lock for the duration of its entire trajectory.
                db.commit()
            except Exception:
                db.rollback()
                raise
        return band,block,hit,float(amd[idx[0]]),float(amd[idx[-1]])

    # A single-neighbor refresh is latency-sensitive. Independent fixed-MD
    # blocks are safe to evaluate concurrently; keep the serial path for
    # short trajectories where thread startup would cost more than it saves.
    if parallel_blocks and len(bands)>=8:
        with ThreadPoolExecutor(max_workers=min(runtime_value('collision.bandWorkers'),len(bands)),
                                thread_name_prefix='anticollision-md') as pool:
            results=list(pool.map(evaluate_band,bands))
    else:
        db=shared_connection if shared_connection is not None else _cache()
        try:
            keys={band:_block_key(amd[idx],ap[idx],ai[idx],aa[idx],_slice(au,idx),neighbor_domains[band[1]][3],model,th)
                  for band,idx in domains.items()} if block_mode else {}
            summaries=scan_cache.read_many(db,[key+':methods-v2:'+float(step).hex() for key in keys.values()],summary=True) if block_mode else None
            results=[evaluate_band(band,db,summaries,keys.get(band)) for band in bands]
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            if shared_connection is None:db.close()
    for _,block,hit,start_md,end_md in sorted(results,key=lambda item:item[0]):
        blocks.append(block)
        (reused if hit else computed).append([start_md,end_md])
    ds=min(blocks,key=lambda r:r['min_distance']);ss=min(blocks,key=sf_order)
    profile=list({(r['md'],r.get('distance_method','closest')):r for block in blocks for r in block['profile']}.values());profile.sort(key=lambda r:(r['md'],r.get('distance_method','closest')))
    risks=_risk_segments(profile,step) if not block_mode else _merge_risk_segments([r for block in blocks for r in block['stored_risk_segments']],step)
    level=_row_risk(ss,th,ds['min_distance'])
    payload={k:v for k,v in ds.items() if k not in ('profile','native_diagnostics','new_profile_block','profile_block','stored_risk_segments','profile_count','profile_boundaries')};payload.update({k:v for k,v in ss.items() if k.startswith('sf_') or k=='sf' or k in SF_DETAIL_FIELDS})
    if block_mode:
        payload['profile_blocks']=[block['profile_block'] for block in blocks]
        boundaries=[tuple(key) for block in blocks for key in block.get('profile_boundaries',[])]
        payload['profile_count']=sum(block['profile_count'] for block in blocks)-(len(boundaries)-len(set(boundaries)))
        payload['profile_boundary_keys']=[{'md':md,'distance_method':method} for md,method in sorted(set(boundaries)) if md in (float(amd[0]),float(amd[-1]))]
        payload['_new_profile_blocks']=[block['new_profile_block'] for block in blocks if 'new_profile_block' in block]
    payload.update(mode='BOTH',risk_level=level,operating_risk_level=level,operating_sf=ss['sf'],spacing_risk_level='RED' if ds['min_distance']<=th.red_distance else 'BLUE',separation_factor_risk_level=_row_risk(ss,th),profile=profile,risk_segments=risks,error_model={**asdict(model),'engine':'wellpath-engine-1.0.0','native_model':au['model']},uncertainty_origin_md={'reference':au.get('uncertainty_origin_md'),'neighbor':bu.get('uncertainty_origin_md')},interpolation_method='wellpath-minimum-curvature',normal_distance=ds['normal_distance'],normal_distance_definition='连接向量在正钻井原生最小曲率切向法平面上的投影长度；不是邻井与法平面的交点距离',horizontal_distance=float(np.linalg.norm(np.asarray(ds['reference_point'])[:2]-np.asarray(ds['neighbor_point'])[:2])),net_distance=ss.get('net_distance'),net_distance_ratio=None,incremental={'reused_ranges':reused,'recomputed_ranges':computed,'reused_blocks':len(reused),'recomputed_blocks':len(computed),'dependency':'geometry+propagated_covariance+neighbor+configuration','cache':'persistent-sqlite'},evaluations={'spacing':{'method':'SPACING','min_distance':ds['min_distance'],'reference_md':ds['reference_md'],'neighbor_md':ds['neighbor_md']},'separation_factor':{'method':'SEPARATION_FACTOR','sf':ss['sf'],'sf_status':ss.get('sf_status'),'reference_md':ss['sf_reference_md'],'neighbor_md':ss['sf_neighbor_md']}},geometry_tolerance_m=model.curve_tolerance_m)
    if model.distance_method=='all':
        summaries=[]
        for method in ('closest','normal_plane','horizontal_plane'):
            values=[m for block in blocks for m in block.get('scan_methods',[]) if m['method']==method and m['status']=='COMPLETED']
            if not values:summaries.append({'method':method,'status':'NO_INTERSECTION'});continue
            center=min(values,key=lambda m:m['min_distance']);minimum=min(values,key=sf_order)
            summaries.append({**center,**{k:v for k,v in minimum.items() if k.startswith('sf')}})
        payload['scan_methods']=summaries
    payload['spacing']=payload['evaluations']['spacing'];payload['separation_factor']=payload['evaluations']['separation_factor']
    payload['survey_models']={'reference':{'model_version':reference_model.model_version,'settings':reference_model.resolved(),'parameter_source':(reference_uncertainty or {}).get('parameter_source','FIELD_CONFIGURATION'),'tool':(reference_uncertainty or {}).get('tool',{})},'neighbor':{'model_version':neighbor_model.model_version,'settings':neighbor_model.resolved(),'parameter_source':(neighbor_uncertainty or {}).get('parameter_source','FIELD_CONFIGURATION'),'tool':(neighbor_uncertainty or {}).get('tool',{})}}
    # Blocks have already normalized every profile value before durable
    # storage. Rewalking 50 complete profiles on every append creates millions
    # of Python objects without changing a value.
    payload.pop('profile')
    new_blocks=payload.pop('_new_profile_blocks',None)
    payload=clean_json(payload);payload['profile']=profile
    if new_blocks is not None:payload['_new_profile_blocks']=new_blocks
    return CollisionResult(payload)

def _risk_segments(profile,step):
    risks=[]
    for r in profile:
        if r['risk_level']=='BLUE':continue
        if risks and risks[-1]['risk_level']==r['risk_level'] and r['md']-risks[-1]['end_md']<=step*2+1e-8:
            last=risks[-1];last['end_md']=r['md']
            last['min_sf']=min((v for v in (last['min_sf'],r['sf']) if v is not None),default=None)
            last['min_center_distance']=min(last['min_center_distance'],r['center_distance'])
        else:risks.append({'start_md':r['md'],'end_md':r['md'],'risk_level':r['risk_level'],'min_sf':r['sf'],'min_center_distance':r['center_distance']})
        if r.get('sf_status')=='ELLIPSOIDS_OVERLAP' or risks[-1].get('sf_status')=='ELLIPSOIDS_OVERLAP':
            risks[-1].update(sf_status='ELLIPSOIDS_OVERLAP',min_sf=None)
    return risks

def _merge_risk_segments(segments,step):
    merged=[]
    for r in sorted(segments,key=lambda r:r['start_md']):
        if merged and merged[-1]['risk_level']==r['risk_level'] and r['start_md']-merged[-1]['end_md']<=step*2+1e-8:
            last=merged[-1];last['end_md']=max(last['end_md'],r['end_md'])
            last['min_sf']=min((v for v in (last['min_sf'],r['min_sf']) if v is not None),default=None)
            last['min_center_distance']=min(last['min_center_distance'],r['min_center_distance'])
        else:merged.append(dict(r))
        if r.get('sf_status')=='ELLIPSOIDS_OVERLAP' or merged[-1].get('sf_status')=='ELLIPSOIDS_OVERLAP':
            merged[-1].update(sf_status='ELLIPSOIDS_OVERLAP',min_sf=None)
    return merged

def scan_network(reference,neighbors,step=1.,error_model=None,thresholds=None,incremental_from_md=None,incremental_to_md=None,*,reference_uncertainty=None,neighbor_uncertainties=None,reference_topology=None,neighbor_topologies=None,evaluation_from_md=None,screening=None,evaluation_checkpoints_md=(),profile_mode='full',known_profile_blocks=(),profile_from_md=0.):
    t=time.perf_counter();pairs=[];failed=[];screened=[]
    if evaluation_from_md is not None and len(reference)>=2 and float(evaluation_from_md)>=float(reference[-1].md)-1e-7:
        raise ValueError('增量评价起点之后没有有效新增轨迹段')
    live=collision_priority.is_live()
    collision_priority.checkpoint(live)
    model=(error_model or ErrorModelConfig()).calculation_policy(_model_type(reference_uncertainty['settings']) if reference_uncertainty else None); th=thresholds or CollisionThresholds()
    coarse_step=max(float(step),10.)
    reference_model=model.for_survey(reference_uncertainty)
    known_profile_blocks=frozenset(known_profile_blocks)
    def bound(rows,survey_model):
        if len(rows)<2: raise ValueError('防碰至少需要两个真实测点')
        # End-station boxes do not enclose curved segments (a returning arc
        # can extend outside both endpoints). The supplied MC sampler bounds
        # chord height; inflate its box by that bound before excluding wells.
        prepared=_prepare(rows,coarse_step,survey_model)
        _,pts,_,_,u=prepared
        radius=float(np.max(np.asarray(u.get('radius_m',0),dtype=float)))
        return pts.min(axis=0)-model.curve_tolerance_m,pts.max(axis=0)+model.curve_tolerance_m,radius,prepared
    profiles=neighbor_uncertainties or [None]*len(neighbors)
    from .branch_topology import shared_prefix,POLICY_VERSION
    topology_inputs=neighbor_topologies or [None]*len(neighbors)
    if len(topology_inputs)!=len(neighbors):raise ValueError('邻井分支资料与所选版本数不一致')
    topology={version:shared_prefix(reference,stations,reference_topology,topo)
              for (_,version,stations),topo in zip(neighbors,topology_inputs)}
    if len(profiles)!=len(neighbors):raise ValueError('邻井误差参数与所选版本数不一致')
    reference_error=None
    try:
        rlo,rhi,rr,rprepared=bound(reference,reference_model)
        if evaluation_from_md is not None:
            # Propagate from the original tie-on, then restrict discovery to
            # the new interval too. Include its exact start even off the grid.
            rprepared=_checkpoint_arrays(rprepared,reference,[evaluation_from_md])
            md,points,inc,azi,u=rprepared
            ids=np.flatnonzero(md>=float(evaluation_from_md)-1e-7)
            if len(ids)<2:raise ValueError('增量评价区间至少需要两个有效轨迹点')
            discovery=(md[ids],points[ids],inc[ids],azi[ids],_slice(u,ids))
            rlo=points[ids].min(axis=0)-model.curve_tolerance_m
            rhi=points[ids].max(axis=0)+model.curve_tolerance_m
            rr=float(np.max(np.asarray(discovery[4].get('radius_m',0),dtype=float)))
        else:discovery=rprepared
    except ValueError as e:
        reference_error=str(e)
        failed.append({'scope':'REFERENCE','reason':reference_error})
    def prepare_neighbor(item):
        collision_priority.checkpoint(live)
        (well_id,version_id,stations),profile=item
        try:
            survey_model=model.for_survey(profile)
            nlo,nhi,nr,nprepared=bound(stations,survey_model)
            validate_uncertainty_pair(model.sf_calculation_method,discovery[-1],nprepared[-1])
            gap=np.maximum(0,np.maximum(rlo-nhi,nlo-rhi))
            lower=float(np.linalg.norm(gap))
            # Sum is an upper bound for all three native SF denominator
            # conventions, including the optional independent PA component.
            boundary=model.k*(rr+nr+model.radii_margin_m+model.sigma_pa_m)+model.radii_margin_m
            risk_limit=boundary*max(th.yellow_sf,1.0)+th.red_distance
            sf_lower=lower/boundary if boundary>0 else math.inf
            return ('OK',(lower,well_id,version_id,stations,risk_limit,sf_lower,profile,nprepared,survey_model))
        except ValueError as e:
            return ('FAILED',{'neighbor_well_id':well_id,'neighbor_survey_version_id':version_id,'reason':str(e)})

    neighbor_inputs=list(zip(neighbors if reference_error is None else [],profiles))
    if len(neighbor_inputs)>=4:
        with ThreadPoolExecutor(max_workers=min(runtime_value('collision.boundWorkers'),len(neighbor_inputs)),thread_name_prefix='anticollision-bound') as pool:
            prepared_neighbors=list(pool.map(prepare_neighbor,neighbor_inputs))
    else:
        prepared_neighbors=[prepare_neighbor(item) for item in neighbor_inputs]
    ordered=[value for status,value in prepared_neighbors if status=='OK']
    failed.extend(value for status,value in prepared_neighbors if status=='FAILED')
    from .neighbor_screening import settings as screening_settings,describe_prepared,candidates as screening_candidates
    screening_config=screening_settings(screening)
    diagnostics={'method':screening_config['method'],'interpolation':'minimum_curvature'}
    auto_candidates=set()
    if ordered:
        ref_descriptor=describe_prepared(discovery,reference_model,screening_config['segment_length_m'])
        descriptors=[{'id':i,'descriptor':describe_prepared(item[7],item[8],screening_config['segment_length_m'])} for i,item in enumerate(ordered)]
        phase=screening_candidates([ref_descriptor],descriptors,screening_config,model,th)
        auto_candidates={id(ordered[row['id']]) for row in phase['decisions'] if row['automatic']}
        diagnostics=phase['diagnostics']
    ordered.sort(key=lambda x:x[0])
    best_distance=best_sf=math.inf
    reference_fine=rprepared if not reference_error and math.isclose(coarse_step,float(step)) else None
    if ordered and reference_fine is None:
        reference_fine=_fine_preparation(reference,step,reference_model,rprepared)
    checkpoints=list(evaluation_checkpoints_md)
    if evaluation_from_md is not None:checkpoints.append(evaluation_from_md)
    if reference_fine is not None and checkpoints:
        reference_fine=_checkpoint_arrays(reference_fine,reference,checkpoints)
    if reference_fine is not None and evaluation_from_md is not None:
        md,points,inc,azi,u=reference_fine
        ids=np.flatnonzero(md>=float(evaluation_from_md)-1e-7)
        if len(ids)<2:raise ValueError('增量评价区间至少需要两个有效轨迹点')
        reference_fine=(md[ids],points[ids],inc[ids],azi[ids],_slice(u,ids))

    def evaluate_neighbor(item,connection=None):
        collision_priority.checkpoint(live)
        lower,well_id,version_id,stations,risk_limit,sf_lower,profile,nprepared,survey_model=item
        try:
            neighbor_fine=nprepared if math.isclose(coarse_step,float(step)) else _fine_preparation(stations,step,survey_model,nprepared)
            pair={**scan_pair(reference,stations,step,error_model,thresholds,
                              reference_uncertainty=reference_uncertainty,
                              neighbor_uncertainty=profile,
                              _prepared=(reference_fine,neighbor_fine),
                              _cache_connection=connection,
                              _shared_until_md=topology[version_id].get('through_md'),
                              _profile_mode=profile_mode,_known_profile_blocks=known_profile_blocks,_profile_from_md=profile_from_md,
                              _live_collision=live,
                              _parallel_blocks=False).to_dict(),
                  'neighbor_well_id':well_id,'neighbor_survey_version_id':version_id}
            pair['branch_evaluation']=topology[version_id]
            return ('OK',item,pair)
        except ValueError as e:
            return ('FAILED',item,{'neighbor_well_id':well_id,'neighbor_survey_version_id':version_id,'reason':str(e)})

    # Evaluate the nearest candidate first so the conservative AABB screen has
    # a proven best distance/SF. Remaining candidates are independent and can
    # run concurrently; using the first result as the screen baseline may do
    # a little extra work, but never excludes a candidate that could be risky.
    candidates=[]
    if ordered:
        first=evaluate_neighbor(ordered[0])
        if first[0]=='OK':
            pairs.append(first[2]);best_distance=min(best_distance,first[2]['min_distance'])
            if first[2]['sf'] is not None:best_sf=min(best_sf,first[2]['sf'])
        else: failed.append(first[2])
        for item in ordered[1:]:
            lower,well_id,version_id,stations,risk_limit,sf_lower,profile,nprepared,survey_model=item
            if id(item) not in auto_candidates and model.distance_method=='closest' and model.radius_method in ('legacy','auto','major_axis','pedal_curve') and not model.reference_diameter_m and not model.neighbor_diameter_m and 'diameter_profile' not in discovery[4] and 'diameter_profile' not in nprepared[4] and lower>risk_limit and lower>best_distance and sf_lower>best_sf:
                screened.append({'neighbor_well_id':well_id,'neighbor_survey_version_id':version_id,
                                 'lower_bound_distance':lower,'lower_bound_sf':sf_lower if math.isfinite(sf_lower) else None,
                                 'risk_limit_distance':risk_limit,
                                 'reason':'uncertainty-expanded N/E/TVD boxes disjoint'})
            else:
                candidates.append(item)
    if len(candidates)>=2:
        # Bound each scan's native kernels so simultaneous wells do not
        # multiply runnable threads and compete with interactive requests.
        workers=min(runtime_value('collision.pairWorkers'),len(candidates))
        remaining=iter(enumerate(candidates));next_lock=threading.Lock()
        def evaluate_worker(_):
            # Connections stay on their owning thread. Reopening one per
            # neighbor repeatedly closes the last WAL reader/writer and can
            # trigger checkpoints during a short incremental network scan.
            db=_cache();values=[]
            try:
                with scan_cache.buffered(db,max_pending_bytes=4*1024*1024):
                    while True:
                        with next_lock:
                            item=next(remaining,None)
                        if item is None:break
                        index,candidate=item
                        values.append((index,evaluate_neighbor(candidate,db)))
                return values
            finally:db.close()
        with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='anticollision-pair') as pool:
            batches=list(pool.map(evaluate_worker,range(workers)))
        evaluated=[value for _,value in sorted((row for batch in batches for row in batch),key=lambda row:row[0])]
    else:
        evaluated=[evaluate_neighbor(item) for item in candidates]
    for status,item,value in evaluated:
        if status=='FAILED':
            failed.append(value);continue
        pairs.append(value);best_distance=min(best_distance,value['min_distance'])
        if value['sf'] is not None:best_sf=min(best_sf,value['sf'])
    nearest=min(pairs,key=lambda r:r['min_distance']) if pairs else None
    rank={'RED':0,'ORANGE':1,'YELLOW':2,'BLUE':3,'UNKNOWN':4}
    level=min((p['risk_level'] for p in pairs),key=rank.get,default=('BLUE' if screened and not failed else 'UNKNOWN'))
    # A partial network cannot certify uncomputed well pairs as safe. Preserve
    # any proven danger; otherwise expose an explicitly unevaluated aggregate.
    if failed and level=='BLUE':level='UNKNOWN'
    reused_ranges=[{'from_md':r[0],'to_md':r[1],'neighbor_well_id':p['neighbor_well_id'],'neighbor_survey_version_id':p['neighbor_survey_version_id']} for p in pairs for r in p['incremental']['reused_ranges']]
    recomputed_ranges=[{'from_md':r[0],'to_md':r[1],'neighbor_well_id':p['neighbor_well_id'],'neighbor_survey_version_id':p['neighbor_survey_version_id']} for p in pairs for r in p['incremental']['recomputed_ranges']]
    new_profile_blocks={row['key']:row for p in pairs for row in p.pop('_new_profile_blocks',[])}
    minimum_pair=min(pairs,key=sf_order,default={})
    return {'evaluation_policy_version':POLICY_VERSION,'sf_policy_version':SF_POLICY_VERSION,'sf_status':minimum_pair.get('sf_status'),'topology_warnings':[{'neighbor_survey_version_id':vid,**info} for vid,info in topology.items() if info['status']=='UNCONFIRMED_SHARED_PREFIX'],'profile_block_data':list(new_profile_blocks.values()),'evaluation_from_md':evaluation_from_md,'status':'INCOMPLETE' if failed else 'COMPLETED','mode':'BOTH','risk_level':level,'operating_risk_level':level,'pairs':pairs,'results':pairs,'candidate_count':len(pairs),'prefiltered_count':len(screened),'operational_risk_level':level,'nearest_pair':nearest,'candidate_pairs':[p['neighbor_well_id'] for p in pairs],'candidate_well_ids':[p['neighbor_well_id'] for p in pairs],'screened_well_ids':[p['neighbor_well_id'] for p in screened],'screened_pairs':screened,'neighbor_count':len(neighbors),'scanned_pair_count':len(pairs),'screened_pair_count':len(screened),'failed_pairs':failed,'minimum_sf':minimum_pair.get('sf'),'min_distance':nearest['min_distance'] if nearest else None,'risk_segments':[{**s,'neighbor_well_id':p['neighbor_well_id'],'neighbor_survey_version_id':p['neighbor_survey_version_id']} for p in pairs for s in p['risk_segments']],'reused_md_ranges':reused_ranges,'recomputed_md_ranges':recomputed_ranges,'affected_md_range':[incremental_from_md,incremental_to_md],'incremental':{'requested_from_md':incremental_from_md,'requested_to_md':incremental_to_md,'reused_blocks':sum(p['incremental']['reused_blocks'] for p in pairs),'recomputed_blocks':sum(p['incremental']['recomputed_blocks'] for p in pairs),'dependency_checked':True},'elapsed_seconds':time.perf_counter()-t,'screening':{**diagnostics,'note':'候选段按最小曲率几何、各井误差包络和安全距离初筛；精细扫描复用未变化测深块'},'engine':'wellpath-engine-1.0.0'}
