"""Scene recognition from canonical measurements, target and selected neighbors."""
import math
import numpy as np
SCENES=('TREND','BUILD','DROP','TURN','HOLD','OBSTACLE')

def recognize(p):
    from app.tasks.anticollision.continuous_distance import centerline_minimum_distance
    start=np.array([p.start_north,p.start_east,p.start_tvd]);target=np.array([p.target.north,p.target.east,p.target.tvd]);d=target-start
    i,a=np.radians([p.start_inclination,p.start_azimuth]);v=np.array([np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)])
    miss=float(np.linalg.norm(d-max(0,float(d@v))*v));di=math.degrees(math.atan2(np.linalg.norm(d[:2]),d[2]))-p.start_inclination
    da=(math.degrees(math.atan2(d[1],d[0]))-p.start_azimuth+180)%360-180
    nearest=math.inf
    for neighbor in p.obstacles:
        rows=neighbor.stations
        if len(rows)>1 and all(s.north is not None for s in rows):nearest=min(nearest,centerline_minimum_distance([start,target],[[s.north,s.east,s.tvd] for s in rows])['distance_m'])
    scene='OBSTACLE' if nearest<=p.centerline_min_distance_m else 'TREND' if miss<=p.target_tolerance_m else 'TURN' if abs(da)>6 else 'BUILD' if di>3 else 'DROP' if di< -3 else 'HOLD'
    return {'scene':scene,'trend_miss_m':miss,'inclination_difference_deg':di,'azimuth_difference_deg':da,'nearest_channel_distance_m':nearest if math.isfinite(nearest) else None}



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
    if resolved and not profiles:
        raw['native_options']=options
        return PlanningInput.model_validate(raw),resolved
    provisional=PlanningInput.model_validate({**raw,'native_options':options})
    identified=recognize(provisional);selection=options.get('scene_selection','MANUAL' if options.get('planning_scene') else 'AUTO')
    scene=options.get('planning_scene') or identified['scene']
    # The UI recognizes against its chosen business target before loading a
    # scene target override. Preserve that resolved selection; background jobs
    # without a scene still perform the same geometry classification here.
    if selection=='AUTO' and not options.get('planning_scene'):scene=identified['scene']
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
        wait=int(profile.get('realtimeBudgetSeconds',raw.get('execution_timeout_seconds',30)))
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
