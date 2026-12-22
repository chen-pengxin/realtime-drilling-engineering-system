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


def test_live_measurements_keep_reserved_capacity_during_full_background_scans():
    controller=WorkAdmission({**_DEFAULTS,'collision':2,'liveCollision':2})
    app=FastAPI();app.add_middleware(AlgorithmWorkAdmission,controller=controller)
    entered,release,live_entered,live_release=Event(),Event(),Event(),Event();seen=[];live_seen=[]
    from fastapi import Request
    @app.post('/api/algorithm/anti-collision/network-scan')
    def scan(request:Request):
        if request.headers.get('X-Collision-Priority')=='live':
            live_seen.append(1)
            if len(live_seen)==2:live_entered.set()
            assert live_release.wait(5)
            return {'status':'COMPLETED','input':request.headers['x-case']}
        seen.append(1)
        if len(seen)==2:entered.set()
        assert release.wait(5)
        return {'status':'COMPLETED'}
    with TestClient(app) as client,ThreadPoolExecutor(max_workers=4) as pool:
        background=[pool.submit(client.post,'/api/algorithm/anti-collision/network-scan') for _ in range(2)]
        try:
            assert entered.wait(3)
            assert client.post('/api/algorithm/anti-collision/network-scan').status_code==503
            live=[pool.submit(client.post,'/api/algorithm/anti-collision/network-scan',headers={'X-Collision-Priority':'live','X-Case':case}) for case in ('D','E')]
            assert live_entered.wait(3)
            assert client.post('/api/algorithm/anti-collision/network-scan',headers={'X-Collision-Priority':'live'}).status_code==503
            live_release.set()
            assert [call.result(3).json() for call in live]==[{'status':'COMPLETED','input':case} for case in ('D','E')]
            assert all(not call.done() for call in background)
        finally:live_release.set();release.set()
        assert all(call.result(3).status_code==200 for call in background)
    assert controller.snapshot()['liveCollision']['accepted']==2
    assert all(lane['active']==0 for lane in controller.snapshot().values())


def test_background_checkpoint_resumes_after_live_failure_and_keeps_all_work():
    from app.shared import collision_priority
    controller=WorkAdmission()
    app=FastAPI();app.add_middleware(AlgorithmWorkAdmission,controller=controller)
    entered,release,waiting,finished=Event(),Event(),Event(),Event()
    from fastapi import Request,HTTPException
    @app.post('/api/algorithm/anti-collision/network-scan')
    def scan(request:Request):
        live=collision_priority.is_live()
        if live:
            entered.set();assert release.wait(5)
            raise HTTPException(422,'invalid input')
        waiting.set();collision_priority.checkpoint(live)
        finished.set()
        return {'blocks':list(range(20))}
    with TestClient(app) as client,ThreadPoolExecutor(max_workers=2) as pool:
        live=pool.submit(client.post,'/api/algorithm/anti-collision/network-scan',headers={'X-Collision-Priority':'live'})
        try:
            assert entered.wait(2)
            background=pool.submit(client.post,'/api/algorithm/anti-collision/network-scan')
            assert waiting.wait(2)
            assert not finished.wait(.1)
        finally:release.set()
        assert live.result(3).status_code==422
        assert background.result(3).json()=={'blocks':list(range(20))}
    assert finished.is_set()
    assert all(lane['active']==0 for lane in controller.snapshot().values())


def test_protocol_and_numerical_routes_have_separate_limits():
    assert lane_for('/internal/connectors/read') == 'connector'
    assert lane_for('/api/algorithm/survey/calculate') == 'ingest'
    assert lane_for('/api/algorithm/trajectory-plan/solve') == 'planning'
    assert lane_for('/api/algorithm/source/inspect') == 'parsing'
    assert lane_for('/internal/sources/inspect') == 'parsing'


def test_screening_is_independent_of_fine_scan_capacity():
    assert lane_for('/api/algorithm/anti-collision/screening/describe') == 'screening'
    assert lane_for('/api/algorithm/anti-collision/screening/candidates') == 'screening'


def test_ten_uploads_wait_without_rejection_and_keep_other_work_available():
    import hashlib
    import time
    from fastapi import File, UploadFile
    controller = WorkAdmission({**_DEFAULTS, 'parsing': 2})
    app = FastAPI()
    app.add_middleware(AlgorithmWorkAdmission, controller=controller)
    entered, release = Event(), Event()

    @app.post('/internal/sources/inspect')
    def inspect(file: UploadFile = File(...)):
        entered.set()
        assert release.wait(5)
        return {'name': file.filename, 'sha256': hashlib.sha256(file.file.read()).hexdigest()}

    @app.post('/api/algorithm/realtime/ingest')
    def ingest(payload: dict):
        return payload

    @app.post('/api/algorithm/trajectory-plan/solve')
    def planning():
        return {'status': 'COMPLETED'}

    @app.post('/api/algorithm/anti-collision/network-scan')
    def collision():
        return {'status': 'COMPLETED'}

    @app.post('/api/algorithm/prediction/attitude/infer')
    def prediction():
        return {'status': 'COMPLETED'}

    contents = [bytes([i]) * (1024 + i) for i in range(10)]
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=12) as pool:
        uploads = [pool.submit(client.post, '/internal/sources/inspect', files={
            'file': (f'file-{i}.docx', content)}) for i, content in enumerate(contents)]
        try:
            assert entered.wait(2)
            deadline = time.monotonic() + 3
            while controller.snapshot()['parsing']['waiting'] < 8 and time.monotonic() < deadline:
                time.sleep(.01)
            assert controller.snapshot()['parsing']['waiting'] == 8
            assert client.post('/api/algorithm/realtime/ingest', json={'md': 100}).json() == {'md': 100}
            for path in ['/trajectory-plan/solve', '/anti-collision/network-scan', '/prediction/attitude/infer']:
                assert client.post('/api/algorithm' + path).status_code == 200
        finally:
            release.set()
        for i, future in enumerate(uploads):
            response = future.result(timeout=5)
            assert response.status_code == 200
            assert response.json() == {'name': f'file-{i}.docx', 'sha256': hashlib.sha256(contents[i]).hexdigest()}
    lane = controller.snapshot()['parsing']
    assert lane['accepted'] == 10 and lane['rejected'] == 0
    assert lane['peak'] == 2 and lane['waiting_peak'] == 8
    assert lane['active'] == lane['waiting'] == 0


def test_parsing_queue_is_fifo_bounded_and_cancelled_waiter_does_not_block():
    async def run():
        controller = WorkAdmission({**_DEFAULTS, 'parsing': 1}, parsing_queue_limit=2)
        assert await controller.acquire_parsing() is None
        first = asyncio.create_task(controller.acquire_parsing())
        await asyncio.sleep(.01)
        cancelled = asyncio.create_task(controller.acquire_parsing())
        await asyncio.sleep(.01)
        assert await controller.acquire_parsing() == 'QUEUE_FULL'
        cancelled.cancel()
        try:
            await cancelled
        except asyncio.CancelledError:
            pass
        last = asyncio.create_task(controller.acquire_parsing())
        await asyncio.sleep(.01)
        controller.release('parsing')
        assert await first is None
        assert not last.done()
        controller.release('parsing')
        assert await last is None
        controller.release('parsing')
        assert controller.snapshot()['parsing']['active'] == controller.snapshot()['parsing']['waiting'] == 0
    asyncio.run(run())


def test_parsing_wait_timeout_and_parser_failure_free_slots():
    async def run():
        controller = WorkAdmission({**_DEFAULTS, 'parsing': 1}, parsing_wait_seconds=.03)
        assert await controller.acquire_parsing() is None
        assert await controller.acquire_parsing() == 'QUEUE_WAIT_TIMEOUT'
        assert controller.snapshot()['parsing']['waiting'] == 0
        controller.release('parsing')
        async def failing(scope, receive, send):
            raise ValueError('invalid document')
        middleware = AlgorithmWorkAdmission(failing, controller)
        try:
            await middleware({'type': 'http', 'path': '/internal/sources/inspect'}, None, None)
        except ValueError:
            pass
        assert controller.snapshot()['parsing']['active'] == 0
        assert await controller.acquire_parsing() is None
        controller.release('parsing')
    asyncio.run(run())


def test_waiting_upload_does_not_read_or_parse_body_before_its_turn():
    async def run():
        controller = WorkAdmission({**_DEFAULTS, 'parsing': 1})
        assert await controller.acquire_parsing() is None
        reads = []
        async def receive():
            reads.append(True)
            return {'type': 'http.request', 'body': b'payload'}
        async def app(scope, receive, send):
            assert (await receive())['body'] == b'payload'
        middleware = AlgorithmWorkAdmission(app, controller)
        task = asyncio.create_task(middleware({'type': 'http', 'path': '/internal/sources/inspect'}, receive, None))
        await asyncio.sleep(.05)
        assert reads == [] and not task.done()
        controller.release('parsing')
        await task
        assert reads == [True]
        assert controller.snapshot()['parsing']['active'] == controller.snapshot()['parsing']['waiting'] == 0
    asyncio.run(run())
