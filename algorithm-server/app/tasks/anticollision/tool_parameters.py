"""Per-request tool magnitudes using the supplied welleng weight functions.

Packaged model files and their cached objects are never edited. Context-local
overrides are applied to a private model copy while native propagation runs.
"""
from contextvars import ContextVar
from copy import deepcopy
from functools import lru_cache
import math
from pathlib import Path

_budget = ContextVar('iscwsa_tool_budget', default=None)
TOOL_PARAMETERS={
    'gxy_running_speed':('GXYRunningSpeed','横向陀螺运行速度','m/h',1e-9,1e7),
    'gz_running_speed':('GZRunningSpeed','轴向陀螺运行速度','m/h',1e-9,1e7),
    'xy_static_gyro_end_inc':('XY Static Gyro End Inc','静态陀螺截止井斜','°',0.,180.),
    'noise_reduction_factor':('Noise Reduction Factor','噪声衰减系数','',1e-9,1e6),
}


@lru_cache(maxsize=128)
def tool_definition(name):
    import welleng as we
    from welleng.error import TOOL_INDEX
    from welleng.errors import tool_errors as te
    if name not in we.error.get_error_models():
        raise ValueError('未知的 ISCWSA 工具型号')
    key = next((k for k, v in TOOL_INDEX.items() if v['Short Name'] == name), name)
    yaml_path = Path(te.PATH) / 'tool_codes' / f'{key}.yaml'
    if yaml_path.is_file():
        model = te._drilling_original_yaml(str(yaml_path))
        return {'path': str(yaml_path), 'format': 'yaml', 'codes': model['codes'],'header':model.get('header',{})}
    path = te._resolve_json_model(key) or te._resolve_json_model(name)
    if not path:
        raise ValueError('工具误差项配置不存在')
    model = te._drilling_original_json(path)
    adapted=te._json_to_em_adapter(model)
    return {'path': str(path), 'format': 'json', 'codes': adapted['codes'],'header':adapted.get('header',{})}


def tool_terms(name):
    definition = tool_definition(name)
    return [{'code': key, 'name_en': _term_name(key, term)[0], 'name_zh': _term_name(key, term)[1],
             'value': float(term['magnitude']), 'unit': term['unit'],
             'propagation': term['propagation'], 'category': term['propagation'],
             'function': term['function']}
            for key, term in definition['codes'].items()]


def _term_name(code, term):
    """Return conservative labels; preserve ISCWSA codes as the authoritative names."""
    upper = code.upper()
    if upper.startswith('ABIXY'):
        family = ('Accelerometer bias with axial-interference correction', '轴向磁干扰修正下的加速度计偏置')
    elif upper.startswith('ABXY') or upper.startswith('ABZ'):
        family = ('Accelerometer bias', '加速度计偏置')
    elif upper.startswith('ASIXY') or upper.startswith('ASIZ'):
        family = ('Accelerometer scale factor with axial-interference correction', '轴向磁干扰修正下的加速度计比例因子')
    elif upper.startswith('ASXY') or upper.startswith('ASZ'):
        family = ('Accelerometer scale factor', '加速度计比例因子')
    elif upper.startswith('MBIXY'):
        family = ('Magnetometer bias with axial-interference correction', '轴向磁干扰修正下的磁力计偏置')
    elif upper.startswith('MBXY') or upper.startswith('MBZ'):
        family = ('Magnetometer bias', '磁力计偏置')
    elif upper.startswith('MSIXY'):
        family = ('Magnetometer scale factor with axial-interference correction', '轴向磁干扰修正下的磁力计比例因子')
    elif upper.startswith('MSXY') or upper.startswith('MSZ'):
        family = ('Magnetometer scale factor', '磁力计比例因子')
    elif upper.startswith('DBH'):
        family = ('Declination error dependent on the horizontal component of Earth’s magnetic field', '与地磁场水平分量相关的磁偏角误差')
    elif upper.startswith('DEC'):
        family = ('Magnetic declination error', '磁偏角误差')
    elif upper.startswith('MDI'):
        family = ('Magnetic dip-angle error', '地磁倾角误差')
    elif upper.startswith('MFI'):
        family = ('Total magnetic-field error', '地磁场总强度误差')
    elif upper == 'DRFR':
        family = ('Random depth error', '随机测深误差')
    elif upper == 'DRFS':
        family = ('Systematic depth-reference error', '系统测深基准误差')
    elif upper.startswith('DSF'):
        family = ('Depth scale-factor error', '测深比例因子误差')
    elif upper == 'DSTG':
        family = ('Drillpipe depth-stretch error', '钻杆测深拉伸误差')
    elif upper == 'DSTS':
        family = ('Wireline depth-stretch error', '电缆测深拉伸误差')
    elif upper.startswith('GXY'):
        family = ('Transverse gyro error', '横向陀螺误差')
    elif upper.startswith('GZ'):
        family = ('Axial gyro error', '轴向陀螺误差')
    elif upper.startswith('ROT-'):
        family = ('Rotating-survey-tool sensor error', '旋转测斜工具传感器误差')
    elif upper.startswith('XYM'):
        family = ('XY sensor misalignment error', 'XY传感器安装失准误差')
    elif upper == 'AMIL':
        family = ('Axial magnetic-interference error', '轴向磁干扰误差')
    elif upper == 'AMIC':
        family = ('Constant axial magnetic-interference error', '恒定轴向磁干扰误差')
    elif upper == 'AMID':
        family = ('Direction-dependent axial magnetic-interference error', '方向相关的轴向磁干扰误差')
    elif upper == 'SAG':
        family = ('Vertical BHA sag error', '底部钻具组合垂向下垂误差')
    elif upper == 'SAGE':
        family = ('Enhanced sag error', '增强型下垂误差')
    elif upper == 'XCLA':
        family = ('XCL azimuth error term', 'XCL方位误差项')
    elif upper == 'XCLH':
        family = ('XCL high-side error term', 'XCL高边误差项')
    elif upper.startswith('AXYZ'):
        family = ('Three-axis accelerometer error', '三轴加速度计误差')
    elif upper == 'CNA':
        family = ('Linear-cone azimuth error term', '线性锥体方位误差项')
    elif upper == 'CNI':
        family = ('Linear-cone inclination error term', '线性锥体井斜误差项')
    elif upper.startswith('AZ'):
        family = ('Azimuth error term', '方位误差项')
    elif upper == 'EXT-REF':
        family = ('External azimuth-reference error', '外部方位基准误差')
    else:
        family = ('ISCWSA tool error term', 'ISCWSA测斜工具误差项')
    return (
        f'{family[0]} ({code})',
        f'{family[1]}（{code}）',
    )


def tool_model_parameters(name):
    definition=tool_definition(name);required=set()
    for code,term in definition['codes'].items():
        source=term.get('_iscwsa_term',{})
        formula=' '.join(str(source.get(key,'')) for key in ('depth_formula','inclination_formula','azimuth_formula'))
        for key,header in (('gxy_running_speed','GXYRunningSpeed'),('gz_running_speed','GZRunningSpeed')):
            if header in formula:
                required.add(key)
                if source.get('inc_min_deg') is None and source.get('inc_max_deg') is None:
                    required.add('xy_static_gyro_end_inc')
    result=[]
    for key,(header,label,unit,minimum,maximum) in TOOL_PARAMETERS.items():
        value=definition['header'].get(header)
        if value is None and key not in required:continue
        if value is not None:
            value=float(value)
            if key=='xy_static_gyro_end_inc':value=math.degrees(value)
        result.append({'key':key,'label':label,'unit':unit,'value':value,'required':key in required,'min':minimum,'max':maximum})
    return result


def validate_model_parameters(settings):
    values=settings.get('tool_model_parameters',{})
    if not isinstance(values,dict):raise ValueError('工具标定参数必须为对象')
    available={p['key']:p for p in tool_model_parameters(settings.get('error_model','ISCWSA MWD Rev5.11'))}
    if set(values)-set(available):raise ValueError('当前测斜工具不支持所填标定参数')
    headers={}
    for key,item in available.items():
        value=values.get(key,item['value'])
        if value is None:
            if item['required']:raise ValueError('所选工具缺少标定参数：'+item['label'])
            continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not item['min']<=value<=item['max']:
            raise ValueError(item['label']+'超出有效范围')
        if key=='xy_static_gyro_end_inc':value=math.radians(value)
        headers[TOOL_PARAMETERS[key][0]]=value
    return headers


def validate_overrides(settings):
    values = settings.get('tool_error_parameters', {})
    if not isinstance(values, dict):
        raise ValueError('工具误差参数必须为对象')
    terms = {row['code']: row for row in tool_terms(settings.get('error_model', 'ISCWSA MWD Rev5.11'))}
    for code, value in values.items():
        if code not in terms:
            raise ValueError(f'当前工具不包含误差项 {code}')
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f'误差项 {code} 必须为非负有限数')
    return values


def install_tool_parameter_adapter():
    from welleng.errors import tool_errors as te
    import wellpath.api as api
    if hasattr(te, '_drilling_original_yaml'):
        return
    te._drilling_original_yaml = te._load_yaml_model
    te._drilling_original_json = te._load_json_model
    te._drilling_original_json_adapter=te._json_to_em_adapter
    original_recurrence=te.ToolError._call_interpreter_recurrence

    def yaml_model(path):
        source = te._drilling_original_yaml(path)
        budget = _budget.get()
        if not budget or str(path) != budget['path']:
            return source
        model = deepcopy(source)
        for code, value in budget['values'].items():
            model['codes'][code]['magnitude'] = value
        model.setdefault('header',{}).update(budget['headers'])
        return model

    def json_adapter(model):
        result=te._drilling_original_json_adapter(model)
        budget=_budget.get()
        if budget:
            result=deepcopy(result)
            result.setdefault('header',{}).update(budget['headers'])
        return result

    def recurrence(self,code,term,mag,propagation,bindings,recur,hdr):
        # Upstream's recurrence supports GZRunningSpeed but its binding builder
        # currently exposes only GXYRunningSpeed. Bind the explicit calibration
        # value, leaving the upstream recurrence and covariance unchanged.
        if hdr.get('GZRunningSpeed') is not None:
            bindings={**bindings,'GZRunningSpeed':float(hdr['GZRunningSpeed'])}
        return original_recurrence(self,code,term,mag,propagation,bindings,recur,hdr)

    def json_model(path):
        source = te._drilling_original_json(path)
        budget = _budget.get()
        if not budget or str(path) != budget['path']:
            return source
        model = deepcopy(source)
        for term in model['terms']:
            if term['name'] in budget['values']:
                term['value'] = budget['values'][term['name']]
        return model

    original = api.make_survey

    def make_survey(md, inc, azi, positions, settings):
        from .uncertainty_frames import grid_survey
        values = validate_overrides(settings)
        headers=validate_model_parameters(settings)
        if not values and not headers:
            return grid_survey(original, md, inc, azi, positions, settings)
        definition = tool_definition(settings.get('error_model', 'ISCWSA MWD Rev5.11'))
        token = _budget.set({'path': definition['path'], 'values': values,'headers':headers})
        try:
            return grid_survey(original, md, inc, azi, positions, settings)
        finally:
            _budget.reset(token)

    te._load_yaml_model = yaml_model
    te._load_json_model = json_model
    te._json_to_em_adapter=json_adapter
    te.ToolError._call_interpreter_recurrence=recurrence
    api.make_survey = make_survey
    # Native planning binds this module function separately from the public
    # API. Both paths must use the SAME per-version instrument parameters.
    from wellpath.anticollision import uncertainty
    uncertainty.make_survey = make_survey
