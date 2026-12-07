"""Bound work before request bodies are parsed; reserve independent I/O capacity."""
import asyncio
from dataclasses import dataclass
import os
from threading import Lock
from starlette.responses import JSONResponse

_DEFAULTS = {'connector': 12, 'ingest': 8, 'collision': 2, 'planning': 2,
             'parsing': 2, 'prediction': 4, 'screening': 4, 'general': 8}


def lane_for(path):
    if path.startswith('/internal/connectors/'):
        return 'connector'
    if path.endswith(('/realtime/ingest', '/survey/calculate')):
        return 'ingest'
    if '/anti-collision/screening/' in path:
        return 'screening'
    if '/anti-collision/' in path or path.endswith('/trajectory-plan/collision-review'):
        return 'collision'
    if path.endswith(('/trajectory-plan/solve', '/trajectory-plan/assess', '/trajectory-plan/deviation-assess')):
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


class WorkAdmission:
    def __init__(self, limits=None):
        configured = limits or {key: int(os.getenv('DRILLING_CONCURRENCY_' + key.upper(), value))
                                for key, value in _DEFAULTS.items()}
        if set(configured) != set(_DEFAULTS) or any(not 1 <= value <= 64 for value in configured.values()):
            raise ValueError('计算服务各类并发数应为1～64')
        self.lanes = {key: Lane(value) for key, value in configured.items()}
        self.lock = Lock()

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

    def release(self, name):
        with self.lock:
            self.lanes[name].active -= 1

    def snapshot(self):
        with self.lock:
            return {key: vars(value).copy() for key, value in self.lanes.items()}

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
        if scope['type'] != 'http' or path == '/health':
            return await self.app(scope, receive, send)
        name = lane_for(path)
        if not self.controller.acquire(name):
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
            response = JSONResponse(status_code=503, content={
                'detail': '当前计算资源已满，请稍后重试', 'code': 'CAPACITY_EXCEEDED',
                'retryable': True, 'resource': name,
            }, headers={'Retry-After': '1'})
            return await response(scope, receive, send)
        try:
            await self.app(scope, receive, send)
        finally:
            self.controller.release(name)
