from dataclasses import fields
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .steering_backend import SteeringMpcConfig, predict_steering_mode
from .steering_backend.schemas import SteeringModeInput

router = APIRouter()


class NextControlInput(SteeringModeInput):
    # Bound interactive runs separately from the upstream offline limit.
    forecast_length_m: Annotated[float | None, Field(gt=0, le=180)] = None


@router.post('/internal/trajectory-plan/next-control')
def next_control(payload: NextControlInput):
    design = payload.design_trajectory
    rows = [s.model_dump() for s in design.stations]
    if not design.canonical_coordinates:
        raise HTTPException(422, '下步规划要求使用统一坐标基准下的完整轨迹')
    if any(a['md'] >= b['md'] for a, b in zip(rows, rows[1:])):
        raise HTTPException(422, '参考轨迹测深必须严格递增')
    try:
        cfg = SteeringMpcConfig(**{f.name: getattr(payload, f.name) for f in fields(SteeringMpcConfig)})
        result = predict_steering_mode(payload.current_station.model_dump(), rows, cfg)
    except (ValueError, RuntimeError) as error:
        raise HTTPException(422, str(error)) from error
    return {key: result[key] for key in (
        'single_instructions', 'simulated_trajectory', 'reference_segment', 'summary', 'parameters',
    )}
