"""Verify F51's 855 -> 856 m automatic collision path in a disposable MySQL copy.

Requires an imported F field (71), F51 (740), its measured data through 856 m,
and MYSQL_PASSWORD. Runs the real Java ingest, outbox, scheduler and Python RPC.
Only the uniquely named rdes_incremental_verify_* database is writable. It is
physically dropped on exit; the working ry database is read only throughout.
"""
import os,json,time,subprocess,signal,socket,urllib.request,sys
import pymysql
from pathlib import Path
root=Path(__file__).resolve().parents[3]
out=Path(os.environ.get('RDES_INCREMENTAL_TEST_OUTPUT',str(root/'.local-runtime/incremental-collision-verification'))).resolve()
if not out.is_relative_to(root):raise ValueError('Verification output must remain inside this project')
out.mkdir(parents=True,exist_ok=True)
name='rdes_incremental_verify_'+str(time.time_ns())
conn=pymysql.connect(host='127.0.0.1',user='root',password=os.environ['MYSQL_PASSWORD'],database='ry',autocommit=True,cursorclass=pymysql.cursors.DictCursor)
created=False;child=None
try:
 with conn.cursor() as q:
  q.execute('CREATE DATABASE `'+name+'` CHARACTER SET utf8mb4');created=True
  q.execute('SHOW TABLES FROM ry');tables=[next(iter(x.values())) for x in q.fetchall()]
  for table in tables:q.execute(f'CREATE TABLE `{name}`.`{table}` LIKE ry.`{table}`')
  bores='SELECT wellbore_id FROM ry.drilling_well_group_wellbore WHERE well_group_id=71';wells=f'SELECT well_id FROM ry.drilling_wellbore WHERE wellbore_id IN ({bores})';versions=f'SELECT survey_version_id FROM ry.drilling_trajectory_version WHERE wellbore_id IN ({bores})'
  filters={'drilling_block':'block_id IN (SELECT block_id FROM ry.drilling_well_group WHERE well_group_id=71)','drilling_well_group':'well_group_id=71','drilling_well':f'well_id IN ({wells})','drilling_wellbore':f'wellbore_id IN ({bores})','drilling_well_group_wellbore':'well_group_id=71','drilling_neighbor_selection':'well_group_id=71','drilling_trajectory_head':f'wellbore_id IN ({bores})','drilling_trajectory_version':f'wellbore_id IN ({bores})','drilling_trajectory_revision':f'survey_version_id IN ({versions})','drilling_trajectory_provenance':f'survey_version_id IN ({versions})','drilling_realtime_ingest_event':f'survey_version_id IN ({versions})','drilling_trajectory_version':f'survey_version_id IN ({versions})','drilling_trajectory_station':f'survey_version_id IN ({versions})','drilling_file_source':'well_group_id=71','drilling_file_source':'well_group_id=71','drilling_engineering_node':'well_group_id=71','drilling_engineering_document':'node_id IN (SELECT node_id FROM ry.drilling_engineering_node WHERE well_group_id=71)','drilling_engineering_document_file':'document_id IN (SELECT d.document_id FROM ry.drilling_engineering_document d JOIN ry.drilling_engineering_node n ON n.node_id=d.node_id WHERE n.well_group_id=71)','data_file':f'well_group_id=71 OR file_id IN (SELECT source_file_id FROM ry.drilling_trajectory_version WHERE survey_version_id IN ({versions}))','drilling_engineering_config':'1=1','drilling_account_policy':'1=1'}
  for table,where in filters.items():q.execute(f'INSERT INTO `{name}`.`{table}` SELECT * FROM ry.`{table}` WHERE {where}')
  q.execute('USE `'+name+'`');q.execute("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=740 AND trajectory_kind='ACTUAL'");vid=q.fetchone()['survey_version_id']
  q.execute('SELECT md,inclination,azimuth FROM drilling_trajectory_station WHERE survey_version_id=%s AND md=856',(vid,));station={k:float(v) for k,v in q.fetchone().items()}
  # Only this disposable copy is shortened, never ry or the retained F data.
  q.execute('DELETE FROM drilling_trajectory_station WHERE survey_version_id=%s AND md>855',(vid,));q.execute('UPDATE drilling_trajectory_version SET max_md=855 WHERE survey_version_id=%s',(vid,))
  q.execute('SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1');defaults=json.loads(q.fetchone()['algorithm_defaults_json']);defaults.setdefault('automation',{}).update(predictionEnabled=False,replanningEnabled=False,trainingEnabled=False)
  q.execute('INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(%s,\'isolated-performance\')',(json.dumps(defaults),))
 env=dict(os.environ);env.update(DRILLING_SCAN_CACHE=str(out/(name+'-cache.sqlite3')),DRILLING_SERVICE_TOKEN='',DRILLING_CONNECTOR_TOKEN='',TASK_CALLBACK_URL='',REDIS_URL='',TRAINING_QUEUE_ENABLED='false',DRILLING_SERVICE_ROLE='all',MODEL_ROOT=str(out/'models'),TRAIN_DATA_ROOT=str(out),TRAINING_STATE_FILE=str(out/'training-state.json'))
 with socket.socket() as sock:sock.bind(('127.0.0.1',8128))
 with (out/'integration-algorithm.log').open('w') as log:child=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8128'],cwd=root/'algorithm-server',env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 deadline=time.monotonic()+40
 while True:
  try:
   with urllib.request.urlopen('http://127.0.0.1:8128/health',timeout=1) as response:
    if response.status==200:break
  except OSError:
   assert child.poll() is None and time.monotonic()<deadline
   time.sleep(.2)
 env.update(RDES_INCREMENTAL_TEST_JDBC=f'jdbc:mysql://127.0.0.1:3306/{name}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',RDES_INCREMENTAL_TEST_ENGINE='http://127.0.0.1:8128',RDES_INCREMENTAL_TEST_PROFILE=str(out),RDES_INCREMENTAL_TEST_STATION=json.dumps(station),RDES_INCREMENTAL_TEST_EVIDENCE=str(out/'integration-result.json'))
 with (out/'integration-java.log').open('w') as log:result=subprocess.run(['mvn','-q','-f','ruoyi-java/pom.xml','-pl','ruoyi-admin','-am','test','-Dtest=CollisionIncrementalRuntimeTest','-Dsurefire.failIfNoSpecifiedTests=false'],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
 print('integration exit',result.returncode,flush=True)
 if result.returncode:raise RuntimeError('See integration-java.log')
finally:
 if child and child.poll() is None:
  os.killpg(child.pid,signal.SIGTERM)
  try:child.wait(15)
  except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
 if created:
  with conn.cursor() as q:q.execute('DROP DATABASE `'+name+'`')

 for path in out.glob(name+'-cache.sqlite3*'):path.unlink(missing_ok=True)
 conn.close();(out/'cleanup.json').write_text(json.dumps(dict(database=name,physically_deleted=True,original_database_modified=False)))
