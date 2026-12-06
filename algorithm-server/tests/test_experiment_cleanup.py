import copy
import threading
from types import SimpleNamespace

import pytest


def test_experiment_cleanup_removes_selected_cursor_and_computed_caches(tmp_path,monkeypatch):
    from app.tasks import experiment_cleanup
    from app.tasks.prediction.attitude_v1 import runtime
    from app.tasks.anticollision import evaluation
    manifest={'versions':{'base':{'status':'ACTIVE'}},'active':'base','training_cursors':{'740':{'through_md':1200},'846':{'through_md':3500}}}
    saved=[]
    model=SimpleNamespace(lock=threading.RLock(),jobs={'740':{'status':'WAITING_FOR_DATA'},'846':{'status':'WAITING_FOR_DATA'}},manifest=lambda:copy.deepcopy(manifest),save=saved.append)
    monkeypatch.setattr(runtime,'runtime',lambda:model)
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite'))
    with evaluation._cache() as db:
        db.execute("INSERT INTO scan_block VALUES(?,?,1)",('a'*64,'{}'))
        db.execute("INSERT INTO scan_block_summary VALUES(?,?)",('a'*64+':0x1','{}'))
        db.execute("INSERT INTO scan_block VALUES(?,?,1)",('b'*64,'{}'))
    db.close()
    result=experiment_cleanup.reset_runtime(740,['a'*64])
    assert result['derived_scan_blocks_removed']==1
    assert saved[0]['training_cursors']=={'846':{'through_md':3500}}
    assert saved[0]['versions']==manifest['versions'] and saved[0]['active']=='base'
    assert model.jobs=={'846':{'status':'WAITING_FOR_DATA'}}
    with evaluation._cache() as db:
        assert db.execute('SELECT cache_key FROM scan_block').fetchall()==[('b'*64,)]
    db.close()


def test_cleanup_refuses_to_leave_a_model_trained_on_deleted_well(monkeypatch):
    from app.tasks import experiment_cleanup
    from app.tasks.prediction.attitude_v1 import runtime
    model=SimpleNamespace(lock=threading.RLock(),jobs={},manifest=lambda:{'training_wells':{'system-740':'samples.json','system-846':'other.json'}})
    monkeypatch.setattr(runtime,'runtime',lambda:model)
    with pytest.raises(ValueError,match='模型'):
        experiment_cleanup.reset_runtime(740)
