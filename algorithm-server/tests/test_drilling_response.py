import math
from dataclasses import replace
import pytest
from pydantic import ValidationError
from app.schemas import PlanningInput
from app.shared.trajectory.min_curvature import SurveyStation, compute_minimum_curvature
from app.tasks.anticollision.evaluation import ErrorModelConfig
from app.tasks.replanning.drilling_response import configure_bounds, segment_guidance, audit_result
from app.tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState, Target, plan_trajectory


@pytest.mark.parametrize('target,expected', [(1, 0), (2, .25), (3, .5), (5, 1)])
def test_weighted_response_reproduces_required_curvature_and_length(target, expected):
    c = PlanningConstraints(sliding_curvature_deg_per_30m=5, composite_curvature_deg_per_30m=1)
    r = segment_guidance(target, 120, c)
    assert r['sliding_ratio'] == pytest.approx(expected)
    assert r['sliding_ratio'] + r['composite_ratio'] == pytest.approx(1)
    assert r['sliding_length_m'] + r['composite_length_m'] == pytest.approx(120)
    assert (r['sliding_length_m']*5 + r['composite_length_m']*1)/120 == pytest.approx(target)
    assert r['drilling_ratio_status'] == 'PASS'


def test_reversed_equal_and_zero_responses_have_defined_results():
    c = PlanningConstraints(sliding_curvature_deg_per_30m=1, composite_curvature_deg_per_30m=5)
    assert segment_guidance(2, 100, c)['sliding_ratio'] == pytest.approx(.75)
    for k in (0, 3):
        equal = replace(c, sliding_curvature_deg_per_30m=k, composite_curvature_deg_per_30m=k)
        r = segment_guidance(k, 100, equal)
        assert r['sliding_ratio'] == 0 and r['composite_ratio'] == 1
        assert r['drilling_ratio_unique'] is False
        assert segment_guidance(k+1, 100, equal)['sliding_ratio'] is None


@pytest.mark.parametrize('target', [0, 6, float('nan')])
def test_unachievable_response_never_clips_to_a_false_feasible_ratio(target):
    c = PlanningConstraints(sliding_curvature_deg_per_30m=5, composite_curvature_deg_per_30m=1)
    r = {'status':'SUCCESS','feasible_solution':True,'solver_converged':True,
         'segments':[{'segment':1,'dogleg':target,'length_m':100,'constraint_status':'PASS'}]}
    audit_result(r,c)
    assert r['status'] == 'INFEASIBLE' and not r['feasible_solution']
    assert r['segments'][0]['sliding_ratio'] is None
    assert r['segments'][0]['composite_ratio'] is None
    assert r['segments'][0]['constraint_status'] == 'FAIL'
    assert r['drilling_response_audit']['passed'] is False


def test_capacity_bounds_intersect_segment_constraints_and_reject_straight_conflict():
    c=PlanningConstraints(sliding_curvature_deg_per_30m=5,composite_curvature_deg_per_30m=1)
    cfg={'n_segments':2,'trajectory_mode':'arc','default_segment_bounds':{'dls_deg_per_30m':[0,10]},
         'segment_bounds':[{'dls_deg_per_30m':[0,3]},{'dls_deg_per_30m':[2,8]}]}
    configure_bounds(cfg,c)
    assert [r['dls_deg_per_30m'] for r in cfg['segment_bounds']] == [[1,3],[2,5]]
    cfg['trajectory_mode']='straight-arc'
    with pytest.raises(ValueError,match='直线段.*无交集'):
        configure_bounds(cfg,c)


@pytest.mark.parametrize('key', ['sliding_curvature_deg_per_30m','composite_curvature_deg_per_30m'])
@pytest.mark.parametrize('bad', [None,-1,float('nan'),float('inf')])
def test_api_rejects_invalid_capacity(key,bad):
    with pytest.raises(ValidationError):
        PlanningInput(start_md=0,start_north=0,start_east=0,start_tvd=0,
                      start_inclination=30,start_azimuth=0,target={'north':10,'east':0,'tvd':10},**{key:bad})


@pytest.mark.parametrize('with_neighbors',[False,True])
def test_real_solver_constrains_capacity_and_returns_weighted_drilling_lengths(with_neighbors):
    history=compute_minimum_curvature([(0,20,0),(100,30,0)])
    tie=history[-1]
    end=compute_minimum_curvature([(0,30,0),(100,40,0)],origin=(tie.north,tie.east,tie.tvd))[-1]
    c=PlanningConstraints(max_dogleg_deg_per_30m=10,sliding_curvature_deg_per_30m=5,
        composite_curvature_deg_per_30m=1,min_segment_length=99.99,max_segment_length=100.01,
        scan_step=5,target_tolerance_m=.01,error_model=ErrorModelConfig(radius_method='legacy'))
    neighbors=[compute_minimum_curvature([(0,20,0),(300,40,0)],origin=(0,1000,0))] if with_neighbors else []
    r=plan_trajectory(SteeringState(tie.md,tie.north,tie.east,tie.tvd,tie.inclination,tie.azimuth),
        Target(north=end.north,east=end.east,tvd=end.tvd),c,history=history,obstacles=neighbors,
        native_options={'trajectory_mode':'arc','n_segments':1},target_inclination=40,target_azimuth=0,
        max_iterations=100).to_dict()
    assert r['feasible_solution'],r.get('constraint_violations')
    segment=r['segments'][0]
    assert 1 <= segment['dogleg'] <= 5
    assert segment['dogleg'] == pytest.approx(3,abs=.01)
    assert segment['sliding_ratio'] == pytest.approx(.5,abs=.003)
    assert segment['achieved_curvature_deg_per_30m'] == pytest.approx(segment['dogleg'])
    assert segment['sliding_length_m']+segment['composite_length_m'] == pytest.approx(segment['length_m'])
    assert r['drilling_response_audit']['passed']
    assert r['solver_metadata']['configuration']['segment_bounds'][0]['dls_deg_per_30m'] == [1,5]
    assert ('ReplanningProblem' in r['solver_metadata']['engine']) == with_neighbors


def test_automatic_scene_selects_its_own_response_and_worker_retains_it():
    from app.tasks.replanning.scenarios import resolve
    p=dict(start_md=100,start_north=0,start_east=0,start_tvd=100,start_inclination=30,start_azimuth=0,
        target={'north':100,'east':0,'tvd':200},native_options={'trajectory_mode':'arc','n_segments':1,
        'design_adjustment':True,'scene_selection':'AUTO','scenario_profiles':{
        'DEVIATION':{'slidingCurvatureDegPer30m':5,'compositeCurvatureDegPer30m':1,
        'nativeOptions':{'trajectory_mode':'arc','n_segments':1}}}})
    selected,_=resolve(p)
    assert selected.sliding_curvature_deg_per_30m == 5
    assert selected.composite_curvature_deg_per_30m == 1
    again,_=resolve(selected.model_dump())
    assert again.model_dump() == selected.model_dump()


def test_equal_zero_capacity_solves_vertical_straight_without_division_by_zero():
    c=PlanningConstraints(sliding_curvature_deg_per_30m=0,composite_curvature_deg_per_30m=0,
                          max_segment_length=1000,scan_step=30)
    r=plan_trajectory(SteeringState(0,0,0,0,0,0),Target(tvd=600),c,
        native_options={'surface_start':True,'initial_vertical_minimum_m':300,
                        'trajectory_mode':'straight-arc','n_segments':1},
        target_inclination=0,target_azimuth=0,max_iterations=50).to_dict()
    assert r['feasible_solution']
    assert r['segments'][0]['sliding_ratio']==0
    assert r['segments'][0]['composite_ratio']==1
    assert r['segments'][0]['drilling_ratio_unique'] is False
