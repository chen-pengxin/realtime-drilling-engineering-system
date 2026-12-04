"""Bounded CPU workers for independent source inspections, separate from the ASGI loop."""
import orjson
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from threading import Lock, BoundedSemaphore

_lock = Lock()
_pool = None
_slots = BoundedSemaphore(4)


def _inspect(path, original_name, selection, units):
    from .source_documents import inspect_document
    from app.shared.engineering_units import unit_policy
    with unit_policy(units):
        result = inspect_document(path, original_name=original_name, selection=selection)
    # Return compact bytes across the process boundary; the ASGI process need
    # not rebuild the Office object graph or traverse it again for JSON.
    return orjson.dumps(result)


def inspect_in_worker(path, original_name, selection, units):
    global _pool
    # At most four outstanding jobs; two processes by default limit Office
    # object graphs while permitting true CPU parallelism without the GIL.
    with _slots:
        with _lock:
            if _pool is None:
                workers = max(1, min(4, int(os.environ.get('SOURCE_PARSE_WORKERS', '2'))))
                _pool = ProcessPoolExecutor(max_workers=workers,
                    mp_context=multiprocessing.get_context('spawn'), max_tasks_per_child=20)
            future = _pool.submit(_inspect, path, original_name, selection, units)
        # The caller owns the temporary file until this returns, including on
        # worker failure. Do not time out and unlink a queued worker's input.
        return future.result()


def close_inspection_workers():
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.shutdown(wait=True, cancel_futures=True)
