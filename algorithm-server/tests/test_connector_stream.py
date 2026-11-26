import socket
import threading
import time

from app.adapters.connector_stream import read_stream, stop_stream
from app.adapters.wits_ascii import encode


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
