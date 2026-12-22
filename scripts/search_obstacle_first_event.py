"""Search earliest post-platform safety episode, with a forward triggering axis."""
import argparse,itertools,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from search_obstacle_forward import Geometry,SNAP
from redesign_obstacle_d1 import reduce,make_candidate
from verify_ae_obstacle_paper import tangents,axis_distances
OUT=ROOT/'outputs/obstacle-redesign-20261212/forward'

def event(values):
 safe=np.flatnonzero(values>=20)
 if not len(safe):return None
 b=int(safe[0]);bad=np.flatnonzero(values[b:]<20)
 return (b,b+int(bad[0])) if len(bad) else None

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--well',required=True);args=ap.parse_args();meta=json.loads((SNAP/'snapshot.json').read_text());z=np.load(SNAP/'snapshot.npz');arrays={k:z[k] for k in z.files};act=[r for r in meta['versions'] if r['trajectory_kind']=='ACTUAL'];dr=next(r for r in meta['versions'] if r['trajectory_kind']=='DESIGN' and args.well in r['well_name']);name=dr['well_name'];d=arrays[str(dr['survey_version_id'])]
 for f in OUT.glob('模拟*.json'):
  r=json.loads(f.read_text());own=next(a for a in act if a['well_id']==r['well_id']);arrays[str(own['survey_version_id'])]=np.load(f.with_suffix('.npz'))['actual']
 g=json.loads(next(t for t in dr['targets'] if '无约束' not in t['geometry_json'])['geometry_json']);tp=np.array([g[k] for k in ('north','east','tvd')]);ti=np.argmin(np.linalg.norm(d[:,3:6]-tp,axis=1));ut=tangents(d[ti:ti+1])[0];tmd=d[ti,0];kopid=np.flatnonzero(d[:,1]>0)[0]-1;kop=d[kopid,0];ns=[r for r in act if r['block_name']==dr['block_name'] and r['well_id']!=dr['well_id']];fast=Geometry(ns,arrays,20);exact=Geometry(ns,arrays,1);d2=np.array([axis_distances(tp[None,:],ut,arrays[str(n['survey_version_id'])][:,3:6])[0][0] for n in ns]);span=tmd-kop
 for trial,(frac,ang,rise) in enumerate(itertools.product([.03,.15,.30],[45.,-45.,70.,-70.,100.,-100.,140.,-140.],[300.,450.,210.,600.]),1):
  a=make_candidate(d,kop,kop+frac*span,rise,1e9,1e9,ang);ids=np.flatnonzero((a[:,0]>kop)&(a[:,0]<=tmd))[::3];v,o,l=fast.scan(a[ids]);ev=event(v)
  if ev is None:continue
  b,e=ev;tr=int(o[e]);gap=float(np.linalg.norm(a[ids[e],3:6]-tp))
  if d2[tr]<=10.1 or l[e]<30 or gap<220:continue
  end=min(len(a),ids[e]+4);eligible=np.flatnonzero((a[:,0]>kop)&(np.arange(len(a))<end));values,owner,along=exact.scan(a[eligible]);ev=event(values)
  if ev is None:continue
  b,e=ev;tr=int(owner[e]);gap=float(np.linalg.norm(a[eligible[e],3:6]-tp));selected=a[:eligible[e]+1]
  if d2[tr]<=10.05 or along[e]<10 or gap<210:continue
  u=tangents(selected);beta=np.arctan2(np.linalg.norm(np.cross(u[:-1],u[1:]),axis=1),np.einsum('ij,ij->i',u[:-1],u[1:]));dls=float(np.max(np.rad2deg(beta)*30/np.diff(selected[:,0])))
  if dls>12.0001:continue
  r={'status':'CANDIDATE','well':name,'well_id':dr['well_id'],'wellbore_id':dr['wellbore_id'],'baseline_design_version':dr['survey_version_id'],'safety_start_md':float(a[eligible[b],0]),'latest_md':float(selected[-1,0]),'latest_d1_m':float(values[e]),'previous_d1_m':float(values[e-1]),'minimum_episode_history_d1_m':float(values[b:e].min()),'latest_trigger_neighbor':ns[tr]['well_name'],'trigger_neighbor_d2_m':float(d2[tr]),'trigger_forward_distance_m':float(along[e]),'target_gap_m':gap,'max_actual_dls_deg_per30m':dls,'parameters':{'fraction':frac,'angle':ang,'rise':rise},'rule':'Earliest all-neighbor d1>=20 then first d1<20; forward trigger; d2>10; gap>200'}
  np.savez_compressed(OUT/(name+'.npz'),design=d,actual=selected);(OUT/(name+'.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print('FOUND',json.dumps(r,ensure_ascii=False),flush=True);return
 print('FAILED',name,flush=True)
if __name__=='__main__':main()
