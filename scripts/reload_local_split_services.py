"""Reload idle managed compute/Java processes, preserving their environment.

The frontend, credentials, storage paths and business inputs are retained.
The database advisory lock prevents automatic dispatch during the transition.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import time
import urllib.request
from purge_simulated_datasets import connect

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('local_services', ROOT / 'deploy/local_services.py')
services = importlib.util.module_from_spec(spec)
spec.loader.exec_module(services)


def environment(row):
    assert services.same_process(row), 'Managed process identity changed'
    raw = subprocess.check_output(['ps', 'eww', '-p', str(row['pid']), '-o', 'command='], text=True)
    values = dict(re.findall(r'(?<!\S)([A-Za-z_][A-Za-z0-9_]*)=(.*?)(?= [A-Za-z_][A-Za-z0-9_]*=|$)', raw, re.S))
    assert values, 'Managed process environment unavailable'
    return {**os.environ, **values}


def stop_row(row):
    if not services.same_process(row):
        raise RuntimeError('Managed process identity changed before shutdown')
    os.killpg(row['pid'], signal.SIGTERM)
    deadline = time.monotonic() + 45
    while services.same_process(row) and time.monotonic() < deadline:
        time.sleep(.2)
    assert not services.same_process(row), 'Service did not stop; no forced kill attempted'


def main():
    db, _, state = connect()
    previous = dict(state)
    env_java = environment(state['java'])
    env_compute = environment(state['algorithm'])
    jar = services.stage_java_jar(ROOT / 'ruoyi-java/ruoyi-admin/target/ruoyi-admin.jar')
    command_java = shlex.split(subprocess.check_output(['ps', '-p', str(state['java']['pid']), '-o', 'command='], text=True))
    command_java[command_java.index('-jar') + 1] = str(jar)
    for role, port in services.ROLE_PORTS.items():
        for env in (env_java, env_compute):
            env['DRILLING_' + role.upper() + '_URL'] = f'http://127.0.0.1:{port}'
        name = 'algorithm' if role == 'collision' else role
        if name not in state:
            assert not services.port_open(port), f'Unmanaged service occupies {port}'
    commands = services.role_commands(env_compute)
    java_url = state['java']['url']
    commands.append(('java', command_java, ROOT / 'ruoyi-java', str(jar), env_java))
    try:
        with db.cursor() as q:
            q.execute("SELECT GET_LOCK('drilling:experiment-cleanup',0) acquired")
            assert q.fetchone()['acquired'] == 1, 'Another maintenance session is active'
            for sql in (
                "SELECT COUNT(*) n FROM drilling_automation_job WHERE status IN ('RUNNING','QUEUED','RETRY')",
                "SELECT COUNT(*) n FROM drilling_task_run WHERE status IN ('RUNNING','QUEUED')",
                'SELECT COUNT(*) n FROM drilling_automation_event WHERE dispatched=0',
                "SELECT COUNT(*) n FROM drilling_realtime_connector WHERE status<>'DISABLED'",
            ):
                q.execute(sql)
                assert q.fetchone()['n'] == 0, 'Services are not idle; retry after active work finishes'
        db.commit()
        for name, row in state.items():
            if name in {'frontend', 'java'}:
                continue
            with urllib.request.urlopen(row['url'] + '/health', timeout=3) as response:
                health = json.load(response)
            assert all(not lane.get('active', 0) and not lane.get('waiting', 0)
                       for lane in health.get('concurrency', {}).values()), 'Compute service is busy'
        # Stop the business dispatcher before its dependencies.
        for name in ('java', *(key for key in state if key not in {'java', 'frontend'})):
            stop_row(state[name])
            state.pop(name)
            services.STATE.write_text(json.dumps(state, indent=2))
        for name, command, cwd, signature, env in commands:
            log_path = services.RUNTIME / (name + '-split.log')
            with log_path.open('a') as log:
                process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            role = 'collision' if name == 'algorithm' else name
            url = java_url if name == 'java' else f'http://127.0.0.1:{services.ROLE_PORTS[role]}'
            state[name] = dict(pid=process.pid, signature=signature, startedAt=services.process_start(process.pid),
                              url=url, log=str(log_path))
            services.STATE.write_text(json.dumps(state, indent=2))
            deadline = time.monotonic() + 90
            while not services.ready(name, url):
                assert process.poll() is None, f'{name} exited; inspect project log'
                assert time.monotonic() < deadline, f'{name} startup timed out; inspect project log'
                time.sleep(.3)
            print(name + ': ' + url, flush=True)
        report = dict(roles=list(services.ROLE_PORTS), frontend_retained=state['frontend']==previous['frontend'],
                      service_urls={name:row['url'] for name,row in state.items()}, business_inputs_modified=False)
        target = ROOT / 'docs/verification/local-split-activation-20261212.json'
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    finally:
        db.close()  # also releases the advisory lock on startup failure


if __name__ == '__main__':
    main()
