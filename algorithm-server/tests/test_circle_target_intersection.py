"""Circle targeting uses a forward tangent/plane intersection and page tolerance."""
import math

import numpy as np
import pytest
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from app.tasks.replanning.diagnostics import candidate_snapshot, constraint_details
from app.tasks.replanning.rate_constraints import install as install_rates
from app.tasks.replanning.standard_constraints import audit_result
from app.tasks.replanning.target_regions import circle_audit, install, plane_intersection, ray_hit
from app.tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState, Target, plan_trajectory
from wellpath.planning.problem import PlanningProblem


def circle(**overrides):
    return Target(kind='CIRCLE', north=100., east=0., tvd=100., radius_m=10., **overrides)


def problem_at_tangent_target(*, tolerance=.5, east=.3, inclination=45., rate_limit=None):
    target=circle()
    cfg={
        'trajectory_mode':'straight-arc', 'n_segments':1,
        'start':{'position_m':[0,east,0], 'inclination_deg':inclination, 'azimuth_deg':0},
        'target':{'position_m':[100,0,100], 'inclination_deg':45, 'azimuth_deg':0,
                  'position_mode':'sphere', 'position_tolerance_m':tolerance,
                  'inclination_tolerance_deg':.5, 'azimuth_tolerance_deg':.5},
        'default_segment_bounds':{'dls_deg_per_30m':[0,6], 'start_toolface_deg':[-180,180], 'length_m':[3,160]},
        'inclination_bounds_deg':[1e-6,179.999999],
        'max_dls_deg_per_30m':6,
        'iscwsa':{'neighbors':[], 'planned':{}},
    }
    problem=PlanningProblem(cfg)
    problem._diagnostic_start_md=0.
    if rate_limit is not None:
        install_rates(problem,PlanningConstraints(max_inclination_rate_deg_per_30m=rate_limit))
    return problem,target,problem.pack([[0,0,math.sqrt(20000)]])


def test_endpoint_geometry_and_constraints_remain_and_entry_is_added():
    problem,target,z=problem_at_tangent_target(rate_limit=1.)
    cached=problem.evaluate(z);old_g=cached['g'].copy();old_p=cached['p'].copy()
    install(problem,target,.5)
    e=problem.evaluate(z)
    assert problem.check(z,dense=True)['feasible']
    assert e['position_error']==pytest.approx(old_p-problem.pt)
    assert e['terminal_position_error']==pytest.approx(old_p-problem.pt)
    assert e['entry_position_error']==pytest.approx([0,.3,0],abs=1e-12)
    assert e['p']==pytest.approx(old_p)
    assert e['g'][:-3]==pytest.approx(old_g)
    assert cached['g']==pytest.approx(old_g)
    assert problem.evaluate(z)['g']==pytest.approx(e['g'])
    snapshot=candidate_snapshot(problem,z,problem.check(z))
    final={'trajectory':snapshot['trajectory'],'feasible_solution':True}
    audit_result(final,target,{},.5)
    assert snapshot['target_position_audit']==final['target_position_audit']
    assert final['target_position_audit']['passed']
    assert final['target_error']==pytest.approx(.3)
    assert final['terminal_error']==pytest.approx(.3)
    assert not snapshot['verification_complete'] and not snapshot['feasible_solution']
    details=constraint_details(problem,z,problem.check(z))
    for code in ('TARGET_INTERSECTION_DISTANCE','TARGET_DISTANCE'):
        row=next(r for r in details if r['code']==code)
        assert row['limit']==.5 and row['actual']==pytest.approx(.3) and row['passed'] and row['relation']=='<'


def test_entry_near_center_does_not_accept_a_far_finite_endpoint():
    problem,target,_=problem_at_tangent_target()
    z=problem.pack([[0,0,20]])
    before=problem.evaluate(z)['g'].copy()
    install(problem,target,.5)
    check=problem.check(z)
    assert check['entry_distance_m']==pytest.approx(.3)
    assert check['terminal_distance_m']>100
    assert not check['feasible']
    assert problem.evaluate(z)['g'][:-3]==pytest.approx(before)
    snap=candidate_snapshot(problem,z,check)
    assert not snap['target_position_audit']['passed']
    result={'trajectory':snap['trajectory'],'feasible_solution':True}
    audit_result(result,target,{},.5)
    assert not result['feasible_solution']
    assert any('轨迹终点与靶点' in text for text in result['constraint_violations'])


@pytest.mark.parametrize('east,tolerance,passed',[(.5,.5,False),(.500001,.5,False),(.7,.8,True),(.7,.6,False)])
def test_page_tolerance_boundary_is_shared_by_engine_and_final_audit(east,tolerance,passed):
    problem,target,z=problem_at_tangent_target(east=east,tolerance=tolerance)
    install(problem,target,tolerance)
    assert problem.check(z)['feasible'] is passed
    snap=candidate_snapshot(problem,z,problem.check(z))
    assert snap['target_position_audit']['passed'] is passed
    assert snap['target_error']==pytest.approx(east)


def test_endpoint_near_centre_can_miss_on_its_forward_tangent():
    target=Target(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=100)
    row={'md':100,'north':0,'east':0,'tvd':99.9,'inclination':89,'azimuth':0}
    audit=circle_audit(row,target,.5)
    assert abs(row['tvd']-target.tvd)<.5
    assert audit['intersection_distance_m']==pytest.approx(.1*math.tan(math.radians(89)))
    result={'trajectory':[row],'feasible_solution':True,'constraint_audit':{'feasible':True},
            'solver_metadata':{'constraint_audit':{'feasible':True}}}
    audit_result(result,target,{},.5)
    assert not result['feasible_solution'] and not result['constraint_audit']['feasible']
    assert not result['solver_metadata']['constraint_audit']['feasible']
    assert result['stop_reason']=='FINAL_CONSTRAINT_REVIEW_FAILED'


@pytest.mark.parametrize('start,direction,status',[
    ([0,0,101],[0,0,1],'BEHIND'),
    ([0,0,99.9995],[1,0,0],'PARALLEL'),
    ([0,0,0],[0,0,0],'INVALID_DIRECTION'),
])
def test_invalid_forward_hits_do_not_use_legacy_plane_tolerance(start,direction,status):
    target=Target(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=100,plane_tolerance_m=1)
    assert plane_intersection(start,direction,target)['status']==status
    assert not ray_hit(start,direction,target,.5)


def test_coplanar_and_inclined_planes_and_radius_are_not_extra_distance_limits():
    target=Target(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=.01)
    assert ray_hit([-10,.4,100],[2,0,0],target,.5)
    assert not ray_hit([10,.4,100],[1,0,0],target,.5)
    inclined=Target(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=100,dip_angle=45,dip_direction=0)
    hit=plane_intersection([.2,0,99],[0,0,1],inclined)
    assert hit['point']==pytest.approx([.2,0,100.2])
    assert hit['distance_m']==pytest.approx(math.sqrt(.08))


def test_reported_well_uses_projected_distance_at_absolute_coordinates():
    target=Target(kind='CIRCLE',north=4999008.741201,east=5025991,tvd=2353.571445,radius_m=9.009085)
    row=dict(md=2848.5073297135104,north=4999008.212472183,east=5025996.735323621,
             tvd=2353.57018328828,inclination=67.1818870287694,azimuth=201.80298036396948)
    audit=circle_audit(row,target,.5)
    assert audit['intersection_distance_m']==pytest.approx(5.75879052339,abs=1e-8)
    assert audit['extension_m']==pytest.approx(.0032534527,abs=1e-8)
    assert not audit['passed'] and audit['maximum_distance_m']==.5


def test_grazing_tangent_does_not_amplify_absolute_coordinate_roundoff():
    target=Target(kind='CIRCLE',north=2277395.999182,east=7363081.286210,tvd=2085.063219)
    start=np.array([target.north,target.east,np.nextafter(target.tvd,math.inf)])
    hit=plane_intersection(start,[1,0,1e-5],target)
    assert hit['status']=='INTERSECTION' and hit['extension_m']==0.
    start[2]=target.tvd+1e-5
    assert plane_intersection(start,[1,0,1e-5],target)['status']=='BEHIND'


def test_circle_position_does_not_override_terminal_attitude_or_segment_bounds():
    problem,target,z=problem_at_tangent_target()
    install(problem,target,.5)
    assert problem.check(z)['feasible']
    problem.angle_tol[:]=.001
    problem.cfg['target']['inclination_deg']=46
    problem._cache_z=None
    assert not problem.check(z)['feasible']
    problem.cfg['target']['inclination_deg']=45
    problem._cache_z=None
    assert not problem.check(np.array([-.01]))['feasible']


@pytest.mark.parametrize('solver',['SLSQP','SLSQP_ECI'])
@pytest.mark.parametrize('native',[False,True])
@pytest.mark.parametrize('tolerance,miss',[(.5,.2),(.8,.7)])
def test_real_solver_and_native_final_scan_share_circle_tolerance(solver,native,tolerance,miss):
    history=compute_minimum_curvature([(0,45,0),(20,45,0)])
    start=history[-1]
    target=Target(kind='CIRCLE',north=100,east=miss,tvd=100,radius_m=.01)
    obstacle=compute_minimum_curvature([(0,45,0),(200,45,0)],origin=(0,100,0))
    result=plan_trajectory(
        SteeringState(start.md,start.north,start.east,start.tvd,45,0),target,
        PlanningConstraints(min_segment_length=3,max_segment_length=160,target_tolerance_m=tolerance,
                            max_inclination_rate_deg_per_30m=1,max_azimuth_rate_deg_per_30m=1),
        solver=solver,history=history if native else None,obstacles=[obstacle] if native else [],
        target_inclination=45,target_azimuth=0,max_iterations=50,
        native_options={'trajectory_mode':'straight-arc','n_segments':1,
                        'target_position_method':'TARGET_PLANE_DEVIATIONS',
                        'target_deviation_limits_m':[.0001,.0001,.0001],
                        'solver':{'initial_search_attempts':1,'feasibility_max_nfev':30,'max_seconds_per_run':2}},
    ).to_dict()
    assert result['feasible_solution'],result.get('constraint_violations')
    assert result['target_position_audit']['passed'] and result['target_position_audit']['maximum_distance_m']==tolerance
    assert result['target_error']==pytest.approx(miss,abs=1e-8)
    assert result['terminal_error']<tolerance
    assert result['solver_metadata']['constraint_audit']['feasible']
    assert result['rate_audit']['passed']
    assert 3-1e-6<=result['total_length']<=160+1e-6
    if native:
        assert result['solver_metadata']['engine']=='well_control_iscwsa ReplanningProblem'
        assert result['collision_evaluation']
        assert result['solver_metadata']['constraint_audit']['minimum_sf']>1.5
        assert result['solver_metadata']['constraint_audit']['minimum_centerline_distance_m']>5


def test_circle_targeting_does_not_certify_an_unsafe_path():
    history=compute_minimum_curvature([(0,45,0),(20,45,0)])
    start=history[-1]
    neighbor=compute_minimum_curvature([(0,45,0),(200,45,0)],origin=(0,.1,0))
    result=plan_trajectory(SteeringState(start.md,start.north,start.east,start.tvd,45,0),
        Target(kind='CIRCLE',north=100,east=0,tvd=100,radius_m=10),
        PlanningConstraints(max_segment_length=160),history=history,obstacles=[neighbor],max_iterations=10,
        native_options={'trajectory_mode':'straight-arc','n_segments':1,
                        'solver':{'initial_search_attempts':1,'feasibility_max_nfev':10}},
    ).to_dict()
    assert result['trajectory'] and result['target_position_audit']['passed']
    assert not result['feasible_solution']
    assert result['solver_metadata']['constraint_audit']['minimum_centerline_distance_m']<5


def test_curved_circle_path_still_fails_an_explicit_rate_limit():
    problem,_,_=problem_at_tangent_target()
    cfg=problem.cfg
    cfg.update(trajectory_mode='arc')
    cfg['target']['inclination_tolerance_deg']=180
    cfg['target']['azimuth_tolerance_deg']=180
    problem=PlanningProblem(cfg)
    z=problem.pack([[3,0,20]])
    e=problem.evaluate(z);center=e['p']
    target=Target(kind='CIRCLE',north=center[0],east=center[1],tvd=center[2],radius_m=10)
    # Align the native centre with the same engineering target.
    cfg['target']['position_m']=center.tolist()
    problem=PlanningProblem(cfg)
    install_rates(problem,PlanningConstraints(max_inclination_rate_deg_per_30m=1))
    install(problem,target,.5)
    assert problem.evaluate(z)['target_intersection']['distance_m']<1e-9
    check=problem.check(z)
    assert not check['rate_audit']['feasible'] and not check['feasible']


@pytest.mark.parametrize('model',['minimum_curvature','constant_toolface'])
def test_three_segment_native_circle_eci_keeps_arc_geometry_and_all_safety_blocks(model):
    from wellpath.geometry.arc import tangent
    from wellpath.geometry.segments import segment_state
    history=compute_minimum_curvature([(0,45,0),(20,45,0)])
    start=history[-1]
    p=np.array([start.north,start.east,start.tvd]);t=tangent(45,0)
    for dls,length in [(1,20),(0,10),(1,20)]:
        p,t,_=segment_state(p,t,dls,0,length,model)
    center=p+.1*t
    bounds=[{'dls_deg_per_30m':[d,d],'start_toolface_deg':[0,0],'length_m':[length-.01,length+.01]}
            for d,length in [(1,20),(0,10),(1,20)]]
    result=plan_trajectory(SteeringState(start.md,start.north,start.east,start.tvd,45,0),
        Target(kind='CIRCLE',north=center[0],east=.2,tvd=center[2],radius_m=.01),
        PlanningConstraints(constraint_mode='PER_SEGMENT',max_inclination_rate_deg_per_30m=2,
                            max_azimuth_rate_deg_per_30m=2),
        solver='SLSQP_ECI',history=history,
        obstacles=[compute_minimum_curvature([(0,45,0),(200,45,0)],origin=(0,100,0))],
        segment_bounds=bounds,target_inclination=45+40/30,target_azimuth=0,max_iterations=30,
        native_options={'trajectory_mode':'arc-straight','n_segments':3,'arc_segment_model':model,
                        'solver':{'initial_search_attempts':1,'feasibility_max_nfev':30,'max_seconds_per_run':2}},
    ).to_dict()
    assert result['feasible_solution'],result.get('constraint_violations')
    assert [s['type'] for s in result['segments']]==['圆弧','直线','圆弧']
    assert result['target_position_audit']['terminal_distance_m']<.5
    assert result['target_error']<.5 and result['rate_audit']['passed']
    assert result['collision_evaluation'] and result['solver_metadata']['constraint_audit']['minimum_sf']>1.5
    assert result['solver_metadata']['configuration']['arc_segment_model']==model


def test_circle_finite_length_precheck_uses_page_tolerance_instead_of_stored_radius():
    with pytest.raises(ValueError,match='总长上限'):
        plan_trajectory(SteeringState(0,0,0,0,45,0),circle(),
            PlanningConstraints(min_segment_length=3,max_segment_length=30,target_tolerance_m=.8),
            native_options={'trajectory_mode':'straight-arc','n_segments':1})


def test_native_neighbor_grids_share_propagation_without_changing_any_array():
    from app.tasks.replanning.trajectory_planning import _native_covariance, _native_radius
    from app.tasks.anticollision.evaluation import ErrorModelConfig
    stations=compute_minimum_curvature([(0,35,10),(30,40,20),(70,45,30)],origin=(5000000,5000000,0))
    model=ErrorModelConfig()
    propagated=_native_covariance(stations,model,30.)
    for step in (1.,10.):
        expected=_native_radius(stations,step,model,30.,position_origin=(0.,0.,0.))
        actual=_native_radius(stations,step,model,30.,position_origin=(0.,0.,0.),propagated=propagated)
        for key in expected:np.testing.assert_array_equal(actual[key],expected[key])
