"""The evaluation domain stays incremental even with completely empty caches."""
import copy
import numpy as np
import pytest
from app.main import _compute_collision_network
from app.schemas import CollisionNetworkInput
from app.tasks.anticollision import collision_policy, evaluation
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def request():
    rows=[dict(md=float(md),inclination=min(md/8,40),azimuth=35.) for md in range(0,251,10)]
    def survey(offset):
        return dict(stations=[s.to_dict() for s in compute_minimum_curvature(rows,(0,offset,0))],canonical_coordinates=True)
    return dict(reference_well_id=1,reference_survey_version_id=101,reference=survey(0),
                neighbors=[dict(survey(offset),well_id=i+2,survey_version_id=i+102) for i,offset in enumerate((4.,20.,60.))],step=1.)


@pytest.mark.parametrize('start',[230.,237.125])
def test_cold_delta_never_scans_old_md_and_preserves_full_history_uncertainty(tmp_path,monkeypatch,start):
    x=request();observed=[];scan=collision_policy.scan_policy
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'empty-delta.sqlite3'))
    def watch(md,*args,**kwargs):
        observed.append(np.array(md));return scan(md,*args,**kwargs)
    monkeypatch.setattr(collision_policy,'scan_policy',watch)
    delta=_compute_collision_network(CollisionNetworkInput(**x,evaluation_from_md=start))
    assert delta['status']=='COMPLETED' and not delta['failed_pairs']
    assert observed and all(a[0]==pytest.approx(start) and a[-1]==250. for a in observed)
    assert all(r['from_md']>=start for r in delta['recomputed_md_ranges'])
    assert not delta['reused_md_ranges'], 'an empty cache must not be needed for incremental correctness'
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'empty-full.sqlite3'))
    full=_compute_collision_network(CollisionNetworkInput(**x,evaluation_checkpoints_md=[start]))
    for actual,complete in zip(delta['results'],full['results']):
        expected=[r for r in complete['profile'] if r['md']>=start]
        assert actual['profile']==expected
        assert actual['uncertainty_origin_md']==complete['uncertainty_origin_md']
        assert actual['uncertainty_origin_md']['reference']==0.
        assert actual['sf']==min(r['sf'] for r in expected if r['sf'] is not None)


def test_sparse_append_retains_bridge_and_only_transfers_new_profiles(tmp_path,monkeypatch):
    x=request();x['profile_mode']='blocks'
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'baseline.sqlite3'))
    baseline=_compute_collision_network(CollisionNetworkInput(**x))
    last=copy.deepcopy(x['reference']['stations'][-1])
    end=compute_minimum_curvature([last,dict(last,md=257.4,inclination=38)],tuple(last[k] for k in ('north','east','tvd')))[-1]
    x['reference']['stations'].append(end.to_dict())
    x['known_profile_blocks']=[b['key'] for b in baseline['profile_block_data']]
    # All caches are cold, including propagated survey preparation.
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'append.sqlite3'))
    with evaluation._prepared_lock:
        evaluation._prepared_cache.clear();evaluation._prepared_bytes=0
    actual=_compute_collision_network(CollisionNetworkInput(**x,evaluation_from_md=250.))
    assert actual['status']=='COMPLETED'
    assert actual['profile_block_data']
    for b in actual['profile_block_data']:
        assert min(r['md'] for r in b['payload'])==250.
        assert max(r['md'] for r in b['payload'])==257.4
    for pair in actual['results']:
        assert pair['profile_blocks'][0]['from_md']==250.
        assert pair['profile_blocks'][-1]['to_md']==257.4
        assert pair['profile'][0]['md']==257.4, 'current-bit evidence is still sent for alarms'
        assert {b['md'] for b in pair['profile_boundary_keys']}=={250.,257.4}
