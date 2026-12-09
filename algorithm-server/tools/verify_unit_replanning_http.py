"""Exercise local numerical HTTP endpoints without importing data into the business DB.

Run from this repository: algorithm-server/.venv/bin/python algorithm-server/tools/verify_unit_replanning_http.py
The service token is read in memory and is never included in evidence.
"""
from pathlib import Path
from copy import deepcopy
import base64,csv,json,math,time
import httpx

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/evidence/units-replanning-20261203'
OUT.mkdir(parents=True,exist_ok=True)
session=httpx.Client(trust_env=False);session.headers['X-Algorithm-Token']=(ROOT/'.local-runtime/service-token').read_text().strip()
results=[]
def call(name,path,payload=None,expected=200,**kwargs):
    started=time.perf_counter();r=session.post('http://127.0.0.1:8000'+path,json=payload,timeout=30,**kwargs)
    elapsed=(time.perf_counter()-started)*1000
    results.append((name,r.status_code,expected,round(elapsed,3)))
    (OUT/(name+'-response.txt')).write_text(r.text if 'json' in r.headers.get('content-type','') else f'HTTP {r.status_code}; bytes={len(r.content)}',encoding='utf-8')
    assert r.status_code==expected,(name,r.status_code,r.text[:300])
    return r

for dim,source,target,value,expected in [
 ('length','in','mm',1,25.4),('force','tf','kN',1,9.80665),('pressure','bar','MPa',1,.1),
 ('pressure','atm','MPa',1,.101325),('pressure','at','MPa',1,.0980665),
 ('dynamicViscosity','cP','Pa.s',1,.001),('temperature','°F','°C',32,0),('length','ft','m',100,30.48)]:
    response=call('convert-'+source.replace('/','_'),'/api/algorithm/units/convert',dict(value=value,dimension=dim,from_unit=source,to_unit=target)).json()
    assert math.isclose(response['value'],expected,abs_tol=1e-10)
call('reject-mass-as-force','/api/algorithm/units/convert',dict(value=1,dimension='force',from_unit='t',to_unit='kN'),422)
raw='测深（ft）,钻压（tf）,立管压力（psi）,塑性黏度（cP）,钻井液密度（ppg）,扭矩（lbf.ft）\n100,1,1000,30,10,100\n'
(OUT/'mixed-petroleum-input.csv').write_text(raw,encoding='utf-8-sig')
parsed=call('mixed-petroleum-parse','/internal/sources/inspect',files={'file':('mixed.csv',raw.encode(),'text/csv')}).json()
measurements=parsed['metadata']['business_measurements']['records']
assert math.isclose(measurements[0]['values']['md'],30.48)
assert math.isclose(measurements[0]['values']['plastic_viscosity'],.03)

def context(delta=0):
    def row(md,offset=0):return dict(md=md,inclination=45,azimuth=0,north=(md-1000)/math.sqrt(2),east=offset,tvd=1000+(md-1000)/math.sqrt(2))
    return dict(windows=dict(zero_length_m=10,rod_length_m=10,control_rods=1,trend_rods=3),design_stations=[row(1000),row(1100)],predicted_stations=[row(md,delta*(md-1000)/40) for md in (1010,1020,1030,1040)],bit_md=1010,planes={k:dict(enabled=k=='normal',threshold_m=5) for k in ('horizontal','vertical','normal')})
for label,delta,collision,expected in [('no-adjustment',0,False,'NO_ADJUSTMENT'),('deviation',12,False,'DEVIATION'),('collision',12,True,'COLLISION')]:
    payload=dict(start_md=1000,start_north=0,start_east=0,start_tvd=1000,start_inclination=45,start_azimuth=0,target=dict(north=100,east=0,tvd=1100),native_options=dict(trajectory_mode='arc-straight',n_segments=3,prediction_assessment=context(delta),known_collision_risk=collision))
    (OUT/(label+'-request.txt')).write_text(json.dumps(payload,ensure_ascii=False,indent=2))
    output=call(label,'/api/algorithm/trajectory-plan/assess',payload).json()
    assert output['scene_audit']['selected_scene']==expected,output
stations=[dict(md=0,inclination=0,azimuth=0,north=0,east=0,tvd=0),dict(md=30,inclination=2,azimuth=90,north=0,east=.523545612, tvd=29.993908023)]
policy={'displayUnits':{'length':'ft','angle':'rad','angularRate':'deg/100ft'}}
for format in ('csv','xlsx','las'):
    payload=dict(canonical_coordinates=True,stations=stations,format=format,metadata={'quantity_units':policy})
    downloaded=call('export-'+format,'/api/algorithm/survey/export',payload)
    (OUT/('exported-trajectory.'+format)).write_bytes(downloaded.content)
    restored=call('reimport-'+format,'/api/algorithm/survey/exchange-preview',dict(content_base64=base64.b64encode(downloaded.content).decode(),suffix=format)).json()
    assert restored['count']==2
    assert math.isclose(restored['stations'][-1]['md'],30,abs_tol=.001)
    assert math.isclose(restored['stations'][-1]['inclination'],2,abs_tol=.001)
with (OUT/'http-results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.writer(f,lineterminator='\n');writer.writerow(['case','http_status','expected_status','request_response_ms']);writer.writerows(results)
print(f'{len(results)} HTTP checks passed; evidence: {OUT}')
