import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import base64
import io
import socket
import threading

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.adapters.connector_pull import read_connector
from app.main import connector_read

def request(token=""):
    return Request({"type":"http","client":("127.0.0.1",12345),"headers":[(b"x-connector-token",token.encode())]})


def test_file_paging_and_invalid_record_preservation():
    content = base64.b64encode(b'md,inc,azi\n100,5,90\nbad,-1,90\n120,6,90\n').decode()
    payload = {'type': 'CSV', 'contentBase64': content, 'config': {'batchSize': 2}}
    first = read_connector(payload)
    assert len(first['records']) == 2
    assert first['records'][1]['md'] == 'bad'  # Java isolates it rather than silently deleting it.
    second = read_connector(dict(payload, cursor=first['cursor']))
    assert second['records'][0]['md'] == '120'
    assert read_connector(dict(payload, cursor=second['cursor']))['records'] == []


def test_arrival_metadata_is_private_and_opt_in_for_the_worker():
    import os
    payload = {'type': 'CSV', 'contentBase64': base64.b64encode(b'md,inc,azi\n100,5,90\n').decode()}
    assert '_connector_received_at_epoch_ms' not in read_connector(payload)['records'][0]
    worker = connector_read({**payload, 'includeArrivalMetadata': True}, request(os.getenv('DRILLING_CONNECTOR_TOKEN','')))
    assert isinstance(worker['records'][0]['_connector_received_at_epoch_ms'], int)


def test_batch_files_keep_independent_cursors():
    files=[{'fileId':1,'suffix':'csv','contentBase64':base64.b64encode(b'md,inc,azi\n100,5,90\n120,6,90').decode()},
           {'fileId':2,'suffix':'csv','contentBase64':base64.b64encode(b'md,inc,azi\n140,7,90\n160,8,90').decode()}]
    payload={'type':'CSV','files':files,'config':{'batchSize':3}}
    first=read_connector(payload)
    assert [r['md'] for r in first['records']]==['100','120','140']
    second=read_connector(dict(payload,cursor=first['cursor']))
    assert [r['md'] for r in second['records']]==['160']
    assert not read_connector(dict(payload,cursor=second['cursor']))['records']


def test_excel_input_is_real_workbook():
    import pandas as pd
    output = io.BytesIO()
    pd.DataFrame([{'md': 10, 'inc': 2, 'azi': 90}]).to_excel(output, index=False)
    data = read_connector({'type': 'EXCEL', 'suffix': 'xlsx', 'contentBase64': base64.b64encode(output.getvalue()).decode()})
    assert data['records'][0]['md'] == 10


def test_tcp_reads_actual_socket_json_lines():
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0)); server.listen()
        address = server.getsockname()
        def feed():
            connection, _ = server.accept()
            with connection:
                connection.sendall(b'{"md":100,"inc":5,"azi":90}\n')
        worker = threading.Thread(target=feed); worker.start()
        data = read_connector({'type': 'WITS_TCP', 'endpoint': f'tcp://127.0.0.1:{address[1]}'})
        worker.join(timeout=2)
    assert data['records'] == [{'md': 100, 'inc': 5, 'azi': 90}]


def test_wits_level0_tcp_decodes_directional_and_mwd_channels():
    frame = (b'&&\n0705 261225\n0706 134031\n0708 12000\n0709 11000\n'
             b'0713 12\n0714 79\n0715 80\n0716 121\n0717 131\n'
             b'0718 100\n0719 200\n0810 11980\n0811 10980\n'
             b'0824 55\n0827 56\n0828 54\n0830 11\n0831 20\n0832 21\n'
             b'0833 52\n0834 53\n0835 75\n0841 30\n0842 2\n0999 7.5\n!!\n')
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0)); server.listen()
        address = server.getsockname()
        def feed():
            connection, _ = server.accept()
            with connection:
                connection.sendall(frame)
        worker = threading.Thread(target=feed); worker.start()
        data = read_connector({'type': 'WITS_TCP', 'endpoint': f'tcp://127.0.0.1:{address[1]}'})
        worker.join(timeout=2)
    assert len(data['records']) == 1
    row = data['records'][0]
    assert row['md'] == 12000 and row['inclination'] == 12 and row['azimuth_raw'] == 79 and row['azimuth'] == 80
    assert row['bit_depth'] == 11980 and row['bit_tvd'] == 10980
    assert row['gamma'] == 55 and row['gamma_up'] == 56 and row['gamma_down'] == 54
    assert row['resistivity_1'] == 20 and row['resistivity_2'] == 21
    assert row['temperature'] == 75 and row['standoff_toolface'] == 30 and row['standoff'] == 2
    assert row['timestamp'] == '2026-12-25T13:40:31Z'
    assert row['_wits_raw']['0999'] == '7.5'
    assert row['_units']['temperature'] == 'degC' and row['_units']['bit_depth'] == 'm'


def test_serial_wits_level0_decodes_ascii_item_codes(monkeypatch):
    import sys
    from types import SimpleNamespace
    from app.adapters import serial_device

    class Port:
        def __init__(self, device, baudrate, timeout):
            self.blocks = [b'&&\n', b'0705 261225\n0706 134031\n0708 120\n0709 110\n'
                           b'0713 12\n0714 79\n0715 80\n0824 55\n0835 75\n!!\n']
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read_until(self, separator, size): return self.blocks.pop(0) if self.blocks else b''

    monkeypatch.setitem(sys.modules, 'serial', SimpleNamespace(Serial=Port))
    monkeypatch.setattr(serial_device, 'valid_device', lambda device: True)
    data = read_connector({'type': 'SERIAL', 'endpoint': '/dev/test',
                           'config': {'wireFormat': 'WITS0', 'witsItems': {'md':'0708',
                               'inclination':'0713', 'azimuth':'0715'}}})
    assert len(data['records']) == 1
    row = data['records'][0]
    assert row['md'] == 120 and row['azimuth_raw'] == 79 and row['azimuth'] == 80
    assert row['gamma'] == 55 and row['temperature'] == 75
    assert row['timestamp'] == '2026-12-25T13:40:31Z'


def test_wits_level0_converts_configured_length_and_angle_units():
    from app.adapters.wits_ascii import decode
    rows, partial = decode(b'&&\n0708 100\n0709 120\n0713 1\n0715 1.5\n0824 45\n0835 25\n!!\n',
                          {'lengthUnit': 'ft', 'angleUnit': 'rad'})
    assert partial == ''
    assert rows[0]['md'] == pytest.approx(30.48)
    assert rows[0]['tvd'] == pytest.approx(36.576)
    assert rows[0]['inclination'] == pytest.approx(57.295779513)
    assert rows[0]['azimuth'] == pytest.approx(85.94366927)
    assert rows[0]['gamma'] == 45 and rows[0]['temperature'] == 25


@pytest.mark.parametrize('version', ['WITSML_1_4_1', 'WITSML_2_0'])
def test_witsml_namespace_reader(monkeypatch, version):
    import app.adapters.connector_pull as module
    from app.adapters.standard_exchange import export_data
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    content = export_data(compute_minimum_curvature([(100,5,90)]),'witsml20' if version=='WITSML_2_0' else 'witsml141')[0]
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(content))
    data = read_connector({'type': version, 'endpoint': 'https://source.invalid/trajectory'})
    assert data['records'][0]['md'] == 100.0
    assert data['records'][0]['inclination'] == 5.0
    assert data['records'][0]['azimuth'] == 90.0
    assert data['records'][0]['north_reference'] == 'GRID_NORTH'
    assert all(key in data['records'][0] for key in ('tvd','north','east'))


@pytest.mark.parametrize('version', ['WITSML_1_4_1', 'WITSML_2_0'])
def test_empty_trajectory_waits_without_losing_cursor_or_accepting_wrong_uid(monkeypatch, version):
    import xml.etree.ElementTree as ET
    import app.adapters.connector_pull as module
    from app.adapters.standard_exchange import export_data
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    root = ET.fromstring(export_data(compute_minimum_curvature([(100,5,90)]),
                          'witsml20' if version == 'WITSML_2_0' else 'witsml141')[0])
    for parent in root.iter():
        for child in list(parent):
            if child.tag.split('}')[-1].lower() in {'station','trajectorystation'}:
                parent.remove(child)
    content = ET.tostring(root)
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(content))
    payload = {'type':version, 'endpoint':'https://source.invalid/trajectory', 'cursor':{'offset':4}}
    assert read_connector(payload) == {'records':[], 'cursor':{'offset':4}}
    with pytest.raises(ValueError, match='轨迹标识'):
        read_connector(dict(payload, config={'trajectoryUid':'absent'}))


def test_witsml_backfill_uses_independent_snapshot_cursor(monkeypatch):
    import app.adapters.connector_pull as module
    from app.adapters.standard_exchange import export_data
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    content = export_data(compute_minimum_curvature([(100,5,90),(200,6,91)]), 'witsml141')[0]
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(content))
    payload = {'type':'WITSML_1_4_1','endpoint':'https://source.invalid/trajectory',
               'config':{'batchSize':1},'cursor':{'offset':2,'backfill':{'mode':'OBJECT_SNAPSHOT'},'backfill_offset':0}}
    first = read_connector(payload)
    assert first['records'][0]['md'] == 100.0
    assert first['cursor']['offset'] == 2
    assert first['cursor']['backfill_offset'] == 1
    second = read_connector(dict(payload, cursor=first['cursor']))
    assert second['records'][0]['md'] == 200.0
    assert second['cursor']['offset'] == 2
    assert second['cursor']['backfill_done'] is True
    normal = read_connector(dict(payload, cursor={'offset':second['cursor']['offset']}))
    assert normal['records'] == []


def test_witsml_rejects_external_entities(monkeypatch):
    import app.adapters.connector_pull as module
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(b'<!DOCTYPE data [<!ENTITY x SYSTEM "file:///etc/passwd">]><data/>'))
    with pytest.raises(ValueError, match='unsafe'):
        read_connector({'type': 'WITSML_2_0', 'endpoint': 'https://source.invalid/trajectory'})


def test_witsml_converts_units_before_ingestion(monkeypatch):
    import app.adapters.connector_pull as module
    from app.adapters.standard_exchange import export_data
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    content=export_data(compute_minimum_curvature([(100,.5,1)]),'witsml141')[0]
    content=content.replace(b'uom="m"',b'uom="ft"').replace(b'uom="dega"',b'uom="rad"')
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(content))
    row = read_connector({'type': 'WITSML_1_4_1', 'endpoint': 'https://source.invalid/trajectory'})['records'][0]
    assert row['md'] == pytest.approx(30.48)
    assert row['inclination'] == pytest.approx(28.6478897565)
    assert row['azimuth'] == pytest.approx(57.295779513)


def test_witsml_rejects_unknown_unit(monkeypatch):
    import app.adapters.connector_pull as module
    content = b'<trajectory><station><md uom="unknown">100</md><incl>5</incl><azi>90</azi></station></trajectory>'
    monkeypatch.setattr(module, 'urlopen', lambda *a, **k: io.BytesIO(content))
    with pytest.raises(ValueError, match='unsupported trajectory unit'):
        read_connector({'type': 'WITSML_2_0', 'endpoint': 'https://source.invalid/trajectory'})


def test_serial_single_csv_row_is_not_dropped(monkeypatch):
    import types
    import sys
    class Port(io.BytesIO):
        def read_until(self, *args):
            return self.read()
    monkeypatch.setitem(sys.modules, 'serial', types.SimpleNamespace(Serial=lambda *a, **kw: Port(b'120,6,90\n')))
    assert read_connector({'type': 'SERIAL', 'endpoint': '/dev/test'})['records'] == [{'md': '120', 'inc': '6', 'azi': '90'}]


def test_internal_worker_requires_shared_token_when_configured(monkeypatch):
    monkeypatch.setenv('DRILLING_CONNECTOR_TOKEN', 'private-test-token')
    payload = {'type': 'CSV', 'contentBase64': base64.b64encode(b'md,inc,azi\n100,5,90').decode()}
    with pytest.raises(HTTPException) as error:
        connector_read(payload, request())
    assert error.value.status_code == 403
    assert connector_read(payload, request('private-test-token'))['records'][0]['md'] == '100'


def test_driver_errors_do_not_leak_credentials(monkeypatch):
    import app.adapters.connector_pull as module
    def bad(*a, **kw):
        raise RuntimeError('password=secret-value')
    monkeypatch.setenv('DRILLING_CONNECTOR_TOKEN', 'token')
    monkeypatch.setattr(module, 'read_connector', bad)
    with pytest.raises(HTTPException) as error:
        connector_read({'type':'SQL_SERVER'}, request('token'))
    assert error.value.status_code == 422
    assert 'secret-value' not in error.value.detail


@pytest.mark.parametrize('size', [0, 2001, -1])
def test_batch_limit(size):
    with pytest.raises(ValueError):
        read_connector({'type': 'CSV', 'config': {'batchSize': size}})


def test_csv_unit_settings_convert_valid_points_without_dropping_bad_rows():
    raw=b'MD,INC,AZI\n100,0.1,1.0\nbad,0.2,2.0\n'
    result=read_connector({'type':'CSV','suffix':'csv','contentBase64':base64.b64encode(raw).decode(),
        'config':{'lengthUnit':'ft','angleUnit':'rad'}})
    assert result['records'][0]['md']==pytest.approx(30.48)
    assert result['records'][0]['inclination']==pytest.approx(5.7295779513)
    assert result['records'][1]['md']=='bad'


def test_malformed_json_line_does_not_discard_following_valid_records():
    raw = base64.b64encode(b'{"md":bad}\n{"md":120,"inc":6,"azi":90}\n').decode()
    rows = read_connector({'type': 'CSV', 'suffix': 'txt', 'contentBase64': raw})['records']
    assert '_parse_error' in rows[0]
    assert rows[1]['md'] == 120


def test_invalid_wits_frame_isolated_between_valid_frames():
    from app.adapters.wits_ascii import decode, encode
    valid = encode([{'md': 100, 'inclination': 5, 'azimuth': 90}], {})
    invalid = b'&&\r\n0708bad\r\n0713 5\r\n0715 90\r\n!!\r\n'
    rows, partial = decode(valid + invalid + valid.replace(b'100', b'110', 1), {})
    assert not partial
    assert rows[0]['md'] == 100
    assert '_parse_error' in rows[1]
    assert rows[2]['md'] == 110


@pytest.mark.parametrize('version', ['WITSML_1_4_1', 'WITSML_2_0'])
def test_witsml_preserves_station_timestamp_for_alignment(monkeypatch, version):
    import xml.etree.ElementTree as ET
    import app.adapters.connector_pull as module
    from app.adapters.standard_exchange import export_data
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    root=ET.fromstring(export_data(compute_minimum_curvature([(100,5,90)]),
        'witsml20' if version=='WITSML_2_0' else 'witsml141')[0])
    station=next(node for node in root.iter() if node.tag.rsplit('}',1)[-1].lower()=='trajectorystation')
    namespace=station.tag.rsplit('}',1)[0]+'}'
    field=next((node for node in station if node.tag.rsplit('}',1)[-1].lower()=='dtimstn'),None)
    if field is None:
        field=ET.Element(namespace+('DTimStn' if version=='WITSML_2_0' else 'dTimStn'))
        station.insert(0,field)
    field.text='2026-12-10T08:00:00.123+08:00'
    content=ET.tostring(root)
    monkeypatch.setattr(module,'urlopen',lambda *a,**k:io.BytesIO(content))
    row=read_connector({'type':version,'endpoint':'https://source.invalid/trajectory'})['records'][0]
    assert row['timestamp']=='2026-12-10T08:00:00.123+08:00'
