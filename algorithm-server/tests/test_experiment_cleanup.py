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

@pytest.fixture
def actual_models(tmp_path,monkeypatch):
    import hashlib,json
    from app.tasks.prediction.attitude_v1 import runtime
    from app.tasks.anticollision import evaluation
    base=runtime.BASE_ID;metadata={base:{'status':'HISTORY'}}
    for version,parent,wells in [('attitude-kept',base,['system-846']),('attitude-target','attitude-kept',['system-740','system-846']),('attitude-child','attitude-target',['system-999'])]:
        path=tmp_path/version/'model.pkl';path.parent.mkdir();path.write_bytes(version.encode())
        metadata[version]={'parent':parent,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'training_well_names':wells,'status':'ACTIVE' if version=='attitude-child' else 'HISTORY'}
    for name in ['target.json','other.json']:(tmp_path/name).write_text('[]')
    manifest={'versions':metadata,'active':'attitude-child','training_wells':{'system-740':'target.json','system-846':'other.json'},'training_cursors':{'740':{'through_md':12},'846':{'through_md':20}}}
    saved=[]
    def save(value):manifest.clear();manifest.update(copy.deepcopy(value));saved.append(copy.deepcopy(value))
    model=SimpleNamespace(root=tmp_path,lock=threading.RLock(),jobs={},cache={'attitude-target':object()},inference_pools={},manifest=lambda:copy.deepcopy(manifest),save=save,path=lambda v:tmp_path/v/'model.pkl')
    monkeypatch.setattr(runtime,'runtime',lambda:model);monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite'))
    return model,manifest,saved


def test_actual_history_preview_has_no_side_effects(actual_models):
    from app.tasks.experiment_cleanup import reset_runtime
    model,manifest,saved=actual_models
    result=reset_runtime(740,preview=True,clear_actual_history=True)
    assert result['trained_models_removed']==['attitude-child','attitude-target']
    assert result['active_after_cleanup']=='attitude-kept' and not saved
    assert (model.root/'target.json').exists() and manifest['active']=='attitude-child'


def test_actual_history_removes_target_models_descendants_and_samples_only(actual_models):
    from app.tasks.experiment_cleanup import reset_runtime
    model,manifest,saved=actual_models
    result=reset_runtime(740,clear_actual_history=True)
    assert result['trained_models_removed']==['attitude-child','attitude-target']
    assert manifest['active']=='attitude-kept' and set(manifest['versions'])=={'att_t2_des_v1','attitude-kept'}
    assert manifest['training_wells']=={'system-846':'other.json'} and set(manifest['training_cursors'])=={'846'}
    assert not (model.root/'target.json').exists() and (model.root/'other.json').exists()
    assert not (model.root/'attitude-target').exists() and (model.root/'attitude-kept').exists()


def test_actual_history_integrity_and_inflight_training_block_deletion(actual_models):
    from app.tasks.experiment_cleanup import reset_runtime
    model,manifest,saved=actual_models
    model.jobs['846']={'status':'RUNNING'}
    with pytest.raises(ValueError,match='训练'):reset_runtime(740,clear_actual_history=True)
    model.jobs.clear();(model.root/'attitude-kept/model.pkl').write_bytes(b'broken')
    with pytest.raises(ValueError,match='完整性'):reset_runtime(740,clear_actual_history=True)
    assert not saved and (model.root/'target.json').exists()


def test_actual_history_model_deletion_retries_after_disk_failure(actual_models,monkeypatch):
    from app.tasks.experiment_cleanup import reset_runtime
    import shutil
    model,manifest,saved=actual_models;original=shutil.rmtree
    def fail(*args,**kwargs):raise OSError('disk failure')
    monkeypatch.setattr(shutil,'rmtree',fail)
    with pytest.raises(OSError):reset_runtime(740,clear_actual_history=True)
    assert (model.root/'actual-cleanup-pending.json').exists()
    monkeypatch.setattr(shutil,'rmtree',original)
    result=reset_runtime(740,clear_actual_history=True)
    assert not (model.root/'actual-cleanup-pending.json').exists()
    assert result['trained_models_removed']==['attitude-child','attitude-target']
