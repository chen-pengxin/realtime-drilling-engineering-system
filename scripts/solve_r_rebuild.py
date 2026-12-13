"""Run real configured planning and independent collision service verification."""
import os,sys,json,argparse
from pathlib import Path
from copy import deepcopy
from dataclasses import asdict
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from verify_ae_obstacle_paper import connect,q,policy_from
OUT=ROOT/'outputs/r-rebuild-20261213'
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--cases',nargs='*',type=int,default=list(range(1,11)));args=ap.parse_args()
 db,env,_=connect()
 try:
  defaults=json.loads(q(db,'SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0]['algorithm_defaults_json'])
 finally:db.rollback();db.close()
 os.environ['DRILLING_SERVICE_TOKEN']=env.get('DRILLING_SERVICE_TOKEN','');os.environ['DRILLING_COLLISION_URL']='http://127.0.0.1:8000'
 from app.tasks.replanning.execution import execute_planning
 current=json.loads((OUT/'current.json').read_text());arrays=np.load(OUT/'current-trajectories.npz');profile=defaults['planning']['scenarios']['COLLISION'];keys={'solver':'solver','maxDoglegDegPer30m':'max_dogleg_deg_per_30m','minDoglegDegPer30m':'min_dogleg_deg_per_30m','minSegmentLength':'min_segment_length','maxSegmentLength':'max_segment_length','minimumSf':'minimum_sf','targetToleranceM':'target_tolerance_m','maxIterations':'max_iterations','maxToolfaceChangeDeg':'max_toolface_change_deg','maxInclinationRateDegPer30m':'max_inclination_rate_deg_per_30m','maxAzimuthRateDegPer30m':'max_azimuth_rate_deg_per_30m','slidingCurvatureDegPer30m':'sliding_curvature_deg_per_30m','compositeCurvatureDegPer30m':'composite_curvature_deg_per_30m'}
 for n in args.cases:
  data=json.loads((OUT/f'R{n:02d}-candidate.json').read_text());target=data['first_target'];latest=data['actual'][-1];payload={keys[k]:v for k,v in profile.items() if k in keys};options=deepcopy(profile['nativeOptions']);options.update(bypass_layout_selection='D2',trigger_scene_audit=dict(scene='COLLISION',requires_adjustment=True,assessment_basis='NP_FIRST_SF_CROSSING',threshold=data['threshold']))
  options.update(target_inclination_tolerance_deg=.5,target_azimuth_tolerance_deg=.5)
  payload.update({'start_'+k:v for k,v in latest.items()});payload.update(target={k:target[k] for k in ['north','east','tvd']},target_inclination=target['inclination'],target_azimuth=target['azimuth'],native_options=options,history=dict(canonical_coordinates=True,stations=data['actual']),scan_step=defaults['scanStep'],error_model=asdict(policy_from(defaults)),centerline_min_distance_m=options['centerline_min_distance_m'],execution_timeout_seconds=profile['realtimeBudgetSeconds'],random_seed=20261112,well_id=data['identity']['well_id'],well_group_id=data['identity']['well_group_id'],wellbore_id=data['identity']['wellbore_id'],obstacles=[])
  for ob in current['wells']:
   if ob['trajectory_kind']!='ACTUAL' or ob['well_id']==data['identity']['well_id'] or '绕障' in ob['well_name']:continue
   # Match the group, with R01 deliberately using R02's single obstacle.
   if ob['well_group_id']!=data['identity']['well_group_id'] and ob['well_id']!=data['obstacle']['well_id']:continue
   a=arrays[str(ob['survey_version_id'])];payload['obstacles'].append(dict(well_id=ob['well_id'],survey_version_id=ob['survey_version_id'],canonical_coordinates=True,stations=[dict(zip(('md','inclination','azimuth','north','east','tvd'),r.tolist())) for r in a]))
  (OUT/f'R{n:02d}-solve-request.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
  result=execute_planning(payload)
  (OUT/f'R{n:02d}-solve-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=lambda v:v.tolist() if isinstance(v,np.ndarray) else float(v))+'\n')
  print('R%02d'%n,result['status'],result.get('feasible_solution'),result.get('constraint_violations'),result.get('scene_audit',{}).get('bypass_layout',{}).get('layout'),result.get('solver_metadata',{}).get('minimum_sf'),result.get('execution'),flush=True)
if __name__=='__main__':main()
