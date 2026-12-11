"""Verify smoke-test cleanup reporting without requiring a SQL Server."""
import sys
from types import SimpleNamespace
import pytest
from tools.verification import verify_sql_server_connector as verification


@pytest.mark.parametrize('cleanup_fails',[False,True])
def test_sql_server_smoke_only_reports_success_after_cleanup(monkeypatch,capsys,cleanup_fails):
    monkeypatch.setenv('DRILLING_SQLSERVER_TEST_CONNECTION','artificial-private-connection')
    reads=iter([{'records':[{'md':md} for md in (100,110,120)],'cursor':{'md':120}},
                {'records':[],'cursor':{'md':120}}])
    monkeypatch.setattr(verification,'read_connector',lambda _payload:next(reads))
    calls=[]
    def write(_payload):
        calls.append('write')
        if len(calls)==1:return {'inserted':3,'delivery':'COMMITTED'}
        if len(calls)==2:return {'inserted':0,'duplicates':3}
        raise ValueError('冲突，已回滚')
    monkeypatch.setattr(verification,'write_connector',write)
    class Db:
        def __enter__(self):return self
        def __exit__(self,*_args):pass
        def execute(self,sql):
            if sql.startswith('DROP TABLE'):
                calls.append('cleanup')
                if cleanup_fails:raise RuntimeError('artificial-private-connection')
            return self
        def fetchone(self):return [0]
    monkeypatch.setitem(sys.modules,'pyodbc',SimpleNamespace(connect=lambda *_args,**_kwargs:Db()))
    if cleanup_fails:
        with pytest.raises(RuntimeError,match='acceptance table cleanup failed: drilling_connector_verify_'):
            verification.main()
    else:assert verification.main()==0
    assert calls[-1]=='cleanup'
    text=capsys.readouterr().out
    assert ('cleanup=PASS' in text)==(not cleanup_fails)
    assert 'artificial-private-connection' not in text
