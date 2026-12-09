"""Verify exact alarm interval checkpoints against the local numerical service, without DB writes."""
from pathlib import Path
import csv,json,time
import httpx
ROOT=Path(__file__).resolve().parents[2];out=ROOT/'docs/evidence/alarm-scope-20261204';out.mkdir(parents=True,exist_ok=True)
headers={'X-Algorithm-Token':(ROOT/'.local-runtime/service-token').read_text().strip()}
payload={'reference_well_id':1,'reference_survey_version_id':11,
 'reference':{'canonical_coordinates':True,'stations':[{'md':0,'inclination':0,'azimuth':0,'north':0,'east':0,'tvd':0},{'md':100,'inclination':0,'azimuth':0,'north':0,'east':0,'tvd':100}]},
 'neighbors':[{'well_id':2,'survey_version_id':22,'canonical_coordinates':True,'stations':[{'md':0,'inclination':0,'azimuth':0,'north':20,'east':0,'tvd':0},{'md':100,'inclination':0,'azimuth':0,'north':20,'east':0,'tvd':100}]}],
 'step':17,'evaluation_from_md':10.3,'evaluation_checkpoints_md':[10.3,28.3,55.3],
 'error_model':{'model_version':'constant_isotropic','settings':{'uncertainty_model':{'type':'constant_isotropic','sigma_m':1}}}}
(out/'network-request.txt').write_text(json.dumps(payload,ensure_ascii=False,indent=2))
with httpx.Client(trust_env=False,headers=headers,timeout=30) as client:
 started=time.perf_counter();response=client.post('http://127.0.0.1:8000/api/algorithm/anti-collision/network-scan',json=payload);elapsed=(time.perf_counter()-started)*1000
 assert response.status_code==200,response.text
 result=response.json();(out/'network-response.txt').write_text(json.dumps(result,ensure_ascii=False,indent=2))
 assert result['status']=='COMPLETED',result
 rows=result['results'][0]['profile'];mds=[r['md'] for r in rows]
 for value in (10.3,28.3,55.3):assert any(abs(md-value)<1e-6 for md in mds)
 with (out/'scanned-profile.csv').open('w',encoding='utf-8-sig',newline='') as f:
  writer=csv.writer(f,lineterminator='\n');writer.writerow(['md_m','center_distance_m','sf','risk_level'])
  for row in rows:writer.writerow([row['md'],row['center_distance'],row.get('sf'),row['risk_level']])
 (out/'http-result.txt').write_text(f'HTTP {response.status_code}\nrequest_response_ms={elapsed:.3f}\nprofile_rows={len(rows)}\nexact_checkpoints=10.3,28.3,55.3\nNo business database write performed.\n')
 print(f'HTTP {response.status_code}; {elapsed:.3f}ms; all 3 exact boundaries present')
