from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import inspect_source


def test_office_inspection_does_not_block_the_server_event_loop(monkeypatch):
    started, release = Event(), Event()

    def inspect(*args, **kwargs):
        started.set()
        assert release.wait(5), 'test did not release the parser'
        return b'{"status":"PARSED"}'

    monkeypatch.setattr('app.adapters.source_inspection.inspect_in_worker', inspect)
    app = FastAPI()
    app.post('/inspect')(inspect_source)

    @app.get('/probe')
    async def probe():
        return {'status': 'UP'}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        upload = pool.submit(client.post, '/inspect', files={'file': ('数据.xlsx', b'test')})
        try:
            assert started.wait(2)
            response = pool.submit(client.get, '/probe').result(timeout=1)
            assert response.json() == {'status': 'UP'}
        finally:
            release.set()
        assert upload.result(timeout=3).json() == {'status': 'PARSED'}
