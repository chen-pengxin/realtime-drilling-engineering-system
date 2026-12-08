import os
import sys
from concurrent.futures import Future, ProcessPoolExecutor, CancelledError
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import orjson
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters import source_inspection as inspection
from app.main import inspect_source


class StubPool:
    def __init__(self, outcome, *, fail_submit=False):
        self.outcome = outcome
        self.fail_submit = fail_submit
        self.submissions = []
        self.closed = False

    def submit(self, function, *args):
        self.submissions.append(args)
        if self.fail_submit:
            raise self.outcome
        future = Future()
        if isinstance(self.outcome, Exception):
            future.set_exception(self.outcome)
        else:
            future.set_result(self.outcome)
        return future

    def shutdown(self, **kwargs):
        self.closed = True


@pytest.fixture
def isolated_pool(monkeypatch):
    inspection.close_inspection_workers()
    monkeypatch.setattr(inspection, '_pool', None)
    yield
    inspection.close_inspection_workers()


@pytest.mark.parametrize('fail_submit', [False, True])
@pytest.mark.parametrize('error_type', [BrokenProcessPool, CancelledError])
def test_failed_pool_replays_the_same_input_once(monkeypatch, isolated_pool, tmp_path, fail_submit, error_type):
    source = tmp_path / 'source.csv'
    source.write_text('MD,INC,AZI\n0,0,0\n10,1,90\n')
    failed = StubPool(error_type('worker stopped'), fail_submit=fail_submit)
    healthy = StubPool(b'{"status":"PARSED"}')
    monkeypatch.setattr(inspection, '_pool', failed)
    monkeypatch.setattr(inspection, '_create_pool', lambda: healthy)
    args = (str(source), '原始数据.csv', {'well': 'TEST-01'}, {'length': 'm'})
    assert inspection.inspect_in_worker(*args) == b'{"status":"PARSED"}'
    assert source.exists()
    assert failed.submissions == healthy.submissions
    assert failed.submissions[0][:4] == args
    assert failed.submissions[0][4] is None
    assert failed.submissions[0][5]['planning.workers'] >= 1
    assert failed.closed
    assert inspection._pool is healthy


def test_repeated_worker_failure_is_bounded_and_next_request_can_recover(monkeypatch, isolated_pool):
    pools = [StubPool(BrokenProcessPool('first')), StubPool(BrokenProcessPool('second')),
             StubPool(b'{}')]
    created = []

    def create():
        pool = pools[len(created)]
        created.append(pool)
        return pool

    monkeypatch.setattr(inspection, '_create_pool', create)
    with pytest.raises(inspection.InspectionWorkerUnavailable):
        inspection.inspect_in_worker('input.csv', 'input.csv', {}, {})
    assert len(created) == 2
    assert all(pool.closed for pool in created)
    assert inspection._pool is None
    assert inspection.inspect_in_worker('other.csv', 'other.csv', {}, {}) == b'{}'
    assert len(created) == 3


def test_late_failure_from_old_pool_keeps_its_replacement(monkeypatch, isolated_pool):
    old, replacement = StubPool(b''), StubPool(b'{}')
    monkeypatch.setattr(inspection, '_pool', old)
    inspection._discard_broken_pool(old)
    monkeypatch.setattr(inspection, '_pool', replacement)
    inspection._discard_broken_pool(old)
    assert inspection._pool is replacement
    assert not replacement.closed


def test_document_validation_failure_is_not_retried(monkeypatch, isolated_pool):
    pool = StubPool(ValueError('invalid source'))
    monkeypatch.setattr(inspection, '_pool', pool)
    with pytest.raises(ValueError, match='invalid source'):
        inspection.inspect_in_worker('input.csv', 'input.csv', {}, {})
    assert len(pool.submissions) == 1
    assert not pool.closed


def test_real_child_exit_does_not_break_following_inspection(monkeypatch, isolated_pool, tmp_path):
    pool = ProcessPoolExecutor(max_workers=1, mp_context=inspection.multiprocessing.get_context('spawn'))
    monkeypatch.setattr(inspection, '_pool', pool)
    with pytest.raises(BrokenProcessPool):
        pool.submit(os._exit, 17).result(timeout=15)
    path = tmp_path / 'source.csv'
    path.write_text('MD,INC,AZI\n0,0,0\n10,1,90\n')
    parsed = orjson.loads(inspection.inspect_in_worker(str(path), 'source.csv', {}, {}))
    assert parsed['trajectories'][0]['rows'][-1]['md'] == 10
    assert inspection._pool is not pool


def test_unavailable_inspection_returns_503_and_removes_temporary_file(monkeypatch):
    observed = []

    def fail(path, *args):
        observed.append(Path(path))
        assert observed[-1].read_bytes() == b'test'
        raise inspection.InspectionWorkerUnavailable('解析工作进程连续中断')

    monkeypatch.setattr(inspection, 'inspect_in_worker', fail)
    app = FastAPI()
    app.post('/inspect')(inspect_source)
    with TestClient(app) as client:
        response = client.post('/inspect', files={'file': ('数据.xlsx', b'test')})
    assert response.status_code == 503
    assert response.json() == {'detail': '解析工作进程连续中断'}
    assert not observed[0].exists()


@pytest.mark.skipif(sys.platform != 'darwin', reason='macOS native-library launch boundary')
def test_parallel_inspection_after_proj_never_uses_fork(monkeypatch, isolated_pool, tmp_path):
    import _posixsubprocess
    import pyproj
    from app.adapters.source_inspection_process import InspectionProcessPool

    # Match the running service: native coordinate transforms were already used
    # before multiple ASGI threads ask for their first Office parse.
    pyproj.Transformer.from_crs(4326, 32650, always_xy=True).transform(116, 40)

    def unsafe_fork(*args, **kwargs):
        raise AssertionError('Parser launch entered fork_exec')

    monkeypatch.setattr(_posixsubprocess, 'fork_exec', unsafe_fork)
    source = tmp_path / 'source.csv'
    source.write_text('MD,INC,AZI\n0,0,0\n10,1,90\n')
    pool = InspectionProcessPool(max_workers=2)
    try:
        futures = [pool.submit(inspection._inspect, str(source), 'source.csv', {}, {})
                   for _ in range(44)]
        for future in futures:
            parsed = orjson.loads(future.result(timeout=15))
            assert parsed['trajectories'][0]['rows'][-1]['md'] == 10
        # 44 requests cross both resident workers' 20-task recycling limit.
        assert sum(worker.tasks for worker in pool.workers) < 40
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def test_safe_process_protocol_preserves_errors_and_next_request(tmp_path):
    from app.adapters.source_inspection_process import InspectionProcessPool

    source = tmp_path / 'source.csv'
    source.write_text('MD,INC,AZI\n0,0,0\n10,1,90\n')
    pool = InspectionProcessPool(max_workers=1)
    try:
        with pytest.raises(ValueError):
            pool.submit(inspection._inspect, str(tmp_path / 'missing.csv'), 'missing.csv', {}, {}).result(timeout=15)
        assert orjson.loads(pool.submit(inspection._inspect, str(source), 'source.csv', {}, {}).result(timeout=15))['trajectories']
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
