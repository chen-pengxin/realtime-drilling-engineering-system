import math
from dataclasses import replace
import pytest
from pydantic import ValidationError
from app.schemas import PlanningInput
from app.shared.trajectory.min_curvature import SurveyStation, compute_minimum_curvature
from app.tasks.anticollision.evaluation import ErrorModelConfig
from app.tasks.replanning.drilling_response import segment_guidance, audit_result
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
    assert r['status'] == 'SUCCESS' and r['feasible_solution'] and r['solver_converged']
    assert r['segments'][0]['sliding_ratio'] is None
    assert r['segments'][0]['composite_ratio'] is None
    assert r['segments'][0]['constraint_status'] == 'PASS'
    assert 'constraint_violations' not in r
    assert r['drilling_response_audit']['passed'] is False


def test_straight_is_full_composite_independently_of_arc_responses():
    c=PlanningConstraints(sliding_curvature_deg_per_30m=5,composite_curvature_deg_per_30m=1)
    guidance=segment_guidance(0,120,c,straight=True)
    assert guidance['sliding_ratio']==0 and guidance['composite_ratio']==1
    assert guidance['composite_length_m']==120
    assert guidance['achieved_curvature_deg_per_30m']==0
    assert guidance['drilling_ratio_status']=='PASS'


@pytest.mark.parametrize('key', ['sliding_curvature_deg_per_30m','composite_curvature_deg_per_30m'])
@pytest.mark.parametrize('bad', [None,-1,float('nan'),float('inf')])
def test_api_rejects_invalid_capacity(key,bad):
    with pytest.raises(ValidationError):
        PlanningInput(start_md=0,start_north=0,start_east=0,start_tvd=0,
                      start_inclination=30,start_azimuth=0,target={'north':10,'east':0,'tvd':10},**{key:bad})


@pytest.mark.parametrize('with_neighbors',[False,True])
@pytest.mark.parametrize('radius_method',['legacy','major_axis'])
def test_real_solver_geometry_is_independent_of_post_planning_response(with_neighbors,radius_method):
    history=compute_minimum_curvature([(0,20,0),(100,30,0)])
    tie=history[-1]
    end=compute_minimum_curvature([(0,30,0),(100,40,0)],origin=(tie.north,tie.east,tie.tvd))[-1]
    c=PlanningConstraints(max_dogleg_deg_per_30m=10,sliding_curvature_deg_per_30m=5,
        composite_curvature_deg_per_30m=1,min_segment_length=99.99,max_segment_length=100.01,
        scan_step=5,target_tolerance_m=.01,error_model=ErrorModelConfig(radius_method=radius_method))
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
    assert r['solver_metadata']['configuration']['default_segment_bounds']['dls_deg_per_30m'] == [0,10]
    assert r['drilling_response_audit']['stage']=='POST_PLANNING'
    # Changing response settings must leave the geometric optimization unchanged.
    other=plan_trajectory(SteeringState(tie.md,tie.north,tie.east,tie.tvd,tie.inclination,tie.azimuth),
        Target(north=end.north,east=end.east,tvd=end.tvd),replace(c,sliding_curvature_deg_per_30m=10,composite_curvature_deg_per_30m=4),
        history=history,obstacles=neighbors,native_options={'trajectory_mode':'arc','n_segments':1},
        target_inclination=40,target_azimuth=0,max_iterations=100).to_dict()
    assert other['feasible_solution'] and other['status']==r['status']
    assert other['segments'][0]['dogleg']==pytest.approx(segment['dogleg'],abs=1e-9)
    assert other['total_length']==pytest.approx(r['total_length'],abs=1e-9)
    assert not other['drilling_response_audit']['passed']
    assert other['segments'][0]['sliding_ratio'] is None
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


def test_default_capacity_straight_has_full_composite_guidance_and_passes_audit():
    c=PlanningConstraints()
    assert (c.sliding_curvature_deg_per_30m,c.composite_curvature_deg_per_30m)==(10,1)
    payload={'segments':[{'segment':1,'type':'直线','dogleg':0,'length_m':300}]}
    audit_result(payload,c)
    assert payload['drilling_response_audit']['passed']
    assert payload['segments'][0]['composite_length_m']==300
    assert payload['segments'][0]['sliding_length_m']==0


@pytest.mark.parametrize('distance_method',['closest','horizontal_plane','normal_plane'])
@pytest.mark.parametrize('radius_method',['major_axis','pedal_curve','ecou'])
def test_configured_dense_review_rejects_near_parallel_neighbor(tmp_path,monkeypatch,distance_method,radius_method):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'near.sqlite3'))
    history=compute_minimum_curvature([(0,20,0),(100,30,0)])
    tie=history[-1]
    end=compute_minimum_curvature([(0,30,0),(100,40,0)],origin=(tie.north,tie.east,tie.tvd))[-1]
    neighbor=compute_minimum_curvature([(0,20,0),(100,30,0),(200,40,0)],origin=(0,1,0))
    c=PlanningConstraints(max_dogleg_deg_per_30m=10,min_segment_length=99.99,max_segment_length=100.01,
        scan_step=1,target_tolerance_m=.01,error_model=ErrorModelConfig(radius_method=radius_method,distance_method=distance_method))
    r=plan_trajectory(SteeringState(tie.md,tie.north,tie.east,tie.tvd,tie.inclination,tie.azimuth),
        Target(north=end.north,east=end.east,tvd=end.tvd),c,history=history,obstacles=[neighbor],
        native_options={'trajectory_mode':'arc','n_segments':1,'solver':{'initial_search_attempts':1,'max_seconds_per_run':2,'feasibility_max_nfev':20}},
        target_inclination=40,target_azimuth=0,max_iterations=10).to_dict()
    assert not r['feasible_solution']
    assert r['status']!='SUCCESS'
