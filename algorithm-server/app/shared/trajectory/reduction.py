"""SY/T 5435-2012 §4, §10.5 and A.4/A.5 output around native MC geometry."""
import math
import numpy as np
from .min_curvature import compute_minimum_curvature,interpolate_segment
from .standard_geometry import horizontal_increment, comparison_point, horizontal_length_at, reference_convergence

def grid_azimuth(azimuth,north_reference='GRID_NORTH',magnetic_declination=0.,meridian_convergence=0.):
    if north_reference not in ('GRID_NORTH','TRUE_NORTH','MAGNETIC_NORTH'):raise ValueError('必须明确输入指北方向')
    correction=0 if north_reference=='GRID_NORTH' else -meridian_convergence+(magnetic_declination if north_reference=='MAGNETIC_NORTH' else 0)
    return (float(azimuth)+correction)%360

_GEODETIC_DATUM_CODES = {4214: 'BEIJING54', 4610: 'XIAN80', 4490: 'CGCS2000', 4326: 'WGS84'}
_DATUM_ALIASES = {
    'BEIJING54': ('BEIJING54', 'BEIJING 1954', '北京54', '北京1954'),
    'XIAN80': ('XIAN80', 'XIAN 1980', '西安80', '西安1980'),
    'CGCS2000': ('CGCS2000', 'CHINA 2000', '2000国家大地坐标系', '中国2000'),
    'WGS84': ('WGS84', 'WGS 84', 'WGS-84'),
}
_DEFAULT_BEIJING54_FRAME = 'PROJECT_DEFAULT_BEIJING54_SHARED'


def _declared_geodetic_datum(reference):
    values = [reference.get(key) for key in ('coordinate_system', 'coordinate_datum_name', 'coordinate_system_text')]
    normalized = [str(value).strip().upper().replace('-', '').replace('_', '').replace(' ', '')
                  for value in values if value]
    for datum, aliases in _DATUM_ALIASES.items():
        if any(alias.upper().replace('-', '').replace('_', '').replace(' ', '') in value
               for value in normalized for alias in aliases):
            return datum
    return None


def _projected_crs(reference, label):
    from pyproj import CRS
    raw = reference.get('crs')
    if not raw:
        if (reference.get('coordinate_frame_assumption') == _DEFAULT_BEIJING54_FRAME
                and _declared_geodetic_datum(reference) == 'BEIJING54'):
            return None
        if _declared_geodetic_datum(reference):
            raise ValueError(f'{label}已声明大地坐标基准，但缺少投影 CRS；请明确分带或中央经线')
        return None
    try:
        crs = CRS.from_user_input(raw)
    except Exception as exc:
        raise ValueError(f'{label} CRS 无法识别：{raw}') from exc
    if not crs.is_projected:
        raise ValueError(f'{label} CRS 必须是米制投影坐标系；经纬度 CRS 不能直接用于井眼轨迹归算')
    if len(crs.axis_info) < 2 or any(abs(axis.unit_conversion_factor - 1.0) > 1e-9 for axis in crs.axis_info[:2]):
        raise ValueError(f'{label} CRS 的平面坐标单位必须为米')
    datum_code = crs.geodetic_crs.to_epsg(min_confidence=70) if crs.geodetic_crs else None
    actual_datum = _GEODETIC_DATUM_CODES.get(datum_code)
    declared_datum = _declared_geodetic_datum(reference)
    if declared_datum and actual_datum and declared_datum != actual_datum:
        raise ValueError(f'{label}填写的坐标基准与 CRS 不一致：{declared_datum} / EPSG:{datum_code}')
    return crs


def _configured_helmert_transform(source_crs, target_crs, source_reference, target_reference):
    """Build a regional geodetic operation from an explicitly configured 7-parameter set.

    ``datum_transform_to_target`` belongs to the source reference and names both
    datums. Parameters use the position-vector convention: translations in m,
    rotations in arc-seconds, and scale in ppm. They must be supplied for the
    relevant survey area; there is no safe nationwide default for these datums.
    """
    operation = source_reference.get('datum_transform_to_target')
    if not isinstance(operation, dict):
        return None
    source_datum = _declared_geodetic_datum(source_reference)
    target_datum = _declared_geodetic_datum(target_reference)
    if operation.get('from_datum') != source_datum or operation.get('to_datum') != target_datum:
        raise ValueError('七参数转换的 from_datum/to_datum 与源、目标坐标基准不一致')
    if source_datum == target_datum:
        raise ValueError('七参数转换仅用于不同大地坐标基准之间')
    try:
        params = {key: float(operation[key]) for key in ('x', 'y', 'z', 'rx', 'ry', 'rz', 'scale')}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('七参数转换需提供 x、y、z（m）、rx、ry、rz（角秒）和 scale（ppm）') from exc
    if not all(math.isfinite(value) for value in params.values()):
        raise ValueError('七参数转换参数必须为有限数值')
    convention = operation.get('convention', 'position_vector')
    if convention not in ('position_vector', 'coordinate_frame'):
        raise ValueError('七参数转换 convention 仅支持 position_vector 或 coordinate_frame')

    from pyproj import Transformer

    def ellipsoid_args(crs):
        ellipsoid = crs.ellipsoid
        a = ellipsoid.semi_major_metre
        rf = ellipsoid.inverse_flattening
        if not math.isfinite(a) or not math.isfinite(rf) or rf <= 0:
            raise ValueError('无法读取源或目标 CRS 的椭球参数')
        return f'+a={a:.12f} +rf={rf:.12f}'

    source_ellipsoid = ellipsoid_args(source_crs)
    target_ellipsoid = ellipsoid_args(target_crs)
    # Projected coordinates -> source lon/lat -> geocentric Helmert -> target
    # lon/lat -> projected coordinates. always_xy fixes the public order to E/N.
    pipeline = (
        f'+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad '
        f'+step +proj=cart {source_ellipsoid} '
        f'+step +proj=helmert +x={params["x"]:.12g} +y={params["y"]:.12g} '
        f'+z={params["z"]:.12g} +rx={params["rx"]:.12g} +ry={params["ry"]:.12g} '
        f'+rz={params["rz"]:.12g} +s={params["scale"]:.12g} +convention={convention} '
        f'+step +inv +proj=cart {target_ellipsoid} '
        f'+step +proj=unitconvert +xy_in=rad +xy_out=deg'
    )
    try:
        datum_transformer = Transformer.from_pipeline(pipeline)
        source_to_geographic = Transformer.from_crs(source_crs, source_crs.geodetic_crs, always_xy=True)
        geographic_to_target = Transformer.from_crs(target_crs.geodetic_crs, target_crs, always_xy=True)
    except Exception as exc:
        raise ValueError('七参数转换定义无效，无法建立坐标转换') from exc

    class ProjectedHelmert:
        def transform(self, east, north, errcheck=False):
            lon, lat = source_to_geographic.transform(east, north, errcheck=errcheck)
            lon, lat, _ = datum_transformer.transform(lon, lat, 0.0, errcheck=errcheck)
            return geographic_to_target.transform(lon, lat, errcheck=errcheck)

    return ProjectedHelmert()


def _coordinate_transformer(source_reference, target_reference, stations):
    # Use only a real, available datum operation. PROJ ballpark shifts are not safe for engineering coordinates.
    source_crs = _projected_crs(source_reference, '源坐标')
    target_crs = _projected_crs(target_reference, '目标坐标')
    if source_crs is None and target_crs is None:
        source_datum = _declared_geodetic_datum(source_reference)
        target_datum = _declared_geodetic_datum(target_reference)
        if (source_datum == target_datum == 'BEIJING54'
                and source_reference.get('coordinate_frame_assumption') == _DEFAULT_BEIJING54_FRAME
                and target_reference.get('coordinate_frame_assumption') == _DEFAULT_BEIJING54_FRAME):
            return None
        if source_datum or target_datum:
            raise ValueError('大地坐标系之间转换需要源、目标的完整投影 CRS')
        source_frame = str(source_reference.get('local_frame_id') or '').strip()
        target_frame = str(target_reference.get('local_frame_id') or '').strip()
        if not source_frame or not target_frame:
            raise ValueError('局部坐标归算需要源和目标都提供明确的 local_frame_id')
        if source_frame.casefold() != target_frame.casefold():
            raise ValueError('所选版本使用不同的局部坐标基准，请先明确可转换的 CRS 或统一局部坐标基准')
        for key in ('coordinate_system', 'coordinate_system_text'):
            a, b = source_reference.get(key), target_reference.get(key)
            if a and b and str(a).strip().casefold() != str(b).strip().casefold():
                raise ValueError('所选版本使用不同的局部坐标基准，请先明确可转换的 CRS 或统一局部坐标基准')
        return None
    if source_crs is None or target_crs is None:
        raise ValueError('跨坐标基准转换必须同时提供源、目标投影 CRS；局部坐标不能与大地坐标混用')
    if source_crs.equals(target_crs):
        return None
    configured = _configured_helmert_transform(source_crs, target_crs, source_reference, target_reference)
    if configured is not None:
        return configured
    from pyproj import Transformer
    from pyproj.aoi import AreaOfInterest
    from pyproj.transformer import TransformerGroup
    origin_east = source_reference.get('origin_east', source_reference.get('wellhead_east'))
    origin_north = source_reference.get('origin_north', source_reference.get('wellhead_north'))
    if origin_east is None or origin_north is None:
        raise ValueError('跨坐标基准转换需要源坐标系中的井口东、北坐标，以选择适用的区域转换参数')
    to_geographic = Transformer.from_crs(source_crs, source_crs.geodetic_crs, always_xy=True)
    positions = [(float(origin_east), float(origin_north))]
    positions.extend((station.east, station.north) for station in stations)
    geographic = [to_geographic.transform(east, north, errcheck=True) for east, north in positions]
    longitudes, latitudes = zip(*geographic)
    margin = 1.0  # include regional EPSG operation areas around the well site
    area = AreaOfInterest(max(-180, min(longitudes) - margin), max(-90, min(latitudes) - margin),
                          min(180, max(longitudes) + margin), min(90, max(latitudes) + margin))
    group = TransformerGroup(source_crs, target_crs, always_xy=True, area_of_interest=area)
    usable = [item for item in group.transformers
              if item.accuracy >= 0 and 'ballpark' not in item.description.lower()]
    if not group.best_available or not usable:
        raise ValueError('当前环境没有可用的精确坐标基准转换参数；系统拒绝使用近似平移，请安装适用的官方格网或转换参数')
    return usable[0]


def reduce_trajectory(rows,reference,*,target_reference=None,preserve_stored=False):
    source=dict(reference);_projected_crs(source,'来源坐标');source['meridian_convergence']=reference_convergence(source);unit=source.get('length_unit','m');angle=source.get('angle_unit','deg')
    if unit not in ('m','ft') or angle not in ('deg','rad'):raise ValueError('不支持的单位')
    scale=.3048 if unit=='ft' else 1.;ascale=180/math.pi if angle=='rad' else 1.
    from app.shared.engineering_units import convert_quantity
    declared=source.get('field_units') or {}
    def quantity(row,key):return convert_quantity(row[key],key,declared.get(key) or (unit if key=='md' else angle))[0]
    normalized=[{**r,'md':quantity(r,'md'),'inclination':quantity(r,'inclination'),'azimuth':grid_azimuth(quantity(r,'azimuth'),source.get('north_reference','GRID_NORTH'),float(source.get('magnetic_declination',0)),float(source.get('meridian_convergence',0)))} for r in rows]
    origin=tuple(float(source.get(k,0))*scale for k in ('origin_north','origin_east','origin_tvd'))
    st=compute_minimum_curvature(normalized,origin)
    if preserve_stored:
        from dataclasses import replace
        if unit!='m' or angle!='deg' or source.get('north_reference','GRID_NORTH')!='GRID_NORTH':raise ValueError('仅规范网格北米制版本可复用已归算坐标')
        if any(not all(k in r and math.isfinite(float(r[k])) for k in ('north','east','tvd')) for r in rows):raise ValueError('已归算坐标不完整')
        st=[replace(s,north=float(r['north']),east=float(r['east']),tvd=float(r['tvd'])) for s,r in zip(st,rows)]
    if target_reference:
        # Survey inputs are MD/inc/azi. Origins and resulting N/E are projected
        # metre coordinates; datum changes require a real CRS operation.
        transformer = _coordinate_transformer(source, target_reference, st)
        src=source.get('crs') or None
        if src is not None and (source.get('depth_datum_elevation_m') is None or target_reference.get('depth_datum_elevation_m') is None):raise ValueError('跨井归算缺少深度基准高程')
        from dataclasses import replace
        converted=[]
        for s in st:
            e,n=transformer.transform(s.east,s.north,errcheck=True)[:2] if transformer else (s.east,s.north)
            source_height=source.get('depth_datum_elevation_m');target_height=target_reference.get('depth_datum_elevation_m')
            if (source_height is None or target_height is None) and source.get('depth_datum') and target_reference.get('depth_datum') and source['depth_datum']!=target_reference['depth_datum']:
                raise ValueError('不同深度基准之间缺少可归算的高程')
            d=s.tvd+(float(target_height)-float(source_height) if source_height is not None and target_height is not None else 0.)
            # Recompute azimuth in target grid from source true heading and
            # source/target meridian convergence; not from two noisy points.
            az=(s.azimuth+float(source.get('meridian_convergence',0))-reference_convergence(target_reference))%360
            converted.append(replace(s,east=float(e),north=float(n),tvd=d,azimuth=az))
        st=converted
    return st

def standard_table(stations,*,kind='ACTUAL',design=None,inserted_md=(),target_mds=(),source_rows=()):
    if not stations:return []
    targets={round(float(value),3) for value in target_mds if value is not None}
    source_by_md={round(float(row['md']),3):row for row in source_rows if row.get('md') is not None}
    origin=stations[0];horizontal=[0.]
    for a,b in zip(stations,stations[1:]):
        value=horizontal_increment(a,b)
        horizontal.append(horizontal[-1]+value)
    previous_projection_md=None
    out=[]
    for i,s in enumerate(stations):
        n=s.north-origin.north;e=s.east-origin.east;apparent=None
        if design and len(design)>1:
            projected,_=comparison_point(design,s,'horizontal',previous_projection_md)
            previous_projection_md=projected.md
            apparent=horizontal_length_at(design,projected.md)
        labels=[]
        if i==0:labels.append('井口' if abs(s.md)<1e-8 else '首测点')
        if i>0 and abs(stations[i-1].inclination)<1e-8 and s.inclination>1e-8:labels.append('造斜点')
        previous_delta=(stations[i-1].inclination-stations[i-2].inclination) if i>1 else 0.
        current_delta=(s.inclination-stations[i-1].inclination) if i>0 else 0.
        if i>0 and current_delta>1e-8 and previous_delta<=1e-8:labels.append('增斜段')
        if i>0 and current_delta<-1e-8 and previous_delta>=-1e-8:labels.append('降斜段')
        source=source_by_md.get(round(float(s.md),3),{})
        if round(float(s.md),3) in targets or source.get('is_target') or source.get('target_no') or source.get('target_name'):labels.append('靶点')
        if float(s.md) in inserted_md:labels.append('插入点')
        if i==len(stations)-1:labels.append('井底')
        existing=str(source.get('remark') or '').strip()
        remark='；'.join([value for value in [existing,*[label for label in labels if label not in existing]] if value])
        out.append({**s.to_dict(),'horizontal_displacement':math.hypot(n,e),'closure_azimuth':math.degrees(math.atan2(e,n))%360 if n or e else None,'horizontal_length':horizontal[i],'apparent_horizontal_length':apparent,'dogleg_deg_per_30m':math.degrees(s.curvature)*30,'remark':remark,'kind':kind})
    return out

COLUMNS=[('md','井深\nm'),('inclination','井斜角\n(°)'),('azimuth','方位角（网格）\n(°)'),('tvd','垂深\nm'),('north','北坐标\nm'),('east','东坐标\nm'),('horizontal_displacement','水平位移\nm'),('closure_azimuth','平移方位\n(°)'),('apparent_horizontal_length','视平长\nm'),('dogleg_deg_per_30m','井眼曲率\n(°)/30m'),('remark','备注')]

def export_standard_xlsx(stations,name='井眼',kind='ACTUAL',design=None,*,target_mds=(),source_rows=()):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment,Font,Border,Side
    import io
    wb=Workbook();ws=wb.active;ws.title='轨道归算';ws.append([f'{name} '+('设计轨道分点数据（A.4）' if kind=='DESIGN' else '实钻轨迹测斜数据（A.5）')]);ws.merge_cells('A1:K1');ws.append(['计算方法：最小曲率法；指北方向：网格北']);ws.merge_cells('A2:K2')
    cols=[(k if k!='apparent_horizontal_length' or kind!='DESIGN' else 'horizontal_length',v if k!='apparent_horizontal_length' or kind!='DESIGN' else '水平长度\nm') for k,v in COLUMNS];ws.append([v for k,v in cols])
    for r in standard_table(stations,kind=kind,design=design,target_mds=target_mds,source_rows=source_rows):ws.append([r.get(k) for k,v in cols])
    for row in ws:
        for c in row:
            c.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True);c.font=Font(name='宋体',size=11,bold=c.row in (1,3));c.border=Border(*( [Side(style='thin',color='999999')]*4))
            if isinstance(c.value,(int,float)):c.number_format='0.000'
    for col in 'ABCDEFGHIJK':ws.column_dimensions[col].width=16
    ws.row_dimensions[1].height=30;ws.row_dimensions[3].height=38;ws.freeze_panes='A4';ws.print_title_rows='1:3';ws.sheet_properties.pageSetUpPr.fitToPage=True;ws.page_setup.orientation='landscape';ws.page_setup.paperSize=ws.PAPERSIZE_A4;ws.page_setup.fitToWidth=1;ws.page_setup.fitToHeight=0
    out=io.BytesIO();wb.save(out);return out.getvalue()
