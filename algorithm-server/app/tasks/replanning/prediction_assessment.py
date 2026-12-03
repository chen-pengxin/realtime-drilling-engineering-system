"""Endpoint plane deviations against the design at the same measured depth."""
import math
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from app.shared.prediction_windows import PredictionWindows
from app.shared.trajectory.min_curvature import SurveyStation, interpolate_segment


class PlaneLimit(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    enabled: StrictBool = False
    threshold_m: float = Field(default=5, gt=0, le=10000)


class DeviationPlanes(BaseModel):
    model_config = ConfigDict(extra='forbid')
    horizontal: PlaneLimit = Field(default_factory=PlaneLimit)
    vertical: PlaneLimit = Field(default_factory=PlaneLimit)
    normal: PlaneLimit = Field(default_factory=lambda:PlaneLimit(enabled=True))


def station_at(rows, md):
    if len(rows)<2:
        raise ValueError('预测偏离判断缺少完整的设计或预测轨迹')
    stations=[]
    for row in rows:
        values=[float(row[k]) for k in ('md','inclination','azimuth','north','east','tvd')]
        if not all(math.isfinite(v) for v in values):raise ValueError('轨迹中含非有限数值')
        stations.append(SurveyStation(*values))
    if any(b.md<=a.md for a,b in zip(stations,stations[1:])):
        raise ValueError('轨迹测深必须严格递增')
    if md<stations[0].md-1e-6 or md>stations[-1].md+1e-6:
        raise ValueError('设计或模型预测未覆盖Np终点，不能给出无需再规划结论')
    for row in stations:
        if abs(row.md-md)<1e-6:return row
    for a,b in zip(stations,stations[1:]):
        if a.md<md<b.md:return interpolate_segment(a,b,md)
    raise ValueError('无法匹配预测终点')


def evaluate(context, start_md):
    start_md=float(context.get('last_measured_md',start_md))
    if not math.isfinite(start_md):raise ValueError('最新实测点测深必须为有限值')
    windows=PredictionWindows.model_validate(context.get('windows') or {})
    bit=float(context.get('bit_md',start_md+windows.zero_length_m))
    if not math.isfinite(bit) or bit<start_md:raise ValueError('钻头测深不能小于最新实测点测深')
    positions=windows.positions(start_md,bit)
    md=positions['trend_end_md']
    predicted=station_at(context.get('predicted_stations') or [],md)
    policy=DeviationPlanes.model_validate(context.get('planes') or {})
    if not any(getattr(policy,k).enabled for k in ('horizontal','vertical','normal')):
        return {'status':'COMPLETED','scene':'NO_ADJUSTMENT','requires_adjustment':False,'assessment_basis':'COLLISION_ONLY',
                'prediction_window':positions,'predicted_endpoint':predicted.to_dict(),'exceeded_planes':[],
                'planes':{k:{**getattr(policy,k).model_dump(),'value_m':None,'exceeded':False} for k in ('horizontal','vertical','normal')},
                'reason':'未选择偏离判断平面，仅按完整预测井段的防碰结果判断'}
    design=station_at(context.get('design_stations') or [],md)
    delta=np.array([predicted.north-design.north,predicted.east-design.east,predicted.tvd-design.tvd])
    i,a=np.radians([design.inclination,design.azimuth])
    along=float(delta@np.array([math.cos(a),math.sin(a),0]))
    lateral=float(delta@np.array([-math.sin(a),math.cos(a),0]))
    normal_i=along*math.cos(i)-float(delta[2])*math.sin(i)
    magnitudes={'horizontal':math.hypot(delta[0],delta[1]),
                'vertical':math.hypot(along,delta[2]),
                'normal':math.hypot(normal_i,lateral)}
    planes={name:{**limit.model_dump(),'value_m':magnitudes[name],
                  'exceeded':limit.enabled and magnitudes[name]>limit.threshold_m}
            for name,limit in ((k,getattr(policy,k)) for k in ('horizontal','vertical','normal'))}
    active=[k for k,row in planes.items() if row['exceeded']]
    scene='NO_ADJUSTMENT'
    if active:
        # Use only the selected, exceeded planes to identify the correction.
        # These are spatial errors, never fixed inclination/azimuth gates.
        turn=0.; inclination=0.; signed=0.
        for name in active:
            threshold=planes[name]['threshold_m']
            if name in ('horizontal','normal'):turn=max(turn,abs(lateral)/threshold)
            component=along*math.cos(i) if name=='horizontal' else normal_i
            score=abs(component)/threshold
            if score>inclination:inclination=score;signed=component
        if abs(math.sin(i))<1e-8 and (abs(along)>1e-8 or abs(lateral)>1e-8):scene='BUILD'
        elif turn>inclination:scene='TURN'
        elif abs(signed)>1e-8:scene='BUILD' if signed<0 else 'DROP'
        else:scene='HOLD'
    return {'status':'COMPLETED','scene':scene,'requires_adjustment':bool(active),'assessment_basis':'PREDICTED_ENDPOINT_PLANES',
            'prediction_window':positions,'planes':planes,'exceeded_planes':active,
            'design_endpoint':design.to_dict(),'predicted_endpoint':predicted.to_dict(),
            'north_difference_m':float(delta[0]),'east_difference_m':float(delta[1]),
            'tvd_difference_m':float(delta[2]),'normal_inclination_component_m':normal_i,
            'lateral_component_m':lateral,'reason':'预测Np终点的所选平面偏差超限' if active else '预测Np终点的所选平面偏差未超限'}
