"""只读复核桌面原有24个场景，不导入数据库、不修改原数据。"""
import os,sys,json,csv,math,time,hashlib
from pathlib import Path
import numpy as np
ROOT=Path('/Users/ermoon/Desktop/模拟数据集')
OUT=Path(os.environ.get('FIVE_SCENE_REVIEW_OUTPUT',str(ROOT/'五类调整场景说明_20261129')))
OUT.mkdir(parents=True,exist_ok=True)
PROJECT=Path('/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system')
os.environ['DRILLING_SCAN_CACHE']=str(OUT/'防碰复核缓存.sqlite3')
sys.dont_write_bytecode=True
sys.path.insert(0,str(PROJECT/'algorithm-server'))
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.anticollision.evaluation import scan_network,ErrorModelConfig,CollisionThresholds
from app.tasks.replanning.scenarios import ray_hits_target
from types import SimpleNamespace

def read(path):
 with path.open(encoding='utf-8-sig',newline='') as f:
  return [{k:(float(v) if k in ('md','inclination','azimuth','north','east','tvd','dogleg') else v) for k,v in x.items()} for x in csv.DictReader(f)]
def stations(rows):return [SurveyStation(**{k:x[k] for k in ('md','inclination','azimuth','north','east','tvd')}) for x in rows]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def clean(x):
 if isinstance(x,float) and not math.isfinite(x):return str(x)
 if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
 if isinstance(x,list):return [clean(v) for v in x]
 if isinstance(x,np.generic):return clean(x.item())
 return x
results=[]
for block in ['模拟区块A','模拟区块B','模拟区块C','模拟区块D']:
 directory=ROOT/'代码/数值结果'/block
 wells=json.loads((directory/'井数据清单.json').read_text())
 existing=[w for w in wells if not w['planned']]
 neighbors=[(i+1,i+1,stations(read(directory/(w['meta']['well_name']+'_实钻.csv')))) for i,w in enumerate(existing)]
 for w in wells:
  if not w['planned']:continue
  begun=time.perf_counter();name=w['meta']['well_name'];scene=w['scenario'];target=w['target'];shape=target['shape']
  sources={k:directory/(name+'_'+k+'.csv') for k in ['设计','实钻','再规划']}
  data={k:read(p) for k,p in sources.items()};current=data['实钻'][-1];end=data['再规划'][-1]
  s=np.array([current[k] for k in ('north','east','tvd')]);t=np.array([target[k] for k in ('north','east','tvd')]);i,a=np.radians([current['inclination'],current['azimuth']]);v=np.array([np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)])
  along=max(0,float((t-s)@v));miss=float(np.linalg.norm(t-s-along*v));region=SimpleNamespace(**target,kind='BOX' if shape['type']=='长方体' else 'SPHERE',tolerance_north=shape.get('length_m',1)/2,tolerance_east=shape.get('width_m',1)/2,tolerance_tvd=shape.get('height_m',1)/2)
  hit=ray_hits_target(s,v,region,shape.get('radius_m',.5))
  length=max(along,float(np.linalg.norm(t-s)),1.)
  reference=stations(data['实钻'])
  for length_i in np.linspace(0,length,max(2,math.ceil(length/30)+1))[1:]:reference.append(SurveyStation(current['md']+float(length_i),current['inclination'],current['azimuth'],*(s+length_i*v)))
  network=scan_network(reference,neighbors,step=1.,error_model=ErrorModelConfig(),thresholds=CollisionThresholds(),evaluation_from_md=current['md'],incremental_from_md=current['md'])
  collision=network['min_distance']<=5 or network['minimum_sf']<=1.5
  nearest=network['nearest_pair'];least=min(network['pairs'],key=lambda x:x['sf'] if x['sf'] is not None else math.inf)
  di=math.degrees(math.atan2(np.linalg.norm((t-s)[:2]),(t-s)[2]))-current['inclination'];da=(math.degrees(math.atan2(t[1]-s[1],t[0]-s[0]))-current['azimuth']+180)%360-180
  classified='绕障' if collision else '无需调整对照' if hit else '扭方位' if abs(da)>6 else '增斜' if di>3 else '降斜' if di< -3 else '稳斜调整'
  expected={1:'无需调整对照',2:'增斜',3:'降斜',4:'扭方位',5:'稳斜调整',6:'绕障'}[scene['number']]
  summary=dict(block=block,well=name,original_scene=scene['name'],expected_scene=expected,reviewed_scene=classified,valid=expected==classified and network['status']=='COMPLETED',target=target,current=current,original_design_deviation_m=scene['design_deviation_m'],trend_miss_center_m=miss,trend_hits_region=hit,inclination_difference_deg=di,azimuth_difference_deg=da,trend_min_center_distance_m=network['min_distance'],trend_min_sf=network['minimum_sf'],trend_collision_risk=collision,network_status=network['status'],neighbor_count=len(neighbors),nearest_neighbor=existing[int(nearest['neighbor_well_id'])-1]['meta']['well_name'],minimum_sf_neighbor=existing[int(least['neighbor_well_id'])-1]['meta']['well_name'],corrected_endpoint_error_m=float(np.linalg.norm(np.array([end[k] for k in ('north','east','tvd')])-t)),point_counts={k:len(v) for k,v in data.items()},max_md_step={k:max(b['md']-a['md'] for a,b in zip(v,v[1:])) for k,v in data.items()},max_dls={k:max(x['dogleg'] for x in v) for k,v in data.items()},source_paths={k:str(v) for k,v in sources.items()},sha256={k:digest(v) for k,v in sources.items()},elapsed_seconds=time.perf_counter()-begun)
  summary['network_pairs']=[{k:p.get(k) for k in ['neighbor_well_id','sf','min_distance','risk_level','min_distance_md','min_sf_md']} for p in network['pairs']]
  results.append(clean(summary));(OUT/'复核结果.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,allow_nan=False))
  print(block,name,expected,'=>',classified,'hit',hit,'D',round(network['min_distance'],4),'SF',round(network['minimum_sf'],5),'seconds',round(summary['elapsed_seconds'],2),flush=True)
fields=['block','well','original_scene','expected_scene','reviewed_scene','valid','trend_miss_center_m','trend_hits_region','trend_min_center_distance_m','trend_min_sf','original_design_deviation_m','corrected_endpoint_error_m','elapsed_seconds']
with (OUT/'复核数据表.csv').open('w',encoding='utf-8-sig',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore',lineterminator='\n');writer.writeheader();writer.writerows(results)
print('FINISHED',len(results),sum(r['valid'] for r in results),flush=True)
