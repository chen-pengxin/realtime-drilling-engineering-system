"""Spatial, oblique approaches to the unchanged R obstacles."""
import sys,json
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from prepare_r_rebuild import numeric,FIELDS,OUT
from verify_ae_obstacle_paper import policy_from,_prepare,scan_policy,prepare_neighbor_geometry,axis_distances,tangents
from app.shared.trajectory.min_curvature import SurveyStation,compute_minimum_curvature,interpolate_segment
from app.tasks.prediction.attitude_v1.runtime import Runtime
from wellpath.geometry.arc import angles
from wellpath.geometry.segments import segment_state

def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--cases',nargs='*',type=int,default=list(range(1,11)));ap.add_argument('--threshold',type=float,default=1.8);args=ap.parse_args()
 source=json.loads((OUT/'current.json').read_text());defaults=source['config']['algorithm_defaults_json'];model=policy_from(defaults);runtime=Runtime();arrays=np.load(OUT/'current-trajectories.npz');metas=json.loads((ROOT/'outputs/rq-simulated-20261212/manifest.json').read_text())['wells']
 for n in args.cases:
  meta=next(w for w in metas if w['role']=='BYPASS' and w['group'].endswith(f'{n:02d}'))
  identity=next(w for w in source['wells'] if w['well_name']==meta['name'] and w['trajectory_kind']=='ACTUAL');ob=next(w for w in source['wells'] if w['well_name']==meta['case']['obstacle'] and w['trajectory_kind']=='ACTUAL');neighbor=arrays[str(ob['survey_version_id'])]
  nm,points,ni,na,nu=_prepare([SurveyStation(*r) for r in neighbor],1.,model);geometry=prepare_neighbor_geometry(points)
  center=np.array(meta['obstacle_cross_point']);at=int(np.argmin(np.linalg.norm(points-center,axis=1)));v=tangents(np.column_stack([nm,ni,na,points]))[at]
  h=np.array([-v[1],v[0],0.]);h/=np.linalg.norm(h);normal=np.cross(v,h);normal/=np.linalg.norm(normal)
  beta=np.deg2rad(18.+n*.4);w=np.cos(beta)*v+np.sin(beta)*h;q=-np.sin(beta)*v+np.cos(beta)*h
  # The obstacle bend lies toward the negative outward normal for a build arc.
  offset=14.+n*.13 if meta['case_type'] in ('a','b') else 12.+n*.1
  pstart=center-720*w+offset*normal
  inc,az=angles(w);radius=410.+n*3.;ir=np.deg2rad(inc);kop=pstart[2]-radius*np.sin(ir)
  head=pstart-radius*(1-np.cos(ir))*np.array([np.cos(np.deg2rad(az)),np.sin(np.deg2rad(az)),0.]);head[2]=0.;assert kop>300
  survey=[[0,0,0],[kop,0,0]]+[[kop+s,np.rad2deg(s/radius),az] for s in np.r_[np.arange(30,radius*ir,30),radius*ir]]
  prefix=compute_minimum_curvature(survey,head);base=np.array([[getattr(s,k) for k in FIELDS] for s in prefix]);assert np.linalg.norm(base[-1,3:6]-pstart)<1e-5
  hold=[]
  for length in np.r_[np.arange(30,850,30),850.]:hold.append([base[-1,0]+length,inc,az,*(pstart+length*w)])
  trial=np.vstack([base,hold]);target=None
  # A/C end parallel to the local obstacle tangent. B/D have a terminal
  # tangent intersecting the obstacle plane, with d2 selected in (10,20).
  terminal_turn=-beta if meta['case_type'] in ('a','c') else np.deg2rad(-10.)
  origin=center-160*w+offset*normal
  lengths=[480.+n*4,160.+n*2,760.+n*5]
  turns=[np.deg2rad(-50.),0.,terminal_turn+np.deg2rad(50.)] if meta['case_type'] in ('a','c') else [np.deg2rad(-50.),np.deg2rad(70.),terminal_turn-np.deg2rad(20.)]
  pos,t=origin.copy(),w.copy();heading=0.
  from app.tasks.replanning.direction_closure import direction_controls
  for length,turn in zip(lengths,turns):
   outgoing=np.cos(heading+turn)*w+np.sin(heading+turn)*q
   bend,face,column=direction_controls(t,outgoing,'minimum_curvature');pos+=column*length;t=outgoing;heading+=turn
  tinc,taz=angles(t);target=np.array([0.,tinc,taz,*pos])
  if meta['case_type'] in ('d',):
   # Preserve plane closure while choosing the terminal tangent distance.
   perp=-np.sin(heading)*w+np.cos(heading)*q
   def distance(s):return axis_distances((pos+s*perp)[None],t,points)[0][0]
   grid=np.arange(-1200,1201,10.);values=[distance(s)-15 for s in grid];roots=[]
   for a,b,fa,fb in zip(grid,grid[1:],values,values[1:]):
    if fa*fb<0:roots.append(brentq(lambda s:distance(s)-15,a,b))
   if roots:target[3:6]+=min(roots,key=abs)*perp
  d2=float(axis_distances(target[None,3:6],t,points)[0][0])
  # Extend a valid design through the forecast interval. Final design geometry
  # will use the actual computed solution and be replayed again before import.
  records=[];history=None;prediction=None
  def infer(values):
   pred=runtime.infer(dict(wellbore_id=identity['wellbore_id'],stations=numeric(values),design_stations=numeric(trial),sensor_offset_m=10.,prediction_windows=dict(zero_length_m=10.,rod_length_m=9.,control_rods=1,trend_rods=3,enabled_windows=['ZERO','NC','NP'],display_windows=['NP']),model_version=defaults['prediction']['activeRuntimeVersion'],auto_incremental_training=False))
   full=[SurveyStation(*r) for r in values]+[SurveyStation(**{k:r[k] for k in FIELDS}) for r in pred['predicted_stations']]
   md,p,ii,aa,u=_prepare(full,1.,model);keep=md>=pred['bit_md']-1e-6;sliced={k:v[keep] if isinstance(v,np.ndarray) and v.shape[0]==len(md) else v for k,v in u.items()}
   scan=scan_policy(md[keep],p[keep],ii[keep],aa[keep],sliced,(nm,points,nu),model,neighbor_geometry=geometry,metrics_only=True)
   return pred,float(np.min(scan['sf'])),float(axis_distances(p[keep],None,points)[0].min())
  for end in range(4,len(trial)+1):
   pred,sf,dist=infer(trial[:end]);records.append(dict(md=float(trial[end-1,0]),np_sf=sf,np_center_m=dist))
   if sf>=args.threshold:continue
   a,b=trial[end-2:end];extra=[];history=trial[:end-1].copy();records.pop()
   for md in np.r_[np.arange(a[0]+1,b[0],1.),b[0]]:
    st=interpolate_segment(SurveyStation(*a),SurveyStation(*b),float(md));extra.append([getattr(st,k) for k in FIELDS]);values=np.vstack([history,extra]);pred,sf,dist=infer(values);records.append(dict(md=float(md),np_sf=sf,np_center_m=dist))
    if sf<args.threshold:history=values;prediction=pred;break
   break
  if prediction is None:raise RuntimeError(f'R{n:02d}无预测事件')
  latest=history[-1];d1=float(axis_distances(latest[None,3:6],tangents(latest[None])[0],points)[0][0]);gap=float(np.linalg.norm(target[3:6]-latest[3:6]));depthgap=target[5]-latest[5]
  result=dict(case=f'R{n:02d}',identity=identity,obstacle=ob,case_type=meta['case_type'],threshold=args.threshold,geometry='OBLIQUE_SPATIAL_APPROACH',actual=numeric(history),preliminary_design=numeric(trial),first_target={k:float(target[j]) for j,k in enumerate(FIELDS)},np_sf=records[-1]['np_sf'],np_center_m=records[-1]['np_center_m'],d1_m=d1,d2_m=d2,target_gap_m=gap,target_depth_gap_m=float(depthgap),history=records,prediction=prediction)
  (OUT/f'R{n:02d}-candidate.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
  print(result['case'],'sf',result['np_sf'],'d1',d1,'d2',d2,'depth',depthgap,'gap',gap,flush=True)
  assert all(r['np_sf']>=args.threshold for r in records[:-1]) and d1<20 and depthgap>60 and gap>200
  assert (10<d2<20) if meta['case_type'] in ('b','d') else d2>=20,(n,d2)
if __name__=='__main__':main()
