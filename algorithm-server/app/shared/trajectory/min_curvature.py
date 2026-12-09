"""Application records around the supplied wellpath minimum-curvature kernel.

Coordinates are N/E/TVD positive down, azimuth clockwise from PROJECT GRID NORTH.
No numerical trajectory implementation is maintained in this application.
"""
from dataclasses import dataclass, asdict, replace
import math
import numpy as np
from wellpath.geometry.arc import tangent, minimum_curvature_increment as _increment
from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature

@dataclass(frozen=True)
class SurveyStation:
    md: float
    inclination: float
    azimuth: float
    north: float = 0.0
    east: float = 0.0
    tvd: float = 0.0
    # The interval angle and the per-30-m severity are different quantities.
    # Unknown legacy interval angles remain absent; never infer them from a
    # historic `dogleg` column whose units were not recorded.
    dogleg_angle: float | None = None
    curvature: float = 0.0
    def to_dict(self):
        row=asdict(self)
        if self.dogleg_angle is None:row.pop('dogleg_angle')
        row['dogleg']=math.degrees(self.curvature)*30
        return row

    @classmethod
    def from_record(cls,row):
        values={key:float(row.get(key) or 0) for key in cls.__dataclass_fields__ if key!='dogleg_angle'}
        values['dogleg_angle']=float(row['dogleg_angle']) if row.get('dogleg_angle') is not None else None
        return cls(**values)

_direction = tangent

def canonical_stations(rows):
    """Read already reduced coordinates; derive interval dogleg without re-integrating them.

    The gateway binds immutable stored coordinates. Re-integrating every metre
    only to discard those coordinates costs O(50 * station count) Python/native
    calls on every live refresh. Vectorized tangent angles are the same formula
    as minimum_curvature_increment, including azimuth wrap and near-zero bends.
    """
    if not rows:return []
    values=np.asarray([[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in rows],float)
    return canonical_station_values(values)


def canonical_station_values(values):
    """Apply the same survey checks and dogleg calculation to a numeric matrix."""
    values=np.array(values,dtype=float,copy=True)
    if values.ndim!=2 or values.shape[1]!=6 or not len(values):raise ValueError('归算轨迹须包含六列测点数据')
    if not np.isfinite(values).all() or np.any(values[:,0]<0) or np.any((values[:,1]<0)|(values[:,1]>180)):
        raise ValueError('测点必须为有限数，MD≥0、井斜0～180°，归算坐标须完整')
    lengths=np.diff(values[:,0])
    if np.any(lengths<=0):raise ValueError('MD values must be strictly increasing')
    values[:,2]%=360
    inc,azi=np.deg2rad(values[:,1:3]).T
    directions=np.column_stack((np.sin(inc)*np.cos(azi),np.sin(inc)*np.sin(azi),np.cos(inc)))
    bends=np.arctan2(np.linalg.norm(np.cross(directions[:-1],directions[1:]),axis=1),np.einsum('ij,ij->i',directions[:-1],directions[1:]))
    angles=np.r_[0.,np.rad2deg(bends)];curvatures=np.r_[0.,bends/lengths]
    return [SurveyStation(*v,float(a),float(k)) for v,a,k in zip(values,angles,curvatures)]

def minimum_curvature_increment(md_delta, inclination_1, azimuth_1, inclination_2, azimuth_2):
    if not math.isfinite(md_delta) or md_delta < 0: raise ValueError('段长必须是非负有限数')
    a,b=tangent(inclination_1,azimuth_1),tangent(inclination_2,azimuth_2)
    angle=float(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b)))
    return _increment(a,b,md_delta), math.degrees(angle), angle/md_delta if md_delta else 0.0

def compute_minimum_curvature(rows, origin=(0.,0.,0.)):
    records=[]
    for row in rows:
        md,inc,azi=(float(row['md']),float(row.get('inclination',row.get('inc'))),float(row.get('azimuth',row.get('azi')))) if isinstance(row,dict) else map(float,row[:3])
        if not all(map(math.isfinite,(md,inc,azi))) or md<0 or not 0<=inc<=180: raise ValueError('测点必须为有限数，MD≥0、井斜0～180°')
        if records and md<=records[-1][0]: raise ValueError('MD values must be strictly increasing')
        records.append((md,inc,azi%360))
    if not records:return []
    p=np.asarray(origin,dtype=float)
    if p.shape!=(3,) or not np.isfinite(p).all():raise ValueError('井口/首测点N/E/TVD必须为有限数')
    out=[SurveyStation(*records[0],*p,0.,0.)]
    for a,b in zip(records,records[1:]):
        delta,dogleg,k=minimum_curvature_increment(b[0]-a[0],a[1],a[2],b[1],b[2]);p=p+delta
        out.append(SurveyStation(*b,*p,dogleg,k))
    return out

def interpolate_segment(a,b,md):
    p,i,z=interpolate_minimum_curvature([a.md,b.md],[a.inclination,b.inclination],[a.azimuth,b.azimuth],[[a.north,a.east,a.tvd],[b.north,b.east,b.tvd]],[md])
    _,_,k=minimum_curvature_increment(b.md-a.md,a.inclination,a.azimuth,b.inclination,b.azimuth)
    return SurveyStation(float(md),float(i[0]),float(z[0]),*map(float,p[0]),math.degrees(k)*(md-a.md),k)

def resample_trajectory(stations,step=1.):
    if not math.isfinite(step) or step<=0:raise ValueError('扫描步长必须为正有限数')
    if len(stations)<2:return list(stations)
    out=[stations[0]]
    for a,b in zip(stations,stations[1:]):
        count=max(1,math.ceil((b.md-a.md)/step))
        for j in range(1,count+1):
            station=interpolate_segment(a,b,a.md+(b.md-a.md)*j/count)
            out.append(replace(station,dogleg_angle=math.degrees(station.curvature)*(station.md-out[-1].md)))
    return out
