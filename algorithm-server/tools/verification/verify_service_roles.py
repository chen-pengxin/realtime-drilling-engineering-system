"""Start each isolated process role and verify real HTTP route ownership."""
from pathlib import Path
import json,os,signal,socket,subprocess,sys,time,urllib.request,urllib.error
ROOT=Path(__file__).resolve().parents[3];proof=ROOT/'docs/evidence/closed-loop-20261127';proof.mkdir(parents=True,exist_ok=True)
runtime=ROOT/'.local-runtime/service-role-verification';runtime.mkdir(parents=True,exist_ok=True)
checks={'parsing':('/api/algorithm/survey/calculate',{'stations':[{'md':0,'inclination':0,'azimuth':0},{'md':10,'inclination':0,'azimuth':0}]},200),'connector':('/internal/connectors/read',{},403),'prediction':('/api/algorithm/infer',{},422),'training':('/api/algorithm/train/tasks',None,200),'planning':('/api/algorithm/trajectory-plan/solve',{},422),'collision':('/api/algorithm/engine/catalog',None,200)}
def read(path,data=None):
 req=urllib.request.Request(f'http://127.0.0.1:{port}'+path,json.dumps(data).encode() if data is not None else None,{'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=5) as response:return response.status,json.load(response)
 except urllib.error.HTTPError as e:return e.code,e.read().decode()[:300]
results=[]
for index,(role,(path,data,expected)) in enumerate(checks.items()):
 port=8140+index
 env=dict(os.environ,DRILLING_SERVICE_ROLE=role,TRAIN_DATA_ROOT=str(runtime/role),TRAIN_TEMPLATE_ROOT=str(runtime/role),MODEL_ROOT=str(runtime/role/'models'),TRAINING_STATE_FILE='',REDIS_URL='',TASK_CALLBACK_URL='',TRAINING_QUEUE_ENABLED='false',PREDICTION_STATE_FILE='',DRILLING_CONNECTOR_TOKEN='isolated-role-smoke-token')
 with socket.socket() as s:s.bind(('127.0.0.1',port))
 with (proof/('独立服务-'+role+'.log')).open('w') as log:
  child=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT/'algorithm-server',env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  try:
   deadline=time.monotonic()+40
   while True:
    try:
     status,health=read('/health')
     if status==200:break
    except OSError:
     if child.poll() is not None or time.monotonic()>deadline:raise RuntimeError(role+' failed startup')
     time.sleep(.15)
   assert health['role']==role
   status,body=read(path,data);assert status==expected,(role,status,body)
   foreign='/api/algorithm/engine/catalog' if role!='collision' else '/api/algorithm/train/tasks'
   rejected,_=read(foreign);assert rejected==404,(role,rejected)
   results.append({'role':role,'health':health,'owned_endpoint':path,'owned_status':status,'foreign_endpoint':foreign,'foreign_status':rejected})
   print(role,'HTTP role isolation passed',flush=True)
  finally:
   os.killpg(child.pid,signal.SIGTERM)
   try:child.wait(timeout=12)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
(proof/'独立服务实测.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
