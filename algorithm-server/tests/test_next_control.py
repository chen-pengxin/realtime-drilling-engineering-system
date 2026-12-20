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
