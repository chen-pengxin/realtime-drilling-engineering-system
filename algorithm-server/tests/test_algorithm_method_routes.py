import math

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.shared.concurrency import lane_for


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE', str(tmp_path / 'scan.sqlite'))
    monkeypatch.delenv('DRILLING_SERVICE_TOKEN', raising=False)
    return TestClient(app)


@pytest.mark.parametrize(('formula', 'numerator', 'sigma'), [
    ('sfs', 10., 7.), ('sfe', 7., 5.), ('sfwpts', 6., math.sqrt(29)),
])
def test_formula_routes_compute_known_values(client, formula, numerator, sigma):
    data = dict(distance_m=10., sigma_reference_m=3., sigma_neighbor_m=4., k=2.,
                reference_diameter_m=2., neighbor_diameter_m=4., safety_margin_m=1., sigma_pa_m=2.)
    response = client.post(f'/api/algorithm/anti-collision/formula/{formula}', json=data)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['sf_formula_model'] == formula
    assert result['distance_d'] == numerator
    assert result['sf'] == pytest.approx(numerator / (2 * sigma))
    assert result['error_envelope_radius'] == pytest.approx(2 * sigma)


@pytest.fixture
def scan_input():
    def survey(north):
        return {'canonical_coordinates': True, 'stations': [
            dict(north=north, east=0., tvd=md, md=md, inclination=0., azimuth=0.) for md in (0., 10.)]}
    return dict(reference_well_id=1, reference_survey_version_id=11, reference=survey(0.),
                neighbors=[dict(well_id=2, survey_version_id=22, **survey(20.))], step=5.,
                error_model=dict(distance_method='all', sf_calculation_method='center_vector',
                                 model_version='constant_covariance', settings={'uncertainty_model': {
                                     'type': 'constant_covariance', 'cov_nev_m2': [[4, 0, 0], [0, 4, 0], [0, 0, 4]]}}))


@pytest.mark.parametrize(('kind', 'method', 'field'), [
    *[('scan-method', m, 'distance_method') for m in ('closest', 'normal_plane', 'horizontal_plane')],
    *[('sf-method', m, 'sf_calculation_method') for m in (
        'traditional', 'center_vector', 'pedal_curve', 'oriented', 'ellipsoid_scaling', 'ellipsoid_distance')],
])
def test_network_routes_lock_method_and_run_actual_kernel(client, scan_input, kind, method, field):
    scan_input['error_model'][field] = 'traditional' if field == 'sf_calculation_method' and method == 'center_vector' else scan_input['error_model'][field]
    response = client.post(f'/api/algorithm/anti-collision/{kind}/{method}/network-scan', json=scan_input)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result[field] == method
    assert result['minimum_sf'] is not None
    profiles = [row for pair in result['results'] for row in pair.get('profile', [])]
    assert profiles
    assert {row[field] for row in profiles} == {method}
    scan_input['error_model'][field] = method
    generic = client.post('/api/algorithm/anti-collision/network-scan', json=scan_input)
    assert result['minimum_sf'] == pytest.approx(generic.json()['minimum_sf'])


@pytest.mark.parametrize('solver', ['SLSQP', 'trust-constr', 'COBYLA', 'COBYQA', 'SLSQP_ECI', 'SLSQP_D2ECI'])
def test_solver_path_locks_worker_after_scene_resolution(client, monkeypatch, solver):
    from app.tasks.replanning import execution, scenarios
    # Simulate the automatic scene selecting a different configured solver.
    from app.schemas import PlanningInput
    monkeypatch.setattr(scenarios, 'resolve', lambda raw: (
        PlanningInput.model_validate({**raw, 'solver': 'ALL'}), {'selected_scene': 'COLLISION'}))
    dispatched = []

    def run_worker(payload, *_args, **_kwargs):
        dispatched.append(payload['solver'])
        return {'solver': payload['solver'], 'status': 'COMPLETED'}

    monkeypatch.setattr(execution, '_run_worker', run_worker)
    path = f'/api/algorithm/trajectory-plan/solve/{solver}'
    assert lane_for(path) == 'planning'
    data = dict(start_md=0., start_north=0., start_east=0., start_tvd=0., start_inclination=15.,
                start_azimuth=0., target=dict(north=20., east=0., tvd=100.), solver='ALL')
    response = client.post(path, json=data)
    assert response.status_code == 200, response.text
    assert dispatched == [solver]
    assert response.json()['solver'] == solver


def test_ellipsoid_routes_keep_distinct_overlap_semantics(client, scan_input):
    # Two equal spheres with one-sigma radius 2 m and 3 m between their centers.
    scan_input['error_model'].update(distance_method='closest', sf_formula_model='sfs')
    for row in scan_input['neighbors'][0]['stations']:
        row['north'] = 3.
    root = '/api/algorithm/anti-collision/sf-method'
    scaled = client.post(f'{root}/ellipsoid_scaling/network-scan', json=scan_input)
    distance = client.post(f'{root}/ellipsoid_distance/network-scan', json=scan_input)
    assert scaled.status_code == distance.status_code == 200
    assert scaled.json()['minimum_sf'] == pytest.approx(.75)
    assert distance.json()['minimum_sf'] is None
    assert distance.json()['sf_status'] == 'ELLIPSOIDS_OVERLAP'
    assert distance.json()['risk_level'] == 'RED'


def test_incompatible_selection_rejected_by_scan_route_and_config_validation(client,scan_input):
    scan_input['error_model']['sf_formula_model']='sfwpts'
    response=client.post('/api/algorithm/anti-collision/sf-method/traditional/network-scan',json=scan_input)
    assert response.status_code==422
    assert 'traditional' in response.json()['detail'] and 'sfwpts' in response.json()['detail']
    response=client.post('/api/algorithm/engine/validate',json={'error_model':{
        'sf_calculation_method':'traditional','sf_formula_model':'sfwpts'}})
    assert response.status_code==422


def test_oriented_checks_neighbor_model_before_screening(client,scan_input):
    scan_input['error_model'].update(sf_formula_model='auto')
    scan_input['neighbors'][0]['uncertainty']={'model_version':'md_scalar_radius','settings':{
        'uncertainty_model':{'type':'md_scalar_radius','md_break_1_m':10.,'md_break_2_m':20.,'radius_low_m':1.,'radius_mid_m':2.,'slope_after_m2_m':.1}}}
    response=client.post('/api/algorithm/anti-collision/sf-method/oriented/network-scan',json=scan_input)
    assert response.status_code==200,response.text
    result=response.json()
    assert result['status']=='INCOMPLETE'
    assert '均具有位置协方差' in result['failed_pairs'][0]['reason']
