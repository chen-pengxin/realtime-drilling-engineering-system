"""Standalone next-control service. It proposes one bounded drilling interval and never transmits rig commands."""
from __future__ import annotations

import math
import os
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DrillingParameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    weight_on_bit_kn: float = Field(ge=0, le=1000)
    rotary_speed_rpm: float = Field(ge=0, le=1000)
    flow_rate_lpm: float = Field(ge=0, le=10000)
    pump_pressure_mpa: float = Field(ge=0, le=100)
    mode: Literal["SLIDE", "ROTARY"]
    toolface_deg: float | None = Field(default=None, ge=0, lt=360)

    @model_validator(mode="after")
    def toolface_for_mode(self):
        if self.mode == "SLIDE" and self.toolface_deg is None:
            raise ValueError("滑动模式必须填写工具面角")
        if self.mode == "ROTARY" and self.toolface_deg is not None:
            raise ValueError("复合模式不设置工具面角")
        return self


class Motor(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    specification: str = Field(min_length=1, max_length=120)
    bend_angle_deg: float = Field(ge=0, le=5)


class Segment(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    start_md: float = Field(ge=0)
    end_md: float = Field(gt=0)
    mode: Literal["SLIDE", "ROTARY"]
    toolface_deg: float | None = Field(default=None, ge=0, lt=360)

    @model_validator(mode="after")
    def valid_interval(self):
        if self.end_md <= self.start_md:
            raise ValueError("下步控制井段终点必须大于起点")
        if (self.mode == "SLIDE") != (self.toolface_deg is not None):
            raise ValueError("滑动段必须有工具面角，复合段不得设置工具面角")
        return self


class ControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    wellbore_id: int | None = Field(default=None, gt=0)
    source_survey_version_id: int | None = Field(default=None, gt=0)
    current_md: float = Field(ge=0)
    control_end_md: float = Field(gt=0)
    measured_inclination_deg: float = Field(ge=0, le=180)
    measured_azimuth_deg: float = Field(ge=0, lt=360)
    drilling_parameters: DrillingParameters
    motor: Motor
    formation_dip_deg: float | None = Field(default=None, ge=0, le=90)
    formation_dip_azimuth_deg: float | None = Field(default=None, ge=0, lt=360)
    segments: list[Segment] = Field(min_length=1, max_length=100)
    model_basis: Literal["ENGINEER_PROPOSED", "HISTORICAL_CALIBRATED"] = "ENGINEER_PROPOSED"

    @model_validator(mode="after")
    def contiguous_horizon(self):
        if self.control_end_md <= self.current_md:
            raise ValueError("控制终点必须在当前钻头测深之前方")
        rows = sorted(self.segments, key=lambda row: row.start_md)
        if abs(rows[0].start_md - self.current_md) > 0.001:
            raise ValueError("首个控制井段必须从当前 MD 开始")
        if abs(rows[-1].end_md - self.control_end_md) > 0.001:
            raise ValueError("控制井段必须覆盖到控制终点")
        for left, right in zip(rows, rows[1:]):
            if abs(left.end_md - right.start_md) > 0.001:
                raise ValueError("下步控制井段必须连续且无重叠")
        self.segments = rows
        if (self.formation_dip_deg is None) != (self.formation_dip_azimuth_deg is None):
            raise ValueError("地层倾角与地层倾向须同时填写")
        return self


app = FastAPI(title="下步控制服务", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("NEXT_CONTROL_ALLOWED_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health():
    return {"status": "UP", "service": "next-control"}


@app.post("/api/next-control/plan")
def plan(payload: ControlRequest):
    """Validate and return an operator-reviewed segment schedule and its first action."""
    first = payload.segments[0]
    return {
        "status": "PROPOSED",
        "execution_state": "REQUIRES_OPERATOR_CONFIRMATION",
        "model_basis": payload.model_basis,
        "wellbore_id": payload.wellbore_id,
        "source_survey_version_id": payload.source_survey_version_id,
        "state": {
            "current_md": payload.current_md,
            "measured_inclination_deg": payload.measured_inclination_deg,
            "measured_azimuth_deg": payload.measured_azimuth_deg,
        },
        "input_context": {
            "drilling_parameters": payload.drilling_parameters.model_dump(),
            "motor": payload.motor.model_dump(),
            "formation_dip_deg": payload.formation_dip_deg,
            "formation_dip_azimuth_deg": payload.formation_dip_azimuth_deg,
        },
        "control_horizon": {"start_md": payload.current_md, "end_md": payload.control_end_md},
        "next_control": first.model_dump(),
        "schedule": [segment.model_dump() for segment in payload.segments],
        "notes": [
            "本服务独立于预测和再规划任务运行。",
            "控制方案是待工程师确认的建议，不会下发到钻机。",
            "工程响应估计须以当前井眼、BHA 及作业历史标定；未标定时不得作为现场控制依据。",
        ],
    }
