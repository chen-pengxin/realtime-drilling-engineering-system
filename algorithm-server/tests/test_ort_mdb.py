import json

from app.adapters import ort_mdb
from app.adapters.connector_pull import read_connector


def test_archive_keeps_null_binary_and_multiline():
    tables={'Rop': (['Md','Rop'], [['120','12']]),
            '未知表': (['Binary','Text','Empty','Absent'], [['0001ff','中文\n备注','',None]]),
            'Path': (['Md','Inc','Azi'], [])}
    catalog, page, _ = ort_mdb.page_tables(tables,{},10)
    assert [entry['table'] for entry in catalog] == ['Rop','未知表','Path']
    assert page[1]['values'] == {'Binary':'0001ff','Text':'中文\n备注','Empty':'','Absent':None}
    assert catalog[2]['row_count'] == 0


def test_poll_pages_all_tables_and_archives_even_if_survey_is_invalid(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_FILE_SOURCE_ROOT', str(tmp_path))
    src = tmp_path / 'fixture.mdb'
    src.write_bytes(b'v1')
    calls = []

    def tables(snapshot):
        calls.append(snapshot)
        return {'Rop': (['Md','Rop'], [['110','12'], ['120','6' if snapshot == b'v1' else '15']]),
                'Path': (['Md','Inc','Azi'], []),
                'Well': (['Md','Inc','Azi'], [['120','4','90']]),
                'Extra': (['Unknown'], [['保留']])}

    monkeypatch.setattr(ort_mdb, 'read_tables', tables)
    payload = {'type':'ACCESS_MDB','endpoint':str(tmp_path),'config':{'fileSourceMode':'DIRECTORY','batchSize':2}}
    out = read_connector(payload)
    assert [r['md'] for r in out['records']] == ['120']
    assert [(t['table'], t['row_count']) for t in out['mdb_pages'][0]['tables']] == [('Rop',2),('Path',0),('Well',1),('Extra',1)]
    assert [r['table'] for r in out['mdb_pages'][0]['rows']] == ['Rop','Rop']
    payload['cursor'] = json.loads(json.dumps(out['cursor']))
    out = read_connector(payload)
    assert out['records'] == []
    assert [r['table'] for r in out['mdb_pages'][0]['rows']] == ['Well','Extra']
    payload['cursor'] = out['cursor']
    count = len(calls)
    assert read_connector(payload)['mdb_pages'] == []
    assert len(calls) == count
    src.write_bytes(b'v2')
    out = read_connector({**payload,'mdbArchiveOnly':True})
    assert out['records'] == []
    assert out['mdb_pages'][0]['rows'][1]['values']['Rop'] == '15'
    assert out['mdb_pages'][0]['rows'][0]['row_no'] == 1
    # ROP is not mistaken for a survey, even if somebody selects it as such.
    out = read_connector({**payload, 'config':{**payload['config'],'table':'Rop'},'cursor':{}})
    assert out['records'] == []
    assert len(out['mdb_pages'][0]['rows']) == 2
    assert '测斜' in out['cursor']['source_errors'][0]['message']
