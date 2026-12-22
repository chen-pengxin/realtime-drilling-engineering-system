"""Build tilted spatial R candidates while retaining the obstacle inputs."""
import json,sys
from pathlib import Path
from copy import deepcopy
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import brentq
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from verify_ae_obstacle_paper import policy_from,_prepare,scan_policy,prepare_neighbor_geometry,axis_distances,tangents
from app.shared.trajectory.min_curvature import SurveyStation,compute_minimum_curvature,interpolate_segment
from app.tasks.prediction.attitude_v1.runtime import Runtime
from wellpath.geometry.arc import angles
OUT=ROOT/'outputs/r-rebuild-20261213'
FIELDS=('md','inclination','azimuth','north','east','tvd')
def numeric(a):return [{k:float(v) for k,v in zip(FIELDS,r)} for r in a]
def transformed(old,meta,tilt,offset):
 cut=int(np.argmin(abs(old[:,0]-meta['bypass_start_md'])))
 az=np.deg2rad(old[cut,2]);x=np.array([np.cos(az),np.sin(az),0.]);y=np.array([-np.sin(az),np.cos(az),0.])
 rot=Rotation.from_rotvec(-np.deg2rad(tilt)*y).as_matrix();pivot=np.array(meta['obstacle_cross_point'])
 post=old[cut:].copy();post[:,3:6]=(old[cut:,3:6]-pivot)@rot.T+pivot+offset*y
 directions=tangents(old[cut:])@rot.T
 for r,d in zip(post,directions):r[1:3]=angles(d)
 start=post[0];inc,azi=np.deg2rad(start[1:3]);radius=(meta['bypass_start_md']-meta['segments'][1]['start_md'])/(np.pi/2)
 vertical=start[5]-radius*np.sin(inc);head=start[3:6]-radius*(1-np.cos(inc))*np.array([np.cos(azi),np.sin(azi),0.]);head[2]=0.
 assert vertical>300
 prefix=np.array([[0,0,0],[vertical,0,0]]+[[vertical+v,np.rad2deg(v/radius),start[2]] for v in np.r_[np.arange(30,radius*inc,30),radius*inc]])
 prefix=np.array([[r.md,r.inclination,r.azimuth,r.north,r.east,r.tvd] for r in compute_minimum_curvature(prefix,head)])
 post[:,0]+=prefix[-1,0]-post[0,0]
 assert np.linalg.norm(post[0,3:6]-prefix[-1,3:6])<1e-5
 return np.vstack([prefix[:-1],post]),cut,rot,x,y

def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--cases',nargs='*',type=int,default=list(range(1,11)));ap.add_argument('--threshold',type=float,default=1.8);ap.add_argument('--offset',type=float,default=None);args=ap.parse_args()
 source=json.loads((OUT/'current.json').read_text());defaults=source['config']['algorithm_defaults_json'];model=policy_from(defaults);runtime=Runtime()
 oldmeta=json.loads((ROOT/'outputs/rq-simulated-20261212/manifest.json').read_text());original=np.load(ROOT/'outputs/rq-simulated-20261212/trajectories.npz');dbarrays=np.load(OUT/'current-trajectories.npz')
 active=[w for w in oldmeta['wells'] if w['role']=='BYPASS']
 prepared={}
 for meta in active:
  n=int(meta['group'][-2:])
  if n not in args.cases:continue
  identity=next(w for w in source['wells'] if w['well_name']==meta['name'] and w['trajectory_kind']=='ACTUAL')
  obname=meta['case']['obstacle'];ob=next(w for w in source['wells'] if w['well_name']==obname and w['trajectory_kind']=='ACTUAL');neighbor=dbarrays[str(ob['survey_version_id'])]
  if obname not in prepared:
   nm,np_,ni,na,nu=_prepare([SurveyStation(*r) for r in neighbor],1.,model);prepared[obname]=(nm,np_,nu,prepare_neighbor_geometry(np_))
  nm,points,nu,geometry=prepared[obname]
  old=original[meta['name']+':design'];oldref=original[meta['name']+':bypass_reference']
  offset=args.offset if args.offset is not None else (39.2 if meta['case_type'] in ('a','b') else 18. if n==10 else 22.)
  trial,cut,rotation,x,y=transformed(old,meta,10.+n*.22,offset)
  oldtarget=oldref[np.argmin(abs(oldref[:,0]-meta['bypass_reference_target_md']))]
  target=oldtarget.copy();pivot=np.array(meta['obstacle_cross_point']);target[3:6]=(oldtarget[3:6]-pivot)@rotation.T+pivot+offset*y;target[1:3]=angles(rotation@tangents(oldtarget[None])[0])
  # Keep the terminal tangent and spatial plane; shift within this plane to
  # preserve the requested d2 family against the unchanged finite obstacle.
  if meta['case_type'] in ('b','d'):
   normal=rotation@np.array([-np.sin(np.deg2rad(oldtarget[2])),np.cos(np.deg2rad(oldtarget[2])),0.])
   def distance(v):return axis_distances((target[3:6]+v*normal)[None],tangents(target[None])[0],points)[0][0]
   grid=np.arange(-500,501,10.);vals=[distance(v)-15. for v in grid];roots=[]
   for a,b,fa,fb in zip(grid,grid[1:],vals,vals[1:]):
    if fa*fb<0:roots.append(brentq(lambda v:distance(v)-15.,a,b))
   assert roots,(n,min(vals))
   target[3:6]+=min(roots,key=abs)*normal
  d2=float(axis_distances(target[None,3:6],tangents(target[None])[0],points)[0][0]);assert (10<d2<20) if meta['case_type'] in ('b','d') else d2>=20,(n,d2)
  # Preserve all earlier stations and add 1m stations before the forecast
  # crossing, rather than deleting historical unsafe measurements.
  records=[];history=None;prediction=None;crossing=None
  def infer(values):
   hist=numeric(values);pred=runtime.infer(dict(wellbore_id=identity['wellbore_id'],stations=hist,design_stations=numeric(trial),sensor_offset_m=10.,prediction_windows=dict(zero_length_m=10.,rod_length_m=9.,control_rods=1,trend_rods=3,enabled_windows=['ZERO','NC','NP'],display_windows=['NP']),model_version=defaults['prediction']['activeRuntimeVersion'],auto_incremental_training=False))
   full=[SurveyStation(**r) for r in hist]+[SurveyStation(**{k:r[k] for k in FIELDS}) for r in pred['predicted_stations']]
   md,p,inc,az,u=_prepare(full,1.,model);keep=md>=pred['bit_md']-1e-6;sliced={k:v[keep] if isinstance(v,np.ndarray) and v.shape[0]==len(md) else v for k,v in u.items()}
   scan=scan_policy(md[keep],p[keep],inc[keep],az[keep],sliced,(nm,points,nu),model,neighbor_geometry=geometry,metrics_only=True)
   return pred,float(np.min(scan['sf'])),float(axis_distances(p[keep],None,points)[0].min())
  for end in range(4,len(trial)+1):
   if trial[end-1,0]>trial[0,0]+7000:break
   pred,sf,dist=infer(trial[:end]);record=dict(md=float(trial[end-1,0]),np_sf=sf,np_center_m=dist);records.append(record)
   if sf<args.threshold:
    # Densify only this final interval with its true minimum-curvature points.
    a,b=trial[end-2:end];extra=[];history=trial[:end-1].copy();records.pop()
    for md in np.r_[np.arange(a[0]+1,b[0],1.),b[0]]:
     st=interpolate_segment(SurveyStation(*a),SurveyStation(*b),float(md));row=np.array([getattr(st,k) for k in FIELDS]);extra.append(row);values=np.vstack([history,extra]);pred,sf,dist=infer(values);records.append(dict(md=float(md),np_sf=sf,np_center_m=dist))
     if sf<args.threshold:
      history=values;prediction=pred;crossing=records[-1];break
    break
  if crossing is None:raise RuntimeError(f'R{n:02d}无预测事件')
  latest=history[-1];d1=float(axis_distances(latest[None,3:6],tangents(latest[None])[0],points)[0][0]);gap=float(np.linalg.norm(target[3:6]-latest[3:6]));depthgap=target[5]-latest[5]
  result=dict(case=f'R{n:02d}',identity=identity,obstacle=ob,case_type=meta['case_type'],threshold=args.threshold,tilt_deg=10.+n*.22,offset_m=offset,actual=numeric(history),preliminary_design=numeric(trial),first_target={k:float(target[j]) for j,k in enumerate(FIELDS)},np_sf=crossing['np_sf'],np_center_m=crossing['np_center_m'],d1_m=d1,d2_m=d2,target_gap_m=gap,target_depth_gap_m=float(depthgap),history=records,prediction=prediction)
  (OUT/f'R{n:02d}-candidate.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
  print(result['case'],'sf',crossing['np_sf'],'d1',d1,'d2',d2,'depth',depthgap,'gap',gap,flush=True)
  assert all(r['np_sf']>=args.threshold for r in records[:-1])
  assert d1<20 and depthgap>60 and gap>200,(n,d1,depthgap,gap)
if __name__=='__main__':main()
