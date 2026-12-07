import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.shared.concurrency import AlgorithmWorkAdmission, WorkAdmission, _DEFAULTS, lane_for


def test_independent_ingest_survives_numerical_saturation_and_retry_recovers():
    controller = WorkAdmission({**_DEFAULTS, 'collision': 2})
    app = FastAPI()
    app.add_middleware(AlgorithmWorkAdmission, controller=controller)
    entered, release = Event(), Event()
    active = []

    @app.post('/api/algorithm/anti-collision/network-scan')
    def scan():
        active.append(1)
        if len(active) == 2:
            entered.set()
        assert release.wait(5)
        return {'status': 'COMPLETED'}

    @app.post('/api/algorithm/realtime/ingest')
    def ingest(payload: dict):
        return payload

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=24) as pool:
        scans = [pool.submit(client.post, '/api/algorithm/anti-collision/network-scan') for _ in range(2)]
        try:
            assert entered.wait(3)
            denied = client.post('/api/algorithm/anti-collision/network-scan', content='invalid JSON')
            assert denied.status_code == 503
            assert denied.headers['retry-after'] == '1'
            assert denied.json()['retryable'] is True
            def incoming_record(i):
                import time
                for _ in range(40):
                    answer=client.post('/api/algorithm/realtime/ingest', json={'well_id': i})
                    if answer.status_code != 503:
                        return answer
                    time.sleep(.005)
                raise AssertionError('ingest did not recover')
            incoming = [pool.submit(incoming_record, i) for i in range(16)]
            assert sorted(f.result(timeout=2).json()['well_id'] for f in incoming) == list(range(16))
        finally:
            release.set()
        assert all(f.result(timeout=3).status_code == 200 for f in scans)
        assert client.post('/api/algorithm/anti-collision/network-scan').status_code == 200
    assert controller.snapshot()['collision']['peak'] == 2
    assert controller.snapshot()['collision']['rejected'] == 1
    assert all(item['active'] == 0 for item in controller.snapshot().values())


def test_disconnection_and_failure_release_capacity_before_next_request():
    controller = WorkAdmission()

    async def failure(scope, receive, send):
        raise asyncio.CancelledError()

    middleware = AlgorithmWorkAdmission(failure, controller)

    async def run():
        try:
            await middleware({'type': 'http', 'path': '/api/algorithm/infer'}, None, None)
        except asyncio.CancelledError:
            pass
    asyncio.run(run())
    assert controller.snapshot()['prediction']['active'] == 0


def test_protocol_and_numerical_routes_have_separate_limits():
    assert lane_for('/internal/connectors/read') == 'connector'
    assert lane_for('/api/algorithm/survey/calculate') == 'ingest'
    assert lane_for('/api/algorithm/trajectory-plan/solve') == 'planning'
    assert lane_for('/api/algorithm/source/inspect') == 'parsing'
    assert lane_for('/internal/sources/inspect') == 'parsing'


def test_screening_is_independent_of_fine_scan_capacity():
    assert lane_for('/api/algorithm/anti-collision/screening/describe') == 'screening'
    assert lane_for('/api/algorithm/anti-collision/screening/candidates') == 'screening'
