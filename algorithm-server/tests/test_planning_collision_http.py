"""Real HTTP process boundary and failure behavior, using independent test data."""
from dataclasses import replace
import os
import subprocess
import sys
import socket
import time
import urllib.request
from pathlib import Path
import orjson
import numpy as np
import pytest
from app.shared import collision_client
from app.shared.numeric_wire import encode,decode
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from app.tasks.anticollision.collision_policy import scan_policy
from app.tasks.anticollision.evaluation import ErrorModelConfig


def test_wire_keeps_all_float_bits_and_rejects_invalid_sizes():
    values=np.array([0.,-0.,np.inf,-np.inf,1e-280,5030000.123456789])
    np.testing.assert_array_equal(decode(encode(values)).view('u8'),values.view('u8'))
    value=encode(values);value['shape']=[1]
    with pytest.raises(ValueError):decode(value)


@pytest.mark.parametrize('radius',['major_axis','pedal_curve','ecou','ellipsoid_distance'])
def test_remote_constraints_use_existing_collision_kernel(radius):
    neighbor=compute_minimum_curvature([(0,0,0),(30,0,0)],origin=(10.,0.,0.))
    md=np.array([0.,10.,20.]);p=np.column_stack([md*0,md*0,md]);inc=azi=np.zeros(3)
    u=dict(model='constant_covariance',radius_m=np.ones(3),covariance_nev_m2=np.array([np.eye(3)]*3))
    policy=ErrorModelConfig(model_version='constant_covariance',radius_method=radius,distance_method='all',
        settings={'uncertainty_model':{'type':'constant_covariance','cov_nev_m2':np.eye(3).tolist()}})
    session=collision_client.CollisionSession([neighbor],1.,policy)
    from app.tasks.anticollision.evaluation import _prepare
    nmd,np_,_,_,nu=_prepare(neighbor,1.,policy)
    try:
        actual=session.evaluate(md,p,inc,azi,u)
        expected=scan_policy(md,p,inc,azi,u,(nmd,np_,nu),policy,metrics_only=True)
        np.testing.assert_allclose(actual['pairs'][0]['sf'],expected['sf'],rtol=1e-12,atol=1e-12)
        # A restart/eviction produces 409. Client recreates the same immutable
        # input context rather than evaluating locally or changing neighbors.
        collision_client._request('planning/release',{'context':session.context})
        np.testing.assert_allclose(session.evaluate(md,p,inc,azi,u)['pairs'][0]['sf'],expected['sf'],rtol=1e-12,atol=1e-12)
    finally:session.close()


def test_unavailable_service_cannot_return_feasible_or_fall_back(monkeypatch):
    monkeypatch.setenv('DRILLING_SERVICE_ROLE','planning')
    monkeypatch.delenv('DRILLING_COLLISION_URL')
    with pytest.raises(RuntimeError,match='必须配置'):collision_client._request('planning/context',{})
    monkeypatch.setenv('DRILLING_COLLISION_URL','http://127.0.0.1:1')
    with pytest.raises(RuntimeError,match='不能确认'):collision_client._request('planning/context',{})


def test_scene_network_uses_existing_compressed_neighbor_contract():
    from app.tasks.anticollision.evaluation import scan_network
    reference=compute_minimum_curvature([(0,20,0),(30,20,0),(60,20,0)])
    neighbor=compute_minimum_curvature([(i,20+i*.01,0) for i in range(101)],origin=(0,100,0))
    policy=ErrorModelConfig(radius_method='major_axis',distance_method='all')
    actual=collision_client.scan_network(reference,[(2,20,neighbor)],1.,policy,evaluation_from_md=0.)
    expected=scan_network(reference,[(2,20,neighbor)],1.,policy,evaluation_from_md=0.)
    assert actual['status']=='COMPLETED' and actual['neighbor_count']==1
    assert actual['minimum_sf']==expected['minimum_sf']
    assert actual['min_distance']==expected['min_distance']
    assert actual['results'][0]['profile']==expected['results'][0]['profile']
    assert actual['results'][0]['scan_methods']==expected['results'][0]['scan_methods']


@pytest.mark.parametrize('status',[403,409,422])
def test_review_retains_service_validation_and_conflict_status(monkeypatch,status):
    import io
    def invalid(*args,**kwargs):
        raise urllib.error.HTTPError('http://127.0.0.1/test',status,'validation',{},io.BytesIO(b'{"detail":"invalid input"}'))
    monkeypatch.setattr(urllib.request,'urlopen',invalid)
    with pytest.raises(collision_client.CollisionServiceError) as error:
        collision_client._request('planning/review-network',{})
    assert error.value.status_code==status
    assert error.value.detail=='invalid input'


def test_parallel_clients_share_service_without_changing_results():
    from concurrent.futures import ThreadPoolExecutor
    neighbor=compute_minimum_curvature([(0,0,0),(100,0,0)],origin=(10,0,0))
    md=np.arange(100.);p=np.column_stack([md*0,md*0,md])
    u=dict(model='constant_covariance',radius_m=np.ones(len(md)))
    def run(index):
        session=collision_client.CollisionSession([neighbor],1,ErrorModelConfig(radius_method='major_axis'))
        try:return session.evaluate(md,p,md*0,md*0,u)['pairs'][0]['sf']
        finally:session.close()
    with ThreadPoolExecutor(6) as executor:results=list(executor.map(run,range(6)))
    for result in results[1:]:np.testing.assert_array_equal(result,results[0])


@pytest.mark.parametrize('native',[False,True])
@pytest.mark.parametrize('geometry',['minimum_curvature','constant_toolface'])
def test_legacy_remote_adapter_preserves_existing_engine(native,geometry,monkeypatch):
    from app.tasks.replanning import trajectory_planning as tp,planning_policy
    from wellpath.planning.geometry_problem import WellControlProblem
    from wellpath.anticollision.uncertainty import interpolate_cov
    from wellpath.anticollision.methods.separation_factor import pointwise_separation_minimum
    from wellpath.planning.replanning_problem import path_at,Profiler
    history=compute_minimum_curvature([(0,30,0),(10,30,0)])
    neighbor=compute_minimum_curvature([(0,30,0),(200,30,0)],origin=(0,30,0))
    last=history[-1];captured={}
    class Captured(Exception):pass
    def capture(problem,*args):captured['problem']=problem;raise Captured()
    monkeypatch.setattr(tp,'direction_closure_initial',capture)
    if not native:monkeypatch.setattr(tp,'_native_local_plan',lambda *args,**kwargs:None)
    constraints=tp.PlanningConstraints(error_model=ErrorModelConfig(
        radius_method='legacy',distance_method='closest',sf_formula_model='sfs'))
    with pytest.raises(Captured):
        tp.plan_trajectory(tp.SteeringState(last.md,last.north,last.east,last.tvd,30,0),
            tp.Target(north=35,east=0,tvd=60),constraints,obstacles=[neighbor],history=history,
            native_options={'trajectory_mode':'arc-straight','n_segments':3,'arc_segment_model':geometry},random_seed=42)
    problem=captured['problem'];z=problem.pack(np.array([[2.,20.,30.],[0.,0.,30.],[2.,-20.,30.]]))
    e=WellControlProblem.evaluate(problem,z)
    if not native:
        from wellpath.planning.problem import PlanningProblem
        expected_engine=PlanningProblem(problem.cfg).engine
        try:
            for factor,refine in [(1,False),(4,True)]:
                expected=expected_engine.evaluate(e,factor,refine)
                actual=problem.engine.evaluate(e,factor,refine)
                for key in ('sf_g','centerline_g','minimum_sf','minimum_centerline_distance_lower_bound_m'):
                    np.testing.assert_allclose(actual[key],expected[key],rtol=1e-12,atol=1e-12)
        finally:problem._collision_session.close()
    else:
        # Dense reference uses the original pointwise SF and continuous
        # centerline kernels on exactly the same original neighbor grid.
        try:
            actual=problem.final_verify(z)
            md=actual['md'];points,_,_=path_at(problem,e,md-problem.start_md)
            covariance=problem.uncertainty(e)
            cov=interpolate_cov(covariance['md'],covariance['cov'],md)
            radius=np.sqrt(np.maximum(np.linalg.eigvalsh(cov)[:,-1],0))
            other=problem.data['neighbors'][0]['scan']
            expected=pointwise_separation_minimum(points,other['positions'],ra=radius,rb=other['radius'],k=problem.k,block_rows=128,block_columns=128,sf_method='major_axis_sum')
            np.testing.assert_allclose(actual['profiles'][0]['minimum_sf'],expected['minimum_by_a'],rtol=1e-12,atol=1e-12)
            np.testing.assert_array_equal(actual['profiles'][0]['matching_index'],expected['offset_indices_by_a'])
            assert actual['check']['minimum_sf']==pytest.approx(expected['minimum_sf'],rel=1e-12)
            sagitta=float(np.max(np.deg2rad(e['physical'][:,0])/30)/8*problem.settings['final_scan_step_m']**2)
            center=problem.offsets_dense[0].minimum(points,sagitta,Profiler())
            assert actual['check']['minimum_centerline_distance_m']==pytest.approx(center['distance_lower_bound_m'],abs=1e-12)
            summary=collision_client.native_summary(actual,problem.data['neighbors'],[(8,80)])
            assert summary['pairs'][0]['neighbor_survey_version_id']==80
            assert all(row['sf'] is not None for row in summary['pairs'][0]['profile'])
            assert summary['minimum_sf']==pytest.approx(expected['minimum_sf'],rel=1e-12)
            from scipy.spatial import cKDTree
            ranking_points=np.asarray([points[:12],points[5:17]])
            radii=problem.data['neighbors'][0]['opt']['radius']
            tree=cKDTree(problem.data['neighbors'][0]['opt']['positions'])
            scores=[]
            for nominal in ranking_points:
                distance,ids=tree.query(nominal,k=min(8,len(radii)))
                scores.append(float(np.min(distance/np.maximum(.5+radii[ids],1e-12))))
            np.testing.assert_array_equal(problem._collision_session.score_candidates(ranking_points,.5),scores)
        finally:problem._collision_session.close()


def test_proxy_review_reserves_planning_capacity_and_release_is_independent():
    from app.shared.concurrency import WorkAdmission,lane_for,_DEFAULTS
    controller=WorkAdmission({**_DEFAULTS,'collision':1})
    assert controller.acquire(lane_for('/api/algorithm/trajectory-plan/collision-review'))
    assert controller.acquire(lane_for('/api/algorithm/anti-collision/planning/review-network'))
    assert controller.acquire(lane_for('/api/algorithm/anti-collision/planning/release'))
    assert not controller.acquire('collision')


def test_candidate_ranking_normalizes_list_batches_to_numeric_array(monkeypatch):
    session=collision_client.CollisionSession([],1.,ErrorModelConfig())
    observed={}
    def rank(path,payload):
        observed['path']=path
        observed['points']=payload['points']
        return {'scores':[1.]}
    monkeypatch.setattr(session,'_context_request',rank)
    scores=session.score_candidates([[[1,2,3],[4,5,6]]],.5)
    assert scores==[1.]
    assert observed['path']=='rank'
    assert isinstance(observed['points'],np.ndarray)
    assert observed['points'].dtype==np.dtype(float)
    assert observed['points'].shape==(1,2,3)


def test_independent_planning_process_calls_collision_role(collision_http_service,tmp_path):
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    address=f'http://127.0.0.1:{port}'
    env={**os.environ,'DRILLING_SERVICE_ROLE':'planning','DRILLING_SERVICE_TOKEN':'','TRAINING_STATE_FILE':'','TRAINING_QUEUE_ENABLED':'false',
         'DRILLING_SCAN_CACHE':str(tmp_path/'planning-scan.sqlite3'),'PREDICTION_STATE_FILE':str(tmp_path/'prediction.json')}
    log=(tmp_path/'planning.log').open('w')
    # This fixture sends one solver job. Bound only its isolated resident
    # process pools; use every normal numerical constraint and HTTP endpoint.
    # Do not warm the operator's complete workstation pool for a unit fixture.
    bootstrap=("from app.shared.runtime_configuration import adopt_worker_values; "
               "adopt_worker_values({'planning.workers':1,'planning.raceWorkers':1}); "
               f"import uvicorn; uvicorn.run('app.main:app',host='127.0.0.1',port={port})")
    from app.shared import subprocess_safe
    process=subprocess_safe.Popen([sys.executable,'-c',bootstrap],cwd=Path(__file__).resolve().parents[1],env=env,stdout=log,stderr=log)
    try:
        deadline=time.monotonic()+45
        while True:
            try:
                with urllib.request.urlopen(address+'/health',timeout=1) as response:
                    if response.status==200:break
            except OSError:pass
            if process.poll() is not None or time.monotonic()>deadline:pytest.fail((tmp_path/'planning.log').read_text())
            time.sleep(.05)
        # Both role filters must enforce independent ownership.
        with urllib.request.urlopen(address+'/openapi.json') as response:planning_paths=orjson.loads(response.read())['paths']
        with urllib.request.urlopen(collision_http_service+'/openapi.json') as response:collision_paths=orjson.loads(response.read())['paths']
        assert '/api/algorithm/anti-collision/planning/evaluate' not in planning_paths
        assert '/api/algorithm/trajectory-plan/solve' not in collision_paths
        assert '/api/algorithm/anti-collision/planning/evaluate' in collision_paths
        history=compute_minimum_curvature([(0,20,0),(10,20,0)])
        neighbor=compute_minimum_curvature([(0,20,0),(100,20,0)],origin=(0,100,0))
        end=compute_minimum_curvature([(0,20,0),(60,20,0)])[-1]
        last=history[-1]
        payload=dict(start_md=last.md,start_north=last.north,start_east=last.east,start_tvd=last.tvd,start_inclination=20,start_azimuth=0,
            target=dict(north=last.north+end.north,east=0,tvd=last.tvd+end.tvd),solver='SLSQP',max_iterations=1,random_seed=42,
            execution_timeout_seconds=30,history={'canonical_coordinates':True,'stations':[s.to_dict() for s in history]},
            obstacles=[{'canonical_coordinates':True,'stations':[s.to_dict() for s in neighbor]}],
            native_options={'trajectory_mode':'straight-arc','n_segments':2,'design_adjustment':True})
        request=urllib.request.Request(address+'/api/algorithm/trajectory-plan/solve',data=orjson.dumps(payload,option=orjson.OPT_SERIALIZE_NUMPY),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=40) as response:result=orjson.loads(response.read())
        assert result['feasible_solution'],result
        assert result['solver_metadata']['constraint_audit']['feasible']
        assert result['collision_evaluation']['status']=='COMPLETED'
        assert result['collision_evaluation']['pairs']
        review_rows=[s.to_dict() for s in history]+[{k:r[k] for k in ('md','inclination','azimuth','north','east','tvd')} for r in result['trajectory'] if r['md']>last.md+1e-8]
        review=dict(reference_well_id=1,reference_survey_version_id=10,
            reference={'canonical_coordinates':True,'stations':review_rows},
            neighbors=[{'well_id':2,'survey_version_id':20,'canonical_coordinates':True,'stations':[s.to_dict() for s in neighbor]}],
            start_md=last.md,step=1,error_model={'distance_method':'all'})
        request=urllib.request.Request(address+'/api/algorithm/trajectory-plan/collision-review',data=orjson.dumps(review,option=orjson.OPT_SERIALIZE_NUMPY),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=10) as response:reviewed=orjson.loads(response.read())
        assert reviewed['status']=='COMPLETED'
        assert reviewed['results'][0]['neighbor_survey_version_id']==20
        assert reviewed['results'][0]['profile']
        review['reference']['stations']=[s.to_dict() for s in history]
        request=urllib.request.Request(address+'/api/algorithm/trajectory-plan/collision-review',data=orjson.dumps(review,option=orjson.OPT_SERIALIZE_NUMPY),headers={'Content-Type':'application/json'})
        with pytest.raises(urllib.error.HTTPError) as invalid:
            urllib.request.urlopen(request,timeout=10)
        assert invalid.value.code==422
    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()


def test_identical_neighbor_contexts_share_preparation_and_release_independently():
    neighbor=compute_minimum_curvature([(0,0,0),(30,0,0)],origin=(10.,0.,0.))
    policy=ErrorModelConfig(radius_method='major_axis')
    sessions=[collision_client.CollisionSession([neighbor],1.,policy) for _ in range(2)]
    md=np.array([0.,10.,20.]);points=np.column_stack([md*0,md*0,md])
    u=dict(model='constant_covariance',radius_m=np.ones(3))
    try:
        first=sessions[0].evaluate(md,points,md*0,md*0,u)
        other=sessions[1].evaluate(md,points,md*0,md*0,u)
        assert sessions[0].context==sessions[1].context
        assert not first['cache_hit'] and other['cache_hit']
        moved=sessions[1].evaluate(md,points+[1,0,0],md*0,md*0,u)
        assert not moved['cache_hit']
        assert not np.array_equal(moved['pairs'][0]['sf'],first['pairs'][0]['sf'])
        changed=sessions[1].evaluate(md,points,md*0,md*0,{**u,'radius_m':np.ones(3)*2})
        assert not changed['cache_hit']
        assert not np.array_equal(changed['pairs'][0]['sf'],first['pairs'][0]['sf'])
        dense=sessions[1].evaluate(md,points,md*0,md*0,u,dense=True)
        assert not dense['cache_hit']
        key=sessions[1].context
        sessions[0].close()
        again=sessions[1].evaluate(md,points,md*0,md*0,u)
        assert sessions[1].context==key
        np.testing.assert_array_equal(first['pairs'][0]['sf'],other['pairs'][0]['sf'])
        np.testing.assert_array_equal(first['pairs'][0]['sf'],again['pairs'][0]['sf'])
    finally:
        for session in sessions:session.close()


def test_concurrent_context_preparation_calculates_once_and_cleans_failed_flights(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    from app.tasks.anticollision import planning_api as api
    monkeypatch.setattr(api,'_contexts',api.OrderedDict())
    monkeypatch.setattr(api,'_preparing',{})
    started,joined,finish=threading.Event(),threading.Event(),threading.Event()
    calls=[];original=api._prepare
    def prepare(*args):
        calls.append(1);started.set();assert finish.wait(3)
        return original(*args)
    monkeypatch.setattr(api,'_prepare',prepare)
    original_result=api.Future.result
    def wait(self,*args,**kwargs):
        joined.set();return original_result(self,*args,**kwargs)
    monkeypatch.setattr(api.Future,'result',wait)
    neighbor=compute_minimum_curvature([(0,0,0),(30,0,0)],origin=(10,0,0))
    session=collision_client.CollisionSession([neighbor],1.,ErrorModelConfig())
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(api.prepare,session.payload)
        assert started.wait(2)
        second=pool.submit(api.prepare,session.payload)
        assert joined.wait(2);finish.set()
        a,b=first.result(3),second.result(3)
    assert a==b and len(calls)==1 and not api._preparing
    assert api._contexts[a['context']]['leases']==2
    api.release(a);assert a['context'] in api._contexts
    api.release(b);assert not api._contexts
    def invalid(*args):raise ValueError('invalid survey')
    monkeypatch.setattr(api,'_prepare',invalid)
    with pytest.raises(ValueError,match='invalid survey'):api.prepare(session.payload)
    assert not api._preparing and not api._contexts
