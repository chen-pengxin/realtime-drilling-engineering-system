import json,time
from types import SimpleNamespace
import numpy as np
import pytest
from app.service_roles import owns,restrict
from app.tasks.anticollision.collision_policy import scan_policy
from app.tasks.anticollision.evaluation import ErrorModelConfig
from app.domain.training import TrainingManager

@pytest.mark.parametrize('seed',range(8))
def test_spatial_index_matches_exhaustive_segments_with_long_and_degenerate_spans(seed):
    rng=np.random.default_rng(seed)
    offsets=np.cumsum(rng.normal(size=(80,3))*100,axis=0)
    offsets[30]=[100000.,-100000.,400.];offsets[31]=[-100000.,100000.,400.]
    offsets[45]=offsets[44]
    points=rng.normal(size=(35,3))*100
    md=np.arange(len(points),dtype=float);nmd=np.arange(len(offsets),dtype=float)
    u={'model':'constant_covariance','radius_m':np.ones(len(points))}
    nu={'model':'constant_covariance','radius_m':np.ones(len(offsets))}
    rows=scan_policy(md,points,np.zeros(len(md)),np.zeros(len(md)),u,(nmd,offsets,nu),ErrorModelConfig(radius_method='major_axis',distance_method='closest'))
    a=offsets[:-1];v=np.diff(offsets,axis=0);l2=np.einsum('ij,ij->i',v,v)
    for p,row in zip(points,rows):
        t=np.clip(np.einsum('ij,ij->i',p-a,v)/np.maximum(l2,1e-30),0,1)
        d=np.linalg.norm(a+t[:,None]*v-p,axis=1)
        assert row['center_distance']==pytest.approx(d.min(),abs=1e-8)
        assert row['neighbor_md']==pytest.approx(np.argmin(d)+t[np.argmin(d)],abs=1e-8)

@pytest.mark.parametrize('role,path',[('parsing','/internal/sources/inspect'),('connector','/internal/connectors/read'),('prediction','/api/algorithm/infer'),('training','/api/algorithm/train/start'),('planning','/api/algorithm/trajectory-plan/solve'),('collision','/api/algorithm/anti-collision/network-scan')])
def test_independent_role_exposes_only_owned_contract(role,path,monkeypatch):
    from app.service_roles import ROLES
    for other in ROLES-{'all'}:assert owns(path,other)==(role==other)
    monkeypatch.setenv('DRILLING_SERVICE_ROLE',role)
    app=SimpleNamespace(router=SimpleNamespace(routes=[SimpleNamespace(path=p) for p in ['/health',path,'/unknown']]),openapi_schema={})
    restrict(app)
    assert [r.path for r in app.router.routes]==['/health',path]


@pytest.mark.parametrize('role',['parsing','connector','prediction','training','planning','collision'])
def test_each_independent_service_keeps_authenticated_runtime_sync(role,monkeypatch):
    monkeypatch.setenv('DRILLING_SERVICE_ROLE',role)
    app=SimpleNamespace(router=SimpleNamespace(routes=[SimpleNamespace(path=p) for p in
        ['/health','/internal/runtime-config','/unowned']]),openapi_schema={})
    restrict(app)
    assert [r.path for r in app.router.routes]==['/health','/internal/runtime-config']

@pytest.mark.parametrize('role',['parsing','connector','prediction','training','planning','collision'])
def test_experiment_reset_is_available_only_to_runtime_owners(role,monkeypatch):
    monkeypatch.setenv('DRILLING_SERVICE_ROLE',role)
    app=SimpleNamespace(router=SimpleNamespace(routes=[SimpleNamespace(path='/internal/experiments/reset-runtime')]),openapi_schema={})
    restrict(app)
    assert bool(app.router.routes)==(role in {'collision','prediction'})

def worker(tmp_path,monkeypatch):
    for key in ['TRAIN_TEMPLATE_ROOT','TRAIN_DATA_ROOT']:monkeypatch.setenv(key,str(tmp_path))
    monkeypatch.setenv('MODEL_ROOT',str(tmp_path/'models'))
    monkeypatch.setenv('TRAINING_STATE_FILE',str(tmp_path/'tasks.json'))
    monkeypatch.setenv('DRILLING_SERVICE_ROLE','training')
    for key in ['REDIS_URL','TASK_CALLBACK_URL']:monkeypatch.delenv(key,raising=False)
    (tmp_path/'data.csv').write_text('md,inclination,azimuth\n0,0,0\n10,1,2\n')
    return TrainingManager()

def test_training_idempotent_retry_and_restart_do_not_spawn_twice(tmp_path,monkeypatch):
    m=worker(tmp_path,monkeypatch)
    (tmp_path/'fit.py').write_text("import time;time.sleep(.05)")
    a=m.start('fit.py','data.csv','cpu',{},7,idempotency_key='batch-1')
    b=m.start('fit.py','data.csv','cpu',{},7,idempotency_key='batch-1')
    assert a is b
    with pytest.raises(ValueError,match='不同输入'):m.start('fit.py','data.csv','cpu',{'epochs':2},7,idempotency_key='batch-1')
    deadline=time.monotonic()+5
    while a.status in {'QUEUED','RUNNING'} and time.monotonic()<deadline:time.sleep(.02)
    m.close();recovered=TrainingManager()
    c=recovered.start('fit.py','data.csv','cpu',{},7,idempotency_key='batch-1')
    assert c.task_id==a.task_id and len(recovered.tasks)==1
    recovered.close()

def test_silent_training_process_has_wall_clock_timeout(tmp_path,monkeypatch):
    m=worker(tmp_path,monkeypatch)
    (tmp_path/'hang.py').write_text('import time;time.sleep(30)')
    t=m.start('hang.py','data.csv','cpu',{'maximum_runtime_seconds':1},7,idempotency_key='timeout')
    deadline=time.monotonic()+5
    while t.status in {'QUEUED','RUNNING'} and time.monotonic()<deadline:time.sleep(.02)
    assert t.status=='FAILED'
    assert '最大运行时长' in t.error
    assert t._process is None
    m.close()

def test_non_training_roles_cannot_overwrite_training_state(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SERVICE_ROLE','prediction')
    monkeypatch.setenv('TRAINING_STATE_FILE',str(tmp_path/'do-not-write.json'))
    for key in ['TRAIN_TEMPLATE_ROOT','TRAIN_DATA_ROOT','MODEL_ROOT']:monkeypatch.setenv(key,str(tmp_path))
    m=TrainingManager();assert m.state_file is None;m.close()
    assert not (tmp_path/'do-not-write.json').exists()

@pytest.mark.parametrize('diameter_profiles',[False,True])
def test_vectorized_traditional_policy_matches_an_independent_scalar_calculation(diameter_profiles):
    from app.tasks.anticollision.collision_policy import scan_policy
    rng=np.random.default_rng(29);md=np.arange(279,dtype=float);nmd=np.arange(91,dtype=float)
    points=rng.normal(size=(len(md),3))*30;offsets=rng.normal(size=(len(nmd),3))*30
    matrix=rng.normal(size=(len(md),3,3));cov=matrix@np.swapaxes(matrix,1,2)
    nm=rng.normal(size=(len(nmd),3,3));nc=nm@np.swapaxes(nm,1,2)
    u={'model':'iscwsa_rev0','covariance_nev_m2':cov,'radius_m':np.sqrt(np.linalg.eigvalsh(cov)[:,-1])}
    nu={'model':'iscwsa_rev0','covariance_nev_m2':nc,'radius_m':np.sqrt(np.linalg.eigvalsh(nc)[:,-1])}
    nu['station_tangents']=np.column_stack((np.cos(nmd/20.),np.sin(nmd/20.),np.zeros_like(nmd)))
    if diameter_profiles:
        u['diameter_profile']=np.array([[10.,.3],[50.,.5]])
        nu['diameter_profile']=np.array([[10.,.6],[80.,.8]])
    inc=rng.uniform(0,180,len(md));azi=rng.uniform(0,360,len(md))
    model=ErrorModelConfig(sf_calculation_method='traditional',distance_method='closest',k=2.,reference_diameter_m=.2,neighbor_diameter_m=.4)
    rows=scan_policy(md,points,inc,azi,u,(nmd,offsets,nu),model)
    metrics=scan_policy(md,points,inc,azi,u,(nmd,offsets,nu),model,metrics_only=True)
    assert len(rows)==len(md)
    np.testing.assert_allclose(metrics['sf'],[row['sf'] for row in rows],atol=1e-12)

    def major(c,t):
        # Two-dimensional covariance, using independent QR construction.
        basis=np.linalg.qr(np.column_stack((t,np.eye(3))),mode='complete')[0][:,1:]
        return np.sqrt(np.linalg.eigvalsh(basis.T@c@basis)[-1])

    for i,row in enumerate(rows):
        dogleg,azimuth=np.deg2rad([inc[i],azi[i]])
        direction=np.array([np.sin(dogleg)*np.cos(azimuth),np.sin(dogleg)*np.sin(azimuth),np.cos(dogleg)])
        candidates=[]
        for j,(left,right) in enumerate(zip(offsets,offsets[1:])):
            chord=right-left
            f=np.clip((points[i]-left)@chord/(chord@chord),0.,1.)
            candidates.append((np.linalg.norm(points[i]-left-f*chord),j,f,chord))
        distance,j,f,chord=min(candidates,key=lambda r:r[0]); matched=j+f
        neighbor_direction=np.array([np.cos(matched/20.),np.sin(matched/20.),0.])
        ra,rb=major(cov[i],direction),major((1.-f)*nc[j]+f*nc[j+1],neighbor_direction)
        assert row['neighbor_md']==pytest.approx(matched)
        assert row['reference_radius']==pytest.approx(ra)
        assert row['neighbor_radius']==pytest.approx(rb)
        assert row['sf']==pytest.approx(distance/(2.*(ra+rb)))
        da=.3+(i-10.)*.005 if diameter_profiles and 10<=i<=50 else .2
        db=.6+(matched-10.)*.2/70 if diameter_profiles and 10<=matched<=80 else .4
        assert row['physical_clearance']==pytest.approx(distance-(da+db)/2.)

@pytest.mark.parametrize('seed',range(10))
def test_continuous_midpoint_bound_matches_native_exhaustive_geometry(seed):
    from app.tasks.anticollision.continuous_distance import centerline_minimum_distance
    from wellpath.anticollision.methods.center_distance import centerline_minimum_distance as native
    rng=np.random.default_rng(seed);a=rng.normal(size=(25,3))*20;b=rng.normal(size=(37,3))*20
    a[4]=a[3];b[6]=b[5];b[10]=[100000,-100000,0];b[11]=[-100000,100000,0]
    expected=native(a,b,screening=False);actual=centerline_minimum_distance(a,b)
    assert actual['distance_m']==pytest.approx(expected['distance_m'],abs=1e-9)
    assert np.linalg.norm(np.array(actual['point_a_m'])-actual['point_b_m'])==pytest.approx(actual['distance_m'])
