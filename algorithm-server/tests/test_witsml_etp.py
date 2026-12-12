import threading
import time
import uuid
import pytest

from websockets.sync.server import serve
from app.adapters.witsml_etp import MAX_BYTES, Store, encode,decode,resource
from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector
from app.adapters.standard_exchange import export_data,validate_xml
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def test_etp_negotiates_and_transfers_schema_valid_f1a_data():
    import csv
    from pathlib import Path
    stations=[{k:float(v) for k,v in row.items()} for row in csv.DictReader((Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv').open())]
    uid=str(uuid.uuid4());uri='eml:///witsml20.Trajectory('+uid+')'
    raw,_,_=export_data(compute_minimum_curvature(stations),'witsml20',metadata={'trajectory_uuid':uid})
    operations=[];errors=[];transferred=[];wrong_object=False
    def handle(peer):
        try:
            header,body=decode(peer.recv(timeout=3));assert (header['protocol'],header['messageType'])==(0,1)
            assert body['supportedFormats']==['xml'] and peer.subprotocol=='etp12.energistics.org'
            peer.send(encode(0,2,{'applicationName':'ETP simulator','applicationVersion':'1.0',
                'serverInstanceId':uuid.uuid4().bytes,'sessionId':uuid.uuid4().bytes,
                'supportedProtocols':[{'protocol':4,'protocolVersion':{'major':1,'minor':2,'revision':0,'patch':0},'role':'store','protocolCapabilities':{}}],
                'supportedDataObjects':[{'qualifiedType':'witsml20.Trajectory','dataObjectCapabilities':{}}],
                'currentDateTime':time.time_ns()//1000,'earliestRetainedChangeTime':0},2,header['messageId']))
            # Schema validation before sending can take longer than 3 seconds
            # on a cold schema cache; this test checks protocol transfer.
            header,body=decode(peer.recv(timeout=30));operations.append(header['messageType'])
            if header['messageType']==1:
                assert body['uris']['trajectory']==uri
                # Exercise chunked objects as well as core session negotiation.
                blob=uuid.uuid4().bytes
                peer.send(encode(4,4,{'dataObjects':{'trajectory':{'resource':resource(uri),'format':'xml','blobId':blob,'data':b''}}},4,header['messageId'],1))
                document=raw.replace(uid.encode(),str(uuid.uuid4()).encode()) if wrong_object else raw
                peer.send(encode(4,8,{'blobId':blob,'data':document,'final':True},6,header['messageId']))
            else:
                obj=body['dataObjects']['trajectory']
                assert obj['resource']['uri']==uri
                received=obj['data']
                if obj['blobId'] is not None:
                    pieces=[]
                    while True:
                        chunk_header,chunk=decode(peer.recv(timeout=5))
                        assert chunk_header['messageType']==8 and chunk_header['correlationId']==header['messageId']
                        pieces.append(chunk['data'])
                        if chunk['final']:break
                    received=b''.join(pieces)
                # Keep the test peer's wire response inside the client's
                # operation deadline. Full schema validation is checked below
                # after the exchange, including the reassembled chunked object.
                transferred.append(received)
                peer.send(encode(4,9,{'success':{'trajectory':{'createdContainedObjectUris':[],'deletedContainedObjectUris':[]}}},4,header['messageId']))
            header,_=decode(peer.recv(timeout=3));assert header['messageType']==5
        except BaseException as exc:errors.append(exc)
    with serve(handle,'127.0.0.1',0,subprotocols=['etp12.energistics.org']) as server:
        worker=threading.Thread(target=server.serve_forever);worker.start()
        payload={'type':'WITSML_2_0','endpoint':f'ws://127.0.0.1:{server.socket.getsockname()[1]}/etp','config':{'witsmlProtocol':'ETP12','objectUri':uri,'timeoutSeconds':8,'trajectoryUid':'retained-soap-uid'}}
        try:
            assert len(read_connector(payload)['records'])==103
            assert write_connector(dict(payload,stations=stations))['count']==103
            # A large object must use ETP Chunk frames instead of exceeding
            # the per-message Avro limit.
            large_raw=raw + b' ' * (MAX_BYTES + 1024 - len(raw))
            with Store(payload) as store:
                store.put(uri,large_raw)
            wrong_object=True
            with pytest.raises(ValueError,match='URI与XML对象UUID不一致'):
                read_connector(payload)
        finally:server.shutdown();worker.join(2)
    assert not errors,errors
    assert operations==[1,2,2,1]
    assert len(transferred)==2
    from app.adapters.witsml_pds import stations_from_witsml
    written=stations_from_witsml(transferred[0])
    assert len(written)==len(stations)
    for actual,expected in zip(written,stations):
        for key in ('md','inclination','azimuth','tvd','north','east'):
            assert actual[key]==pytest.approx(expected[key],abs=1e-6)
    assert transferred[1]==large_raw
    assert all(validate_xml(document)['valid'] for document in transferred)
