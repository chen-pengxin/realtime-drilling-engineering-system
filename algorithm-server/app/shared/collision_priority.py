"""Let background scans yield between complete numerical blocks."""
from contextvars import ContextVar
from threading import Condition
from time import monotonic

_live = ContextVar('live_collision', default=False)
_condition = Condition()
_active = 0


def enter(live):
    global _active
    token = _live.set(live)
    if live:
        with _condition:
            _active += 1
    return token


def leave(token, live):
    global _active
    if live:
        with _condition:
            _active -= 1
            _condition.notify_all()
    _live.reset(token)


def is_live():
    return _live.get()


def checkpoint(live):
    if live:
        return
    # A continuous stream must still let background jobs make progress.
    # Yield at most two seconds per block; never interrupt a native kernel,
    # hold a cache transaction, cancel a job, or omit any scan content.
    deadline = monotonic() + 2.
    with _condition:
        while _active:
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            _condition.wait(remaining)
