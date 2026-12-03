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
    policy=DeviationPlanes.model_validate(context.get('planes') or {})
    md=positions['trend_end_md']
    predicted=station_at(context.get('predicted_stations') or [],md)
    if not any(getattr(policy,k).enabled for k in ('horizontal','vertical','normal')):
        return {'status':'COMPLETED','scene':'NO_ADJUSTMENT','requires_adjustment':False,'assessment_basis':'COLLISION_ONLY',
                'prediction_window':positions,'predicted_endpoint':predicted.to_dict(),'exceeded_planes':[],
                'planes':{k:{**getattr(policy,k).model_dump(),'value_m':None,'exceeded':False} for k in ('horizontal','vertical','normal')},
                'reason':'未选择偏离判断平面，仅按完整预测井段的防碰结果判断'}
    samples=[]
    for index in range(windows.trend_rods+1):
        horizon=0. if index==0 else index*windows.rod_length_m
        point_md=positions['bit_md']+horizon
        point=station_at(context.get('predicted_stations') or [],point_md)
        design_point=station_at(context.get('design_stations') or [],point_md)
        delta=np.array([point.north-design_point.north,point.east-design_point.east,point.tvd-design_point.tvd])
        i,a=np.radians([design_point.inclination,design_point.azimuth])
        along=float(delta@np.array([math.cos(a),math.sin(a),0]))
        lateral=float(delta@np.array([-math.sin(a),math.cos(a),0]))
        normal_i=along*math.cos(i)-float(delta[2])*math.sin(i)
        magnitudes={'horizontal':math.hypot(delta[0],delta[1]),'vertical':math.hypot(along,delta[2]),'normal':math.hypot(normal_i,lateral)}
        planes={name:{**limit.model_dump(),'value_m':magnitudes[name],'exceeded':limit.enabled and magnitudes[name]>limit.threshold_m}
                for name,limit in ((k,getattr(policy,k)) for k in ('horizontal','vertical','normal'))}
        samples.append({'index':index,'horizon_m':horizon,'md':point_md,'design':design_point.to_dict(),'predicted':point.to_dict(),
                        'planes':planes,'delta_north_m':float(delta[0]),'delta_east_m':float(delta[1]),'delta_tvd_m':float(delta[2]),
                        'normal_inclination_component_m':normal_i,'lateral_component_m':lateral})
    final=samples[-1]
    planes={}
    for name in ('horizontal','vertical','normal'):
        limit=getattr(policy,name);worst=max(samples,key=lambda sample:sample['planes'][name]['value_m'])
        planes[name]={**limit.model_dump(),'value_m':worst['planes'][name]['value_m'],'md':worst['md'],
                      'exceeded':any(sample['planes'][name]['exceeded'] for sample in samples)}
    active=sorted(name for name,row in planes.items() if row['exceeded'])
    scene='NO_ADJUSTMENT'
    if active:
        # Use only the selected, exceeded planes to identify the correction.
        # These are spatial errors, never fixed inclination/azimuth gates.
        turn=0.; inclination=0.; signed=0.
        for name in active:
            threshold=planes[name]['threshold_m']
            strongest=max((sample for sample in samples if sample['planes'][name]['exceeded']),key=lambda sample:sample['planes'][name]['value_m'])
            if name in ('horizontal','normal'):turn=max(turn,abs(strongest['lateral_component_m'])/threshold)
            component=strongest['delta_north_m'] if name=='horizontal' else strongest['normal_inclination_component_m']
            score=abs(component)/threshold
            if score>inclination:inclination=score;signed=component
        if abs(math.sin(i))<1e-8 and (abs(along)>1e-8 or abs(lateral)>1e-8):scene='BUILD'
        elif turn>inclination:scene='TURN'
        elif abs(signed)>1e-8:scene='BUILD' if signed<0 else 'DROP'
        else:scene='HOLD'
    return {'status':'COMPLETED','scene':scene,'requires_adjustment':bool(active),'assessment_basis':'PREDICTED_ROD_ENDPOINT_PLANES',
            'prediction_window':positions,'planes':planes,'plane_samples':samples,'exceeded_planes':active,
            'design_endpoint':final['design'],'predicted_endpoint':final['predicted'],
            'north_difference_m':final['delta_north_m'],'east_difference_m':final['delta_east_m'],'tvd_difference_m':final['delta_tvd_m'],
            'normal_inclination_component_m':final['normal_inclination_component_m'],'lateral_component_m':final['lateral_component_m'],
            'reason':'Np单根范围内的所选平面存在超限位置' if active else 'Np单根范围内的所选平面均未超限'}
