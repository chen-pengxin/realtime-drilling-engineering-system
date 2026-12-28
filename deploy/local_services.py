#!/usr/bin/env python3
"""Start/stop only this checkout's application services.

MYSQL_PASSWORD (or SPRING_DATASOURCE_DRUID_MASTER_PASSWORD) is supplied by the
operator/environment. MySQL itself is managed by the local database service.
"""
import argparse,base64,getpass,hashlib,json,os,re,secrets,shutil,signal,socket,subprocess,sys,time,urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'.local-runtime'
STATE=RUNTIME/'services.json'

ROLE_PORTS={'collision':8000,'parsing':8001,'connector':8002,'prediction':8003,'planning':8004,'training':8005}

def connector_sqlite_roots(env, runtime):
    """Load explicitly authorized local source directories on every start."""
    path=runtime/'connector-sqlite-roots.json'
    if not path.exists():return
    roots=json.loads(path.read_text())
    if not isinstance(roots,list) or any(not isinstance(root,str) or not Path(root).is_absolute() or os.pathsep in root for root in roots):
        raise ValueError('SQLite source roots must be a list of absolute directory paths')
    resolved=[str(Path(root).resolve()) for root in roots]
    if any(root==str(Path(root).anchor) or not Path(root).is_dir() for root in resolved):
        raise ValueError('SQLite source roots must be existing, specific directories')
    existing=[root for root in env.get('DRILLING_SQLITE_EXTRA_ROOTS','').split(os.pathsep) if root]
    env['DRILLING_SQLITE_EXTRA_ROOTS']=os.pathsep.join(dict.fromkeys([*existing,*resolved]))

def role_commands(env,ports=None):
    """Independent local processes using the same authenticated HTTP contracts."""
    ports=ports or ROLE_PORTS
    if len(set(ports.values()))!=len(ports):raise ValueError('Service ports must be distinct')
    rows=[]
    for role,port in ports.items():
        specific=dict(env,DRILLING_SERVICE_ROLE=role,DRILLING_COLLISION_URL=f'http://127.0.0.1:{ports["collision"]}')
        if role!='training':specific.update(TRAINING_STATE_FILE='',TRAINING_QUEUE_ENABLED='false')
        if role!='prediction':specific['PREDICTION_STATE_FILE']=''
        rows.append((('algorithm' if role=='collision' else role),
            [str(ROOT/'algorithm-server/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],
            ROOT/'algorithm-server','uvicorn app.main:app',specific))
    return rows

def stage_java_jar(source):
    """Keep running class loaders independent of Maven's mutable target JAR."""
    digest=hashlib.sha256()
    with source.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    directory=RUNTIME/'java-builds'/digest.hexdigest()
    target=directory/'ruoyi-admin.jar'
    if not target.exists():
        directory.mkdir(parents=True,exist_ok=True)
        temporary=directory/('ruoyi-admin.'+str(os.getpid())+'.tmp')
        try:
            shutil.copyfile(source,temporary)
            temporary.chmod(0o444)
            os.replace(temporary,target)
        finally:
            temporary.unlink(missing_ok=True)
    return target

def connector_credential_key(env, runtime):
    """Return a stable local AES key without printing or committing it."""
    path=runtime/'connector-credential-key'
    configured=env.get('DRILLING_CONNECTOR_CREDENTIAL_KEY')
    if configured is not None:
        configured=configured.strip().lower()
        if not re.fullmatch(r'[0-9a-f]{64}',configured):
            raise RuntimeError('DRILLING_CONNECTOR_CREDENTIAL_KEY must contain 64 hexadecimal characters')
        if path.exists():
            saved=path.read_text().strip().lower()
            if not re.fullmatch(r'[0-9a-f]{64}',saved) or saved!=configured:
                raise RuntimeError('Configured connector credential key differs from the saved local key')
            path.chmod(0o600)
        return configured

    if not path.exists():
        candidate=secrets.token_hex(32)
        try:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd,'w') as stream:stream.write(candidate+'\n')
    path.chmod(0o600)
    key=path.read_text().strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}',key):
        raise RuntimeError('Saved connector credential key is invalid; refusing to replace it')
    env['DRILLING_CONNECTOR_CREDENTIAL_KEY']=key
    return key

def ready(name,url):
    path={'java':'/captcha/captchaImage?type=math','frontend':'/login'}.get(name,'/health')
    try:
        with urllib.request.urlopen(url+path,timeout=3) as response:
            if response.status!=200:return False
            if name not in {'java','frontend'}:return json.load(response).get('status')=='UP'
            if name=='java':return response.headers.get_content_type()=='image/jpeg' and response.read(2)==b'\xff\xd8'
            return True
    except (OSError,ValueError):
        return False

def port_open(port):
    with socket.socket() as s:
        s.settimeout(.4)
        return s.connect_ex(('127.0.0.1',port))==0

def matches(pid,signature):
    r=subprocess.run(['ps','-p',str(pid),'-o','command='],capture_output=True,text=True)
    return r.returncode==0 and signature in r.stdout

def process_start(pid):
    r=subprocess.run(['ps','-p',str(pid),'-o','lstart='],capture_output=True,text=True)
    return r.stdout.strip() if r.returncode==0 else ''

def same_process(row):
    return matches(row['pid'],row['signature']) and (
        not row.get('startedAt') or process_start(row['pid'])==row['startedAt'])

def records():
    try:return json.loads(STATE.read_text())
    except (FileNotFoundError,ValueError):return {}

def stop():
    state=records()
    for name in ('frontend','java',*reversed([key for key in state if key not in {'frontend','java'}])):
        row=state.get(name)
        if not row:continue
        if not same_process(row):
            print(name+': original process already stopped; no unrelated process killed')
            continue
        try:os.killpg(row['pid'],signal.SIGTERM)
        except ProcessLookupError:continue
        deadline=time.monotonic()+45
        while same_process(row) and time.monotonic()<deadline:time.sleep(.2)
        if same_process(row):
            print(name+': did not stop in 45 seconds; inspect PID '+str(row['pid']))
        else:print(name+': stopped')
    remaining={k:v for k,v in state.items() if same_process(v)}
    STATE.write_text(json.dumps(remaining,indent=2))

def supervise(command,cwd,log_path):
    """Keep one application process available and restart it after an exit."""
    while True:
        with Path(log_path).open('a') as log:
            log.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] starting managed service\n')
            log.flush()
            try:
                child=subprocess.Popen(command,cwd=cwd,env=os.environ.copy(),stdin=subprocess.DEVNULL,
                                       stdout=log,stderr=subprocess.STDOUT)
                code=child.wait()
                log.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] service exited with code {code}; restarting in 2 seconds\n')
            except OSError as exc:
                log.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] service start failed: {exc}; retrying in 2 seconds\n')
        time.sleep(2)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['start','stop','restart','status','worker'])
    parser.add_argument('worker_config',nargs='?')
    parser.add_argument('--build',action='store_true',help='rebuild Java and Vue before starting')
    parser.add_argument('--split',action='store_true',help='run six independent calculation service roles')
    parser.add_argument('--seed-test-cases',action='store_true',help='explicitly import local demonstration cases after startup')
    args=parser.parse_args();RUNTIME.mkdir(exist_ok=True)
    if args.action=='worker':
        if not args.worker_config:raise SystemExit('worker config is required')
        config=json.loads(base64.urlsafe_b64decode(args.worker_config.encode()).decode())
        supervise(config['command'],config['cwd'],config['log'])
        return
    if args.action=='status':
        state=records()
        for name in records() or ('algorithm','java','frontend'):
            row=state.get(name);alive=bool(row and same_process(row))
            print(f'{name}: '+('RUNNING '+row['url'] if alive else 'STOPPED'))
        return
    if args.action in ('stop','restart'):stop()
    if args.action=='stop':return
    if any(same_process(v) for v in records().values()):
        raise SystemExit('This checkout already has managed services. Use status or restart.')
    ports={'algorithm':int(os.getenv('ALGORITHM_PORT','8000')),'java':int(os.getenv('JAVA_PORT','8080')),'frontend':int(os.getenv('FRONTEND_PORT','5173'))}
    if args.split:
        ports.update({role:int(os.getenv(role.upper()+'_PORT',str(port))) for role,port in ROLE_PORTS.items() if role!='collision'})
    for name,port in ports.items():
        if port_open(port):raise SystemExit(f'{name} port {port} is occupied. Resolve the existing process or choose another port; it will not be killed automatically.')
    mysql_host=os.getenv('MYSQL_HOST','127.0.0.1');mysql_port=int(os.getenv('MYSQL_PORT','3306'))
    try:
        with socket.create_connection((mysql_host,mysql_port),timeout=3):pass
    except OSError:raise SystemExit('MySQL is unavailable; start the database service first.')
    algorithm=ROOT/'algorithm-server';python=algorithm/'.venv/bin/python'
    if not python.exists():raise SystemExit('Create algorithm-server/.venv and install requirements-dev.txt first; see README.')
    jar=ROOT/'ruoyi-java/ruoyi-admin/target/ruoyi-admin.jar'
    reader=algorithm/'tools/legacy-office-reader/target/legacy-office-reader.jar'
    if args.build or not reader.exists():
        subprocess.run(['mvn','-q','package'],cwd=algorithm/'tools/legacy-office-reader',check=True)
    if args.build:
        subprocess.run(['mvn','-q','-pl','ruoyi-admin','-am','package','-DskipTests=false'],cwd=ROOT/'ruoyi-java',check=True)
        subprocess.run(['npm','run','build:prod'],cwd=ROOT/'ruoyi-vue3',check=True)
    if not jar.exists():raise SystemExit('Java jar missing; run start --build.')
    env=dict(os.environ)
    connector_sqlite_roots(env,RUNTIME)
    password=env.get('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD') or env.get('MYSQL_PASSWORD')
    if not password:
        if not sys.stdin.isatty():raise SystemExit('Set MYSQL_PASSWORD or SPRING_DATASOURCE_DRUID_MASTER_PASSWORD.')
        password=getpass.getpass('MySQL password (not saved): ')
    connector_credential_key(env,RUNTIME)
    database=env.get('MYSQL_DATABASE','ry')
    if not database.replace('_','').isalnum():raise SystemExit('MYSQL_DATABASE must contain letters, digits or underscores.')
    profile=Path(env.get('RUOYI_PROFILE',str(Path.home()/'.ruoyi/uploadPath'))).expanduser().resolve();profile.mkdir(parents=True,exist_ok=True)
    token=env.get('DRILLING_CALLBACK_TOKEN')
    if not token:
        secret=RUNTIME/'callback-token'
        if not secret.exists():
            fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as stream:stream.write(secrets.token_urlsafe(32))
        token=secret.read_text().strip()
    env.update(SPRING_DATASOURCE_DRUID_MASTER_PASSWORD=password,SPRING_DATASOURCE_DRUID_MASTER_USERNAME=env.get('MYSQL_USER','root'),SPRING_DATASOURCE_DRUID_MASTER_URL=f'jdbc:mysql://{mysql_host}:{mysql_port}/{database}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',DRILLING_ALGORITHM_URL=f'http://127.0.0.1:{ports["algorithm"]}',RUOYI_PROFILE=str(profile),TRAIN_DATA_ROOT=str(profile),TRAIN_TEMPLATE_ROOT=str(profile),VITE_APP_PROXY_TARGET=f'http://127.0.0.1:{ports["java"]}')
    env.setdefault('DRILLING_COLLISION_URL',f'http://127.0.0.1:{ports["algorithm"]}')
    if args.split:
        for role in ROLE_PORTS:
            env['DRILLING_'+role.upper()+'_URL']=f'http://127.0.0.1:{ports["algorithm" if role=="collision" else role]}'
    file_sources=RUNTIME/'connector-sources';file_sources.mkdir(parents=True,exist_ok=True)
    env.setdefault('DRILLING_FILE_SOURCE_ROOT',str(file_sources))
    service_token=env.get('DRILLING_SERVICE_TOKEN')
    if not service_token:
        secret=RUNTIME/'service-token'
        if not secret.exists():
            fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as stream:stream.write(secrets.token_urlsafe(32))
        service_token=secret.read_text().strip()
    env['DRILLING_SERVICE_TOKEN']=service_token
    env.update(DRILLING_CALLBACK_TOKEN=token,TASK_CALLBACK_TOKEN=token,TASK_CALLBACK_URL=f'http://127.0.0.1:{ports["java"]}/api/train/task/callback',TRAINING_STATE_FILE=str(RUNTIME/'training-tasks.json'),MODEL_ROOT=str(RUNTIME/'models'),VITE_OPEN_BROWSER='false')
    jar=stage_java_jar(jar)
    calculations=role_commands(env,{role:ports['algorithm' if role=='collision' else role] for role in ROLE_PORTS}) if args.split else [
        ('algorithm',[str(python),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(ports['algorithm'])],algorithm,'uvicorn app.main:app',env)]
    commands=calculations+[('java',['java','-jar',str(jar),'--server.port='+str(ports['java'])],ROOT/'ruoyi-java',str(jar),env),('frontend',['npm','run','dev','--','--host','127.0.0.1','--port',str(ports['frontend']),'--strictPort'],ROOT/'ruoyi-vue3','vite',env)]
    state={}
    try:
        for name,command,cwd,signature,service_env in commands:
            # A managed service must never inherit the caller's terminal input.
            # Vite/Node may install a readline handler when stdin is a TTY; if
            # that TTY disappears after this launcher returns, Node exits with
            # EIO and the frontend looks like it started only briefly.
            log_path=RUNTIME/(name+'.log')
            config=base64.urlsafe_b64encode(json.dumps({'command':command,'cwd':str(cwd),'log':str(log_path)}).encode()).decode()
            worker_signature='local_services.py worker'
            with log_path.open('a') as log:
                p=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'worker',config],cwd=cwd,
                                   env=service_env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                   start_new_session=True)
            signature=worker_signature
            state[name]={'pid':p.pid,'signature':signature,'startedAt':process_start(p.pid),'url':f'http://127.0.0.1:{ports[name]}','log':str(RUNTIME/(name+'.log'))};STATE.write_text(json.dumps(state,indent=2))
            deadline=time.monotonic()+90
            while True:
                if p.poll() is not None:raise RuntimeError(name+' exited. See '+state[name]['log'])
                if port_open(ports[name]) and ready(name,state[name]['url']):break
                if time.monotonic()>deadline:raise RuntimeError(name+' startup timed out. See '+state[name]['log'])
                time.sleep(.5)
            print(name+': '+state[name]['url'],flush=True)
            if name=='java' and args.seed_test_cases:
                seed_env=dict(env,MYSQL_PASSWORD=password,PYTHONPATH=str(algorithm))
                subprocess.run([str(python),str(algorithm/'tools/import_test_cases.py'),'--profile',str(profile)],cwd=algorithm,env=seed_env,check=True)
        print('Open the frontend URL. Logs and process IDs: '+str(RUNTIME))
    except BaseException:
        stop();raise

if __name__=='__main__':main()
