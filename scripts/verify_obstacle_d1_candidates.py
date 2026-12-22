"""Joint every-station geometric acceptance against all 59 finite ACTUAL axes."""
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from search_obstacle_forward import Geometry,SNAP
from verify_ae_obstacle_paper import axis_distances,tangents
from redesign_obstacle_d1 import reduce
STAGE=ROOT/'outputs/obstacle-redesign-20261212'

def main():
 meta=json.loads((SNAP/'snapshot.json').read_text());z=np.load(SNAP/'snapshot.npz');arrays={k:z[k] for k in z.files};act=[r for r in meta['versions'] if r['trajectory_kind']=='ACTUAL'];designs=[r for r in meta['versions'] if r['trajectory_kind']=='DESIGN'];out=[]
 for f in sorted((STAGE/'forward').glob('模拟*.json')):
  r=json.loads(f.read_text());own=next(a for a in act if a['well_id']==r['well_id']);arrays[str(own['survey_version_id'])]=np.load(f.with_suffix('.npz'))['actual']
 for dr in designs:
  f=STAGE/'forward'/(dr['well_name']+'.json');record=json.loads(f.read_text());a=arrays[str(next(x for x in act if x['well_id']==dr['well_id'])['survey_version_id'])];d=z[str(dr['survey_version_id'])]
  g=json.loads(next(t for t in dr['targets'] if '无约束' not in t['geometry_json'])['geometry_json']);tp=np.array([g[k] for k in ('north','east','tvd')]);ti=np.argmin(np.linalg.norm(d[:,3:6]-tp,axis=1));ut=tangents(d[ti:ti+1])[0];kop=d[np.flatnonzero(d[:,1]>0)[0]-1,0];eligible=np.flatnonzero(a[:,0]>kop+1e-7)
  ns=[n for n in act if n['block_name']==dr['block_name'] and n['well_id']!=dr['well_id']];geo=Geometry(ns,arrays,1)
  values,owner,along=geo.scan(a[eligible]);safe=np.flatnonzero(values>=20);first_safe=int(safe[0]) if len(safe) else None;bad=np.flatnonzero(values[first_safe:]<20) if first_safe is not None else [];first_risk=first_safe+int(bad[0]) if len(bad) else None
  at=first_risk if first_risk is not None else len(values)-1;ni=int(owner[at]);d2=float(axis_distances(tp[None,:],ut,arrays[str(ns[ni]['survey_version_id'])][:,3:6])[0][0]);gap=float(np.linalg.norm(a[eligible[at],3:6]-tp))
  result={'well':dr['well_name'],'well_id':dr['well_id'],'wellbore_id':dr['wellbore_id'],'first_safe_md':float(a[eligible[first_safe],0]) if first_safe is not None else None,'first_risk_md':float(a[eligible[at],0]),'latest_md':float(a[-1,0]),'first_risk_d1':float(values[at]),'previous_d1':float(values[at-1]),'trigger':ns[ni]['well_name'],'d2':d2,'along':float(along[at]),'target_gap':gap,'latest_is_first':first_risk==len(values)-1,'first_episode_d2_gap_ok':first_risk is not None and d2>10 and gap>200}
  out.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
  np.savez_compressed(STAGE/'forward'/(dr['well_name']+'.profile.npz'),md=a[eligible,0],d1=values,owner=owner,along=along)
 (STAGE/'first-episode-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
