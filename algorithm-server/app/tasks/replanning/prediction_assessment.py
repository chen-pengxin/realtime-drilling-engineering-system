"""Normal-plane and design-surface projection deviations at predicted positions."""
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
    if not rows:
        raise ValueError('预测偏离判断缺少完整的设计或预测轨迹')
    stations=[]
    for row in rows:
        values=[float(row[k]) for k in ('md','inclination','azimuth','north','east','tvd')]
        if not all(math.isfinite(v) for v in values):raise ValueError('轨迹中含非有限数值')
        stations.append(SurveyStation(*values))
    if any(b.md<=a.md for a,b in zip(stations,stations[1:])):
        raise ValueError('轨迹测深必须严格递增')
    if len(stations)==1:
        if abs(stations[0].md-md)<1e-6:return stations[0]
        raise ValueError('单点预测未覆盖所选预测范围终点')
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
    md=positions['selected_end_md']
    predicted=station_at(context.get('predicted_stations') or [],md)
    if not any(getattr(policy,k).enabled for k in ('horizontal','vertical','normal')):
        return {'status':'COMPLETED','scene':'NO_ADJUSTMENT','requires_adjustment':False,'assessment_basis':'COLLISION_ONLY',
                'prediction_window':positions,'predicted_endpoint':predicted.to_dict(),'exceeded_planes':[],
                'planes':{k:{**getattr(policy,k).model_dump(),'value_m':None,'exceeded':False} for k in ('horizontal','vertical','normal')},
                'reason':'未选择偏离判断平面，仅按已启用预测范围的防碰结果判断'}
    from app.shared.trajectory.standard_geometry import comparison_point,position
    station_at(context.get('design_stations') or [], md)
    design_rows=[SurveyStation.from_record(r) for r in context.get('design_stations',[])]
    if len(design_rows)<2:raise ValueError('偏差评价需要完整设计轨道')
    previous_normal=previous_horizontal=None
    samples=[]
    max_horizon=positions['selected_horizon_m']
    horizons=windows.horizons()
    for index,horizon in enumerate(horizons):
        point_md=positions['bit_md']+horizon
        point=station_at(context.get('predicted_stations') or [],point_md)
        design_point,normal_extended=comparison_point(design_rows,point,'normal',previous_normal)
        projected,horizontal_extended=comparison_point(design_rows,point,'horizontal',previous_horizontal)
        previous_normal,previous_horizontal=design_point.md,projected.md
        delta=position(point)-position(design_point)
        projection_delta=position(point)-position(projected)
        i,a=np.radians([design_point.inclination,design_point.azimuth])
        along=float(delta@np.array([math.cos(a),math.sin(a),0]))
        lateral=float(delta@np.array([-math.sin(a),math.cos(a),0]))
        normal_i=along*math.cos(i)-float(delta[2])*math.sin(i)
        magnitudes={'horizontal':math.hypot(projection_delta[0],projection_delta[1]),'vertical':abs(float(projection_delta[2])),'normal':float(np.linalg.norm(delta))}
        planes={name:{**limit.model_dump(),'value_m':magnitudes[name],'exceeded':limit.enabled and magnitudes[name]>limit.threshold_m}
                for name,limit in ((k,getattr(policy,k)) for k in ('horizontal','vertical','normal'))}
        samples.append({'index':index,'horizon_m':horizon,'md':point_md,'design':design_point.to_dict(),'predicted':point.to_dict(),
                        'projection_design':projected.to_dict(),'normal_trend_extended':normal_extended,'projection_trend_extended':horizontal_extended,'planes':planes,'delta_north_m':float(delta[0]),'delta_east_m':float(delta[1]),'delta_tvd_m':float(delta[2]),
                        'normal_inclination_component_m':normal_i,'lateral_component_m':lateral})
    final=samples[-1]
    planes={}
    for name in ('horizontal','vertical','normal'):
        limit=getattr(policy,name);worst=max(samples,key=lambda sample:sample['planes'][name]['value_m'])
        planes[name]={**limit.model_dump(),'value_m':worst['planes'][name]['value_m'],'md':worst['md'],
                      'exceeded':any(sample['planes'][name]['exceeded'] for sample in samples)}
    active=sorted(name for name,row in planes.items() if row['exceeded'])
    scene='DEVIATION' if active else 'NO_ADJUSTMENT'
    return {'status':'COMPLETED','scene':scene,'requires_adjustment':bool(active),'assessment_basis':'DESIGN_NORMAL_AND_SURFACE_PROJECTION',
            'prediction_window':positions,'planes':planes,'plane_samples':samples,'exceeded_planes':active,
            'design_endpoint':final['design'],'predicted_endpoint':final['predicted'],
            'north_difference_m':final['delta_north_m'],'east_difference_m':final['delta_east_m'],'tvd_difference_m':final['delta_tvd_m'],
            'normal_inclination_component_m':final['normal_inclination_component_m'],'lateral_component_m':final['lateral_component_m'],
            'reason':'已启用预测范围内的所选平面存在超限位置' if active else '已启用预测范围内的所选平面均未超限'}
