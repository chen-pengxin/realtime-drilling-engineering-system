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
 """Files written before designs or engineering inputs were kept remain readable."""
 if isinstance(saved,list):return saved,None,None
 return saved['stations'],saved.get('design'),saved.get('engineering')


def _number(row,*keys):
 if not isinstance(row,dict):return None
 for key in keys:
  value=row.get(key)
  try:
   value=float(value)
   if np.isfinite(value):return value
  except (TypeError,ValueError):pass
 return None


def _actual(row):
 role=str(row.get('data_role','')).strip().upper()
 return role in ('','ACTUAL')


def _measurement(raw):
 row=dict(raw) if isinstance(raw,dict) else {}
 if row.get('toolface_deg') is None and row.get('toolface') is not None:row['toolface_deg']=row.get('toolface')
 if row.get('toolface') is None and row.get('toolface_deg') is not None:row['toolface']=row.get('toolface_deg')
 if row.get('wob') is None and row.get('weight_on_bit') is not None:row['wob']=row.get('weight_on_bit')
 if row.get('rpm') is None:
  if row.get('rotary_speed') is not None:row['rpm']=row.get('rotary_speed')
  elif row.get('drilling_speed') is not None:row['rpm']=row.get('drilling_speed')
 if row.get('standpipe_pressure') is None:
  if row.get('pump_pressure') is not None:row['standpipe_pressure']=row.get('pump_pressure')
  elif row.get('pressure') is not None:row['standpipe_pressure']=row.get('pressure')
 if row.get('pump_pressure') is None and row.get('standpipe_pressure') is not None:row['pump_pressure']=row.get('standpipe_pressure')
 return row


def _parameter_rows(payload,bit):
 rows=[]
 for raw in payload.get('drilling_parameters') or []:
  row=_measurement(raw);md=_number(row,'md','hole_depth_md','survey_md','to_md')
  if md is None or md>bit+1e-6:continue
  rows.append((md,row))
 rows.sort(key=lambda x:x[0]);return rows


def _daily_rows(payload,bit):
 rows=[]
 for raw in payload.get('daily_reports') or []:
  row=_measurement(raw);md=_number(row,'md','hole_depth_md','to_md','survey_md')
  if md is None or md>bit+1e-6:continue
  row['md']=md;rows.append((md,row))
 rows.sort(key=lambda x:x[0]);return rows


def _operations(payload,bit):
 return [(md,*[float(row[k]) if _number(row,k) is not None else np.nan for k in ('wob','rpm','flow_rate')]) for md,row in _parameter_rows(payload,bit)]


def _daily_operations(payload,bit):
 return [(md,*[float(row[k]) if _number(row,k) is not None else np.nan for k in ('wob','rpm','flow_rate')]) for md,row in _daily_rows(payload,bit)]


def _segments(payload,bit):
 explicit=[]
 for raw in payload.get('segs') or []:
  row=_measurement(raw)
  if isinstance(raw,(list,tuple)) and len(raw)>=3:row={'from_md':raw[0],'to_md':raw[1],'mode':raw[2],'toolface_deg':raw[3] if len(raw)>3 else None}
  a=_number(row,'from_md','a');b=_number(row,'to_md','b');mode=str(row.get('mode','')).lower()
  if a is None or b is None or b<=a or a>=bit or mode not in ('slide','rotary'):continue
  explicit.append((a,min(b,bit),mode,_number(row,'toolface_deg','toolface')))
 if explicit:return sorted(explicit)
 merged={}
 for md,row in _parameter_rows(payload,bit)+_daily_rows(payload,bit):
  merged.setdefault(md,{}).update({key:value for key,value in row.items() if value is not None and value!=''})
 values=sorted(merged.items());segments=[]
 for i,(md,row) in enumerate(values):
  wob,rpm=_number(row,'wob'),_number(row,'rpm')
  if wob is None or rpm is None or wob<=0 or rpm<0:continue
  mode='slide' if rpm<5 else 'rotary' if rpm>5 else None
  if mode is None:continue
  end=min(bit,values[i+1][0] if i+1<len(values) else bit)
  if end>md+1e-6:segments.append((md,end,mode,_number(row,'toolface_deg','toolface')))
 return segments


def _bha_inputs(payload,offset,bit):
 runs=[];comps={}
 for raw in payload.get('bha_runs') or []:
  row=dict(raw)
  if not _actual(row):continue
  a,b=_number(row,'from_md','a'),_number(row,'to_md','b')
  if a is None or b is None or a>bit+1e-6:continue
  ident=str(row.get('bha_id') or row.get('combination_no') or f'bha-{a}-{b}')
  hole=_number(row,'hole_diameter_mm','hole')
  motor=_number(row,'motor_od_mm','motor_od');stab_od=_number(row,'stabilizer_diameter_mm','stab_od');stab_pos=_number(row,'stabilizer_distance_from_bit_m','stab_pos')
  components=[]
  for item in row.get('components') or []:
   c=dict(item);name=str(c.get('name') or '')
   od=_number(c,'od','outer_diameter_mm');inner=_number(c,'id','inner_diameter_mm');length=_number(c,'length','length_m')
   if od is None or length is None:continue
   components.append({'name':name,'od':od,'id':0.0 if inner is None else inner,'length':length})
  if components:comps[ident]=components
  runs.append({'id':ident,'a':a,'b':b,'hole':np.nan if hole is None else hole,'motor_od':np.nan if motor is None else motor,
               'n_stab':_number(row,'stabilizer_count','n_stab') or 0.0,'stab_od':np.nan if stab_od is None else stab_od,
               'stab_pos':np.nan if stab_pos is None else stab_pos,'L0':_number(row,'sensor_offset_m','L0') or offset})
 runs.sort(key=lambda row:(row['a'],row['b']))
 return runs,comps


def _formation_tops(payload):
 tops=[]
 for raw in payload.get('formation_tops') or []:
  row=dict(raw);base=_number(row,'base_tvd','design_bottom_tvd')
  name=str(row.get('formation') or row.get('name') or row.get('lithology') or '')
  if base is not None and name:tops.append((base,name))
 return sorted(tops)


def _engineering_snapshot(payload,bit):
 """Persist only the causal engineering inputs used at this bit depth."""
 return {'drilling_parameters':[dict(row) for _,row in _parameter_rows(payload,bit)],
         'daily_reports':[dict(row) for _,row in _daily_rows(payload,bit)],
         'bha_runs':[dict(row) for row in (payload.get('bha_runs') or []) if _actual(dict(row)) and (_number(dict(row),'from_md','a') is not None) and _number(dict(row),'from_md','a')<=bit+1e-6],
         'formation_tops':[dict(row) for row in (payload.get('formation_tops') or [])],
         'segs':[{'from_md':a,'to_md':b,'mode':mode,'toolface_deg':tf} for a,b,mode,tf in _segments(payload,bit)],
         'bha_bend_angle_deg':payload.get('bha_bend_angle_deg')}


def _well_from_rows(name,rows,engineering=None,plan=None):
 engineering=engineering or {}
 stations=[(float(row['md']),float(row['inclination']),float(row['azimuth'])) for row in rows]
 through=stations[-1][0] if stations else 0.0
 offset=10.0
 for row in engineering.get('bha_runs') or []:
  if _number(row,'sensor_offset_m') is not None:offset=_number(row,'sensor_offset_m');break
 ops=_operations(engineering,through+offset);daily=_daily_operations(engineering,through+offset);runs,comps=_bha_inputs(engineering,offset,through+offset)
 return D.Well(name,*zip(*stations),runs=runs,comps=comps,segs=_segments(engineering,through+offset),logs=np.array(ops,float).reshape(-1,4),daily=np.array(daily,float).reshape(-1,4),tops=_formation_tops(engineering),bend=_number(engineering,'bha_bend_angle_deg'),plan=plan)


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
  operations=_operations(payload,bit);daily=_daily_operations(payload,bit);runs,comps=_bha_inputs(payload,offset,bit);segs=_segments(payload,bit);tops=_formation_tops(payload)
  bend=_number(payload,'bha_bend_angle_deg')
  with self.inference_model(version) as model:
   output=model.predict(stations=[(r['md'],r['inclination'],r['azimuth']) for r in known],D_bit=bit,horizons=horizons,L0=offset,segs=segs,ops=operations,daily=daily,runs=runs or None,comps=comps or None,tops=tops,bend=bend,plan=plan or None,plan_tgt_md=payload.get('design_target_md'),name=str(payload.get('wellbore_id') or 'system'))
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
   self.schedule(known,payload,version,{'rows':plan,'target_md':payload.get('design_target_md')},_engineering_snapshot(payload,bit))
  result['training']=self.status()['training'];return result
 def schedule(self,rows,payload,parent,design=None,engineering=None):
  key=str(payload.get('wellbore_id') or payload.get('well_name') or 'system');policy=payload.get('training_policy') or {};minimum=int(policy.get('minimumNewSamples',10000));interval=float(policy.get('intervalSeconds',300));through=rows[-1]['md']
  with self.lock:
   m=self.manifest();cursors=m.setdefault('training_cursors',{});cursor=cursors.get(key,{});job=self.jobs.get(key,{})
   fingerprint=hashlib.sha256(json.dumps({'stations':[(r['md'],r['inclination'],r['azimuth']) for r in rows],'engineering':engineering or {}},ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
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
   self.jobs[key]={'status':'RUNNING','parent_version':parent,'through_md':through,'checked_at':time.time(),'training_origin':origin}
   packed=copy.deepcopy(design)
   if engineering is not None:
    packed=dict(packed or {});packed['_engineering']=copy.deepcopy(engineering)
   # Keep the historical positional contract (design, origin) for callers and tests.
   self.pool.submit(self.train,key,copy.deepcopy(rows),parent,dict(policy),packed,origin)
 def train(self,key,rows,parent,policy,design=None,origin=None,engineering=None):
  if engineering is None and isinstance(design,dict) and '_engineering' in design:
   engineering=design.get('_engineering')
   design={key:value for key,value in design.items() if key!='_engineering'}
  start=time.perf_counter()
  try:
   model=self.model(parent).m;allw=D.load_wells64();old={};manifest=self.manifest()
   for name in model.wells_tr:
    if name in allw:old[name]=allw[name]
    elif name in manifest.get('training_wells',{}):
     path=self.root/manifest['training_wells'][name];saved,saved_design,saved_engineering=training_record(json.loads(path.read_text()));old[name]=_well_from_rows(name,saved,saved_engineering,design_plan(saved_design))
    else:raise ValueError('缺少父模型历史训练井：'+name+'；禁止悄悄丢弃历史增量数据')
   if len(old)<2:raise ValueError('缺少父模型的历史训练井，禁止用单井覆盖原模型')
   name='system-'+key;arr=[(r['md'],r['inclination'],r['azimuth']) for r in rows];plan=design_plan(design);new=_well_from_rows(name,rows,engineering,plan);cut=max(5,int(len(rows)*(1-float(policy.get('validationRatio',.2)))));prefix=_well_from_rows(name,rows[:cut],engineering,plan);cases=D.build_T2({name:new});mask=cases.D>=arr[cut-1][0];validation=cases.take(mask)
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
    relative='training-data/'+hashlib.sha256(name.encode()).hexdigest()+'.json';data_path=self.root/relative;data_path.parent.mkdir(parents=True,exist_ok=True);data_path.write_text(json.dumps({'stations':rows,'design':design if plan is not None else None,'engineering':engineering},ensure_ascii=False,allow_nan=False));m.setdefault('training_wells',{})[name]=relative
    m.setdefault('training_cursors',{})[key]={'through_md':rows[-1]['md'],'checked_at':time.time(),'content_hash':hashlib.sha256(json.dumps({'stations':[(r['md'],r['inclination'],r['azimuth']) for r in rows],'engineering':engineering or {}},ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest(),'pending_new_samples':0,'pending_through_md':rows[-1]['md'],'training_status':'SUCCEEDED' if passed else 'CANDIDATE','training_message':None};self.save(m);self.jobs[key]={'status':'SUCCEEDED' if passed else 'CANDIDATE','version':version,'new_samples':0,'through_md':rows[-1]['md'],**metrics}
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
