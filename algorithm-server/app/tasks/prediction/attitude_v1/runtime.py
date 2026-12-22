"""System-named inference, immutable model versions and causal incremental learning."""
from app.shared.runtime_configuration import get as runtime_value
from pathlib import Path
import json,hashlib,math,os,time,threading,uuid,copy,queue
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from .package.src.attitude.predict_api import Online
from .package.src.attitude import data as D,pipeline as P
from .package.src.attitude.extrapolate import hits
from .package.src.attitude.plan import Plan
from app.shared.trajectory.min_curvature import compute_minimum_curvature

BASE=Path(__file__).parent/'package'
BASE_ID='att_t2_des_v1'
WEIGHT=BASE/'model'/BASE_ID/'model.pkl'
BASE_SHA=next(item['sha256'] for item in json.loads((Path(__file__).parent/'原始模型清单.json').read_text()) if item['file']=='model/'+BASE_ID+'/model.pkl')

def finite(value,label):
 try:number=float(value)
 except (TypeError,ValueError):raise ValueError(label+'必须为有效数字')
 if not math.isfinite(number):raise ValueError(label+'必须为有限数值')
 return number

def canonical_stations(values):
 rows=[]
 for raw in values:
  row=dict(raw)
  for key in ('md','inclination','azimuth'):row[key]=finite(raw.get(key),key)
  if row['md']<0 or not 0<=row['inclination']<=180 or not 0<=row['azimuth']<360:raise ValueError('测点井深或姿态超出范围')
  rows.append(row)
 if len(rows)<4:raise ValueError('姿态预测至少需要4个有效测点')
 if any(b['md']<=a['md'] for a,b in zip(rows,rows[1:])):raise ValueError('测点必须按井深严格递增，重复或乱序请先清洗')
 return rows

PLAN_FIELDS=('md','inclination','azimuth','tvd','north','east')

def design_rows(values):
 return [tuple(float(row[k]) for k in PLAN_FIELDS)+(float(row.get('dogleg') or 0),) for row in values or [] if all(row.get(k) is not None for k in PLAN_FIELDS)]

def design_plan(design):
 """Same rule as the supplied training wells: a design needs at least three distinct depths."""
 rows=(design or {}).get('rows') or []
 if any(not math.isfinite(v) for row in rows for v in row):raise ValueError('设计轨迹含无效数值')
 return Plan(rows,design.get('target_md')) if len({row[0] for row in rows})>=3 else None

def training_record(saved):
 """Files written before designs were kept hold only the station list."""
 return (saved,None) if isinstance(saved,list) else (saved['stations'],saved.get('design'))

class Runtime:
 def __init__(self,state_root=None):
  self.root=Path(state_root or os.getenv('DRILLING_ATTITUDE_STATE_ROOT',str(Path.home()/'.ruoyi/prediction-models/attitude-v1')))
  self.lock=threading.RLock();self.cache={};self.inference_pools={};self.jobs={};self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='attitude-training')
 def manifest(self):
  path=self.root/'versions.json'
  if path.is_file():return json.loads(path.read_text())
  return {'active':BASE_ID,'versions':{BASE_ID:{'parent':None,'status':'ACTIVE','sha256':BASE_SHA,'source':'用户提供的钻头姿态预测模型包v1','created_at':'2026-11-28'}},'training_cursors':{}}
 def save(self,value):
  self.root.mkdir(parents=True,exist_ok=True);p=self.root/('versions.'+uuid.uuid4().hex+'.tmp');p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False));p.replace(self.root/'versions.json')
 def path(self,version):
  if version==BASE_ID:return WEIGHT
  if not version.startswith('attitude-') or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in version):raise ValueError('模型版本名称无效')
  return self.root/version/'model.pkl'
 def status(self):
  with self.lock:
   m=self.manifest();training=copy.deepcopy(self.jobs)
   for key,cursor in m.get('training_cursors',{}).items():
    if key in training or not cursor.get('training_status'):continue
    status=cursor['training_status'];message=cursor.get('training_message')
    if status=='RUNNING':status='WAITING_FOR_DATA';message='服务重启后将重新检查已累计的测点'
    training[key]={'status':status,'new_samples':int(cursor.get('pending_new_samples',0)),'through_md':cursor.get('pending_through_md',cursor.get('through_md')),'message':message,'checked_at':cursor.get('checked_at')}
   return {'active_version':m['active'],'versions':[{'version':k,**v} for k,v in m['versions'].items()],'training':training}
 def activate(self,version):
  with self.lock:
   m=self.manifest()
   if version not in m['versions']:raise ValueError('模型版本不存在')
   p=self.path(version)
   if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=m['versions'][version]['sha256']:raise ValueError('模型权重完整性检查失败')
   old=m['active'];m['versions'][old]['status']='HISTORY';m['active']=version;m['versions'][version]['status']='ACTIVE';self.save(m)
   return self.status()
 def model(self,version):
  path=self.path(version)
  with self.lock:
   if version not in self.cache:
    if hashlib.sha256(path.read_bytes()).hexdigest()!=self.manifest()['versions'][version]['sha256']:raise ValueError('模型权重哈希与登记版本不一致')
    if len(self.cache)>=runtime_value('prediction.cacheVersions'):self.cache.pop(next(iter(self.cache)))
    self.cache[version]=Online(str(path))
   return self.cache[version]
 @contextmanager
 def inference_model(self,version):
  # Each checked-out copy owns the model's mutable numerical caches.
  with self.lock:
   pool=self.inference_pools.get(version)
   if pool is None:
    if len(self.inference_pools)>=runtime_value('prediction.cacheVersions'):self.inference_pools.pop(next(iter(self.inference_pools)))
    pool=queue.LifoQueue()
    for _ in range(runtime_value('prediction.workers')):pool.put(None)
    self.inference_pools[version]=pool
  try:model=pool.get(timeout=runtime_value('prediction.waitSeconds'))
  except queue.Empty as exc:raise RuntimeError('姿态预测资源正忙，请稍后重试') from exc
  try:
   if model is None:
    with self.lock:
     path=self.path(version)
     if hashlib.sha256(path.read_bytes()).hexdigest()!=self.manifest()['versions'][version]['sha256']:raise ValueError('模型权重哈希与登记版本不一致')
     model=Online(str(path))
   yield model
  finally:pool.put(model)
 def infer(self,payload):
  if payload.get('device') not in (None,'cpu','auto'):raise ValueError('当前钻头姿态模型使用CPU推理')
  start=time.perf_counter();rows=canonical_stations(payload.get('stations') or []);offset=finite(payload.get('sensor_offset_m',10),'测斜传感器距钻头距离')
  if not 3<=offset<=30:raise ValueError('测斜传感器距钻头距离应为3–30m，与模型训练口径一致')
  bit=finite(payload.get('bit_md',rows[-1]['md']+offset),'钻头测深');known=[r for r in rows if r['md']+offset<=bit+1e-6]
  if len(known)<4:raise ValueError('按传感器到达规则筛选后不足4个已知测点')
  from app.shared.prediction_windows import PredictionWindows
  window=PredictionWindows.model_validate(payload['prediction_windows']) if payload.get('prediction_windows') else None
  if window and abs(window.zero_length_m-offset)>1e-6:raise ValueError("零长段长度必须与测斜传感器距钻头距离一致")
  horizons=window.horizons() if window else sorted({0.,9.,28.,finite(payload.get('prediction_step',9),'预测步长')})
  if horizons[0]<0 or horizons[-1]>1000:raise ValueError('预测步长超出允许范围')
  with self.lock:version=payload.get('model_version') or self.manifest()['active']
  if version not in self.manifest()['versions']:raise ValueError('模型版本未登记')
  plan=design_rows(payload.get('design_stations'))
  operations=[]
  for r in payload.get('drilling_parameters') or []:
   if r.get('md') is not None and float(r['md'])<=bit:operations.append((float(r['md']),*[float(r[k]) if r.get(k) is not None else np.nan for k in ('wob','rpm','flow_rate')]))
  daily=[]
  for row in payload.get('daily_reports') or []:
   if row.get('md') is not None and float(row['md'])<=bit:daily.append((float(row['md']),*[float(row[k]) if row.get(k) is not None else np.nan for k in ('wob','rpm','flow_rate')]))
  runs=[]
  for row in payload.get('bha_runs') or []:
   runs.append({'id':row.get('bha_id',''), 'a':float(row['from_md']),'b':float(row['to_md']),'hole':row.get('hole_diameter_mm',np.nan),'motor_od':row.get('motor_od_mm',np.nan),'n_stab':row.get('stabilizer_count',0),'stab_od':row.get('stabilizer_diameter_mm',np.nan),'stab_pos':row.get('stabilizer_distance_from_bit_m',np.nan),'L0':offset})
  tops=[(float(row['base_tvd']),str(row['formation'])) for row in payload.get('formation_tops') or []]
  with self.inference_model(version) as model:
   output=model.predict(stations=[(r['md'],r['inclination'],r['azimuth']) for r in known],D_bit=bit,horizons=horizons,L0=offset,ops=operations,daily=daily,runs=runs or None,tops=tops,plan=plan or None,plan_tgt_md=payload.get('design_target_md'),name=str(payload.get('wellbore_id') or 'system'))
  last=known[-1];anchor={k:finite(last.get(k, (payload.get('current_pose') or {}).get(k)),k) for k in ('north','east','tvd')}
  seed={k:last[k] for k in ('md','inclination','azimuth')};points=[]
  for h in horizons:
   p=output[h];point={'md':bit+h,'inclination':p['inc'],'azimuth':p['azi'],'prediction_distance_m':h,'inclination_std_dev':p['sd_inc'],'azimuth_std_dev':p['sd_azi'],'azimuth_reliable':p['azi_reliable'],'inclination_hit_probability':p['hit_prob_inc']}
   geometry=compute_minimum_curvature([seed,{k:point[k] for k in ('md','inclination','azimuth')}],(anchor['north'],anchor['east'],anchor['tvd']))[-1]
   point.update(north=geometry.north,east=geometry.east,tvd=geometry.tvd);points.append(point);seed=point;anchor=point
  result={'device':'cpu','source':'TRAINED_MODEL','model_version':version,'bit_md':bit,'sensor_offset_m':offset,'last_station_md':last['md'],'known_station_count':len(known),'excluded_future_station_count':len(rows)-len(known),'zero_length_pose':points[0],'zero_length_extrapolation':points[0],'forward_9m':next((p for p in points if p['prediction_distance_m']==9),None),'forward_28m':next((p for p in points if p['prediction_distance_m']==28),None),'predicted_stations':points,'predicted_pose':points[-1],'elapsed_ms':round((time.perf_counter()-start)*1000,3),'model_evaluation':{'note':'原包封存井参考成绩未达到用户技术指标；集成成功不代表预测精度达标','source':'原始模型包测试报告'}}
  if window:
   result['prediction_window']=window.positions(last['md'],bit)
   result['selected_end_pose']=points[-1]
   result['control_end_pose']=next((p for p in points if abs(p['md']-result['prediction_window']['control_end_md'])<1e-6),None)
   result['trend_end_pose']=next((p for p in points if abs(p['md']-result['prediction_window']['trend_end_md'])<1e-6),None)
  if payload.get('auto_incremental_training') is True:
   self.schedule(known,payload,version,{'rows':plan,'target_md':payload.get('design_target_md')})
  result['training']=self.status()['training'];return result
 def schedule(self,rows,payload,parent,design=None):
  key=str(payload.get('wellbore_id') or payload.get('well_name') or 'system');policy=payload.get('training_policy') or {};minimum=int(policy.get('minimumNewSamples',10000));interval=float(policy.get('intervalSeconds',300));through=rows[-1]['md']
  with self.lock:
   m=self.manifest();cursors=m.setdefault('training_cursors',{});cursor=cursors.get(key,{});job=self.jobs.get(key,{})
   fingerprint=hashlib.sha256(json.dumps([(r['md'],r['inclination'],r['azimuth']) for r in rows]).encode()).hexdigest()
   if not cursor:
    cursors[key]={'through_md':through,'checked_at':time.time(),'content_hash':fingerprint,'baseline_only':True,'pending_new_samples':0,'pending_through_md':through,'training_status':'WAITING_FOR_DATA','training_message':'已记录当前测点，等待新增实测数据后训练'};self.save(m);self.jobs[key]={'status':'WAITING_FOR_DATA','message':'已记录当前测点，等待新增实测数据后训练','new_samples':0,'through_md':through};return
   count=sum(r['md']>cursor.get('through_md',-1) for r in rows)
   revised=through<=cursor.get('through_md',-1) and fingerprint!=cursor.get('content_hash')
   stale_running=cursor.get('training_status')=='RUNNING' and key not in self.jobs
   if job.get('status')=='RUNNING':return
   now=time.time();due=now-max(cursor.get('checked_at',0),job.get('checked_at',0))>=interval
   cursor['pending_new_samples']=count;cursor['pending_through_md']=through;cursor['last_checked_at']=now
   # Replayed/shortened snapshots and historical corrections are not new
   # measurements. Neither may bypass the configured sample or time gate.
   cursor['training_status']='WAITING_FOR_DATA';cursor['training_message']='新增测点尚未达到自动更新阈值' if count<minimum else '已达到更新条件，等待训练检查间隔' if not due and not stale_running else None
   cursor['historical_content_changed']=revised
   cursors[key]=cursor;self.save(m)
   self.jobs[key]={'status':'WAITING_FOR_DATA','new_samples':count,'through_md':through,'message':cursor.get('training_message')}
   if count<minimum or len(rows)<10:return
   if not due and not stale_running:return
   cursor['training_status']='RUNNING';cursor['training_message']=None;cursor['checked_at']=now;cursors[key]=cursor;self.save(m)
   origin={'wellbore_id':key,'reason':'NEW_SAMPLE_THRESHOLD','new_samples':count,'minimum_new_samples':minimum,'interval_seconds':interval,'baseline_through_md':cursor.get('through_md'),'observed_through_md':through}
   self.jobs[key]={'status':'RUNNING','parent_version':parent,'through_md':through,'checked_at':time.time(),'training_origin':origin};self.pool.submit(self.train,key,copy.deepcopy(rows),parent,dict(policy),copy.deepcopy(design),origin)
 def train(self,key,rows,parent,policy,design=None,origin=None):
  start=time.perf_counter()
  try:
   model=self.model(parent).m;allw=D.load_wells64();old={};manifest=self.manifest()
   for name in model.wells_tr:
    if name in allw:old[name]=allw[name]
    elif name in manifest.get('training_wells',{}):
     path=self.root/manifest['training_wells'][name];saved,saved_design=training_record(json.loads(path.read_text()));old[name]=D.Well(name,*zip(*[(r['md'],r['inclination'],r['azimuth']) for r in saved]),plan=design_plan(saved_design))
    else:raise ValueError('缺少父模型历史训练井：'+name+'；禁止悄悄丢弃历史增量数据')
   if len(old)<2:raise ValueError('缺少父模型的历史训练井，禁止用单井覆盖原模型')
   name='system-'+key;arr=[(r['md'],r['inclination'],r['azimuth']) for r in rows];plan=design_plan(design);new=D.Well(name,*zip(*arr),plan=plan);cut=max(5,int(len(rows)*(1-float(policy.get('validationRatio',.2)))));prefix=D.Well(name,*zip(*arr[:cut]),plan=plan);cases=D.build_T2({name:new});mask=cases.D>=arr[cut-1][0];validation=cases.take(mask)
   if len(validation)<3:raise ValueError('尚无足够成熟的留出标签，等待更多实测数据')
   hp=dict(model.hp);hp['device']='cpu';hp['nthread']=1
   if 'rounds' in policy:hp['rounds']=max(2,min(1000,int(policy['rounds'])))
   shadow=P.AttitudeModel(model.name,hp,False,model.mech_prm).fit(D.build_T2({**old,name:prefix}))
   def score(m):
    out=m.predict(validation);return float(hits(validation,out['inc'],out['azi'])[0].mean())
   before,after=score(model),score(shadow);passed=after+1e-12>=before-float(policy.get('maximumRegressionMargin',0));child=P.AttitudeModel(model.name,hp,False,model.mech_prm).fit(D.build_T2({**old,name:new}));version='attitude-'+uuid.uuid4().hex;directory=self.root/version;directory.mkdir(parents=True);weight=directory/'model.pkl';child.save(str(weight));metrics={'parent_hit_rate':before,'candidate_hit_rate':after,'validation_samples':len(validation),'chronological_cut_md':arr[cut-1][0],'new_observed_through_md':rows[-1]['md'],'passed':passed,'design_used':plan is not None,'seconds':round(time.perf_counter()-start,3),'update_method':'历史训练井与新增实测样本合并重训，不是旧树续训'}
   with self.lock:
    m=self.manifest();activate=passed and m['active']==parent and policy.get('autoActivate',True);m['versions'][version]={'parent':parent,'status':'ACTIVE' if activate else 'CANDIDATE','sha256':hashlib.sha256(weight.read_bytes()).hexdigest(),'created_at':time.strftime('%Y-%m-%dT%H:%M:%S'),'metrics':metrics,'training_origin':copy.deepcopy(origin or {'wellbore_id':key,'reason':'UNRECORDED'})}
    if activate:m['versions'][parent]['status']='HISTORY';m['active']=version
    relative='training-data/'+hashlib.sha256(name.encode()).hexdigest()+'.json';data_path=self.root/relative;data_path.parent.mkdir(parents=True,exist_ok=True);data_path.write_text(json.dumps({'stations':rows,'design':design if plan is not None else None},ensure_ascii=False,allow_nan=False));m.setdefault('training_wells',{})[name]=relative
    m.setdefault('training_cursors',{})[key]={'through_md':rows[-1]['md'],'checked_at':time.time(),'content_hash':hashlib.sha256(json.dumps([(r['md'],r['inclination'],r['azimuth']) for r in rows]).encode()).hexdigest(),'pending_new_samples':0,'pending_through_md':rows[-1]['md'],'training_status':'SUCCEEDED' if passed else 'CANDIDATE','training_message':None};self.save(m);self.jobs[key]={'status':'SUCCEEDED' if passed else 'CANDIDATE','version':version,'new_samples':0,'through_md':rows[-1]['md'],**metrics}
  except Exception as error:
   with self.lock:
    m=self.manifest();cursor=m.setdefault('training_cursors',{}).get(key,{})
    status='WAITING_FOR_DATA' if isinstance(error,ValueError) else 'FAILED';cursor['training_status']=status;cursor['training_message']=str(error);cursor['pending_through_md']=rows[-1]['md'];cursor['checked_at']=time.time();m['training_cursors'][key]=cursor;self.save(m)
    self.jobs[key]={'status':status,'message':str(error),'parent_version':parent,'new_samples':int(cursor.get('pending_new_samples',0)),'through_md':cursor.get('pending_through_md'),'checked_at':cursor['checked_at']}
  return self.jobs[key]

_runtime=None
_runtime_lock=threading.Lock()
def runtime():
 global _runtime
 with _runtime_lock:
  if _runtime is None:_runtime=Runtime()
 return _runtime
