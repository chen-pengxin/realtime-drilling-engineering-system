"""Build import arrays from the computed plan and replay the final design."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from prepare_r_rebuild import numeric,FIELDS,OUT
from verify_ae_obstacle_paper import policy_from,_prepare,scan_policy,prepare_neighbor_geometry,axis_distances,tangents
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.prediction.attitude_v1.runtime import Runtime

def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--cases',nargs='*',type=int,default=list(range(1,11)));args=ap.parse_args()
 source=json.loads((OUT/'current.json').read_text());defaults=source['config']['algorithm_defaults_json'];model=policy_from(defaults);runtime=Runtime();arrays=np.load(OUT/'current-trajectories.npz')
 for n in args.cases:
  candidate=json.loads((OUT/f'R{n:02d}-candidate.json').read_text());result=json.loads((OUT/f'R{n:02d}-solve-result.json').read_text());assert result['feasible_solution'],n
  actual=np.array([[r[k] for k in FIELDS] for r in candidate['actual']]);planned=np.array([[r[k] for k in FIELDS] for r in result['trajectory']]);assert np.max(abs(actual[-1]-planned[0]))<1e-5
  # Output points at no more than 30m, retaining every arc boundary exactly.
  keep={0,len(planned)-1}
  for s in result['segments']:
   indexes=np.flatnonzero((planned[:,0]>=s['start_md']-1e-5)&(planned[:,0]<=s['end_md']+1e-5));last=-1e9
   for j in indexes:
    if planned[j,0]-last>=29.9:keep.add(int(j));last=planned[j,0]
   keep.add(int(indexes[-1]))
  future=planned[sorted(keep)];design=np.vstack([actual,future[1:]])
  target=future[-1].copy();extension=240.+n*13.7;end=target.copy();end[0]+=extension;end[3:6]+=extension*tangents(target[None])[0];design=np.vstack([design,end]);candidate.update(design=numeric(design),first_target={k:float(target[j]) for j,k in enumerate(FIELDS)},end_target={k:float(end[j]) for j,k in enumerate(FIELDS)},first_target_md=float(target[0]),design_source='VERIFIED_SYSTEM_SOLVER',target_depth_gap_m=float(target[5]-actual[-1,5]),target_gap_m=float(np.linalg.norm(target[3:6]-actual[-1,3:6])))
  neighbor=arrays[str(candidate['obstacle']['survey_version_id'])];nm,points,ni,na,nu=_prepare([SurveyStation(*r) for r in neighbor],1.,model);geometry=prepare_neighbor_geometry(points);records=[]
  for end in range(4,len(actual)+1):
   hist=numeric(actual[:end]);pred=runtime.infer(dict(wellbore_id=candidate['identity']['wellbore_id'],stations=hist,design_stations=candidate['design'],sensor_offset_m=10.,prediction_windows=dict(zero_length_m=10.,rod_length_m=9.,control_rods=1,trend_rods=3,enabled_windows=['ZERO','NC','NP'],display_windows=['NP']),model_version=defaults['prediction']['activeRuntimeVersion'],auto_incremental_training=False))
   full=[SurveyStation(**r) for r in hist]+[SurveyStation(**{k:r[k] for k in FIELDS}) for r in pred['predicted_stations']];md,p,ii,aa,u=_prepare(full,1.,model);keep=md>=pred['bit_md']-1e-6;sliced={k:v[keep] if isinstance(v,np.ndarray) and v.shape[0]==len(md) else v for k,v in u.items()};scan=scan_policy(md[keep],p[keep],ii[keep],aa[keep],sliced,(nm,points,nu),model,neighbor_geometry=geometry,metrics_only=True);records.append(dict(md=hist[-1]['md'],np_sf=float(np.min(scan['sf']))))
  candidate['final_design_prediction_history']=records;crossings=[r for r in records if r['np_sf']<candidate['threshold']];candidate['latest_is_first_np_crossing']=len(crossings)==1 and crossings[0]==records[-1]
  (OUT/f'R{n:02d}-final.json').write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n')
  print('R%02d'%n,'first',candidate['latest_is_first_np_crossing'],'sf',records[-2:],'gap',candidate['target_depth_gap_m'],flush=True)
if __name__=='__main__':main()
