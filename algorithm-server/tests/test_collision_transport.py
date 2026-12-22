"""Wire de-duplication must preserve every result and release completed flights."""
import concurrent.futures
import json
import threading
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app import main
from app.schemas import CollisionNetworkInput
from app.shared.trajectory.min_curvature import canonical_stations,compute_minimum_curvature


def request_data():
    survey={'stations':[{'md':0,'inclination':0,'azimuth':0},{'md':30,'inclination':5,'azimuth':359}]}
    return dict(reference_well_id=1,reference_survey_version_id=101,reference=survey,
                neighbors=[dict(survey,well_id=2,survey_version_id=102,origin_east=20)])


def test_http_has_one_complete_profile_and_no_retained_response(monkeypatch):
    profile=[{'md':i,'sf':1.25} for i in range(2500)]
    pair=dict(neighbor_survey_version_id=102,min_distance=20.,profile=profile)
    result=dict(results=[pair],pairs=[pair],nearest_pair=pair,elapsed_seconds=.02)
    monkeypatch.setattr(main,'_compute_collision_network',lambda _:result)
    monkeypatch.delenv('DRILLING_SERVICE_TOKEN',raising=False)
    response=TestClient(main.app).post('/api/algorithm/anti-collision/network-scan',json=request_data())
    assert response.status_code==200
    body=response.json()
    assert body['results']==[pair]
    assert body['nearest_pair']==dict(neighbor_survey_version_id=102,min_distance=20.)
    assert 'pairs' not in body
    assert len(response.content)<len(json.dumps(result))*.4
    assert not main._collision_flights
    assert result['nearest_pair']['profile']==profile  # no mutation of kernel output


def test_concurrent_identical_work_is_shared_but_later_versions_are_not_retained(monkeypatch):
    entered=threading.Event();finish=threading.Event();count=[]
    def compute(_):
        count.append(1);entered.set();assert finish.wait(3)
        return dict(results=[],pairs=[],nearest_pair=None)
    monkeypatch.setattr(main,'_compute_collision_network',compute)
    payload=CollisionNetworkInput(**request_data())
    with concurrent.futures.ThreadPoolExecutor(2) as executor:
        first=executor.submit(main.anti_collision_network,payload)
        assert entered.wait(3)
        # Release only after the follower has reached future.result().
        original=main.Future.result;waiting=threading.Event()
        def observed(self,*a,**kw):waiting.set();return original(self,*a,**kw)
        monkeypatch.setattr(main.Future,'result',observed)
        second=executor.submit(main.anti_collision_network,payload)
        assert waiting.wait(3);finish.set()
        a,b=first.result(),second.result()
    assert len(count)==1 and a==b and a is not b
    assert not main._collision_flights
    main.anti_collision_network(payload)
    assert len(count)==2 and not main._collision_flights


def test_failed_work_does_not_leak_futures(monkeypatch):
    def compute(_):raise ValueError('invalid trajectory')
    monkeypatch.setattr(main,'_compute_collision_network',compute)
    with pytest.raises(ValueError):main.anti_collision_network(CollisionNetworkInput(**request_data()))
    assert not main._collision_flights


def test_live_request_does_not_join_identical_yielding_background_flight(monkeypatch):
    from app.shared import collision_priority
    entered,finish=threading.Event(),threading.Event()
    def compute(_):
        if not collision_priority.is_live():
            entered.set();assert finish.wait(3)
        return dict(results=[],pairs=[],nearest_pair=None)
    monkeypatch.setattr(main,'_compute_collision_network',compute)
    monkeypatch.delenv('DRILLING_SERVICE_TOKEN',raising=False)
    with TestClient(main.app) as client,concurrent.futures.ThreadPoolExecutor(2) as executor:
        background=executor.submit(client.post,'/api/algorithm/anti-collision/network-scan',json=request_data())
        try:
            assert entered.wait(2)
            live=executor.submit(client.post,'/api/algorithm/anti-collision/network-scan',json=request_data(),headers={'X-Collision-Priority':'live'})
            assert live.result(2).status_code==200
            assert not background.done()
        finally:finish.set()
        assert background.result(2).status_code==200
    assert not main._collision_flights


def test_canonical_vector_read_matches_interval_geometry_and_preserves_stored_coordinates():
    records=[{'md':i*5,'inclination':min(90,i*.9),'azimuth':(358+i*.2)%360} for i in range(120)]
    original=compute_minimum_curvature(records,(100,200,-50))
    stored=[s.to_dict() for s in original]
    for row in stored:row['north']+=.01
    actual=canonical_stations(stored)
    np.testing.assert_allclose([s.curvature for s in actual],[s.curvature for s in original],rtol=1e-10,atol=1e-14)
    np.testing.assert_allclose([s.dogleg_angle for s in actual],[s.dogleg_angle for s in original],atol=1e-12)
    assert [s.north for s in actual]==[s['north'] for s in stored]
    for invalid in ([stored[0],stored[0]],[dict(stored[0],north=float('nan'))]):
        with pytest.raises(ValueError):canonical_stations(invalid)


def test_planning_review_alias_transport_is_lossless_and_negotiated(monkeypatch):
    import io
    import orjson
    from starlette.requests import Request
    from app.shared import collision_client
    from app.tasks.anticollision import planning_api
    pair=dict(neighbor_well_id=2,neighbor_survey_version_id=102,min_distance=20.,
              profile=[dict(md=i,sf=3.,center_distance=20.,extra={'method':'normal_plane'}) for i in range(2500)],
              scan_methods=[{'method':method,'status':'COMPLETED'} for method in ('closest','normal_plane','horizontal_plane')])
    result=dict(results=[pair],pairs=[pair],nearest_pair=pair,failed_pairs=[],minimum_sf=3.,
                screening={'retained':True},scope='新增再规划段')
    monkeypatch.setattr(planning_api,'scan_network',lambda *args,**kwargs:result)
    monkeypatch.setattr(planning_api,'planned_interval',lambda value,start:value)
    payload=dict(neighbors=[],start_md=100.,reference=[],step=1.,error_model={})
    original=planning_api.review(payload).body
    request=Request({'type':'http','headers':[(b'x-collision-profile-references',b'1')]})
    encoded=planning_api.review(payload,request).body
    assert len(encoded)<len(original)*.4
    assert 'pairs' not in orjson.loads(encoded)
    assert result['nearest_pair']['profile'] is pair['profile']
    def respond(request,**kwargs):
        assert request.get_header('X-collision-profile-references')=='1'
        return io.BytesIO(encoded)
    monkeypatch.setattr(collision_client.urllib.request,'urlopen',respond)
    monkeypatch.setenv('DRILLING_COLLISION_URL','http://127.0.0.1:8000')
    decoded=collision_client._request('planning/review',payload)
    assert decoded==orjson.loads(original)
    assert decoded['pairs'] is decoded['results']
    assert decoded['nearest_pair']['profile'] is decoded['results'][0]['profile']
