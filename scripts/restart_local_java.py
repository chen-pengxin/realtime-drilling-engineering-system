"""Restart only this checkout's managed Java service, retaining its environment."""
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import time
from purge_simulated_datasets import connect

ROOT = Path(__file__).resolve().parents[1]
db, inherited, state = connect()
db.close()
import importlib.util
spec = importlib.util.spec_from_file_location('local_services', ROOT / 'deploy/local_services.py')
services = importlib.util.module_from_spec(spec)
spec.loader.exec_module(services)
old = state['java']
assert services.same_process(old)
jar = services.stage_java_jar(ROOT / 'ruoyi-java/ruoyi-admin/target/ruoyi-admin.jar')
command = shlex.split(subprocess.check_output(['ps','-p',str(old['pid']),'-o','command='], text=True))
jar_index = command.index('-jar') + 1
command[jar_index] = str(jar)
env = dict(os.environ)
env.update(inherited)
os.killpg(old['pid'], signal.SIGTERM)
deadline = time.monotonic() + 45
while services.same_process(old) and time.monotonic() < deadline:
    time.sleep(.25)
assert not services.same_process(old), 'Java未正常退出，未强制终止'
log_path = ROOT / '.local-runtime/ae-replacement-java-20261211.log'
with log_path.open('a') as log:
    process = subprocess.Popen(command, cwd=ROOT / 'ruoyi-java', env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
current = services.records()
current['java'] = {'pid': process.pid, 'signature': str(jar), 'startedAt': services.process_start(process.pid), 'url': old['url'], 'log': str(log_path)}
services.STATE.write_text(json.dumps(current, indent=2))
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    assert process.poll() is None, 'Java启动失败，请检查项目日志'
    if services.ready('java', old['url']):
        print('Java ready:', old['url'])
        break
    time.sleep(.5)
else:
    raise RuntimeError('Java启动超时')
