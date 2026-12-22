"""Predicted endpoint gates and whole-window collision checks, without a database."""
from copy import deepcopy
import math
import numpy as np
import pytest
from app.schemas import PlanningInput
from app.shared.prediction_windows import PredictionWindows
from app.tasks.replanning.prediction_assessment import evaluate
from app.tasks.replanning.scenarios import recognize


def context(delta=(0,0,0), inclination=45, azimuth=0):
    i,a=np.radians([inclination,azimuth]);v=np.array([np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)])
    def row(md,d=(0,0,0)):
        xyz=np.array([0.,0.,1000.])+(md-1000)*v+np.array(d)
        return dict(md=md,inclination=inclination,azimuth=azimuth,north=float(xyz[0]),east=float(xyz[1]),tvd=float(xyz[2]))
    return {'windows':{'zero_length_m':10,'rod_length_m':10,'control_rods':1,'trend_rods':3},
            'design_stations':[row(1000),row(1100)],
            'predicted_stations':[row(md,np.array(delta)*(md-1000)/40) for md in (1010,1020,1030,1040)],
            'bit_md':1010,'planes':{'horizontal':{'enabled':False,'threshold_m':5},
            'vertical':{'enabled':False,'threshold_m':5},'normal':{'enabled':True,'threshold_m':5}}}


def planning(c):
    return PlanningInput(start_md=1000,start_north=0,start_east=0,start_tvd=1000,start_inclination=45,start_azimuth=0,
                         target={'north':1000,'east':0,'tvd':2000},native_options={'trajectory_mode':'arc-straight','n_segments':3,'prediction_assessment':c})


def test_gateway_wellbore_identity_is_accepted_by_both_planning_endpoints(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.tasks.replanning.execution as execution
    payload=planning(context()).model_dump()
    payload.update(well_group_id=13,well_id=68,wellbore_id=208,current_survey_version_id=271)
    received=[]
    def solve(value, *, fixed_solver=None):
        assert fixed_solver is None
        received.append(value.wellbore_id)
        return {'status':'NOT_REQUIRED'}
    monkeypatch.setattr(execution,'execute_planning',solve)
    client=TestClient(app)
    for route in ('assess','solve'):
        response=client.post('/api/algorithm/trajectory-plan/'+route,json=payload)
        assert response.status_code==200,response.text
        assert 'extra_forbidden' not in response.text
    assert received==[208]
    payload['wellbore_id']=0
    assert client.post('/api/algorithm/trajectory-plan/assess',json=payload).status_code==422


def test_trend_defaults_to_28_metres_and_unitless_rods_keep_their_length():
    assert PredictionWindows().horizons()==[0,9,18,27,28]
    assert PredictionWindows(trend_rods=5).trend_horizon()==45
    assert PredictionWindows(rod_length_m=10).trend_horizon()==30


def test_windows_are_configured_in_rods_beyond_the_bit_not_added_twice():
    w=PredictionWindows(zero_length_m=10,rod_length_m=9,control_rods=2,trend_rods=5)
    assert w.horizons()==[0,9,18,27,36,45]
    assert w.positions(1000)['control_end_md']==1028
    assert w.positions(1000)['trend_end_md']==1055
    with pytest.raises(ValueError):PredictionWindows(control_rods=4,trend_rods=3)
    with pytest.raises(ValueError):PredictionWindows(rod_length_m=30,trend_rods=100)


@pytest.mark.parametrize('delta,scene',[((0,0,0),'NO_ADJUSTMENT'),((-12,0,12),'BUILD'),((12,0,-12),'DROP'),((0,12,0),'TURN')])
def test_scene_uses_spatial_endpoint_errors(delta,scene):
    audit=evaluate(context(delta),1000)
    assert audit['scene']==('NO_ADJUSTMENT' if scene=='NO_ADJUSTMENT' else 'DEVIATION')
    assert audit['prediction_window']['trend_end_md']==1040


def test_unchosen_planes_and_configured_thresholds_never_trigger_deviation():
    c=context((0,20,0));c['planes']['normal']['enabled']=False
    assert evaluate(c,1000)['scene']=='NO_ADJUSTMENT'
    c['planes']['horizontal'].update(enabled=True,threshold_m=25)
    assert evaluate(c,1000)['scene']=='NO_ADJUSTMENT'
    c['planes']['horizontal']['threshold_m']=15
    assert evaluate(c,1000)['scene']=='DEVIATION'
    c['planes']['horizontal']['threshold_m']=20
    assert not evaluate(c,1000)['requires_adjustment']


def test_collision_only_selection_does_not_require_an_unused_design():
    c=context((0,20,0));c['design_stations']=[]
    for plane in c['planes'].values():plane['enabled']=False
    audit=evaluate(c,1000)
    assert audit['assessment_basis']=='COLLISION_ONLY' and not audit['requires_adjustment']
    assert all(p['value_m'] is None for p in audit['planes'].values())


def test_vertical_and_horizontal_projection_can_be_selected_independently():
    # Axial advance follows the same design line: every geometric deviation is zero.
    c=context((10,0,10));audit=evaluate(c,1000)
    assert audit['planes']['normal']['value_m']==pytest.approx(0,abs=1e-12)
    assert not audit['requires_adjustment']
    c['planes']['vertical']['enabled']=True
    assert evaluate(c,1000)['scene']=='NO_ADJUSTMENT'
    c=context((0,0,12),inclination=90)
    c['planes']['normal']['enabled']=False;c['planes']['horizontal']['enabled']=True
    assert not evaluate(c,1000)['requires_adjustment']
    c['planes']['vertical']['enabled']=True
    assert evaluate(c,1000)['scene']=='DEVIATION'
    c=context((12,0,0),inclination=0)
    assert evaluate(c,1000)['scene']=='DEVIATION'


def test_control_point_is_not_substituted_for_np_endpoint():
    c=context();c['predicted_stations'][1]['east']=20
    assert evaluate(c,1000)['requires_adjustment']
    c=context();c['predicted_stations'][-1]['east']=20
    assert evaluate(c,1000)['requires_adjustment']


def test_each_np_rod_endpoint_is_returned_and_can_trigger_deviation():
    c=context();c['predicted_stations'][2]['east']=20
    audit=evaluate(c,1000)
    assert [sample['md'] for sample in audit['plane_samples']]==[1010,1020,1030,1040]
    assert audit['plane_samples'][2]['planes']['normal']['exceeded']
    assert audit['requires_adjustment'] and audit['scene']=='DEVIATION'
    assert audit['planes']['normal']['md']==1030 and audit['planes']['normal']['exceeded']


@pytest.mark.parametrize('mutation',[
    lambda c:c['design_stations'][-1].update(md=1039),
    lambda c:c['predicted_stations'].pop(),
    lambda c:c['planes']['normal'].update(threshold_m=0),
    lambda c:c['planes']['normal'].update(threshold_m=math.nan),
    lambda c:c['planes']['normal'].update(enabled='false'),
])
def test_incomplete_or_invalid_inputs_do_not_become_a_safe_conclusion(mutation):
    c=context();mutation(c)
    with pytest.raises(ValueError):evaluate(c,1000)


def test_no_prediction_does_not_fall_back_to_the_old_infinite_ray():
    p=planning(context());p.native_options.pop('prediction_assessment')
    assert recognize(p)['scene']=='PENDING'


def test_np_between_model_points_is_included_in_the_collision_window():
    from unittest.mock import patch
    from app.schemas import ObstacleSurveyInput
    c=context();c['predicted_stations'][-1].update(md=1050,north=50*2**-.5,tvd=1000+50*2**-.5)
    p=planning(c);p.obstacles=[ObstacleSurveyInput(canonical_coordinates=True,stations=[
        {'md':0,'inclination':0,'azimuth':0,'north':0,'east':1000,'tvd':0},
        {'md':100,'inclination':0,'azimuth':0,'north':0,'east':1000,'tvd':100}])]
    seen=[]
    def capture(payload,rows):seen.extend(rows);return False,math.inf
    with patch('app.tasks.replanning.scenarios._future_collision',side_effect=capture):recognize(p)
    assert [r['md'] for r in seen]==[1010,1020,1030,1040]
    assert seen[-1]['north']==pytest.approx(40*2**-.5)


def test_mid_window_collision_overrides_an_in_tolerance_endpoint(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'cache.sqlite'))
    c=context();c['predicted_stations'][1]['east']=20
    p=planning(c)
    from app.schemas import ObstacleSurveyInput
    x=c['predicted_stations'][1]['north']
    p.obstacles=[ObstacleSurveyInput(well_id=2,survey_version_id=2,canonical_coordinates=True,stations=[
        {'md':0,'inclination':0,'azimuth':0,'north':x,'east':20,'tvd':900},
        {'md':300,'inclination':0,'azimuth':0,'north':x,'east':20,'tvd':1200}])]
    audit=recognize(p)
    assert not any(row['exceeded'] for row in audit['plane_samples'][-1]['planes'].values())
    assert any(row['exceeded'] for sample in audit['plane_samples'] for row in sample['planes'].values())
    assert audit['collision_risk'] and audit['scene']=='COLLISION'
    assert audit['nearest_channel_distance_m']<=5
    assert audit['collision_evaluated_to_md']==1040
