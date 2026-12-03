"""Explicit quantity conversions. Calculation/storage units never follow a UI preference."""
import math
import re

LENGTH_FIELDS={'md','tvd','north','east','northing','easting','offset_north','offset_east','offset_n','offset_e','closure_distance','horizontal_length','apparent_horizontal_length','total_displacement','vertical_section'}
ANGLE_FIELDS={'inclination','azimuth','true_azimuth','total_azimuth','closure_azimuth','toolface','dip_angle','dip_direction'}
RATE_FIELDS={'dogleg','dls','build_rate','turn_rate'}
CANONICAL_UNITS={**dict.fromkeys(LENGTH_FIELDS,'m'),**dict.fromkeys(ANGLE_FIELDS,'deg'),
 **dict.fromkeys(RATE_FIELDS,'deg/30m'),'curvature':'rad/m','dogleg_angle':'deg',
 'wob':'kN','rop':'m/h','rpm':'r/min','flow_rate':'L/s','pressure':'MPa','standpipe_pressure':'MPa',
 'temperature':'°C','gamma':'API','resistivity':'ohm.m',
 **dict.fromkeys(('gravity_x','gravity_y','gravity_z','total_gravity'),'m/s²'),
 **dict.fromkeys(('magnetic_x','magnetic_y','magnetic_z','total_magnetic'),'nT'), 'elapsed_time_s':'s'}

def normalized_unit(unit):
    return re.sub(r'\s+','',str(unit or '').lower()).replace('℃','degc').replace('℉','degf').replace('／','/').replace('°','deg').replace('度','deg').replace('米','m').replace('英尺','ft').replace('²','2').replace('³','3').replace('·','.')

def header_unit(label):
    text=str(label or '')
    parts=re.findall(r'[（(\[]([^）)\]]+)[）)\]]',text)
    # Decimal-rate headers sometimes omit parentheses: DLS °/100ft.
    rate=re.search(r'(?:°|度|deg|rad)\s*/\s*\d+(?:\.\d+)?\s*(?:m|米|ft|英尺)',text,re.I)
    return rate.group() if rate else parts[-1].strip() if parts else ''

def convert_quantity(value,field,unit):
    """Return (canonical value, unit); unknown units are rejected, never relabelled."""
    number=float(value)
    if not math.isfinite(number):raise ValueError('数值必须有限')
    u=normalized_unit(unit)
    if not u:return number,''
    canonical=CANONICAL_UNITS.get(field)
    if field in RATE_FIELDS:
        match=re.fullmatch(r'(deg|rad)/(\d+(?:\.\d+)?)(m|ft)',u)
        if not match:raise ValueError('变化率单位应明确角度、基长及长度单位')
        length=float(match[2])*(.3048 if match[3]=='ft' else 1.)
        if length<=0:raise ValueError('变化率基长必须大于0')
        return number*(180/math.pi if match[1]=='rad' else 1)*30/length,'deg/30m'
    if field in LENGTH_FIELDS:
        u=re.sub(r'(rkb|kb|msl)$','',u)
        factors={'m':1.,'meter':1.,'metre':1.,'ft':.3048,'feet':.3048,'cm':.01,'mm':.001}
    elif field in ANGLE_FIELDS or field=='dogleg_angle':factors={'deg':1.,'dega':1.,'degree':1.,'rad':180/math.pi}
    elif field in ('pressure','standpipe_pressure'):factors={'mpa':1.,'pa':1e-6,'kpa':.001,'bar':.1,'psi':.006894757293}
    elif field=='wob':factors={'kn':1.,'n':.001,'lbf':.0044482216152605,'klbf':4.4482216152605,'tonf':9.80665,'tf':9.80665}
    elif field=='rop':factors={'m/h':1.,'m/hr':1.,'m/min':60.,'ft/h':.3048,'ft/hr':.3048,'ft/min':18.288}
    elif field=='flow_rate':factors={'l/s':1.,'l/min':1/60,'m3/s':1000.,'m3/min':1000/60,'gpm':.0630901964,'usgal/min':.0630901964}
    elif field=='rpm':factors={'rpm':1.,'r/min':1.,'rev/min':1.,'r/s':60.,'hz':60.}
    elif field in ('gravity_x','gravity_y','gravity_z','total_gravity'):factors={'m/s2':1.,'g':9.80665,'mg':.00980665}
    elif field in ('magnetic_x','magnetic_y','magnetic_z','total_magnetic'):factors={'nt':1.,'ut':1000.,'µt':1000.,'t':1e9,'gauss':1e5}
    elif field=='resistivity':factors={'ohm.m':1.,'ohmm':1.,'ω.m':1.,'ωm':1.}
    elif field=='gamma':factors={'api':1.,'gapi':1.}
    elif field=='temperature':
        if u in ('c','degc'):return number,'°C'
        if u in ('f','degf'):return (number-32)/1.8,'°C'
        if u=='k':return number-273.15,'°C'
        raise ValueError('不支持的温度单位')
    else:return number,str(unit)
    if u not in factors:raise ValueError('单位与字段量纲不匹配：'+str(unit))
    return number*factors[u],canonical
