from fastapi.testclient import TestClient
import pytest

from next_control.app import app


@pytest.fixture

def payload():
    return {
        "wellbore_id": 17,
        "source_survey_version_id": 29,
        "current_md": 1500,
        "control_end_md": 1518,
        "measured_inclination_deg": 32.5,
        "measured_azimuth_deg": 124,
        "drilling_parameters": {
            "weight_on_bit_kn": 85,
            "rotary_speed_rpm": 60,
            "flow_rate_lpm": 1800,
            "pump_pressure_mpa": 12.5,
            "mode": "SLIDE",
            "toolface_deg": 42,
        },
        "motor": {"specification": "synthetic-7/8", "bend_angle_deg": 1.5},
        "formation_dip_deg": 18,
        "formation_dip_azimuth_deg": 90,
        "segments": [
            {"start_md": 1500, "end_md": 1504, "mode": "SLIDE", "toolface_deg": 42},
            {"start_md": 1504, "end_md": 1518, "mode": "ROTARY", "toolface_deg": None},
        ],
    }


def test_next_control_endpoint_returns_first_action_and_full_schedule(payload):
    client = TestClient(app)
    assert client.get("/health").json()["service"] == "next-control"
    response = client.post("/api/next-control/plan", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "PROPOSED"
    assert result["execution_state"] == "REQUIRES_OPERATOR_CONFIRMATION"
    assert result["next_control"] == payload["segments"][0]
    assert result["input_context"]["drilling_parameters"]["pump_pressure_mpa"] == 12.5
    assert len(result["schedule"]) == 2


def test_next_control_rejects_missing_slide_toolface(payload):
    payload["segments"][0]["toolface_deg"] = None
    response = TestClient(app).post("/api/next-control/plan", json=payload)
    assert response.status_code == 422


def test_next_control_rejects_noncontiguous_window(payload):
    payload["segments"][1]["start_md"] = 1505
    response = TestClient(app).post("/api/next-control/plan", json=payload)
    assert response.status_code == 422


def test_next_control_rejects_unpaired_optional_formation_dip(payload):
    payload["formation_dip_azimuth_deg"] = None
    response = TestClient(app).post("/api/next-control/plan", json=payload)
    assert response.status_code == 422
