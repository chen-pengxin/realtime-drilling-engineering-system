"""Long-lived transports with a durable, acknowledged inbox.

Java supplies the scoped connector key. A poll acknowledges only the sequence
stored after its database transaction; an HTTP retry therefore replays data.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import threading
import time
from urllib.parse import urlparse

_SESSIONS = {}
_LOCK = threading.RLock()
_SESSION_LOCKS = [threading.RLock() for _ in range(64)]

def _session_lock(key):
    return _SESSION_LOCKS[int.from_bytes(hashlib.sha256(str(key).encode()).digest()[:4], "big") % len(_SESSION_LOCKS)]


def _path():
    path = Path(os.getenv('DRILLING_CONNECTOR_INBOX', 'data/connector_inbox.sqlite3'))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


_DB_INIT_LOCK = threading.Lock()
_DB_INITIALIZED = {}


@contextmanager
def _db():
    path = _path().resolve()
    db = sqlite3.connect(path, timeout=15)
    try:
        with _DB_INIT_LOCK:
            stat = path.stat()
            file_identity = (stat.st_dev, stat.st_ino)
            if _DB_INITIALIZED.get(path) != file_identity:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('CREATE TABLE IF NOT EXISTS inbox (seq INTEGER PRIMARY KEY AUTOINCREMENT, stream TEXT NOT NULL, body TEXT NOT NULL)')
                db.execute('CREATE INDEX IF NOT EXISTS inbox_stream ON inbox(stream,seq)')
                db.execute('CREATE TABLE IF NOT EXISTS stream_state (stream TEXT PRIMARY KEY, partial BLOB NOT NULL)')
                db.commit()
                _DB_INITIALIZED[path] = file_identity
        db.execute('PRAGMA synchronous=FULL')
        with db:
            yield db
    finally:
        # sqlite3.Connection.__exit__ commits but does not close the handle.
        db.close()


def _identity(payload):
    import re
    key = str(payload.get('sessionKey') or '')
    if not re.fullmatch(r'[0-9]+:[0-9]+', key):
        raise ValueError('持续连接需要服务端工程范围和连接器编号')
    config = payload.get('config') or {}
    # A new destination or bore must never receive an old connector's inbox.
    fingerprint = hashlib.sha256(json.dumps({k: payload.get(k) for k in ('type', 'endpoint')}, sort_keys=True).encode()
        + json.dumps({k: v for k, v in config.items() if k not in {'pollSeconds', 'timeoutSeconds', 'batchSize'}}, sort_keys=True).encode()).hexdigest()[:24]
    return key + ':' + fingerprint


class Session:
    def __init__(self, payload, identity):
        self.payload = payload
        self.identity = identity
        self.key = payload['sessionKey']
        self.stop = threading.Event()
        self.transport = None
        self.write_lock = threading.Lock()
        self.error = None
        self.connected = False
        self.reconnect_count = 0
        self.ever_connected = False
        self.renew()
        with _db() as db:
            result = db.execute('SELECT partial FROM stream_state WHERE stream=?', (identity,)).fetchone()
            self.partial = bytes(result[0]) if result else b''
        self.thread = threading.Thread(target=self.run, name='connector-' + self.key, daemon=True)
        self.thread.start()

    def renew(self):
        self.expires = time.monotonic() + max(120, 3 * int(self.payload.get('config', {}).get('pollSeconds', 30)))

    def close(self):
        self.stop.set()
        peer = self.transport
        if peer is not None:
            try:
                if isinstance(peer, socket.socket):peer.shutdown(socket.SHUT_RDWR)
                else:peer.cancel_read()
            except (OSError, AttributeError):pass
            try:peer.close()
            except OSError:pass
        self.thread.join(2)

    def decode(self, content):
        config = self.payload.get('config') or {}
        arrived_at = int(time.time() * 1000)
        combined = self.partial + content
        try:
            if config.get('wireFormat', 'WITS0') == 'WITS1':
                from .wits_lis import decode_recovering
                rows, partial = decode_recovering(combined, config)
            elif b'&&' in combined or config.get('wireFormat', 'WITS0') == 'WITS0':
                from .wits_ascii import decode
                rows, text = decode(combined, config)
                partial = text.encode('ascii')
            else:
                from .connector_pull import _mapped_records
                lines = combined.split(b'\n')
                partial = lines.pop()
                text = b'\n'.join(lines)
                rows = _mapped_records(text, 'csv',config) if text.strip() else []
                if lines and config.get('wireFormat')=='CSV':
                    from .survey_io import _resolve_columns
                    import csv
                    try:
                        _resolve_columns(next(csv.reader([lines[0].decode('utf-8-sig')])))
                        partial=lines[0]+b'\n'+partial
                    except (ValueError,StopIteration):pass
        except (UnicodeError, ValueError) as exc:
            # Preserve the receive transaction and isolate a malformed frame
            # as one invalid record. A bad packet must not tear down the
            # long-lived transport or lose valid packets already received.
            rows = [{"_parse_error": f"实时帧解析失败：{exc}", "_raw": combined[-4096:].decode('ascii', errors='replace')}]
            partial = b''
        if len(partial) > 1024 * 1024:
            raise ValueError('接入记录超过1MiB且未完成，需检查协议')
        if self.payload.get('includeArrivalMetadata'):
            rows = [{**row, '_connector_received_at_epoch_ms': arrived_at} for row in rows]
        # Records and trailing bytes form one durable receive transaction.
        with _db() as db:
            db.executemany('INSERT INTO inbox(stream,body) VALUES(?,?)', [(self.identity, json.dumps(row, allow_nan=False)) for row in rows])
            db.execute('INSERT OR REPLACE INTO stream_state VALUES(?,?)', (self.identity, partial))
        self.partial = partial

    def run(self):
        config = self.payload.get('config') or {}
        retry = .2
        while not self.stop.is_set() and time.monotonic() < self.expires:
            try:
                if self.payload['type'] == 'WITS_TCP':
                    uri = urlparse(self.payload['endpoint'])
                    if uri.scheme != 'tcp' or not uri.hostname or not uri.port or uri.username or uri.password:
                        raise ValueError('TCP地址无效')
                    peer = socket.create_connection((uri.hostname, uri.port), timeout=min(4, float(config.get('timeoutSeconds', 5))))
                    peer.settimeout(.5)
                    peer.setsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE,1)
                    # Detect a silently broken TCP path as well as an explicit EOF.
                    for option,value in ((getattr(socket,'TCP_KEEPIDLE',getattr(socket,'TCP_KEEPALIVE',None)),2),(getattr(socket,'TCP_KEEPINTVL',None),1),(getattr(socket,'TCP_KEEPCNT',None),3)):
                        if option is not None:
                            try:peer.setsockopt(socket.IPPROTO_TCP,option,value)
                            except OSError:pass
                else:
                    from .serial_device import valid_device
                    if not valid_device(self.payload['endpoint']):raise ValueError('串口设备路径无效')
                    import serial
                    peer = serial.Serial(self.payload['endpoint'], int(config.get('baudrate', 9600)), timeout=.5)
                self.transport = peer
                self.connected = True
                self.error = None
                if self.ever_connected:
                    self.reconnect_count += 1
                self.ever_connected = True
                retry = .2
                with peer:
                    while not self.stop.is_set() and time.monotonic() < self.expires:
                        with _db() as db:
                            full = db.execute('SELECT COUNT(*) FROM inbox WHERE stream=?', (self.identity,)).fetchone()[0] >= 100000
                        if full:
                            self.stop.wait(.1)
                            continue
                        try:
                            block = peer.recv(65536) if isinstance(peer, socket.socket) else peer.read(max(1, min(65536, peer.in_waiting)))
                        except socket.timeout:continue
                        if not block:
                            if isinstance(peer, socket.socket):break
                            continue
                        self.decode(block)
            except Exception as exc:
                # Network/driver errors may contain credentials; expose only class.
                self.error = type(exc).__name__
            finally:
                self.connected = False
                self.transport = None
            self.stop.wait(retry)
            retry = min(2, retry * 2)


def read_stream(payload):
    identity = _identity(payload)
    # Socket close/join and SQLite startup must not hold the registry lock.
    with _session_lock(payload['sessionKey']):
        with _LOCK:
            session = _SESSIONS.get(payload['sessionKey'])
            for key, old in list(_SESSIONS.items()):
                if not old.thread.is_alive():_SESSIONS.pop(key, None)
        if session and (session.identity != identity or not session.thread.is_alive()):
            session.close()
            session = None
        if session is None:
            session = Session(payload, identity)
            with _LOCK:_SESSIONS[payload['sessionKey']] = session
        session.renew()
    cursor = payload.get('cursor') or {}
    ack = max(0, int(cursor.get('sequence', 0))) if cursor.get('stream') == identity else 0
    previous_reconnect_count = max(0, int(cursor.get('reconnectCount', 0))) if cursor.get('stream') == identity else 0
    limit = int(payload.get('config', {}).get('batchSize', 500))
    if not 1 <= limit <= 2000:raise ValueError('每批条数应为1～2000')
    # Briefly allow a newly opened stream to deliver; future polls are immediate.
    deadline = time.monotonic() + min(1, float(payload.get('config', {}).get('timeoutSeconds', 5)))
    while True:
        with _db() as db:
            db.execute('DELETE FROM inbox WHERE stream=? AND seq<=?', (identity, ack))
            received = db.execute('SELECT seq,body FROM inbox WHERE stream=? AND seq>? ORDER BY seq LIMIT ?', (identity, ack, limit)).fetchall()
        if received or time.monotonic() >= deadline:break
        session.stop.wait(.02)
    if session.error and not received:
        raise ConnectionError('持续接收连接失败（' + session.error + '）')
    current_reconnect_count = session.reconnect_count
    records = [json.loads(body) for _, body in received]
    if not payload.get('includeArrivalMetadata'):
        for row in records:
            row.pop('_connector_received_at_epoch_ms', None)
    return {'records': records,
            'cursor': {'stream': identity, 'sequence': received[-1][0] if received else ack,
                       'reconnectCount': current_reconnect_count},
            'transport': 'CONNECTED' if session.connected else 'RECONNECTING',
            'reconnectCount': max(0, current_reconnect_count - previous_reconnect_count)}


def stop_stream(key):
    with _session_lock(key):
        with _LOCK:
            session = _SESSIONS.pop(key, None)
        if session:
            session.close()
            session.thread.join(timeout=5)
            if session.thread.is_alive():raise TimeoutError('接入线程尚未停止')


def reset_stream(key):
    """Clear acknowledged and pending frames only for an explicitly stopped source."""
    import re
    if not re.fullmatch(r'[0-9]+:[0-9]+', key):raise ValueError('连接器范围无效')
    stop_stream(key)
    with _LOCK, _db() as db:
        db.execute('PRAGMA secure_delete=ON')
        frames=db.execute('DELETE FROM inbox WHERE stream LIKE ?', (key+':%',)).rowcount
        states=db.execute('DELETE FROM stream_state WHERE stream LIKE ?', (key+':%',)).rowcount
    return {'frames_deleted':frames, 'states_deleted':states}


def send_to_stream(payload,content,timeout):
    """Write on the live duplex link without reopening/flushing serial input."""
    if not payload.get('sessionKey'):return False
    with _LOCK:session=_SESSIONS.get(payload['sessionKey'])
    if session is None or session.identity!=_identity(payload) or not session.connected:return False
    with session.write_lock:
        peer=session.transport
        if peer is None:raise ConnectionError('接入连接已断开')
        if isinstance(peer,socket.socket):peer.sendall(content)
        else:
            peer.write_timeout=timeout
            offset=0
            while offset<len(content):
                written=peer.write(content[offset:])
                if not written:raise TimeoutError('串口发送未完成')
                offset+=written
    return True


def close_all():
    with _LOCK:keys = list(_SESSIONS)
    for key in keys:stop_stream(key)
