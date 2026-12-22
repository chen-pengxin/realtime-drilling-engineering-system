"""独立单根/立柱导向模式与滑动/复合比例规划后端包单元测试。"""
from __future__ import annotations

import math
import numpy as np

from app.tasks.next_control.steering_backend import (
    SteeringMpcConfig,
    compute_minimum_curvature,
    euler_to_quaternion,
    predict_steering_mode,
    quaternion_to_euler,
    slide_sheet_to_csv,
)


def _sample_curved_well():
    design_stations = [
        {"md": 1600.0, "inclination": 26.0, "azimuth": 110.0},
        {"md": 1648.7, "inclination": 28.0, "azimuth": 115.0},
        {"md": 1730.0, "inclination": 33.5, "azimuth": 128.0},
        {"md": 1820.0, "inclination": 38.0, "azimuth": 140.0},
        {"md": 1900.0, "inclination": 38.0, "azimuth": 140.0},
    ]
    origin = (120.0, 240.0, 1450.0)
    computed = compute_minimum_curvature(design_stations, origin)
    tie_on = computed[1]
    start_station = {
        "md": tie_on.md,
        "inclination": tie_on.inclination,
        "azimuth": tie_on.azimuth,
        "north": tie_on.north,
        "east": tie_on.east,
        "tvd": tie_on.tvd,
    }
    return start_station, [s.to_dict() for s in computed], origin


def test_quaternion_euler_roundtrip():
    for inc_deg in (5.0, 32.5, 60.0, 88.4):
        for azi_deg in (0.0, 42.0, 137.5, 255.0):
            for tf_deg in (0.0, 68.0, 180.0, 270.0):
                q = euler_to_quaternion(
                    math.radians(inc_deg), math.radians(azi_deg), math.radians(tf_deg)
                )
                assert math.isclose(float(np.linalg.norm(q)), 1.0, abs_tol=1e-9)
                rec_inc, rec_azi, rec_tf = quaternion_to_euler(q)
                assert math.isclose(math.degrees(float(rec_inc)), inc_deg, abs_tol=1e-6)
                assert math.isclose(math.degrees(float(rec_azi)) % 360.0, azi_deg % 360.0, abs_tol=1e-6)
                assert math.isclose(math.degrees(float(rec_tf)) % 360.0, tf_deg % 360.0, abs_tol=1e-6)


def test_single_stand_and_rolling_slide_cap():
    start_station, design_raw, origin = _sample_curved_well()
    # 1) 默认单立柱（3 根单根 = 27 m）
    res_stand = predict_steering_mode(
        start_station,
        design_raw,
        config=SteeringMpcConfig(max_dogleg_deg_per_30m=6.0, single_length_m=9.0, singles_per_stand=3),
        design_origin=origin,
    )
    assert res_stand["status"] == "SUCCEEDED"
    assert res_stand["method"] == "DEPTH_DOMAIN_STAND_SINGLE"
    assert len(res_stand["single_instructions"]) == 3
    s = res_stand["summary"]
    assert math.isclose(s["sliding_ratio"] + s["composite_ratio"], 1.0, abs_tol=1e-4)
    assert math.isclose(s["slide_length_m"] + s["composite_length_m"], 27.0, abs_tol=1e-2)
    csv_text = slide_sheet_to_csv(res_stand["slide_sheet"])
    assert "井段/m,钻井方式" in csv_text

    # 2) 长井段逐立柱滚动规划（90 m = 10 根单根）+ 跨立柱最大连续滑动约束 (<= 18 m)
    res_long = predict_steering_mode(
        start_station,
        design_raw,
        config=SteeringMpcConfig(
            forecast_length_m=90.0,
            max_dogleg_deg_per_30m=6.5,
            single_length_m=9.0,
            singles_per_stand=3,
            max_continuous_slide_m=18.0,
        ),
        design_origin=origin,
    )
    assert len(res_long["single_instructions"]) == 10
    assert res_long["summary"]["max_single_slide_m"] <= 18.05
    assert res_long["summary"]["constraints_satisfied"] is True


def test_straight_hold_prefers_full_composite():
    design_stations = [
        {"md": 1000.0, "inclination": 30.0, "azimuth": 90.0},
        {"md": 1100.0, "inclination": 30.0, "azimuth": 90.0},
    ]
    computed = compute_minimum_curvature(design_stations, (0.0, 0.0, 1000.0))
    start = computed[0].to_dict()
    res = predict_steering_mode(
        start,
        [s.to_dict() for s in computed],
        config=SteeringMpcConfig(max_dogleg_deg_per_30m=6.0),
        design_origin=(0.0, 0.0, 1000.0),
    )
    assert res["summary"]["sliding_ratio"] == 0.0
    assert res["summary"]["composite_ratio"] == 1.0


def test_standalone_fastapi_server():
    from fastapi.testclient import TestClient
    from app.tasks.next_control.server import app

    start_station, design_raw, origin = _sample_curved_well()
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    resp = client.post(
        "/api/algorithm/steering-mode/predict",
        json={
            "current_station": start_station,
            "design_trajectory": {
                "canonical_coordinates": True,
                "origin_north": origin[0],
                "origin_east": origin[1],
                "origin_tvd": origin[2],
                "stations": [
                    {
                        "md": s["md"],
                        "inclination": s["inclination"],
                        "azimuth": s["azimuth"],
                        "north": s["north"],
                        "east": s["east"],
                        "tvd": s["tvd"],
                    }
                    for s in design_raw
                ],
            },
            "forecast_length_m": 54.0,
            "max_dogleg_deg_per_30m": 6.0,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["method"] == "DEPTH_DOMAIN_STAND_SINGLE"
    assert body["summary"]["total_singles"] == 6
