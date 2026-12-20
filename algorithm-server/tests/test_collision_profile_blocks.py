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
    points={(row['md'],row.get('distance_method','closest')):row for block in pair['profile_blocks'] for row in blocks[block['key']]}
    return sorted(points.values(),key=lambda r:(r['md'],r.get('distance_method','closest')))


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


def test_summary_cache_requires_exact_input_and_all_persisted_blocks(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    payload=fixture()
    first=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks'))
    known=[b['key'] for p in first['results'] for b in p['profile_blocks']]
    hit=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=known))
    assert hit['reused_network'] is True
    assert hit['minimum_sf']==first['minimum_sf']
    hit['results'][0]['sf']=-1
    assert _compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=known))['results'][0]['sf']>=0
    missing=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=known[:-1]))
    assert not missing.get('reused_network')
    assert len(missing['profile_block_data'])==1
    changed=copy.deepcopy(payload);changed['neighbors'][0]['stations'][1]['east']+=1
    assert not _compute_collision_network(CollisionNetworkInput(**changed,profile_mode='blocks',known_profile_blocks=known)).get('reused_network')
    changed=copy.deepcopy(payload);changed['thresholds']={'red_distance':500}
    assert not _compute_collision_network(CollisionNetworkInput(**changed,profile_mode='blocks',known_profile_blocks=known)).get('reused_network')


@pytest.mark.parametrize('persisted',[False,True])
def test_missing_local_profiles_are_recomputed_from_exact_inputs(tmp_path,monkeypatch,persisted):
    import sqlite3
    from app.tasks.anticollision import network_cache
    cache=tmp_path/'evicted.sqlite3'
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(cache))
    monkeypatch.setattr(network_cache,'read',lambda *args:None)
    payload=fixture()
    first=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks'))
    blocks={row['key']:row['payload'] for row in first['profile_block_data']}
    expected_profiles={pair['neighbor_survey_version_id']:restore(pair,blocks) for pair in first['results']}
    with sqlite3.connect(cache) as db:
        assert db.execute('SELECT COUNT(*) FROM scan_block_summary').fetchone()[0]>0
        db.execute('DELETE FROM scan_block')
    recovered=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks',known_profile_blocks=list(blocks) if persisted else []))
    assert recovered['status']=='COMPLETED'
    assert not recovered['failed_pairs']
    blocks.update({row['key']:row['payload'] for row in recovered['profile_block_data']})
    for actual,expected in zip(recovered['results'],first['results']):
        assert restore(actual,blocks)==expected_profiles[actual['neighbor_survey_version_id']]
        for key in ('sf','min_distance','risk_segments','profile_count'):
            assert actual[key]==expected[key]
    assert recovered['incremental']['recomputed_blocks']>0


def test_wire_profiles_are_losslessly_mysql_compress_compatible(tmp_path,monkeypatch):
    import base64,json,struct,zlib
    from app.main import anti_collision_network
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    payload=CollisionNetworkInput(**fixture(),profile_mode='blocks')
    expected=_compute_collision_network(payload)
    wire=json.loads(anti_collision_network(payload,object()).body)
    blocks={b['key']:b['payload'] for b in expected['profile_block_data']}
    assert len(wire['profile_block_data'])==len(blocks)>0
    for row in wire['profile_block_data']:
        compressed=base64.b64decode(row['compressed_payload'])
        raw=zlib.decompress(compressed[4:])
        assert struct.unpack('<I',compressed[:4])[0]==len(raw)
        payload=json.loads(raw)
        if isinstance(payload,dict):
            assert payload['format']=='collision-columns-1'
            decoded=[{} for _ in range(payload['count'])]
            for name,column in payload['columns'].items():
                entries=enumerate(column) if isinstance(column,list) else zip(column['i'],column['v'])
                for i,value in entries:
                    decoded[i][name]=value
        else:
            decoded=payload
        assert decoded==blocks[row['key']]
        import orjson
        assert len(compressed)<=len(zlib.compress(orjson.dumps(blocks[row['key']]),1))+5


def test_compressed_neighbor_transport_has_identical_full_evaluation(tmp_path,monkeypatch):
    import base64,struct,zlib
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'wire.sqlite3'))
    payload=fixture()
    original=_compute_collision_network(CollisionNetworkInput(**payload))
    for neighbor in payload['neighbors']:
        raw=b''.join(struct.pack('<6d',*(r[k] for k in ('md','inclination','azimuth','north','east','tvd'))) for r in neighbor.pop('stations'))
        neighbor['geometry_f64le_zlib']=base64.b64encode(zlib.compress(raw,1)).decode()
    compressed=_compute_collision_network(CollisionNetworkInput(**payload))
    for a,b in zip(compressed['results'],original['results']):
        assert {k:v for k,v in a.items() if k!='incremental'}=={k:v for k,v in b.items() if k!='incremental'}
    for key in ('minimum_sf','min_distance','risk_level'):
        assert compressed[key]==original[key]
