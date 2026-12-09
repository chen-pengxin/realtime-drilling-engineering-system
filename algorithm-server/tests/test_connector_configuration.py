from pathlib import Path

import pytest

from app.adapters.serial_device import valid_device
from app.adapters.wits_ascii import encode as encode_ascii, decode as decode_ascii
from app.adapters.wits_lis import encode as encode_lis, decode as decode_lis


@pytest.mark.parametrize('reference',['TRUE_NORTH','GRID_NORTH','MAGNETIC_NORTH'])
def test_corrected_wits_bearing_keeps_the_declared_source_reference(reference):
    point={'md':100.,'inclination':5.,'azimuth':90.}
    ascii_rows,_=decode_ascii(encode_ascii([point],{}),{'northReference':reference})
    binary_rows,_=decode_lis(encode_lis([point],{}),{'northReference':reference})
    for row in (ascii_rows[0],binary_rows[0]):
        assert row['north_reference']==reference
        assert row['azimuth']==90.


def test_default_wits_reference_remains_true_north():
    point={'md':100.,'inclination':5.,'azimuth':90.}
    assert decode_ascii(encode_ascii([point],{}),{})[0][0]['north_reference']=='TRUE_NORTH'
    assert decode_lis(encode_lis([point],{}),{})[0][0]['north_reference']=='TRUE_NORTH'


def test_only_device_symlinks_are_accepted(tmp_path):
    assert valid_device('/dev/ttyUSB0') and valid_device('COM3')
    assert not valid_device('COMbad') and not valid_device('tcp://127.0.0.1:18760')
    ordinary=tmp_path/'ordinary';ordinary.write_text('ordinary file')
    link=tmp_path/'device';link.symlink_to(ordinary)
    assert not valid_device(str(ordinary)) and not valid_device(str(link))
    if not Path('/dev/null').exists():pytest.skip('POSIX serial device test')
    link.unlink();link.symlink_to('/dev/null')
    assert valid_device(str(link))
