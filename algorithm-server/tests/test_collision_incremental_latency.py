"""Appends reuse exact prior geometry/covariance, including a shared absolute grid."""
import copy
import sqlite3
import numpy as np
import pytest
from app.shared import runtime_configuration as runtime
from app.main import _compute_collision_network
from app.schemas import CollisionNetworkInput
from app.tasks.anticollision import evaluation, collision_policy
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def payload():
    rows=[{'md':md,'inclination':md/8,'azimuth':30} for md in range(0,256)]
    model=evaluation.ErrorModelConfig()
    budget={'model_version':model.model_version,'settings':model.resolved(),
            'calculation_frame':{'north_reference':'GRID_NORTH','meridian_convergence':0.,'origin_north':100.,'origin_east':200.}}
    def survey(offset):
        return dict(stations=[s.to_dict() for s in compute_minimum_curvature(rows,(100.,200.+offset,0.))],
                    canonical_coordinates=True,uncertainty=copy.deepcopy(budget))
    return dict(reference_well_id=1,reference_survey_version_id=101,reference=survey(0),
                neighbors=[dict(survey(offset),well_id=i+2,survey_version_id=i+102) for i,offset in enumerate([4.,30.,100.])],
                profile_mode='blocks')


def test_one_metre_append_scans_only_new_segment_and_matches_cold_full_scan(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'warm.sqlite3'))
    x=payload();first=_compute_collision_network(CollisionNetworkInput(**x))
    blocks={b['key']:b['payload'] for b in first['profile_block_data']}
    last=x['reference']['stations'][-1]
    added=compute_minimum_curvature([last,dict(last,md=256.)],tuple(last[k] for k in ('north','east','tvd')))[-1]
    x['reference']['stations'].append(added.to_dict())
    x['known_profile_blocks']=list(blocks)
    lengths=[];original=collision_policy.scan_policy
    def observed(md,*args,**kwargs):
        lengths.append(len(md));return original(md,*args,**kwargs)
    monkeypatch.setattr(collision_policy,'scan_policy',observed)
    actual=_compute_collision_network(CollisionNetworkInput(**x))
    assert lengths==[2]*(3*len(x['neighbors'])), 'No historical reference interval may be rescanned for an exact 1 m append'
    assert actual['incremental']['reused_blocks']==6
    blocks.update({b['key']:b['payload'] for b in actual['profile_block_data']})
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'cold.sqlite3'))
    cold=_compute_collision_network(CollisionNetworkInput(**dict(x,profile_mode='full')))
    for a,b in zip(actual['results'],cold['results']):
        restored={(r['md'],r.get('distance_method','closest')):r for block in a['profile_blocks'] for r in blocks[block['key']]}
        assert sorted(restored.values(),key=lambda r:(r['md'],r.get('distance_method','closest')))==b['profile']
        for key in ('min_distance','sf','risk_level','risk_segments'):assert a[key]==b[key]


def test_same_grid_different_wellhead_reuses_preparation_but_changed_rotation_does_not(monkeypatch):
    x=payload()['reference'];rows=compute_minimum_curvature([(0,0,0),(30,10,25),(60,20,40)])
    a=evaluation.ErrorModelConfig().for_survey(x['uncertainty'])
    moved=copy.deepcopy(x['uncertainty']);moved['calculation_frame'].update(origin_north=99999.,origin_east=-88888.)
    b=evaluation.ErrorModelConfig().for_survey(moved)
    assert a.resolved()==b.resolved()
    assert evaluation._prepare(rows,1.,a) is evaluation._prepare(rows,1.,b)
    moved['calculation_frame']['meridian_convergence']=15.
    c=evaluation.ErrorModelConfig().for_survey(moved)
    assert evaluation._prepare(rows,1.,a) is not evaluation._prepare(rows,1.,c)
    assert not np.allclose(evaluation._prepare(rows,1.,a)[4]['covariance_nev_m2'],evaluation._prepare(rows,1.,c)[4]['covariance_nev_m2'])
    assert x['uncertainty']['calculation_frame']['origin_north']==100.


def test_each_neighbor_shares_one_index_across_distance_methods_and_md_blocks(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'index.sqlite3'))
    x=payload();prepared=[];original=collision_policy.prepare_neighbor_geometry
    def observed(points):
        prepared.append(len(points))
        return original(points)
    monkeypatch.setattr(collision_policy,'prepare_neighbor_geometry',observed)
    result=_compute_collision_network(CollisionNetworkInput(**x))
    assert result['status']=='COMPLETED'
    assert len(prepared)==len(x['neighbors'])
    assert all(len(p['scan_methods'])==3 for p in result['results'])


def test_dense_network_prepares_each_survey_once_and_bounds_worker_connections(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'workers.sqlite3'))
    monkeypatch.setitem(runtime._values,'collision.pairWorkers',2)
    x=payload();x['profile_mode']='full'
    x['neighbors']=[dict(copy.deepcopy(x['neighbors'][i%3]),well_id=i+2,survey_version_id=i+102) for i in range(9)]
    connections=[];prepared=[];prepare=evaluation._prepare;connect=evaluation._cache
    def observed_prepare(*args,**kwargs):
        prepared.append(len(args[0]));return prepare(*args,**kwargs)
    def observed_connect():
        db=connect();connections.append(db);return db
    monkeypatch.setattr(evaluation,'_prepare',observed_prepare)
    monkeypatch.setattr(evaluation,'_cache',observed_connect)
    actual=_compute_collision_network(CollisionNetworkInput(**x))
    assert actual['status']=='COMPLETED' and len(actual['results'])==9
    assert len(prepared)==10, 'discovery and fine scan must share qualified source arrays'
    assert len(connections)==3, 'nearest pair plus one connection per pair worker'
    for db in connections:
        with pytest.raises(sqlite3.ProgrammingError,match='closed'):_=db.in_transaction
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'serial.sqlite3'))
    monkeypatch.setitem(runtime._values,'collision.pairWorkers',1)
    expected=_compute_collision_network(CollisionNetworkInput(**x))
    # Identical numerical domains under different well IDs can race to fill
    # the same disposable cache. Only reuse counters depend on worker order.
    assert [{k:v for k,v in p.items() if k!='incremental'} for p in actual['results']]==[
        {k:v for k,v in p.items() if k!='incremental'} for p in expected['results']]


def test_worker_connections_close_when_numerical_task_raises(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'failure.sqlite3'))
    x=payload();connections=[];connect=evaluation._cache;scan=evaluation.scan_pair
    def observed_connect():
        db=connect();connections.append(db);return db
    def failing_scan(reference,neighbor,*args,**kwargs):
        if kwargs.get('_cache_connection') is not None:raise RuntimeError('numerical failure')
        return scan(reference,neighbor,*args,**kwargs)
    monkeypatch.setattr(evaluation,'_cache',observed_connect)
    monkeypatch.setattr(evaluation,'scan_pair',failing_scan)
    with pytest.raises(RuntimeError,match='numerical failure'):_compute_collision_network(CollisionNetworkInput(**x))
    for db in connections:
        with pytest.raises(sqlite3.ProgrammingError,match='closed'):_=db.in_transaction


def test_coarse_resampling_cannot_qualify_as_original_fine_source():
    model=evaluation.ErrorModelConfig()
    sparse=compute_minimum_curvature([(0,20,0),(30,40,90),(60,60,180)])
    coarse=evaluation._prepare(sparse,10.,model)
    fine=evaluation._fine_preparation(sparse,1.,model,coarse)
    assert fine is not coarse
    assert fine is evaluation._prepare(sparse,1.,model)
    dense=compute_minimum_curvature([(i,0,0) for i in range(5)])
    coarse=evaluation._prepare(dense,10.,model)
    assert evaluation._fine_preparation(dense,1.,model,coarse) is coarse
    assert evaluation._fine_preparation(dense,.5,model,coarse) is not coarse


@pytest.mark.parametrize('seed',range(8))
def test_shared_continuous_index_preserves_long_sparse_degenerate_segment_results(seed):
    from app.tasks.anticollision.continuous_distance import centerline_minimum_distance
    rng=np.random.default_rng(seed)
    a=np.cumsum(rng.normal(size=(12,3))*100,axis=0)
    b=np.cumsum(rng.normal(size=(23,3))*100,axis=0);b[4]=b[3]
    expected=centerline_minimum_distance(a,b)
    geometry=collision_policy.prepare_neighbor_geometry(b)
    actual=centerline_minimum_distance(a,b,neighbor_geometry=geometry)
    assert actual==expected
    tree=geometry.vertex_tree
    assert centerline_minimum_distance(a,b,neighbor_geometry=geometry)==expected
    assert geometry.vertex_tree is tree
