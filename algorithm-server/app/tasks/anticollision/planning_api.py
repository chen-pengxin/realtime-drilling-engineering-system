"""Collision-owned adapters for repeated planning queries; existing kernels only."""
from collections import OrderedDict
from concurrent.futures import Future
import secrets
import hashlib
from threading import Lock
import time
from types import SimpleNamespace
import numpy as np
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
import orjson
from app.shared.numeric_wire import encode,decode
from app.shared.trajectory.min_curvature import SurveyStation
from .evaluation import _prepare,ErrorModelConfig,scan_network
from .collision_policy import scan_policy,prepare_neighbor_geometry,planned_interval
from app.shared.trajectory.uncertainty_policy import supports_legacy_sf_shortcut

router=APIRouter(prefix='/api/algorithm/anti-collision/planning')
_contexts=OrderedDict();_lock=Lock();_preparing={}
_MAX_BYTES=128*1024*1024
_MAX_EVALUATION_BYTES=2*1024*1024


def _bytes(value,seen=None):
    seen=set() if seen is None else seen
    if id(value) in seen:return 0
    seen.add(id(value))
    if isinstance(value,np.ndarray):return value.nbytes
    if isinstance(value,dict):return sum(_bytes(v,seen) for v in value.values())
    if isinstance(value,(tuple,list)):return sum(_bytes(v,seen) for v in value)
    if hasattr(value,'__dict__'):return _bytes(vars(value),seen)
    return 0


@router.post('/context')
def prepare(payload:dict):
    # Identical immutable neighbor/policy inputs are common to solver races.
    # Lease the same bounded context instead of evicting each other's copies.
    fingerprint=hashlib.sha256(orjson.dumps(payload,option=orjson.OPT_SORT_KEYS)).digest()
    with _lock:
        for key,context in _contexts.items():
            if context['fingerprint']==fingerprint and time.monotonic()-context['used']<=900:
                context['leases']+=1;context['used']=time.monotonic()
                _contexts.move_to_end(key)
                return dict(context=key,neighbor_count=len(context['prepared']))
        future=_preparing.get(fingerprint)
        owner=future is None
        if owner:
            future=Future();_preparing[fingerprint]=future
    if not owner:
        key=future.result()
        with _lock:
            context=_contexts.get(key)
            if context is not None:
                context['leases']+=1;context['used']=time.monotonic()
                _contexts.move_to_end(key)
                return dict(context=key,neighbor_count=len(context['prepared']))
        # An owner may finish and release before its follower resumes.
        return prepare(payload)
    try:
        result=_prepare_context(payload,fingerprint)
        future.set_result(result['context'])
        return result
    except BaseException as error:
        future.set_exception(error)
        raise
    finally:
        with _lock:_preparing.pop(fingerprint,None)


def _prepare_context(payload,fingerprint):
    value=decode(payload);policy=ErrorModelConfig(**value['policy'])
    if len(value['obstacles'])!=len(value['profiles']) or not 1<=len(value['obstacles'])<=200:raise ValueError('邻井与误差参数数量不匹配')
    prepared=[_prepare([SurveyStation(*r) for r in rows],float(value['step']),policy.for_survey(p)) for rows,p in zip(value['obstacles'],value['profiles'])]
    geometry=[prepare_neighbor_geometry(p) for _,p,_,_,_ in prepared]
    center=value.get('centerline')
    size=_bytes(prepared)+_bytes(geometry)+_bytes(center)
    if center and center['kind']=='native':
        from scipy.spatial import cKDTree
        from wellpath.planning.replanning_problem import OffsetPolyline
        center['opt']=[OffsetPolyline(n['opt']) for n in center['neighbors']]
        center['dense']=[OffsetPolyline(n['scan']) for n in center['neighbors']]
        center['ranking_radii']=np.concatenate([n['opt']['radius'] for n in center['neighbors']])
        center['ranking_tree']=cKDTree(np.vstack([n['opt']['positions'] for n in center['neighbors']]))
    elif center and center['kind']=='generic':
        if center.get('legacy_cfg'):
            from wellpath.planning.problem import PlanningProblem
            center['engine']=PlanningProblem(center['legacy_cfg']).engine
        else:
            center['engine']=SimpleNamespace(settings=center['settings'],neighbors=center['neighbors'],
                problem=SimpleNamespace(n=center['n'],arc_segment_model=center['arc_segment_model']),centerline_cache={},screening=center['screening'])
    # Include polyline indexes and conservative duplicate array accounting.
    size+=_bytes(center)
    if size>_MAX_BYTES:raise ValueError('防碰核验上下文超出缓存上限')
    key=secrets.token_hex(24);now=time.monotonic()
    with _lock:
        # A concurrent request may have prepared the same input meanwhile.
        for existing,context in _contexts.items():
            if context['fingerprint']==fingerprint and now-context['used']<=900:
                context['leases']+=1;context['used']=now
                _contexts.move_to_end(existing)
                return dict(context=existing,neighbor_count=len(context['prepared']))
        for old in list(_contexts):
            if now-_contexts[old]['used']>900:_contexts.pop(old)
        while _contexts and (len(_contexts)>=16 or sum(c['size'] for c in _contexts.values())+size>_MAX_BYTES):_contexts.popitem(last=False)
        _contexts[key]=dict(prepared=prepared,geometry=geometry,policy=policy,center=center,size=size,used=now,lock=Lock(),fingerprint=fingerprint,leases=1,evaluations=OrderedDict(),evaluation_bytes=0)
    return dict(context=key,neighbor_count=len(prepared))


@router.post('/evaluate')
def evaluate(payload:dict):
    value=decode(payload)
    with _lock:
        context=_contexts.get(value['context'])
        if context is None:raise HTTPException(status_code=409,detail='防碰核验上下文已过期，请重新准备')
        context['used']=time.monotonic();_contexts.move_to_end(value['context'])
    started=time.perf_counter()
    if value.get('evaluation') is not None:
        if not context['center'] or not context['center'].get('legacy_cfg'):raise ValueError('当前防碰策略不接受旧版核验协议')
        evaluation=value['evaluation']
        with context['lock']:
            result=context['center']['engine'].evaluate(evaluation['e'],evaluation['factor'],evaluation['refine'])
        return Response(orjson.dumps(encode({'separation':result})),media_type='application/json')
    evaluation_key=hashlib.sha256(orjson.dumps({k:v for k,v in payload.items() if k!='context'},option=orjson.OPT_SORT_KEYS)).digest()
    md,p,inc,azi,u=(value[k] for k in ('md','points','inc','azi','u'))
    if md.ndim!=1 or p.shape!=(len(md),3) or inc.shape!=md.shape or azi.shape!=md.shape or not all(np.isfinite(v).all() for v in (md,p,inc,azi)):raise ValueError('核验轨迹数组不匹配')
    rows=[];centers=[];native_details=[];native_profiles=[]
    with context['lock']:
        cached=context['evaluations'].get(evaluation_key)
        if cached is not None:
            context['evaluations'].move_to_end(evaluation_key)
            answer=orjson.loads(cached)
            answer.update(cache_hit=True,calculation_seconds=time.perf_counter()-started)
            return Response(orjson.dumps(answer),media_type='application/json')
        policy=context['policy'];center=context['center']
        # The vendor shortcut implements only the unmodified major-axis sum.
        # Any other configured SF combination must use the shared policy
        # kernel so PA uncertainty, surface margin and the selected formula
        # are present in both values and the reported envelope.
        legacy_native=(center and center['kind']=='native'
                       and supports_legacy_sf_shortcut(policy))
        for index,((nmd,np_,_,_,nu),geometry) in enumerate(zip(context['prepared'],context['geometry'])):
            try:
                if legacy_native:
                    from wellpath.anticollision.methods.separation_factor import pointwise_separation_minimum
                    other=center['neighbors'][index]['scan' if value['dense'] else 'opt']
                    scan=pointwise_separation_minimum(p,other['positions'],ra=u['radius_m'],rb=other['radius'],k=policy.k,block_rows=128,block_columns=128,sf_method='major_axis_sum')
                    result={'md':md,'sf':scan['minimum_by_a']}
                    i,j=scan['reference_index'],scan['offset_index']
                    native_details.append(dict(neighbor=other['name'],minimum_sf=scan['minimum_sf'],
                        reference_md_m=float(md[i]),offset_md_m=float(other['md'][j]),
                        center_distance_at_sf_min_m=scan['centerline_distance_m'],
                        reference_radius_m=float(u['radius_m'][i]),offset_radius_m=float(other['radius'][j]),
                        combined_boundary_m=scan['combined_error_boundary_m'],sf_screening=scan['screening']))
                    native_profiles.append(dict(neighbor=other['name'],minimum_sf=scan['minimum_by_a'],matching_index=scan['offset_indices_by_a']))
                else:result=scan_policy(md,p,inc,azi,u,(nmd,np_,nu),policy,neighbor_geometry=geometry,metrics_only=True)
            except ValueError as error:
                if '没有有效交点' not in str(error):raise
                result=[]
            rows.append(result)
        center=context['center']
        if center and center['kind']=='native':
            from wellpath.planning.replanning_problem import Profiler
            polylines=center['dense' if value['dense'] else 'opt']
            for i,poly in enumerate(polylines):
                item=poly.minimum(p,float(value['centerline']['sagitta']),Profiler())
                item['neighbor']=center['neighbors'][i]['name'];centers.append(item)
        elif center and center['kind']=='generic':
            from wellpath.anticollision.engine import SeparationEngine
            centers=SeparationEngine.centerline_details(center['engine'],value['centerline'])
        body=orjson.dumps(encode(dict(pairs=rows,centers=centers,native_details=native_details,native_profiles=native_profiles,cache_hit=False,calculation_seconds=time.perf_counter()-started)))
        # Exact complete-input reuse only: no quantization of trajectory,
        # uncertainty, scan density, or centerline error bounds.
        if len(body)<=_MAX_EVALUATION_BYTES:
            with _lock:
                context['evaluations'][evaluation_key]=body
                context['evaluation_bytes']+=len(body);context['size']+=len(body)
                while context['evaluation_bytes']>_MAX_EVALUATION_BYTES:
                    _,old=context['evaluations'].popitem(last=False)
                    context['evaluation_bytes']-=len(old);context['size']-=len(old)
                while _contexts and sum(c['size'] for c in _contexts.values())>_MAX_BYTES:
                    _contexts.popitem(last=False)
    return Response(body,media_type='application/json')


@router.post('/release')
def release(payload:dict):
    with _lock:
        context=_contexts.get(payload['context'])
        if context is not None:
            context['leases']-=1
            if context['leases']<=0:_contexts.pop(payload['context'],None)
    return dict(released=True)


@router.post('/rank')
def rank_candidates(payload:dict):
    # This is the existing initialization ordering heuristic, not a safety
    # certificate. Every accepted candidate still receives full verification.
    value=decode(payload)
    with _lock:
        context=_contexts.get(value['context'])
        if context is None:raise HTTPException(status_code=409,detail='防碰核验上下文已过期，请重新准备')
        context['used']=time.monotonic();_contexts.move_to_end(value['context'])
    center=context['center'];points=value['points'];start_radius=float(value['start_radius'])
    if not center or center['kind']!='native':raise ValueError('当前防碰策略不支持初值候选排序')
    if points.ndim!=3 or points.shape[-1]!=3 or len(points)>128 or not np.isfinite(points).all() or not np.isfinite(start_radius) or start_radius<0:raise ValueError('初值候选数组无效')
    tree=center['ranking_tree'];radii=center['ranking_radii'];scores=[]
    for nominal in points:
        distance,ids=tree.query(nominal,k=min(8,len(radii)))
        scores.append(float(np.min(distance/np.maximum(start_radius+radii[ids],1e-12))))
    return Response(orjson.dumps(encode(dict(scores=np.asarray(scores)))),media_type='application/json')


@router.post('/review')
def review(payload:dict,request:Request=None):
    neighbors=payload['neighbors'];start=payload['start_md']
    result=scan_network([SurveyStation.from_record(r) for r in payload['reference']],
        [(n['well_id'],n['survey_version_id'],[SurveyStation.from_record(r) for r in n['stations']]) for n in neighbors],
        payload['step'],ErrorModelConfig(**payload['error_model']),reference_uncertainty=payload.get('reference_uncertainty'),
        neighbor_uncertainties=[n.get('uncertainty') for n in neighbors],reference_topology=payload.get('reference_topology'),
        neighbor_topologies=[n.get('branch_topology') for n in neighbors],evaluation_from_md=start,screening=payload.get('screening'))
    # Next control consumes the native minima on the interval already scoped
    # in scan_network; the legacy review response keeps its display profile.
    if not payload.get('scoped_pair_minima'):
        result=planned_interval(result,start)
    # Internal clients can reconstruct these aliases without transmitting
    # every per-metre profile two or three times. All unique rows and fields
    # remain present, and callers without negotiation keep the old contract.
    if request is not None and request.headers.get('x-collision-profile-references')=='1':
        result={k:v for k,v in result.items() if k!='pairs'}
        nearest=result.get('nearest_pair')
        if nearest is not None:
            index=next(i for i,pair in enumerate(result['results']) if pair is nearest)
            result['nearest_pair']={k:v for k,v in nearest.items() if k!='profile'}
            result['_profile_references']={'nearest_pair_index':index}
        else:result['_profile_references']={'nearest_pair_index':None}
    return Response(orjson.dumps(result),media_type='application/json')


@router.post('/native-summary')
def summarize_native(payload:dict):
    from .planning_summary import native_summary
    value=decode(payload)
    return Response(orjson.dumps(native_summary(value['final'],value['neighbors'],value['identities'])),media_type='application/json')
