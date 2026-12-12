"""Exercise actual supplied weights, causal inputs and isolated version state."""
from copy import deepcopy
import math,json
from concurrent.futures import Future
import pytest
from app.tasks.prediction.attitude_v1.runtime import Runtime,BASE_ID
from app.shared.trajectory.min_curvature import compute_minimum_curvature

@pytest.fixture
def runtime(tmp_path):
 r=Runtime(tmp_path/'models');yield r;r.pool.shutdown(wait=True)
@pytest.fixture
def payload():
 return {'stations':[s.to_dict() for s in compute_minimum_curvature([(i*30,10+i*.2,45+i*.1) for i in range(25)],(1000,2000,0))],'sensor_offset_m':10,'prediction_step':9,'wellbore_id':101}

def test_real_weights_return_known_attitudes_and_system_well_group_names(runtime,payload):
 out=runtime.infer(payload)
 assert out['source']=='TRAINED_MODEL' and out['model_version']==BASE_ID
 assert out['zero_length_pose']['inclination']==pytest.approx(14.7767317376,abs=1e-7)
 assert out['forward_9m']['azimuth']==pytest.approx(47.3261326346,abs=1e-7)
 assert [r['md'] for r in out['predicted_stations']]==[730,739,758]
 assert all({'md','inclination','azimuth','north','east','tvd'}<=r.keys() for r in out['predicted_stations'])
 assert out['training']=={} and not (runtime.root/'versions.json').exists()
 json.dumps(out,allow_nan=False)

def test_future_measurements_do_not_change_prediction(runtime,payload):
 baseline=runtime.infer(payload)
 expanded=deepcopy(payload);expanded['bit_md']=730
 expanded['stations']+=[{'md':780,'inclination':150,'azimuth':190,'north':9999,'east':8888,'tvd':7777}]
 out=runtime.infer(expanded)
 assert out['excluded_future_station_count']==1
 assert out['forward_28m']==baseline['forward_28m']

@pytest.mark.parametrize('mutate',[lambda p:p['stations'].append(p['stations'][-1]),lambda p:p.update(sensor_offset_m=100),lambda p:p['stations'][-1].update(inclination=math.nan)])
def test_bad_inputs_are_rejected_without_a_new_version(runtime,payload,mutate):
 mutate(payload)
 with pytest.raises(ValueError):runtime.infer(payload)
 assert runtime.manifest()['active']==BASE_ID

def test_automatic_training_requires_explicit_enable_and_mature_sample_gate(runtime,payload,monkeypatch):
 calls=[]
 class Pool:
  def submit(self,fn,*args):calls.append(args);return Future()
 runtime.pool.shutdown(wait=True);runtime.pool=Pool();runtime.pool.shutdown=lambda **kw:None
 runtime.infer(payload);assert not calls
 payload['auto_incremental_training']=True;payload['training_policy']={'minimumNewSamples':100,'intervalSeconds':300}
 runtime.infer(payload);assert not calls
 # First activation establishes a cursor; it never retrains all history on startup.
 manifest=runtime.manifest();manifest['training_cursors']['101']['checked_at']=0;runtime.save(manifest)
 payload['stations']=[s.to_dict() for s in compute_minimum_curvature([(i*30,10+i*.2,45+i*.1) for i in range(35)],(1000,2000,0))]
 runtime.infer(payload);assert not calls
 payload['training_policy']['minimumNewSamples']=10
 runtime.infer(payload);assert len(calls)==1
 runtime.infer(payload);assert len(calls)==1

def test_incremental_sample_count_and_threshold_survive_runtime_restart(runtime,payload):
 payload['auto_incremental_training']=True
 payload['training_policy']={'minimumNewSamples':10000,'intervalSeconds':0}
 runtime.infer(payload)
 manifest=runtime.manifest();manifest['training_cursors']['101']['checked_at']=0;runtime.save(manifest)
 payload['stations']=[s.to_dict() for s in compute_minimum_curvature([(i*30,10+i*.2,45+i*.1) for i in range(31)],(1000,2000,0))]
 runtime.infer(payload)
 expected=sum(row['md']>720 for row in payload['stations'])
 assert runtime.status()['training']['101']['new_samples']==expected

 restarted=Runtime(runtime.root);restarted.pool.shutdown(wait=True)
 state=restarted.status()['training']['101']
 assert state['new_samples']==expected
 assert state['status']=='WAITING_FOR_DATA'
 assert restarted.manifest()['training_cursors']['101']['pending_new_samples']==expected

def test_unknown_version_cannot_be_activated(runtime):
 with pytest.raises(ValueError):runtime.activate('../../foreign')
 assert runtime.manifest()['active']==BASE_ID

@pytest.mark.parametrize('revision',['correction','shorter','replay_after_restart'])
def test_historical_changes_cannot_bypass_ten_thousand_sample_gate(runtime,payload,revision):
 calls=[]
 runtime.pool.shutdown(wait=True)
 runtime.pool=type('Pool',(),{'submit':lambda self,*args:calls.append(args),'shutdown':lambda *a,**kw:None})()
 policy={**payload,'training_policy':{'minimumNewSamples':10000,'intervalSeconds':0}}
 rows=payload['stations']
 runtime.schedule(rows,policy,BASE_ID)
 original=runtime.manifest()['training_cursors']['101']
 revised=deepcopy(rows)
 if revision=='shorter':revised=revised[:-3]
 else:revised[2]['inclination']+=.1
 if revision=='replay_after_restart':runtime.jobs.clear()
 runtime.schedule(revised,policy,BASE_ID)
 assert calls==[]
 cursor=runtime.manifest()['training_cursors']['101']
 assert cursor['through_md']==original['through_md']
 assert cursor['content_hash']==original['content_hash']
 assert cursor['pending_new_samples']==0
 assert cursor['training_status']=='WAITING_FOR_DATA'
 assert cursor['historical_content_changed'] is True
 runtime.schedule(rows,policy,BASE_ID)
 assert calls==[] and runtime.status()['training']['101']['new_samples']==0

def test_exact_threshold_respects_interval_and_records_trigger_without_duplicate(runtime,payload):
 calls=[]
 runtime.pool.shutdown(wait=True)
 runtime.pool=type('Pool',(),{'submit':lambda self,*args:calls.append(args),'shutdown':lambda *a,**kw:None})()
 policy={**payload,'training_policy':{'minimumNewSamples':10000,'intervalSeconds':300}}
 rows=payload['stations']
 runtime.schedule(rows,policy,BASE_ID)
 more=rows+[dict(rows[-1],md=rows[-1]['md']+i+1) for i in range(10000)]
 runtime.schedule(more[:-1],policy,BASE_ID)
 assert not calls and runtime.status()['training']['101']['new_samples']==9999
 runtime.schedule(more,policy,BASE_ID)
 assert not calls and runtime.status()['training']['101']['new_samples']==10000
 manifest=runtime.manifest();manifest['training_cursors']['101']['checked_at']=0;runtime.save(manifest)
 runtime.schedule(more,policy,BASE_ID)
 assert len(calls)==1
 origin=calls[0][-1]
 assert origin=={'wellbore_id':'101','reason':'NEW_SAMPLE_THRESHOLD','new_samples':10000,'minimum_new_samples':10000,'interval_seconds':300.,'baseline_through_md':720.,'observed_through_md':10720.}
 runtime.schedule(more,policy,BASE_ID)
 assert len(calls)==1

def test_real_weights_cover_each_rod_and_the_configured_control_and_trend_endpoints(runtime,payload):
 payload['prediction_windows']={'zero_length_m':10,'rod_length_m':9,'control_rods':2,'trend_rods':5}
 out=runtime.infer(payload)
 assert [p['md'] for p in out['predicted_stations']]==[730,739,748,757,766,775]
 assert out['zero_length_pose']['md']==730
 assert out['control_end_pose']['md']==748
 assert out['trend_end_pose']['md']==775
 assert out['prediction_window']['trend_end_md']==775
 assert not (runtime.root/'versions.json').exists()

def test_parallel_wells_use_separate_models_and_match_serial_results(runtime,payload,monkeypatch):
 from concurrent.futures import ThreadPoolExecutor
 from threading import Barrier, Lock
 original=runtime.infer(payload)
 # Warm all four copies, then force overlapping model calls at the true prediction boundary.
 seen=set();guard=Lock();barrier=Barrier(4)
 from app.tasks.prediction.attitude_v1.runtime import Online
 predict=Online.predict
 def overlapping(self,*args,**kw):
  with guard:
   assert id(self) not in seen,'a mutable model copy was used by two wells'
   seen.add(id(self))
  try:
   barrier.wait(timeout=15)
   return predict(self,*args,**kw)
  finally:
   with guard:seen.remove(id(self))
 monkeypatch.setattr(Online,'predict',overlapping)
 with ThreadPoolExecutor(max_workers=4) as pool:
  futures=[pool.submit(runtime.infer,{**payload,'wellbore_id':101+i}) for i in range(4)]
  outputs=[f.result(timeout=25) for f in futures]
 assert all(out['predicted_stations']==original['predicted_stations'] for out in outputs)
 assert len(runtime.inference_pools)==1
