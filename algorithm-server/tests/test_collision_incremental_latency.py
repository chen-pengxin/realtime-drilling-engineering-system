"""Appends reuse exact prior geometry/covariance, including a shared absolute grid."""
import copy
import numpy as np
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
