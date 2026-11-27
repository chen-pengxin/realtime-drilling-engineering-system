"""Authenticate internal HTTP and WebSocket traffic; health remains probeable."""
import os
import secrets
from starlette.responses import JSONResponse


class AlgorithmServiceSecurity:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] not in {'http', 'websocket'} or scope.get('path') == '/health':
            return await self.app(scope, receive, send)
        expected = os.getenv('DRILLING_SERVICE_TOKEN', '')
        headers = dict(scope.get('headers', []))
        supplied = headers.get(b'x-algorithm-token', b'')
        client = scope.get('client')
        allowed = secrets.compare_digest(supplied, expected.encode('utf-8')) if expected else bool(
            client and client[0] in {'127.0.0.1', '::1', 'testclient'})
        if allowed:
            return await self.app(scope, receive, send)
        if scope['type'] == 'websocket':
            return await send({'type': 'websocket.close', 'code': 1008})
        response = JSONResponse({'detail': '计算服务身份校验失败；远程部署须配置内网服务令牌'}, status_code=403)
        await response(scope, receive, send)
