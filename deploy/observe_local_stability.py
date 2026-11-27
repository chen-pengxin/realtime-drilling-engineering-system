#!/usr/bin/env python3
"""Passive 72-hour observation; never fabricates load-test or 24h memory evidence."""
import argparse,collections,datetime,json,os,socket,subprocess,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--hours',type=float,default=72);p.add_argument('--interval',type=float,default=60);a=p.parse_args()
if a.hours<=0 or a.interval<1:raise SystemExit('hours must be positive and interval at least 1 second')
out=ROOT/'.local-runtime/stability-observation.jsonl';summary=ROOT/'.local-runtime/stability-observation-summary.json';out.parent.mkdir(exist_ok=True)
started=time.monotonic();healthy_since=started;previous=None;history={k:collections.deque(maxlen=1800) for k in ['algorithm','java','frontend']};count=0;failures=0
while True:
 now=time.time();row={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_hours':(time.monotonic()-started)/3600,'read_only_observation':True};processes={}
 try:
  services=json.loads((ROOT/'.local-runtime/services.json').read_text());identity={k:(v['pid'],v.get('startedAt')) for k,v in services.items()}
  if previous is not None and previous!=identity:
   healthy_since=time.monotonic()
   for name in history:
    if previous.get(name)!=identity.get(name):history[name].clear()
   row['managed_process_identity_changed']=True
  previous=identity
  for name,service in services.items():
   pid=int(service['pid']);r=subprocess.run(['ps','-p',str(pid),'-o','rss=,lstart='],capture_output=True,text=True);parts=r.stdout.strip().split(None,1)
   alive=r.returncode==0 and bool(parts) and (not service.get('startedAt') or parts[1].strip()==service['startedAt'])
   value={'alive':alive,'rss_bytes':int(parts[0])*1024 if alive else None};processes[name]=value
   if alive:
    history[name].append((now,value['rss_bytes']))
    older=[x for x in history[name] if now-x[0]>=86400]
    value['memory_24h_observed']=bool(older)
    value['memory_growth_24h_ratio']=(value['rss_bytes']/older[-1][1]-1) if older and older[-1][1]>0 else None
  with urllib.request.urlopen(services['algorithm']['url']+'/health',timeout=3) as response:row['algorithm_health']=json.load(response)
  for service_name in ('java','frontend'):
   check_path='/captcha/captchaImage?type=math' if service_name=='java' else '/login'
   with urllib.request.urlopen(services[service_name]['url']+check_path,timeout=3) as response:processes[service_name]['http_status']=response.status;response.read(128)
  good=len(processes)==3 and all(v['alive'] for v in processes.values()) and row['algorithm_health'].get('status')=='UP'
 except Exception as error:row['observation_error']=type(error).__name__;good=False
 count+=1
 if not good:failures+=1;healthy_since=time.monotonic()
 row.update(processes=processes,all_processes_healthy=good,consecutive_healthy_hours=(time.monotonic()-healthy_since)/3600)
 with out.open('a') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
 summary.write_text(json.dumps({'samples':count,'failed_samples':failures,'target_hours':a.hours,'last_sample':row,'continuous_72h_confirmed':row['consecutive_healthy_hours']>=72,'scope':'被动进程与健康观测；不等同于72小时持续业务负载、接入完整率或指定硬件验收'},ensure_ascii=False,indent=2))
 if time.monotonic()-started>=a.hours*3600:break
 time.sleep(min(a.interval,a.hours*3600-(time.monotonic()-started)))
