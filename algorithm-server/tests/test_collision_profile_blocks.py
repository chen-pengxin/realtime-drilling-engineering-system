import copy
import pytest
from app.main import _compute_collision_network
from app.schemas import CollisionNetworkInput
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def fixture():
    records=[{'md':md,'inclination':min(md/12,45),'azimuth':30+md/100} for md in range(0,241,10)]
    reference={'stations':[s.to_dict() for s in compute_minimum_curvature(records)],'canonical_coordinates':True}
    neighbors=[dict(stations=[s.to_dict() for s in compute_minimum_curvature(records,(0,offset,0))],canonical_coordinates=True,well_id=i+2,survey_version_id=i+102) for i,offset in enumerate((4,15,80))]
    return dict(reference_well_id=1,reference_survey_version_id=101,reference=reference,neighbors=neighbors,step=1.)


def restore(pair,blocks):
    points={row['md']:row for block in pair['profile_blocks'] for row in blocks[block['key']]}
    return sorted(points.values(),key=lambda r:r['md'])


@pytest.mark.parametrize('radius',['auto','pedal_curve'])
def test_append_edit_and_rule_change_reconstruct_exact_full_history(tmp_path,monkeypatch,radius):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    payload=fixture();payload['error_model']={'radius_method':radius}
    blocks={};known=[]
    for change in ('initial','append','edit','threshold'):
        if change=='append':
            last=payload['reference']['stations'][-1]
            rows=compute_minimum_curvature([last,dict(last,md=last['md']+1)],tuple(last[k] for k in ('north','east','tvd')))
            payload['reference']['stations'].append(rows[-1].to_dict())
        elif change=='edit':
            # A corrected azimuth changes covariance and downstream dependencies.
            rows=copy.deepcopy(payload['reference']['stations']);rows[5]['azimuth']+=2
            payload['reference']['stations']=[s.to_dict() for s in compute_minimum_curvature(rows)]
        elif change=='threshold':payload['thresholds']={'red_sf':10,'orange_sf':15,'yellow_sf':25}
        full=_compute_collision_network(CollisionNetworkInput(**payload))
        incremental=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=known))
        blocks.update({row['key']:row['payload'] for row in incremental['profile_block_data']})
        known=[b['key'] for pair in incremental['results'] for b in pair['profile_blocks']]
        assert incremental['minimum_sf']==full['minimum_sf']
        assert incremental['min_distance']==full['min_distance']
        assert incremental['risk_level']==full['risk_level']
        for a,b in zip(incremental['results'],full['results']):
            assert restore(a,blocks)==b['profile']
            assert a['profile_count']==len(b['profile'])
            assert a['risk_segments']==b['risk_segments']
        if change=='append':assert len(incremental['profile_block_data'])==len(payload['neighbors'])


def test_missing_known_block_is_resent_and_future_points_remain_for_alarm(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    payload=fixture();last=payload['reference']['stations'][-1]
    rows=compute_minimum_curvature([last,dict(last,md=last['md']+25)],tuple(last[k] for k in ('north','east','tvd')))
    payload['reference']['stations'].append(dict(rows[-1].to_dict(),predicted=True,source='TRAINED_MODEL'))
    full=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks'))
    known=[b['key'] for pair in full['results'] for b in pair['profile_blocks']]
    repeated=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=known[:-1]))
    assert len(repeated['profile_block_data'])==1
    for a,b in zip(repeated['results'],full['results']):
        assert a['profile']==b['profile']
        assert a['profile'][0]['md']==last['md']
        assert a['profile'][-1]['md']==last['md']+25
