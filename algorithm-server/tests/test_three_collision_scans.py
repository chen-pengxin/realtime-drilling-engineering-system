from dataclasses import replace
import numpy as np
import pytest
from app.tasks.anticollision.collision_policy import scan_policy
from app.tasks.anticollision.evaluation import ErrorModelConfig, scan_pair
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def test_all_scan_metrics_take_worst_sf_at_each_station():
    md=np.array([20.,80.]);p=np.array([[0.,0.,20.],[0.,0.,80.]])
    u={'model':'constant_covariance','radius_m':np.array([2.,2.]),'covariance_nev_m2':np.array([np.eye(3)*4]*2)}
    args=(md,p,np.array([30.,30.]),np.array([0.,0.]),u,(np.array([0.,100.]),np.array([[10.,0.,0.],[110.,0.,100.]]),u))
    policy=ErrorModelConfig(radius_method='pedal_curve',distance_method='all')
    combined=scan_policy(*args,policy)
    individual=[row for method in ('closest','normal_plane','horizontal_plane') for row in scan_policy(*args,replace(policy,distance_method=method))]
    assert len(combined)==len(individual)
    for row in combined:
        assert np.linalg.norm(np.array(row['reference_point'])-row['neighbor_point'])==pytest.approx(row['center_distance'])
    metrics=scan_policy(*args,policy,metrics_only=True)
    for m,sf in zip(metrics['md'],metrics['sf']):
        assert sf==min(row['sf'] for row in individual if row['md']==m)
    distances={method:min(row['center_distance'] for row in combined if row['distance_method']==method) for method in ('closest','normal_plane','horizontal_plane')}
    assert distances['closest']<distances['normal_plane']<distances['horizontal_plane']


def test_combined_summary_keeps_continuous_closest_point_and_both_depths(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'three.sqlite'))
    ref=compute_minimum_curvature([dict(md=m,inclination=90,azimuth=0) for m in (0,37,100)])
    other=compute_minimum_curvature([dict(md=m,inclination=90,azimuth=90) for m in (0,100)],(37.,-42.,3.))
    result=scan_pair(ref,other,step=10,error_model=ErrorModelConfig(distance_method='all')).to_dict()
    assert result['min_distance']==pytest.approx(3.,abs=.02)
    assert result['reference_md']==pytest.approx(37.,abs=.02)
    assert result['neighbor_md']==pytest.approx(42.,abs=.02)
    methods={m['method']:m for m in result['scan_methods']}
    assert methods['horizontal_plane']['status']=='NO_INTERSECTION'
    assert methods['normal_plane']['status']=='COMPLETED'
    assert methods['closest']['min_distance']==result['min_distance']
    assert result['min_distance']==min(m['min_distance'] for m in methods.values() if m['status']=='COMPLETED')
    assert {r['distance_method'] for r in result['profile']}=={'closest','normal_plane'}


def test_planning_validates_all_three_methods_without_losing_history(tmp_path,monkeypatch):
    from app.tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState, Target, plan_trajectory
    from app.shared.trajectory.min_curvature import minimum_curvature_increment
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'planning.sqlite'))
    history=compute_minimum_curvature([(0,20,0),(10,20,0)])
    last=history[-1]
    delta=minimum_curvature_increment(60,20,0,20,0)[0]
    neighbor=compute_minimum_curvature([(0,20,0),(100,20,0)],origin=(0,100,0))
    result=plan_trajectory(SteeringState(last.md,last.north,last.east,last.tvd,20,0),
        Target(north=last.north+delta[0],east=delta[1],tvd=last.tvd+delta[2]),
        constraints=PlanningConstraints(error_model=ErrorModelConfig(distance_method='all')),
        history=history,obstacles=[neighbor],native_options={'trajectory_mode':'straight-arc','n_segments':2},max_iterations=80).to_dict()
    network=result['collision_evaluation']
    assert not network['failed_pairs']
    assert len(result['segments'])==2
    assert result['trajectory'][0]['md']==pytest.approx(last.md)
    assert all(b['md']>a['md'] for a,b in zip(result['trajectory'],result['trajectory'][1:]))
    assert network['pairs']
    pair=network['pairs'][0]
    assert {m['method'] for m in pair['scan_methods']}=={'closest','normal_plane','horizontal_plane'}
    assert pair['sf']>=1.5


def test_optimizer_rejects_dangerous_scan_even_when_later_method_is_safe(monkeypatch):
    from types import SimpleNamespace
    from app.tasks.replanning import planning_policy
    from app.tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState
    constraints=PlanningConstraints(error_model=ErrorModelConfig(distance_method='all'))
    neighbor=compute_minimum_curvature([(0,0,0),(10,0,0)],origin=(100,0,0))
    engine=SimpleNamespace(offset_step=1,stations_per_arc=1,scalar_radius_mode=True,
        threshold=1.5,neighbors=[{'name':'neighbor'}],centerline_details=lambda e:[],
        centerline_threshold=5,centerline_buffer=0,centerline_scale=5)
    engine.settings={};engine.screening=True
    problem=SimpleNamespace(engine=engine,n=1,arc_segment_model='minimum_curvature')
    monkeypatch.setattr(planning_policy,'path_at',lambda problem,e,q:(np.column_stack((q*0,q*0,q)),q*0,q*0))
    monkeypatch.setattr(planning_policy,'calculate_uncertainty',lambda *args:{})
    class Session:
        def __init__(self,*args,**kwargs):pass
        def evaluate(self,*args,**kwargs):return {'pairs':[[{'md':0.,'sf':.5},{'md':10.,'sf':2.},{'md':0.,'sf':5.},{'md':10.,'sf':9.}]],'centers':[]}
    monkeypatch.setattr(planning_policy,'CollisionSession',Session)
    planning_policy.install_policy(problem,constraints,SteeringState(0,0,0,0,0,0),[neighbor],None,None)
    result=engine.evaluate({'physical':np.array([[0.,0.,10.]]),'records':[]})
    assert result['minimum_sf']==.5
    assert result['sf_g'][0]<0
    assert result['profiles'][0]['minimum_sf'].tolist()==[.5,2.]


def test_cached_method_does_not_hold_writer_lock_during_next_scan(tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from app.tasks.anticollision.evaluation import _cache
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'parallel.sqlite'))
    first=_cache()
    try:
        first.execute("INSERT INTO scan_block VALUES('closest','{}',0)")
        def other_well():
            second=_cache()
            try:
                second.execute('PRAGMA busy_timeout=100')
                second.execute("INSERT INTO scan_block VALUES('other-well','{}',0)")
                return second.execute('SELECT COUNT(*) FROM scan_block').fetchone()[0]
            finally:second.close()
        with ThreadPoolExecutor(max_workers=1) as executor:
            assert executor.submit(other_well).result(timeout=2)==2
    finally:first.close()
