from pathlib import Path
import sqlite3
import tempfile

from app.adapters.connector_pull import read_connector


def test_invalid_database_row_is_returned_and_cursor_advances(monkeypatch):
    runtime=Path(__file__).resolve().parents[2]/'.local-runtime'/'test-data'
    runtime.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtime) as directory:
        path=Path(directory)/'simulation.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE survey (md REAL, inclination REAL, azimuth REAL)')
            db.executemany('INSERT INTO survey VALUES(?,?,?)',[(1,10,90),(2,'invalid',90),(3,12,90),(4,None,90)])
        monkeypatch.setenv('DRILLING_SQLITE_ROOT',directory)
        payload={'type':'SQLITE','endpoint':'sqlite://'+str(path),'config':{'batchSize':2}}
        first=read_connector(payload)
        assert first['records'][0]['md']==1 and '_parse_error' in first['records'][1]
        assert first['cursor']['source_md']==2 and first['cursor']['md']==1
        second=read_connector({**payload,'cursor':first['cursor']})
        assert second['records'][0]['md']==3 and '_parse_error' in second['records'][1]
        assert second['cursor']['source_md']==4
        assert not read_connector({**payload,'cursor':second['cursor']})['records']
