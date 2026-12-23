"""整单根的约束、代价与接口回归，使用合成轨道。"""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from app.tasks.next_control.steering_backend import SteeringMpcConfig, build_long_single_lengths, predict_steering_mode
from app.tasks.next_control.steering_backend import steering_mpc as mpc

ROOT = Path(__file__).resolve().parents[1] / 'app/tasks/next_control'


def build_section(**options):
    # 参考轨道每 30 m 增斜 6°，工具面为零时全滑动可准确跟踪。
    design = [
        dict(md=1000.0, inclination=25.0, azimuth=90.0),
        dict(md=1060.0, inclination=37.0, azimuth=90.0),
    ]
    start = dict(design[0], north=0.0, east=0.0, tvd=1000.0)
    cfg = SteeringMpcConfig(weight_sliding=0, singles_per_stand=2, **options)
    return predict_steering_mode(start, design, cfg, (0, 0, 1000))


@pytest.mark.parametrize("cap, expected, longest", [
    (0, [1, 1, 1, 1], 36.0),
    (18, [1, 1, 0, 1], 18.0),
    (8, [0, 0, 0, 0], 0.0),
])
def test_cap_carries_across_stands(cap, expected, longest):
    plan = build_section(forecast_length_m=36, max_continuous_slide_m=cap)
    steps = plan["single_instructions"]
    assert [r["stand_index"] for r in steps] == [1, 1, 2, 2]
    assert [r["mode_code"] for r in steps] == expected
    assert plan["summary"]["max_single_slide_m"] == longest
    for r in steps:
        assert r["switch_md"] is None and r["sliding_ratio"] == r["mode_code"]
        assert (r["toolface_deg"] is None) == (r["mode_code"] == 0)
        assert r["slide_length_m"] * r["composite_length_m"] == 0
        assert r["slide_length_m"] + r["composite_length_m"] == r["length_m"]


@pytest.mark.parametrize("length", [15.0, 15.003, 18.2])
def test_length_weighting(length):
    plan = build_section(forecast_length_m=length, max_continuous_slide_m=9)
    s = plan["summary"]
    assert s["total_singles"] == 2 and s["slide_singles"] == 1
    assert s["slide_length_m"] == 9 and s["total_length_m"] == length
    assert s["sliding_ratio"] == round(9 / length, 4)
    assert s["sliding_ratio"] + s["composite_ratio"] == pytest.approx(1)


def test_end_of_reference_and_short_tail():
    assert build_long_single_lengths(18.3, 9) == [9, 9.3]
    assert build_long_single_lengths(18.31, 9) == [9, 9, 0.31]
    plan = build_section(forecast_length_m=200, max_continuous_slide_m=8)
    assert plan["next_stand_station"]["md"] == 1060
    assert plan["summary"]["total_length_m"] == 60
    assert plan["single_instructions"][-1]["length_m"] == 6
    assert len(plan["simulated_trajectory"]) == 1 + 3 * 7


def test_objective_matches_equation():
    # 独立按文档逐项累计，使用不等长单根，角差从 359° 跨到 1°。
    cfg = SteeringMpcConfig(weight_inclination=4.5, weight_sliding=0.6)
    design = [dict(md=0, inclination=30, azimuth=90), dict(md=30, inclination=30, azimuth=90)]
    ref = mpc._ReferenceInterpolator(mpc.compute_minimum_curvature(design))
    pos = np.array([0.5, 0.0, 0.0])
    inc, azi = np.deg2rad([31.0, 91.0])
    lengths, faces = [9., 6.], [359., 1.]
    actual = mpc._evaluate_stand_candidates(
        pos, inc, azi, 0., lengths, (1, 1), np.array([faces]), ref, cfg
    )[0]
    components = mpc._evaluate_stand_candidates(
        np.array([0.5, 0.0, 0.0]), np.deg2rad(31.0), np.deg2rad(91.0), 0.,
        lengths, (1, 1), np.array([faces]), ref, cfg, return_components=True,
    )
    md = expected = 0.
    reference_tangent = np.array([0., 0.5, math.sqrt(0.75)])
    for length, face in zip(lengths, faces):
        for _ in range(3):
            md += length / 3
            pos, inc, azi = mpc.propagate_spatial_arc_batch(
                pos, inc, azi, length / 3, math.radians(6) / 30, math.radians(face)
            )
            direction = np.array([math.sin(inc) * math.cos(azi), math.sin(inc) * math.sin(azi), math.cos(inc)])
            distance_sq = np.linalg.norm(pos - md * reference_tangent) ** 2
            direction_sq = np.linalg.norm(direction - reference_tangent) ** 2
            expected += distance_sq + 4.5 * ((inc - math.radians(30)) ** 2 + 1.5 * direction_sq)
    expected += 2.5 * (distance_sq + 4.5 * direction_sq)
    expected += 0.6 * (15 / 9) + 0.02 * math.radians(2) ** 2
    assert actual == pytest.approx(expected, abs=1e-10)
    assert sum(float(value[0]) for value in components.values()) == pytest.approx(actual, abs=1e-10)


def test_objective_weights_are_independently_configurable():
    cfg = SteeringMpcConfig(objective_weights={
        "path_position": 2.0, "terminal_position": 3.0, "path_inclination": 4.0,
        "path_direction": 5.0, "terminal_direction": 6.0, "sliding": 7.0,
        "toolface_smoothness": 8.0,
    })
    design = [dict(md=0, inclination=30, azimuth=90), dict(md=30, inclination=30, azimuth=90)]
    ref = mpc._ReferenceInterpolator(mpc.compute_minimum_curvature(design))
    args = (np.array([0.5, 0.0, 0.0]), np.deg2rad(31.0), np.deg2rad(91.0), 0.,
            [9., 9.], (1, 1), np.array([[30., 40.]]), ref)
    weighted = mpc._evaluate_stand_candidates(*args, cfg, return_components=True)
    default_cfg = SteeringMpcConfig()
    default = mpc._evaluate_stand_candidates(*args, default_cfg, return_components=True)
    assert weighted["path_position"][0] == pytest.approx(default["path_position"][0] * 2)
    assert weighted["terminal_position"][0] == pytest.approx(default["terminal_position"][0] * 1.2)
    assert weighted["path_inclination"][0] == pytest.approx(default["path_inclination"][0] * 0.8)
    assert weighted["path_direction"][0] == pytest.approx(default["path_direction"][0] * (5 / 7.5))
    assert weighted["terminal_direction"][0] == pytest.approx(default["terminal_direction"][0] * (6 / 12.5))
    assert weighted["sliding"][0] == pytest.approx(14.0)
    assert weighted["toolface_smoothness"][0] == pytest.approx(default["toolface_smoothness"][0] * 8)
    assert weighted["toolface_smoothness"][0] > 0
    with pytest.raises(ValueError):
        SteeringMpcConfig(objective_weights={"unknown": 1})
    with pytest.raises(ValueError):
        SteeringMpcConfig(objective_weights={"sliding": float("nan")})


@pytest.mark.parametrize("args", [
    {"single_length_m": 0}, {"singles_per_stand": 5}, {"forecast_length_m": -1},
    {"weight_sliding": float("nan")}, {"algorithm": "unknown"}, {"max_continuous_slide_m": -1},
])
def test_reject_invalid_config(args):
    with pytest.raises(ValueError):
        SteeringMpcConfig(**args)


def test_sample_and_http_contract():
    from fastapi.testclient import TestClient
    from app.tasks.next_control.server import app

    client = TestClient(app)
    url = "/api/algorithm/steering-mode/predict"
    sample = json.loads((ROOT / "sample_data/request.json").read_text(encoding="utf-8"))
    res = client.post(url, json=sample)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["algorithm"] == "discrete_single"
    expected = json.loads((ROOT / "sample_output/steering_result.json").read_text(encoding="utf-8"))
    for key in ("total_length_m", "slide_length_m", "composite_length_m", "sliding_ratio",
                "composite_ratio", "max_single_slide_m", "objective_cost"):
        assert out["summary"][key] == pytest.approx(expected["summary"][key], abs=1e-4)
    costs = out["summary"]["objective_components"]
    assert set(costs) == {"path_position", "terminal_position", "path_inclination", "path_direction",
                          "terminal_direction", "sliding", "toolface_smoothness", "total"}
    assert sum(costs[key] for key in costs if key != "total") == pytest.approx(costs["total"], abs=1e-3)
    assert costs["total"] == pytest.approx(out["summary"]["objective_cost"], abs=1e-4)
    assert [s["mode_code"] for s in out["single_instructions"]] == [1, 0, 0, 1, 1, 0, 1, 1, 0]
    for changes in [
        {"algorithm": "unsupported"}, {"max_continuous_slide_m": -1}, {"other_solver_option": 1},
        {"current_station": {**sample["current_station"], "md": 2000}},
        {"design_trajectory": {**sample["design_trajectory"], "canonical_coordinates": True}},
        {"design_trajectory": {"stations": sample["design_trajectory"]["stations"][::-1]}},
    ]:
        assert client.post(url, json={**sample, **changes}).status_code == 422
