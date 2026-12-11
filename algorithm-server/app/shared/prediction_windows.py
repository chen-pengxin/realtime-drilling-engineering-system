"""Configured sensor-to-bit, control and trend windows; lengths are metres."""
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal


class PredictionWindows(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    zero_length_m: float = Field(default=10, ge=0, le=30)
    rod_length_m: float = Field(default=9, gt=0, le=30)
    control_rods: int = Field(default=1, ge=1, le=100)
    trend_rods: int = Field(default=3, ge=1, le=100)
    control_mode: Literal['RODS','METRES'] = 'RODS'
    trend_mode: Literal['RODS','METRES'] = 'METRES'
    control_length_m: float | None = Field(default=None, gt=0, le=1000)
    trend_length_m: float | None = Field(default=28, gt=0, le=1000)
    enabled_windows: list[Literal['ZERO','NC','NP']] = Field(default_factory=lambda:['ZERO','NC','NP'], min_length=1, max_length=3)
    display_windows: list[Literal['ZERO','NC','NP']] = Field(default_factory=lambda:['NP'], min_length=1, max_length=3)

    @model_validator(mode='before')
    @classmethod
    def rods_without_unit(cls, values):
        # 只给单根数或单根长度、没有写单位的输入，仍按单根数计算
        if isinstance(values, dict) and values.get('trend_mode') is None and (
                values.get('trend_rods') is not None or values.get('rod_length_m') is not None):
            return {**values, 'trend_mode': 'RODS'}
        return values

    @model_validator(mode='after')
    def ordered(self):
        if len(set(self.enabled_windows))!=len(self.enabled_windows) or len(set(self.display_windows))!=len(self.display_windows):
            raise ValueError('预测范围不能重复选择')
        if not set(self.display_windows).issubset(self.enabled_windows):
            raise ValueError('预测图展示范围必须包含在启用的预测范围内')
        if self.control_horizon() > self.trend_horizon() + 1e-9:
            raise ValueError('控制范围Nc不能大于趋势判断范围Np')
        if self.trend_horizon() > 1000:
            raise ValueError('趋势预测长度不得超过1000m')
        return self

    def control_horizon(self):
        return float(self.control_length_m) if self.control_mode == 'METRES' and self.control_length_m is not None else self.control_rods*self.rod_length_m

    def trend_horizon(self):
        return float(self.trend_length_m) if self.trend_mode == 'METRES' and self.trend_length_m is not None else self.trend_rods*self.rod_length_m

    def horizons(self):
        horizon=max((self.window_horizon(name) for name in self.enabled_windows),default=0.)
        values={i*self.rod_length_m for i in range(int(horizon//self.rod_length_m)+1)}
        values.update(self.window_horizon(name) for name in self.enabled_windows)
        return sorted(values)

    def window_horizon(self, name):
        if name == 'ZERO':
            return 0.0
        if name == 'NC':
            return self.control_horizon()
        if name == 'NP':
            return self.trend_horizon()
        raise ValueError('未知预测范围')

    def selected_end(self, last_md, bit_md=None):
        bit = float(last_md)+self.zero_length_m if bit_md is None else float(bit_md)
        selected = max(self.enabled_windows, key=self.window_horizon)
        return {'window':selected, 'md':bit+self.window_horizon(selected),
                'horizon_m':self.window_horizon(selected)}

    def positions(self, last_md, bit_md=None):
        bit = float(last_md)+self.zero_length_m if bit_md is None else float(bit_md)
        selected_end = self.selected_end(last_md, bit)
        return {**self.model_dump(), 'last_measured_md':float(last_md), 'bit_md':bit,
                'control_end_md':bit+self.control_horizon(),
                'trend_end_md':bit+self.trend_horizon(),
                'selected_end_md':selected_end['md'],
                'selected_window':selected_end['window'],
                'selected_horizon_m':selected_end['horizon_m']}
