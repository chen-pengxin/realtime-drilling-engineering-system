import sqlite3
import pytest
from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector
from app.adapters.realtime import RealtimeIngestService
from tools.verification.connector_acceptance_cases import NORMAL_ROWS, QUALITY_ROWS


def test_synthetic_sqlite_send_receive_replay_and_backfill(tmp_path,monkeypatch,record_property):
    monkeypatch.setenv('DRILLING_SQLITE_ROOT',str(tmp_path))
    path=tmp_path/'synthetic.sqlite'
    payload={'type':'SQLITE','endpoint':'sqlite://'+str(path),
             'config':{'table':'survey','createTable':True,'timestampColumn':'observed_at'}}
    # Outbound exchange writes survey fields; add source acquisition time as
    # an explicit source column for the time-window recovery check.
    result=write_connector({**payload,'stations':NORMAL_ROWS})
    assert result['inserted']==3 and result['delivery']=='COMMITTED'
    replay=write_connector({**payload,'stations':NORMAL_ROWS})
    assert replay['inserted']==0 and replay['duplicates']==3
    with sqlite3.connect(path) as db:
        db.execute('ALTER TABLE survey ADD COLUMN observed_at TEXT')
        db.executemany('UPDATE survey SET observed_at=? WHERE md=?',[(row['timestamp'],row['md']) for row in NORMAL_ROWS])
    received=read_connector(payload)
    assert [row['md'] for row in received['records']]==[100,110,120]
    backfill=read_connector({**payload,'cursor':received['cursor'],
                            'backfill':{'from':NORMAL_ROWS[1]['timestamp'],'to':NORMAL_ROWS[2]['timestamp']}})
    assert [row['md'] for row in backfill['records']]==[110,120]
    record_property('inserted',3);record_property('replay_inserted',0)
    record_property('replay_duplicates',3);record_property('received_mds','[100, 110, 120]')
    record_property('backfill_mds','[110, 120]')


def test_synthetic_quality_continues_after_four_anomaly_classes(record_property):
    service=RealtimeIngestService(default_reorder_window=0)
    result=service.ingest('acceptance-source',[{'well_id':'ACCEPTANCE',**row} for row in QUALITY_ROWS],flush=True)
    accepted=[event.md for event in (*result.accepted,*result.flushed)]
    assert accepted==[100,110,140]
    assert result.duplicates==1 and result.out_of_order==1 and len(result.invalid)==2
    record_property('accepted_mds',str(accepted));record_property('duplicates',result.duplicates)
    record_property('out_of_order',result.out_of_order);record_property('invalid_or_missing',len(result.invalid))


@pytest.mark.parametrize('skew_ms',[500,1000,1001])
def test_synthetic_timestamp_boundary(skew_ms,record_property):
    from datetime import datetime,timedelta,timezone
    base=datetime(2026,12,10,tzinfo=timezone.utc)
    service=RealtimeIngestService(default_reorder_window=0)
    station={'well_id':'ACCEPTANCE','md':100,'inclination':1,'azimuth':10}
    service.ingest('source-a',[{**station,'timestamp':base.isoformat()}],flush=True)
    result=service.ingest('source-b',[{**station,'timestamp':(base+timedelta(milliseconds=skew_ms)).isoformat()}],flush=True)
    assert len(result.invalid)==(1 if skew_ms>1000 else 0)
    assert result.timestamp_skew_ms==pytest.approx(skew_ms)
    record_property('source_time_skew_ms',round(result.timestamp_skew_ms,3))
    record_property('isolated',len(result.invalid))
