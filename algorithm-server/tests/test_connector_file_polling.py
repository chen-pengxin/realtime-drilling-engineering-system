import io
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from openpyxl import Workbook

from app.adapters.connector_pull import read_connector


def csv_bytes(depths):
    return ('md,inclination,azimuth\n'+''.join(f'{md},5,90\n' for md in depths)).encode()


def workbook(depths):
    book=Workbook();sheet=book.active;sheet.title='测斜数据'
    sheet.append(['md','inclination','azimuth'])
    for md in depths:sheet.append([md,5,90])
    out=io.BytesIO();book.save(out);book.close();return out.getvalue()


@pytest.fixture
def directory(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_FILE_SOURCE_ROOT',str(tmp_path))
    source=tmp_path/'source';source.mkdir();return source


def local_payload(directory, kind='CSV', **config):
    return {'type':kind,'endpoint':str(directory),
            'config':{'fileSourceMode':'DIRECTORY','batchSize':500,**config}}


def resume(payload, answer):
    return read_connector({**payload,'cursor':json.loads(json.dumps(answer['cursor']))})


def depths(answer):
    return [float(row['md']) for row in answer['records']]


def test_csv_appends_without_replay_and_skips_unchanged_parsing(directory, monkeypatch):
    source=directory/'survey.csv';source.write_bytes(csv_bytes([100,101]))
    payload=local_payload(directory);first=read_connector(payload)
    assert depths(first)==[100,101]
    assert not resume(payload,first)['records']
    source.write_bytes(csv_bytes([100,101,102]))
    second=resume(payload,first);assert depths(second)==[102]
    monkeypatch.setattr('app.adapters.connector_pull._mapped_records',lambda *a:pytest.fail('unchanged file reparsed'))
    assert not resume(payload,second)['records']


def test_csv_page_cursor_survives_process_serialization(directory):
    (directory/'survey.csv').write_bytes(csv_bytes(range(100,107)))
    payload=local_payload(directory,batchSize=2);answer=read_connector(payload);got=depths(answer)
    for _ in range(4):answer=resume(payload,answer);got+=depths(answer)
    assert got==list(range(100,107))
    assert not answer['cursor']['source_errors']


def test_excel_rewrite_append_and_partial_file_recovery(directory):
    good=directory/'a.xlsx';bad=directory/'b.xlsx'
    good.write_bytes(workbook([100]));bad.write_bytes(b'PK incomplete')
    payload=local_payload(directory,'EXCEL');first=read_connector(payload)
    assert depths(first)==[100] and first['cursor']['source_errors'][0]['file']=='b.xlsx'
    bad.write_bytes(workbook([101]));good.write_bytes(workbook([100,102]))
    second=resume(payload,first)
    assert depths(second)==[101,102] and not second['cursor']['source_errors']
    assert not resume(payload,second)['records']


def test_historical_revision_is_reported_without_cursor_advance(directory):
    source=directory/'survey.csv';source.write_bytes(csv_bytes([100,101]))
    payload=local_payload(directory);first=read_connector(payload)
    source.write_bytes(csv_bytes([100,101,102]).replace(b'100,5,90',b'100,6,90'))
    failed=resume(payload,first)
    assert not failed['records'] and '历史修订' in failed['cursor']['source_errors'][0]['message']
    assert failed['cursor']['file_sources']==first['cursor']['file_sources']
    source.write_bytes(csv_bytes([100,101,102]));recovered=resume(payload,failed)
    assert depths(recovered)==[102] and not recovered['cursor']['source_errors']


def test_numeric_format_and_unrelated_column_changes_are_not_history_revisions(directory):
    source=directory/'survey.csv';source.write_text('md,inclination,azimuth,note\n100,5,0,old\n')
    payload=local_payload(directory);first=read_connector(payload)
    source.write_text('md,inclination,azimuth,note\n100.0,5.000,360,new\n101,5,0,new\n')
    second=resume(payload,first)
    assert depths(second)==[101] and not second['cursor']['source_errors']


def test_forward_and_rolling_snapshots(directory):
    source=directory/'survey.csv';source.write_bytes(csv_bytes([100,101]))
    payload=local_payload(directory);answer=read_connector(payload)
    source.write_bytes(csv_bytes([101,102]));answer=resume(payload,answer);assert depths(answer)==[102]
    source.write_bytes(csv_bytes([103]));answer=resume(payload,answer);assert depths(answer)==[103]


def test_new_file_discovery_filter_and_removed_file_cursor_cleanup(directory):
    (directory/'well-a.csv').write_bytes(csv_bytes([100]))
    (directory/'other.csv').write_bytes(csv_bytes([999]))
    payload=local_payload(directory,filePattern='well-*.csv');first=read_connector(payload)
    assert depths(first)==[100]
    (directory/'well-b.csv').write_bytes(csv_bytes([101]));second=resume(payload,first)
    assert depths(second)==[101]
    (directory/'well-a.csv').unlink();third=resume(payload,second)
    assert not third['records'] and len(third['cursor']['file_sources'])==1


def test_round_robin_checks_all_sources_and_preserves_unchecked_failures(directory, monkeypatch):
    from app.shared import runtime_configuration
    monkeypatch.setitem(runtime_configuration._values, 'connector.filesPerPoll', 4)
    for i in range(5):(directory/f'{i}.csv').write_bytes(csv_bytes([100+i]))
    (directory/'0.csv').write_bytes(b'bad header\nbad row')
    payload=local_payload(directory);first=read_connector(payload)
    assert len(first['cursor']['source_errors'])==1
    second=resume(payload,first)
    assert len(second['cursor']['source_errors'])==1 and 104 in depths(second)
    (directory/'0.csv').write_bytes(csv_bytes([100]));third=resume(payload,second)
    assert not third['cursor']['source_errors']


def test_directory_authorization_and_symlinks(directory):
    (directory.parent/'outside.csv').write_bytes(csv_bytes([999]))
    (directory/'escape.csv').symlink_to(directory.parent/'outside.csv')
    assert read_connector(local_payload(directory))['records']==[]
    with pytest.raises(ValueError,match='授权目录'):
        read_connector(local_payload(directory.parent.parent))
    with pytest.raises(ValueError,match='不能包含目录'):
        read_connector(local_payload(directory,filePattern='../*.csv'))


def test_gb18030_and_units(directory):
    text='测深,井斜,方位\n100,0.1,1.5\n'
    (directory/'survey.csv').write_bytes(text.encode('gb18030'))
    result=read_connector(local_payload(directory,csvEncoding='gb18030',lengthUnit='ft',angleUnit='rad'))
    assert float(result['records'][0]['md'])==pytest.approx(30.48)
    assert float(result['records'][0]['inclination'])==pytest.approx(5.72957795)


@contextmanager
def source_server(content, barrier=None):
    state={'body':content,'etag':'"v1"','requests':[],'barrier':barrier}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state['requests'].append(dict(self.headers))
            if self.path.startswith('/missing'):
                self.send_error(404);return
            if state['barrier']:
                try:state['barrier'].wait(timeout=3)
                except threading.BrokenBarrierError:self.send_error(503);return
            if self.headers.get('If-None-Match')==state['etag']:
                self.send_response(304);self.end_headers();return
            self.send_response(200);self.send_header('ETag',state['etag']);self.end_headers()
            self.wfile.write(state['body'])
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield f'http://127.0.0.1:{server.server_port}',state
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def http_payload(urls,kind='CSV',**config):
    return {'type':kind,'credential':'Bearer isolated-test',
            'config':{'fileSourceMode':'HTTP','fileUrls':urls,**config}}


def test_http_etag_auth_incremental_append_and_bad_file_isolation():
    with source_server(csv_bytes([100])) as (url,state):
        payload=http_payload([url+'/survey.csv',url+'/missing.csv'])
        first=read_connector(payload);assert depths(first)==[100]
        assert first['cursor']['source_errors']
        second=resume(payload,first);assert not second['records']
        assert any(request.get('If-None-Match')=='"v1"' for request in state['requests'])
        assert all(request.get('Authorization')=='Bearer isolated-test' for request in state['requests'])
        state['body']=csv_bytes([100,101]);state['etag']='"v2"'
        third=resume(payload,second);assert depths(third)==[101]


def test_http_pagination_does_not_use_304_before_snapshot_is_drained():
    with source_server(workbook([100,101,102])) as (url,state):
        payload=http_payload([url+'/survey.xlsx'],'EXCEL',batchSize=2)
        first=read_connector(payload);second=resume(payload,first);third=resume(payload,second)
        assert depths(first)==[100,101] and depths(second)==[102] and not third['records']
        assert 'If-None-Match' not in state['requests'][1]
        assert state['requests'][2]['If-None-Match']=='"v1"'


def test_http_files_are_fetched_in_parallel():
    barrier=threading.Barrier(4)
    with source_server(csv_bytes([100]),barrier) as (url,state):
        result=read_connector(http_payload([url+f'/{i}.csv' for i in range(4)]))
        assert len(result['records'])==4 and not result['cursor']['source_errors']


def test_live_files_do_not_change_the_existing_uploaded_file_reader():
    import base64
    raw=base64.b64encode(csv_bytes([100,101])).decode()
    payload={'type':'CSV','files':[{'fileId':7,'suffix':'csv','contentBase64':raw}],'config':{'batchSize':1}}
    first=read_connector(payload);second=resume(payload,first)
    assert depths(first)==[100] and depths(second)==[101] and not resume(payload,second)['records']


def test_excel_sheet_selection_and_malformed_csv_record_isolation(directory):
    book=Workbook();sheet=book.active;sheet.title='选择的测斜表'
    sheet.append(['md','inclination','azimuth']);sheet.append([100,5,90])
    other=book.create_sheet('其他测斜表');other.append(['md','inclination','azimuth']);other.append([999,5,90])
    book.save(directory/'survey.xlsx');book.close()
    payload=local_payload(directory,'EXCEL',sheetName='选择的测斜表')
    assert depths(read_connector(payload))==[100]
    (directory/'survey.csv').write_text('md,inclination,azimuth\n100,5,90\n101,broken,90\n102,5,90\n')
    result=read_connector(local_payload(directory))
    assert depths(result)==[100,101,102] and result['records'][1]['inclination']=='broken'


def test_file_memory_limits_do_not_block_other_sources(directory, monkeypatch):
    from app.shared import runtime_configuration
    monkeypatch.setitem(runtime_configuration._values, 'connector.maxFileMiB', 1)
    (directory/'oversized.csv').write_bytes(b'x'*(1024*1024+1))
    (directory/'good.csv').write_bytes(csv_bytes([100]))
    result=read_connector(local_payload(directory))
    assert depths(result)==[100] and len(result['cursor']['source_errors'])==1


def test_internal_read_endpoint_returns_resumable_live_file_results(directory):
    from fastapi.testclient import TestClient
    from app.main import app
    import os
    source=directory/'survey.csv';source.write_bytes(csv_bytes([100]))
    payload=local_payload(directory);payload['includeArrivalMetadata']=True
    headers={'X-Connector-Token':os.getenv('DRILLING_CONNECTOR_TOKEN',''),
             'X-Algorithm-Token':os.getenv('DRILLING_SERVICE_TOKEN','')}
    client=TestClient(app)
    first=client.post('/internal/connectors/read',json=payload,headers=headers)
    assert first.status_code==200
    assert first.json()['records'][0]['_connector_received_at_epoch_ms']>0
    source.write_bytes(csv_bytes([100,101]))
    second=client.post('/internal/connectors/read',json={**payload,'cursor':first.json()['cursor']},headers=headers)
    assert second.status_code==200 and depths(second.json())==[101]
