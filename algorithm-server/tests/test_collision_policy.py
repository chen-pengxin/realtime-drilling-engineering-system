import math
from dataclasses import replace
import numpy as np
import pytest
from app.tasks.anticollision.collision_policy import covariance_radius,ellipsoid_normal,scan_policy,recommended_radius
from app.tasks.anticollision.evaluation import ErrorModelConfig


def data():
    md=np.array([0.,100.]);p=np.array([[0.,0.,0.],[0.,0.,100.]])
    u={'model':'constant_covariance','radius_m':np.array([2.,2.]),'covariance_nev_m2':np.array([np.eye(3)*4]*2)}
    neighbor=(md,np.array([[10.,0.,0.],[10.,0.,100.]]),u)
    return md,p,np.array([0.,0.]),np.array([0.,0.]),u,neighbor


def test_api_and_engine_defaults_use_model_recommendations():
    from app.schemas import ErrorModelInput
    for model in (ErrorModelInput(),ErrorModelConfig()):
        assert model.radius_method=='auto'
        assert model.model_version=='iscwsa_rev0'
        assert model.distance_method=='all'
        assert model.reference_diameter_m==model.neighbor_diameter_m==0


@pytest.mark.parametrize('kind',['iscwsa_rev0','md_scalar_radius','iscwsa','wdw','constant_covariance'])
def test_formula_selection_is_independent_from_uncertainty_model(kind):
    from app.schemas import ErrorModelInput
    for radius in ('auto','major_axis','pedal_curve'):
        data={'model_version':kind,'radius_method':radius,'sf_method':'project_rss',
              'settings':{'uncertainty_model':{'type':kind}}}
        assert ErrorModelInput(**data).sf_method=='project_rss'
        assert ErrorModelConfig(**data).sf_method=='project_rss'


@pytest.mark.parametrize('radius',['major_axis','pedal_curve','ellipsoid_distance','ecou'])
def test_manual_radius_keeps_custom_rss_formula(radius):
    from app.schemas import ErrorModelInput
    assert ErrorModelInput(radius_method=radius,sf_method='project_rss').sf_method=='project_rss'
    assert ErrorModelConfig(radius_method=radius,sf_method='project_rss').sf_method=='project_rss'


def test_rss_formula_applies_diameter_and_margin_once():
    row=scan_policy(*data(),ErrorModelConfig(radius_method='pedal_curve',sf_method='project_rss',k=2.,sigma_pa_m=1.,reference_diameter_m=2.,neighbor_diameter_m=4.,radii_margin_m=1.))[0]
    assert row['distance_d']==6.
    assert row['error_envelope_radius']==6.
    assert row['sf']==1.


def test_scalar_legacy_rss_boundary_uses_root_sum_square_and_pa_error():
    from app.tasks.anticollision.evaluation import _pair_error_boundary
    reference={'radius_m':np.array([3.]),'covariance_nev_m2':None}
    neighbor={'radius_m':np.array([4.]),'covariance_nev_m2':None}
    model=ErrorModelConfig(radius_method='legacy',sf_method='project_rss',k=2.,sigma_pa_m=12.)
    assert _pair_error_boundary([0,0,0],[10,0,0],reference,neighbor,model,0,0)==pytest.approx(26.)


def test_covariance_rss_boundary_uses_same_k_and_pa_definition():
    from app.tasks.anticollision.evaluation import _pair_error_boundary
    reference={'radius_m':np.array([1.]),'covariance_nev_m2':np.array([np.diag([9.,1.,1.])])}
    neighbor={'radius_m':np.array([1.]),'covariance_nev_m2':np.array([np.diag([16.,1.,1.])])}
    model=ErrorModelConfig(radius_method='legacy',sf_method='project_rss',k=2.,sigma_pa_m=12.)
    assert _pair_error_boundary([0,0,0],[10,0,0],reference,neighbor,model,0,0)==pytest.approx(26.)


@pytest.mark.parametrize('method',['closest','normal_plane','horizontal_plane'])
def test_distance_relations_and_physical_diameter(method):
    rows=scan_policy(*data(),ErrorModelConfig(radius_method='pedal_curve',distance_method=method,reference_diameter_m=2.,neighbor_diameter_m=4.))
    assert all(row['center_distance']==pytest.approx(10) for row in rows)
    assert all(row['distance_d']==pytest.approx(7) for row in rows)
    assert all(row['sf']==pytest.approx(7/math.sqrt(8)) for row in rows)


def test_radius_methods_are_not_relabelled_major_axes():
    c=np.diag([1.,4.,9.]);u=np.array([1.,0.,0.]);t=np.array([0.,0.,1.])
    assert covariance_radius(c,u,'major_axis',t)==3
    assert covariance_radius(c,u,'pedal_curve',t)==1
    assert covariance_radius(c,u,'ecou',t)==1
    assert np.isinf(covariance_radius(c,t,'ecou',t))
    assert recommended_radius('iscwsa')=='pedal_curve'
    assert recommended_radius('wdw')=='pedal_curve'
    assert recommended_radius('iscwsa_rev0')=='major_axis'


def test_common_normal_has_correct_spherical_clearance():
    delta=np.array([3.,4.,0.]);a=np.eye(3);b=np.eye(3)*4
    n=ellipsoid_normal(delta,a,b,1.)
    np.testing.assert_allclose(n,[.6,.8,0],atol=1e-5)
    assert n@delta-(np.sqrt(n@a@n)+np.sqrt(n@b@n))==pytest.approx(2)


def test_all_radius_modes_run_and_report_their_definition():
    for mode in ['major_axis','pedal_curve','ellipsoid_distance','ecou','auto']:
        rows=scan_policy(*data(),ErrorModelConfig(radius_method=mode,distance_method='closest'))
        assert len(rows)==2
        assert rows[0]['sf']==pytest.approx(10/math.sqrt(8),abs=1e-6)
        assert rows[0]['reference_radius_method']!='legacy'


def test_inclined_neighbor_distinguishes_nearest_from_plane_intersection():
    # Reference is vertical at N=0; neighbor N=10+TVD, on 0 <= TVD <= 100.
    args=list(data());args[1]=np.array([[0.,0.,20.],[0.,0.,80.]])
    args[5]=(np.array([0.,np.sqrt(2)*100]),np.array([[10.,0.,0.],[110.,0.,100.]]),args[4])
    closest=scan_policy(*args,ErrorModelConfig(radius_method='major_axis'))
    horizontal=scan_policy(*args,ErrorModelConfig(radius_method='major_axis',distance_method='horizontal_plane'))
    assert closest[0]['center_distance']==pytest.approx(30/np.sqrt(2))
    assert horizontal[0]['center_distance']==pytest.approx(30)
    assert horizontal[0]['neighbor_point'][2]==pytest.approx(20)


def test_ecou_uses_inverse_ellipse_boundary_not_support_radius():
    c=np.diag([1.,4.,9.]);u=np.array([1.,1.,0.])/np.sqrt(2)
    assert covariance_radius(c,u,'ecou',[0,0,1])==pytest.approx(1/np.sqrt(.5+.5/4))
    assert covariance_radius(c,u,'pedal_curve',[0,0,1])==pytest.approx(np.sqrt(2.5))


def test_anisotropic_ellipsoid_common_normal_is_stationary_and_symmetric():
    delta=np.array([9.,5.,3.]);a=np.diag([1.,4.,9.]);b=np.diag([4.,1.,1.])
    n=ellipsoid_normal(delta,a,b,1.)
    gradient=delta-a@n/np.sqrt(n@a@n)-b@n/np.sqrt(n@b@n)
    assert np.linalg.norm(np.cross(gradient,n))<1e-4
    np.testing.assert_allclose(ellipsoid_normal(-delta,b,a,1.),-n,atol=1e-5)


def test_auto_resolves_each_surveys_own_model():
    args=list(data());cov=np.array([np.diag([1.,4.,9.])]*2)
    args[4]={**args[4],'model':'iscwsa','covariance_nev_m2':cov}
    args[5]=(args[5][0],args[5][1],{**args[4],'model':'iscwsa_rev0'})
    row=scan_policy(*args,ErrorModelConfig(radius_method='auto'))[0]
    assert row['reference_radius']==pytest.approx(1)
    assert row['neighbor_radius']==pytest.approx(3)
    assert row['sf']==pytest.approx(10/math.sqrt(10))


def test_planned_audit_removes_history_and_enforces_selected_policy():
    from app.tasks.anticollision.collision_policy import planned_interval
    from app.tasks.replanning.trajectory_planning import _enforce_configured_review,PlanningConstraints
    rows=[{'md':md,'neighbor_md':md,'center_distance':d,'sf':sf,'reference_point':[0,0,md],'neighbor_point':[d,0,md],'risk_level':risk} for md,d,sf,risk in [(0,1,.2,'RED'),(100,20,5,'BLUE'),(110,22,6,'BLUE')]]
    net=planned_interval({'status':'COMPLETED','results':[{'profile':rows,'neighbor_well_id':1,'risk_segments':[{'start_md':0,'end_md':0,'risk_level':'RED'}]}]},100)
    assert net['minimum_sf']==5 and net['min_distance']==20
    assert net['risk_level']=='BLUE' and not net['risk_segments']
    result={'feasible_solution':True,'status':'SUCCESS','solver_converged':True}
    _enforce_configured_review(result,net,PlanningConstraints(minimum_sf=7))
    assert result['feasible_solution'] is False and result['status']=='INFEASIBLE'


@pytest.mark.parametrize('radius,expected',[('pedal_curve',10/math.sqrt(2)),('major_axis',10/math.sqrt(18)),('ecou',10/math.sqrt(2))])
def test_public_scan_uses_selected_anisotropic_radius(tmp_path,monkeypatch,radius,expected):
    from app.tasks.anticollision.evaluation import scan_pair
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    reference=compute_minimum_curvature([(0,0,0),(100,0,0)])
    neighbor=compute_minimum_curvature([(0,0,0),(100,0,0)],origin=(10,0,0))
    model=ErrorModelConfig(model_version='constant_covariance',radius_method=radius,settings={'uncertainty_model':{'type':'constant_covariance','cov_nev_m2':np.diag([1.,4.,9.]).tolist()}})
    result=scan_pair(reference,neighbor,step=5,error_model=model).to_dict()
    assert result['sf']==pytest.approx(expected)
    assert all(row['reference_radius_method']==radius for row in result['profile'])


def test_plane_scan_keeps_valid_intersection_domain_when_reference_is_longer(tmp_path,monkeypatch):
    from app.tasks.anticollision.evaluation import scan_pair
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    ref=compute_minimum_curvature([(0,0,0),(200,0,0)])
    neighbor=compute_minimum_curvature([(0,0,0),(100,0,0)],origin=(10,0,0))
    result=scan_pair(ref,neighbor,step=5,error_model=ErrorModelConfig(radius_method='auto',distance_method='horizontal_plane')).to_dict()
    assert result['profile'] and max(row['md'] for row in result['profile'])==100


def test_preparation_cache_changes_with_geometry_and_budget():
    from app.tasks.anticollision.evaluation import _prepare
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    a=compute_minimum_curvature([(0,0,0),(10,0,0)])
    model=ErrorModelConfig()
    first=_prepare(a,1,model)
    assert _prepare(a,1,model) is first
    assert _prepare(a,2,model) is not first
    from dataclasses import replace
    changed=list(a);changed[-1]=replace(changed[-1],north=1.)
    assert _prepare(changed,1,model) is not first
    assert not first[1].flags.writeable


def test_dense_source_shares_exact_preparation_between_discovery_and_fine_scan():
    from app.tasks.anticollision.evaluation import _prepare
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    records=[dict(md=i,inclination=i*.1,azimuth=30) for i in range(40)]
    rows=compute_minimum_curvature(records,(100,200,0))
    model=ErrorModelConfig()
    coarse=_prepare(rows,10,model)
    assert _prepare(rows,1,model) is coarse
    fine=_prepare(rows,.5,model)
    assert fine is not coarse and len(fine[0])>len(coarse[0])
    assert np.all(np.diff(fine[0])<=.5+1e-8)
    assert not coarse[1].flags.writeable and not fine[1].flags.writeable


def test_planned_scan_retains_history_covariance_but_excludes_history_geometry(tmp_path,monkeypatch):
    from app.tasks.anticollision.evaluation import scan_network
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    ref=compute_minimum_curvature([(0,0,0),(100,0,0),(200,0,0)])
    neighbor=compute_minimum_curvature([(0,45,180),(200,45,180)],origin=(20,0,0))
    model=ErrorModelConfig(radius_method='auto')
    network=scan_network(ref,[(2,20,neighbor)],step=5,error_model=model,evaluation_from_md=100)
    assert network['status']=='COMPLETED'
    assert network['min_distance']==pytest.approx(np.sqrt(2)*40,abs=.01)
    pair=network['results'][0]
    assert min(row['md'] for row in pair['profile'])==100
    assert pair['uncertainty_origin_md']['reference']==0


def test_summary_sf_variables_refer_to_the_same_depth(tmp_path,monkeypatch):
    from app.tasks.anticollision.evaluation import scan_pair
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'summary.sqlite3'))
    a=compute_minimum_curvature([(0,0,0),(100,0,0),(200,0,0)])
    b=compute_minimum_curvature([(0,0,0),(100,0,0),(200,0,0)],origin=(10,0,0))
    result=scan_pair(a,b,step=10,error_model=ErrorModelConfig(radius_method='major_axis')).to_dict()
    row=min((r for r in result['profile'] if r['sf'] is not None),key=lambda r:r['sf'])
    assert result['reference_radius']==pytest.approx(row['reference_radius'])
    assert result['neighbor_radius']==pytest.approx(row['neighbor_radius'])
    assert result['distance_d']==pytest.approx(result['sf']*result['error_envelope_radius'])


@pytest.mark.parametrize(('formula','expected'),[('sfs',10/4),('sfe',7/math.sqrt(8)),('sfwpts',(10-1-2-1)/math.sqrt(8+9))])
def test_published_sf_formula_models_are_numerically_distinct(formula,expected):
    from app.tasks.anticollision.collision_policy import separation_factor_value
    value,numerator,denominator=separation_factor_value(10,2,2,formula_model=formula,k=1,reference_diameter_m=2,neighbor_diameter_m=4,safety_margin_m=1,sigma_pa_m=3)
    assert value==pytest.approx(expected)
    assert value==pytest.approx(numerator/denominator)


def test_schema_keeps_sf_formula_and_radius_combination_as_separate_fields():
    from app.schemas import ErrorModelInput
    model=ErrorModelInput(sf_calculation_method='center_vector',sf_formula_model='sfe',sf_method='project_rss',radius_method='pedal_curve')
    assert model.sf_calculation_method=='center_vector'
    assert model.sf_formula_model=='sfe'
    assert model.sf_method=='project_rss'
    assert model.radius_method=='pedal_curve'


def test_legacy_planning_shortcut_requires_exactly_matching_sf_policy():
    from app.shared.trajectory.uncertainty_policy import supports_legacy_sf_shortcut
    base=ErrorModelConfig(radius_method='legacy',distance_method='closest',sf_formula_model='sfs')
    assert supports_legacy_sf_shortcut(base)
    for method in ('center_vector','pedal_curve','oriented','ellipsoid_scaling','ellipsoid_distance'):
        assert not supports_legacy_sf_shortcut(replace(base,sf_calculation_method=method))
    for formula in ('sfe','sfwpts'):
        assert not supports_legacy_sf_shortcut(replace(base,sf_formula_model=formula))
    for field,value in (
        ('distance_method','all'),('sf_method','project_rss'),('radius_method','auto'),
        ('reference_diameter_m',0.1),('neighbor_diameter_m',0.1),
        ('radii_margin_m',0.1),('sigma_pa_m',0.1),
    ):
        assert not supports_legacy_sf_shortcut(replace(base,**{field:value}))


def test_six_sf_algorithms_report_selected_method_and_selected_equation():
    md=np.array([0.,10.]); points=np.array([[0.,0.,0.],[0.,0.,10.]])
    reference={'model':'constant_covariance','radius_m':np.array([2.,2.]),
               'covariance_nev_m2':np.array([np.diag([1.,9.,4.])]*2)}
    neighbor=(md,np.array([[8.,5.,0.],[8.,5.,10.]]),
              {'model':'constant_covariance','radius_m':np.array([2.,2.]),
               'covariance_nev_m2':np.array([np.diag([9.,1.,4.])]*2)})
    methods=('traditional','center_vector','pedal_curve','oriented','ellipsoid_scaling','ellipsoid_distance')
    results={}
    for method in methods:
        row=scan_policy(md,points,np.array([0.,0.]),np.array([0.,0.]),reference,neighbor,
                        ErrorModelConfig(sf_calculation_method=method,sf_formula_model='sfwpts',
                                         radius_method='pedal_curve',k=1.))[0]
        assert row['sf_calculation_method']==method
        assert row['sf_formula_model']=='sfwpts'
        assert row['sf']==pytest.approx(row['distance_d']/row['error_envelope_radius'])
        results[method]=row['sf']
    assert results['center_vector']!=pytest.approx(results['pedal_curve'])
    # For disjoint ellipsoids, published ellipsoid scaling and ellipsoid distance agree.
    assert results['ellipsoid_scaling']==pytest.approx(results['ellipsoid_distance'])


def test_three_sf_equations_have_independent_expected_values():
    from app.tasks.anticollision.collision_policy import separation_factor_value
    expected={'sfs':(10.,7.),'sfe':(7.,5.),'sfwpts':(6.,math.sqrt(29.))}
    for formula,(numerator,denominator) in expected.items():
        sf,n,d=separation_factor_value(10.,3.,4.,formula_model=formula,k=1.,
                                       reference_diameter_m=2.,neighbor_diameter_m=4.,
                                       safety_margin_m=1.,sigma_pa_m=2.)
        assert n==pytest.approx(numerator)
        assert d==pytest.approx(denominator)
        assert sf==pytest.approx(n/d)
