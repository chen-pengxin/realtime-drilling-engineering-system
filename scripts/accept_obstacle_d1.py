"""Finalize all ten retained first events jointly, including storage precision."""
from concurrent.futures import ThreadPoolExecutor
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from search_obstacle_forward import Geometry,SNAP
from verify_ae_obstacle_paper import axis_distances,tangents
from redesign_obstacle_d1 import reduce
STAGE=ROOT/'outputs/obstacle-redesign-20261212';FWD=STAGE/'forward'

def main():
 meta=json.loads((SNAP/'snapshot.json').read_text());z=np.load(SNAP/'snapshot.npz');act=[r for r in meta['versions'] if r['trajectory_kind']=='ACTUAL'];designs=[r for r in meta['versions'] if r['trajectory_kind']=='DESIGN'];records={d['well_name']:json.loads((FWD/(d['well_name']+'.json')).read_text()) for d in designs}
 original={str(n['survey_version_id']):z[str(n['survey_version_id'])] for n in act};candidates={d['well_name']:np.load(FWD/(d['well_name']+'.npz'))['actual'] for d in designs}
 for iteration in range(1,9):
  arrays=original.copy()
  for d in designs:arrays[str(next(a for a in act if a['well_id']==d['well_id'])['survey_version_id'])]=candidates[d['well_name']]
  def audit(d):
   name=d['well_name'];a=candidates[name];design=z[str(d['survey_version_id'])];g=json.loads(next(t for t in d['targets'] if '无约束' not in t['geometry_json'])['geometry_json']);tp=np.array([g[k] for k in ('north','east','tvd')]);ti=np.argmin(np.linalg.norm(design[:,3:6]-tp,axis=1));ut=tangents(design[ti:ti+1])[0];kop=design[np.flatnonzero(design[:,1]>0)[0]-1,0];ids=np.flatnonzero(a[:,0]>kop+1e-7)
   ns=[n for n in act if n['block_name']==d['block_name'] and n['well_id']!=d['well_id']];geo=Geometry(ns,arrays,1);v,o,along=geo.scan(a[ids]);safe=np.flatnonzero(v>=20)
   assert len(safe),('NO_SAFE',name);b=int(safe[0]);bad=np.flatnonzero(v[b:]<20);assert len(bad),('NO_RETURN',name);e=b+int(bad[0]);tr=int(o[e]);d2=float(axis_distances(tp[None,:],ut,arrays[str(ns[tr]['survey_version_id'])][:,3:6])[0][0]);gap=float(np.linalg.norm(a[ids[e],3:6]-tp));assert d2>10 and gap>200,('EVENT_CONSTRAINT',name,d2,gap)
   trim=a[:ids[e]+1];r={**records[name],'safety_start_md':float(a[ids[b],0]),'latest_md':float(trim[-1,0]),'latest_d1_m':float(v[e]),'previous_d1_m':float(v[e-1]),'minimum_episode_history_d1_m':float(v[b:e].min()),'latest_trigger_neighbor':ns[tr]['well_name'],'trigger_neighbor_d2_m':d2,'trigger_forward_distance_m':float(along[e]),'target_gap_m':gap,'first_safe_index':int(ids[b]),'latest_is_first':True,'neighbor_count':59,'retained_initial_station_count':len(trim),'design_geometry_changed':False}
   print(iteration,name,'stations',len(a),'->',len(trim),'d1',v[e],'d2',d2,'ahead',along[e],flush=True);return name,trim,r
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(audit,designs))
  changed=any(len(candidates[n])!=len(a) for n,a,r in results)
  for n,a,r in results:candidates[n]=a;records[n]=r
  if not changed:break
 else:raise AssertionError('No joint fixed point')
 # Round MD/INC/AZI exactly as the importer, then independently MC reduce.
 rounded=original.copy()
 for d in designs:
  a=candidates[d['well_name']];r=reduce(np.round(a[:,0],6),np.round(a[:,1],6),np.round(a[:,2],6)%360,np.round(a[0,3:6],6));r[:,3:6]=np.round(r[:,3:6],6)
  vid=str(next(x for x in act if x['well_id']==d['well_id'])['survey_version_id']);rounded[vid]=r
 def verify(d):
  name=d['well_name'];r=records[name];a=rounded[str(next(x for x in act if x['well_id']==d['well_id'])['survey_version_id'])];ns=[n for n in act if n['block_name']==d['block_name'] and n['well_id']!=d['well_id']];geo=Geometry(ns,rounded,1);v,o,l=geo.scan(a[r['first_safe_index']:]);assert np.all(v[:-1]>=20) and v[-1]<20,(name,v.min(),v[-1]);
  design=z[str(d['survey_version_id'])];g=json.loads(next(t for t in d['targets'] if '无约束' not in t['geometry_json'])['geometry_json']);tp=np.array([g[k] for k in ('north','east','tvd')]);ti=np.argmin(np.linalg.norm(design[:,3:6]-tp,axis=1));d2=float(axis_distances(tp[None,:],tangents(design[ti:ti+1])[0],rounded[str(ns[int(o[-1])]['survey_version_id'])][:,3:6])[0][0]);assert d2>10
  r.update(rounded_latest_d1_m=float(v[-1]),rounded_previous_d1_m=float(v[-2]),rounded_trigger_d2_m=d2,storage_precision_passed=True,status='ACCEPTED',rule='Earliest all-neighbor d1>=20, latest first d1<20; triggering-neighbor d2>10; latest-target distance>200; all stations retained before cutoff')
  np.savez_compressed(FWD/(name+'.npz'),actual=candidates[name],design=design);(FWD/(name+'.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print('ACCEPTED',name,flush=True);return r
 with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(verify,designs))
 (STAGE/'joint-acceptance.json').write_text(json.dumps({'passed':True,'project':ROOT.name,'wells':out,'criteria':{'d1_limit_m':20,'d2_limit_m':10,'target_gap_m':200,'first_episode':'earliest stored all-neighbor d1>=20 after KOP; no earlier measurements removed','comparison':'59 complete actual neighbors of the same block','design_geometry':'all10 unchanged'}},ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
