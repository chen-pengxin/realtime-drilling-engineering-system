"""Exercise live admission, busy pool updates and durable restart semantics."""
import asyncio
import copy
import importlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.shared import runtime_configuration as runtime
from app.shared.concurrency import WorkAdmission, AlgorithmWorkAdmission


@pytest.fixture
def isolated_runtime(monkeypatch, tmp_path):
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(tmp_path / 'scan.sqlite3'))
    monkeypatch.setattr(runtime, '_mirror', tmp_path / 'runtime.json')
    monkeypatch.setattr(runtime, '_values', dict(runtime._values))
    monkeypatch.setattr(runtime, '_desired', dict(runtime._desired))
    monkeypatch.setattr(runtime, '_revision', 0)
    import app.shared.concurrency as concurrency
    controller = WorkAdmission()
    monkeypatch.setattr(concurrency, 'admission', controller)
    yield controller


def test_lowering_limits_preserves_active_requests_and_new_requests_recover(isolated_runtime):
    controller = isolated_runtime
    app = FastAPI()
    app.add_middleware(AlgorithmWorkAdmission, controller=controller)
    entered, finish = Event(), Event()
    active = []

    @app.post('/api/algorithm/anti-collision/network-scan')
    def calculate():
        active.append(1)
        if len(active) == 2:
            entered.set()
        assert finish.wait(5)
        return {'result': 'complete'}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(client.post, '/api/algorithm/anti-collision/network-scan') for _ in range(2)]
        assert entered.wait(3)
        values = {**runtime._values, 'concurrency.collision': 1}
        runtime.apply(1, values)
        assert controller.snapshot()['collision']['active'] == 2
        assert client.post('/api/algorithm/anti-collision/network-scan').status_code == 503
        finish.set()
        assert all(r.result(3).json() == {'result': 'complete'} for r in requests)
        assert controller.snapshot()['collision']['active'] == 0
        assert client.post('/api/algorithm/anti-collision/network-scan').status_code == 200


def test_planning_admission_uses_the_same_capacity_as_numerical_workers(isolated_runtime, monkeypatch):
    controller = isolated_runtime
    planning = importlib.import_module('app.tasks.replanning.execution')
    configured = []
    monkeypatch.setattr(planning, 'configure_planning_workers', lambda jobs, solvers: configured.append(jobs))
    assert 'concurrency.planning' not in runtime.SPECS
    runtime.apply(1, {**runtime._values, 'planning.workers': 3})
    assert configured == [3]
    assert controller.snapshot()['planning']['limit'] == 3
    assert all(controller.acquire('planning') for _ in range(3))
    assert not controller.acquire('planning')
    for _ in range(3):controller.release('planning')


def test_pool_changes_wait_without_overwriting_saved_mirror_or_active_slots(isolated_runtime, monkeypatch):
    controller = isolated_runtime
    planning = importlib.import_module('app.tasks.replanning.execution')
    calls = []
    monkeypatch.setattr(planning, 'configure_planning_workers', lambda jobs, solvers: calls.append((jobs, solvers)))
    assert controller.acquire('planning')
    values = {**runtime._values, 'planning.workers': 3}
    with pytest.raises(RuntimeError, match='空闲'):
        runtime.apply(1, values)
    assert not runtime._mirror.exists()
    assert calls == []
    controller.release('planning')
    runtime.apply(1, values)
    assert calls == [(3, values['planning.raceWorkers'])]
    assert runtime.snapshot()['values']['planning.workers'] == 3
    assert runtime._bootstrap()['planning.workers'] == 3


def test_restart_only_setting_reports_actual_value_until_restart(isolated_runtime):
    old = runtime.get('training.queueEnabled')
    result = runtime.apply(1, {**runtime._values, 'training.queueEnabled': not old})
    assert result['values']['training.queueEnabled'] == old
    assert result['restartKeys'] == ['training.queueEnabled']
    assert runtime._bootstrap()['training.queueEnabled'] is not old


def test_validation_is_atomic_and_rejects_unknown_fractional_nonfinite_or_crossed_limits(isolated_runtime):
    before = copy.deepcopy(runtime.snapshot())
    for key,value in [('planning.workers', 2.5), ('training.maxSeconds', float('nan')), ('parsing.outstanding', 1), ('training.callbackMaxDelaySeconds', 0.1)]:
        with pytest.raises(ValueError):
            runtime.apply(1, {**runtime._values, key: value})
    with pytest.raises(ValueError):
        runtime.apply(1, {**runtime._values, 'hidden': 1})
    assert runtime.snapshot() == before
    assert not runtime._mirror.exists()


def test_pending_fifo_uploads_finish_after_limits_change(isolated_runtime):
    controller = isolated_runtime
    async def exercise():
        assert await controller.acquire_parsing() is None
        assert await controller.acquire_parsing() is None
        queued = asyncio.create_task(controller.acquire_parsing())
        await asyncio.sleep(.03)
        runtime.apply(1, {**runtime._values, 'concurrency.parsing': 1, 'parsing.queueLimit': 1})
        controller.release('parsing')
        await asyncio.sleep(.03)
        assert not queued.done()
        controller.release('parsing')
        assert await asyncio.wait_for(queued, 1) is None
        controller.release('parsing')
    asyncio.run(exercise())
    assert controller.snapshot()['parsing']['active'] == controller.snapshot()['parsing']['waiting'] == 0


def test_resident_numerical_worker_receives_updated_runtime_snapshot(isolated_runtime, monkeypatch):
    planning = importlib.import_module('app.tasks.replanning.execution')
    worker = planning._PersistentWorker()
    try:
        runtime._values['collision.bandWorkers'] = 7
        # Observe the actual private wire frame without replacing the process.
        original = worker._process.stdin
        frames = []
        class RecordingInput:
            def write(self, text):
                import json
                frames.append(json.loads(text))
                return original.write(text)
            def flush(self):
                return original.flush()
        worker._process.stdin = RecordingInput()
        from app.shared.trajectory.min_curvature import minimum_curvature_increment
        point = minimum_curvature_increment(30, 20, 0, 24, 2)[0]
        result = worker.run({'solver': 'SLSQP', 'start_md': 0, 'start_north': 0, 'start_east': 0, 'start_tvd': 0,
            'start_inclination': 20, 'start_azimuth': 0,
            'target': dict(zip(('north', 'east', 'tvd'), point)),
            'native_options': {'trajectory_mode': 'arc', 'n_segments': 1, 'scene_selection': 'MANUAL', 'planning_scene': 'BUILD'}}, 10)
        worker._process.stdin = original
        assert result['status'] == 'SUCCESS'
        assert frames[0]['_runtime_configuration']['collision.bandWorkers'] == 7
    finally:
        worker._stop()
