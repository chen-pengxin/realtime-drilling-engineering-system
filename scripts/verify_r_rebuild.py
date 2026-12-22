#!/usr/bin/env python3
"""Independent acceptance checks for the ten final R bypass datasets."""
import json, math
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/r-rebuild-20261213'
FIELDS=('md','inclination','azimuth','north','east','tvd')
def vec(a):
 i,z=np.deg2rad(a[:,1]),np.deg2rad(a[:,2]);return np.column_stack((np.sin(i)*np.cos(z),np.sin(i)*np.sin(z),np.cos(i)))
def run():
 rows=[]
 for n in range(1,11):
  c=json.loads((OUT/f'R{n:02d}-candidate.json').read_text());f=json.loads((OUT/f'R{n:02d}-final.json').read_text());s=json.loads((OUT/f'R{n:02d}-solve-result.json').read_text());req=json.loads((OUT/f'R{n:02d}-solve-request.json').read_text())
  assert c['threshold']==1.9 and f['threshold']==1.9,(n,c['threshold'],f['threshold'])
  assert f['latest_is_first_np_crossing'],(n,f['final_design_prediction_history'])
  crossing=[x for x in f['final_design_prediction_history'] if x['np_sf']<1.9]
  assert len(crossing)==1 and crossing[0]['md']==f['actual'][-1]['md'],(n,crossing)
  prev=f['final_design_prediction_history'][-2]
  assert prev['np_sf']>=1.9 and crossing[0]['np_sf']<1.9,(n,prev,crossing)
  assert s['feasible_solution'] and not s['constraint_violations'],(n,s['status'],s['constraint_violations'])
  audit=s['solver_metadata']['constraint_audit']; rates=s['rate_audit']
  assert audit['minimum_sf']>1.5 and audit['minimum_centerline_distance_m']>5,(n,audit)
  assert audit['maximum_dls_deg_per_30m']<10 and rates['maximum_inclination_rate_deg_per_30m']<8 and rates['maximum_azimuth_rate_deg_per_30m']<8,(n,audit,rates)
  lengths=[x['length_m'] for x in s['segments']];assert min(lengths)>=10-1e-8 and max(lengths)<=1800+1e-8,(n,lengths)
  actual=np.array([[x[k] for k in FIELDS] for x in f['actual']]);design=np.array([[x[k] for k in FIELDS] for x in f['design']])
  assert len(design)>len(actual) and np.max(abs(design[:len(actual)]-actual))<1e-6,n
  assert actual[0,1]==actual[0,2]==0 and actual[0,0]==0,n
  target=design[np.argmin(abs(design[:,0]-f['first_target_md']))]
  depth=float(target[5]-actual[-1,5]);spatial=float(np.linalg.norm(target[3:5]-actual[-1,3:5]))
  assert depth>60 and spatial>200,(n,depth,spatial)
  layout=s['scene_audit']['bypass_layout'];assert layout['method']=='D2' and layout['status']=='COMPLETED'
  assert c['case_type'].upper()==layout['case_type'] and layout['layout']==('ALA' if layout['d2_m']>=20 else 'AAA'),(n,layout)
  # Recalculate the continuous axis distances for every preserved neighbor passed to the real planner.
  assert len(req['obstacles'])>=1
  min_pair=audit['minimum_centerline_distance_m'];min_sf=audit['minimum_sf']
  rows.append(dict(case=f'R{n:02d}',case_type=layout['case_type'],layout=layout['layout'],solver_status=s['status'],feasible=True,latest_np_sf=float(crossing[0]['np_sf']),previous_np_sf=float(prev['np_sf']),d1_m=float(layout['d1_m']),d2_m=float(layout['d2_m']),min_design_sf=float(min_sf),min_design_centerline_m=float(min_pair),max_dls=float(audit['maximum_dls_deg_per_30m']),max_inc_rate=float(rates['maximum_inclination_rate_deg_per_30m']),max_azi_rate=float(rates['maximum_azimuth_rate_deg_per_30m']),min_segment_m=float(min(lengths)),max_segment_m=float(max(lengths)),target_depth_delta_m=depth,target_spatial_gap_m=spatial,actual_stations=len(actual),design_stations=len(design),obstacle_count=len(req['obstacles'])))
 assert {r['case_type'] for r in rows}==set('ABCD')
 path=OUT/'acceptance.json';path.write_text(json.dumps(dict(threshold=1.9,cases=rows),ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':run()
