"""整单根离散立根滚动优化的独立 HTTP 接口。运行 python -m app.tasks.next_control.server 后访问 /docs。"""
from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .steering_backend import SteeringMpcConfig, predict_steering_mode
from .steering_backend.schemas import SteeringModeInput

app = FastAPI(
    title="导向模式比例 · 整单根离散立根滚动优化",
    version="1.0.0",
    description="按测深规划滑动与复合进尺，返回逐根指令、合并井段、轨迹及目标代价。",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_SAMPLE = Path(__file__).parent / "sample_data/request.json"
_EXAMPLES = {}
if _SAMPLE.is_file():
    _EXAMPLES["default"] = {
        "summary": "81 m，3 个立根，连续滑动上限 18 m",
        "value": json.loads(_SAMPLE.read_text(encoding="utf-8")),
    }


@app.get("/health")
def health():
    return {"status": "UP", "service": "steering-mode-backend"}


@app.post("/api/algorithm/steering-mode/predict")
@app.post("/api/steering-mode/predict", include_in_schema=False)
def steering_mode_predict(payload: SteeringModeInput = Body(..., openapi_examples=_EXAMPLES)):
    """每根只采用一种模式，按实际进尺汇总比例。"""
    design = payload.design_trajectory
    try:
        cfg = SteeringMpcConfig(**{f.name: getattr(payload, f.name) for f in fields(SteeringMpcConfig)})
        return predict_steering_mode(
            current_station=payload.current_station.model_dump(),
            design_stations_raw=[s.model_dump() for s in design.stations],
            config=cfg,
            design_origin=(design.origin_north, design.origin_east, design.origin_tvd),
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8018)
