import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app.shared import runtime_configuration as runtime
from app.tasks.anticollision import scan_cache as cache


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(tmp_path / 'scan.sqlite3'))
    monkeypatch.setitem(runtime._values, 'collision.scanCacheMiB', 16)
    monkeypatch.setitem(runtime._values, 'collision.scanCacheHours', 1)
    monkeypatch.setitem(runtime._values, 'collision.scanCacheCleanupSeconds', 60)
    with closing(cache.connect()) as db:
        yield db


def test_expired_block_and_summary_are_not_reused_and_reads_do_not_extend_ttl(store, monkeypatch):
    clock = time.time()
    monkeypatch.setattr(cache.time, 'time', lambda: clock)
    key = 'a' * 64
    assert cache.write(store, key, '{"complete":true}')
    assert cache.write(store, key + ':methods', '{}', summary=True)
    clock += 3599
    assert cache.read(store, key)
    assert cache.read(store, key + ':methods', summary=True)
    clock += 2
    assert cache.read(store, key) is None
    assert cache.read(store, key + ':methods', summary=True) is None
    cache.maintain(force=True)
    assert store.execute('SELECT COUNT(*) FROM scan_block').fetchone()[0] == 0
    assert store.execute('SELECT COUNT(*) FROM scan_block_summary').fetchone()[0] == 0


def test_capacity_evicts_oldest_and_summaries_and_physically_reclaims_pages(store):
    plan = store.execute('EXPLAIN QUERY PLAN SELECT cache_key FROM scan_block ORDER BY created LIMIT 1').fetchall()
    assert any('scan_block_created' in row[3] for row in plan)
    raw = json.dumps({'profile': 'x' * 131072})
    first = '0' * 64
    assert cache.write(store, first, raw)
    assert cache.write(store, first + ':methods', '{}', summary=True)
    for index in range(1, 180):
        assert cache.write(store, f'{index:064x}', raw)
    assert cache.read(store, first) is None
    assert cache.read(store, first + ':methods', summary=True) is None
    assert cache.read(store, f'{179:064x}')
    before = cache.status()['databaseBytes']
    cache.maintain(force=True)
    after = cache.status()
    assert after['databaseBytes'] < before
    assert after['totalBytes'] <= 16 * 1024 * 1024
    assert store.execute('PRAGMA max_page_count').fetchone()[0] * 4096 <= 12 * 1024 * 1024
    assert store.execute('PRAGMA integrity_check').fetchone() == ('ok',)


def test_concurrent_writers_share_one_budget_and_leave_valid_cache(store):
    raw = json.dumps({'profile': 'y' * 90000})
    def worker(worker_id):
        with closing(cache.connect()) as db:
            for i in range(60):
                cache.write(db, f'{worker_id * 1000 + i:064x}', raw)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker, range(4)))
    cache.maintain(force=True)
    assert cache.status()['totalBytes'] <= 16 * 1024 * 1024
    assert store.execute('PRAGMA integrity_check').fetchone() == ('ok',)


def test_pinned_reader_stops_cache_writes_before_wal_grows_without_bound(store):
    assert cache.write(store, 'a' * 64, '{}')
    with closing(cache.connect()) as reader:
        reader.execute('BEGIN')
        reader.execute('SELECT * FROM scan_block').fetchall()
        results = [cache.write(store, f'{i:064x}', 'z' * 90000) for i in range(80)]
        assert not all(results)
        assert cache.status()['totalBytes'] <= 16 * 1024 * 1024
        reader.rollback()
    assert cache.write(store, 'b' * 64, '{}')


def test_legacy_cache_migrates_and_lowered_budget_reclaims_existing_file(store, monkeypatch):
    legacy = cache.path().with_name('legacy.sqlite3')
    with sqlite3.connect(legacy) as db:
        db.execute('CREATE TABLE scan_block(cache_key TEXT PRIMARY KEY,payload TEXT NOT NULL,created REAL NOT NULL)')
        db.execute('CREATE TABLE scan_block_summary(cache_key TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        db.executemany('INSERT INTO scan_block VALUES(?,?,?)', [(f'{i:064x}', 'z' * 131072, time.time()) for i in range(160)])
        db.execute('INSERT INTO scan_block_summary VALUES(?,?)', ('f' * 64 + ':old', '{}'))
        assert db.execute('PRAGMA auto_vacuum').fetchone()[0] == 0
    assert legacy.stat().st_size > 16 * 1024 * 1024
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(legacy))
    cache.maintain(force=True)
    assert cache.status()['totalBytes'] <= 16 * 1024 * 1024
    with closing(cache.connect()) as db:
        assert db.execute('PRAGMA auto_vacuum').fetchone()[0] == 2
        assert db.execute('SELECT COUNT(*) FROM scan_block').fetchone()[0] > 0
        assert db.execute('SELECT COUNT(*) FROM scan_block_summary').fetchone()[0] == 0
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)


def test_policy_change_takes_effect_without_waiting_for_old_cleanup_interval(store, monkeypatch):
    key = 'd' * 64
    monkeypatch.setitem(runtime._values, 'collision.scanCacheHours', 168)
    store.execute('INSERT INTO scan_block VALUES(?,?,?)', (key, '{}', time.time() - 7200))
    cache.maintain(force=True)
    assert cache.read(store, key)
    monkeypatch.setitem(runtime._values, 'collision.scanCacheHours', 1)
    cache.maintain()
    assert store.execute('SELECT COUNT(*) FROM scan_block').fetchone()[0] == 0


def test_maintenance_only_removes_cache_and_never_calls_numerical_kernel(store, monkeypatch):
    from app.tasks.anticollision import evaluation
    monkeypatch.setattr(evaluation, 'scan_pair', lambda *a, **k: pytest.fail('maintenance must not scan'))
    monkeypatch.setattr(evaluation, 'calculate_uncertainty', lambda *a, **k: pytest.fail('maintenance must not propagate'))
    store.execute('CREATE TABLE retained_business_result(id INTEGER PRIMARY KEY,payload TEXT)')
    store.execute("INSERT INTO retained_business_result VALUES(1,'original')")
    store.execute("INSERT INTO scan_block VALUES('expired','{}',0)")
    cache.maintain(force=True)
    assert store.execute('SELECT * FROM retained_business_result').fetchall() == [(1, 'original')]
    assert store.execute('SELECT COUNT(*) FROM scan_block').fetchone()[0] == 0


def test_idle_maintenance_does_not_create_cache_and_replaced_file_is_initialized(store, monkeypatch):
    absent = cache.path().with_name('absent.sqlite3')
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(absent))
    cache.maintain()
    assert not absent.exists()
    with closing(cache.connect()) as first:
        assert cache.write(first, 'a' * 64, '{}')
    absent.unlink()
    with closing(cache.connect()) as second:
        assert cache.write(second, 'b' * 64, '{}')
        assert cache.read(second, 'a' * 64) is None


@pytest.mark.parametrize('reason', ['expired', 'capacity', 'write_failure'])
def test_cache_loss_keeps_full_three_method_profiles(store, monkeypatch, reason):
    from app.tasks.anticollision.evaluation import ErrorModelConfig, scan_pair
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    reference = compute_minimum_curvature([(0, 20, 0), (30, 20, 0), (60, 20, 0)])
    neighbor = compute_minimum_curvature([(0, 20, 0), (30, 20, 0), (60, 20, 0)], (0, 10, 0))
    model = ErrorModelConfig(distance_method='all')
    expected = scan_pair(reference, neighbor, 5, model).to_dict()
    if reason == 'expired':
        store.execute('UPDATE scan_block SET created=0')
        cache.maintain(force=True)
    elif reason == 'capacity':
        for index in range(180):
            assert cache.write(store, f'{index:064x}', 'x' * 131072)
    else:
        store.execute('DELETE FROM scan_block')
        monkeypatch.setattr(cache, 'write', lambda *a, **k: False)
    actual = scan_pair(reference, neighbor, 5, model).to_dict()
    for key in ('profile', 'sf', 'min_distance', 'risk_segments', 'scan_methods'):
        assert actual[key] == expected[key]
    assert actual['incremental']['recomputed_blocks'] > 0


def test_unwritable_path_falls_back_to_memory_and_oversized_single_block_is_not_truncated(store, monkeypatch):
    assert not cache.write(store, 'large', 'x' * (2 * 1024 * 1024))
    assert cache.read(store, 'large') is None
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(cache.path().parent))
    with closing(cache.connect()) as fallback:
        assert cache.write(fallback, 'safe', '{"profile":[1,2,3]}')
        assert cache.read(fallback, 'safe')[0] == '{"profile":[1,2,3]}'
