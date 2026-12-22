"""WITSML 2.0 ETP 1.2 Store client, using published Avro schemas.

The client negotiates the store protocol (4) and transfers actual XML data
objects. It is deliberately separate from the 1.4 Store SOAP boundary.
"""
from __future__ import annotations
from app.shared.runtime_configuration import get as runtime_value
MAX_BYTES = runtime_value('connector.maxMessageMiB')*1024*1024

from functools import lru_cache
import io
import json
from pathlib import Path
import re
import time
import uuid

# ETP frames stay below this bound; larger XML objects use protocol 4
# Chunk messages.  The object bound matches the source-document parser.
NAMES={(0,1):'request_session',(0,2):'open_session',(0,5):'close_session',
       (0,8):'ping',(0,9):'pong',(0,1000):'protocol_exception',(0,1001):'acknowledge',
       (4,1):'get_data_objects',(4,4):'get_data_objects_response',(4,2):'put_data_objects',
       (4,9):'put_data_objects_response',(4,8):'chunk'}


@lru_cache(maxsize=20)
def schema(name):
    from fastavro import parse_schema
    raw=json.loads(Path(__file__).with_name('data').joinpath('etp12',name+'.avsc').read_text())
    return parse_schema(raw)


def encode(protocol,kind,body,message_id=1,correlation_id=0,flags=2):
    from fastavro import schemaless_writer
    stream=io.BytesIO()
    schemaless_writer(stream,schema('message_header'),{'protocol':protocol,'messageType':kind,
        'correlationId':correlation_id,'messageId':message_id,'messageFlags':flags})
    schemaless_writer(stream,schema(NAMES[(protocol,kind)]),body)
    return stream.getvalue()


def decode(raw):
    from fastavro import schemaless_reader
    if not isinstance(raw,bytes) or len(raw)>(runtime_value('connector.maxMessageMiB')*1024*1024):raise ValueError('ETP消息必须是有界Avro二进制消息')
    stream=io.BytesIO(raw)
    header=schemaless_reader(stream,schema('message_header'))
    name=NAMES.get((header['protocol'],header['messageType']))
    if not name:raise ValueError('ETP服务返回未协商的消息类型')
    body=schemaless_reader(stream,schema(name))
    if stream.read(1):raise ValueError('ETP消息包含未解码字节')
    return header,body


def resource(uri,name='trajectory'):
    now=time.time_ns()//1000
    return {'uri':uri,'name':name,'lastChanged':now,'storeLastWrite':now,'storeCreated':now,'activeStatus':'Inactive'}


def _uri(payload):
    uri=str((payload.get('config') or {}).get('objectUri') or '')
    if not re.fullmatch(r"eml:///.*witsml20\.Trajectory\((?:uuid=)?[0-9A-Fa-f-]{36}(?:,version='[^']*')?\)",uri):
        raise ValueError('请选择有效的WITSML 2.0轨迹对象URI')
    return uri


class Store:
    def __init__(self,payload):
        self.payload=payload
        self.timeout=min(5,max(1,float((payload.get('config') or {}).get('timeoutSeconds',5))))
        self.message_id=1

    def __enter__(self):
        from websockets.sync.client import connect
        from urllib.parse import urlparse
        uri=urlparse(str(self.payload.get('endpoint') or ''))
        if uri.scheme not in {'ws','wss'} or not uri.hostname or uri.username or uri.password:raise ValueError('ETP地址应为不含凭据的ws://或wss://地址')
        headers={}
        if self.payload.get('credential'):headers['Authorization']=str(self.payload['credential'])
        self.connection=connect(self.payload['endpoint'],subprotocols=['etp12.energistics.org'],additional_headers=headers,
                          open_timeout=self.timeout,close_timeout=1,max_size=(runtime_value('connector.maxMessageMiB')*1024*1024))
        self.peer=self.connection.__enter__()
        try:
            if self.peer.subprotocol!='etp12.energistics.org':raise ValueError('服务端未接受ETP 1.2子协议')
            now=time.time_ns()//1000
            self.peer.send(encode(0,1,{'applicationName':'realtime-drilling-engineering-system','applicationVersion':'1.0',
                'clientInstanceId':uuid.uuid4().bytes,'requestedProtocols':[{'protocol':4,'protocolVersion':{'major':1,'minor':2,'revision':0,'patch':0},'role':'store','protocolCapabilities':{}}],
                'supportedDataObjects':[{'qualifiedType':'witsml20.Trajectory','dataObjectCapabilities':{}}],
                'currentDateTime':now,'earliestRetainedChangeTime':0}))
            _,opened=self.receive(1,0,2)[0]
            if not any(p['protocol']==4 and p['role']=='store' for p in opened['supportedProtocols']):
                raise ValueError('ETP服务端未提供Store协议')
        except BaseException:
            self.connection.__exit__(None,None,None);raise
        return self

    def __exit__(self,*args):
        try:self.peer.send(encode(0,5,{'reason':'Transfer complete'},self.next_id()))
        except Exception:pass
        self.connection.__exit__(*args)

    def next_id(self):
        self.message_id+=2
        return self.message_id

    def receive(self,correlation,protocol,kind):
        replies=[];deadline=time.monotonic()+self.timeout
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('ETP操作未在配置时间内完成')
            header,body=decode(self.peer.recv(timeout=remaining))
            if (header['protocol'],header['messageType'])==(0,8):
                self.peer.send(encode(0,9,{'currentDateTime':time.time_ns()//1000},self.next_id(),header['messageId']))
                continue
            if (header['protocol'],header['messageType'])==(0,1000):raise ValueError('ETP服务器返回协议错误')
            if header['correlationId']!=correlation:raise ValueError('ETP消息关联编号不一致')
            if header['messageFlags']&16:
                self.peer.send(encode(0,1001,{},self.next_id(),header['messageId']))
            if (header['protocol'],header['messageType'])==(0,1001):continue
            if (header['protocol'],header['messageType']) not in {(protocol,kind),(4,8)}:
                raise ValueError('ETP响应类型不一致')
            replies.append((header,body))
            if header['messageFlags']&2:return replies

    def get(self,uri):
        message_id=self.next_id()
        self.peer.send(encode(4,1,{'uris':{'trajectory':uri},'format':'xml'},message_id))
        replies=self.receive(message_id,4,4)
        objects=[];chunks={};final=set()
        for header,body in replies:
            if header['messageType']==8:
                blob=body['blobId'];chunks.setdefault(blob,bytearray()).extend(body['data'])
                if len(chunks[blob])>(runtime_value('connector.maxObjectMiB')*1024*1024):raise ValueError(f"ETP对象超过{runtime_value('connector.maxObjectMiB')}MiB")
                if body['final']:final.add(blob)
            else:objects.extend(body['dataObjects'].values())
        selected=[obj for obj in objects if obj['resource']['uri']==uri]
        if len(selected)!=1:raise ValueError('ETP未返回唯一的所选轨迹对象')
        obj=selected[0]
        if obj['format']!='xml':raise ValueError('ETP未返回XML对象')
        if obj.get('blobId') is not None:
            if obj['blobId'] not in final:raise ValueError('ETP对象分片不完整')
            return bytes(chunks[obj['blobId']])
        return obj['data']

    def put(self,uri,raw):
        from .standard_exchange import validate_xml
        validate_xml(raw)
        import xml.etree.ElementTree as ET
        xml_uid=ET.fromstring(raw).get('uuid')
        if xml_uid not in uri:raise ValueError('ETP对象URI与XML对象UUID不一致')
        if len(raw)>(runtime_value('connector.maxObjectMiB')*1024*1024):raise ValueError(f"ETP对象超过{runtime_value('connector.maxObjectMiB')}MiB")
        message_id=self.next_id()
        if len(raw)<=(runtime_value('connector.maxMessageMiB')*1024*1024):
            self.peer.send(encode(4,2,{'dataObjects':{'trajectory':{'resource':resource(uri),'format':'xml','blobId':None,'data':raw}}},message_id))
        else:
            blob_id=uuid.uuid4().bytes
            # PutDataObjects is multipart. The first frame declares the blob;
            # subsequent protocol-4 Chunk frames carry bounded XML fragments.
            self.peer.send(encode(4,2,{'dataObjects':{'trajectory':{'resource':resource(uri),'format':'xml','blobId':blob_id,'data':b''}}},message_id,0,1))
            # Keep each WebSocket frame below conservative 1MiB server
            # defaults, even when a peer doesn't advertise max frame size.
            chunk_size=(runtime_value('connector.etpChunkKiB')*1024)
            for offset in range(0,len(raw),chunk_size):
                piece=raw[offset:offset+chunk_size]
                final=offset+len(piece)>=len(raw)
                self.peer.send(encode(4,8,{'blobId':blob_id,'data':piece,'final':final},self.next_id(),message_id,2 if final else 1))
        replies=self.receive(message_id,4,9)
        if not any('trajectory' in body.get('success',{}) for _,body in replies):raise ValueError('ETP写入未返回成功对象')


def read_etp(payload):
    uri=_uri(payload)
    with Store(payload) as store:raw=store.get(uri)
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('unsafe XML')
    import xml.etree.ElementTree as ET
    object_uuid=ET.fromstring(raw).get('uuid')
    if not object_uuid or object_uuid not in uri:
        raise ValueError('ETP对象URI与XML对象UUID不一致')
    return raw


def write_etp(payload,raw):
    uri=_uri(payload)
    with Store(payload) as store:store.put(uri,raw)
