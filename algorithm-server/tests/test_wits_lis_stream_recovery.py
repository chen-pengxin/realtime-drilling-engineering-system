import struct

from app.adapters.wits_lis import encode, decode_recovering, _RECORD7


def test_invalid_attitude_does_not_discard_next_partial_record():
    first=encode([{'md':1.,'inclination':10.,'azimuth':90.}],{})
    invalid=bytearray(encode([{'md':2.,'inclination':10.,'azimuth':90.}],{}))
    values=list(_RECORD7.unpack(invalid[6:]));values[12]=float('nan')
    invalid[6:]=_RECORD7.pack(*values)
    third=encode([{'md':3.,'inclination':10.,'azimuth':90.}],{})
    content=first+invalid+third
    for cut in range(1,len(content)):
        before,tail=decode_recovering(content[:cut],{})
        after,tail=decode_recovering(tail+content[cut:],{})
        rows=before+after
        assert [row['md'] for row in rows if 'md' in row]==[1.,3.]
        assert len([row for row in rows if '_parse_error' in row])==1
        assert tail==b''


def test_malformed_logical_and_physical_headers_resynchronise():
    valid=encode([{'md':10.,'inclination':5.,'azimuth':90.}],{})
    damaged=valid[:4]+b'\x00\x00'+valid[6:]
    for invalid in (damaged,b'\x00\x00garbage'):
        content=valid+invalid+valid
        for cut in range(1,len(content)):
            first,tail=decode_recovering(content[:cut],{})
            second,tail=decode_recovering(tail+content[cut:],{})
            rows=first+second
            assert [row['md'] for row in rows if 'md' in row]==[10.,10.]
            assert any('_parse_error' in row for row in rows)
            assert tail==b''
