"""Visible D/E/F51 receive-to-commit probe; all writes stay in disposable DBs.

Read the existing simulated D/E inputs, copy one whole 60-well group into a
uniquely named database, establish the preceding baseline, then append the
last original station through the real Java receive/outbox/scheduler/RPC path.
The business DB is never updated; copied DBs and numerical caches are dropped.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

import pymysql

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
from purge_simulated_datasets import connect

PROFILE_BOOTSTRAP = '''
from collections import defaultdict
from functools import wraps
import hashlib,json,os,shutil,sqlite3,threading,time
from app import main
from app.tasks.anticollision import evaluation,collision_policy,continuous_distance,scan_cache
import uvicorn
stats=defaultdict(list);scan_lengths=[];lock=threading.Lock();active=False;scan_count=0;probe_payload=None
baseline=os.path.join(os.path.dirname(os.environ['VERIFY_PROFILE_FILE']),'baseline.sqlite3')
def timed(module,name):
    original=getattr(module,name)
    @wraps(original)
    def call(*args,**kwargs):
        started=time.perf_counter()
        try:return original(*args,**kwargs)
        finally:
            if active:
                with lock:
                    stats[module.__name__.rsplit('.',1)[-1]+'.'+name].append(time.perf_counter()-started)
                    if name=='scan_policy':scan_lengths.append(len(args[0]))
    setattr(module,name,call)
for module,names in ((evaluation,('_prepare','_preparation_source','scan_pair','_block')),
                     (collision_policy,('scan_policy','prepare_neighbor_geometry')),
                     (continuous_distance,('centerline_minimum_distance',)),
                     (scan_cache,('connect','read','read_many','write','_write_rows'))):
    for name in names:timed(module,name)
original=main._compute_collision_network
def compute(*args,**kwargs):
    global active,scan_count,probe_payload
    if os.environ.get('RDES_INCREMENTAL_TEST_BACKGROUND')=='true':return original(*args,**kwargs)
    scan_count+=1;probe_payload=args[0]
    stats.clear();scan_lengths.clear();active=True;started=time.perf_counter()
    try:return original(*args,**kwargs)
    finally:
        active=False
        value={'compute_seconds':time.perf_counter()-started,'durations_are_inclusive':True,'scan_reference_point_counts':scan_lengths,
               'functions':{key:{'calls':len(v),'total_seconds':sum(v),'maximum_seconds':max(v)}
                            for key,v in sorted(stats.items())}}
        with open(os.environ['VERIFY_PROFILE_FILE'],'w') as out:json.dump(value,out)
        if scan_count==1:
            with sqlite3.connect(os.environ['DRILLING_SCAN_CACHE']) as src,sqlite3.connect(baseline) as dst:src.backup(dst)
main._compute_collision_network=compute
@main.app.get('/_verify/workers')
def worker_probe():
    from app.shared import runtime_configuration as runtime
    previous=runtime._values['collision.pairWorkers'];cache_path=os.environ['DRILLING_SCAN_CACHE'];rows=[]
    try:
        for workers in (1,4):
            target=baseline+'.workers-'+str(workers);shutil.copyfile(baseline,target)
            os.environ['DRILLING_SCAN_CACHE']=target;runtime._values['collision.pairWorkers']=workers
            started=time.perf_counter();result=original(probe_payload)
            content=[{k:p.get(k) for k in ('neighbor_well_id','sf','min_distance','profile','risk_segments','scan_methods')} for p in result['results']]
            rows.append({'workers':workers,'seconds':time.perf_counter()-started,
                         'sf':result['minimum_sf'],'min_distance':result['min_distance'],
                         'content_sha256':hashlib.sha256(json.dumps(content,sort_keys=True).encode()).hexdigest(),
                         'incremental':result['incremental']})
        return rows
    finally:runtime._values['collision.pairWorkers']=previous;os.environ['DRILLING_SCAN_CACHE']=cache_path
uvicorn.run(main.app,host='127.0.0.1',port=int(os.environ['VERIFY_PORT']))
'''


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def execute_case(case, output,background=False,managed=False):
    source, values, _ = connect()
    admin = None
    process = None
    parsing_process = None
    connector_process = None
    folder = Path(tempfile.mkdtemp(prefix='de-latency-', dir=ROOT / '.local-runtime'))
    database = 'rdes_incremental_verify_' + str(time.time_ns())
    created = False
    evidence = dict(case=case, database=database, original_database_modified=False)
    try:
        with source.cursor() as q:
            q.execute('START TRANSACTION READ ONLY')
            q.execute('SELECT DATABASE() name')
            original = q.fetchone()['name']
            if not original.replace('_', '').isalnum():
                raise ValueError('Unsupported source database name')
            q.execute("""SELECT g.well_group_id,w.well_id,b.wellbore_id,h.survey_version_id
                FROM drilling_block block JOIN drilling_well_group g ON g.block_id=block.block_id
                JOIN drilling_well w ON w.well_group_id=g.well_group_id
                JOIN drilling_wellbore b ON b.well_id=w.well_id
                JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL'
                WHERE block.block_name=%s AND w.well_name LIKE %s""",
                ('模拟区块F' if case == 'F51' else '模拟区块' + case,
                 '%01-51' if case == 'F51' else '%01-01-%'))
            rows = q.fetchall()
            if len(rows) != 1:
                raise ValueError('Expected one primary simulated well')
            row = rows[0]
            field, bore, well, version = (int(row[k]) for k in
                ('well_group_id', 'wellbore_id', 'well_id', 'survey_version_id'))
            q.execute('SELECT md,inclination,azimuth FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md DESC LIMIT 2', (version,))
            last, preceding = q.fetchall()
            station = {key: float(value) for key, value in last.items()}
            evidence.update(field=field, bore=bore, well=well, version=version,
                            from_md=float(preceding['md']), to_md=station['md'])
        admin = pymysql.connect(host=values.get('MYSQL_HOST', '127.0.0.1'),
            port=int(values.get('MYSQL_PORT', '3306')), user=values.get('MYSQL_USER', 'root'),
            password=values.get('MYSQL_PASSWORD', values.get('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD', '')),
            autocommit=True, cursorclass=pymysql.cursors.DictCursor)
        with admin.cursor() as q:
            q.execute('CREATE DATABASE `' + database + '` CHARACTER SET utf8mb4'); created = True
            q.execute('SHOW TABLES FROM `' + original + '`')
            tables = {next(iter(row.values())) for row in q.fetchall()}
            for table in sorted(tables):
                q.execute(f'CREATE TABLE `{database}`.`{table}` LIKE `{original}`.`{table}`')
            bores = f'SELECT wellbore_id FROM `{original}`.drilling_well_group_wellbore WHERE well_group_id={field}'
            wells = f'SELECT well_id FROM `{original}`.drilling_wellbore WHERE wellbore_id IN ({bores})'
            versions = f'SELECT survey_version_id FROM `{original}`.drilling_trajectory_version WHERE wellbore_id IN ({bores})'
            filters = {
                'drilling_block': f'block_id IN (SELECT block_id FROM `{original}`.drilling_well_group WHERE well_group_id={field})',
                'drilling_well_group': f'well_group_id={field}',
                'drilling_well': f'well_id IN ({wells})',
                'drilling_wellbore': f'wellbore_id IN ({bores})',
                'drilling_well_group_wellbore': f'well_group_id={field}',
                'drilling_neighbor_selection': f'well_group_id={field}',
                'drilling_trajectory_head': f'wellbore_id IN ({bores})',
                'drilling_trajectory_version': f'survey_version_id IN ({versions})',
                'drilling_trajectory_revision': f'survey_version_id IN ({versions})',
                'drilling_trajectory_provenance': f'survey_version_id IN ({versions})',
                'drilling_trajectory_station': f'survey_version_id IN ({versions})',
                'drilling_realtime_ingest_event': f'survey_version_id IN ({versions})',
                'data_file': f'well_group_id={field} OR file_id IN (SELECT source_file_id FROM `{original}`.drilling_trajectory_version WHERE survey_version_id IN ({versions}))',
                'drilling_file_purpose': f'file_id IN (SELECT source_file_id FROM `{original}`.drilling_trajectory_version WHERE survey_version_id IN ({versions}))',
                'drilling_engineering_config': '1=1', 'drilling_account_policy': '1=1',
            }
            for table, where in filters.items():
                if table in tables:
                    q.execute(f'INSERT INTO `{database}`.`{table}` SELECT * FROM `{original}`.`{table}` WHERE {where}')
            q.execute('USE `' + database + '`')
            q.execute('SELECT h.survey_version_id,b.well_id,b.wellbore_id FROM drilling_trajectory_head h JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id WHERE x.well_group_id=%s AND b.wellbore_id=%s AND h.trajectory_kind=%s AND w.status<>%s', (field,bore,'ACTUAL','ARCHIVED'))
            evidence['copied_primary'] = q.fetchall()
            if not evidence['copied_primary']:raise ValueError('Primary input missing from disposable copy')
            q.execute('DELETE FROM drilling_trajectory_station WHERE survey_version_id=%s AND md=%s', (version, last['md']))
            q.execute('UPDATE drilling_trajectory_version SET max_md=%s WHERE survey_version_id=%s', (preceding['md'], version))
            q.execute('SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')
            defaults = json.loads(q.fetchone()['algorithm_defaults_json'])
            defaults.setdefault('automation', {}).update(predictionEnabled=False, replanningEnabled=False,
                                                        trainingEnabled=False)
            q.execute("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(%s,'isolated-performance')", (json.dumps(defaults),))
            q.execute('SELECT COUNT(*) n FROM drilling_well_group_wellbore WHERE well_group_id=%s AND wellbore_id<>%s', (field, bore))
            neighbor_count = q.fetchone()['n']
        engine_port = 8000 if managed else free_port()
        env = {**os.environ, 'DRILLING_SCAN_CACHE': str(folder / 'scan.sqlite3'),
            'DRILLING_SERVICE_ROLE': 'collision', 'DRILLING_SERVICE_TOKEN': '', 'DRILLING_CONNECTOR_TOKEN': '',
            'TASK_CALLBACK_URL': '', 'REDIS_URL': '', 'TRAINING_QUEUE_ENABLED': 'false',
            'MODEL_ROOT': str(folder / 'models'), 'TRAIN_DATA_ROOT': str(folder),
            'TRAINING_STATE_FILE': str(folder / 'training.json'), 'PREDICTION_STATE_FILE': str(folder / 'prediction.json'),
            'RUOYI_LOG_PATH': str(folder / 'logs'),
            'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
        env.update(VERIFY_PROFILE_FILE=str(folder / 'algorithm-profile.json'), VERIFY_PORT=str(engine_port),
                   RDES_INCREMENTAL_TEST_BACKGROUND='true' if background else 'false')
        if managed:
            env['DRILLING_SERVICE_TOKEN']=values.get('DRILLING_SERVICE_TOKEN','')
            env['RDES_INCREMENTAL_TEST_MANAGED']='true'
            for role,port_number in (('collision',8000),('parsing',8001),('connector',8002),('prediction',8003),('planning',8004),('training',8005)):
                env['DRILLING_'+role.upper()+'_URL']=f'http://127.0.0.1:{port_number}'
            evidence['engine']='MANAGED_COLLISION_SERVICE'
        else:
            parsing_port=free_port()
            connector_port=free_port()
            env['RDES_INCREMENTAL_TEST_SPLIT']='true'
            for role,port_number in (('collision',engine_port),('parsing',parsing_port),('connector',connector_port)):
                env['DRILLING_'+role.upper()+'_URL']=f'http://127.0.0.1:{port_number}'
            # Keep the same independently deployed boundary as the real
            # application. Warming unrelated planning pools in an all-role
            # probe consumes workstation memory and distorts collision timing.
            with (folder/'parsing.log').open('w') as log:
                parsing_process=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(parsing_port)],
                    cwd=ROOT/'algorithm-server',env={**env,'DRILLING_SERVICE_ROLE':'parsing'},stdout=log,stderr=log)
            with (folder/'connector.log').open('w') as log:
                connector_process=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(connector_port)],
                    cwd=ROOT/'algorithm-server',env={**env,'DRILLING_SERVICE_ROLE':'connector'},stdout=log,stderr=log)
            with (folder / 'algorithm.log').open('w') as log:
                process = subprocess.Popen([sys.executable, '-c', PROFILE_BOOTSTRAP], cwd=ROOT / 'algorithm-server', env=env,
                    stdout=log, stderr=log)
            evidence['engine']='ISOLATED_COLLISION_PARSING_AND_CONNECTOR_SERVICES'
        deadline = time.monotonic() + 90
        while True:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{engine_port}/health', timeout=1):break
            except OSError:
                if (process and process.poll() is not None) or time.monotonic() >= deadline:
                    raise RuntimeError('Isolated algorithm startup failed')
                time.sleep(.1)
        if not managed:
            for role,port_number,child in (('parsing',parsing_port,parsing_process),('connector',connector_port,connector_process)):
                while True:
                    try:
                        with urllib.request.urlopen(f'http://127.0.0.1:{port_number}/health',timeout=1):break
                    except OSError:
                        if child.poll() is not None or time.monotonic()>=deadline:
                            raise RuntimeError('Isolated '+role+' startup failed')
                        time.sleep(.1)
        password = values.get('MYSQL_PASSWORD', values.get('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD', ''))
        fixture = dict(field=field, bore=bore, well=well, neighbor_count=neighbor_count, limit_seconds=3.,
                       minimum_reused_blocks=0 if case == 'F51' else 1)
        env.update(MYSQL_PASSWORD=password,
            RDES_INCREMENTAL_TEST_JDBC=f'jdbc:mysql://127.0.0.1:3306/{database}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',
            RDES_INCREMENTAL_TEST_ENGINE=f'http://127.0.0.1:{engine_port}',
            RDES_INCREMENTAL_TEST_PROFILE=str(folder), RDES_INCREMENTAL_TEST_FIXTURE=json.dumps(fixture),
            RDES_INCREMENTAL_TEST_STATION=json.dumps(station), RDES_INCREMENTAL_TEST_EVIDENCE=str(folder / 'result.json'))
        with (folder / 'java.log').open('w') as log:
            result = subprocess.run(['mvn', '-q', '-f', 'ruoyi-java/pom.xml', '-pl', 'ruoyi-admin', '-am',
                'test', '-Dtest=CollisionIncrementalRuntimeTest', '-Dsurefire.failIfNoSpecifiedTests=false'],
                cwd=ROOT, env=env, stdout=log, stderr=log, timeout=240)
        evidence['java_exit_code'] = result.returncode
        if (folder / 'result.json').exists():
            raw = json.loads((folder / 'result.json').read_text())
            full = raw.get('result') or {}
            evidence.update(timing=raw.get('timing'), neighbor_count=raw.get('neighbor_count'),
                incremental=full.get('incremental'), status=full.get('status'),
                minimum_sf=full.get('minimum_sf'), min_distance=full.get('min_distance'),
                failed_pairs=full.get('failed_pairs'), dependent_pending_count=raw.get('dependent_pending_count'),
                datasource=raw.get('datasource'),background_at_live_commit=raw.get('background_at_live_commit'),
                background_scans=raw.get('background_scans'))
        if result.returncode:
            lines=(folder / 'java.log').read_text().splitlines()
            evidence['failure_summary']='\n'.join(line for line in lines
                if 'receive-to-commit exceeded' in line or line.startswith('[ERROR] Tests run:'))[:5000]
            evidence['failure_detail']='\n'.join(lines[-45:])
        if (folder / 'algorithm-profile.json').exists():
            evidence['algorithm_profile'] = json.loads((folder / 'algorithm-profile.json').read_text())
        if not background and not managed:
            with urllib.request.urlopen(f'http://127.0.0.1:{engine_port}/_verify/workers', timeout=90) as response:
                evidence['worker_probe'] = json.load(response)
    except Exception as error:
        evidence['error'] = str(error)
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:process.kill(); process.wait()
        if parsing_process and parsing_process.poll() is None:
            parsing_process.terminate()
            try:parsing_process.wait(timeout=15)
            except subprocess.TimeoutExpired:parsing_process.kill();parsing_process.wait()
        if connector_process and connector_process.poll() is None:
            connector_process.terminate()
            try:connector_process.wait(timeout=15)
            except subprocess.TimeoutExpired:connector_process.kill();connector_process.wait()
        if created:
            with admin.cursor() as q:q.execute('DROP DATABASE `' + database + '`')
        if admin:admin.close()
        source.rollback(); source.close()
        shutil.rmtree(folder)
        evidence.update(database_physically_deleted=created, temporary_files_deleted=True)
        output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, default=str) + '\n')
    return evidence


PAGE = '''<!doctype html><meta charset="utf-8"><title>新测点评价核验</title>
<style>body{font:16px system-ui;max-width:1000px;margin:40px auto}button{padding:12px;margin:6px}pre{white-space:pre-wrap;background:#f5f6f8;padding:16px}</style>
<h1>新测点评价核验</h1><p>realtime-drilling-engineering-system · 独立数据库副本 · 接收至结果提交</p>
<button onclick="run('D')">场景 D · 追加 1 m</button><button onclick="run('E')">场景 E · 追加 1 m</button><button onclick="run('F51')">F51 · 追加 1 m</button>
<p id="status">就绪</p><pre id="result"></pre><script>async function run(c){for(const b of document.querySelectorAll('button'))b.disabled=true;
document.querySelector('#status').textContent='正在准备独立副本并核验：'+c;try{const r=await fetch('/run/'+c,{method:'POST'});const v=await r.json();document.querySelector('#result').textContent=JSON.stringify(v,null,2);document.querySelector('#status').textContent='核验结束：'+c;}catch(e){document.querySelector('#status').textContent=e.message}finally{for(const b of document.querySelectorAll('button'))b.disabled=false}}</script>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--background',action='store_true',help='saturate ordinary collision capacity with two complete scans')
    parser.add_argument('--managed-services',action='store_true',help='use the running local collision service on port 8000')
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if not output.is_relative_to(ROOT):raise ValueError('Output must stay in project')
    output.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers(); self.wfile.write(PAGE.encode())
        def do_POST(self):
            if self.path == '/shutdown':
                self.send_response(200); self.end_headers()
                threading.Thread(target=server.shutdown, daemon=True).start(); return
            case = self.path.removeprefix('/run/')
            if case not in {'D', 'E', 'F51'}:self.send_error(404); return
            with lock:value = execute_case(case, output / (case + '.json'),args.background,args.managed_services)
            self.send_response(200); self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers(); self.wfile.write(json.dumps(value, ensure_ascii=False, default=str).encode())
        def log_message(self, *unused):pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    print(json.dumps({'verification_url': f'http://127.0.0.1:{server.server_port}'}), flush=True)
    server.serve_forever(); server.server_close()


if __name__ == '__main__':main()
