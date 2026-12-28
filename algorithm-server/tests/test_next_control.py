import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.service_roles import owns
from app.shared.concurrency import lane_for
from app.tasks.next_control.api import router
from app.tasks.next_control.steering_backend import compute_minimum_curvature

PATH = '/internal/trajectory-plan/next-control'
app = FastAPI()
app.include_router(router)
client = TestClient(app)


@pytest.fixture
def payload():
    value = json.loads((Path(__file__).parent / 'fixtures' / 'steering_mode_request.json').read_text())
    design = value['design_trajectory']
    origin = tuple(design[f'origin_{axis}'] for axis in ['north', 'east', 'tvd'])
    design['stations'] = [s.to_dict() for s in compute_minimum_curvature(design['stations'], origin)]
    design['canonical_coordinates'] = True
    return value


def test_original_sample_with_aligned_coordinates(payload):
    response = client.post(PATH, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    summary = result['summary']
    assert (summary['total_singles'], summary['total_length_m']) == (9, 81)
    assert (summary['slide_length_m'], summary['composite_length_m']) == (45, 36)
    rows = result['single_instructions']
    assert rows[0]['start_md'] == 1648.7 and rows[-1]['end_md'] == 1729.7
    assert all(a['end_md'] == b['start_md'] for a, b in zip(rows, rows[1:]))
    slide = longest = 0
    for row in rows:
        if row['mode_code'] == 1:
            assert 0 <= row['toolface_deg'] < 360
            slide += row['length_m']
            longest = max(longest, slide)
        else:
            assert row['drilling_mode'] == '复合' and row['toolface_deg'] is None
            slide = 0
    assert longest == 18
    assert summary['constraints_satisfied']


def test_default_window_and_invalid_inputs(payload):
    payload.pop('forecast_length_m')
    response = client.post(PATH, json=payload)
    assert response.status_code == 200
    assert response.json()['summary']['total_singles'] == 3
    payload['forecast_length_m'] = 181
    assert client.post(PATH, json=payload).status_code == 422
    payload.pop('forecast_length_m')
    payload['design_trajectory']['stations'].reverse()
    assert client.post(PATH, json=payload).status_code == 422
    payload['design_trajectory']['stations'].reverse()
    payload['current_station']['md'] = 2100
    assert client.post(PATH, json=payload).status_code == 422


def test_service_role_and_admission():
    assert owns(PATH, 'planning') and not owns(PATH, 'collision')
    assert lane_for(PATH) == 'planning'


LIMITS = dict(max_dls=6, min_build=-6, max_build=6, minimum_sf=1.5, minimum_distance_m=5)


def test_original_constrained_sample_and_both_exports():
    response = client.post(PATH + '/sample', json={'engineering_limits': LIMITS})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['status'] == 'SUCCEEDED', result
    assert [r['mode_code'] for r in result['single_instructions']] == [1, 0, 0, 1, 1, 0, 1, 1, 0]
    assert result['collision_check']['status'] == 'NO_NEIGHBORS'
    assert len(result['exports']['singles'].splitlines()) == 10
    assert len(result['exports']['intervals'].splitlines()) == len(result['slide_sheet']) + 1


@pytest.mark.parametrize('changed', [{'min_build': 5, 'max_build': 6}])
def test_geometric_limits_reject_without_instructions(changed):
    result = client.post(PATH + '/sample', json={'engineering_limits': LIMITS | changed}).json()
    assert result['status'] == 'NO_FEASIBLE_PLAN', result
    assert not {'single_instructions', 'simulated_trajectory', 'exports'} & result.keys()


def test_removed_terminal_angle_tolerances_are_rejected():
    response = client.post(PATH + '/sample', json={
        'engineering_limits': LIMITS | {'inc_tolerance': 1}
    })
    assert response.status_code == 422


@pytest.mark.parametrize('unsafe', [{'min_distance': 4.9}, {'sf': 1.49}, {'sf_status': 'ELLIPSOIDS_TOUCH', 'sf': None}])
def test_each_collision_constraint_blocks_release(monkeypatch, unsafe):
    from app.tasks.next_control import api
    pair = {'neighbor_survey_version_id': 1, 'sf': 1.5, 'sf_status': 'VALID', 'min_distance': 5.0}
    monkeypatch.setattr(api.collision_client, 'review', lambda *args, **kwargs: {'status': 'COMPLETED', 'results': [pair | unsafe]})
    result = client.post(PATH + '/sample', json={'engineering_limits': LIMITS, 'with_neighbor': True}).json()
    assert result['status'] == 'NO_FEASIBLE_PLAN', result
    assert result['collision_check']['status'] == 'FAILED'
    assert not {'single_instructions', 'simulated_trajectory', 'exports'} & result.keys()


def test_unsafe_candidate_is_replaced(monkeypatch):
    from app.tasks.next_control import api
    seen = []
    def review(planned, *args, **kwargs):
        seen.append(planned[-1].to_dict())
        assert kwargs['scoped_pair_minima']
        return {'status': 'COMPLETED', 'results': [dict(neighbor_survey_version_id=1, sf=2, sf_status='VALID',
                                                         min_distance=4.9 if len(seen) == 1 else 5.0)]}
    monkeypatch.setattr(api.collision_client, 'review', review)
    result = client.post(PATH + '/sample', json={'engineering_limits': LIMITS, 'with_neighbor': True}).json()
    assert result['status'] == 'SUCCEEDED', result
    assert len(seen) >= 2 and seen[0] != seen[1]


def test_collision_scan_method_is_forwarded_to_collision_engine(monkeypatch):
    from app.tasks.next_control import api
    seen = []
    def review(planned, neighbors, step, policy, *args, **kwargs):
        seen.append(policy.distance_method)
        return {'status': 'COMPLETED', 'results': [dict(neighbor_survey_version_id=1, sf=2,
            sf_status='VALID', min_distance=10)]}
    monkeypatch.setattr(api.collision_client, 'review', review)
    result = client.post(PATH + '/sample', json={
        'engineering_limits': LIMITS, 'with_neighbor': True, 'scan_method': 'closest',
        'collision_scene_method': 'SYT_5435_9_3_4',
        'objective_weights': {'path_position': 2, 'terminal_position': 2.5, 'path_inclination': 5,
            'path_direction': 7.5, 'terminal_direction': 12.5, 'sliding': 0.2, 'toolface_smoothness': 1},
    }).json()
    assert result['status'] == 'SUCCEEDED', result
    assert seen and set(seen) == {'closest'}
    settings = result['collision_settings']
    assert settings['scan_method'] == 'closest'
    assert settings['collision_scene_method'] == 'SYT_5435_9_3_4'
    assert settings['constraint'] == 'SEPARATION_FACTOR_AND_CENTER_DISTANCE'
    assert settings['scene_audit']['method'] == 'SYT_5435_9_3_4'
    assert settings['scene_audit']['status'] == 'COMPLETED'
    assert isinstance(settings['scene_audit']['requires_avoidance'], bool)


def test_invalid_hidden_neighbor_or_screening_bound_cannot_pass():
    from app.tasks.next_control.api import CollisionUnavailable, EngineeringLimits, _collision_summary
    limits = EngineeringLimits(**LIMITS)
    pair = dict(neighbor_survey_version_id=1, sf=2, sf_status='VALID', min_distance=10)
    unbounded = dict(neighbor_survey_version_id=2, sf=None, sf_status='UNBOUNDED', min_distance=20)
    assert _collision_summary({'status': 'COMPLETED', 'results': [pair, unbounded]}, {1, 2}, limits)['minimum_sf'] == 2
    for scan in (dict(results=[pair, unbounded | {'sf_status': 'UNKNOWN'}]),
                 dict(results=[pair, pair], screened_pairs=[dict(neighbor_survey_version_id=2, lower_bound_sf=3, lower_bound_distance=20)]),
                 dict(results=[pair], screened_pairs=[dict(neighbor_survey_version_id=2, lower_bound_sf=None, lower_bound_distance=20)])):
        with pytest.raises(CollisionUnavailable):
            _collision_summary({'status': 'COMPLETED', **scan}, {1, 2}, limits)
