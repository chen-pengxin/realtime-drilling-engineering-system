import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.adapters.connector_stream import read_stream, stop_stream
from app.adapters.wits_ascii import encode


def test_parallel_wells_isolate_bad_frames_and_acknowledgements(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_CONNECTOR_INBOX', str(tmp_path/'parallel.sqlite'))
    ready = threading.Barrier(3)
    release = threading.Event()
    servers, workers, payloads = [], [], []
    for index in range(2):
        server = socket.socket()
        server.bind(('127.0.0.1', 0));server.listen();server.settimeout(5)
        servers.append(server)
        points = [{'md': index*1000+i, 'inclination': index+2, 'azimuth': index+20} for i in range(20)]
        raw = encode(points, {})
        if index == 0:
            raw = b'&&\r\n0708bad\r\n07132\r\n071520\r\n!!\r\n' + raw
        def feed(server=server, raw=raw):
            peer, _ = server.accept()
            with peer:
                ready.wait(5)
                # Split a WITS item across packets; bad F frames cannot
                # discard the valid G stream or its independent cursor.
                peer.sendall(raw[:17]);peer.sendall(raw[17:]);release.wait(5)
        worker = threading.Thread(target=feed);worker.start();workers.append(worker)
        payloads.append({'type':'WITS_TCP','sessionKey':f'80:{index+1}',
                         'endpoint':f'tcp://127.0.0.1:{server.getsockname()[1]}', 'config':{'batchSize':100}})
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = [pool.submit(read_stream, p) for p in payloads]
            ready.wait(5)
            answers = [future.result(timeout=5) for future in pending]
        assert len(answers[0]['records']) == 21
        assert '_parse_error' in answers[0]['records'][0]
        assert [p['md'] for p in answers[0]['records'][1:]] == list(range(20))
        assert [p['md'] for p in answers[1]['records']] == list(range(1000,1020))
        assert not read_stream(dict(payloads[0],cursor=answers[0]['cursor']))['records']
        assert read_stream(payloads[1])['records'] == answers[1]['records']
    finally:
        release.set()
        for payload in payloads:stop_stream(payload['sessionKey'])
        for server in servers:server.close()
        for worker in workers:worker.join(5)


def test_stream_retains_connection_replays_until_ack_and_survives_restart(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_CONNECTOR_INBOX',str(tmp_path/'inbox.sqlite'))
    raw=encode([{'md':100,'inclination':2,'azimuth':10},{'md':110,'inclination':3,'azimuth':12}],{})
    release=threading.Event();done=threading.Event();accepted=[]
    with socket.socket() as server:
        server.bind(('127.0.0.1',0));server.listen();server.settimeout(3)
        def feed():
            peer,_=server.accept();accepted.append(1)
            with peer:
                peer.sendall(raw[:17]);release.wait(2);peer.sendall(raw[17:]);done.wait(3)
        worker=threading.Thread(target=feed);worker.start()
        payload={'type':'WITS_TCP','sessionKey':'10:20','endpoint':f'tcp://127.0.0.1:{server.getsockname()[1]}','config':{'batchSize':1}}
        try:
            assert read_stream(payload)['records']==[]
            release.set()
            first=read_stream(payload)
            assert first['records'][0]['md']==100
            assert read_stream(payload)['records']==first['records']
            second=read_stream(dict(payload,cursor=first['cursor']))
            assert second['records'][0]['md']==110 and len(accepted)==1
            stop_stream('10:20')
            # Received-but-uncommitted station remains durable across restart.
            replay=read_stream(dict(payload,cursor=first['cursor']))
            assert replay['records']==second['records']
            assert read_stream(dict(payload,cursor=second['cursor']))['records']==[]
        finally:
            done.set();stop_stream('10:20');worker.join(4)


def test_reset_clears_only_selected_source_including_partial_frame(tmp_path, monkeypatch):
    from app.adapters.connector_stream import _db, reset_stream
    monkeypatch.setenv('DRILLING_CONNECTOR_INBOX', str(tmp_path/'reset.sqlite'))
    with _db() as db:
        db.executemany('INSERT INTO inbox(stream,body) VALUES(?,?)', [('71:59:a','{}'),('71:59:b','{}'),('71:590:a','{}'),('72:59:a','{}')])
        db.executemany('INSERT INTO stream_state VALUES(?,?)', [('71:59:a',b'0708'),('71:590:a',b'other')])
    assert reset_stream('71:59') == {'frames_deleted':2,'states_deleted':1}
    with _db() as db:
        assert db.execute('SELECT stream FROM inbox ORDER BY stream').fetchall() == [('71:590:a',),('72:59:a',)]
        assert db.execute('SELECT stream FROM stream_state').fetchall() == [('71:590:a',)]
    import pytest
    with pytest.raises(ValueError):reset_stream('71:%')


def test_tcp_reconnects_and_receives_after_peer_drop_under_ten_seconds(tmp_path,monkeypatch,record_property):
    monkeypatch.setenv('DRILLING_CONNECTOR_INBOX',str(tmp_path/'reconnect.sqlite'))
    state={};ready=threading.Event();release=threading.Event()
    with socket.socket() as server:
        server.bind(('127.0.0.1',0));server.listen();server.settimeout(8)
        def serve():
            first,_=server.accept()
            with first:first.sendall(encode([{'md':100,'inclination':1,'azimuth':2}],{}))
            state['drop']=time.monotonic()
            second,_=server.accept()
            state['reconnected']=time.monotonic()
            with second:
                second.sendall(encode([{'md':110,'inclination':2,'azimuth':3}],{}));ready.set();release.wait(5)
        worker=threading.Thread(target=serve);worker.start()
        payload={'type':'WITS_TCP','sessionKey':'990:1','endpoint':f'tcp://127.0.0.1:{server.getsockname()[1]}','config':{'batchSize':10}}
        try:
            first=read_stream(payload)
            assert ready.wait(8)
            result=read_stream(payload)
            # The peer's send completion precedes the receiver's durable inbox
            # commit. Observe receipt up to the same ten-second deadline.
            while {row['md'] for row in result['records']}!={100,110} and time.monotonic()-state['drop']<9.5:
                time.sleep(.02)
                result=read_stream(payload)
            receipt_seconds=time.monotonic()-state['drop']
            assert state['reconnected']-state['drop']<10
            assert receipt_seconds<10
            record_property('reconnect_seconds',round(state['reconnected']-state['drop'],6))
            record_property('recovered_receipt_seconds',round(receipt_seconds,6))
            record_property('received_mds',str(sorted(row['md'] for row in result['records'])))
            record_property('reconnect_count',result['reconnectCount'])
            assert {row['md'] for row in result['records']}=={100,110}
            assert result['reconnectCount']>=1
        finally:release.set();stop_stream(payload['sessionKey']);worker.join(3)
