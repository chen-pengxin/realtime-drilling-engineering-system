import math
import numpy as np
import pytest
from app.shared.trajectory.min_curvature import compute_minimum_curvature,SurveyStation,minimum_curvature_increment
from app.shared.trajectory.standard_geometry import *
from app.shared.trajectory.reduction import grid_azimuth,standard_table


def test_grid_north_and_both_convergence_forms():
    assert grid_azimuth(2,'MAGNETIC_NORTH',-5,1)==356
    assert grid_azimuth(2,'TRUE_NORTH',0,1)==1
    # Independent spherical transverse-Mercator convergence limit.
    expected=math.degrees(math.atan(math.tan(math.radians(2))*math.sin(math.radians(40))))
    assert meridian_convergence_geodetic(40,2,0)==pytest.approx(expected,abs=1e-7)
    assert meridian_convergence_grid(40,0,6378137,.00669438)==0
    assert meridian_convergence_geodetic(40,-2,.00669438)==pytest.approx(-meridian_convergence_geodetic(40,2,.00669438))


def test_mc_matches_spatial_circle_with_toolface_and_30m_curvature():
    i,a,w,angle=map(math.radians,(40,350,30,25));r=600
    t=np.array([math.sin(i)*math.cos(a),math.sin(i)*math.sin(a),math.cos(i)])
    high=np.array([math.cos(i)*math.cos(a),math.cos(i)*math.sin(a),-math.sin(i)])
    right=np.array([-math.sin(a),math.cos(a),0])
    normal=math.cos(w)*high+math.sin(w)*right
    end=math.cos(angle)*t+math.sin(angle)*normal
    inc=math.degrees(math.acos(end[2]));azi=math.degrees(math.atan2(end[1],end[0]))%360
    delta,bend,k=minimum_curvature_increment(r*angle,40,350,inc,azi)
    np.testing.assert_allclose(delta,r*math.sin(angle)*t+r*(1-math.cos(angle))*normal,atol=1e-10)
    assert bend==pytest.approx(25);assert k==pytest.approx(1/r)
    rows=compute_minimum_curvature([{'md':0,'inclination':40,'azimuth':350},{'md':r*angle,'inclination':inc,'azimuth':azi}])
    assert rows[-1].to_dict()['dogleg']==pytest.approx(math.degrees(30/r))


def test_corresponding_points_are_not_same_md_and_trend_extension():
    design=compute_minimum_curvature([{'md':0,'inclination':45,'azimuth':0},{'md':100,'inclination':45,'azimuth':0}])
    actual=SurveyStation(20,45,0,30,4,50)
    normal,_=comparison_point(design,actual,'normal')
    projection,_=comparison_point(design,actual,'horizontal')
    assert normal.md==pytest.approx(80/math.sqrt(2))
    assert projection.md==pytest.approx(30*math.sqrt(2))
    assert np.dot(position(actual)-position(normal),tangent(normal.inclination,normal.azimuth))==pytest.approx(0,abs=1e-7)
    assert (actual.north-projection.north)*math.cos(math.radians(projection.azimuth))+(actual.east-projection.east)*math.sin(math.radians(projection.azimuth))==pytest.approx(0,abs=1e-7)
    beyond=SurveyStation(200,45,0,100,2,110)
    projected,extended=comparison_point(design,beyond,'horizontal')
    assert extended;assert projected.md>100
    table=standard_table([actual,beyond],design=design)
    assert table[0]['apparent_horizontal_length']==pytest.approx(30)
    assert table[1]['apparent_horizontal_length']==pytest.approx(100)


def test_target_plane_entry_and_signed_deviations():
    rows=compute_minimum_curvature([{'md':0,'inclination':0,'azimuth':0},{'md':100,'inclination':0,'azimuth':0}],origin=(4,3,0))
    hit=target_entry(rows,[0,0,60],0,0)
    assert hit['entry']['md']==pytest.approx(60)
    assert hit['longitudinal_deviation_m']==pytest.approx(4)
    assert hit['lateral_deviation_m']==pytest.approx(3)
    assert hit['normal_deviation_m']==pytest.approx(0)
    assert hit['target_distance_m']==pytest.approx(5)
    assert target_entry(rows,[0,0,160],0,0)['status']=='NO_INTERSECTION'


def test_curved_projection_selects_continuous_root_and_plane_tangency():
    from app.shared.trajectory.standard_geometry import _projection_roots
    radius=100.
    # A full circle in plan is split into non-antipodal survey intervals.
    design=compute_minimum_curvature([{'md':0,'inclination':90,'azimuth':0},
        {'md':radius*math.pi/2,'inclination':90,'azimuth':90},
        {'md':radius*math.pi,'inclination':90,'azimuth':180},
        {'md':radius*math.pi*1.5,'inclination':90,'azimuth':270},
        {'md':radius*math.pi*2,'inclination':90,'azimuth':0}])
    point=SurveyStation(0,90,0,50,100,0)
    roots=_projection_roots(design,position(point),'horizontal')
    assert len(roots)>=2
    for expected in (radius*math.pi/2,radius*math.pi*1.5):
        selected,_=comparison_point(design,point,'horizontal',previous_md=expected)
        assert selected.md==pytest.approx(expected,abs=1e-5)
    # The plane N=R touches the arc at its midpoint, without a sign change.
    hit=target_entry(design,[radius,radius,0],90,0)
    assert hit['status']=='INTERSECTION'
    assert hit['entry']['md']==pytest.approx(radius*math.pi/2,abs=1e-5)
    assert abs(hit['normal_deviation_m'])<1e-7


def test_projected_convergence_requires_coordinate_anchor():
    with pytest.raises(ValueError,match='井口北坐标和东坐标'):
        reference_convergence({'crs':'EPSG:32631'})


def test_both_constraint_methods_keep_common_distance_and_attitude_constraints():
    from types import SimpleNamespace
    from app.tasks.replanning.standard_constraints import install
    for method in ('COORDINATE_CLOSURE','TARGET_PLANE_DEVIATIONS'):
        p=SimpleNamespace(p0=np.array([0,0,-10]),evaluate=lambda z:{'p':np.array(z),'g':np.array([.4,.3])})
        install(p,SimpleNamespace(north=0,east=0,tvd=0),{'target_position_method':method},.5)
        e=p.evaluate([.4,.4,0]);assert min(e['g'])<0
        assert list(e['g'][:2])==[.4,.3]
        assert min(p.evaluate([.1,.1,.0005])['g'])>=0


def test_plane_method_has_a_real_entry_before_terminal_and_strict_center_distance():
    from app.tasks.replanning.trajectory_planning import plan_trajectory,SteeringState,Target,PlanningConstraints
    q=100/math.sqrt(2)
    result=plan_trajectory(SteeringState(0,0,0,0,45,0),Target(north=q,tvd=q),
        PlanningConstraints(target_tolerance_m=.5,min_segment_length=90,max_segment_length=110),
        native_options={'trajectory_mode':'straight-arc','n_segments':1,'target_position_method':'TARGET_PLANE_DEVIATIONS'},
        target_inclination=45,target_azimuth=0,max_iterations=100).to_dict()
    assert result['feasible_solution']
    audit=result['target_position_audit'];assert audit['passed']
    assert audit['entry']['status']=='INTERSECTION'
    assert audit['terminal_distance_m']<.5
    assert abs(audit['entry']['normal_deviation_m'])<1e-7
