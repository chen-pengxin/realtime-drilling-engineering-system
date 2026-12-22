"""Bounded, disposable scan blocks. Business results are stored separately.

Reads enforce an absolute creation TTL. Writes evict oldest blocks under SQLite's
writer lock; losing a cache row never removes a computed profile from a response.
Three quarters of the disk budget belongs to the database, the remainder to WAL
headroom. Pinned readers cause cache writes to be skipped, not unbounded WAL growth.
"""
from contextlib import closing, contextmanager
from pathlib import Path
import logging
import os
import sqlite3
import threading
import time

from app.shared.runtime_configuration import get as runtime_value

log = logging.getLogger(__name__)
_setup_lock = threading.Lock()
_last_warning = 0.


class _Connection(sqlite3.Connection):
    pending = None
    pending_bytes = 0
    pending_limit = 0


def _flush_pending(db):
    rows=[(key,payload,summary) for (key,summary),payload in db.pending.items()]
    db.pending={};db.pending_bytes=0
    if rows:_write_rows(db,rows)


@contextmanager
def buffered(db,*,max_pending_bytes=0):
    """Commit one computed MD block together, without locking during geometry."""
    if db.pending is not None:
        previous=db.pending.copy();previous_bytes=db.pending_bytes
        try:yield
        except BaseException:
            # A failed well pair must not leave its partial block in a
            # worker's pending cache or discard preceding completed pairs.
            db.pending=previous;db.pending_bytes=previous_bytes
            raise
        # Nested scopes finish one complete MD block. A worker can batch
        # several blocks without retaining more than the limit plus one block.
        if db.pending_limit and db.pending_bytes>=db.pending_limit:_flush_pending(db)
        return
    db.pending = {};db.pending_bytes=0;db.pending_limit=max_pending_bytes
    try:
        yield
        _flush_pending(db)
    finally:
        db.pending = None;db.pending_bytes=0;db.pending_limit=0


def path():
    return Path(os.getenv('DRILLING_SCAN_CACHE', 'data/native_scan_cache.sqlite3'))


def policy():
    return (int(runtime_value('collision.scanCacheMiB')) * 1024 * 1024,
            int(runtime_value('collision.scanCacheHours')) * 3600,
            int(runtime_value('collision.scanCacheCleanupSeconds')))


def _warning(error):
    global _last_warning
    now = time.monotonic()
    if now - _last_warning >= 60:
        _last_warning = now
        log.warning('扫描缓存不可用，按原始输入完成计算：%s', type(error).__name__)


def _open(cache_path):
    db = sqlite3.connect(cache_path, timeout=2, isolation_level=None, factory=_Connection)
    db.execute('PRAGMA busy_timeout=2000')
    try:
        with _setup_lock:
            # Check the file, not a process-local path flag: operators can remove
            # or replace a cache at the same path without restarting a worker.
            if db.execute('PRAGMA user_version').fetchone()[0] < 1:
                db.execute('PRAGMA auto_vacuum=INCREMENTAL')
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('BEGIN IMMEDIATE')
                try:
                    db.execute('CREATE TABLE IF NOT EXISTS scan_block(cache_key TEXT PRIMARY KEY,payload TEXT NOT NULL,created REAL NOT NULL)')
                    db.execute('CREATE TABLE IF NOT EXISTS scan_block_summary(cache_key TEXT PRIMARY KEY,payload TEXT NOT NULL)')
                    db.execute('CREATE INDEX IF NOT EXISTS scan_block_created ON scan_block(created)')
                    db.execute('''CREATE TRIGGER IF NOT EXISTS scan_block_delete_summary AFTER DELETE ON scan_block
                        BEGIN DELETE FROM scan_block_summary WHERE cache_key>=OLD.cache_key||':' AND cache_key<OLD.cache_key||';'; END''')
                    db.execute('''CREATE TABLE IF NOT EXISTS scan_cache_policy(
                        id INTEGER PRIMARY KEY CHECK(id=1), cleaned REAL NOT NULL,
                        capacity INTEGER NOT NULL, retention INTEGER NOT NULL, removed INTEGER NOT NULL)''')
                    db.execute('PRAGMA user_version=1')
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
        # Use SQLite's normal 1000-page checkpoint cadence. Checking every
        # 64 pages forced frequent durable checkpoints despite NORMAL mode;
        # _journal_ready still enforces the shared WAL budget before writes.
        db.execute('PRAGMA wal_autocheckpoint=1000')
        # These blocks are disposable derived data. WAL/NORMAL keeps atomic
        # transactions while avoiding one durable fsync per tiny scan block;
        # a lost block is reconstructed from the original survey on next read.
        db.execute('PRAGMA synchronous=NORMAL')
        db.execute('PRAGMA journal_size_limit=0')
        return db
    except Exception:
        db.close()
        raise


def connect():
    try:
        cache_path = path()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        return _open(cache_path)
    except (sqlite3.Error, OSError) as error:
        _warning(error)
        # A full/unwritable cache must not fail the numerical task. The same
        # schema in a private memory connection preserves the caller contract.
        return _open(':memory:')


def read(db, key, *, summary=False):
    if db.pending is not None and (key, summary) in db.pending:
        return (db.pending[key, summary],)
    try:
        cutoff = time.time() - policy()[1]
        if summary:
            return db.execute('''SELECT s.payload FROM scan_block_summary s JOIN scan_block b
                ON b.cache_key=? WHERE s.cache_key=? AND b.created>?''',
                (key.split(':', 1)[0], key, cutoff)).fetchone()
        return db.execute('SELECT payload FROM scan_block WHERE cache_key=? AND created>?', (key, cutoff)).fetchone()
    except sqlite3.Error as error:
        _warning(error)
        return None


def read_many(db, keys, *, summary=False):
    """Fetch independent immutable blocks with the same absolute TTL policy."""
    keys = list(dict.fromkeys(keys))
    found = {}
    try:
        cutoff = time.time() - policy()[1]
        for start in range(0, len(keys), 900):
            batch = keys[start:start+900]
            marks = ','.join('?' for _ in batch)
            sql = ('''SELECT s.cache_key,s.payload FROM scan_block_summary s JOIN scan_block b
                    ON b.cache_key=substr(s.cache_key,1,instr(s.cache_key,':')-1)
                    WHERE s.cache_key IN ('''+marks+') AND b.created>?') if summary else (
                    'SELECT cache_key,payload FROM scan_block WHERE cache_key IN ('+marks+') AND created>?')
            found.update((key,(payload,)) for key,payload in db.execute(sql,(*batch,cutoff)))
        if db.pending is not None:
            found.update((key,(db.pending[key,summary],)) for key in keys if (key,summary) in db.pending)
    except sqlite3.Error as error:
        _warning(error)
    return found


def _pages(db):
    size = db.execute('PRAGMA page_size').fetchone()[0]
    count = db.execute('PRAGMA page_count').fetchone()[0]
    free = db.execute('PRAGMA freelist_count').fetchone()[0]
    return size, (count - free) * size


def _file_bytes(cache_path):
    def size(suffix):
        try:
            return Path(str(cache_path) + suffix).stat().st_size
        except FileNotFoundError:
            return 0
    return size(''), size('-wal'), size('-shm')


def _checkpoint(db):
    # A pinned reader should not stall a scan for a maintenance checkpoint.
    db.execute('PRAGMA busy_timeout=50')
    try:
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()
    finally:
        db.execute('PRAGMA busy_timeout=2000')


def _journal_ready(db, reserve):
    name = db.execute('PRAGMA database_list').fetchone()[2]
    if not name:
        return True
    if _file_bytes(Path(name))[1] > reserve // 2:
        _checkpoint(db)
    return _file_bytes(Path(name))[1] <= reserve // 2


def _delete_oldest(db):
    # The creation index avoids reading all large payload pages while evicting.
    return db.execute('DELETE FROM scan_block WHERE cache_key IN (SELECT cache_key FROM scan_block ORDER BY created LIMIT 1)').rowcount


def write(db, key, payload, *, summary=False):
    """Best-effort storage; the caller always retains the complete computed data."""
    if db.pending is not None:
        previous=db.pending.get((key,summary))
        if previous is not None:db.pending_bytes-=len(previous.encode('utf-8'))*2+65536
        db.pending[key, summary] = payload
        db.pending_bytes+=len(payload.encode('utf-8'))*2+65536
        return True
    return _write_rows(db, [(key, payload, summary)])


def _write_rows(db, rows):
    capacity, retention, _ = policy()
    database_budget = capacity * 3 // 4
    reserve = capacity - database_budget
    # A very large individual block is returned in full, without disk caching.
    needed = sum(len(payload.encode('utf-8')) * 2 + 65536 for _, payload, _ in rows)
    if needed > reserve // 4:
        if len(rows)>1:
            # Small configured budgets still admit each eligible block as
            # before batching; retain original order for parent summaries.
            return all([_write_rows(db,[row]) for row in rows])
        return False
    try:
        page_size, _ = _pages(db)
        db.execute(f'PRAGMA max_page_count={max(16, database_budget // page_size)}')
        for _ in range(256):
            if not _journal_ready(db, reserve):
                return False
            db.execute('BEGIN IMMEDIATE')
            if len(rows)==1 and rows[0][2] and not db.execute(
                    'SELECT 1 FROM scan_block WHERE cache_key=? AND created>?',
                    (rows[0][0].split(':',1)[0],time.time()-retention)).fetchone():
                db.rollback()
                return False
            _, used = _pages(db)
            expired = db.execute('SELECT cache_key FROM scan_block WHERE created<=? ORDER BY created LIMIT 1',
                                 (time.time() - retention,)).fetchone()
            if expired:
                db.execute('DELETE FROM scan_block WHERE cache_key=?', expired)
            elif used + needed > database_budget * .9:
                if not _delete_oldest(db):
                    db.rollback()
                    return False
            else:
                for key, payload, summary in rows:
                    if summary:
                        if db.execute('SELECT 1 FROM scan_block WHERE cache_key=? AND created>?',
                                (key.split(':', 1)[0], time.time() - retention)).fetchone():
                            db.execute('INSERT OR REPLACE INTO scan_block_summary VALUES(?,?)', (key, payload))
                    else:
                        db.execute('INSERT OR REPLACE INTO scan_block VALUES(?,?,?)', (key, payload, time.time()))
                db.commit()
                return True
            db.commit()
        return False
    except (sqlite3.Error, OSError) as error:
        db.rollback()
        _warning(error)
        return False


def maintain(*, force=False):
    """Only delete cache rows and reclaim pages; never evaluate a trajectory."""
    cache_path = path()
    if not cache_path.exists():
        return
    capacity, retention, interval = policy()
    database_budget = capacity * 3 // 4
    reserve = capacity - database_budget
    try:
        with closing(_open(cache_path)) as db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT cleaned,capacity,retention FROM scan_cache_policy WHERE id=1').fetchone()
            now = time.time()
            if not force and previous and previous[1:] == (capacity, retention) and now - previous[0] < interval:
                db.rollback()
                return
            # Claim this maintenance cycle across worker processes.
            db.execute('INSERT OR REPLACE INTO scan_cache_policy VALUES(1,?,?,?,0)', (now, capacity, retention))
            db.commit()
            removed = 0
            while _journal_ready(db, reserve):
                db.execute('BEGIN IMMEDIATE')
                expired = db.execute('SELECT cache_key FROM scan_block WHERE created<=? ORDER BY created LIMIT 1', (now - retention,)).fetchone()
                _, used = _pages(db)
                if expired:
                    removed += db.execute('DELETE FROM scan_block WHERE cache_key=?', expired).rowcount
                elif used > database_budget * .8:
                    count = _delete_oldest(db)
                    if not count:
                        db.rollback()
                        break
                    removed += count
                else:
                    db.rollback()
                    break
                db.commit()
            # Remove orphaned legacy summaries in bounded commits as well.
            while _journal_ready(db, reserve):
                deleted = db.execute('''DELETE FROM scan_block_summary WHERE cache_key IN(
                    SELECT s.cache_key FROM scan_block_summary s WHERE NOT EXISTS(
                    SELECT 1 FROM scan_block b WHERE b.cache_key=substr(s.cache_key,1,instr(s.cache_key,':')-1)) LIMIT 32)''').rowcount
                if not deleted:
                    break
            if not _journal_ready(db, reserve):
                db.execute('UPDATE scan_cache_policy SET cleaned=0 WHERE id=1')
                return
            _checkpoint(db)
            # Legacy SQLite files have no incremental-vacuum pointer map. One
            # migration compacts live rows; subsequent cycles only reclaim free pages.
            if db.execute('PRAGMA auto_vacuum').fetchone()[0] != 2:
                db.execute('PRAGMA auto_vacuum=INCREMENTAL')
                db.execute('VACUUM')
            else:
                db.execute('PRAGMA incremental_vacuum').fetchall()
            _checkpoint(db)
            size, _ = _pages(db)
            db.execute(f'PRAGMA max_page_count={max(16, database_budget // size)}')
            db.execute('UPDATE scan_cache_policy SET removed=? WHERE id=1', (removed,))
    except (sqlite3.Error, OSError) as error:
        _warning(error)


def status():
    capacity, retention, interval = policy()
    database, journal, shared = _file_bytes(path())
    return dict(capacityMiB=capacity // (1024 * 1024), retentionHours=retention // 3600,
                cleanupSeconds=interval, databaseBytes=database, journalBytes=journal,
                totalBytes=database + journal + shared)
