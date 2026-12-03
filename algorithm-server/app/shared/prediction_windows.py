"""Configured sensor-to-bit, control and trend windows; lengths are metres."""
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PredictionWindows(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    zero_length_m: float = Field(default=10, ge=0, le=30)
    rod_length_m: float = Field(default=9, gt=0, le=30)
    control_rods: int = Field(default=1, ge=1, le=100)
    trend_rods: int = Field(default=3, ge=1, le=100)

    @model_validator(mode='after')
    def ordered(self):
        if self.control_rods > self.trend_rods:
            raise ValueError('控制范围Nc不能大于趋势判断范围Np')
        if self.rod_length_m*self.trend_rods > 1000:
            raise ValueError('趋势预测长度不能超过1000m')
        return self

    def horizons(self):
        return [i*self.rod_length_m for i in range(self.trend_rods+1)]

    def positions(self, last_md, bit_md=None):
        bit = float(last_md)+self.zero_length_m if bit_md is None else float(bit_md)
        return {**self.model_dump(), 'last_measured_md':float(last_md), 'bit_md':bit,
                'control_end_md':bit+self.control_rods*self.rod_length_m,
                'trend_end_md':bit+self.trend_rods*self.rod_length_m}
