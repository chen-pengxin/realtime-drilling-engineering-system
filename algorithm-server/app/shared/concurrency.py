"""Bound work before request bodies are parsed; reserve independent I/O capacity."""
import asyncio
from collections import deque
from dataclasses import dataclass
from .runtime_configuration import get as runtime_value
import time
from threading import Lock
from starlette.responses import JSONResponse
from . import collision_priority

_DEFAULTS = {'connector': 12, 'ingest': 8, 'collision': 2, 'liveCollision': 2, 'planning': 2,
             'parsing': 2, 'prediction': 4, 'screening': 4, 'general': 8}


def lane_for(path):
    if path.startswith('/internal/connectors/'):
        return 'connector'
    if path.endswith(('/realtime/ingest', '/survey/calculate')):
        return 'ingest'
    if '/anti-collision/screening/' in path:
        return 'screening'
    if path.endswith('/anti-collision/planning/release'):
        return 'general'
    if '/anti-collision/' in path:
        return 'collision'
    if '/trajectory-plan/solve/' in path or path.endswith(('/trajectory-plan/solve', '/trajectory-plan/assess', '/trajectory-plan/deviation-assess', '/trajectory-plan/collision-review', '/trajectory-plan/next-control', '/trajectory-plan/next-control/sample')):
        return 'planning'
    if path.startswith('/internal/sources/') or '/source/' in path or path.endswith(('/survey/import', '/survey/inspect')):
        return 'parsing'
    if path.endswith('/infer') or '/prediction/attitude/' in path:
        return 'prediction'
    return 'general'


@dataclass
class Lane:
    limit: int
    active: int = 0
    peak: int = 0
    accepted: int = 0
    rejected: int = 0
    waiting: int = 0
    waiting_peak: int = 0
    queued: int = 0


class WorkAdmission:
    def __init__(self, limits=None, *, parsing_queue_limit=None, parsing_wait_seconds=None):
        configured = limits or {key: runtime_value('planning.workers' if key == 'planning' else 'concurrency.' + key) for key in _DEFAULTS}
        if set(configured) != set(_DEFAULTS) or any(not 1 <= value <= 64 for value in configured.values()):
            raise ValueError('计算服务各类并发数应为1～64')
        self.lanes = {key: Lane(value) for key, value in configured.items()}
        self.lock = Lock()
        self.parsing_queue_limit = runtime_value('parsing.queueLimit') if parsing_queue_limit is None else parsing_queue_limit
        self.parsing_wait_seconds = runtime_value('parsing.queueWaitSeconds') if parsing_wait_seconds is None else parsing_wait_seconds
        if not 1 <= self.parsing_queue_limit <= 2048 or not 0 < self.parsing_wait_seconds <= 600:
            raise ValueError('文档解析等待队列应为1～2048，等待时间应大于0且不超过600秒')
        self._parsing_waiters = deque()

    def configure(self, values):
        with self.lock:
            for name, lane in self.lanes.items():
                lane.limit = values['planning.workers' if name == 'planning' else 'concurrency.' + name]
            self.parsing_queue_limit = values['parsing.queueLimit']
            self.parsing_wait_seconds = values['parsing.queueWaitSeconds']

    def acquire(self, name):
        with self.lock:
            lane = self.lanes[name]
            if lane.active >= lane.limit:
                lane.rejected += 1
                return False
            lane.active += 1
            lane.accepted += 1
            lane.peak = max(lane.peak, lane.active)
            return True

    async def acquire_parsing(self):
        # Wait before multipart parsing: queued uploads do not retain Office
        # object graphs or consume AnyIO's synchronous endpoint threads.
        ticket = object()
        with self.lock:
            lane = self.lanes['parsing']
            if lane.active < lane.limit and not self._parsing_waiters:
                lane.active += 1
                lane.accepted += 1
                lane.peak = max(lane.peak, lane.active)
                return None
            if lane.waiting >= self.parsing_queue_limit:
                lane.rejected += 1
                return 'QUEUE_FULL'
            self._parsing_waiters.append(ticket)
            lane.waiting += 1
            lane.queued += 1
            lane.waiting_peak = max(lane.waiting_peak, lane.waiting)
        deadline = time.monotonic() + self.parsing_wait_seconds
        try:
            while True:
                with self.lock:
                    if time.monotonic() >= deadline:
                        lane.rejected += 1
                        return 'QUEUE_WAIT_TIMEOUT'
                    if self._parsing_waiters[0] is ticket and lane.active < lane.limit:
                        self._parsing_waiters.popleft()
                        lane.waiting -= 1
                        lane.active += 1
                        lane.accepted += 1
                        lane.peak = max(lane.peak, lane.active)
                        return None
                await asyncio.sleep(.025)
        finally:
            with self.lock:
                if ticket in self._parsing_waiters:
                    self._parsing_waiters.remove(ticket)
                    lane.waiting -= 1

    def release(self, name):
        with self.lock:
            self.lanes[name].active -= 1

    def snapshot(self):
        with self.lock:
            result = {key: vars(value).copy() for key, value in self.lanes.items()}
            result['parsing'].update(queue_limit=self.parsing_queue_limit,
                                     queue_wait_seconds=self.parsing_wait_seconds)
            return result

    @property
    def thread_tokens(self):
        # Streaming responses and probes keep spare worker capacity.
        return sum(lane.limit for lane in self.lanes.values()) + 8


admission = WorkAdmission()


class AlgorithmWorkAdmission:
    def __init__(self, app, controller=None):
        self.app = app
        self.controller = controller or admission

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        if scope['type'] != 'http' or path in {'/health', '/internal/runtime-config'}:
            return await self.app(scope, receive, send)
        name = lane_for(path)
        # This header is supplied by the authenticated business service only
        # for a committed measured input. Reserve capacity before body parsing.
        if path.endswith('/anti-collision/network-scan') and dict(scope.get('headers',[])).get(b'x-collision-priority')==b'live':
            name='liveCollision'
        reason = (await self.controller.acquire_parsing()) if name == 'parsing' else (
            None if self.controller.acquire(name) else 'CAPACITY_FULL')
        if reason is not None:
            # Discard in chunks without JSON parsing or retaining the body.
            # Replying while a large client upload is still writing can close
            # its socket before it receives the structured retry response.
            try:
                async with asyncio.timeout(5):
                    size = 0
                    while True:
                        message = await receive()
                        if message['type'] == 'http.disconnect':
                            return
                        size += len(message.get('body', b''))
                        if not message.get('more_body') or size > 32 * 1024 * 1024:
                            break
            except TimeoutError:
                pass
            message = ('文档解析等待队列已满，请稍后重试' if reason == 'QUEUE_FULL' else
                       '文档解析排队等待超时，请稍后重试' if reason == 'QUEUE_WAIT_TIMEOUT' else
                       '当前计算资源已满，请稍后重试')
            response = JSONResponse(status_code=503, content={
                'detail': message, 'code': 'CAPACITY_EXCEEDED',
                'retryable': True, 'resource': name, 'reason': reason,
            }, headers={'Retry-After': '1'})
            return await response(scope, receive, send)
        priority_token = collision_priority.enter(name == 'liveCollision')
        try:
            await self.app(scope, receive, send)
        finally:
            collision_priority.leave(priority_token, name == 'liveCollision')
            self.controller.release(name)
