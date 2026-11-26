import csv
import os
import pty
import select
import struct
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from app.adapters.wits_lis import encode,decode
from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector
from app.adapters.connector_stream import stop_stream


def volve():
    return [{k:float(v) for k,v in row.items()} for row in csv.DictReader((Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv').open())]


def test_lis_fixed_reference_bytes_and_all_splits():
    # Independent binary record vector: type157, record7 fields 1..26.
    values=[b'F-1 A'.ljust(16,b' '),0,157,1,260101,120000,0,100.,99.,1,100.,b'MWD     ',
            2.,9.,10.,0.,0.,1.,2.,0.,0.,0.,0.,0.,0.,0.]
    body=b'\x9d\x00'+struct.pack('>16shhiiihffhf8s14f',*values)
    raw=struct.pack('>HH',4+len(body),0)+body
    rows,partial=decode(raw,{})
    assert not partial and (rows[0]['md'],rows[0]['inclination'],rows[0]['azimuth'])==(100.,2.,10.)
    for cut in range(1,len(raw)):
        first,tail=decode(raw[:cut],{})
        second,remainder=decode(tail+raw[cut:],{})
        assert len(first+second)==1 and not remainder
    # LIS predecessor/successor fragmentation and sequence-number trailer.
    fragment=struct.pack('>HH',4+27,2)+body[:27]+struct.pack('>HH',4+len(body[27:])+2,0x0201)+body[27:]+b'\x00\x01'
    assert decode(fragment,{})[0]==rows


def test_volve_level1_float32_roundtrip_and_bad_frame_rejection():
    records=volve();raw=encode(records,{})
    result,partial=decode(raw,{})
    assert len(result)==103 and not partial and not raw.startswith(b'&&')
    np.testing.assert_allclose([[r[k] for k in ('md','inclination','azimuth')] for r in result],
                              [[r[k] for k in ('md','inclination','azimuth')] for r in records],atol=.00025,rtol=0)
    np.testing.assert_allclose([row['tvd'] for row in result], [row['tvd'] for row in records], atol=.00025, rtol=0)
    assert all('north' not in row and 'east' not in row for row in result)
    with pytest.raises(ValueError,match='LIS'):
        decode(b'&&\n0708',{ })
    with pytest.raises(ValueError,match='属性'):
        decode(raw[:2]+b'\x10\x00'+raw[4:],{})


def test_level1_preserves_optional_tvd_and_ne_offsets():
    raw=encode([{'md':100.,'inclination':2.,'azimuth':10.,'tvd':99.,'north_offset':1.2,'east_offset':-3.4}],{})
    rows,partial=decode(raw,{})
    assert not partial and rows[0]['tvd']==pytest.approx(99.,abs=1e-5)
    assert rows[0]['north']==pytest.approx(1.2,abs=1e-5)
    assert rows[0]['east']==pytest.approx(-3.4,abs=1e-5)


def test_feet_lis_missing_optional_fields_are_not_scaled_into_fake_positions():
    rows,tail=decode(encode([{'md':100.,'inclination':2.,'azimuth':10.}],{'lengthUnit':'ft'}),{'lengthUnit':'ft'})
    assert not tail and rows[0]['md']==pytest.approx(100.,abs=1e-5)
    assert all(key not in rows[0] for key in ('tvd','north','east'))


@pytest.mark.skipif(os.name=='nt',reason='POSIX virtual serial')
def test_real_serial_transmits_and_continuously_receives_binary_f1a(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_CONNECTOR_INBOX',str(tmp_path/'inbox.sqlite'))
    master,slave=pty.openpty();ready=threading.Event()
    raw=encode(volve(),{})
    def produce():
        ready.wait(2);time.sleep(.15)
        for offset in range(0,len(raw),137):
            os.write(master,raw[offset:offset+137]);time.sleep(.001)
    worker=threading.Thread(target=produce);worker.start()
    payload={'type':'SERIAL','endpoint':os.ttyname(slave),'sessionKey':'12:345','config':{'wireFormat':'WITS1','batchSize':30}}
    try:
        ready.set();received=[];cursor={};deadline=time.monotonic()+8
        while len(received)<103 and time.monotonic()<deadline:
            batch=read_connector(dict(payload,cursor=cursor));received.extend(batch['records']);cursor=batch['cursor']
        assert len(received)==103
        assert received[-1]['md']==pytest.approx(3682.)
    finally:
        stop_stream('12:345');worker.join(2);os.close(master);os.close(slave)
