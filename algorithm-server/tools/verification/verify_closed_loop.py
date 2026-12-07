"""Real Java/MySQL/numerical integration in a disposable, isolated database.

MYSQL_PASSWORD is read from the process environment, never written to evidence.
The script refuses to reuse databases and deletes only the database it created.
"""
from pathlib import Path
import hashlib,json,os,shutil,socket,subprocess,sys,time,urllib.request,zipfile
import numpy as np
import pymysql
ROOT=Path(__file__).resolve().parents[3]
PROOF=Path(os.getenv('RDES_TEST_PROOF',str(ROOT/'docs/evidence/closed-loop-20261127')));PROOF.mkdir(parents=True,exist_ok=True)
name='rdes_automation_verify_'+str(int(time.time()))
RUNTIME=ROOT/'.local-runtime/closed-loop-verification'/name;RUNTIME.mkdir(parents=True,exist_ok=True)
connection=pymysql.connect(host=os.getenv('MYSQL_HOST','127.0.0.1'),user=os.getenv('MYSQL_USER','root'),password=os.environ['MYSQL_PASSWORD'],autocommit=True,cursorclass=pymysql.cursors.DictCursor)
children=[];created=False;split=os.getenv("RDES_TEST_SPLIT")=="1"
try:
 with connection.cursor() as q:
  q.execute('CREATE DATABASE `'+name+'` CHARACTER SET utf8mb4');created=True
  q.execute('SHOW TABLES FROM ry');tables=[next(iter(r.values())) for r in q.fetchall()]
  for table in tables:q.execute(f'CREATE TABLE `{name}`.`{table}` LIKE `ry`.`{table}`')
  seeds=['drilling_block','drilling_well_group','drilling_well','drilling_wellbore','drilling_well_group_wellbore','drilling_neighbor_selection','drilling_trajectory_head','drilling_trajectory_version','drilling_trajectory_revision','drilling_trajectory_version','drilling_trajectory_station','drilling_file_source','drilling_file_source','drilling_engineering_node','drilling_engineering_document','drilling_engineering_document_file','data_file','drilling_engineering_config','drilling_account_policy']
  # Copy only the selected closed-loop case. Original document bodies and
  # parsed workbooks for other fields can occupy gigabytes and are irrelevant
  # to this numerical/transaction test.
  bores='SELECT wellbore_id FROM ry.drilling_well_group_wellbore WHERE well_group_id=13'
  wells=f'SELECT well_id FROM ry.drilling_wellbore WHERE wellbore_id IN ({bores})'
  versions=f'SELECT survey_version_id FROM ry.drilling_trajectory_version WHERE well_id IN ({wells})'
  filters={
   'drilling_block':'block_id IN (SELECT block_id FROM ry.drilling_well_group WHERE well_group_id=13)',
   'drilling_well_group':'well_group_id=13',
   'drilling_well':f'well_id IN ({wells})',
   'drilling_wellbore':f'wellbore_id IN ({bores})',
   'drilling_well_group_wellbore':'well_group_id=13','drilling_neighbor_selection':'well_group_id=13',
   'drilling_trajectory_head':f'wellbore_id IN ({bores})',
   'drilling_trajectory_version':f'wellbore_id IN ({bores})',
   'drilling_trajectory_revision':f'survey_version_id IN ({versions})',
   'drilling_trajectory_version':f'well_id IN ({wells})',
   'drilling_trajectory_station':f'survey_version_id IN ({versions})',
   'drilling_file_source':'well_group_id=13','drilling_file_source':'well_group_id=13',
   'drilling_engineering_node':'well_group_id=13',
   'drilling_engineering_document':'node_id IN (SELECT node_id FROM ry.drilling_engineering_node WHERE well_group_id=13)',
   'drilling_engineering_document_file':'document_id IN (SELECT d.document_id FROM ry.drilling_engineering_document d JOIN ry.drilling_engineering_node n ON n.node_id=d.node_id WHERE n.well_group_id=13)',
   'data_file':f'well_group_id=13 OR file_id IN (SELECT source_file_id FROM ry.drilling_trajectory_version WHERE well_id IN ({wells}))',
  }
  for table in seeds:
   predicate=' WHERE '+filters[table] if table in filters else ''
   q.execute(f'INSERT INTO `{name}`.`{table}` SELECT * FROM ry.`{table}`'+predicate)
  q.execute('USE `'+name+'`')
  q.execute('DELETE FROM drilling_well_group_wellbore WHERE well_group_id<>13')
  q.execute("UPDATE drilling_well_group SET status='1' WHERE well_group_id<>13")
  q.execute('UPDATE drilling_neighbor_selection SET included=1 WHERE well_group_id=13')
  q.execute('SELECT md,inclination,azimuth FROM drilling_trajectory_station WHERE survey_version_id=271 ORDER BY md');rows=q.fetchall()
  # Baseline is genuinely fit to older observations; the new training run
  # uses a later measured window and an independently held-out chronological tail.
  n=max(3,int(len(rows)*.65));x=np.array([[1,r['md']/1000] for r in rows[:n]],float);y=np.array([[r['inclination'],r['azimuth']] for r in rows[:n]],float)
  weights=np.linalg.lstsq(x,y,rcond=None)[0]
  models=RUNTIME/'models';models.mkdir(exist_ok=True)
  with zipfile.ZipFile(models/'base.zip','w') as z:z.writestr('weights.json',json.dumps({'weights':weights.tolist()}))
  for file in ['closed_loop_train.py','closed_loop_infer.py']:shutil.copy2(Path(__file__).with_name('fixtures')/file,RUNTIME/file)
  def register_file(filename,category,template=False):
   content=(models/filename if filename=='base.zip' else RUNTIME/filename).read_bytes()
   q.execute("INSERT INTO data_file(well_group_id,file_category,original_name,object_key,content_type,file_size,sha256,is_template,create_by) VALUES(13,%s,%s,%s,'application/octet-stream',%s,%s,%s,'isolated-runtime-test')",(category,filename,filename,len(content),hashlib.sha256(content).hexdigest(),'1' if template else '0'))
   return q.lastrowid
  model_file=register_file('base.zip','MODEL')
  q.execute("INSERT INTO model_version(well_group_id,model_name,version_no,file_id,status,metrics_json,create_by) VALUES(13,'闭环验证线性模型',1,%s,'READY',%s,'isolated-runtime-test')",(model_file,json.dumps({'validation_loss':1e9})));model_id=q.lastrowid
  for filename,title,capability in [('closed_loop_train.py','闭环验证训练适配器','TRAINING'),('closed_loop_infer.py','闭环验证推理适配器','INFERENCE')]:
   file=register_file(filename,'TEMPLATE',True)
   q.execute("INSERT INTO training_template(well_group_id,file_id,runtime_path,template_name,status,hyperparam_schema_json,create_by) VALUES(13,%s,%s,%s,'ACTIVE',%s,'isolated-runtime-test')",(file,filename,title,json.dumps({'capability':capability})))
  q.execute('SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1');defaults=json.loads(q.fetchone()['algorithm_defaults_json'])
  defaults['prediction'].update(modelSource='CUSTOM',modelVersionId=model_id,templateRuntimePath='closed_loop_infer.py',timeoutSeconds=10)
  defaults['automation']={'enabled':True,'collisionEnabled':True,'predictionEnabled':True,'replanningEnabled':True,'maxRetries':2,'replanningMinimumLevel':'YELLOW','replanningCooldownSeconds':0}
  # Deliberately high test-only thresholds exercise the trigger without
  # modifying any geometry, tool covariance or production engineering setting.
  defaults['thresholds'].update(redSf=1000,orangeSf=1500,yellowSf=2500)
  defaults['planning'].update(realtimeBudgetSeconds=2,maxIterations=4)
  q.execute("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(%s,'isolated-trigger-test')",(json.dumps(defaults),))
  (PROOF/'集成验证输入.json').write_text(json.dumps({'database_is_disposable':True,'reference_version':271,'new_station_md_increment':10,'real_observation_count':len(rows),'base_training_samples':n,'test_configuration':defaults},ensure_ascii=False,indent=2))
 env=dict(os.environ,TRAIN_DATA_ROOT=str(RUNTIME),TRAIN_TEMPLATE_ROOT=str(RUNTIME),MODEL_ROOT=str(models),TRAINING_STATE_FILE=str(RUNTIME/'training-tasks.json'),DRILLING_SCAN_CACHE=str(RUNTIME/'scans.sqlite3'),DRILLING_SERVICE_ROLE='all',TASK_CALLBACK_URL='',REDIS_URL='',TRAINING_QUEUE_ENABLED='false')
 # Start actual independent role processes when requested; storage remains shared.
 roles=['parsing','connector','prediction','training','planning','collision'] if split else ['all']
 routes={}
 for index,role in enumerate(roles):
  port=8160+index if split else 8129
  with socket.socket() as sock:sock.bind(('127.0.0.1',port))
  role_env=dict(env,DRILLING_SERVICE_ROLE=role)
  log=(PROOF/(('独立闭环-'+role+'.log') if split else '集成算法服务.log')).open('w')
  child=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT/'algorithm-server',env=role_env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  children.append(child);address=f'http://127.0.0.1:{port}';routes[role]=address
  deadline=time.monotonic()+45
  while True:
   try:
    with urllib.request.urlopen(address+'/health',timeout=1) as response:
     if response.status==200:break
   except OSError:
    if child.poll() is not None or time.monotonic()>deadline:raise RuntimeError(role+' numerical service failed; see evidence log')
    time.sleep(.2)
 mode='独立服务' if split else '合并数值服务'
 env.update(RDES_AUTOMATION_TEST_JDBC=f'jdbc:mysql://127.0.0.1:3306/{name}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',RDES_AUTOMATION_TEST_ENGINE=routes.get('collision',routes.get('all')),RDES_AUTOMATION_TEST_ROUTES=json.dumps(routes if split else {}),RDES_AUTOMATION_TEST_PROFILE=str(RUNTIME),RDES_AUTOMATION_TEST_EVIDENCE=str(PROOF/('完整闭环集成结果-'+mode+'.json')))
 with (PROOF/('Java闭环集成测试-'+mode+'.log')).open('w') as output:
  run=subprocess.run(['mvn','-q','-pl','ruoyi-admin','-am','test','-Dtest=AutomationRuntimeTest','-Dsurefire.failIfNoSpecifiedTests=false'],cwd=ROOT/'ruoyi-java',env=env,stdout=output,stderr=subprocess.STDOUT,timeout=360)
 if run.returncode:raise RuntimeError('closed-loop integration assertions failed; see Java闭环集成测试.log')
 print('Isolated real-service closed-loop integration passed.',flush=True)
finally:
 import signal
 for child in children:
  if child.poll() is None:os.killpg(child.pid,signal.SIGTERM)
 for child in children:
  try:child.wait(timeout=15)
  except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
 if created:
  with connection.cursor() as q:q.execute('DROP DATABASE IF EXISTS `'+name+'`')
 connection.close()
