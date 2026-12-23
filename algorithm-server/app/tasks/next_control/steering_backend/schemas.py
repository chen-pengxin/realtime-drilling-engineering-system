"""导向模式与滑动/复合比例规划 HTTP 接口输入校验契约。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StationInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    north: float | None = None
    east: float | None = None
    tvd: float | None = None
    md: float = Field(ge=0)
    inclination: float = Field(ge=0, le=180)
    azimuth: float
    source: str = "MEASURED"
    predicted: bool = False


class SurveyInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    canonical_coordinates: bool = False
    stations: list[StationInput] = Field(min_length=2)
    origin_north: float = 0.0
    origin_east: float = 0.0
    origin_tvd: float = 0.0


class SteeringModeInput(BaseModel):
    """无钻速深度域单根/立根导向模式与滑动/复合比例规划输入契约。"""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    algorithm: Literal["discrete_single"] = "discrete_single"
    well_group_id: int | None = Field(default=None, gt=0)
    field_id: int | None = Field(default=None, gt=0)
    well_id: int | None = Field(default=None, gt=0)
    wellbore_id: int | None = Field(default=None, gt=0)
    actual_survey_version_id: int | None = Field(default=None, gt=0)
    design_survey_version_id: int | None = Field(default=None, gt=0)
    current_station: StationInput
    design_trajectory: SurveyInput
    max_dogleg_deg_per_30m: float = Field(default=6.0, gt=0, le=30.0)
    rotary_dogleg_deg_per_30m: float = Field(default=0.0, ge=0, le=10.0)
    rotary_toolface_deg: float = Field(default=0.0, ge=0, lt=360.0)
    single_length_m: float = Field(default=9.0, ge=3.0, le=20.0)
    singles_per_stand: int = Field(default=3, ge=1, le=4)
    forecast_length_m: float | None = Field(default=None, gt=0, le=10000.0)
    max_continuous_slide_m: float = Field(
        default=27.0, ge=0, le=500.0, description="连续滑动进尺上限（m），跨立根累计，0 表示不限"
    )
    weight_inclination: float = Field(default=5.0, ge=0, le=1000.0)
    weight_sliding: float = Field(default=0.2, ge=0, le=100.0)
    objective_weights: dict[str, float] = Field(default_factory=dict)
    composite_display_toolface_deg: float = Field(default=270.0, ge=0, lt=360.0)

    @model_validator(mode="after")
    def validate_station_coords(self):
        st = self.current_station
        if st.north is None or st.east is None or st.tvd is None:
            raise ValueError("起算测点必须包含完整的北向、东向和垂深坐标 (North/East/TVD)")
        if self.design_trajectory.canonical_coordinates and any(
            None in (s.north, s.east, s.tvd) for s in self.design_trajectory.stations
        ):
            raise ValueError("canonical_coordinates 为 true 时每个参考测点都需提供完整坐标")
        return self
