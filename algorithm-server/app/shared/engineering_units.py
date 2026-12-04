"""Explicit quantity conversions. Calculation/storage units never follow a UI preference."""
from functools import lru_cache
import math
import re

from pathlib import Path
import csv
from contextvars import ContextVar
from contextlib import contextmanager

ROOT=Path(__file__).parent
with (ROOT/'engineering_units.tsv').open() as f:CATALOG=list(csv.DictReader(f,delimiter='\t'))
with (ROOT/'engineering_fields.tsv').open() as f:FIELD_DIMENSIONS={r['field']:r['dimension'] for r in csv.DictReader(f,delimiter='\t')}
CANONICAL_BY_DIMENSION={r['dimension']:r['canonical'] for r in CATALOG}
CANONICAL_UNITS={k:CANONICAL_BY_DIMENSION[d] for k,d in FIELD_DIMENSIONS.items()}
LENGTH_FIELDS={k for k,d in FIELD_DIMENSIONS.items() if d=='length'}
ANGLE_FIELDS={k for k,d in FIELD_DIMENSIONS.items() if d=='angle'}
RATE_FIELDS={k for k,d in FIELD_DIMENSIONS.items() if d=='angularRate'}
_POLICY=ContextVar('engineering_unit_policy',default={})

def normalized_unit(unit):
    return _normalized_unit(str(unit or ''))

@lru_cache(maxsize=1024)
def _normalized_unit(unit):
    return re.sub(r'\s+','',str(unit or '')).lower().replace('℃','degc').replace('℉','degf').replace('／','/').replace('°','deg').replace('度','deg').replace('英尺','ft').replace('米','m').replace('²','2').replace('³','3').replace('·','.').replace('μ','µ')

def dimension(field):
    if field in FIELD_DIMENSIONS:return FIELD_DIMENSIONS[field]
    if field.endswith(('_m','_error','_bias')):return 'length'
    if field.endswith(('_deg','_degrees')):return 'angle'
    if field.endswith(('_seconds','_s')):return 'time'
    return None

_STANDARD_UNITS = {}
for _row in CATALOG:
    _units = _STANDARD_UNITS.setdefault(_row['dimension'], {})
    for _alias in [_row['symbol'], *_row['aliases'].split('|')]:
        if _alias:
            _units[normalized_unit(_alias)] = (float(_row['scale']), float(_row['offset']), _row['symbol'])


def units_for(dim,policy=None):
    # Standard definitions never depend on a field's unit policy. Only custom
    # additions are evaluated per request, so no project's policy is cached.
    units=dict(_STANDARD_UNITS.get(dim, {}))
    for row in (policy if policy is not None else _POLICY.get()).get('customUnits',[]):
        if row['dimension']!=dim:continue
        key=normalized_unit(row['symbol'])
        if key in units:raise ValueError('自定义单位不能覆盖标准单位')
        scale=float(row['scale']);offset=float(row.get('offset',0))
        if not math.isfinite(scale) or scale<=0 or not math.isfinite(offset):raise ValueError('单位换算系数必须为正有限数，偏移量必须有限')
        units[key]=(scale,offset,row['symbol'])
    return units

def unit_definition(dim,unit,policy=None):
    normalized=normalized_unit(unit)
    found=units_for(dim,policy).get(normalized)
    if found:return found
    if dim=='length':
        normalized=re.sub(r'(rkb|kb|msl)$','',normalized)
        if normalized in units_for(dim,policy):return units_for(dim,policy)[normalized]
    if dim=='angularRate':
        match=re.fullmatch(r'(deg|rad)/(\d+(?:\.\d+)?)(m|ft)',normalized)
        if match:
            base=float(match[2])*(.3048 if match[3]=='ft' else 1.)
            if base>0:return ((180/math.pi if match[1]=='rad' else 1.)*30/base,0,str(unit))
    raise ValueError('单位与字段量纲不匹配或未登记：'+str(unit))

def convert_between(value,dim,source_unit,target_unit,policy=None):
    n=float(value)
    if not math.isfinite(n):raise ValueError('数值必须有限')
    a,b,_=unit_definition(dim,source_unit,policy);c,d,_=unit_definition(dim,target_unit,policy)
    result=(n*a+b-d)/c
    if not math.isfinite(result):raise ValueError('换算结果超出有限范围')
    return result

@contextmanager
def unit_policy(policy):
    token=_POLICY.set(policy or {})
    try:yield
    finally:_POLICY.reset(token)


def current_custom_units():
    from copy import deepcopy
    return deepcopy(_POLICY.get().get("customUnits",[]))

def header_unit(label):
    return _header_unit(str(label or ''))

@lru_cache(maxsize=1024)
def _header_unit(text):
    parts=re.findall(r'[（(\[]([^）)\]]+)[）)\]]',text)
    # Decimal-rate headers sometimes omit parentheses: DLS °/100ft.
    rate=re.search(r'(?:°|度|deg|rad)\s*/\s*\d+(?:\.\d+)?\s*(?:m|米|ft|英尺)',text,re.I)
    return rate.group() if rate else parts[-1].strip() if parts else ''

def convert_quantity(value,field,unit,policy=None):
    """Convert explicitly declared sources to canonical units, never infer mass as force."""
    number=float(value)
    if not math.isfinite(number):raise ValueError('数值必须有限')
    if not normalized_unit(unit):return number,''
    dim=dimension(field)
    if dim is None:return number,str(unit)
    canonical=CANONICAL_BY_DIMENSION[dim]
    return convert_between(number,dim,unit,canonical,policy),canonical


def display_unit(field,policy=None):
    policy=policy if policy is not None else _POLICY.get()
    dim=dimension(field)
    if dim is None:return ''
    return policy.get('fieldUnits',{}).get(field) or policy.get('displayUnits',{}).get(dim) or (f"deg/{float(policy.get('doglegIntervalM',30)):g}m" if dim=='angularRate' else CANONICAL_BY_DIMENSION[dim])
