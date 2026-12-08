"""Bounded CPU workers for independent source inspections, separate from the ASGI loop."""
import orjson
import multiprocessing
from app.shared.runtime_configuration import get as runtime_value
import logging
import sys
from concurrent.futures import ProcessPoolExecutor, CancelledError
from concurrent.futures.process import BrokenProcessPool
from threading import Lock, BoundedSemaphore

logger = logging.getLogger(__name__)
_lock = Lock()
_pool = None
_slots = BoundedSemaphore(runtime_value('parsing.outstanding'))


class InspectionWorkerUnavailable(RuntimeError):
    pass


def _create_pool():
    workers = runtime_value('parsing.workers')
    if sys.platform == 'darwin':
        # multiprocessing's "spawn" still calls fork_exec on macOS. The
        # service may already hold threaded PROJ/SQLite state at this point.
        from .source_inspection_process import InspectionProcessPool
        return InspectionProcessPool(max_workers=workers)
    return ProcessPoolExecutor(max_workers=workers,
        mp_context=multiprocessing.get_context('spawn'), max_tasks_per_child=runtime_value('parsing.recycleTasks'))


def _inspect(path, original_name, selection, units, source_unit_evidence=None, runtime_values=None):
    if runtime_values is not None:
        from app.shared.runtime_configuration import adopt_worker_values
        adopt_worker_values(runtime_values)
    from .source_documents import inspect_document
    from app.shared.engineering_units import unit_policy
    with unit_policy(units):
        result = inspect_document(path, original_name=original_name, selection=selection,source_unit_evidence=source_unit_evidence)
    # Return compact bytes across the process boundary; the ASGI process need
    # not rebuild the Office object graph or traverse it again for JSON.
    return orjson.dumps(result)


def inspect_in_worker(path, original_name, selection, units, source_unit_evidence=None):
    global _pool
    # At most four outstanding jobs; two processes by default limit Office
    # object graphs while permitting true CPU parallelism without the GIL.
    with _slots:
        for attempt in range(2):
            pool = None
            try:
                with _lock:
                    if _pool is None:
                        _pool = _create_pool()
                    pool = _pool
                    from app.shared.runtime_configuration import worker_values
                    args=(path, original_name, selection, units, source_unit_evidence, worker_values())
                    future = pool.submit(_inspect, *args)
                # Retain the temporary input throughout recovery. Inspection
                # has no persistence side effects and may safely be replayed.
                return future.result()
            except (BrokenProcessPool, CancelledError) as error:
                _discard_broken_pool(pool)
                logger.warning('Source inspection worker stopped (attempt %s/2)', attempt + 1)
                if attempt:
                    raise InspectionWorkerUnavailable(
                        '解析工作进程连续中断，该文件未完成解析，请稍后重新上传'
                    ) from error


def _discard_broken_pool(pool):
    global _pool
    if pool is None:
        return
    with _lock:
        # Other requests from the same failed generation can arrive after a
        # replacement has started. They must not discard the replacement.
        if _pool is not pool:
            return
        _pool = None
    pool.shutdown(wait=False, cancel_futures=True)


def close_inspection_workers():
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.shutdown(wait=True, cancel_futures=True)


def configure_inspection_workers(outstanding):
    global _slots
    close_inspection_workers()
    _slots = BoundedSemaphore(outstanding)
