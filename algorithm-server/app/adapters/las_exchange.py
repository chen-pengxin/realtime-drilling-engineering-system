"""lasio boundary for complete log curves, including non-survey LAS files."""
import io
import math
import re


def _header(item):
    value=item.value
    if hasattr(value,'item'):value=value.item()
    return {"mnemonic":item.mnemonic,"original_mnemonic":item.original_mnemonic,
            "unit":item.unit,"value":value,"description":item.descr}


def _mnemonic(item):
    # lasio distinguishes repeated GR headers as GR:1/GR:2 in memory, while
    # the actual LAS file must keep both original GR mnemonics.
    key=str(item.get('mnemonic',''))
    original=str(item.get('original_mnemonic',key))
    if not original or any(c in original for c in '\n\r.:'):
        raise ValueError('LAS 字段名称无效')
    if key!=original and not re.fullmatch(re.escape(original)+r':\d+',key):
        raise ValueError('LAS 重复字段标识与原名称不一致')
    return original


def _single_line(value):
    if any(c in str(value) for c in '\r\n'):
        raise ValueError('LAS 头字段不能包含换行')
    return value


def read_log(raw: bytes) -> dict:
    import lasio
    if not raw or len(raw) > 32 * 1024 * 1024:
        raise ValueError("LAS 文件为空或超过32MiB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    las = lasio.read(io.StringIO(text))
    curves = [{**_header(c),
               "data": [float(x) if math.isfinite(float(x)) else None for x in c.data]}
              for c in las.curves]
    if not curves:
        raise ValueError("LAS 没有曲线")
    return {"version": str(las.version.VERS.value),
            "version_headers":[_header(x) for x in las.version],
            "wrap":str(las.version.WRAP.value).upper()=='YES',
            "well":[_header(x) for x in las.well],
            "params":[_header(x) for x in las.params], "other": las.other, "curves": curves,
            "count": len(curves[0]["data"])}


def write_log(payload: dict) -> bytes:
    import lasio
    import numpy as np
    version = float(payload.get("version", 2.0))
    if version not in {1.2, 2.0}:
        raise ValueError("LAS 写出版本支持1.2和2.0")
    curves = payload.get("curves", [])
    if not curves or len(curves) > 500:
        raise ValueError("LAS 曲线数量应为1～500")
    length = len(curves[0].get("data", []))
    if not 0 < length <= 500000 or length * len(curves) > 2000000:
        raise ValueError("LAS 曲线数据量超出范围")
    las = lasio.LASFile()
    for section,target in (("well","Well"),("params","Parameter"),("version_headers","Version")):
        if section not in payload:continue
        supplied=[lasio.HeaderItem(_mnemonic(item),_single_line(item.get('unit','')),
            _single_line(item.get('value','')),_single_line(item.get('description','')))
            for item in payload[section]]
        # Retain necessary defaults for minimal newly-created payloads, but
        # append supplied items as a list so duplicate parameters survive.
        names={item.original_mnemonic.upper() for item in supplied}
        defaults=[item for item in las.sections[target] if item.original_mnemonic.upper() not in names]
        las.sections[target]=lasio.SectionItems(supplied+defaults)
    for curve in curves:
        key = _mnemonic(curve)
        data = curve.get("data", [])
        if len(data) != length:
            raise ValueError("LAS 所有曲线的采样点数必须相同")
        values = [np.nan if x is None else float(x) for x in data]
        if any(math.isinf(x) for x in values):
            raise ValueError("LAS 曲线不能包含无限值")
        las.append_curve(key, values, unit=str(_single_line(curve.get("unit", ""))),
                         descr=str(_single_line(curve.get("description", ""))),
                         value=_single_line(curve.get('value','')))
    las.other = str(payload.get("other", ""))
    output = io.StringIO()
    wrap=payload.get('wrap',False)
    if not isinstance(wrap,bool):raise ValueError('LAS 换行设置必须为布尔值')
    las.write(output, version=version, wrap=wrap, fmt="%.17g")
    raw=output.getvalue().encode("utf-8")
    if len(raw)>32*1024*1024:raise ValueError('LAS 输出超过32MiB')
    return raw


def trajectory_curves(log):
    aliases={'md':('MD','DEPT','DEPTH'),'inclination':('INC','INCL','INCLINATION'),
             'azimuth':('AZI','AZIM','AZIMUTH'),'north':('NORTH','NORTHING','N'),
             'east':('EAST','EASTING','E'),'tvd':('TVD',)}
    result={}
    for key,names in aliases.items():
        for name in names:
            candidates=[(i,c) for i,c in enumerate(log['curves'])
                if c.get('original_mnemonic',c['mnemonic']).upper()==name]
            if not candidates:continue
            if len(candidates)!=1:raise ValueError('LAS 轨迹曲线重复，无法确定'+name)
            i,c=candidates[0];unit=c['unit'].strip().lower()
            factors=({'deg':1.,'dega':1.,'degree':1.,'degrees':1.,'rad':180/math.pi}
                if key in {'inclination','azimuth'} else
                {'m':1.,'metre':1.,'meter':1.,'metres':1.,'meters':1.,'ft':.3048,'f':.3048,'feet':.3048})
            if unit not in factors:raise ValueError('LAS 轨迹曲线单位无效：'+name)
            result[key]=(i,factors[unit]);break
    if not {'md','inclination','azimuth'}<=result.keys():
        raise ValueError('LAS 缺少测深、井斜或方位曲线')
    return result


def patch_survey(raw,stations):
    """Regenerate the selected survey while preserving co-sampled log curves.

    Match other curves by depth, not row number. New depths have unknown log
    values; an import must never invent measurements by copying nearby rows.
    Stations are in metres/degrees; each original curve keeps its own unit.
    """
    log=read_log(raw);selected=trajectory_curves(log)
    depth_index,depth_factor=selected['md'];original={}
    for i,value in enumerate(log['curves'][depth_index]['data']):
        if value is None:raise ValueError('LAS 测深曲线含空值')
        key=round(value*depth_factor,6)
        if key in original:raise ValueError('LAS 原测深重复，无法保留对应测井曲线')
        original[key]=i
    by_column={i:(key,factor) for key,(i,factor) in selected.items()}
    depths=[float(s['md']) for s in stations]
    if any(not math.isfinite(md) or md<0 for md in depths) or any(b<=a for a,b in zip(depths,depths[1:])):
        raise ValueError('LAS 导出测深必须为非负有限值且严格递增')
    for column,curve in enumerate(log['curves']):
        previous=curve['data'];field,factor=by_column.get(column,(None,1.))
        curve['data']=[float(row[field])/factor if field in row and row[field] is not None else
            previous[original[round(md,6)]] if round(md,6) in original else None
            for row,md in zip(stations,depths)]
    return write_log(log)
