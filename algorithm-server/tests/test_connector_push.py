import os
import socket
import sqlite3
import threading

import pytest

from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector
from app.adapters.wits_ascii import decode


def stations():
    import csv
    from pathlib import Path
    path=Path(__file__).parent/'fixtures'/'volve_15_9_f_1_a.csv'
    return [{key:float(value) for key,value in row.items()} for row in csv.DictReader(path.open())]


def test_volve_sqlite_write_read_replay_and_conflict_rollback(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SQLITE_ROOT',str(tmp_path))
    path=tmp_path/'volve.sqlite'
    payload={'type':'SQLITE','endpoint':'sqlite://'+str(path),'config':{'table':'survey','createTable':True}}
    rows=stations();result=write_connector(dict(payload,stations=rows))
    assert result['inserted']==len(rows) and result['delivery']=='COMMITTED'
    assert write_connector(dict(payload,stations=rows))['duplicates']==len(rows)
    received=read_connector(payload)['records']
    assert received[-1]['md']==rows[-1]['md']
    # Insert one earlier unused MD first, then conflict: neither may commit.
    with pytest.raises(ValueError,match='回滚'):
        write_connector(dict(payload,stations=[{'md':1,'inclination':0,'azimuth':0},dict(rows[0],inclination=8)]))
    with sqlite3.connect(path) as db:assert db.execute('SELECT COUNT(*) FROM survey WHERE md=1').fetchone()[0]==0


def test_outbound_units_roundtrip(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SQLITE_ROOT',str(tmp_path))
    payload={'type':'SQLITE','endpoint':'sqlite://'+str(tmp_path/'units.sqlite'),'config':{'createTable':True,'lengthUnit':'ft','angleUnit':'rad'}}
    rows=stations();write_connector(dict(payload,stations=rows))
    received=read_connector(payload)['records']
    assert received[-1]['md']==pytest.approx(rows[-1]['md'])
    assert received[-1]['azimuth']==pytest.approx(rows[-1]['azimuth'])


def test_source_unit_cursor_does_not_repeat_a_row_after_rounding(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SQLITE_ROOT',str(tmp_path));path=tmp_path/'feet.sqlite'
    # 0.03 ft -> metres -> ft moves one ULP backwards on IEEE doubles.
    raw=[.03,.06,.09]
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE survey(md REAL,inclination REAL,azimuth REAL)')
        db.executemany('INSERT INTO survey VALUES(?,1.,2.)',[(md,) for md in raw])
    payload={'type':'SQLITE','endpoint':'sqlite://'+str(path),'config':{'lengthUnit':'ft','batchSize':1}}
    received=[]
    for _ in raw:
        batch=read_connector(payload);assert len(batch['records'])==1
        received+=batch['records'];payload['cursor']=batch['cursor']
    assert [r['md']/.3048 for r in received]==pytest.approx(raw)
    assert read_connector(payload)['records']==[]


def test_database_replay_matches_same_depth_after_unit_rounding(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SQLITE_ROOT',str(tmp_path));path=tmp_path/'replay.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE survey(md REAL PRIMARY KEY,inclination REAL,azimuth REAL)')
        db.execute('INSERT INTO survey VALUES(.03,1.,2.)')
    payload={'type':'SQLITE','endpoint':'sqlite://'+str(path),'config':{'lengthUnit':'ft'}}
    rows=read_connector(payload)['records']
    result=write_connector(dict(payload,stations=rows))
    assert result['duplicates']==1 and result['inserted']==0
    with sqlite3.connect(path) as db:assert db.execute('SELECT COUNT(*) FROM survey').fetchone()[0]==1


def test_sql_server_schema_names_are_quoted_per_component():
    from app.adapters.connector_sql import identifiers,quoted_table
    table,columns=identifiers({'table':'operations.Survey'},sql_server=True)
    assert quoted_table(table)=='[operations].[Survey]'
    assert columns==['md','inclination','azimuth']
    for value in ('db.dbo.Survey','dbo..Survey','dbo.Survey;DROP TABLE Survey','dbo.[Survey]'):
        with pytest.raises(ValueError):identifiers({'table':value},sql_server=True)


def test_actual_tcp_receives_generated_wits_frames():
    with socket.socket() as server:
        server.bind(('127.0.0.1',0));server.listen();received=bytearray()
        def consume():
            peer,_=server.accept()
            with peer:
                while block:=peer.recv(8192):received.extend(block)
        thread=threading.Thread(target=consume);thread.start()
        result=write_connector({'type':'WITS_TCP','endpoint':f'tcp://127.0.0.1:{server.getsockname()[1]}','stations':stations()})
        thread.join(3)
    rows,partial=decode(bytes(received),{})
    assert result['count']==len(rows)==103 and not partial


@pytest.mark.skipif(os.name=='nt',reason='POSIX virtual serial')
def test_actual_serial_receives_generated_wits_frames():
    import pty
    import select
    master,slave=pty.openpty();received=bytearray()
    stop=threading.Event()
    def consume():
        while not stop.is_set():
            if select.select([master],[],[],.05)[0]:received.extend(os.read(master,8192))
    thread=threading.Thread(target=consume);thread.start()
    try:
        payload={'type':'SERIAL','endpoint':os.ttyname(slave),'stations':stations()[:3]}
        write_connector(payload)
        stop.set();thread.join(1)
        rows,partial=decode(bytes(received),{})
        assert len(rows)==3 and not partial
    finally:
        stop.set();thread.join(1);os.close(master);os.close(slave)


def test_wits_directional_record_7_default_mapping_is_supported():
    from app.adapters.wits_ascii import encode, decode
    rows=[{'md':100.,'inclination':2.,'azimuth':10.}]
    config={'witsItems':{'md':'0708','inclination':'0713','azimuth':'0715'}}
    raw=encode(rows,config)
    assert b'0708' in raw and b'0713' in raw and b'0715' in raw
    decoded,partial=decode(raw,config)
    assert decoded==[dict(row,north_reference='TRUE_NORTH') for row in rows] and not partial


def test_serial_level1_profile_generates_actual_binary_lis_record():
    from app.adapters.connector_push import wire_content
    from app.adapters.wits_lis import decode
    config={'wireFormat':'WITS1','witsItems':{'md':'0708','inclination':'0713','azimuth':'0715'}}
    raw=wire_content([{'md':100.,'inclination':2.,'azimuth':10.}],config)
    rows,partial=decode(raw,config)
    assert len(rows)==1 and not partial and not raw.startswith(b'&&')


def test_serial_level1_write_maps_absolute_coordinates_to_configured_wellhead_offsets():
    from app.adapters.connector_push import wire_content
    from app.adapters.wits_lis import decode
    raw=wire_content([{'md':100.,'inclination':2.,'azimuth':10.,'north':1001.,'east':1997.}],
                     {'wireFormat':'WITS1'}, {'wellhead_north':1000.,'wellhead_east':2000.})
    rows,partial=decode(raw,{})
    assert not partial and rows[0]['north']==pytest.approx(1.,abs=1e-5) and rows[0]['east']==pytest.approx(-3.,abs=1e-5)
