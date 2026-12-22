"""Scene recognition from canonical measurements, target and selected neighbors."""
import math
import numpy as np
SCENES=('DEVIATION','COLLISION')
LEGACY_SCENES={'BUILD':'DEVIATION','DROP':'DEVIATION','TURN':'DEVIATION','HOLD':'DEVIATION','OBSTACLE':'COLLISION'}

def ray_hits_target(start,direction,target,tolerance):
    from .target_regions import ray_hit
    return ray_hit(start,direction,target,tolerance)



def _stations(survey):
    if getattr(survey,'geometry_f64le_zlib',None):
        from app.tasks.anticollision.geometry_cache import decode
        return decode(survey.geometry_f64le_zlib)
    from app.shared.trajectory.min_curvature import SurveyStation,compute_minimum_curvature
    if survey.canonical_coordinates:
        if any(s.north is None or s.east is None or s.tvd is None for s in survey.stations):raise ValueError('归算坐标不完整，不能判定无需调整')
        return [SurveyStation(s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd) for s in survey.stations]
    return compute_minimum_curvature([s.model_dump() for s in survey.stations],(survey.origin_north,survey.origin_east,survey.origin_tvd))


def _future_collision(p,predicted):
    from app.tasks.anticollision.evaluation import ErrorModelConfig,CollisionThresholds
    from app.shared.collision_client import scan_network
    from app.shared.trajectory.min_curvature import SurveyStation
    history=_stations(p.history) if p.history else []
    history=[s for s in history if s.md<p.start_md-1e-8]
    history.append(SurveyStation(p.start_md,p.start_inclination,p.start_azimuth,p.start_north,p.start_east,p.start_tvd))
    for row in predicted:
        if float(row['md'])>p.start_md+1e-8:
            history.append(SurveyStation(*(float(row[k]) for k in ('md','inclination','azimuth','north','east','tvd'))))
    result=scan_network(history,[(o.well_id or j+1,o.survey_version_id,_stations(o)) for j,o in enumerate(p.obstacles)],step=p.scan_step,error_model=ErrorModelConfig(**p.error_model.model_dump()),thresholds=CollisionThresholds(red_distance=p.centerline_min_distance_m,orange_sf=p.minimum_sf,yellow_sf=max(2.5,p.minimum_sf)),incremental_from_md=p.start_md,evaluation_from_md=p.start_md,reference_uncertainty=p.history.uncertainty.model_dump() if p.history and p.history.uncertainty else None,neighbor_uncertainties=[o.uncertainty.model_dump() if o.uncertainty else None for o in p.obstacles],screening=p.screening.model_dump(),reference_identity=(p.well_id,p.current_survey_version_id))
    if result.get('failed_pairs') or result.get('status') not in ('COMPLETED',None):
        raise ValueError('预测井段防碰评估未完成，不能判定无需调整')
    pairs=result.get('pairs',result.get('results',[]))
    nearest=min((r.get('min_distance',math.inf) for r in pairs),default=math.inf)
    risk=any((r.get('sf') is not None and r['sf']<=p.minimum_sf) or r.get('min_distance',math.inf)<=p.centerline_min_distance_m for r in pairs)
    return risk,nearest


def standard_obstacle_audit(p):
    origin=_stations(p.history)[0] if p.history else None
    n0,e0=(origin.north,origin.east) if origin else (p.start_north,p.start_east)
    dn,de=p.target.north-n0,p.target.east-e0
    vt=math.hypot(dn,de)
    if not p.obstacles:return {'method':'SYT_5435_9_3_4','status':'NO_NEIGHBORS','obstacles':[],'required':False}
    if vt<=1e-9:return {'method':'SYT_5435_9_3_4','status':'ZERO_HORIZONTAL_DISPLACEMENT','obstacles':[],'required':False}
    c,s=dn/vt,de/vt;result=[]
    radius=p.centerline_min_distance_m
    for i,obstacle in enumerate(p.obstacles):
        points=_stations(obstacle)
        for a,b in zip(points,points[1:]):
            x0,y0=(a.north-n0)*c+(a.east-e0)*s,-(a.north-n0)*s+(a.east-e0)*c
            x1,y1=(b.north-n0)*c+(b.east-e0)*s,-(b.north-n0)*s+(b.east-e0)*c
            eligible=max(x0,x1)>0 and min(x0,x1)<vt
            lo,hi=0.,1.
            if eligible and abs(x1-x0)>1e-12:
                clip=sorted((-x0/(x1-x0),(vt-x0)/(x1-x0)))
                lo,hi=max(lo,clip[0]),min(hi,clip[1])
                eligible=lo<=hi
            t=min(hi,max(lo,-y0/(y1-y0))) if eligible and abs(y1-y0)>1e-12 else lo
            xi,eta=x0+t*(x1-x0),y0+t*(y1-y0)
            result.append({'name':f'邻井{i+1}','from_md':a.md,'to_md':b.md,'along_m':xi,'lateral_m':eta,'radius_m':radius,
                           'requires_avoidance':bool(eligible and abs(eta)<radius),'direction':'LEFT' if eta<0 else 'RIGHT' if eta>0 else 'EITHER'})
    return {'method':'SYT_5435_9_3_4','target_displacement_m':vt,'obstacles':result,'required':any(r['requires_avoidance'] for r in result)}



def recognize(p):
    from .prediction_assessment import evaluate
    method=p.native_options.get('collision_scene_method','PREDICTED_INTERVAL_RISK')
    if method not in ('PREDICTED_INTERVAL_RISK','SYT_5435_9_3_4'):raise ValueError('未知绕障判别方法')
    obstacle_audit=standard_obstacle_audit(p) if method=='SYT_5435_9_3_4' else None
    if p.native_options.get('design_adjustment') and obstacle_audit and obstacle_audit['required']:
        return {'scene':'COLLISION','requires_adjustment':True,'collision_risk':None,'obstacle_audit':obstacle_audit,'assessment_basis':method,'reason':'水平投影障碍域满足绕障必要性判别条件'}
    if p.native_options.get('design_adjustment'):

        return {'scene':'DEVIATION','requires_adjustment':True,'collision_risk':None,
                'assessment_basis':'DESIGN_ADJUSTMENT','reason':'按所选设计起点、目标及约束重新调整设计；不依赖实钻预测'}
    context=p.native_options.get('prediction_assessment')
    known=bool(p.native_options.get('known_collision_risk'))
    if not context:
        if known:return {'scene':'COLLISION','requires_adjustment':True,'collision_risk':True,'assessment_basis':'CONFIRMED_COLLISION','reason':'已确认的井段存在碰撞风险'}
        return {'scene':'PENDING','requires_adjustment':False,'collision_risk':None,'reason':'等待模型预测、设计轨迹及所选预测范围终点评价'}
    audit=evaluate(context,p.start_md)
    anchor=context.get('last_measured_station')
    if anchor:p=p.model_copy(update={'start_'+k:float(anchor[k]) for k in ('md','north','east','tvd','inclination','azimuth')})
    end=audit['prediction_window']['selected_end_md']
    predicted=[r for r in context['predicted_stations'] if p.start_md<float(r['md'])<end-1e-6]
    predicted.append(audit['predicted_endpoint'])
    collision,nearest=_future_collision(p,predicted) if p.obstacles else (False,math.inf)
    if obstacle_audit is not None:collision=obstacle_audit['required'];known=False;audit['obstacle_audit']=obstacle_audit
    if known or collision:
        audit.update(scene='COLLISION',requires_adjustment=True,reason='水平投影障碍域满足绕障必要性判别条件' if obstacle_audit else '预测井段中存在防碰风险，需要绕障')
    audit.update(collision_risk=known or collision,nearest_channel_distance_m=nearest if math.isfinite(nearest) else None,
                 collision_evaluated_from_md=p.start_md,collision_evaluated_to_md=end)
    return audit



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
    raw=dict(payload);raw['target']=dict(payload.get('target') or {});options=dict(raw.get('native_options') or {});profiles=options.pop('scenario_profiles',{})
    profiles={**profiles,**{key:profiles[old] for key,old in (('DEVIATION','BUILD'),('COLLISION','OBSTACLE')) if key not in profiles and old in profiles}}
    if options.get('planning_scene') in LEGACY_SCENES:options['planning_scene']=LEGACY_SCENES[options['planning_scene']]
    # A request crosses the HTTP handler and its isolated worker. Resolve only
    # once so the selected profile's target/tolerance cannot reclassify itself.
    resolved=options.get('scene_resolution')
    if resolved and not profiles and resolved.get('selected_scene') in (*SCENES,'NO_ADJUSTMENT'):
        raw['native_options']=options
        return PlanningInput.model_validate(raw),resolved
    if options.get('planning_scene')=='TREND':options.pop('planning_scene');options['scene_selection']='AUTO'
    provisional=PlanningInput.model_validate({**raw,'native_options':options})
    trigger=options.pop('trigger_scene_audit',None)
    if trigger is not None:
        if not isinstance(trigger,dict) or trigger.get('scene') not in SCENES or trigger.get('requires_adjustment') is not True:
            raise ValueError('触发时的再规划场景记录无效')
        identified=deepcopy(trigger)
    else:
        identified=recognize(provisional)
    selection='TRIGGER' if trigger is not None else options.get('scene_selection','MANUAL' if options.get('planning_scene') else 'AUTO')
    scene=options.get('planning_scene') or identified['scene']
    # The UI recognizes against its chosen business target before loading a
    # scene target override. Preserve that resolved selection; background jobs
    # without a scene still perform the same geometry classification here.
    if selection in ('AUTO','TRIGGER'):scene=identified['scene']
    if identified['scene']=='PENDING' and selection=='AUTO':raise ValueError(identified['reason'])
    if identified['scene']=='COLLISION':scene='COLLISION'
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
        for key,field in {'slidingCurvatureDegPer30m':'sliding_curvature_deg_per_30m','compositeCurvatureDegPer30m':'composite_curvature_deg_per_30m','solver':'solver','maxDoglegDegPer30m':'max_dogleg_deg_per_30m','minDoglegDegPer30m':'min_dogleg_deg_per_30m','minSegmentLength':'min_segment_length','maxSegmentLength':'max_segment_length','minimumSf':'minimum_sf','targetToleranceM':'target_tolerance_m','maxIterations':'max_iterations','maxToolfaceChangeDeg':'max_toolface_change_deg'}.items():
            if key in profile:raw[field]=profile[key]
        for bound in ('min','max'):
            for angle in ('Inclination','Azimuth'):
                raw[f'{bound}_{angle.lower()}_rate_deg_per_30m']=profile.get(f'{bound}{angle}RateDegPer30m')
        realtime={k:v for k,v in options.items() if k.startswith('realtime_') or k in ('prediction_assessment','known_collision_risk','design_adjustment','surface_start','initial_vertical_minimum_m','initial_vertical_enabled','target_position_method','target_plane_inclination_deg','target_plane_azimuth_deg','target_deviation_limits_m','collision_scene_method','obstacle_cylinders','target_selection','target_zone')}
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
        selected_target=bool(options.get('target_selection'))
        for axis in ('north','east','tvd'):
            if not selected_target and target.get(axis) is not None:raw['target'][axis]=target[axis]
        constrain_attitude=attitude.get('constrainAttitude',any(target.get(a) is not None for a in ('inclination','azimuth')))
        for angle in ('inclination','azimuth'):
            raw['target_'+angle]=((raw.get('target_'+angle) if selected_target else target.get(angle,raw.get('target_'+angle))) if constrain_attitude else None)
            options['target_'+angle+'_tolerance_deg']=attitude.get(angle+'ToleranceDeg',.5) if constrain_attitude else (179.9 if angle=='inclination' else 180.)
    audit={**identified,'selected_scene':scene,'selection':selection}
    layout_selection=options.get('bypass_layout_selection','MANUAL')
    if layout_selection not in ('MANUAL','D2'):raise ValueError('未知绕障段型选择方法')
    if scene=='COLLISION' and layout_selection=='D2':
        from .bypass_layout import select
        geometry=PlanningInput.model_validate({**raw,'native_options':options})
        layout=select(geometry)
        options.update(trajectory_mode=layout['trajectory_mode'],n_segments=3,arc_segment_model='minimum_curvature')
        if raw.get('constraint_mode')=='PER_SEGMENT':
            bounds=deepcopy(raw.get('segment_bounds') or [])
            if len(bounds)!=3:raise ValueError('按d₂选型的逐段约束须包含三个井段')
            if layout['layout']=='ALA':bounds[1]['dls_deg_per_30m']=[0.,0.]
            raw['segment_bounds']=bounds
        audit['bypass_layout']=layout
    options.update(planning_scene=scene,scene_selection=selection,scene_resolution=audit)
    raw['native_options']=options
    return PlanningInput.model_validate(raw),audit


def no_adjustment_result(audit):
    return {'status':'NOT_REQUIRED','replanning_required':False,'scene_audit':audit,
            'message':'预测Np终点的所选平面偏差未超限，预测井段未发现碰撞风险，无需再规划',
            'trajectory':[],'segments':[],'solver_converged':False,'feasible_solution':False,
            'constraint_violations':[],'iterations':0}
