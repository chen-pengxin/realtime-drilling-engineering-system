"""Visible, read-only replay through independent planning/collision processes.

This tool never submits a Java business task or writes to the business DB.
Temporary numerical caches are removed when the verification server exits.
"""
import argparse
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'algorithm-server'), str(Path(__file__).parent)]
from benchmark_collision_policy import load_candidate
from app.schemas import PlanningInput
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def request(url, token, payload=None, timeout=5):
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type': 'application/json', 'X-Algorithm-Token': token})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def load_payload(plan_id):
    inp, previous, surveys = load_candidate(plan_id)
    payload = {k: v for k, v in inp.items() if k in PlanningInput.model_fields}
    payload['random_seed'] = previous['random_seed']
    versions = payload['input_versions']
    payload['history'] = dict(canonical_coordinates=True,
        stations=[s.to_dict() for s in surveys[0] if s.md <= payload['start_md'] + 1e-8],
        uncertainty=versions[0].get('uncertainty'))
    payload['obstacles'] = [dict(canonical_coordinates=True, stations=[s.to_dict() for s in rows],
        well_id=version.get('well_id'), survey_version_id=version['survey_version_id'],
        uncertainty=version.get('uncertainty')) for rows, version in zip(surveys[1:], versions[1:])]
    PlanningInput.model_validate(payload)
    return payload


def small_payload():
    history = compute_minimum_curvature([(0, 20, 0), (10, 20, 0)])
    neighbor = compute_minimum_curvature([(0, 20, 0), (100, 20, 0)], origin=(0, 100, 0))
    delta = compute_minimum_curvature([(0, 20, 0), (60, 20, 0)])[-1]
    start = history[-1]
    return dict(start_md=float(start.md), start_north=float(start.north), start_east=0,
        start_tvd=float(start.tvd), start_inclination=20, start_azimuth=0,
        target=dict(north=float(start.north + delta.north), east=0, tvd=float(start.tvd + delta.tvd)),
        solver='SLSQP', max_iterations=1, random_seed=42, execution_timeout_seconds=30,
        history={'canonical_coordinates': True, 'stations': [s.to_dict() for s in history]},
        obstacles=[{'canonical_coordinates': True, 'stations': [s.to_dict() for s in neighbor]}],
        native_options={'trajectory_mode': 'straight-arc', 'n_segments': 2, 'design_adjustment': True})


def verify_managed_roles(token):
    """Read-only configuration and synthetic, non-persistent inference."""
    rows=[]
    for role,port_number in (('collision',8000),('parsing',8001),('connector',8002),('prediction',8003),('planning',8004),('training',8005)):
        base=f'http://127.0.0.1:{port_number}'
        health=request(base+'/health',token)
        config=request(base+'/internal/runtime-config',token)
        assert health['role']==role
        assert config['values']['concurrency.liveCollision']==2
        assert 'concurrency.planning' not in config['values']
        rows.append(dict(role=role,status=health['status'],revision=config['revision'],live_capacity=config['values']['concurrency.liveCollision']))
    survey={'stations':[{'md':i*30,'inclination':10+i*.2,'azimuth':45+i*.1} for i in range(25)],'origin_north':1000,'origin_east':2000}
    calculated=request('http://127.0.0.1:8001/api/algorithm/survey/calculate',token,survey)['stations']
    assert len(calculated)==25
    predicted=request('http://127.0.0.1:8003/api/algorithm/prediction/attitude/infer',token,
        dict(stations=calculated,sensor_offset_m=10,prediction_step=9,auto_incremental_training=False),timeout=30)
    assert [p['md'] for p in predicted['predicted_stations']]==[730,739,758]
    tasks=request('http://127.0.0.1:8005/api/algorithm/train/tasks',token)
    assert isinstance(tasks['tasks'],list)
    return dict(status='PASSED',services=rows,calculated_stations=len(calculated),prediction_source=predicted['source'],
        predicted_mds=[p['md'] for p in predicted['predicted_stations']],training_tasks_read=True,business_data_written=False)


def summarize(result):
    meta = result.get('solver_metadata') or {}
    initialization = meta.get('initialization') or {}
    collision = result.get('collision_evaluation') or {}
    return {**{k: result.get(k) for k in ('status', 'stop_reason', 'feasible_solution', 'solver_converged',
        'verification_complete', 'iterations', 'time_limit_reached', 'iteration_limit_reached',
        'target_error', 'terminal_error', 'target_position_audit', 'total_length', 'constraint_violations', 'execution', 'timing')},
        'trajectory_rows': len(result.get('trajectory') or []), 'segments': len(result.get('segments') or []),
        'constraint_audit': {k:v for k,v in (meta.get('constraint_audit') or {}).items()
            if k not in ('separation_details','centerline_details')}, 'actual_solver': meta.get('actual_solver'),
        'effective_maxiter': (meta.get('configuration') or {}).get('solver', {}).get('maxiter'),
        'initialization': {k: initialization.get(k) for k in ('status', 'elapsed_seconds',
            'closure_search_seconds', 'physical_initialization_seconds', 'geometry_samples_tested',
            'geometry_feasible_candidates', 'effective_strategy', 'closure_fallback_reason')},
        'collision': {k: collision.get(k) for k in ('status', 'minimum_sf', 'min_distance',
            'neighbor_count', 'scanned_pair_count', 'failed_pairs')},
        'report': compact_solver_report(meta.get('report'))}


def compact_solver_report(report):
    if not report:
        return report
    keys = ('algorithm', 'status', 'selected_candidate', 'selected_candidate_solver_success',
            'selected_candidate_termination', 'solver_success', 'solver_converged', 'global_optimum_proven')
    run_keys = ('run', 'solver_success', 'solver_converged', 'message', 'interrupted',
                'iterations', 'objective_calls', 'elapsed_seconds', 'candidate_length_m')
    return {**{key: report[key] for key in keys if key in report},
            'runs': [{key: run[key] for key in run_keys if key in run} for run in report.get('runs', [])]}


# Instrument only the disposable collision process. No production routes or
# scientific calculations change; nested durations are explicitly inclusive.
PROFILE_BOOTSTRAP = '''
from collections import defaultdict
from functools import wraps
import json,os,threading,time
from app.tasks.anticollision import evaluation,collision_policy,continuous_distance,scan_cache
from app.tasks.anticollision import planning_api
import uvicorn
stats=defaultdict(list); lock=threading.Lock(); active=False
def timed(module,name):
    original=getattr(module,name)
    @wraps(original)
    def call(*args,**kwargs):
        started=time.perf_counter()
        try:return original(*args,**kwargs)
        finally:
            if active:
                with lock:stats[module.__name__.rsplit('.',1)[-1]+'.'+name].append(time.perf_counter()-started)
    setattr(module,name,call)
for module,names in ((evaluation,('_prepare','scan_pair','_block')),
                     (collision_policy,('scan_policy',)),
                     (continuous_distance,('centerline_minimum_distance',)),
                     (scan_cache,('connect','read','write'))):
    for name in names:timed(module,name)
original=planning_api.scan_network
def network(*args,**kwargs):
    global active
    with lock:stats.clear()
    active=True; started=time.perf_counter()
    try:return original(*args,**kwargs)
    finally:
        active=False
        value={'network_seconds':time.perf_counter()-started,'durations_are_inclusive':True,
               'functions':{key:{'calls':len(values),'total_seconds':sum(values),
                                 'minimum_seconds':min(values),'maximum_seconds':max(values)}
                            for key,values in sorted(stats.items())}}
        with open(os.environ['VERIFY_PROFILE_FILE'],'w') as out:json.dump(value,out)
planning_api.scan_network=network
from app.main import app
import app.main as application
application.scan_network=network
@app.middleware('http')
async def profile_http(request,call_next):
    started=time.perf_counter()
    response=await call_next(request)
    if '/planning/' in request.url.path or request.url.path.endswith('/network-scan'):
        row=dict(route=request.url.path.rsplit('/',1)[-1],seconds=time.perf_counter()-started)
        with lock:
            with open(os.environ['VERIFY_PROFILE_FILE']+'.http.jsonl','a') as out:
                out.write(json.dumps(row)+chr(10))
    return response
uvicorn.run(app,host='127.0.0.1',port=int(os.environ['VERIFY_PORT']))
'''


PAGE = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>再规划服务核验</title>
<style>body{font:16px system-ui;max-width:1100px;margin:32px auto;color:#172b4d}button{padding:12px;margin:6px;cursor:pointer}pre{white-space:pre-wrap;background:#f4f6f8;padding:18px}#status{font-weight:600;margin:20px 0}</style>
<h1>再规划服务核验</h1><p>realtime-drilling-engineering-system · 独立规划与防碰进程 · 只读输入重放</p>
<p>模拟方案 __PLAN_ID__：__NEIGHBORS__ 口邻井，__SOLVER__，最大迭代次数 __ITERATIONS__。测试结果不写入业务数据库。</p>
<button onclick="run('original')">原输入 · 14 秒期限</button><button onclick="run('extended')">同输入 · 60 秒诊断期限</button>
<button onclick="run('small')">独立小场景 · 最大迭代 1</button><div id="status">就绪</div><pre id="result"></pre>
<button onclick="run('roles')">独立服务接口与配置核验</button>
<script>async function run(kind){for(const b of document.querySelectorAll('button'))b.disabled=true;
document.querySelector('#status').textContent='运行中：'+kind;const start=performance.now();
try{const r=await fetch('/run/'+kind,{method:'POST'});const value=await r.json();document.querySelector('#result').textContent=JSON.stringify(value,null,2);document.querySelector('#status').textContent='已返回：'+value.status+'，浏览器等待 '+((performance.now()-start)/1000).toFixed(2)+' 秒';}
catch(e){document.querySelector('#status').textContent='请求失败：'+e.message}finally{for(const b of document.querySelectorAll('button'))b.disabled=false}}</script></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--plan-id', type=int, default=2063)
    parser.add_argument('--profile-review', action='store_true')
    parser.add_argument('--managed-services',action='store_true',help='use the running local planning/collision services')
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT):
        raise ValueError('Output must remain in this project')
    folder = Path(tempfile.mkdtemp(prefix='planning-replay-', dir=ROOT / '.local-runtime'))
    payload = load_payload(args.plan_id)
    token = secrets.token_urlsafe(24)
    if args.managed_services:
        from purge_simulated_datasets import connect
        connection,values,_=connect();connection.close()
        token=values.get('DRILLING_SERVICE_TOKEN','')
        if args.profile_review:raise ValueError('Profiling requires disposable services')
    processes, logs = [], []
    report = dict(project=ROOT.name, plan_id=args.plan_id, revision=subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), database_mode='READ ONLY',
        neighbor_count=len(payload['obstacles']), random_seed=payload['random_seed'], runs=[],
        modified_files=subprocess.check_output(['git', 'diff', '--name-only'], cwd=ROOT, text=True).splitlines(),
        review_profiling=args.profile_review)
    def save():
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    try:
        addresses = {}
        for role in (() if args.managed_services else ('collision', 'planning')):
            selected_port = port()
            address = f'http://127.0.0.1:{selected_port}'
            env = {**os.environ, 'DRILLING_SERVICE_ROLE': role, 'DRILLING_SERVICE_TOKEN': token,
                'DRILLING_COLLISION_URL': addresses.get('collision', address),
                'DRILLING_SCAN_CACHE': str(folder / 'scan.sqlite3'), 'TRAINING_STATE_FILE': '',
                'TRAINING_QUEUE_ENABLED': 'false', 'PREDICTION_STATE_FILE': str(folder / 'prediction.json'),
                'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
            log = (folder / (role + '.log')).open('w'); logs.append(log)
            command = [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host',
                       '127.0.0.1', '--port', str(selected_port)]
            if role == 'collision' and args.profile_review:
                env.update(VERIFY_PROFILE_FILE=str(folder / 'review-profile.json'), VERIFY_PORT=str(selected_port))
                command = [sys.executable, '-c', PROFILE_BOOTSTRAP]
            process = subprocess.Popen(command, cwd=ROOT / 'algorithm-server', env=env,
                stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            processes.append(process)
            deadline = time.monotonic() + 60
            while True:
                try:
                    request(address + '/health', token); break
                except OSError:
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError(role + ' startup failed: ' + (folder / (role + '.log')).read_text()[-4000:])
                    time.sleep(.1)
            addresses[role] = address
        if args.managed_services:
            addresses={'collision':'http://127.0.0.1:8000','planning':'http://127.0.0.1:8004'}
            report['engine']='MANAGED_SPLIT_SERVICES'
            report['collision_url']=addresses['collision']
            report['planning_url']=addresses['planning']
        collision_log=ROOT/'.local-runtime/algorithm-split.log' if args.managed_services else folder/'collision.log'
        planning_paths = request(addresses['planning'] + '/openapi.json', token)['paths']
        collision_paths = request(addresses['collision'] + '/openapi.json', token)['paths']
        report['route_isolation'] = dict(planning_owns_solve='/api/algorithm/trajectory-plan/solve' in planning_paths,
            planning_has_collision='/api/algorithm/anti-collision/planning/evaluate' in planning_paths,
            collision_has_solve='/api/algorithm/trajectory-plan/solve' in collision_paths,
            collision_owns_evaluate='/api/algorithm/anti-collision/planning/evaluate' in collision_paths)
        running = threading.Lock()
        class Handler(BaseHTTPRequestHandler):
            def send_json(self, value, status=200):
                data = json.dumps(value, ensure_ascii=False, default=str).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers(); self.wfile.write(data)
            def do_GET(self):
                if self.path == '/results':return self.send_json(report)
                self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers(); self.wfile.write(PAGE.replace('__PLAN_ID__',str(args.plan_id))
                    .replace('__NEIGHBORS__',str(len(payload['obstacles'])))
                    .replace('__SOLVER__',str(payload['solver']))
                    .replace('__ITERATIONS__',str(payload['max_iterations'])).encode())
            def do_POST(self):
                if self.path == '/shutdown':
                    self.send_json({'stopping': True})
                    threading.Thread(target=server.shutdown, daemon=True).start(); return
                kind = self.path.removeprefix('/run/')
                if kind=='roles':
                    if not args.managed_services:return self.send_json({'error':'managed services required'},400)
                    try:
                        value=verify_managed_roles(token);report['role_smoke']=value;save();return self.send_json(value)
                    except Exception as error:return self.send_json({'status':'FAILED','error':str(error)},500)
                if kind not in {'original', 'extended', 'small'}:return self.send_json({'error': 'unknown case'}, 404)
                if not running.acquire(blocking=False):return self.send_json({'error': 'busy'}, 409)
                try:
                    current = small_payload() if kind == 'small' else deepcopy(payload)
                    if kind == 'extended':
                        current['execution_timeout_seconds'] = 60
                        current['native_options']['realtime_max_wait_seconds'] = 60
                    began = time.perf_counter()
                    line_count = len(collision_log.read_text().splitlines())
                    http_file=folder/'review-profile.json.http.jsonl'
                    http_start=len(http_file.read_text().splitlines()) if http_file.exists() else 0
                    result = request(addresses['planning'] + '/api/algorithm/trajectory-plan/solve', token,
                        current, timeout=current['execution_timeout_seconds'] + 20)
                    value = summarize(result)
                    value.update(case=kind, browser_gateway_seconds=time.perf_counter() - began,
                        requested_max_iterations=current['max_iterations'], requested_timeout_seconds=current['execution_timeout_seconds'])
                    calls = collision_log.read_text().splitlines()[line_count:]
                    value['collision_http_calls'] = {route: sum('POST /api/algorithm/anti-collision/' + route + ' HTTP' in line for line in calls)
                        for route in ('planning/context', 'planning/evaluate', 'planning/rank', 'planning/review', 'planning/release', 'network-scan')}
                    profile = folder / 'review-profile.json'
                    if args.profile_review and value['collision_http_calls']['planning/review'] and profile.exists():
                        value['review_profile'] = json.loads(profile.read_text())
                    if args.profile_review and http_file.exists():
                        measurements=[json.loads(line) for line in http_file.read_text().splitlines()[http_start:]]
                        value['http_profile']={}
                        for route in sorted({row['route'] for row in measurements}):
                            durations=sorted(row['seconds'] for row in measurements if row['route']==route)
                            value['http_profile'][route]=dict(calls=len(durations),total_seconds=sum(durations),
                                minimum_seconds=durations[0],median_seconds=durations[len(durations)//2],maximum_seconds=durations[-1])
                    report['runs'].append(value); save(); self.send_json(value)
                except Exception as error:
                    value = dict(case=kind, status='HTTP_ERROR', error=str(error))
                    report['runs'].append(value); save(); self.send_json(value, 500)
                finally:running.release()
            def log_message(self, *unused):pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        report['temporary_page'] = f'http://127.0.0.1:{server.server_port}'
        save()
        print(json.dumps({'verification_url': report['temporary_page'], 'output': str(output)}, ensure_ascii=False), flush=True)
        server.serve_forever()
        server.server_close()
    finally:
        for process in reversed(processes):
            process.terminate()
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:process.kill(); process.wait()
        for log in logs:log.close()
        shutil.rmtree(folder)
        report['temporary_data_deleted'] = True
        save()


if __name__ == '__main__':main()
