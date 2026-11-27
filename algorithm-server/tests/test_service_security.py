import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app.shared.service_security import AlgorithmServiceSecurity


def application():
    app = FastAPI()
    app.add_middleware(AlgorithmServiceSecurity)

    @app.get('/health')
    def health():
        return {'status': 'UP'}

    @app.post('/compute')
    def compute():
        return {'executed': True}

    @app.websocket('/stream')
    async def stream(ws: WebSocket):
        await ws.accept()
        await ws.send_json({'authenticated': True})
        await ws.close()

    return app


@pytest.mark.parametrize('client', [('127.0.0.1', 1234), ('192.0.2.10', 1234)])
def test_configured_token_is_required_even_on_loopback(monkeypatch, client):
    monkeypatch.setenv('DRILLING_SERVICE_TOKEN', 'isolated-test-key')
    with TestClient(application(), client=client) as c:
        assert c.post('/compute').status_code == 403
        assert c.post('/compute', headers={'X-Algorithm-Token': 'wrong'}).status_code == 403
        assert c.post('/compute', headers={'X-Algorithm-Token': 'isolated-test-key'}).json() == {'executed': True}
        assert c.get('/health').status_code == 200


def test_remote_without_a_configured_identity_is_rejected(monkeypatch):
    monkeypatch.delenv('DRILLING_SERVICE_TOKEN', raising=False)
    with TestClient(application(), client=('192.0.2.10', 1234)) as c:
        assert c.post('/compute').status_code == 403
    with TestClient(application(), client=('127.0.0.1', 1234)) as c:
        assert c.post('/compute').status_code == 200


def test_websocket_cannot_bypass_service_identity(monkeypatch):
    monkeypatch.setenv('DRILLING_SERVICE_TOKEN', 'isolated-test-key')
    with TestClient(application()) as c:
        with pytest.raises(WebSocketDisconnect) as error:
            with c.websocket_connect('/stream'):
                pass
        assert error.value.code == 1008
        with c.websocket_connect('/stream', headers={'X-Algorithm-Token': 'isolated-test-key'}) as ws:
            assert ws.receive_json() == {'authenticated': True}
