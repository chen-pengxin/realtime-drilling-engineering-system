"""Scene recognition from canonical measurements, target and selected neighbors."""
import math
import numpy as np
SCENES=('DROP','BUILD','TURN','HOLD','OBSTACLE')

def ray_hits_target(start,direction,target,tolerance):
    """Forward-ray hit, not simply distance from the current point to the center."""
    center=np.array([target.north,target.east,target.tvd],float)
    if target.kind.upper() in ('BOX','RECTANGLE'):
        half=np.array([target.tolerance_north,target.tolerance_east,target.tolerance_tvd]);lo,hi=0.,math.inf
        for delta,axis,extent in zip(center-start,direction,half):
            if abs(axis)<1e-12:
                if abs(delta)>extent:return False
            else:
                x,y=sorted(((delta-extent)/axis,(delta+extent)/axis));lo=max(lo,x);hi=min(hi,y)
        return bool(hi>=lo and hi>=0)
    distance=center-start;along=max(0.,float(distance@direction))
    return bool(np.linalg.norm(distance-along*direction)<=tolerance+1e-9)


def _stations(survey):
    from app.shared.trajectory.min_curvature import SurveyStation,compute_minimum_curvature
    if survey.canonical_coordinates:
        if any(s.north is None or s.east is None or s.tvd is None for s in survey.stations):raise ValueError('归算坐标不完整，不能判定无需调整')
        return [SurveyStation(s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd) for s in survey.stations]
    return compute_minimum_curvature([s.model_dump() for s in survey.stations],(survey.origin_north,survey.origin_east,survey.origin_tvd))


def _future_collision(p,start,direction,distance):
    # This is an assessment of continuing the current trend, not an optimizer
    # task. Preserve measured-history uncertainty and inspect only future MD.
    from app.tasks.anticollision.evaluation import scan_network,ErrorModelConfig,CollisionThresholds
    from app.shared.trajectory.min_curvature import SurveyStation
    history=_stations(p.history) if p.history else []
    history=[s for s in history if s.md<p.start_md-1e-8]
    history.append(SurveyStation(p.start_md,p.start_inclination,p.start_azimuth,*start))
    for length in np.linspace(0,max(distance,.001),max(2,int(math.ceil(distance/30))+1))[1:]:
        history.append(SurveyStation(p.start_md+float(length),p.start_inclination,p.start_azimuth,*(start+length*direction)))
    result=scan_network(history,[(o.well_id or i+1,o.survey_version_id,_stations(o)) for i,o in enumerate(p.obstacles)],step=p.scan_step,error_model=ErrorModelConfig(**p.error_model.model_dump()),thresholds=CollisionThresholds(red_distance=p.centerline_min_distance_m,orange_sf=p.minimum_sf,yellow_sf=max(2.5,p.minimum_sf)),incremental_from_md=p.start_md,evaluation_from_md=p.start_md,reference_uncertainty=p.history.uncertainty.model_dump() if p.history and p.history.uncertainty else None,neighbor_uncertainties=[o.uncertainty.model_dump() if o.uncertainty else None for o in p.obstacles],screening=p.screening.model_dump())
    if result.get('failed_pairs') or result.get('status') not in ('COMPLETED',None):raise ValueError('邻井趋势防碰评估未完成，不能判定无需调整')
    return any((r.get('sf') is not None and r['sf']<=p.minimum_sf) or r.get('min_distance',math.inf)<=p.centerline_min_distance_m for r in result.get('pairs',[]))


def recognize(p):
    from app.tasks.anticollision.continuous_distance import centerline_minimum_distance
    start=np.array([p.start_north,p.start_east,p.start_tvd]);target=np.array([p.target.north,p.target.east,p.target.tvd]);d=target-start
    i,a=np.radians([p.start_inclination,p.start_azimuth]);v=np.array([np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)])
    miss=float(np.linalg.norm(d-max(0,float(d@v))*v));di=math.degrees(math.atan2(np.linalg.norm(d[:2]),d[2]))-p.start_inclination
    da=(math.degrees(math.atan2(d[1],d[0]))-p.start_azimuth+180)%360-180
    length=max(0.,float(d@v),float(np.linalg.norm(d)));end=start+v*length;nearest=math.inf
    for neighbor in p.obstacles:
        rows=_stations(neighbor)
        if len(rows)>1:nearest=min(nearest,centerline_minimum_distance([start,end],[[s.north,s.east,s.tvd] for s in rows])['distance_m'])
    from types import SimpleNamespace
    zone=p.native_options.get('target_zone') or {}
    region=SimpleNamespace(**{**p.target.model_dump(),**zone})
    hit=ray_hits_target(start,v,region,float(zone.get('radius',p.target_tolerance_m)))
    collision=nearest<=p.centerline_min_distance_m or bool(p.native_options.get('known_collision_risk'))
    if not collision and p.obstacles:collision=_future_collision(p,start,v,length)
    scene='OBSTACLE' if collision else 'NO_ADJUSTMENT' if hit else 'TURN' if abs(da)>6 else 'BUILD' if di>3 else 'DROP' if di< -3 else 'HOLD'
    return {'scene':scene,'requires_adjustment':scene in SCENES,'trend_hits_target':hit,'collision_risk':collision,'trend_miss_m':miss,'inclination_difference_deg':di,'azimuth_difference_deg':da,'nearest_channel_distance_m':nearest if math.isfinite(nearest) else None}



def _segment_bounds(profile):
    if profile.get('constraintMode','GLOBAL')!='PER_SEGMENT':return []
    options=profile.get('nativeOptions') or {};mode=options.get('trajectory_mode','arc-straight')
    result=[]
    for i,row in enumerate(profile.get('segmentBounds') or []):
        straight=mode!='arc' and ((i%2==0)==(mode=='straight-arc'))
        bound={'length_m':row.get('length_m',[row.get('minLength'),row.get('maxLength')]),
               'dls_deg_per_30m':[0,0] if straight else row.get('dls_deg_per_30m',[row.get('minDls'),row.get('maxDls')])}
        if 'start_toolface_deg' in row:bound['start_toolface_deg']=row['start_toolface_deg']
        result.append(bound)
    return result


def resolve(payload):
    from copy import deepcopy
    from app.schemas import PlanningInput
    raw=deepcopy(payload);options=dict(raw.get('native_options') or {});profiles=options.pop('scenario_profiles',{})
    # A request crosses the HTTP handler and its isolated worker. Resolve only
    # once so the selected profile's target/tolerance cannot reclassify itself.
    resolved=options.get('scene_resolution')
    if resolved and not profiles and resolved.get('selected_scene')!='TREND':
        raw['native_options']=options
        return PlanningInput.model_validate(raw),resolved
    if options.get('planning_scene')=='TREND':options.pop('planning_scene');options['scene_selection']='AUTO'
    provisional=PlanningInput.model_validate({**raw,'native_options':options})
    identified=recognize(provisional);selection=options.get('scene_selection','MANUAL' if options.get('planning_scene') else 'AUTO')
    scene=options.get('planning_scene') or identified['scene']
    # The UI recognizes against its chosen business target before loading a
    # scene target override. Preserve that resolved selection; background jobs
    # without a scene still perform the same geometry classification here.
    if selection=='AUTO' and not options.get('planning_scene'):scene=identified['scene']
    if identified['scene']=='OBSTACLE':scene='OBSTACLE'
    if identified['scene']=='NO_ADJUSTMENT':
        scene='NO_ADJUSTMENT'
        audit={**identified,'selected_scene':scene,'selection':selection}
        options.update(planning_scene=scene,scene_selection=selection,scene_resolution=audit);raw['native_options']=options
        return PlanningInput.model_validate(raw),audit
    if scene not in SCENES:raise ValueError('未知再规划场景')
    # Same-scene UI requests already contain that scene's task edits. Automatic
    # jobs, or a newly recognized scene, load its entire independent snapshot.
    if profiles and (not options.get('planning_scene') or scene!=options.get('planning_scene')):
        profile=profiles.get(scene)
        if not isinstance(profile,dict):raise ValueError('缺少当前场景的完整配置')
        for key,field in {'solver':'solver','maxDoglegDegPer30m':'max_dogleg_deg_per_30m','minDoglegDegPer30m':'min_dogleg_deg_per_30m','minSegmentLength':'min_segment_length','maxSegmentLength':'max_segment_length','minimumSf':'minimum_sf','targetToleranceM':'target_tolerance_m','maxIterations':'max_iterations','maxToolfaceChangeDeg':'max_toolface_change_deg','maxInclinationRateDegPer30m':'max_inclination_rate_deg_per_30m','maxAzimuthRateDegPer30m':'max_azimuth_rate_deg_per_30m'}.items():
            if key in profile or key in ('maxInclinationRateDegPer30m','maxAzimuthRateDegPer30m'):raw[field]=profile.get(key)
        realtime={k:v for k,v in options.items() if k.startswith('realtime_')}
        options=deepcopy(profile.get('nativeOptions') or {});options.update(realtime)
        raw['constraint_mode']=profile.get('constraintMode','GLOBAL');raw['segment_bounds']=_segment_bounds(profile)
        raw['centerline_min_distance_m']=options.get('centerline_min_distance_m',5)
        # The Java gateway starts the end-to-end clock before authorization,
        # configuration lookup and snapshot creation. It forwards the
        # remaining seconds in execution_timeout_seconds; never replace that
        # remainder with a fresh full scenario budget here.
        configured_wait = int(profile.get('realtimeBudgetSeconds',
                                          profile.get('taskTimeoutSeconds', 30)))
        request_wait = int(raw.get('execution_timeout_seconds', configured_wait))
        wait = min(configured_wait, request_wait)
        raw['execution_timeout_seconds']=wait
        if options.get('realtime_mode'):options['realtime_max_wait_seconds']=wait
        attitude=profile.get('targetConstraints') or {}
        target=profile.get('target') or {}
        for axis in ('north','east','tvd'):
            if target.get(axis) is not None:raw['target'][axis]=target[axis]
        constrain_attitude=attitude.get('constrainAttitude',any(target.get(a) is not None for a in ('inclination','azimuth')))
        for angle in ('inclination','azimuth'):
            raw['target_'+angle]=(target.get(angle,raw.get('target_'+angle)) if constrain_attitude else None)
            options['target_'+angle+'_tolerance_deg']=attitude.get(angle+'ToleranceDeg',.5) if constrain_attitude else (179.9 if angle=='inclination' else 180.)
    audit={**identified,'selected_scene':scene,'selection':selection}
    options.update(planning_scene=scene,scene_selection=selection,scene_resolution=audit)
    raw['native_options']=options
    return PlanningInput.model_validate(raw),audit


def no_adjustment_result(audit):
    return {'status':'NOT_REQUIRED','replanning_required':False,'scene_audit':audit,
            'message':'当前趋势可进入目标范围且未识别到邻井碰撞风险，无需再规划',
            'trajectory':[],'segments':[],'solver_converged':False,'feasible_solution':False,
            'constraint_violations':[],'iterations':0}
