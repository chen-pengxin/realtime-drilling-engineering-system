"""Shared test configuration. Every current test module is collected by default."""

from pathlib import Path
import sys
import os
import socket
import subprocess
import time
import urllib.request
import pytest


# Make ``pytest`` work from the repository directory without requiring callers
# to export PYTHONPATH manually.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope='session',autouse=True)
def collision_http_service(tmp_path_factory):
    """Exercise the actual independent collision process for planning tests."""
    folder=tmp_path_factory.mktemp('collision-service')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    address=f'http://127.0.0.1:{port}'
    previous=os.environ.get('DRILLING_COLLISION_URL')
    env={**os.environ,'DRILLING_SERVICE_ROLE':'collision','DRILLING_SERVICE_TOKEN':'',
        'DRILLING_SCAN_CACHE':str(folder/'scan.sqlite3'),'TRAINING_STATE_FILE':'',
        'TRAINING_QUEUE_ENABLED':'false','PREDICTION_STATE_FILE':str(folder/'prediction.json'),
        'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    log=(folder/'service.log').open('w')
    process=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
    try:
        deadline=time.monotonic()+45
        while True:
            try:
                with urllib.request.urlopen(address+'/health',timeout=1) as response:
                    if response.status==200:break
            except OSError:pass
            if process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Test collision service startup failed: '+(folder/'service.log').read_text())
            time.sleep(.05)
        os.environ['DRILLING_COLLISION_URL']=address
        yield address
    finally:
        if previous is None:os.environ.pop('DRILLING_COLLISION_URL',None)
        else:os.environ['DRILLING_COLLISION_URL']=previous
        process.terminate()
        try:process.wait(timeout=8)
        except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()
